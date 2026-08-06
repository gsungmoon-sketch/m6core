"""core/smoke_gate.py 단위테스트 — 합성 궤적으로 게이트 판정을 검증한다.

핵심 케이스(계획서 지시 그대로): 진짜 극야오탐(계절순환) 사례와 진짜붕괴 사례를
합성 데이터로 만들어서 각각 올바르게 판정하는지 확인한다. 시나리오는
`wiki/AUDIT-LOG.md` 2026-07-27 "M5-INT 눈덩이가드 극야 오탐" 및 오늘(2026-08-05)
HH-H tau_dry 스모크 실측 로그(AUDIT-LOG 5210~5239행)의 수치 패턴을 본떴다.
"""
import math

import pytest

from m6core.core.smoke_gate import (
    SNOWBALL_K,
    TROPICAL_HEALTHY_MIN,
    judge_energy_balance,
    judge_snowball,
    judge_water_balance,
)


def _constant_series(value, n):
    return [value] * n


def test_normal_no_dip_below_threshold():
    day = list(range(0, 200, 10))
    sst_pole = _constant_series(255.0, len(day))  # 한 번도 240K 밑으로 안 내려감
    sst_eq = _constant_series(298.0, len(day))
    verdict = judge_snowball({"day": day, "sst_eq": sst_eq, "sst_pole": sst_pole})
    assert verdict.flag == "NORMAL"
    assert not verdict.is_snowball
    assert verdict.sst_pole_min >= SNOWBALL_K


def test_seasonal_false_positive_polar_night():
    # 극야 계절순환 합성: 주기 330일, 극지 진폭 220~260K, 적도는 항상 정상.
    # AUDIT-LOG "1. 눈덩이가드 8/8 오탐 재확인": day 21940~22125 구간 229K 저점,
    # 주기 ~330일의 계절순환 패턴을 본뜸. 2주기(약 700일) 샘플링해 반등이
    # 확실히 관측창 안에 들어오게 한다.
    day = [float(d) for d in range(0, 700, 5)]
    period = 330.0
    sst_pole = [240.0 - 20.0 * math.cos(2.0 * math.pi * d / period) for d in day]
    sst_eq = _constant_series(297.0, len(day))
    verdict = judge_snowball({"day": day, "sst_eq": sst_eq, "sst_pole": sst_pole})
    assert verdict.flag == "SEASONAL_FALSE_POSITIVE"
    assert not verdict.is_snowball
    assert verdict.rebound_detected
    assert verdict.sst_pole_min < SNOWBALL_K  # 임계는 넘었지만 계절순환으로 판정돼야 함


def test_real_polar_collapse_monotonic_no_rebound():
    # HH-H 실측(td0.4) 패턴: 95일 창, 260.6K -> 225.4K 로 단조·비가역 감속하강,
    # 반등 전혀 없음. SSTeq는 296.6~298.2K 열대정상 유지.
    day = [float(d) for d in range(0, 95)]
    start, end = 260.6, 225.4
    sst_pole = [end + (start - end) * math.exp(-d / 30.0) for d in day]
    sst_eq = _constant_series(297.5, len(day))
    verdict = judge_snowball({"day": day, "sst_eq": sst_eq, "sst_pole": sst_pole})
    assert verdict.flag == "POLAR_COLLAPSE"
    assert verdict.is_snowball
    assert not verdict.rebound_detected
    assert verdict.sst_eq_min >= TROPICAL_HEALTHY_MIN


def test_global_collapse_when_equator_also_fails():
    day = [float(d) for d in range(0, 95)]
    sst_pole = [260.6 - d * 0.4 for d in day]  # 단조하강
    sst_eq = [298.0 - d * 1.2 for d in day]  # 적도까지 무너짐
    verdict = judge_snowball({"day": day, "sst_eq": sst_eq, "sst_pole": sst_pole})
    assert verdict.flag == "GLOBAL_COLLAPSE"
    assert verdict.is_snowball
    assert verdict.sst_eq_min < TROPICAL_HEALTHY_MIN


