"""scripts/stage3_smoke.py — Stage3 GPU 스모크런: T21, 200일, SNOWBALL 게이트 실제 적용.

계획서 검증기준(Stage3): ITCZ 형성·강수분포 정성정합 + 육지-해양 온도대비
정성정합 + 계절순환(겨울/여름 반구비대칭) 정성정합 + SNOWBALL 게이트를 실제
GPU 스모크런(N=21, 최소 100~200일)에 연결.

pytest 예산 밖(장기 GPU 런)이라 별도 스크립트로 실행하고 결과를 PROGRESS.md에
기록한다(Stage1/Stage2와 동일 관례).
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


def main():
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64)
    state = cs.init_state(cfg)
    sp = state.d.sp
    lat_deg = (sp.lat * 180.0 / math.pi).cpu().numpy()
    lon_deg = (sp.lon * 180.0 / math.pi).cpu().numpy()

    n_days = 200
    n_steps = int(n_days * 86400.0 / cfg.dt_seconds)
    log_every_steps = 48  # ~1일

    traj = []
    snapshots = []  # (day, precip_field numpy) 10일 간격

    t0 = time.time()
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
            )
            traj.append(rec)
            if i % (10 * log_every_steps) == 0:
                print(
                    f"day={day:6.1f} sst_eq={diag.sst_eq:6.2f} sst_pole_nh={diag.sst_pole_nh:6.2f} "
                    f"sst_pole_sh={diag.sst_pole_sh:6.2f} land_T={diag.land_mean_t:6.2f} "
                    f"ocean_T={diag.ocean_mean_t:6.2f} olr={diag.olr:6.1f} asr={diag.asr:6.1f} "
                    f"precip={rec['precip']:.3e} cf={diag.column_cloud_fraction:.3f}",
                    flush=True,
                )
        if i % (30 * log_every_steps) == 0:
            snapshots.append((state.t_seconds / 86400.0, diag.precip_field.detach().cpu().numpy().copy()))
        if not torch.isfinite(state.d.T).all() or not torch.isfinite(state.qv).all() or not torch.isfinite(state.Ts).all():
            print(f"!!! 발산(NaN/Inf) 감지 at step {i}, day {state.t_seconds/86400.0:.1f} — 중단")
            break

    elapsed = time.time() - t0
    print(f"완료: {i} steps, {elapsed:.1f}s ({elapsed/i*1000:.2f} ms/step)")

    # ---- SNOWBALL 게이트 (실제 적용) ----
    verdict = _gate.judge_snowball(traj)
    print("SNOWBALL 판정:", verdict)

    # ---- 마지막 스냅샷 정성진단 저장 ----
    out = dict(
        lat_deg=lat_deg.tolist(),
        lon_deg=lon_deg.tolist(),
        traj=traj,
        snowball_verdict=dict(
            flag=verdict.flag,
            sst_eq_min=verdict.sst_eq_min,
            sst_pole_min=verdict.sst_pole_min,
            rebound_detected=verdict.rebound_detected,
            is_snowball=verdict.is_snowball,
            detail=verdict.detail,
        ),
        land_mask=state.surf.land_mask.cpu().numpy().tolist(),
        final_precip_field=snapshots[-1][1].tolist() if snapshots else None,
        snapshot_days=[s[0] for s in snapshots],
        elapsed_s=elapsed,
        n_steps_completed=i,
    )
    out_path = _os.path.join(_HERE, "stage3_smoke_result.json")
    with open(out_path, "w") as f:
        json.dump(out, f)
    print("결과 저장:", out_path)


if __name__ == "__main__":
    main()
