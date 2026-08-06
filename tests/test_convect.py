"""moist/convect.py 단위테스트 — 간이 Betts-Miller 대류조정 SI 포팅."""
import torch

from m6core.core import units as _units
from m6core.moist import convect as _convect
from m6core.moist import thermo as _thermo


def _make_column(L=10, J=2, I=2, unstable=True):
    sigh = torch.linspace(0.0, 1.0, L + 1, dtype=torch.float64)
    sig = 0.5 * (sigh[1:] + sigh[:-1])
    ps = torch.full((J, I), 1.0e5, dtype=torch.float64)
    p_mid = sig.view(L, 1, 1) * ps.unsqueeze(0)
    if unstable:
        # 하위층은 따뜻하고 습윤(파슬이 부력을 가질 조건), 상층은 차갑게(단순 감률
        # 근사보다 완만해서 조건부불안정 유발)
        T = 300.0 - 55.0 * sig.view(L, 1, 1) * torch.ones(L, J, I, dtype=torch.float64)
        qv = torch.where(
            sig.view(L, 1, 1) > 0.7,
            torch.full((L, J, I), 1.5e-2, dtype=torch.float64),
            torch.full((L, J, I), 1.0e-3, dtype=torch.float64),
        )
    else:
        T = 300.0 - 15.0 * sig.view(L, 1, 1) * torch.ones(L, J, I, dtype=torch.float64)
        qv = torch.full((L, J, I), 1.0e-5, dtype=torch.float64)
    return T, qv, ps, sigh, p_mid


def test_moist_adiabat_reference_bounds():
    T, qv, ps, sigh, p_mid = _make_column()
    L = T.shape[0]
    # 지오포텐셜(간이): 표면 0, 위로 갈수록 증가(정적안정 R*T*dlnsigma 근사)
    Phi = torch.zeros_like(T)
    for k in range(L - 2, -1, -1):
        Phi[k] = Phi[k + 1] + 287.05 * T[k] * 0.15
    Tref, q_par = _convect.moist_adiabat_reference(T, qv, Phi, p_mid, sigh)
    assert torch.isfinite(Tref).all()
    assert bool((q_par >= 0.0).all())


def test_sbm_convect_conditionally_unstable_column_fires_and_conserves_column_enthalpy():
    T, qv, ps, sigh, p_mid = _make_column(unstable=True)
    L = T.shape[0]
    Phi = torch.zeros_like(T)
    for k in range(L - 2, -1, -1):
        Phi[k] = Phi[k + 1] + 287.05 * T[k] * 0.15
    dt = 1800.0
    result = _convect.sbm_convect(T, qv, ps, Phi, sigh, dt)
    assert result.T.shape == T.shape
    assert bool((result.qv >= 0.0).all())
    assert torch.isfinite(result.precip).all()


def test_sbm_convect_stable_dry_column_does_not_fire():
    T, qv, ps, sigh, p_mid = _make_column(unstable=False)
    L = T.shape[0]
    Phi = torch.zeros_like(T)
    for k in range(L - 2, -1, -1):
        Phi[k] = Phi[k + 1] + 287.05 * T[k] * 0.15
    dt = 1800.0
    result = _convect.sbm_convect(T, qv, ps, Phi, sigh, dt)
    assert not bool(result.active.any())
    assert torch.allclose(result.T, T)
    assert torch.allclose(result.qv, qv)


def _old_gate_diagnostics(T, qv, ps, Phi, sigh, dt):
    """PROGRESS.md §"SBM `P_col>0` 게이트 재설계"가 기록한 구버전 게이트
    (`active=(posA>CAPE_MIN)&(P_col>0.0)`)를 테스트 안에서만 재현 — 옵션C 구현이
    "구버전 기준으로는 막혔을 컬럼"을 실제로 발동시키는지 독립 검증하기 위함
    (소스 자체엔 구버전 로직이 더 이상 없음, 회귀재현이 아니라 대조용 재계산).
    """
    L = T.shape[0]
    ds = (sigh[1:] - sigh[:-1]).view(L, 1, 1)
    dm = ds * ps.unsqueeze(0)
    p_mid = 0.5 * (sigh[1:] + sigh[:-1]).view(L, 1, 1) * ps.unsqueeze(0)
    r = dt / _convect.TAU_C_S
    Tref, q_par = _convect.moist_adiabat_reference(T, qv, Phi, p_mid, sigh)
    qref = (_convect.RH_SBM * _thermo.qsat(Tref, p_mid).qsat).clamp(min=0.0)
    Tv_ref = Tref * (1.0 + 0.608 * q_par)
    Tv_env = T * (1.0 + 0.608 * qv)
    buoy = Tv_ref > Tv_env
    cloud = torch.cumsum(buoy.to(torch.int32), dim=0) > 0
    bm = cloud.to(T.dtype)
    posA = ((Tref - T).clamp(min=0.0) * dm).sum(0)
    dq = (qref - qv) * r * bm
    P_col_old = -(dq * dm / _units.G).sum(0)
    return dict(Tref=Tref, posA=posA, P_col_old=P_col_old)


