"""scripts/stage4_ablation.py — ICE_ALBEDO/OHT_PEAK_PW 개별 어블레이션 GPU런.

배경: `scripts/stage4_smoke.py`의 300일 T21 스모크런(ICE_ALBEDO=0.70 되먹임 +
OHT_PEAK_PW=2.0 동시 적용)에서 SNOWBALL 게이트만 NORMAL이라는 이유로
ICE_ALBEDO를 ADOPTED로 승격했다가(2026-08-05), Stage5 독립검토에서 물수지/
에너지수지 게이트가 실궤적에 한 번도 배선된 적이 없었다는 절차위반이 드러나
CANDIDATE로 되돌렸다(2026-08-06, `ocean_ice/seaice.py` ICE_ALBEDO ref 참고).
사후 적용 결과 에너지수지가 명백히 FAIL(day>=200 tail 평균 net TOA=-46.6
W/m^2)이었으나, ICE_ALBEDO와 OHT_PEAK_PW가 항상 번들로만 검증돼 어느 쪽
기여가 더 큰지 분리가 안 됐다 — 이 스크립트가 그 분리를 실행한다.

두 변형(둘 다 T21/N=21, dt=1800s, 나머지는 stage4_smoke.py와 동일 설정):
  - ``ice_only``: ICE_ALBEDO=0.70(기본, 되먹임 ON) 유지, OHT는 OFF(oht_enabled=
    False) — ICE_ALBEDO 단독 기여만 본다.
  - ``oht_only``: OHT_PEAK_PW=2.0(기본) 유지, ICE_ALBEDO를 OCEAN_ALBEDO(0.06)와
    동일값으로 중립화(모듈 전역 몽키패치, `ocean_ice/seaice.py` 임포트 시점
    이후 값 재대입 — `effective_surface_fields`는 매 스텝 모듈 전역 `ICE_ALBEDO`
    를 그대로 참조하므로 이 패치가 매 스텝 실제로 적용된다) — 해빙 열역학/
    증발효율 억제(BETA_ICE)는 그대로 두고 **알베도 되먹임만** 끈다(오케스트레이터
    지시 문구 그대로: "알베도 되먹임 없음").

예산 고려 300일 대신 200일로 줄인다(스핀업+tail-window 판정에 필요한 최소
길이는 유지 — ENERGY_TAIL_FRACTION_DEFAULT=1/3이면 day>=133.3이 tail, 기존
300일 런의 "day>=180 이후 정체" 관측과 비교 가능한 구간을 충분히 포함).

사용법: ``python3 stage4_ablation.py ice_only|oht_only``
"""
from __future__ import annotations

import json
import math
import sys
import time

import torch
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.dirname(_HERE)

sys.path.insert(0, _ROOT)

