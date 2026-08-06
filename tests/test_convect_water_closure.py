"""sbm_convect 물폐합 항등식 테스트 — 문제B 주범(대류 수증기 무단주입) 재발 방지.

PROGRESS.md 문제B 조사(2026-08-06)가 확정한 주범: 옵션C 경로에서 keep영역 합이
순가습인 컬럼은 precip만 0으로 클램프되고 dq_kept 가습은 그대로 적용돼 수증기가
무에서 주입됐다(전구 LV환산 +13.19 W/m^2). 수정(물보존 재정규화 β=P_dry/P_moist,
Frierson 2007 shallow 동형) 후에는 **모든 컬럼**에서 스텝 내 항등식

    Σ_l (qv_new - qv)_l · dm_l / g  +  precip · dt  =  0   (증발 없는 대류 스텝)

이 FP 반올림 이내로 성립해야 한다. 이 파일이 그 항등식의 상시 게이트다.
"""
import torch

from m6core.core import units as _units
from m6core.moist import convect as _convect
from m6core.moist import thermo as _thermo


def _closure_residual(T, qv, ps, sigh, result, dt):
    """컬럼별 물폐합 잔차 (kg/m^2, per step). 0이어야 함."""
    L = T.shape[0]
    ds = (sigh[1:] - sigh[:-1]).view(L, 1, 1)
    dm_kg = ds * ps.unsqueeze(0) / _units.G  # kg/m^2
    return ((result.qv - qv) * dm_kg).sum(0) + result.precip * dt


def _keep_region_budget(T, qv, ps, Phi, sigh, dt):
    """sbm_convect 옵션C 내부 산식(트리거/k_top/s)을 테스트 안에서 재현해 keep영역의
    건조화 총량 P_dry, 가습 총량 P_moist를 반환 — 픽스처가 정말 β=P_dry/P_moist<1
    재정규화 경로(구현 전 코드라면 물이 새는 경로)를 밟는지 독립 검증용."""
    L = T.shape[0]
    ds = (sigh[1:] - sigh[:-1]).view(L, 1, 1)
    dm = ds * ps.unsqueeze(0)
    p_mid = 0.5 * (sigh[1:] + sigh[:-1]).view(L, 1, 1) * ps.unsqueeze(0)
    r = dt / _convect.TAU_C_S
    Tref, q_par = _convect.moist_adiabat_reference(T, qv, Phi, p_mid, sigh)
    qref = (_convect.RH_SBM * _thermo.qsat(Tref, p_mid).qsat).clamp(min=0.0)
    Tv_ref = Tref * (1.0 + 0.608 * q_par)
    Tv_env = T * (1.0 + 0.608 * qv)
    cloud = torch.cumsum((Tv_ref > Tv_env).to(torch.int32), dim=0) > 0
    dq = (qref - qv) * r * cloud.to(T.dtype)
    s = -dq * dm / _units.G
    S = torch.cumsum(s, dim=0)
    nonneg_in_cloud = (S >= 0.0) & cloud
    first_idx = torch.argmax(nonneg_in_cloud.to(torch.int64), dim=0)
    k_top = torch.where(nonneg_in_cloud.any(dim=0), first_idx, torch.full_like(first_idx, L))
    keep = torch.arange(L, device=T.device).view(L, 1, 1) >= k_top.unsqueeze(0)
    s_kept = torch.where(keep, s, torch.zeros_like(s))
    return s_kept.clamp(min=0.0).sum(0), (-s_kept).clamp(min=0.0).sum(0)  # P_dry, P_moist


def _phi(T):
    L = T.shape[0]
    Phi = torch.zeros_like(T)
    for k in range(L - 2, -1, -1):
        Phi[k] = Phi[k + 1] + 287.05 * T[k] * 0.12
    return Phi


# 운영 결합런(N=21,L=20,dt=1800,float64) day3-5 창에서 실측 캡처한 "누수 컬럼":
# 크로싱은 존재(keep영역 비어있지 않음)하지만 keep영역 합이 순가습이라, 수정 전
# 코드에서는 precip만 0으로 클램프되고 가습이 그대로 적용돼 물이 새던 사례 그 자체.
# (구조: 지표 부근 역전층 + 중층 습윤 — 중층 건조화 스파이크 아래 강한 가습)
_LEAK_PS = 101229.18856912185
_LEAK_T = [239.31221362479164, 246.80357239445186, 253.76846508694564, 260.180571128944,
           264.8168996427437, 267.7491706334312, 269.42589775760234, 270.28413754804427,
           270.64888090746695, 270.7291384553129, 270.6538475379302, 270.5033861584007,
           270.31958824798556, 270.1364120310062, 269.95068605870244, 269.7946634368733,
           269.7908083500319, 270.07891429519265, 272.80242568565063, 280.30367520101703]
_LEAK_QV = [0.0029965958531658417, 0.002996963775595566, 0.002998315896249858,
            0.0029987389760937878, 0.0029987231248666817, 0.002998734976226083,
            0.0029992684074189356, 0.003001174742179447, 0.0030054546481985394,
            0.003012437014793623, 0.0030207004343921692, 0.003026491198405698,
            0.0030241840412166, 0.003007665342993775, 0.002975202568352798,
            0.002922957934304395, 0.002848606371281275, 0.0027482182802854587,
            0.0025405388980498673, 0.00512773416605945]
_LEAK_PHI = [407327.89267747983, 313185.6931551957, 254790.5616687584, 215167.70396224834,
             184902.3774791794, 160375.54900684947, 139776.0949246044, 122045.01663555576,
             106500.37443328761, 92674.74544540668, 80233.61794495859, 68929.59233593187,
             58574.92420063648, 49023.94625816983, 40161.753893621295, 31896.041455080333,
             24149.65419230873, 16855.67529206259, 9929.38625900931, 3250.654171695417]
