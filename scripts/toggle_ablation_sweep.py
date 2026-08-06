"""scripts/toggle_ablation_sweep.py — 구조요소 디버그 토글 어블레이션 스윕(GPU).

배경: `radiation/column_rce.py`(Stage1, 단일칼럼)는 미조정 기본값으로도
net_toa=+3.02 W/m^2로 건강한데, `dycore/coupled_step.py`(Stage3, 3D 결합)는
같은 값으로도 net_toa=-30~-48 W/m^2 FAIL이다(ICE_ALBEDO/OHT 무관하게 존재 —
Stage4 이전부터). Stage1엔 없고 Stage3엔 있는 구조요소는 정확히 넷: 일주기/
계절성/실지리/3D동역학. `Stage3Config`에 추가된 `diurnal_cycle_enabled`/
`seasonal_cycle_enabled`/`land_enabled`/`wind_scale` 토글(각각 "OFF"의 정확한
의미는 `dycore/coupled_step.py` 모듈독스트링 §구조요소 디버그/어블레이션 토글
참고)을 하나씩 꺼서, 어느 구조요소가 net TOA 불균형에 가장 크게 기여하는지
분리 측정한다.

5개 변형(전부 T21/N=21, dt=1800s, 나머지는 stage4_smoke.py 기본과 동일):
  - ``baseline``      : 전부 ON(현재 동작 그대로) — 대조군.
  - ``diurnal_off``    : diurnal_cycle_enabled=False (하루평균 일사로 대체).
  - ``seasonal_off``   : seasonal_cycle_enabled=False (decl=0 영구 춘분/추분).
  - ``land_off``       : land_enabled=False (전해양 아쿠아플랜트).
  - ``wind_off``       : wind_scale=0.0 (연속방정식 lnps이류/수분수평이류/지표
    벌크풍속 하류사용처만 0으로 억제, SIDycore 프로그노스틱 자체는 그대로).

기간은 예산 고려 150일(N=21 격자, tail-window 판정에 필요한 최소 길이는
유지 — ENERGY_TAIL_FRACTION_DEFAULT=1/3이면 day>=100이 tail, ~50일 tail
구간 확보). 각 변형을 순서대로 같은 프로세스 안에서 돌려 마지막에 비교표를
찍는다(개별 변형별 재실행 낭비 없이 한 번의 GPU 세션으로 전부 처리).

사용법: ``python3 scripts/toggle_ablation_sweep.py`` (인자 없음, 5개 전부 실행)
       ``python3 scripts/toggle_ablation_sweep.py baseline diurnal_off`` (일부만)
"""
from __future__ import annotations

import json
import sys
import time

import torch
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.dirname(_HERE)

sys.path.insert(0, _ROOT)

from m6core.dycore import coupled_step as cs
from m6core.core import smoke_gate as _gate

VARIANTS: dict[str, dict] = {
    "baseline": {},
    "diurnal_off": {"diurnal_cycle_enabled": False},
    "seasonal_off": {"seasonal_cycle_enabled": False},
    "land_off": {"land_enabled": False},
    "wind_off": {"wind_scale": 0.0},
}

N_DAYS = 150  # 예산 고려(모듈독스트링 참고)