def test_snowball_accepts_list_of_dict_records_and_alias_keys():
    records = [
        {"day": 0, "SSTeq": 297.0, "SSTpole": 255.0},
        {"day": 50, "SSTeq": 297.5, "SSTpole": 250.0},
        {"day": 100, "SSTeq": 296.8, "SSTpole": 245.0},
    ]
    verdict = judge_snowball(records)
    assert verdict.flag == "NORMAL"


def test_snowball_rejects_mismatched_lengths():
    with pytest.raises(ValueError):
        judge_snowball({"day": [0, 1, 2], "sst_eq": [297.0, 297.0], "sst_pole": [250.0, 250.0, 250.0]})


# ---------------------------------------------------------------------------
# 물수지 게이트
# ---------------------------------------------------------------------------


def test_water_balance_passes_when_close():
    traj = {"precip": [1.00, 1.02, 1.01], "evap": [1.00, 1.00, 1.00]}
    verdict = judge_water_balance(traj)
    assert verdict.passed
    assert verdict.name == "water_balance"


def test_water_balance_fails_when_far_off():
    traj = {"precip": [1.5, 1.6, 1.55], "evap": [1.0, 1.0, 1.0]}
    verdict = judge_water_balance(traj)
    assert not verdict.passed


def test_water_balance_accepts_short_aliases():
    traj = {"P": [1.0, 1.0], "E": [1.0, 1.0]}
    verdict = judge_water_balance(traj)
    assert verdict.passed
    assert verdict.value == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# 2026-08-06 재설계: 물수지 게이트 tail-window(스핀업 로그시작 스파이크 배제)
# ---------------------------------------------------------------------------


def test_water_balance_tail_window_excludes_day0_spike():
    # 실측(2026-08-06 재판정, WATER_TAIL_FRACTION_DEFAULT 모듈독스트링)의 실제
    # 패턴을 축소재현: day=0의 evap이 거의 0이라 P/E가 극단값을 찍는 순수
    # "로그시작 아티팩트", day>=1부터는 즉시 정상(P/E≈1)으로 수렴.
    day = [0] + list(range(1, 10))
    precip = [0.5] + [1.0] * 9
    evap = [1e-6] + [1.0] * 9  # day0만 거의 0으로 나눔 -> 극단 ratio
    traj = {"day": day, "precip": precip, "evap": evap}

    verdict_tail = judge_water_balance(traj)  # 기본 tail_fraction=0.1 -> 마지막 10%만
    assert verdict_tail.passed
    assert verdict_tail.value == pytest.approx(1.0)

    verdict_full = judge_water_balance(traj, tail_fraction=None)
    assert not verdict_full.passed  # day0 스파이크가 그대로 평균을 오염


def test_water_balance_tail_window_disabled_without_day():
    traj = {"precip": [1.00, 1.02, 1.01], "evap": [1.00, 1.00, 1.00]}
    verdict = judge_water_balance(traj)
    assert "day 없음" in verdict.detail
    assert verdict.passed


# ---------------------------------------------------------------------------
# 에너지수지 게이트
# ---------------------------------------------------------------------------


def test_energy_balance_passes_with_small_drift():
    traj = {"detot_dt": [1e-5, -1e-5, 2e-5, -2e-5]}
    verdict = judge_energy_balance(traj)
    assert verdict.passed


def test_energy_balance_fails_with_large_drift():
    # 2026-08-06 재설계: DETOT_THRESHOLD_DEFAULT를 1e-3 -> 1.5 W/m^2(Trenberth/
    # Loeb 관측잔여 앵커)로 올렸으므로 "큰 드리프트"의 합성값도 그 임계를 확실히
    # 넘도록 올린다. -40~-47 W/m^2는 실측(2026-08-06 재판정, day>=200
    # ICE_ALBEDO=0.70+OHT_PEAK_PW=2.0 300일 T21 런의 net TOA 정체값)과 같은
    # 자릿수라 임의값이 아니라 실제 FAIL 사례를 대표한다.
    traj = {"detot_dt": [-40.0, -46.6, -45.0]}
    verdict = judge_energy_balance(traj)
    assert not verdict.passed


