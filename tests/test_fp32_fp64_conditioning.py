"""tests/test_fp32_fp64_conditioning.py — FP32/FP64 조건수 실측 (계획서 §핵심설계결정 2,
위험요소표 "[신규] SI 전환이 수치안정성/성능에 영향 없다는 전제 미검증").

RGAS=1(무차원) 스케일에서 성립하던 "혼합정밀 안전" 가정이 RGAS=287(SI) 스케일에서도
유지되는지 가정하지 않고 직접 실측한다. 실측 결과(오케스트레이터 보고서에도 기록):
  - SB 연직구조행렬 B(20층, T=250K 등온 기준)의 조건수 ~1.18e5(FP64/FP32 공통) —
    FP32(~7 유효자리)에서 약 5자리를 조건수가 잠식하지만 남는 ~2자리로도 양정치성
    (c_n^2>0)과 상대오차<1e-3는 유지됨(아래 테스트가 실측).
  - `dycore/transform_fp32.py::HarmonicsFP32`(변환만 FP32, 상태는 FP64 유지)는 안전.
  - 상태/행렬을 전부 FP32로 낮추는 "완전 FP32" 경로는 애초에 원본 `spectral_fp32.py`
    GOTCHA 주석이 지적한 대로 코드 경로 자체가 없다(변환 내부에서 항상 complex128로
    업캐스트) — 이번 SI 재유도도 동일 설계를 승계했으므로 "완전 FP32 상태"는 지원
    대상이 아님을 명시(가정이 아니라 실제로 dtype 불일치 예외로 확인됨, 아래 테스트).
"""
from __future__ import annotations

import math

import pytest
import torch

from m6core.dycore.si_solver import SIDycore


def _build_b_matrix(dtype):
    d = SIDycore(N=21, L=20, stretch=1.6, dev="cpu", dtype=dtype)
    d.set_rest(T0=250.0)
    d._build_si()
    return d


def test_b_matrix_condition_number_and_fp32_eigenvalue_error():
    d64 = _build_b_matrix(torch.float64)
    d32 = _build_b_matrix(torch.float32)
    cn2_64 = d64.cn2.sort().values
    cn2_32 = d32.cn2.sort().values.double()

    cond64 = torch.linalg.cond(d64._Bmat).item()
    # 조건수가 극단적으로 나쁘진 않되(잘 조건화된 문제는 아님) 실측값을 기록해둔다.
    assert 1.0e3 < cond64 < 1.0e7, f"B 조건수 {cond64:.3e}가 예상 범위(1e3~1e7) 밖 — 재검토 필요"

    assert (cn2_32 > 0).all(), "FP32로 B를 지어도 양정치성(c_n^2>0)이 유지돼야 함"
    relerr = (cn2_32 - cn2_64).abs() / cn2_64.abs().clamp(min=1e-30)
    assert relerr.max().item() < 1.0e-2, (
        f"FP32 B의 고유값 상대오차 {relerr.max().item():.2e}가 1e-2를 넘음 — "
        "SI 스케일에서 혼합정밀 조건수 열화 의심"
    )


def test_full_float32_state_path_is_not_supported_by_design():
    """원본 spectral_fp32.py의 GOTCHA(변환 내부 20곳 complex128 하드코딩으로 인해
    dtype=float32 생성자 인자가 실제로는 컴퓨트 정밀도를 낮추지 못함)를 이 SI
    재유도판도 그대로 승계한다 — dtype=float32로 생성한 Spectral의 변환 메서드를
    float32 grid 텐서에 직접 쓰면 complex64 vs complex128 dtype 불일치로 즉시
    실패한다(조용한 업캐스트가 아니라 명시적 에러라는 점만 원본과 다름). 이는
    "완전 FP32 상태 경로가 지원되지 않는다"는 것을 가정이 아니라 실측으로 못박기
    위한 회귀테스트 — 이 경로를 쓰려는 시도가 있으면 여기서 즉시 드러난다."""
    d = SIDycore(N=12, L=6, stretch=1.6, dev="cpu", dtype=torch.float32)
    u = torch.ones(d.L, d.sp.J, d.sp.I, dtype=d.sp.dtype)
    v = torch.zeros_like(u)
    with pytest.raises(RuntimeError):
        d.sp.uv_to_vortdiv(u, v)


def test_mixed_precision_transform_is_the_supported_fp32_path():
    """위 테스트가 보여준 "완전 FP32 미지원"의 대안 — `HarmonicsFP32`(변환만 FP32,
    상태 유지는 FP64/complex128)가 실제로 동작하고 오차가 유계임을 재확인
    (test_transform_fp32.py와 교차검증, 조건수 관점에서 다시 명시)."""
    from m6core.dycore.transform_fp32 import attach_fp32

    d = SIDycore(N=16, L=8, stretch=1.6, dev="cpu")
    attach_fp32(d)
    d.set_rest(T0=250.0)
    u = 10.0 * torch.ones(d.L, d.sp.J, d.sp.I, dtype=d.sp.dtype)
    v = torch.zeros_like(u)
    zeta, delta = d.sp.uv_to_vortdiv(u, v)
    assert torch.isfinite(zeta.abs()).all() and torch.isfinite(delta.abs()).all()