def run_variant(variant: str, dev: str) -> dict:
    overrides = VARIANTS[variant]
    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64, **overrides)
    print(f"=== 변형: {variant} — overrides={overrides or '(none, baseline)'} ===", flush=True)

    state = cs.init_state(cfg)
    n_steps = int(N_DAYS * 86400.0 / cfg.dt_seconds)
    log_every_steps = 48  # ~1일

    traj = []
    t0 = time.time()
    i = 0
    diverged = False
    for i in range(1, n_steps + 1):
        state, diag = cs.step(state, cfg, sync_diag=(i % log_every_steps == 0 or i == 1))
        if i % log_every_steps == 0 or i == 1:
            day = state.t_seconds / 86400.0
            traj.append(dict(
                day=day, sst_eq=diag.sst_eq, sst_pole=diag.sst_pole,
                sst_pole_nh=diag.sst_pole_nh, sst_pole_sh=diag.sst_pole_sh,
                land_mean_t=diag.land_mean_t, ocean_mean_t=diag.ocean_mean_t,
                olr=diag.olr, asr=diag.asr, net_toa=diag.asr - diag.olr,
                precip=diag.precip_conv + diag.precip_ls, evap=diag.evap,
                cf=diag.column_cloud_fraction, qv_max=diag.qv_max,
                t_lowest_max=diag.t_lowest_max,
                sea_ice_area_frac=diag.sea_ice_area_frac,
            ))
            if i % (20 * log_every_steps) == 0 or i == 1:
                print(
                    f"[{variant}] day={day:6.1f} sst_eq={diag.sst_eq:6.2f} "
                    f"sst_pole={diag.sst_pole:6.2f} olr={diag.olr:6.1f} asr={diag.asr:6.1f} "
                    f"net={diag.asr - diag.olr:6.2f}",
                    flush=True,
                )
        if not torch.isfinite(state.d.T).all() or not torch.isfinite(state.qv).all() or not torch.isfinite(state.Ts).all():
            print(f"!!! [{variant}] 발산(NaN/Inf) 감지 at step {i}, day {state.t_seconds/86400.0:.1f} — 중단", flush=True)
            diverged = True
            break

    elapsed = time.time() - t0
    print(f"[{variant}] 완료: {i} steps, {elapsed:.1f}s ({elapsed/max(i,1)*1000:.2f} ms/step)", flush=True)

    energy_verdict = _gate.judge_energy_balance(traj) if traj else None
    tail_net = None
    if traj:
        days = [r["day"] for r in traj]
        d_max = max(days)
        cutoff = d_max - (d_max - min(days)) / 3.0
        tail_vals = [r["net_toa"] for r in traj if r["day"] >= cutoff]
        if tail_vals:
            tail_net = sum(tail_vals) / len(tail_vals)

    result = dict(
        variant=variant,
        overrides={k: (v if not isinstance(v, bool) else v) for k, v in overrides.items()},
        traj=traj,
        diverged=diverged,
        n_steps_completed=i,
        n_days_requested=N_DAYS,
        elapsed_s=elapsed,
        tail_net_toa=tail_net,
        energy_verdict=(
            dict(passed=energy_verdict.passed, value=energy_verdict.value,
                 threshold=energy_verdict.threshold, detail=energy_verdict.detail)
            if energy_verdict is not None else None
        ),
    )
    out_path = _os.path.join(_HERE, f"toggle_ablation_sweep_{variant}_result.json")
    with open(out_path, "w") as f:
        json.dump(result, f)
    print(f"[{variant}] 결과 저장: {out_path}", flush=True)
    return result


def main():
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    requested = sys.argv[1:] if len(sys.argv) > 1 else list(VARIANTS.keys())
    for v in requested:
        if v not in VARIANTS:
            print(f"알 수 없는 변형: {v} (선택지: {list(VARIANTS.keys())})")
            sys.exit(1)

    results = {}
    for variant in requested:
        results[variant] = run_variant(variant, dev)

    print("\n=== 어블레이션 스윕 요약(tail net_toa, day>={:.0f} 이후 1/3 구간 평균) ===".format(N_DAYS * 2.0 / 3.0))
    print(f"{'variant':<16}{'tail_net_toa[W/m2]':>20}{'steps_done':>12}{'diverged':>10}{'energy_pass':>12}")
    for variant, r in results.items():
        tail = r["tail_net_toa"]
        tail_str = f"{tail:+.2f}" if tail is not None else "N/A"
        ev = r["energy_verdict"]
        ev_str = str(ev["passed"]) if ev is not None else "N/A"
        print(f"{variant:<16}{tail_str:>20}{r['n_steps_completed']:>12}{str(r['diverged']):>10}{ev_str:>12}")

    summary_path = _os.path.join(_HERE, "toggle_ablation_sweep_summary.json")
    with open(summary_path, "w") as f:
        json.dump({v: dict(tail_net_toa=r["tail_net_toa"], diverged=r["diverged"],
                            n_steps_completed=r["n_steps_completed"],
                            energy_verdict=r["energy_verdict"])
                   for v, r in results.items()}, f, indent=2)
    print(f"\n요약 저장: {summary_path}")


if __name__ == "__main__":
    main()
