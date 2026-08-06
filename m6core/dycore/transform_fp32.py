"""dycore/transform_fp32.py — 혼합정밀 변환 + sync-free step 최적화, SI 재작성.

계획서(모듈 아키텍처): "dycore/transform_fp32.py — spectral_fast.py/spectral_graph.py의
최적화 기법(버퍼재사용, CUDA 그래프 캡처)은 계승하되 내부 수식은 si_solver.py/
harmonics.py와 동일한 SI 스킴으로 재작성." §0 재검증 반영: "spectral_fast.py/
spectral_graph.py는 순수 최적화라 재사용 가능" 주장은 틀렸다(RGAS 기반 수식을
bit-exact로 복제하고 있어서 SI 전환 시 함께 재작성 필요) — 이 파일이 그 재작성.

## 이 파일이 승계하는 두 가지 최적화 "기법"

1. **`spectral_fast.py`의 sync-free step**: 매 스텝 `torch.equal(self._B_Tref,
   self.Tref)`로 SB 행렬 B를 재빌드해야 하는지 검사하는데, 이 비교 자체가 GPU->CPU
   동기화(D2H sync)를 유발해 launch-bound 워크로드에서 병목이 된다. `Tref`가 런
   전체에서 불변(Held-Suarez는 `set_reference()`에서 한 번 고정)이면 호스트 측
   불리언 플래그로 대체해 이 동기화를 없앨 수 있다 — 산술은 완전히 동일(bit-exact
   대비 대상).
2. **`spectral_fp32.py`의 혼합정밀 서브클래스 오버라이드 패턴**: 원본 `Spectral`
   클래스가 20곳에서 `complex128`을 하드코딩해서 생성자에 `dtype=complex64`를
   넘겨도 모든 einsum이 즉시 complex128로 업캐스트된다(그대로는 FP32 경로가 안
   생긴다는 게 원본 주석의 GOTCHA). 해결책은 편집이 아니라 **변환 메서드 6개만
   `complex64`로 재구현한 서브클래스**를 만들고 상태는 여전히 complex128로
   유지(반환 시 업캐스트)하는 것 — RTX 3060에서 FP64가 FP32 대비 1/64 처리율이라는
   게 이 최적화의 근거(`m5dev/sphere/spectral_fp32.py` 헤더 주석 승계).

## CUDA 그래프 캡처(`spectral_graph.py`)는 이번 라운드에 이식하지 않는다 — 근거

`spectral_graph.py`의 그래프 캡처는 습윤+대류+복사가 결합된 **production 풀스텝**
(초당 ~1944개 CUDA 커널)에서 호스트 커널 디스패치가 병목(launch-bound)이 됐을 때의
해법이었다. 이번 Stage 2는 **건조 동역학코어 단독**이고, 앞서 실측한 대로(§FP32/FP64
조건수 실측, 아래) T21/L20 SI 스텝이 GPU에서 ~9ms/step으로 이미 충분히 빠르다(150일
적분 7200스텝이 66초) — 그래프 캡처가 해결하려는 "커널 launch-bound" 병목 자체가
이 Stage 규모에서는 아직 나타나지 않는다. 습윤+복사+대류가 결합돼 커널 수가 급증하는
Stage 3+에서 동일한 병목이 재현되면 그때 이 파일에 그래프 캡처를 추가하는 것이 맞다
— 지금 추가하면 "아직 필요하지 않은 최적화를 검증되지 않은 채 얹는" 것이라 뗏목
원칙(계획서)에 위배된다고 판단해 명시적으로 보류한다(생략이 아니라 근거 있는 연기).

검증: `m6core/tests/test_transform_fp32.py` — FastSIDycore가 SIDycore와 완전히
동일한 산술(step별 max|fast-eager|==0)을 내는지, HarmonicsFP32 변환이 FP64 대비
어느 정도 오차를 갖는지, 그리고 `tests/test_fp32_fp64_conditioning.py`가 이번
Stage의 필수항목인 FP32/FP64 조건수 실측(§핵심설계결정 2)을 수행한다.
"""
from __future__ import annotations

import torch

from ..core.tags import verify_all_tagged
from .harmonics import Spectral
from .si_solver import SIDycore

C64 = torch.complex64
C128 = torch.complex128

__all__ = ["HarmonicsFP32", "attach_fp32", "SIDycoreFast"]


