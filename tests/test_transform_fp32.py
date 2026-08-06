"""tests/test_transform_fp32.py — dycore/transform_fp32.py 최적화 계승 검증.

두 가지를 확인한다: (1) `SIDycoreFast`(spectral_fast.py의 sync-free step 패턴)가
`SIDycore.step()`과 산술적으로 완전히 동일(bit-exact)한지, (2) `HarmonicsFP32`
(spectral_fp32.py의 혼합정밀 패턴)가 FP64 기준과 어느 정도 오차를 갖는지.
"""
from __future__ import annotations

import math

import torch

from m6core.dycore.harmonics import Spectral
from m6core.dycore.si_solver import SIDycore
from m6core.dycore.transform_fp32 import HarmonicsFP32, SIDycoreFast, attach_fp32


def test_si_dycore_fast_is_bit_exact_vs_eager():
    dt = 1800.0

    def mk(cls):
        d = cls(N=16, L=8, stretch=1.6, dev="cpu")
        d.set_rest(T0=250.0)
        return d

    torch.manual_seed(0)
    pert = 0.5 * (torch.randn(8, 17, 17) + 1j * torch.randn(8, 17, 17))
    d1 = mk(SIDycore)
    d2 = mk(SIDycoreFast)
    d1.T = d1.T + pert
    d2.T = d2.T + pert.clone()
    for _ in range(6):
        d1.step(dt)
        d2.step(dt)
        assert torch.isfinite(d1.q).all() and torch.isfinite(d2.q).all()

    assert (d1.zeta - d2.zeta).abs().max().item() == 0.0
    assert (d1.delta - d2.delta).abs().max().item() == 0.0
    assert (d1.T - d2.T).abs().max().item() == 0.0
    assert (d1.q - d2.q).abs().max().item() == 0.0


def test_harmonics_fp32_round_trip_close_to_fp64():
    sp64 = Spectral(N=16, dev="cpu")
    sp32 = Spectral(N=16, dev="cpu")
    sp32.__class__ = HarmonicsFP32
    torch.manual_seed(3)
    F = torch.randn(sp64.J, sp64.I, dtype=sp64.dtype)
    Fnm64 = sp64.grid_to_spec(F)
    Fnm32 = sp32.grid_to_spec(F)
    rel = (Fnm64 - Fnm32).abs().max().item() / Fnm64.abs().max().clamp(min=1e-30).item()
    assert rel < 1e-5, f"FP32 변환 round-trip 상대오차 {rel:.2e} (FP64 대비 과도)"


def test_attach_fp32_preserves_matrices_and_changes_class():
    d = SIDycore(N=12, L=6, dev="cpu")
    P_before = d.sp.P.clone()
    attach_fp32(d)
    assert isinstance(d.sp, HarmonicsFP32)
    assert torch.equal(d.sp.P, P_before), "attach_fp32가 기존 행렬을 재생성하면 안 됨(edit-free 재사용)"


def test_fp32_mixed_transform_step_stability_close_to_fp64():
    """FP32 혼합정밀 변환을 붙인 동역학코어가 몇 스텝 뒤에도 FP64 기준과 큰 차이가
    없어야 함(§핵심설계결정 2: SI 전환 후 혼합정밀 안전성 실측)."""
    dt = 1800.0

    def mk(fp32):
        d = SIDycore(N=16, L=8, stretch=1.6, dev="cpu")
        if fp32:
            attach_fp32(d)
        d.set_rest(T0=250.0)
        return d

    torch.manual_seed(5)
    pert = 0.5 * (torch.randn(8, 17, 17) + 1j * torch.randn(8, 17, 17))
    d64 = mk(False)
    d32 = mk(True)
    d64.T = d64.T + pert
    d32.T = d32.T + pert.clone()
    for _ in range(6):
        d64.step(dt)
        d32.step(dt)
    tdiff = (d64.T - d32.T).abs().max().item()
    assert tdiff < 0.1, f"FP32 혼합변환 T 상태 편차 {tdiff:.2e} K (FP64 대비 과도)"
