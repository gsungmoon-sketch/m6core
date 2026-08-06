"""scripts/stage4_analyze.py — stage4_smoke_result.json 사후분석: 해빙 면적/두께
궤적 + SNOWBALL 판정 근거 요약."""
import json

import numpy as np
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.dirname(_HERE)

with open(_os.path.join(_HERE, "stage4_smoke_result.json")) as f:
    out = json.load(f)

traj = out["traj"]
days = np.array([r["day"] for r in traj])

print("=== 궤적 요약 (300일) ===")
for key in [
    "sst_eq", "sst_pole_nh", "sst_pole_sh", "land_mean_t", "ocean_mean_t",
    "olr", "asr", "sea_ice_area_frac", "h_ice_max", "h_ice_mean_ocean",
]:
    vals = np.array([r[key] for r in traj])
    print(f"{key:20s} start={vals[0]:9.4f} end={vals[-1]:9.4f} min={vals.min():9.4f} max={vals.max():9.4f}")

print("\n=== 해빙 형성 타이밍 ===")
ice_frac = np.array([r["sea_ice_area_frac"] for r in traj])
first_ice_day = days[ice_frac > 0.0][0] if (ice_frac > 0.0).any() else None
print(f"첫 결빙 관측일: day={first_ice_day}")
print(f"day300 결빙 해양면적비: {ice_frac[-1]:.4f}, h_ice_max={out['traj'][-1]['h_ice_max']:.3f}m "
      f"(NUM_REGULARIZERS.H_ICE_MAX_M=27.3m 대비 {out['traj'][-1]['h_ice_max']/27.3*100:.1f}%)")

print("\n=== 마지막 절반(150~300일) 평균 ===")
half = len(traj) // 2
for key in ["sst_eq", "sst_pole_nh", "sst_pole_sh", "sea_ice_area_frac", "h_ice_max"]:
    vals = np.array([r[key] for r in traj[half:]])
    print(f"{key:20s} mean={vals.mean():9.4f} std={vals.std():9.4f}")

print("\n=== SNOWBALL 게이트 판정 ===")
print(json.dumps(out["snowball_verdict"], indent=2, ensure_ascii=False))
print(f"\n완료 스텝 {out['n_steps_completed']}, 경과 {out['elapsed_s']:.1f}s "
      f"({out['elapsed_s']/out['n_steps_completed']*1000:.2f} ms/step)")

if out.get("final_h_ice_field") is not None:
    lat_deg = np.array(out["lat_deg"])
    h_ice = np.array(out["final_h_ice_field"])  # (J,I)
    land_mask = np.array(out["land_mask"], dtype=bool)
    ocean = ~land_mask
    zonal_h = np.where(ocean, h_ice, np.nan)
    zonal_mean = np.nanmean(zonal_h, axis=1)
    order = np.argsort(lat_deg)
    print("\n=== day300 zonal-mean h_ice(해양전용) vs 위도 ===")
    for la, hv in zip(lat_deg[order], zonal_mean[order]):
        if np.isnan(hv):
            continue
        bar = "#" * int(min(hv * 3, 60))
        print(f"  {la:7.1f}deg  {hv:6.3f}m  {bar}")
