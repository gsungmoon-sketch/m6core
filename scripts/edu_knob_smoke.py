"""scripts/edu_knob_smoke.py — Phase 0 교육노브 10종 T21 초단기 반응방향 스모크.

climate-edu PLAN.md §7(P0) 완료판정: "`toggle_ablation_sweep.py` 스타일 스모크에서
각 노브 반응 방향 확인". **CPU 전용·1모델일(48스텝)** — GPU는 ECS 캠페인 점유 중
이라 초단기만 허용(임무서 명시). 장기 평형 반응이 아니라 "노브가 배선돼 즉효
방향으로 반응하는가"(침묵 no-op 방지)를 본다.

판정 규칙: 각 변형에 (metric, 방향) 기대를 걸고 baseline과 비교. 방향 단언이
1일 시계에서 무의미한 노브(omega/t_day/obliquity/t_year)는 '상태 분기(diverged)'
로 판정(프로그노스틱 해시 불일치 = 배선 도달).
"""
import hashlib
import json
import os
import sys
import time

import torch

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
sys.path.insert(0, _ROOT)

from m6core.core import units as _units
from m6core.dycore import coupled_step as cs
from m6core.surface import seasonal as _seasonal

N_DAYS = 1.0
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "edu_knob_smoke_result.json")

# (overrides, 판정: (metric, cmp) 또는 "diverged")
VARIANTS: "dict[str, tuple[dict, object]]" = {
    "baseline": ({}, None),
    "s0_plus5pct": (dict(s0_toa=float(_units.S0_TOA) * 1.05), ("asr", ">")),
    "land_albedo_desert": (dict(land_albedo=0.32), ("asr", "<")),
    "ocean_albedo_020": (dict(ocean_albedo=0.20), ("asr", "<")),
    "h_ice_init_2m_50deg": (dict(h_ice_init_m=2.0, h_ice_init_lat_deg=50.0), ("sea_ice_area_frac", ">")),
    "ice_albedo_bright_with_init_ice": (
        dict(h_ice_init_m=2.0, h_ice_init_lat_deg=50.0, ice_albedo=0.65),
        ("asr", "<", "h_ice_init_2m_50deg"),  # 같은 초기빙 대비 밝은 빙 → ASR 감소
    ),
    # mld 판정은 **열대(|lat|<20°) 해양** 드리프트로 본다 — 전해양 |ΔTs|는 극지 결빙
    # 셀이 어는점에 고정되며(얕은 혼합층=더 빨리 결빙=더 일찍 고정) 오히려 줄어드는
    # 물리적 정합 반전이 있다(2026-08-06 1차 스모크 실측: 전해양 0.972 < 1.177인데
    # 열대만 보면 얕은 쪽이 확실히 크다). 결빙 없는 위도대의 열관성 직접효과만 판정.
    "mld_10m": (dict(mld_m=10.0), ("tropic_drift_k", ">")),
    "omega_x2_day_half": (dict(omega=2.0 * float(_units.OMEGA), t_day_s=43200.0), "diverged"),
    "obliquity_45": (dict(obliquity_deg=45.0), "diverged"),
    "t_year_div10": (dict(t_year_s=float(_seasonal.T_YEAR_S) / 10.0), "diverged"),
    "eccentricity_03_peri0": (dict(eccentricity=0.3, perihelion_doy=0.0), ("asr", ">")),
}


def state_hash(st):
    h = hashlib.sha256()
    for t in (st.d.zeta, st.d.delta, st.d.T, st.d.q, st.qv, st.Ts, st.h_ice):
        h.update(t.detach().cpu().numpy().tobytes())
    return h.hexdigest()


def run_variant(overrides: dict) -> dict:
    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev="cpu", dtype=torch.float64, **overrides)
    st = cs.init_state(cfg)
    ts0 = st.Ts.clone()
    ocean = ~st.surf.land_mask
    lat_deg = st.d.sp.lat * 180.0 / torch.pi
    tropic_ocean = (lat_deg.abs() < 20.0).view(-1, 1).expand_as(ocean) & ocean
    n_steps = int(N_DAYS * 86400.0 / cfg.dt_seconds)
    t0 = time.time()
    diag = None
    for i in range(1, n_steps + 1):
        st, diag = cs.step(st, cfg, sync_diag=(i == n_steps))
    el = time.time() - t0
    return dict(
        asr=diag.asr,
        olr=diag.olr,
        sea_ice_area_frac=diag.sea_ice_area_frac,
        h_ice_mean_ocean=diag.h_ice_mean_ocean,
        ocean_mean_t=diag.ocean_mean_t,
        cf=diag.column_cloud_fraction,
        ocean_drift_k=float((st.Ts[ocean] - ts0[ocean]).abs().mean()),
        tropic_drift_k=float((st.Ts[tropic_ocean] - ts0[tropic_ocean]).abs().mean()),
        hash=state_hash(st),
        elapsed_s=round(el, 1),
        ms_per_step=round(el / n_steps * 1000.0, 1),
    )


def main():
    # 부분 실행: `--only name1,name2` — 기존 결과 JSON이 있으면 나머지 변형은 거기서
    # 재사용(장시간 CPU 재실행 회피, ECS 캠페인과 CPU 공유 배려). 판정은 항상 전 변형.
    only = None
    if "--only" in sys.argv:
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
    results = {}
    if only is not None and os.path.exists(OUT):
        with open(OUT) as f:
            results = json.load(f).get("results", {})
    for name, (ov, _exp) in VARIANTS.items():
        if only is not None and name not in only and name in results:
            continue
        print(f"=== {name} overrides={ov or '(baseline)'}", flush=True)
        results[name] = run_variant(ov)
        r = results[name]
        print(
            f"    asr={r['asr']:.2f} olr={r['olr']:.2f} ice={r['sea_ice_area_frac']:.4f} "
            f"drift={r['ocean_drift_k']:.4f}K ({r['ms_per_step']} ms/step)",
            flush=True,
        )

    verdicts = {}
    base = results["baseline"]
    for name, (_ov, exp) in VARIANTS.items():
        if exp is None:
            continue
        r = results[name]
        if exp == "diverged":
            ok = r["hash"] != base["hash"]
            detail = f"hash {'!=' if ok else '=='} baseline"
        else:
            metric, op = exp[0], exp[1]
            ref = results[exp[2]] if len(exp) > 2 else base
            a, b = r[metric], ref[metric]
            ok = a > b if op == ">" else a < b
            detail = f"{metric}: {a:.4f} {op} {b:.4f} (ref={'baseline' if len(exp) <= 2 else exp[2]})"
        verdicts[name] = {"pass": bool(ok), "detail": detail}
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)

    all_ok = all(v["pass"] for v in verdicts.values())
    out = {"n_days": N_DAYS, "results": results, "verdicts": verdicts, "all_pass": all_ok}
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(("ALL PASS" if all_ok else "SOME FAIL") + f" — saved {OUT}", flush=True)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
