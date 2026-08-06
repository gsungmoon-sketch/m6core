"""clouds/coupling.py 단위테스트 — 구름-지표 SW 물리적 차폐순서(HH-9/HH-10 재발 방지)."""
import torch
import pytest

from m6core.clouds.coupling import surface_shortwave, CLOUD_ALBEDO_DEFAULT, SURFACE_ALBEDO_OCEAN


def test_energy_conservation_toa_to_surface():
    sw = torch.tensor([340.0, 200.0, 0.0], dtype=torch.float64)
    cf = torch.tensor([0.3, 0.8, 0.5], dtype=torch.float64)
    r = surface_shortwave(sw, cf)
    total = r.reflected_by_cloud + r.absorbed_by_surface + r.reflected_by_surface
    assert torch.allclose(total, sw, atol=1e-8)


def test_thick_cloud_shields_surface_albedo_influence():
    """구름이 두꺼울수록(C*a_cloud->1) 지표알베도의 영향이 감쇠돼야 한다 — C=1일 때
    absorbed_by_surface가 surface_albedo 값과 무관(둘 다 거의 0으로) 수렴하는지 확인."""
    sw = torch.tensor([340.0])
    cf = torch.tensor([1.0])
    thick_cloud_albedo = 0.99  # 거의 완전 반사(매우 두꺼운 구름)
    r_low_sfc_albedo = surface_shortwave(sw, cf, cloud_albedo=thick_cloud_albedo, surface_albedo=0.05)
    r_high_sfc_albedo = surface_shortwave(sw, cf, cloud_albedo=thick_cloud_albedo, surface_albedo=0.8)
    # 두 지표알베도 값이 크게 달라도(0.05 vs 0.8) 지표흡수는 거의 같아야 함(둘 다 작음:
    # transmitted_to_surface=340*(1-0.99)=3.4 W/m^2 밖에 안 되므로 그 위에 어떤
    # 지표알베도를 곱해도 절대차는 3.4 W/m^2를 넘을 수 없다)
    assert abs(float(r_low_sfc_albedo.absorbed_by_surface) - float(r_high_sfc_albedo.absorbed_by_surface)) < 3.0


def test_no_cloud_absorbed_matches_direct_surface_albedo():
    sw = torch.tensor([340.0])
    cf = torch.tensor([0.0])
    r = surface_shortwave(sw, cf, surface_albedo=0.1)
    assert torch.allclose(r.absorbed_by_surface, sw * 0.9, atol=1e-8)
    assert torch.allclose(r.reflected_by_cloud, torch.zeros_like(sw), atol=1e-12)


def test_cloud_reflection_independent_of_surface_albedo():
    """HH-9/HH-10 재발 방지의 핵심 시그니처: 구름은 지표에 도달하기 *전*에 먼저
    반사하므로, `reflected_by_cloud`는 물리적으로 `surface_albedo`와 완전히
    무관해야 한다 — 만약 어떤 리팩터가 실수로 구름반사 계산에 지표알베도를
    섞어 넣으면(순서를 뒤집거나 이미 알베도가 반영된 값을 재사용하면) 이 값이
    surface_albedo에 따라 달라지게 된다."""
    sw = torch.tensor([340.0])
    cf = torch.tensor([0.6])
    r_low = surface_shortwave(sw, cf, cloud_albedo=0.6, surface_albedo=0.05)
    r_high = surface_shortwave(sw, cf, cloud_albedo=0.6, surface_albedo=0.8)
    assert torch.allclose(r_low.reflected_by_cloud, r_high.reflected_by_cloud, atol=1e-10)
    # 반대로 지표흡수는 surface_albedo에 따라 실제로 달라져야 한다(민감도 확인).
    assert not torch.allclose(r_low.absorbed_by_surface, r_high.absorbed_by_surface, atol=1e-6)


def test_invalid_albedo_raises():
    sw = torch.tensor([340.0])
    cf = torch.tensor([0.5])
    with pytest.raises(ValueError):
        surface_shortwave(sw, cf, cloud_albedo=1.5)
    with pytest.raises(ValueError):
        surface_shortwave(sw, cf, surface_albedo=-0.1)


def test_default_constants_are_physically_sane():
    assert 0.0 <= SURFACE_ALBEDO_OCEAN <= 0.2
    assert 0.0 <= CLOUD_ALBEDO_DEFAULT <= 1.0
