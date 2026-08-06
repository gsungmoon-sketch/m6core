"""ocean_ice/seaice.py 단위테스트 — PHYS_CAPS/NUM_REGULARIZERS 분리, 상변화 열역학
에너지보존, 빙-알베도 되먹임 배선."""
import torch

from m6core.ocean_ice import seaice as si
from m6core.surface import land as _land


def test_phys_caps_and_num_regularizers_are_disjoint_namespaces():
    phys_names = set(vars(si.PHYS_CAPS).keys())
    num_names = set(vars(si.NUM_REGULARIZERS).keys())
    assert phys_names.isdisjoint(num_names)
    # NUM_REGULARIZERS 항목엔 "물리량" 단어(온도/알베도 관측범위)가 아니라
    # 전부 수치안정 성격 이름(클램프/스킨깊이/램프/최소최대)만 있어야 한다.
    for name in num_names:
        assert "ALBEDO_MIN" not in name and "ALBEDO_MAX" not in name


def test_h_ice_max_regularizer_sits_above_phys_realistic_max():
    assert si.NUM_REGULARIZERS.H_ICE_MAX_M > si.PHYS_CAPS.H_ICE_REALISTIC_MAX_M


def test_ice_albedo_candidate_within_phys_range():
    assert si.PHYS_CAPS.ICE_ALBEDO_MIN <= si.ICE_ALBEDO <= si.PHYS_CAPS.ICE_ALBEDO_MAX


def test_ice_frac_ramps_zero_to_one():
    h = torch.tensor([0.0, 0.05, 0.10, 1.0, 27.3])
    f = si.ice_frac(h)
    assert float(f[0]) == 0.0
    assert float(f[-1]) == 1.0
    assert bool((f >= 0.0).all()) and bool((f <= 1.0).all())


def test_ice_step_regime_a_freeze_onset_conserves_energy():
    """개방해양이 결빙점 아래로 냉각될 때, 저지된 현열 결손이 정확히 같은
    크기의 잠열(새 빙)로 전환되는지(대수적 항등식) 수치로 재확인."""
    Ts = torch.tensor([272.0])
    h_ice = torch.tensor([0.0])
    c_ml = torch.tensor([2.0e8])  # J/(m^2*K), 대략 50m 해양 슬랩
    dt = 1800.0
    Fnet = torch.tensor([-2.0e5])  # W/m^2, 강한 냉각(테스트용 큰 값, 클램프 밖에서
    # 결빙점을 넘도록 -- MAX_DT_PER_STEP_K_SURFACE(5K) 클램프 안쪽에서 확인)

    Ts_new, h_new = si.ice_step(Ts, h_ice, Fnet, c_ml, dt)
    assert abs(float(Ts_new[0]) - si.T_FREEZE_SEAWATER) < 1e-3
    assert float(h_new[0]) > 0.0

    # deficit*c_ml (withheld cooling energy) == RHO_ICE_SI*LF_SI*h_new (latent release)
    raw_dT = max(dt * float(Fnet[0]) / float(c_ml[0]), -float(_land.MAX_DT_PER_STEP_K_SURFACE))
    Ts_raw = float(Ts[0]) + raw_dT
    deficit = max(si.T_FREEZE_SEAWATER - Ts_raw, 0.0)
    expected_h = deficit * float(c_ml[0]) / (si.RHO_ICE_SI * si.LF_SI)
    assert abs(float(h_new[0]) - expected_h) < 1e-4 * max(abs(expected_h), 1.0)


def test_ice_step_regime_b_basal_growth_and_top_melt():
    Ts = torch.tensor([260.0, 273.15])
    h_ice = torch.tensor([1.0, 0.5])
    c_ml = torch.tensor([2.0e8, 2.0e8])
    dt = 1800.0
    # cell0: 냉각 강제(빙 성장 기대), cell1: 강한 흡수(상면삭마 기대)
    Fnet = torch.tensor([-50.0, 5000.0])

    Ts_new, h_new = si.ice_step(Ts, h_ice, Fnet, c_ml, dt)
    assert torch.isfinite(Ts_new).all() and torch.isfinite(h_new).all()
    assert bool((h_new >= 0.0).all()) and bool((h_new <= si.NUM_REGULARIZERS.H_ICE_MAX_M).all())
    # cell0은 전도+냉각으로 두께가 늘거나 최소 음수는 아니어야 함
    assert float(h_new[0]) >= 0.0
    # cell1은 강흡수로 스킨온도가 T_MELT_ICE를 넘지 않아야 함(클램프)
    assert float(Ts_new[1]) <= si.T_MELT_ICE + 1e-6


def test_ice_step_h_ice_max_cap_does_not_leak_energy_catastrophically():
    """H_ICE_MAX 캡이 바인딩돼도(극단적 강제) NaN/Inf 없이 유한하게 남는지."""
    Ts = torch.full((4,), 260.0)
    h_ice = torch.full((4,), si.NUM_REGULARIZERS.H_ICE_MAX_M - 0.01)
    c_ml = torch.full((4,), 2.0e8)
    dt = 1800.0
    Fnet = torch.full((4,), -5000.0)  # 매우 강한 냉각 -> 캡 바인딩 유도
    for _ in range(5):
        Ts, h_ice = si.ice_step(Ts, h_ice, Fnet, c_ml, dt)
    assert torch.isfinite(Ts).all() and torch.isfinite(h_ice).all()
    assert bool((h_ice <= si.NUM_REGULARIZERS.H_ICE_MAX_M).all())


def test_effective_surface_fields_blends_ocean_to_ice_albedo():
    lat = torch.tensor([-0.5, 0.0, 0.5])
    lon = torch.tensor([0.0, 1.0])
    land_mask = torch.zeros((3, 2), dtype=torch.bool)  # 전부 해양
    surf = _land.build_surface_params(land_mask, ocean_albedo=0.06)

    h_ice_none = torch.zeros((3, 2))
    eff0 = si.effective_surface_fields(surf, h_ice_none)
    assert torch.allclose(eff0.albedo, torch.full((3, 2), 0.06, dtype=eff0.albedo.dtype))

    h_ice_full = torch.full((3, 2), 1.0)  # 램프(0.1m) 훨씬 위 -> 완전포화
    eff1 = si.effective_surface_fields(surf, h_ice_full)
    assert torch.allclose(eff1.albedo, torch.full((3, 2), float(si.ICE_ALBEDO), dtype=eff1.albedo.dtype))
    assert torch.allclose(eff1.evap_beta, torch.full((3, 2), float(si.BETA_ICE), dtype=eff1.evap_beta.dtype))


def test_effective_surface_fields_land_cells_untouched_by_h_ice():
    land_mask = torch.ones((2, 2), dtype=torch.bool)
    surf = _land.build_surface_params(land_mask, ocean_albedo=0.06)
    h_ice = torch.full((2, 2), 5.0)  # 육지엔 물리적으로 존재해선 안 되지만 방어적으로 테스트
    eff = si.effective_surface_fields(surf, h_ice)
    assert torch.allclose(eff.albedo, surf.albedo)
    assert torch.allclose(eff.evap_beta, surf.evap_beta)
