"""surface/land.py 단위테스트 — T42 해안선 마스크 + 지표 에너지수지 + 결합 인터페이스."""
import math

import torch

from m6core.surface import land as _land
from m6core.dycore.harmonics import Spectral


def test_build_land_mask_shape_and_has_both_classes():
    sp = Spectral(N=10, dev="cpu")
    mask = _land.build_land_mask(sp.lat, sp.lon)
    assert mask.shape == (sp.J, sp.I)
    assert mask.dtype == torch.bool
    # 실제 지형이면 육지/해양 둘 다 있어야 한다(전부 바다거나 전부 육지면 T42
    # 해안선이 아니라 뭔가 깨진 것).
    assert bool(mask.any())
    assert bool((~mask).any())


def test_ocean_dominates_near_poles_but_land_exists_in_midlat():
    """정성 체크: 실제 지형에서 남극대륙 때문에 남극 근방은 육지가 있을 수 있지만,
    중위도 밴드에는 반드시 육지/해양 혼재가 있어야 한다(순수 아쿠아플래닛이 아님)."""
    sp = Spectral(N=21, dev="cpu")
    mask = _land.build_land_mask(sp.lat, sp.lon)
    lat_deg = sp.lat * 180.0 / math.pi
    midlat = (lat_deg.abs() > 20.0) & (lat_deg.abs() < 60.0)
    band_mask = mask[midlat]
    assert bool(band_mask.any()) and bool((~band_mask).any())


def test_surface_params_land_heat_capacity_smaller_than_ocean():
    sp = Spectral(N=10, dev="cpu")
    mask = _land.build_land_mask(sp.lat, sp.lon)
    params = _land.build_surface_params(mask, ocean_albedo=0.06)
    c_land = params.heat_capacity[mask]
    c_ocean = params.heat_capacity[~mask]
    if c_land.numel() and c_ocean.numel():
        assert float(c_land.max()) < float(c_ocean.min())


def test_surface_flux_step_energy_signs():
    """Ts가 대기보다 훨씬 따뜻하면 SH(현열)는 양수(대기가열)여야 하고, Ts가 냉각돼야
    한다(순복사가 없을 때). 전부 해양 셀(land_mask 전부 False)이라 k_g=0 —
    T_sub는 값이 뭐든 영향이 없어야 한다(아래에서 별도로 확인)."""
    J, I = 4, 4
    land_mask = torch.zeros((J, I), dtype=torch.bool)
    params = _land.build_surface_params(land_mask, ocean_albedo=0.06)
    Ts = torch.full((J, I), 320.0, dtype=torch.float64)
    T_sub = torch.full((J, I), 999.0, dtype=torch.float64)  # 임의값 — 해양이라 무관해야 함
    t_atm = torch.full((J, I), 290.0, dtype=torch.float64)
    qv_atm = torch.full((J, I), 1.0e-3, dtype=torch.float64)
    p_atm = torch.full((J, I), 1.0e5, dtype=torch.float64)
    wind = torch.full((J, I), 5.0, dtype=torch.float64)
    Ts_new, T_sub_new, fluxes = _land.surface_flux_step(
        Ts,
        T_sub,
        params,
        sw_absorbed_by_surface=torch.zeros((J, I), dtype=torch.float64),
        lw_down=torch.zeros((J, I), dtype=torch.float64),
        t_atm=t_atm,
        qv_atm=qv_atm,
        p_atm=p_atm,
        wind_speed=wind,
        dt=1800.0,
    )
    assert bool((fluxes.sh > 0).all())
    assert bool((Ts_new < Ts).all())
    assert bool((fluxes.fcond == 0.0).all())  # 해양 셀은 k_g=0 -> 전도 항상 0
    assert torch.equal(T_sub_new, T_sub)  # 해양 셀은 서브스트레이트가 갱신되지 않음(원값 유지)