from m6core.dycore import coupled_step as cs
from m6core.core import smoke_gate as _gate
from m6core.ocean_ice import seaice as _seaice
from m6core.clouds import coupling as _coupling


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("ice_only", "oht_only"):
        print("사용법: python3 stage4_ablation.py ice_only|oht_only")
        sys.exit(1)
    variant = sys.argv[1]

    dev = "cuda" if torch.cuda.is_available() else "cpu"

    if variant == "ice_only":
        # ICE_ALBEDO 되먹임 ON(기본 0.70), OHT는 OFF.
        cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64,
                               ice_enabled=True, oht_enabled=False)
        note = f"ICE_ALBEDO={_seaice.ICE_ALBEDO}(기본, 되먹임 ON), OHT OFF"
    else:
        # ICE_ALBEDO를 OCEAN_ALBEDO와 동일값으로 중립화(알베도 되먹임 없음),
        # OHT_PEAK_PW=2.0(기본) ON. 몽키패치는 이 프로세스 안에서만 유효.
        ocean_albedo = float(_coupling.SURFACE_ALBEDO_OCEAN)
        _seaice.ICE_ALBEDO = ocean_albedo
        cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64,
                               ice_enabled=True, oht_enabled=True,
                               oht_peak_pw=cs._oht.OHT_PEAK_PW_DEFAULT)
        note = f"ICE_ALBEDO 중립화={_seaice.ICE_ALBEDO}(=OCEAN_ALBEDO, 되먹임 OFF), OHT ON(peak_pw={cfg.oht_peak_pw})"

    print(f"=== 어블레이션 변형: {variant} — {note} ===", flush=True)

    state = cs.init_state(cfg)
    sp = state.d.sp
    lat_deg = (sp.lat * 180.0 / math.pi).cpu().numpy()
    lon_deg = (sp.lon * 180.0 / math.pi).cpu().numpy()

    n_days = 200  # 예산 고려 300 -> 200일로 축소(모듈독스트링 참고)
    n_steps = int(n_days * 86400.0 / cfg.dt_seconds)
    log_every_steps = 48  # ~1일

    traj = []
    t0 = time.time()
    i = 0
    for i in range(1, n_steps + 1):
        state, diag = cs.step(state, cfg, sync_diag=(i % log_every_steps == 0 or i == 1))
        if i % log_every_steps == 0 or i == 1:
            day = state.t_seconds / 86400.0
            rec = dict(
                day=day,
                sst_eq=diag.sst_eq,
                sst_pole=diag.sst_pole,
                sst_pole_nh=diag.sst_pole_nh,
                sst_pole_sh=diag.sst_pole_sh,
                land_mean_t=diag.land_mean_t,
                ocean_mean_t=diag.ocean_mean_t,
                olr=diag.olr,
                asr=diag.asr,
                precip=diag.precip_conv + diag.precip_ls,
                evap=diag.evap,
                cf=diag.column_cloud_fraction,
                qv_max=diag.qv_max,
                t_lowest_max=diag.t_lowest_max,
                sea_ice_area_frac=diag.sea_ice_area_frac,
                h_ice_max=diag.h_ice_max,
                h_ice_mean_ocean=diag.h_ice_mean_ocean,
            )
            traj.append(rec)
            if i % (20 * log_every_steps) == 0:
                print(
                    f"[{variant}] day={day:6.1f} sst_eq={diag.sst_eq:6.2f} "
                    f"sst_pole_nh={diag.sst_pole_nh:6.2f} sst_pole_sh={diag.sst_pole_sh:6.2f} "
                    f"olr={diag.olr:6.1f} asr={diag.asr:6.1f} net={diag.asr-diag.olr:6.2f} "
                    f"ice_frac={diag.sea_ice_area_frac:.4f} h_ice_max={diag.h_ice_max:.3f}",
                    flush=True,
                )
        if not torch.isfinite(state.d.T).all() or not torch.isfinite(state.qv).all() or not torch.isfinite(state.Ts).all() or not torch.isfinite(state.h_ice).all():
            print(f"!!! [{variant}] 발산(NaN/Inf) 감지 at step {i}, day {state.t_seconds/86400.0:.1f} — 중단", flush=True)
            break

    elapsed = time.time() - t0
    print(f"[{variant}] 완료: {i} steps, {elapsed:.1f}s ({elapsed/i*1000:.2f} ms/step)", flush=True)

    snowball_verdict = _gate.judge_snowball(traj)
    water_verdict = _gate.judge_water_balance(traj)
    energy_verdict = _gate.judge_energy_balance(traj)
    print(f"[{variant}] SNOWBALL:", snowball_verdict, flush=True)
    print(f"[{variant}] WATER:", water_verdict, flush=True)
    print(f"[{variant}] ENERGY:", energy_verdict, flush=True)

    out = dict(
        variant=variant,
        note=note,
        lat_deg=lat_deg.tolist(),
        lon_deg=lon_deg.tolist(),
        traj=traj,
        snowball_verdict=dict(
            flag=snowball_verdict.flag,
            sst_eq_min=snowball_verdict.sst_eq_min,
            sst_pole_min=snowball_verdict.sst_pole_min,
            rebound_detected=snowball_verdict.rebound_detected,
            is_snowball=snowball_verdict.is_snowball,
            detail=snowball_verdict.detail,
        ),
        water_verdict=dict(
            passed=water_verdict.passed, value=water_verdict.value,
            threshold=water_verdict.threshold, detail=water_verdict.detail,
        ),
        energy_verdict=dict(
            passed=energy_verdict.passed, value=energy_verdict.value,
            threshold=energy_verdict.threshold, detail=energy_verdict.detail,
        ),
        elapsed_s=elapsed,
        n_steps_completed=i,
        n_days_requested=n_days,
    )
    out_path = _os.path.join(_HERE, f"stage4_ablation_{variant}_result.json")
    with open(out_path, "w") as f:
        json.dump(out, f)
    print(f"[{variant}] 결과 저장:", out_path, flush=True)


if __name__ == "__main__":
    main()
