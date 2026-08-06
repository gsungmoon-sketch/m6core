"""dycore/coupled_step.py 통합테스트 — Stage1+2+3 전체 결합 3D 스텝.

CPU/소형격자(N=10,L=6)에서 소수 스텝만 돌려 배선 자체(shape/발산 없음/기본
물리부호)를 확인한다. 장기 GPU 스모크런(150~200일, ITCZ/land-sea/계절순환/
SNOWBALL 게이트)은 pytest 예산 밖이라 PROGRESS.md/오케스트레이터 보고서에
결과를 기록한다(Stage1/Stage2가 남긴 관례와 동일).
"""
import math

import torch

from m6core.dycore import coupled_step as cs
from m6core.core import smoke_gate as _gate


def _cfg(dev="cpu"):
    return cs.Stage3Config(N=8, L=4, dt_seconds=1800.0, dev=dev, dtype=torch.float64)


def test_init_state_shapes():
    cfg = _cfg()
    state = cs.init_state(cfg)
    sp = state.d.sp
    assert state.qv.shape == (cfg.L, sp.J, sp.I)
    assert state.Ts.shape == (sp.J, sp.I)
    assert state.surf.land_mask.shape == (sp.J, sp.I)


def test_step_runs_without_nan_or_inf():
    cfg = _cfg()
    state = cs.init_state(cfg)
    for _ in range(5):
        state, diag = cs.step(state, cfg)
        assert torch.isfinite(state.d.T).all()
        assert torch.isfinite(state.qv).all()
        assert torch.isfinite(state.Ts).all()
        assert math.isfinite(diag.olr) and math.isfinite(diag.asr)


def test_step_keeps_qv_nonnegative_and_ts_physical():
    cfg = _cfg()
    state = cs.init_state(cfg)
    for _ in range(10):
        state, diag = cs.step(state, cfg)
    assert bool((state.qv >= 0.0).all())
    assert bool((state.Ts > 150.0).all()) and bool((state.Ts < 400.0).all())


def test_step_diagnostics_energy_fluxes_are_bounded():
    cfg = _cfg()
    state = cs.init_state(cfg)
    for _ in range(5):
        state, diag = cs.step(state, cfg)
    assert 0.0 <= diag.olr < 2000.0
    assert -100.0 <= diag.asr < 2000.0
    assert 0.0 <= diag.column_cloud_fraction <= 1.0


def test_default_toggles_bit_identical_to_explicit_defaults():
    """2026-08-06 구조요소 디버그/어블레이션 토글 추가(diurnal_cycle_enabled/
    seasonal_cycle_enabled/land_enabled/wind_scale) — 기본값(전부 True/1.0)일 때
    기존 동작과 100% 동일해야 한다(회귀 금지). 새 필드를 아예 안 주는 cfg와
    명시적으로 기본값과 같은 값을 주는 cfg가 20스텝 뒤 완전히 동일한 상태인지
    수치비교로 확인한다(두 branch가 실제로 같은 코드경로를 타는지 보장)."""
    cfg_implicit = _cfg()
    cfg_explicit = cs.Stage3Config(
        N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64,
        diurnal_cycle_enabled=True, seasonal_cycle_enabled=True,
        land_enabled=True, wind_scale=1.0,
    )
    state_a = cs.init_state(cfg_implicit)
    state_b = cs.init_state(cfg_explicit)
    for _ in range(20):
        state_a, diag_a = cs.step(state_a, cfg_implicit)
        state_b, diag_b = cs.step(state_b, cfg_explicit)
    assert torch.equal(state_a.d.T, state_b.d.T)
    assert torch.equal(state_a.qv, state_b.qv)
    assert torch.equal(state_a.Ts, state_b.Ts)
    assert torch.equal(state_a.h_ice, state_b.h_ice)
    assert diag_a.olr == diag_b.olr and diag_a.asr == diag_b.asr


def test_land_enabled_false_forces_aquaplanet():
    cfg = cs.Stage3Config(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64,
                           land_enabled=False)
    state = cs.init_state(cfg)
    assert not bool(state.surf.land_mask.any())
    # q_oht도 land_mask=전해양이면 ocean_mask=~land_mask=전부 True로 구성돼야 함
    # (build_qflux_field가 육지만 0으로 마스킹하므로, 전해양이면 마스킹 대상이 없음).
    state, diag = cs.step(state, cfg)
    assert torch.isfinite(state.Ts).all()
    assert math.isnan(diag.land_mean_t)  # 육지 셀이 하나도 없으므로 land_mean_t는 정의상 NaN


def test_toggles_individually_change_trajectory_and_stay_finite():
    """각 토글을 개별로 끄면(1) 발산하지 않고(2) 기본(전부 ON) 궤적과 실제로
    달라져야 한다(배선됐다는 증거 — 조용한 no-op이면 이 테스트가 실패한다)."""
    base_cfg = _cfg()
    base_state = cs.init_state(base_cfg)
    for _ in range(8):
        base_state, base_diag = cs.step(base_state, base_cfg)

    variants = dict(
        diurnal_cycle_enabled=False,
        seasonal_cycle_enabled=False,
        land_enabled=False,
        wind_scale=0.0,
    )
    for field, off_value in variants.items():
        kwargs = {field: off_value}
        cfg = cs.Stage3Config(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64, **kwargs)
        state = cs.init_state(cfg)
        for _ in range(8):
            state, diag = cs.step(state, cfg)
        assert torch.isfinite(state.d.T).all(), f"{field}=off 발산(T)"
        assert torch.isfinite(state.qv).all(), f"{field}=off 발산(qv)"
        assert torch.isfinite(state.Ts).all(), f"{field}=off 발산(Ts)"
        assert not torch.equal(state.Ts, base_state.Ts), f"{field}=off인데 기본궤적과 완전동일 — 배선 누락 의심"


def test_snowball_gate_wires_to_synthetic_healthy_trajectory():
    """실제 200일 GPU 스모크런은 PROGRESS.md에 기록(pytest 예산 밖) — 여기서는
    `dycore.coupled_step.step()`이 반환하는 `StepDiagnostics.sst_eq/sst_pole`
    스키마가 `core.smoke_gate.judge_snowball`이 기대하는 dict-of-array 스키마와
    실제로 호환되는지(배선 자체)를 짧은 궤적으로 검증한다."""
    cfg = _cfg()
    state = cs.init_state(cfg)
    traj = {"day": [], "sst_eq": [], "sst_pole": []}
    for i in range(6):
        state, diag = cs.step(state, cfg)
        traj["day"].append(state.t_seconds / 86400.0)
        traj["sst_eq"].append(diag.sst_eq)
        traj["sst_pole"].append(diag.sst_pole)
    verdict = _gate.judge_snowball(traj)
    assert verdict.flag in ("NORMAL", "SEASONAL_FALSE_POSITIVE", "POLAR_COLLAPSE", "GLOBAL_COLLAPSE")
