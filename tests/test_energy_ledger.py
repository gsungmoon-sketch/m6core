"""문제B 에너지 장부 완성(2026-08-06) 회귀 테스트.

검증 대상(coupled_step.py §2b + si_solver.py 캡처):
  1) BL 마찰의 leapfrog 양 시간레벨 일관 적용(prev zeta/delta도 동일 fac 감쇠)
  2) BL 마찰 감쇠의 선형성(u,v가 정확히 층별 fac배) — 마찰열 닫힌형 소산식의 전제
  3) 하이퍼확산 KE 소산 캡처: 옵트인, 층별 전구적분 비음(Parseval), 기본 OFF는 None
  4) StepDiagnostics 신규 장부 필드(fric_heating_w_m2/lh_ice_excess_w_m2) 유한·비음
CPU 소형격자(N=8,L=4) 소수 스텝 — test_coupled_step.py와 동일 규약."""
from __future__ import annotations

import torch

import m6core.dycore.coupled_step as cs
from m6core.dycore.si_solver import SIDycore


def _cfg():
    return cs.Stage3Config(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)


def _spun_state(n_steps=3):
    cfg = _cfg()
    state = cs.init_state(cfg)
    for _ in range(n_steps):
        state, _ = cs.step(state, cfg, sync_diag=False)
    return state, cfg


def test_bl_friction_damps_both_time_levels_with_same_factor():
    state, cfg = _spun_state()
    d = state.d
    assert d._prev is not None
    z_c0, d_c0 = d.zeta.clone(), d.delta.clone()
    z_p0, d_p0 = d._prev[0].clone(), d._prev[1].clone()
    T_p0, q_p0 = d._prev[2].clone(), d._prev[3].clone()

    fac_r = cs._apply_bl_friction(d, cfg.dt_seconds)
    fac = fac_r.view(d.L, 1, 1).to(torch.complex128)

    assert torch.allclose(d.zeta, z_c0 * fac)
    assert torch.allclose(d.delta, d_c0 * fac)
    # prev도 같은 인자 — center-only(반강도 마찰 + 체인 비대칭)의 회귀 방지
    assert torch.allclose(d._prev[0], z_p0 * fac)
    assert torch.allclose(d._prev[1], d_p0 * fac)
    # T/q는 마찰과 무관 — 절대 건드리지 않는다
    assert torch.equal(d._prev[2], T_p0)
    assert torch.equal(d._prev[3], q_p0)
    # 감쇠 인자 자체의 형태: (L,), 0<fac<=1, 최하층이 가장 강한 감쇠
    assert fac_r.shape == (d.L,)
    assert float(fac_r.max()) <= 1.0 and float(fac_r.min()) > 0.0
    assert float(fac_r[-1]) <= float(fac_r[0])


def test_bl_friction_scales_grid_winds_linearly():
    """마찰열 닫힌형 0.5(u²+v²)(fac⁻²−1)의 전제: 그리드 u,v가 정확히 층별 fac배."""
    state, cfg = _spun_state()
    d = state.d
    _, _, _, _, u_pre, v_pre = d.to_grid()
    fac_r = cs._apply_bl_friction(d, cfg.dt_seconds)
    _, _, _, _, u_post, v_post = d.to_grid()
    fac3 = fac_r.view(d.L, 1, 1)
    assert torch.allclose(u_post, u_pre * fac3, atol=1e-12)
    assert torch.allclose(v_post, v_pre * fac3, atol=1e-12)
    # 셀단위 소산식 항등 검증: KE_pre - KE_post == 0.5(u_post²+v_post²)(fac⁻²−1)
    ke_loss = 0.5 * (u_pre**2 + v_pre**2) - 0.5 * (u_post**2 + v_post**2)
    ke_loss_closed = 0.5 * (u_post**2 + v_post**2) * (1.0 / fac3**2 - 1.0)
    assert torch.allclose(ke_loss, ke_loss_closed, atol=1e-12)


def test_hyper_damp_ke_capture_opt_in_and_nonneg_global():
    state, cfg = _spun_state()
    d = state.d
    assert d.tau_diff > 0
    # 기본 규약: coupled_step.step()이 켜둔 상태 — 직접 제어 확인을 위해 리셋
    d.capture_damp_ke = False
    d.step(cfg.dt_seconds)
    assert d.last_damp_ke is None  # OFF면 캡처 없음(순수 dycore 무영향)
    d.capture_damp_ke = True
    d.step(cfg.dt_seconds)
    ke = d.last_damp_ke
    assert ke is not None and ke.shape == (d.L, d.sp.J, d.sp.I)
    assert torch.isfinite(ke).all()
    # 감쇠는 스펙트럼 진폭 축소 — 층별 전구(면적가중) 적분은 비음(Parseval).
    # 국소 음값은 허용(∇⁴ 재배치).
    per_layer = d.sp.global_mean(ke)
    assert float(per_layer.min()) >= -1e-13


def test_step_diagnostics_ledger_fields_finite_and_sane():
    cfg = _cfg()
    state = cs.init_state(cfg)
    diag = None
    for _ in range(4):
        state, diag = cs.step(state, cfg, sync_diag=True)
    assert torch.isfinite(torch.tensor(diag.fric_heating_w_m2))
    assert torch.isfinite(torch.tensor(diag.lh_ice_excess_w_m2))
    # 얼음상 장부항은 정의상 비음((LS-LV)>0, qi>=0)
    assert diag.lh_ice_excess_w_m2 >= 0.0
    # 마찰열 재주입은 전구적으로 소산 환원 — 유의미한 음수는 배선 오류
    assert diag.fric_heating_w_m2 >= -1e-9
    # sync_diag=False면 NaN 플레이스홀더(기존 규약 유지)
    state, diag_ns = cs.step(state, cfg, sync_diag=False)
    assert diag_ns.fric_heating_w_m2 != diag_ns.fric_heating_w_m2
    assert diag_ns.lh_ice_excess_w_m2 != diag_ns.lh_ice_excess_w_m2
