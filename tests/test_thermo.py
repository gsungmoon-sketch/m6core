"""moist/thermo.py 단위테스트 — C-C qsat, 물/얼음 상변화 분기(MOIST-1 후속 결함 해결)."""
import torch

from m6core.moist.thermo import (
    esat_water,
    esat_ice,
    esat_mixed,
    qsat,
    ice_fraction,
    T_TRIPLE,
    T_FREEZE,
    T_ICE_MIXED_MIN,
)


def test_water_ice_curves_meet_at_triple_point():
    t = torch.tensor([float(T_TRIPLE)], dtype=torch.float64)
    assert torch.allclose(esat_water(t), esat_ice(t), atol=1e-6)


def test_ice_below_water_in_cold_regime():
    """Bergeron-Findeisen 과정의 물리적 근거: 저온에서 얼음 포화증기압이 물보다 낮음."""
    t = torch.tensor([250.0, 260.0, 270.0], dtype=torch.float64)
    assert torch.all(esat_ice(t) < esat_water(t))


def test_ice_fraction_endpoints_and_monotonic():
    assert float(ice_fraction(torch.tensor([float(T_FREEZE) + 5.0]))) == 0.0
    assert float(ice_fraction(torch.tensor([float(T_ICE_MIXED_MIN) - 5.0]))) == 1.0
    t = torch.linspace(T_ICE_MIXED_MIN - 10.0, T_FREEZE + 10.0, 50, dtype=torch.float64)
    fi = ice_fraction(t)
    # 온도가 올라갈수록 얼음분율은 증가하지 않음(단조 비증가)
    assert torch.all(fi[1:] <= fi[:-1] + 1e-12)


def test_esat_mixed_blends_between_curves_in_transition_zone():
    t = torch.tensor([250.0], dtype=torch.float64)  # 혼합상 구간 내부
    mixed = esat_mixed(t)
    w = esat_water(t)
    i = esat_ice(t)
    assert float(i) <= float(mixed) <= float(w)


def test_qsat_increases_with_temperature():
    p = torch.full((5,), 1.0e5, dtype=torch.float64)
    t = torch.tensor([260.0, 270.0, 280.0, 290.0, 300.0], dtype=torch.float64)
    q = qsat(t, p).qsat
    assert torch.all(q[1:] > q[:-1])


def test_qsat_reasonable_magnitude_at_300k_1000hpa():
    # 300K, 1000hPa에서 qsat은 대략 0.02 kg/kg 근방(실측 관행치와 order-of-magnitude 일치)
    q = qsat(torch.tensor([300.0]), torch.tensor([1.0e5])).qsat
    assert 0.01 < float(q) < 0.04


def test_qsat_decreases_with_pressure():
    t = torch.full((3,), 290.0, dtype=torch.float64)
    p = torch.tensor([1.0e5, 5.0e4, 2.0e4], dtype=torch.float64)
    q = qsat(t, p).qsat
    assert q[0] < q[1] < q[2]