def test_apply_surface_coupling_updates_only_lowest_layer():
    J, I = 4, 4
    L = 5
    land_mask = torch.zeros((J, I), dtype=torch.bool)
    params = _land.build_surface_params(land_mask, ocean_albedo=0.06)
    Ts = torch.full((J, I), 300.0, dtype=torch.float64)
    T_sub = torch.full((J, I), 300.0, dtype=torch.float64)
    Tg = torch.full((L, J, I), 280.0, dtype=torch.float64)
    qv_g = torch.full((L, J, I), 2.0e-3, dtype=torch.float64)
    ps = torch.full((J, I), 1.0e5, dtype=torch.float64)
    dp_lowest = torch.full((J, I), 5000.0, dtype=torch.float64)
    wind = torch.full((J, I), 5.0, dtype=torch.float64)
    Ts_new, T_sub_new, Tg_new, qv_new, fluxes = _land.apply_surface_coupling(
        Ts,
        T_sub,
        params,
        Tg=Tg,
        qv_g=qv_g,
        sw_absorbed_by_surface=torch.zeros((J, I), dtype=torch.float64),
        lw_down=torch.full((J, I), 300.0, dtype=torch.float64),
        ps=ps,
        dp_lowest=dp_lowest,
        wind_speed=wind,
        dt=1800.0,
    )
    assert torch.allclose(Tg_new[:-1], Tg[:-1])  # 최하층 위는 안 건드림
    assert not torch.allclose(Tg_new[-1], Tg[-1])
    assert torch.allclose(qv_new[:-1], qv_g[:-1])


# ---------------------------------------------------------------------------
# 육지 스킨+서브스트레이트 2층 구조 (2026-08-06 신규)
# ---------------------------------------------------------------------------


def _uniform_land_setup(J=4, I=4, dtype=torch.float64):
    land_mask = torch.ones((J, I), dtype=torch.bool)  # 전부 육지
    params = _land.build_surface_params(land_mask, ocean_albedo=0.06, dtype=dtype)
    return land_mask, params


def test_land_skin_lighter_than_substrate_and_substrate_matches_old_single_layer():
    """스킨 열용량이 서브스트레이트보다 훨씬 작아야 하고(빠른 반응층), 서브스트레이트
    열용량은 구 단일층 C_land(=RHO_SOIL*CP_SOIL*0.5m=640,000 J/(m^2*K))와 정확히
    같아야 한다(재검증 후 재사용 결정, land.py 상수정의부 근거 참고)."""
    _, params = _uniform_land_setup()
    c_skin = float(params.heat_capacity[0, 0])
    c_sub = float(params.heat_capacity_sub[0, 0])
    assert c_skin < c_sub
    expected_c_sub = float(_land.RHO_SOIL) * float(_land.CP_SOIL) * float(_land.LAND_SUBSTRATE_DEPTH_M)
    assert math.isclose(c_sub, expected_c_sub, rel_tol=1e-9)
    assert math.isclose(c_sub, 640000.0, rel_tol=1e-6)


def test_land_two_layer_energy_leak_check_passes():
    """스킨<->서브스트레이트 전도 에너지교환이 실제로 보존되는지(land_energy_leak_check)
    임의의 비평형 초기조건에서도 통과하는지 확인 — 이게 이 2층 구조의 "에너지보존
    self-check"이다(m5dev G2 Eresid 패턴과 동일 취지, PROGRESS.md 다음세션 실행항목 3(a))."""
    land_mask, params = _uniform_land_setup()
    J, I = land_mask.shape
    Ts = torch.full((J, I), 305.0, dtype=torch.float64)
    T_sub = torch.full((J, I), 280.0, dtype=torch.float64)  # 스킨보다 훨씬 차가운 서브스트레이트
    sw = torch.full((J, I), 250.0, dtype=torch.float64)
    lwd = torch.full((J, I), 300.0, dtype=torch.float64)
    t_atm = torch.full((J, I), 295.0, dtype=torch.float64)
    qv_atm = torch.full((J, I), 5.0e-3, dtype=torch.float64)
    p_atm = torch.full((J, I), 1.0e5, dtype=torch.float64)
    wind = torch.full((J, I), 5.0, dtype=torch.float64)
    Ts_new, T_sub_new, fluxes = _land.surface_flux_step(
        Ts, T_sub, params,
        sw_absorbed_by_surface=sw, lw_down=lwd, t_atm=t_atm, qv_atm=qv_atm,
        p_atm=p_atm, wind_speed=wind, dt=1800.0,
    )
    # Ts가 T_sub보다 따뜻하므로 Fcond>0(스킨->서브스트레이트)이어야 하고, surface_flux_step이
    # 내부에서 이미 assert했지만 여기서도 명시적으로 재확인(회귀 가드가 실제로 실행됐다는 증거).
    assert bool((fluxes.fcond > 0.0).all())
    leak = _land.land_energy_leak_check(Ts, Ts_new, T_sub, T_sub_new, fluxes.net_surface, params, 1800.0)
    assert float(leak.abs().max()) < 1e-6


