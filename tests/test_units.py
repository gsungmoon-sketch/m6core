"""core/units.py 단위테스트 — 상수값 자체와 KAPPA 회귀앵커를 확인한다."""
from m6core.core import units


def test_expected_values():
    assert units.P0 == 1.0e5
    assert units.T0 == 300.0
    assert units.R_D == 287.05
    assert units.CP_D == 1004.64
    assert units.LV == 2.501e6
    assert units.G == 9.80665
    assert units.ARAD == 6.371e6
    assert units.OMEGA == 7.292e-5
    assert units.SIGMA_SB_PHYS == 5.670e-8
    assert units.S0_TOA == 1361.0


def test_kappa_regression_anchor_matches_legacy_two_sevenths():
    # 계획서 지시: KAPPA=R_D/CP_D가 m5dev Q16.16 커널의 근사값 2/7=0.2857과
    # 근사일치해야 한다는 것이 회귀앵커. units.py 임포트 시 이미 assert로 박혀
    # 있지만, 여기서도 명시적으로 재확인한다.
    assert abs(units.KAPPA - 2.0 / 7.0) < 1.0e-2
    assert units.KAPPA == units.R_D / units.CP_D


def test_all_constants_are_tagged():
    from m6core.core.tags import registry_for_module

    tagged = registry_for_module(units.__name__)
    for name in units.__all__:
        assert name in tagged, f"{name}이 units.py에서 @const(...) 태깅 안 됨"