def test_energy_balance_computes_from_etot_series():
    day = [0, 1, 2, 3]
    etot = [100.0, 100.0, 100.0, 100.0]  # 완전 보존 -> dEtot/dt = 0
    traj = {"day": day, "etot": etot}
    verdict = judge_energy_balance(traj)
    assert verdict.passed
    assert verdict.value == 0.0


# ---------------------------------------------------------------------------
# 2026-08-06 재설계: asr/olr(net TOA) 입력경로 + tail-window
# ---------------------------------------------------------------------------


def test_energy_balance_computes_from_asr_olr_alias():
    # 실전 GPU 스모크런(scripts/stage4_smoke.py) 궤적은 etot를 직접 적분하지
    # 않고 asr/olr만 남긴다 — net TOA(asr-olr)를 dEtot/dt 대리값으로 바로
    # 받아들이는 경로가 실제 배선 경로다(judge_energy_balance 독스트링 참고).
    traj = {
        "day": [0, 1, 2],
        "asr": [200.0, 200.0, 200.0],
        "olr": [200.5, 199.5, 200.0],
    }
    # tail_fraction=None으로 windowing을 끄고 순수 asr-olr 추출/계산만 검증
    verdict = judge_energy_balance(traj, tail_fraction=None)
    # net = [-0.5, 0.5, 0.0] -> mean|.|  = 1/3
    assert verdict.value == pytest.approx(1.0 / 3.0)
    assert verdict.passed  # 1/3 W/m^2 < DETOT_THRESHOLD_DEFAULT(1.5 W/m^2)


def test_energy_balance_asr_olr_length_mismatch_raises():
    traj = {"day": [0, 1], "asr": [200.0, 200.0, 200.0], "olr": [200.0, 200.0]}
    with pytest.raises(ValueError):
        judge_energy_balance(traj)


def test_energy_balance_tail_window_excludes_spinup_transient():
    # day 0~19: 스핀업 큰 진동(±20 W/m^2, 아직 정상상태 아님) -> 전체평균만
    # 쓰면 FAIL. day 20~29: 정상상태로 수렴(±0.01 W/m^2) -> tail-window(마지막
    # 1/3, day>=20)만 보면 PASS. 실측(2026-08-06 재판정, ENERGY_TAIL_FRACTION_
    # DEFAULT 모듈독스트링)이 "스핀업 재조정 후 정상상태만 정직하게 재는" 취지로
    # 도입한 것과 같은 구조를 소규모로 재현한다.
    day = list(range(30))
    net = [20.0 if (d % 2 == 0) else -20.0 for d in range(20)] + [
        0.01 if (d % 2 == 0) else -0.01 for d in range(10)
    ]
    traj = {"day": day, "asr": net, "olr": [0.0] * 30}

    verdict_tail = judge_energy_balance(traj)  # 기본 tail_fraction=1/3 -> day>=20
    assert verdict_tail.passed
    assert verdict_tail.value == pytest.approx(0.01)

    verdict_full = judge_energy_balance(traj, tail_fraction=None)
    assert not verdict_full.passed
    assert verdict_full.value > 10.0


def test_energy_balance_tail_window_disabled_without_day():
    # day가 없으면(과거 합성 테스트/detot_dt만 있는 경우) tail_fraction 기본값이
    # 있어도 조용히 비활성화되고 하위호환대로 전체평균을 쓴다.
    traj = {"detot_dt": [1e-5, -1e-5, 2e-5, -2e-5]}
    verdict = judge_energy_balance(traj)
    assert "day 없음" in verdict.detail
    assert verdict.passed