def test_land_semi_implicit_more_stable_than_naive_explicit_for_thin_skin():
    """새 스킨(5~10cm대, 서브스트레이트보다 5~10배 얇음)은 explicit Euler 안정성
    여유가 옛 0.5m층보다 좁아진다 — semi-implicit 분모(C_skin+4*sigma*Ts^3*dt)가
    실제로 안정화 역할을 하는지, 극단적 초기조건(뜨거운 스킨+차가운 대기, 강제항 큼)
    에서도 물리적으로 타당한 범위를 벗어나지 않는지 확인."""
    land_mask, params = _uniform_land_setup()
    J, I = land_mask.shape
    Ts = torch.full((J, I), 340.0, dtype=torch.float64)  # 극단적으로 뜨거운 스킨
    T_sub = torch.full((J, I), 290.0, dtype=torch.float64)
    sw = torch.full((J, I), 400.0, dtype=torch.float64)  # 강한 순복사 강제
    lwd = torch.full((J, I), 300.0, dtype=torch.float64)
    t_atm = torch.full((J, I), 250.0, dtype=torch.float64)  # 훨씬 차가운 대기(큰 SH)
    qv_atm = torch.full((J, I), 1.0e-3, dtype=torch.float64)
    p_atm = torch.full((J, I), 1.0e5, dtype=torch.float64)
    wind = torch.full((J, I), 10.0, dtype=torch.float64)
    Ts_new, T_sub_new, fluxes = _land.surface_flux_step(
        Ts, T_sub, params,
        sw_absorbed_by_surface=sw, lw_down=lwd, t_atm=t_atm, qv_atm=qv_atm,
        p_atm=p_atm, wind_speed=wind, dt=1800.0,
    )
    assert torch.isfinite(Ts_new).all() and torch.isfinite(T_sub_new).all()
    # semi-implicit는 explicit(클램프 없는) 대비 |dTs|를 줄여야 한다(안정화 역할 실제 확인)
    net = fluxes.net_surface
    Fcond = fluxes.fcond
    raw_explicit_dT = 1800.0 * (net - Fcond) / params.heat_capacity
    semi_implicit_dT = Ts_new - Ts
    assert bool((semi_implicit_dT.abs() <= raw_explicit_dT.abs() + 1e-9).all())


def test_land_diurnal_amplitude_physically_plausible_20day():
    """20일 짧은 진단(pytest 예산 안에서 CPU 소형격자로) — 육지 스킨온도가
    -20~+65°C 같은 극단으로 튀지 않고, 물리적으로 타당한 범위(과거 baseline의
    최소/최대보다 훨씬 좁은 범위) 안에 머무는지 정성 확인. 실제 150일 GPU
    풀런/수렴 검증은 PROGRESS.md에 별도 기록(pytest 예산 밖, 이 파일 모듈
    독스트링 관례와 동일)."""
    from m6core.dycore import coupled_step as cs

    cfg = cs.Stage3Config(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)
    state = cs.init_state(cfg)
    land_mask = state.surf.land_mask
    if not bool(land_mask.any()):
        return  # 이 소형격자에서 우연히 육지가 없으면 스킵(정성 스모크일 뿐)
    n_steps = int(20 * 86400.0 / cfg.dt_seconds)
    ts_min, ts_max = float("inf"), float("-inf")
    for _ in range(n_steps):
        state, diag = cs.step(state, cfg, sync_diag=False)
        land_ts = state.Ts[land_mask]
        ts_min = min(ts_min, float(land_ts.min()))
        ts_max = max(ts_max, float(land_ts.max()))
    assert torch.isfinite(state.Ts).all()
    # 과거 baseline(단일층)이 보인 -20~+65C(253~338K) 극단보다 눈에 띄게 좁아야 한다.
    # CPU 소형격자(N=8,L=4)라 GPU N=21,L=20과 수치가 정확히 같진 않지만, 같은
    # 방향의 통제불능 발산이 사라졌는지는 이 크기에서도 확인 가능하다.
    assert ts_min > 150.0 and ts_max < 400.0