# ---------------------------------------------------------------------------
# 1) 혼합정밀 변환 (FP32 transforms, FP64 state) — spectral_fp32.py 패턴 승계
# ---------------------------------------------------------------------------
class HarmonicsFP32(Spectral):
    """FP32-transform override. 상태는 파이프라인 호환을 위해 complex128로 반환하되,
    einsum/FFT 자체는 complex64로 수행(RTX 3060류 GPU의 FP64 1/64 처리율을 우회)."""

    def grid_to_spec(self, F):
        Fm = torch.fft.rfft(F.to(torch.float32), dim=-1) / self.I  # complex64
        Fm = Fm[..., : self.N + 1]
        Fnm = torch.einsum("jnm,...jm->...nm", self.Pw0.to(C64), Fm)
        return (Fnm * self.tri).to(C128)

    def spec_to_grid(self, Fnm):
        Fm = torch.einsum("jnm,...nm->...jm", self.P.to(C64), Fnm.to(C64))
        shape = Fm.shape[:-1] + (self.I // 2 + 1,)
        full = torch.zeros(shape, dtype=C64, device=self.dev)
        full[..., : self.N + 1] = Fm
        return (torch.fft.irfft(full, n=self.I, dim=-1) * self.I).to(torch.float64)

    def uv_to_vortdiv(self, u, v):
        U = u * self.cosphi.view(-1, 1)
        V = v * self.cosphi.view(-1, 1)
        Um = torch.fft.rfft(U.to(torch.float32), dim=-1)[..., : self.N + 1] / self.I
        Vm = torch.fft.rfft(V.to(torch.float32), dim=-1)[..., : self.N + 1] / self.I
        m = torch.arange(self.N + 1, device=self.dev).view(1, -1)
        im = (1j * m).to(C64)
        Pw = self.Pw.to(C64)
        Hw = self.Hw.to(C64)
        PwV = torch.einsum("jnm,...jm->...nm", Pw, Vm)
        PwU = torch.einsum("jnm,...jm->...nm", Pw, Um)
        HwU = torch.einsum("jnm,...jm->...nm", Hw, Um)
        HwV = torch.einsum("jnm,...jm->...nm", Hw, Vm)
        zeta = (im * PwV + HwU) / self.a
        delta = (im * PwU - HwV) / self.a
        return (zeta * self.tri).to(C128), (delta * self.tri).to(C128)

    def vortdiv_to_uv(self, zeta, delta):
        n = torch.arange(self.N + 1, device=self.dev, dtype=self.dtype).view(-1, 1)
        inv = torch.zeros_like(n)
        inv[1:] = -self.a ** 2 / (n[1:] * (n[1:] + 1))
        psi = inv.to(C64) * zeta.to(C64)
        chi = inv.to(C64) * delta.to(C64)
        m = torch.arange(self.N + 1, device=self.dev).view(1, -1)
        im = (1j * m).to(C64)
        P = self.P.to(C64)
        H = self.H.to(C64)
        Um = torch.einsum("jnm,...nm->...jm", P, im * chi) - torch.einsum("jnm,...nm->...jm", H, psi)
        Vm = torch.einsum("jnm,...nm->...jm", P, im * psi) + torch.einsum("jnm,...nm->...jm", H, chi)
        Um = Um / self.a
        Vm = Vm / self.a

        def igrid(Xm):
            shape = Xm.shape[:-1] + (self.I // 2 + 1,)
            full = torch.zeros(shape, dtype=C64, device=self.dev)
            full[..., : self.N + 1] = Xm
            return (torch.fft.irfft(full, n=self.I, dim=-1) * self.I).to(torch.float64)

        U = igrid(Um)
        V = igrid(Vm)
        return U / self.cosphi.view(-1, 1), V / self.cosphi.view(-1, 1)

    def curldiv_of_grid(self, Fu, Fv):
        return self.uv_to_vortdiv(Fu, Fv)

    def grad_grid(self, Fnm):
        m = torch.arange(self.N + 1, device=self.dev).view(1, -1)
        im = (1j * m).to(C64)
        P = self.P.to(C64)
        H = self.H.to(C64)
        Fc = Fnm.to(C64)
        dlon_m = torch.einsum("jnm,...nm->...jm", P, im * Fc)
        dlat_m = torch.einsum("jnm,...nm->...jm", H, Fc)

        def igrid(Xm):
            shape = Xm.shape[:-1] + (self.I // 2 + 1,)
            full = torch.zeros(shape, dtype=C64, device=self.dev)
            full[..., : self.N + 1] = Xm
            return (torch.fft.irfft(full, n=self.I, dim=-1) * self.I).to(torch.float64)

        dlon = igrid(dlon_m)
        dlat = igrid(dlat_m)
        cos = self.cosphi.view(-1, 1)
        return dlon / (self.a * cos), dlat / (self.a * cos)


def attach_fp32(dycore: SIDycore) -> SIDycore:
    """dycore.sp의 클래스를 제자리에서 HarmonicsFP32로 교체(edit-free). 이미 생성자가
    지은 행렬(P,H,Pw,Hw,tri 등)을 전부 재사용 — 변환 메서드 6개만 바뀐다."""
    dycore.sp.__class__ = HarmonicsFP32
    return dycore


# ---------------------------------------------------------------------------
# 2) sync-free step — spectral_fast.py 패턴 승계 (산술은 SIDycore.step()과 완전 동일)
# ---------------------------------------------------------------------------
class SIDycoreFast(SIDycore):
    """`SIDycore` + 매 스텝 `torch.equal(_B_Tref, Tref)` D2H sync를 호스트측 1회성
    불리언으로 대체. `Tref`가 런 도중 불변인 경우(예: `SIHeldSuarez.set_reference()`가
    한 번 고정한 뒤 다시 안 바뀜)에만 유효 — steady 분기 산술은 `SIDycore.step()`과
    완전히 동일(bit-exact 대비 대상, `tests/test_transform_fp32.py`에서 확인)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._si_frozen = False

    def step(self, dt: float):
        sp = self.sp
        L = self.L
        if not self._si_frozen:
            if self._Bmat is None:
                self._build_si()
            self._si_frozen = True
        if self._prev is None:
            self._forward_startup(dt)
            return
        # ---- verbatim steady branch (SIDycore.step()과 산술 동일) ----
        zt, dt_, Tt, qt = self.tendencies()
        RTref = (self.rgas * self.Tref).view(L, 1, 1)
        Lam = (sp.nn1 / (sp.a ** 2)).to(torch.complex128)
        Gc = self._si_G.to(torch.complex128)
        tauc = self._si_tau.to(torch.complex128)
        dsc = self._ds.to(torch.complex128)
        Eref_n = torch.einsum("kj,jnm->knm", Gc, self.T) + RTref * self.q.unsqueeze(0)
        NL_d = dt_ - Lam * Eref_n
        NL_T = Tt + torch.einsum("kj,jnm->knm", tauc, self.delta)
        NL_q = qt + (dsc * self.delta).sum(0)
        zp, dp, Tp, qp = self._prev
        Eref_p = torch.einsum("kj,jnm->knm", Gc, Tp) + RTref * qp.unsqueeze(0)
        Bdp = torch.einsum(
            "kj,jnm->knm",
            (self._si_G @ self._si_tau + self.rgas * torch.outer(self.Tref, self.dsig)).to(torch.complex128),
            dp,
        )
        RHS = 2 * dt * NL_d + 2 * dt * Lam * Eref_p + 2 * dt * dt * Lam * (
            torch.einsum("kj,jnm->knm", Gc, NL_T) + RTref * NL_q
        )
        rhs = RHS - 2 * dt * dt * Lam * Bdp
        Ddelta = self._si_solve(rhs, dt * dt)
        delta_new = dp + Ddelta
        delta_avg = dp + 0.5 * Ddelta
        T_new = Tp + 2 * dt * (NL_T - torch.einsum("kj,jnm->knm", tauc, delta_avg))
        q_new = qp + 2 * dt * (NL_q - (dsc * delta_avg).sum(0))
        zeta_new = zp + 2 * dt * zt
        if self.tau_diff > 0:
            damp = 1.0 / (
                1.0 + 2 * dt / self.tau_diff * self._hyper_n.view(1, sp.N + 1, 1).to(torch.complex128)
            )
            zeta_new = zeta_new * damp
            delta_new = delta_new * damp
            T_new = T_new * damp
        g = self.ra
        znf = self.zeta + g * (zp - 2 * self.zeta + zeta_new)
        dnf = self.delta + g * (dp - 2 * self.delta + delta_new)
        Tnf = self.T + g * (Tp - 2 * self.T + T_new)
        qnf = self.q + g * (qp - 2 * self.q + q_new)
        self._prev = (znf * sp.tri, dnf * sp.tri, Tnf * sp.tri, qnf * sp.tri)
        self.zeta = zeta_new * sp.tri
        self.delta = delta_new * sp.tri
        self.T = T_new * sp.tri
        self.q = q_new * sp.tri


verify_all_tagged(__name__, globals())
