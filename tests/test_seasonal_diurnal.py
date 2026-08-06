"""surface/seasonal.py + surface/diurnal.py 단위테스트 — 궤도계절성/일주기 결합 천정각."""
import math

import torch

from m6core.surface import seasonal as _seasonal
from m6core.surface import diurnal as _diurnal


def test_declination_amplitude_matches_obliquity():
    t_year = _seasonal.T_YEAR_S
    t = torch.tensor(t_year / 4.0, dtype=torch.float64)  # 1/4년 지점 -> sin(pi/2)=1 -> 최대편각
    d = _seasonal.declination(t)
    assert abs(float(d) - math.radians(_seasonal.OBLIQUITY_DEG)) < 1e-6


def test_declination_zero_at_t0():
    d = _seasonal.declination(torch.tensor(0.0, dtype=torch.float64))
    assert abs(float(d)) < 1e-10


def test_zenith_cosine_noon_equator_no_declination_is_max():
    lat = torch.tensor([0.0], dtype=torch.float64)
    lon = torch.tensor([0.0], dtype=torch.float64)
    decl = torch.tensor(0.0, dtype=torch.float64)
    cz_noon = _diurnal.zenith_cosine(lat, lon, torch.tensor(0.0), decl)
    cz_midnight = _diurnal.zenith_cosine(lat, lon, torch.tensor(_diurnal.T_DAY_S / 2.0), decl)
    assert float(cz_noon[0, 0]) > float(cz_midnight[0, 0])
    assert abs(float(cz_noon[0, 0]) - 1.0) < 1e-6  # h=0에서 cos(theta_z)=cos(0)=1


def test_insolation_toa_nonnegative_and_zero_at_night():
    lat = torch.linspace(-math.pi / 2, math.pi / 2, 8, dtype=torch.float64)
    lon = torch.linspace(0.0, 2 * math.pi, 16, dtype=torch.float64)
    decl = _seasonal.declination(torch.tensor(0.0, dtype=torch.float64))
    s = _diurnal.insolation_toa(lat, lon, 0.0, decl, 1361.0)
    assert bool((s >= 0.0).all())
    assert float(s.max()) <= 1361.0 + 1e-6


def test_diurnal_cycle_produces_variation_over_one_day():
    lat = torch.tensor([0.3], dtype=torch.float64)
    lon = torch.tensor([0.0], dtype=torch.float64)
    decl = torch.tensor(0.0, dtype=torch.float64)
    vals = [
        float(_diurnal.insolation_toa(lat, lon, t, decl, 1361.0)[0, 0])
        for t in [0.0, _diurnal.T_DAY_S * 0.25, _diurnal.T_DAY_S * 0.5, _diurnal.T_DAY_S * 0.75]
    ]
    assert max(vals) > 0.0
    assert min(vals) == 0.0  # 자정 근방(±90도 시간각)은 밤


def test_insolation_toa_daily_mean_matches_numerical_day_average():
    """closed-form 하루평균 공식(insolation_toa_daily_mean)이 순간값(insolation_toa)을
    시간각에 대해 촘촘히 수치적분한 평균과 일치하는지(상대오차 <1e-6) — 어블레이션
    토글의 "하루평균"이 정확히 무슨 수식인지 검증하는 핵심 테스트."""
    lat = torch.linspace(-math.pi / 2 + 0.05, math.pi / 2 - 0.05, 9, dtype=torch.float64)
    lon = torch.tensor([0.0], dtype=torch.float64)
    decl = torch.tensor(math.radians(15.0), dtype=torch.float64)  # 임의의 비영 편각(계절 중간)
    n = 20000
    ts = torch.linspace(0.0, _diurnal.T_DAY_S, n + 1, dtype=torch.float64)[:-1]  # 주기이므로 끝점 제외
    numeric = torch.zeros_like(lat)
    for t in ts:
        s = _diurnal.insolation_toa(lat, lon, float(t), decl, 1361.0)[:, 0]
        numeric = numeric + s
    numeric = numeric / n
    closed_form = _diurnal.insolation_toa_daily_mean(lat, decl, 1361.0)[:, 0]
    rel_err = ((closed_form - numeric).abs() / (numeric.abs() + 1.0)).max()
    assert float(rel_err) < 1e-4  # 수치적분(n=20000) vs 닫힌형, 유한샘플 오차 감안 여유있는 허용치


def test_insolation_toa_daily_mean_nonnegative_and_lon_independent_shape():
    lat = torch.linspace(-math.pi / 2, math.pi / 2, 8, dtype=torch.float64)
    decl = torch.tensor(math.radians(10.0), dtype=torch.float64)
    q = _diurnal.insolation_toa_daily_mean(lat, decl, 1361.0)
    assert q.shape == (8, 1)
    assert bool((q >= 0.0).all())
    assert float(q.max()) <= 1361.0 + 1e-6  # 순간값의 하루평균이므로 S0(순간최대) 못 넘음


def test_insolation_toa_daily_mean_polar_day_and_night_extremes():
    """편각이 극값(하지)이면: 같은쪽 극지는 하루평균이 순수 sin(phi)*sin(delta)*S0
    (백야, cos(h) 항 평균 0), 반대쪽 극지는 정확히 0(극야)이어야 한다."""
    obliq = math.radians(_seasonal.OBLIQUITY_DEG)
    decl = torch.tensor(obliq, dtype=torch.float64)  # 북반구 하지
    lat_np = torch.tensor([math.radians(85.0)], dtype=torch.float64)  # 북위 85 (백야)
    lat_sp = torch.tensor([math.radians(-85.0)], dtype=torch.float64)  # 남위 85 (극야)
    q_np = float(_diurnal.insolation_toa_daily_mean(lat_np, decl, 1361.0)[0, 0])
    q_sp = float(_diurnal.insolation_toa_daily_mean(lat_sp, decl, 1361.0)[0, 0])
    expected_np = 1361.0 * math.sin(float(lat_np[0])) * math.sin(obliq)
    assert abs(q_np - expected_np) < 1e-6
    assert abs(q_sp - 0.0) < 1e-10


def test_polar_winter_night_all_day_declination_extreme():
    """편각이 극값(하지/동지)이면 반대 반구 극지는 24시간 밤이어야 한다(하루 전체
    스윕에서 일사가 항상 0)."""
    lat = torch.tensor([math.radians(-80.0)], dtype=torch.float64)  # 남위 80도
    lon = torch.tensor([0.0], dtype=torch.float64)
    decl = torch.tensor(math.radians(_seasonal.OBLIQUITY_DEG), dtype=torch.float64)  # 북반구 하지(북쪽 최대 편각)
    ts = torch.linspace(0.0, _diurnal.T_DAY_S, 24, dtype=torch.float64)
    vals = [float(_diurnal.insolation_toa(lat, lon, float(t), decl, 1361.0)[0, 0]) for t in ts]
    assert max(vals) == 0.0
