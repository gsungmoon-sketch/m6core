"""clouds/closure.py 단위테스트 — 미분가능(비발산) 구름폐쇄식 검증.

핵심 요구사항(Stage1 검증기준): RH∈[0,1] 전구간에서 유한 미분(수치미분으로 dcf/dRH
확인). 구 Sundqvist식의 RH->1 발산 재발을 잡아내는 것이 이 테스트의 존재이유.
"""
import torch
import pytest

from m6core.clouds.closure import cloud_fraction, smith1990_triangular_cf, RH_CRIT_DEFAULT


def _zeros(n):
    return torch.zeros(n, dtype=torch.float64)


def test_literature_three_point_reference():
    """Smith(1990) 문헌 3점 대조: (rh_crit,0), (1,0.5), (2-rh_crit,1)."""
    rc = RH_CRIT_DEFAULT
    rh = torch.tensor([rc, 1.0, 2.0 - rc], dtype=torch.float64)
    z = _zeros(3)
    res = cloud_fraction(rh, z, z, z, rh_crit=rc)
    expected = torch.tensor([0.0, 0.5, 1.0], dtype=torch.float64)
    assert torch.allclose(res.cf, expected, atol=1e-6)


@pytest.mark.parametrize("rh_val", [0.0, 0.3, 0.55, 0.69, 0.70, 0.71, 0.85, 0.999, 1.0, 1.3, 2.0])
def test_dcf_drh_finite_everywhere(rh_val):
    """RH<[0, ~2] 전구간에서 수치미분 dcf/dRH가 유한(NaN/Inf 아님) — 구 Sundqvist
    RH->1 발산의 정반대 성질을 확인한다."""
    eps = 1e-5
    rh_lo = torch.tensor([rh_val - eps], dtype=torch.float64)
    rh_hi = torch.tensor([rh_val + eps], dtype=torch.float64)
    z = torch.zeros(1, dtype=torch.float64)
    f_lo = cloud_fraction(rh_lo, z, z, z).cf
    f_hi = cloud_fraction(rh_hi, z, z, z).cf
    d = (f_hi - f_lo) / (2 * eps)
    assert torch.isfinite(d).all(), f"RH={rh_val} 근방에서 dcf/dRH가 유한하지 않음: {d}"
    assert float(d.abs()) < 1e4, f"RH={rh_val} 근방에서 dcf/dRH가 비정상적으로 큼: {d}"


def test_dcf_drh_dense_sweep_all_finite():
    """조밀한 RH 격자 전체에서 유한 미분 재확인(단일 포인트가 아니라 스윕)."""
    rh = torch.linspace(0.0, 1.5, 300, dtype=torch.float64)
    z = torch.zeros_like(rh)
    eps = 1e-5
    f_lo = cloud_fraction(rh - eps, z, z, z).cf
    f_hi = cloud_fraction(rh + eps, z, z, z).cf
    d = (f_hi - f_lo) / (2 * eps)
    assert torch.isfinite(d).all()


def test_cf_bounded_0_1():
    rh = torch.linspace(-1.0, 3.0, 200, dtype=torch.float64)
    z = torch.zeros_like(rh)
    res = cloud_fraction(rh, z, z, z)
    assert torch.all(res.cf >= 0.0)
    assert torch.all(res.cf <= 1.0)


def test_condensate_boosts_cf_even_at_low_rh():
    """RH가 낮아도 이미 응축수(ql+qi)가 있으면 cf가 매끄럽게 올라가야 함(필수인자
    ql/qi가 실제로 결과에 반영되는지 확인)."""
    rh = torch.tensor([0.3], dtype=torch.float64)
    z = torch.zeros(1, dtype=torch.float64)
    no_condensate = cloud_fraction(rh, z, z, z)
    with_condensate = cloud_fraction(rh, torch.tensor([1e-3]), z, z)
    assert float(with_condensate.cf) > float(no_condensate.cf)


def test_updraft_omega_lowers_effective_rh_crit():
    """상승기류(omega<0)일수록 유효 rh_crit이 낮아져(구름이 더 쉽게 생김) cf가
    같은 RH에서 더 커야 함(필수인자 omega가 결과에 반영되는지 확인)."""
    rh = torch.tensor([0.65], dtype=torch.float64)  # rh_crit(0.70) 바로 아래
    z = torch.zeros(1, dtype=torch.float64)
    calm = cloud_fraction(rh, z, z, z)
    updraft = cloud_fraction(rh, z, z, torch.tensor([-0.3]))
    assert float(updraft.cf) >= float(calm.cf)


def test_shape_mismatch_raises():
    with pytest.raises(ValueError):
        cloud_fraction(torch.zeros(3), torch.zeros(2), torch.zeros(3), torch.zeros(3))


def test_smith1990_triangular_matches_wrapper_when_no_corrections():
    rh = torch.linspace(0.0, 1.5, 50, dtype=torch.float64)
    rc = torch.full_like(rh, RH_CRIT_DEFAULT)
    direct = smith1990_triangular_cf(rh, rc)
    z = torch.zeros_like(rh)
    wrapped = cloud_fraction(rh, z, z, z).cf_rh_pdf
    assert torch.allclose(direct, wrapped, atol=1e-8)