_LEAK_SIGH = [0.0, 0.008286135043349966, 0.025118864315095798, 0.048055822463052095,
              0.07614615754863513, 0.1088188204120155, 0.14567801244906117,
              0.1864270257711243, 0.23083198494515417, 0.27870195942000237,
              0.3298769776932235, 0.38422029683805414, 0.4416131536906999,
              0.5019510541446328, 0.5651410628131079, 0.6310997693134872,
              0.699751727323698, 0.7710282331663665, 0.8448663540236124,
              0.9212081434582966, 1.0]


def test_water_closure_real_leak_column_no_injection():
    """실측 누수 컬럼(주범 사례): β∈(0,1) 재정규화 경로. 수정 전 코드라면 물폐합
    잔차>0(무단 가습). 수정 후에는 precip=0(무강수 얕은대류)이면서 물적분 정확히 0,
    옵션C 검증자산(active=True, 온도완화, 습도 재분배 유지)은 그대로여야 한다."""
    L = 20
    T = torch.tensor(_LEAK_T, dtype=torch.float64).view(L, 1, 1)
    qv = torch.tensor(_LEAK_QV, dtype=torch.float64).view(L, 1, 1)
    Phi = torch.tensor(_LEAK_PHI, dtype=torch.float64).view(L, 1, 1)
    sigh = torch.tensor(_LEAK_SIGH, dtype=torch.float64)
    ps = torch.full((1, 1), _LEAK_PS, dtype=torch.float64)
    dt = 1800.0

    # 전제 가드: 이 컬럼이 정말 "keep영역 비어있지 않음 + 순가습(P_moist>P_dry>0)"
    # 사례인지 — 즉 β<1 재정규화(수정 전엔 누수) 경로를 실제로 밟는지 독립 재계산.
    P_dry, P_moist = _keep_region_budget(T, qv, ps, Phi, sigh, dt)
    assert float(P_dry) > 0.0
    assert float(P_moist) > float(P_dry)

    result = _convect.sbm_convect(T, qv, ps, Phi, sigh, dt)
    assert bool(result.active.all())
    assert not torch.allclose(result.T, T)  # 온도완화 유지(옵션C 자산)
    assert bool((result.precip == 0.0).all())  # 무강수 얕은대류
    assert not torch.allclose(result.qv, qv)  # 습도 재분배는 살아있음(β>0)
    # 물폐합 항등식 — 수정 전 코드라면 (P_moist-P_dry)≈양수 kg/m^2 만큼 실패
    resid = _closure_residual(T, qv, ps, sigh, result, dt)
    assert float(resid.abs().max()) < 1e-9


def test_water_closure_deep_drying_column():
    """순건조(deep) 컬럼: β=1 경로 — 기존 회귀 항등식(precip=Σs_keep)을 유지하면서
    물폐합도 성립해야 한다."""
    L, J, I = 10, 2, 2
    sigh = torch.linspace(0.0, 1.0, L + 1, dtype=torch.float64)
    sig = 0.5 * (sigh[1:] + sigh[:-1])
    ps = torch.full((J, I), 1.0e5, dtype=torch.float64)
    T = 300.0 - 55.0 * sig.view(L, 1, 1) * torch.ones(L, J, I, dtype=torch.float64)
    qv = torch.where(
        sig.view(L, 1, 1) > 0.7,
        torch.full((L, J, I), 1.5e-2, dtype=torch.float64),
        torch.full((L, J, I), 1.0e-3, dtype=torch.float64),
    )
    dt = 1800.0
    result = _convect.sbm_convect(T, qv, ps, _phi(T), sigh, dt)
    assert bool(result.active.all())
    assert bool((result.precip > 0.0).all())  # deep: 실강수
    resid = _closure_residual(T, qv, ps, sigh, result, dt)
    assert float(resid.abs().max()) < 1e-9


def test_water_closure_randomized_mixed_grid_cellwise():
    """무작위 혼합 격자(안정/불안정 컬럼 혼재): 발동 여부와 무관하게 전 컬럼 물폐합이
    셀 단위로 성립(비발동 컬럼은 dq=precip=0이라 자명하게 0). β<1 경로 커버리지는
    위 실측 컬럼 테스트가 담당."""
    torch.manual_seed(1234)
    L, J, I = 12, 6, 8
    sigh = torch.linspace(0.0, 1.0, L + 1, dtype=torch.float64)
    sig = 0.5 * (sigh[1:] + sigh[:-1])
    ps = 1.0e5 * (1.0 + 0.05 * (torch.rand(J, I, dtype=torch.float64) - 0.5))
    T = (
        300.0
        - 60.0 * sig.view(L, 1, 1)
        + 8.0 * (torch.rand(L, J, I, dtype=torch.float64) - 0.5)
    )
    qv = (
        1.8e-2 * sig.view(L, 1, 1) ** 2 * torch.rand(L, J, I, dtype=torch.float64)
    ).clamp(min=1e-6)
    dt = 1800.0
    result = _convect.sbm_convect(T, qv, ps, _phi(T), sigh, dt)

    assert bool((result.precip >= 0.0).all())
    assert bool((result.qv >= 0.0).all())
    assert bool(result.active.any())
    assert bool((result.active & (result.precip > 0.0)).any())  # deep 실강수 경로 포함
    resid = _closure_residual(T, qv, ps, sigh, result, dt)
    assert float(resid.abs().max()) < 1e-9
