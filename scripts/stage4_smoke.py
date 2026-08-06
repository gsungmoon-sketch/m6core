"""scripts/stage4_smoke.py — Stage4 GPU 스모크런: T21, 300일, 진짜 빙-알베도
되먹임 하의 SNOWBALL 게이트 실제 적용.

계획서 Stage4 검증기준 + 오케스트레이터 지시(작업항목 4): "극지붕괴 게이트
완전판 실행 — 최소 200일, 가능하면 300일 이상. Stage3의 NORMAL 판정이
되먹임 완성 후에도 유지되는지, 혹은 되먹임이 생기니 실제로 불안정해지는지
확인, 결과는 있는 그대로 정직하게 보고."

stage3_smoke.py와 동일 관례(pytest 예산 밖, 별도 스크립트+PROGRESS.md 기록).
Stage4 추가: sea_ice_area_frac/h_ice_max/h_ice_mean_ocean 궤적 로그.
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

    n_days = 300
    n_steps = int(n_days * 86400.0 / cfg.dt_seconds)
    log_every_steps = 48  # ~1일

    traj = []
    snapshots = []  # (day, precip_field, h_ice_field) 30일 간격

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
            if i % (10 * log_every_steps) == 0:
                print(
                    f"day={day:6.1f} sst_eq={diag.sst_eq:6.2f} sst_pole_nh={diag.sst_pole_nh:6.2f} "
                    f"sst_pole_sh={diag.sst_pole_sh:6.2f} land_T={diag.land_mean_t:6.2f} "
                    f"ocean_T={diag.ocean_mean_t:6.2f} olr={diag.olr:6.1f} asr={diag.asr:6.1f} "
                    f"ice_frac={diag.sea_ice_area_frac:.4f} h_ice_max={diag.h_ice_max:.3f} "
                    f"precip={rec['precip']:.3e} cf={diag.column_cloud_fraction:.3f}",
                    flush=True,
                )
        if i % (30 * log_every_steps) == 0:
            snapshots.append((
                state.t_seconds / 86400.0,
                diag.precip_field.detach().cpu().numpy().copy(),
                state.h_ice.detach().cpu().numpy().copy(),
            ))
        if not torch.isfinite(state.d.T).all() or not torch.isfinite(state.qv).all() or not torch.isfinite(state.Ts).all() or not torch.isfinite(state.h_ice).all():
            print(f"!!! 발산(NaN/Inf) 감지 at step {i}, day {state.t_seconds/86400.0:.1f} — 중단")
            break

    elapsed = time.time() - t0
    print(f"완료: {i} steps, {elapsed:.1f}s ({elapsed/i*1000:.2f} ms/step)")

    # ---- 3게이트 전부 실궤적에 배선(SNOWBALL/물수지/에너지수지) ----
    # 2026-08-06 Stage5 독립검토 수정: 이전엔 SNOWBALL만 여기서 계산·저장되고
    # judge_water_balance/judge_energy_balance는 코드에 구현·단위테스트까지
    # 됐음에도 이 표준 러너에 한 번도 배선된 적이 없었다(절차위반 — 계획서
    # §Stage0이 요구하는 "3개 게이트 전부"가 실제로는 SNOWBALL 1개만 실행되고
    # 있었다는 뜻, ocean_ice/seaice.py ICE_ALBEDO ref 참고). 이제부터 모든
    # stage4_smoke 런은 3게이트 판정을 전부 계산·출력·저장한다.
    verdict = _gate.judge_snowball(traj)
    water_verdict = _gate.judge_water_balance(traj)
    energy_verdict = _gate.judge_energy_balance(traj)
    print("SNOWBALL 판정:", verdict)
    print("WATER   판정:", water_verdict)
    print("ENERGY  판정:", energy_verdict)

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
        water_verdict=dict(
            passed=water_verdict.passed,
            value=water_verdict.value,
            threshold=water_verdict.threshold,
            detail=water_verdict.detail,
        ),
        energy_verdict=dict(
            passed=energy_verdict.passed,
            value=energy_verdict.value,
            threshold=energy_verdict.threshold,
            detail=energy_verdict.detail,
        ),
        land_mask=state.surf.land_mask.cpu().numpy().tolist(),
        final_precip_field=snapshots[-1][1].tolist() if snapshots else None,
        final_h_ice_field=snapshots[-1][2].tolist() if snapshots else None,
        snapshot_days=[s[0] for s in snapshots],
        elapsed_s=elapsed,
        n_steps_completed=i,
        n_days_requested=n_days,
    )
    out_path = _os.path.join(_HERE, "stage4_smoke_result.json")
    with open(out_path, "w") as f:
        json.dump(out, f)
    print("결과 저장:", out_path)


if __name__ == "__main__":
    main()
