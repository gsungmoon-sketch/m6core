"""radiation/bands.py 단위테스트 — RAD-1(이중계상) 방지 규율 + 포화 스윕 검증."""
import torch
import pytest

from m6core.radiation.bands import (
    combined_tau,
    default_bands4,
    check_band_saturation,
    dry_optical_depth_profile,
    h2o_optical_depth_profile,
    band_transmission,
)


def test_default_bands4_frac_sums_to_one():
    bands = default_bands4()
    assert len(bands) == 4
    assert abs(sum(b.frac for b in bands) - 1.0) < 1e-9


def test_combined_tau_rejects_aliased_tensor():
    # RAD-1 재발 방지: 같은 텐서 객체를 dry/water 양쪽에 넘기면 즉시 실패해야 함.
    same = torch.tensor([0.1, 0.2, 0.3])
    with pytest.raises(AssertionError):
        combined_tau(same, same)


def test_combined_tau_rejects_negative():
    dry = torch.tensor([-0.1, 0.2])
    water = torch.tensor([0.1, 0.1])
    with pytest.raises(AssertionError):
        combined_tau(dry, water)


def test_combined_tau_simple_addition():
    dry = torch.tensor([0.1, 0.2, 0.3])
    water = torch.tensor([0.05, 0.05, 0.05])
    total = combined_tau(dry, water)
    assert torch.allclose(total, dry + water)


def test_dry_shape_is_monotonic_toward_surface():
    sigh = torch.linspace(0.0, 1.0, 21)
    shape = dry_optical_depth_profile(sigh)
    assert shape[0] == 0.0  # TOA
    assert shape[-1] == 1.0  # surface
    assert torch.all(shape[1:] >= shape[:-1])


def test_h2o_shape_zero_at_toa_and_grows_with_moisture():
    dp = torch.full((10,), 5000.0, dtype=torch.float64)
    qv_dry = torch.zeros(10, dtype=torch.float64)
    qv_moist = torch.full((10,), 5e-3, dtype=torch.float64)
    w_dry = h2o_optical_depth_profile(qv_dry, dp, 9.80665)
    w_moist = h2o_optical_depth_profile(qv_moist, dp, 9.80665)
    assert float(w_dry[0]) == 0.0
    assert float(w_moist[0]) == 0.0
    assert float(w_moist[-1]) > float(w_dry[-1])


def test_check_band_saturation_has_subsaturated_regime_for_all_bands():
    """Stage1 필수 요구사항: 오늘 감사에서 확인된 tau_dry=3.5 완전포화 반례가
    새 밴드 설계에서 재발하지 않는지 실증 — 모든 밴드에 sub-saturated 구간이
    실제로 존재해야 한다."""
    bands = default_bands4()
    reports = check_band_saturation(bands)
    assert len(reports) == 4
    for r in reports:
        assert r.has_subsaturated_regime, f"{r.name} 밴드가 스윕 전 구간에서 포화됨"
        # W=0(dry-only)에서 완전포화(투과율≈0)면 안 됨 — 오늘 감사의 정확한 반례.
        assert r.transmission_at_surface[0] > 1e-3, (
            f"{r.name} 밴드가 dry-only(W=0)에서 이미 포화 — 오늘 tau_dry=3.5 반례 재발"
        )


def test_band_transmission_is_between_zero_and_one():
    sigh = torch.linspace(0.0, 1.0, 21, dtype=torch.float64)
    dp = torch.full((20,), 5000.0, dtype=torch.float64)
    qv = torch.full((20,), 3e-3, dtype=torch.float64)
    dry_shape = dry_optical_depth_profile(sigh)
    h2o_shape = h2o_optical_depth_profile(qv, dp, 9.80665)
    for band in default_bands4():
        tr = band_transmission(band, dry_shape, h2o_shape)
        assert torch.all(tr > 0.0)
        assert torch.all(tr <= 1.0)