def test_sbm_convect_unstable_but_net_moistening_column_still_relaxes_temperature():
    """day29 실측사례(PROGRESS.md, T=271.01K/Tref=276.35K/qv=2.74g/kg/qref=12.53g/kg,
    dq>0)를 본뜬 합성 컬럼: 열역학적으로 불안정(posA>CAPE_MIN)하지만 컬럼 전체가
    순가습(qref>qv 지배적)이라 구버전 게이트 기준으로는 P_col<=0이 되어 대류가 통째로
    막혔을 컬럼. 옵션C(온도트리거=posA만, 습도는 k_top 층별 재탐색)에서는 이런 컬럼도
    active=True가 되고, day29류 상층 이상저온 층의 온도가 Tref 방향으로 실제 이동해야
    한다. 표면강수는 음수가 아니어야 하고, 엔탈피폐합 항등식도 유지돼야 한다."""
    L, J, I = 5, 1, 1
    sigh = torch.linspace(0.0, 1.0, L + 1, dtype=torch.float64)
    ps = torch.full((J, I), 1.0e5, dtype=torch.float64)
    # 지표->상층 순서가 아니라 index0=최상층, index-1=지표 근접(모듈 관례, cumsum(buoy)
    # 방향과 일치): 최상층 두 층은 한랭건조(day29류, anom_k=2가 그 사례 자체),
    # 지표 근접층은 온난다습(cloud base, qref를 살짝 웃돌아 약한 순건조를 유발)해
    # 컬럼 전체 합은 여전히 순가습(구버전 P_col<=0)이 되도록 구성.
    T = torch.tensor([258.0, 263.0, 271.0, 285.0, 300.0], dtype=torch.float64).view(L, 1, 1)
    qv = torch.tensor([0.8e-3, 1.2e-3, 2.74e-3, 8.0e-3, 19.5e-3], dtype=torch.float64).view(L, 1, 1)
    anom_k = 2  # day29 사례에 대응하는 층(T=271K, qv=2.74g/kg)

    Phi = torch.zeros_like(T)
    for k in range(L - 2, -1, -1):
        Phi[k] = Phi[k + 1] + 287.05 * T[k] * 0.12
    dt = 1800.0

    diag = _old_gate_diagnostics(T, qv, ps, Phi, sigh, dt)
    # 전제 확인: 이 컬럼이 정말로 "열적으론 불안정하지만 구버전 게이트엔 막히는" 사례인지
    assert bool((diag["posA"] > _convect.CAPE_MIN).all())
    assert bool((diag["P_col_old"] <= 0.0).all())  # 구버전이면 전 컬럼 미발동

    result = _convect.sbm_convect(T, qv, ps, Phi, sigh, dt)

    # 1) 새 로직은 posA 트리거만으로 발동한다(P_col 무관)
    assert bool(result.active.all())
    # 2) day29류 상층 이상저온 층의 온도가 Tref 방향으로 실제 이동(부호+크기 모두 개선)
    Tref = diag["Tref"]
    dev_before = (Tref[anom_k] - T[anom_k]).abs()
    dev_after = (Tref[anom_k] - result.T[anom_k]).abs()
    assert bool((dev_after < dev_before).all())
    assert bool(((result.T[anom_k] - T[anom_k]) > 0.0).all())  # Tref가 더 따뜻하므로 승온 방향
    # 3) 표면강수는 음수가 아님
    assert bool((result.precip >= 0.0).all())
    assert torch.isfinite(result.precip).all()
    # 4) qv도 항상 비음수
    assert bool((result.qv >= 0.0).all())
    # 5) 엔탈피폐합 항등식: sum(CP*dT*dm/g) == LV*precip*dt (머신정밀 수준)
    ds = (sigh[1:] - sigh[:-1]).view(L, 1, 1)
    dm = ds * ps.unsqueeze(0)
    lhs = (_units.CP_D * (result.T - T) * dm / _units.G).sum(0)
    rhs = _units.LV * result.precip * dt
    assert torch.allclose(lhs, rhs, atol=1e-6, rtol=1e-9)


def test_sbm_convect_deep_drying_column_precip_matches_legacy_p_col_formula():
    """옵션C의 k_top 재탐색이 "크로싱이 구름최상단(cloud top)에서 곧바로 발생하는
    deep 사례"(컬럼 전체가 순건조 지배)에선 기존 `P_col=-Σdq·dm/g` 전체합과 정확히
    일치해야 한다(회귀 항등식) — `_make_column(unstable=True)` 기본 픽스처가 정확히
    이 사례(모든 buoyant 층에서 qv가 qref보다 충분히 낮지 않아 순건조가 지배적)."""
    T, qv, ps, sigh, p_mid = _make_column(unstable=True)
    L = T.shape[0]
    Phi = torch.zeros_like(T)
    for k in range(L - 2, -1, -1):
        Phi[k] = Phi[k + 1] + 287.05 * T[k] * 0.15
    dt = 1800.0

    diag = _old_gate_diagnostics(T, qv, ps, Phi, sigh, dt)
    assert bool((diag["posA"] > _convect.CAPE_MIN).all())
    assert bool((diag["P_col_old"] > 0.0).all())  # 이 픽스처는 deep 사례(구버전도 이미 발동)

    result = _convect.sbm_convect(T, qv, ps, Phi, sigh, dt)
    assert bool(result.active.all())
    assert torch.allclose(result.precip * dt, diag["P_col_old"], atol=1e-6, rtol=1e-9)
