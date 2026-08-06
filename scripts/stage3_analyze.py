"""scripts/stage3_analyze.py — stage3_smoke_result.json 사후분석: ITCZ/육지-해양대비/
계절순환 정성정합 판정 보조."""
import json
import math

import numpy as np
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.dirname(_HERE)

with open(_os.path.join(_HERE, "stage3_smoke_result.json")) as f:
    out = json.load(f)

lat_deg = np.array(out["lat_deg"])
traj = out["traj"]
days = np.array([r["day"] for r in traj])

print("=== 궤적 요약 ===")
print(f"기록점 {len(traj)}개, day {days.min():.1f}~{days.max():.1f}")
for key in ["sst_eq", "sst_pole_nh", "sst_pole_sh", "land_mean_t", "ocean_mean_t", "olr", "asr", "precip", "cf"]:
    vals = np.array([r[key] for r in traj])
    print(f"{key:14s} start={vals[0]:8.3f} end={vals[-1]:8.3f} min={vals.min():8.3f} max={vals.max():8.3f}")

print("\n=== 육지-해양 온도대비 (마지막 절반 평균) ===")
half = len(traj) // 2
land_t = np.array([r["land_mean_t"] for r in traj[half:]])
ocean_t = np.array([r["ocean_mean_t"] for r in traj[half:]])
print(f"land - ocean = {float((land_t - ocean_t).mean()):.2f} K (마지막 절반 평균)")

print("\n=== 계절 반구비대칭 (NH-SH 극지 SST 차) ===")
nh = np.array([r["sst_pole_nh"] for r in traj])
sh = np.array([r["sst_pole_sh"] for r in traj])
diff = nh - sh
print(f"day0: NH-SH={diff[0]:.2f}K, 마지막: NH-SH={diff[-1]:.2f}K")
print(f"NH-SH 차 최대(+)={diff.max():.2f}K @ day={days[diff.argmax()]:.0f}, 최소(-)={diff.min():.2f}K @ day={days[diff.argmin()]:.0f}")

if out.get("final_precip_field") is not None:
    precip = np.array(out["final_precip_field"])  # (J,I)
    zonal_precip = precip.mean(axis=1)
    print("\n=== ITCZ: 마지막 스냅샷 zonal-mean precip vs 위도 ===")
    order = np.argsort(lat_deg)
    lat_sorted = lat_deg[order]
    precip_sorted = zonal_precip[order]
    peak_idx = np.argmax(precip_sorted)
    print(f"zonal-mean precip 최댓값 위도: {lat_sorted[peak_idx]:.1f}도 (강수 {precip_sorted[peak_idx]:.4e} kg/m^2/s)")
    for la, pr in zip(lat_sorted, precip_sorted):
        bar = "#" * int(min(pr * 2e6, 60))
        print(f"  {la:7.1f}deg  {pr:.3e}  {bar}")

print("\n=== SNOWBALL 게이트 판정 ===")
print(json.dumps(out["snowball_verdict"], indent=2, ensure_ascii=False))
print(f"\n완료 스텝 {out['n_steps_completed']}, 경과 {out['elapsed_s']:.1f}s")
