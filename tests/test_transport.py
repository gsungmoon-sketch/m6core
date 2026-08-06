"""moist/transport.py 단위테스트 — 그리드공간 flux-form 트레이서 수송(수평 스펙트럴
발산연산자 재사용 + 연직 donor-cell + 질량중립 양수화)."""
import math

import torch

from m6core.dycore.harmonics import Spectral
from m6core.dycore.si_solver import SIDycore
from m6core.moist import transport as _transport


def test_positivity_fill_removes_negatives_and_conserves_mass():
    """실제 사용 맥락(비습장)처럼 대부분 양수이고 소수 격자점만 수치적 언더슈트로
    음수인 경우를 재현한다 — 양수질량이 음수질량보다 압도적으로 많아야 "빌려오기"로
    정확히 보존될 수 있다(순수 무작위 정규분포는 음수 총량이 양수 총량을 넘어설 수
    있어 질량중립 보정이 원리적으로 불가능한 경우가 생김 — spectral_moist.py 원본
    알고리즘도 이 경우 클립-only로 폴백하도록 설계돼 있고 이 포팅도 동일하다)."""
    sp = Spectral(N=10, dev="cpu")
    q = torch.full((sp.J, sp.I), 1.0e-3, dtype=torch.float64)
    q[0, 0] = -1.0e-5  # 소수 언더슈트
    q[1, 3] = -2.0e-5
    total_before = (q * sp.w.view(-1, 1)).sum()
    q_filled = _transport.positivity_fill(q, sp.w)
    assert bool((q_filled >= -1e-12).all())
    total_after = (q_filled * sp.w.view(-1, 1)).sum()
    assert abs(float(total_before) - float(total_after)) < 1e-8 * (abs(float(total_before)) + 1e-12)


def test_vertical_mass_flux_zero_at_boundaries():
    d = SIDycore(N=10, L=6, dev="cpu")
    d.set_rest(300.0)
    sp = d.sp
    zg, dg, Tg, lnps_g, u, v = d.to_grid()
    ps = d.ps_of(lnps_g)
    qx, qy = sp.grad_grid(d.q)
    vgradq = u * qx.unsqueeze(0) + v * qy.unsqueeze(0)
    Cdot = _transport.vertical_mass_flux(d.dsig, d.sigh, ps, dg, vgradq)
    assert torch.allclose(Cdot[0], torch.zeros_like(Cdot[0]), atol=1e-10)
    assert torch.allclose(Cdot[-1], torch.zeros_like(Cdot[-1]), atol=1e-10)


def test_step_tracer_conserves_global_mass_no_sources_solid_body_flow():
    """고체회전(순수 이류, 발산 0) 하에서 트레이서 전지구 질량(ps*qv 적분)이
    수송 한 스텝 후에도 거의 보존돼야 한다(수치오차 수준)."""
    d = SIDycore(N=10, L=4, dev="cpu")
    sp = d.sp
    U0 = 15.0
    u = U0 * sp.cosphi.view(1, -1, 1) * torch.ones(d.L, sp.J, sp.I, dtype=sp.dtype)
    v = torch.zeros_like(u)
    d.zeta, d.delta = sp.uv_to_vortdiv(u, v)
    d.T = torch.zeros_like(d.T)
    d.T[:, 0, 0] = 300.0 * math.sqrt(2.0)
    d.q = torch.zeros_like(d.q)
    d.Tref = torch.full((d.L,), 300.0, dtype=d.dtype)
    d._Bmat = None

    zg, dg, Tg, lnps_g, ug, vg = d.to_grid()
    ps = d.ps_of(lnps_g)
    qx, qy = sp.grad_grid(d.q)
    vgradq = ug * qx.unsqueeze(0) + vg * qy.unsqueeze(0)

    qv0 = 1.0e-3 + 5.0e-4 * torch.cos(sp.lat).view(1, -1, 1) * torch.ones(d.L, sp.J, sp.I, dtype=sp.dtype)
    mass0 = (ps.unsqueeze(0) * qv0 * d._ds).sum(0)
    mass0_total = float((mass0 * sp.w.view(-1, 1)).sum())

    result = _transport.step_tracer(
        sp,
        qv0,
        ps_old=ps,
        ps_new=ps,
        u=ug,
        v=vg,
        dg=dg,
        vgradq=vgradq,
        dsig=d.dsig,
        sigh=d.sigh,
        dt=600.0,
    )
    mass1 = (ps.unsqueeze(0) * result.qv * d._ds).sum(0)
    mass1_total = float((mass1 * sp.w.view(-1, 1)).sum())
    rel_drift = abs(mass1_total - mass0_total) / abs(mass0_total)
    assert rel_drift < 1e-6


def test_step_tracer_stays_nonnegative():
    d = SIDycore(N=10, L=4, dev="cpu")
    d.set_rest(300.0)
    sp = d.sp
    zg, dg, Tg, lnps_g, u, v = d.to_grid()
    ps = d.ps_of(lnps_g)
    qx, qy = sp.grad_grid(d.q)
    vgradq = u * qx.unsqueeze(0) + v * qy.unsqueeze(0)
    qv0 = torch.full((d.L, sp.J, sp.I), 1.0e-4, dtype=torch.float64)
    result = _transport.step_tracer(
        sp, qv0, ps_old=ps, ps_new=ps, u=u, v=v, dg=dg, vgradq=vgradq, dsig=d.dsig, sigh=d.sigh, dt=1800.0
    )
    assert bool((result.qv >= 0.0).all())
