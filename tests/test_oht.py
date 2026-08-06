"""ocean_ice/oht.py 단위테스트 — 다중모드 형상함수 피크/꼬리 목표, 수렴장 성질."""
import math

import torch

from m6core.ocean_ice import oht as _oht


def test_peak_lat_within_target_band():
    assert 15.0 <= _oht.peak_lat_deg() <= 20.0


def test_tail_retention_meaningfully_above_single_mode_baseline():
    tmin, tmean, tmax = _oht.tail_retention()
    assert tmin >= 0.10  # 단일 고차모드(<1%) 대비 10배+ 개선
    assert tmean > tmin


def test_tail_retention_matches_oht1_literature_target():
    """wiki/PROBLEMS.md 'OHT-1'(line 1126-1198) 관측 꼬리비 ratio(60도)~=23%
    (Liu et al. 2020 재분석 4종 평균 60N OMET 0.46 PW / OSNAP 0.45+-0.07 PW
    교차확인) 재적합(2026-08-06) 회귀가드 — 대역 최소치가 구 기준(0.10)보다
    훨씬 문헌목표에 가까운지 명시적으로 고정."""
    tmin, tmean, tmax = _oht.tail_retention()
    assert tmin >= 0.15
    assert 0.18 <= tmean <= 0.28


def test_single_high_n_mode_alone_would_fail_tail_target():
    """재작성 동기(형상결손) 자체를 회귀로 고정 — 단일모드(w_tail=0)는 꼬리가 붕괴돼야 함."""
    tmin, _, _ = _oht.tail_retention(w_trop=1.0, w_tail=0.0)
    assert tmin < 0.02


def test_oht_profile_pw_zero_at_equator_and_poles():
    phi = torch.tensor([0.0, math.pi / 2, -math.pi / 2])
    val = _oht.oht_profile_pw(phi, 2.0)
    assert torch.allclose(val, torch.zeros_like(val), atol=1e-10)


def test_oht_profile_pw_matches_requested_peak_magnitude():
    peak_pw = 2.0
    phi = torch.linspace(0.0, math.pi / 2, 40001)
    val = _oht.oht_profile_pw(phi, peak_pw)
    assert abs(float(val.max()) - peak_pw) < 1e-3


def test_oht_profile_pw_odd_symmetry():
    phi = torch.linspace(-math.pi / 2 + 1e-6, math.pi / 2 - 1e-6, 2001)
    val = _oht.oht_profile_pw(phi, 2.0)
    val_neg = _oht.oht_profile_pw(-phi, 2.0)
    assert torch.allclose(val, -val_neg, atol=1e-8)


def test_convergence_wm2_finite_at_poles_no_clamp():
    phi = torch.tensor([math.pi / 2, -math.pi / 2])
    q = _oht.convergence_wm2(phi, 2.0)
    assert torch.isfinite(q).all()


def test_build_qflux_field_global_mean_zero_aquaplanet():
    class FakeSp:
        lat = torch.linspace(-math.pi / 2 + 0.05, math.pi / 2 - 0.05, 21, dtype=torch.float64)
        w = torch.ones(21, dtype=torch.float64)

    field = _oht.build_qflux_field(FakeSp(), 2.0)
    w = FakeSp.w.view(-1, 1)
    mean = (field * w).sum() / w.sum()
    assert abs(float(mean)) < 1e-10


def test_build_qflux_field_land_cells_exactly_zero_and_ocean_mean_zero():
    class FakeSp:
        lat = torch.linspace(-math.pi / 2 + 0.05, math.pi / 2 - 0.05, 21, dtype=torch.float64)
        w = torch.ones(21, dtype=torch.float64)

    ocean_mask = torch.ones((21, 4), dtype=torch.bool)
    ocean_mask[:, 0] = False  # 한 경도열을 육지로

    field = _oht.build_qflux_field(FakeSp(), 2.0, ocean_mask=ocean_mask)
    assert torch.allclose(field[:, 0], torch.zeros(21, dtype=field.dtype))
    w = FakeSp.w.view(-1, 1).expand(21, 4)
    ocean_f = ocean_mask.to(field.dtype)
    mean = (field * w * ocean_f).sum() / (w * ocean_f).sum()
    assert abs(float(mean)) < 1e-10
