"""dycore/harmonics.py — 구면조화(Legendre/FFT) 변환, SI 재유도.

계획서(모듈 아키텍처): "dycore/harmonics.py — spectral.py의 Legendre/FFT 변환 —
SI 재유도 대상(순수 변환수학은 유지되나 정규화 상수·파수 스케일링이 ARAD/OMEGA에
의존하므로 동시 재작성)".

## 무엇이 바뀌고 무엇이 안 바뀌는가

`m5dev/sphere/spectral.py`의 `Spectral` 클래스는 구면조화 변환 자체(정규화 Legendre
`P_n^m`/`H_n^m` 재귀식, Gauss-Legendre 구적, longitude FFT)를 `ARAD=1.0`(단위구)
가정 위에서 구현했다. **변환 알고리즘 자체(재귀식·직교성·FFT)는 구 반지름 `a`의 값과
무관하게 항상 성립하는 순수수학**이므로 이 부분은 그대로 승계한다(재유도 불필요) —
`a`가 어디에 나타나는지는 명확히 두 곳뿐이다:

  1. 라플라시안 고유값 `nabla^2 Y_n^m = -n(n+1)/a^2 Y_n^m` (`self.lap`, `Lam` 사용처)
  2. `u,v <-> zeta,delta` 변환의 `1/a` 인자 (구면 위 물리적 gradient/curl 정의 자체가
     길이척도 `a`를 포함하기 때문 — `grad = (1/a) d/dphi` 류)

이 두 곳이 "정규화상수·파수 스케일링이 ARAD에 의존"한다고 계획서가 지목한 지점이다.
**SI 재유도의 실체는 새 공식을 유도하는 게 아니라, `a`에 무차원 1.0 대신 진짜
`core.units.ARAD`(6.371e6 m)를 대입하는 것** — 부동소수점(FP32/FP64)은 Q16.16
고정소수점과 달리 넓은 동적범위를 가지므로 무차원화로 값을 O(1)에 묶어둘 이유가
없다(이 판단의 상세 근거는 `dycore/si_solver.py` 모듈독스트링 "SI 무차원화 스킴
재유도" 절 참고 — 이 파일이 그 스킴의 실제 근거 기록이다).

`self.mu`(가우스 위도), `self.w`(가우스 가중치), Legendre 재귀식 자체는 순수하게
무차원(각도/삼각함수)이라 전혀 안 바뀐다.

## OMEGA는 왜 이 파일에 없는가

`OMEGA`(자전각속도)는 순수 변환 수학(Legendre/FFT)에는 등장하지 않는다 — 등장하는
곳은 Coriolis 파라미터 `f=2*Omega*sin(lat)`뿐이고, 이는 `dycore/si_solver.py`의
동역학 방정식(운동량 텐던시) 영역이다. 계획서가 "정규화상수·파수 스케일링이
ARAD/OMEGA에 의존"이라 쓴 것은 harmonics+si_solver를 합친 Stage 2 전체를 가리키는
서술이고, 실제 코드 분업에서 OMEGA는 si_solver.py 쪽 책임이다(SPECTRAL.md도 "Vertical
= Simmons-Burridge... 포팅"과 "Coriolis" 절을 별도로 서술하는 것과 동일 경계).

검증: `m6core/tests/test_harmonics.py` — 직교성, 스칼라 왕복(round-trip), 라플라시안
고유값 정확성(SI `a`로 재현), u,v<->zeta,delta 왕복(회전+발산 성분 모두)을
SPECTRAL.md의 Phase-1 정합범위(1e-10~1e-13대)로 재현.
"""
from __future__ import annotations

import math

import numpy as np
import torch

from ..core import units as _units
from ..core.tags import verify_all_tagged

FT = torch.float64  # 구면조화 변환은 FP64 기본(원본 rationale 승계: 보존량 계산의
                     # catastrophic cancellation 방지). FP32 혼합정밀 경로는
                     # dycore/transform_fp32.py에서 실측 후 별도 제공.


class Spectral:
    """구면조화 변환(삼각절단 T_N)을 가우스 격자 위에서 수행.

    `m5dev/sphere/spectral.py::Spectral`의 SI 재유도판. 알고리즘은 verbatim(정규화
    Legendre 재귀·FFT), 유일한 실질 변경은 `radius`가 무차원 1.0이 아니라 진짜
    `core.units.ARAD`[m]이라는 것 — 위 모듈독스트링 참고.
    """

    def __init__(self, N: int = 21, dev: str = "cpu", dtype=FT, radius: float = None):
        self.N = N
        self.dev = dev
        self.dtype = dtype
        # radius 기본값을 함수 인자 평가 시점에 core.units.ARAD로 채운다(모듈최상위
        # 대문자 상수로 재선언하면 verify_all_tagged가 "태깅 안 된 상수"로 오탐하는
        # 함정을 피하는 패턴 — m6core/PROGRESS.md "재사용 가능한 패턴" 승계).
        self.a = float(_units.ARAD) if radius is None else float(radius)
        self.I = 3 * N + 1  # longitudes (quadratic unaliased)
        self.J = (3 * N + 1) // 2 + 1  # Gaussian latitudes
        # --- Gaussian latitudes/weights (roots of P_J) ---
        mu, w = np.polynomial.legendre.leggauss(self.J)  # on [-1,1]
        order = np.argsort(mu)
        mu = mu[order]
        w = w[order]
        self.mu = torch.tensor(mu, device=dev, dtype=dtype)  # sin(lat) (J,)
        self.w = torch.tensor(w, device=dev, dtype=dtype)  # Gauss weights
        self.lat = torch.asin(self.mu.clamp(-1, 1))
        self.cosphi = torch.sqrt(1 - self.mu ** 2)  # cos(lat) (J,)
        self.lon = torch.arange(self.I, device=dev, dtype=dtype) * (2 * math.pi / self.I)
        # --- normalized associated Legendre P_n^m and H_n^m=(1-mu^2)dP/dmu ---
        self._build_legendre()
        # spectral index helpers
        n = torch.arange(N + 1, device=dev, dtype=dtype)
        self.nn1 = (n * (n + 1)).view(N + 1, 1)  # n(n+1)  (N+1,1)
        self.lap = -self.nn1 / (self.a ** 2)  # Laplacian eigenvalue (diag), SI: 1/m^2
        # valid triangular mask  n>=m
        nn, mm = torch.meshgrid(torch.arange(N + 1), torch.arange(N + 1), indexing="ij")
        self.tri = (nn >= mm).to(dev)  # (N+1,N+1) bool  [n,m]

    # -----------------------------------------------------------------------
    def _build_legendre(self):
        N, J = self.N, self.J
        mu = self.mu
        dt = self.dtype
        dev = self.dev
        s = torch.sqrt(1 - mu ** 2)  # sin colat = cosphi
        # build P up to degree N+1 (needed so H_N^m uses the correct P_{N+1})
        NP = N + 1
        Pf = torch.zeros((J, NP + 1, N + 1), device=dev, dtype=dt)  # [j,n,m], n=0..N+1
        Pmm = torch.full((J,), 1.0 / math.sqrt(2.0), device=dev, dtype=dt)  # P_0^0
        Pf[:, 0, 0] = Pmm
        for m in range(1, N + 1):
            Pmm = math.sqrt((2 * m + 1) / (2 * m)) * s * Pmm  # P_m^m
            Pf[:, m, m] = Pmm
        for m in range(0, N + 1):
            if m + 1 <= NP:
                Pf[:, m + 1, m] = math.sqrt(2 * m + 3) * mu * Pf[:, m, m]
            for n in range(m + 2, NP + 1):
                a_nm = math.sqrt((2 * n + 1) * (2 * n - 1) / ((n - m) * (n + m)))
                b_nm = math.sqrt(
                    (2 * n + 1) * (n + m - 1) * (n - m - 1) / ((2 * n - 3) * (n - m) * (n + m))
                )
                Pf[:, n, m] = a_nm * mu * Pf[:, n - 1, m] - b_nm * Pf[:, n - 2, m]
        self.P = Pf[:, : N + 1, :]  # truncated (n=0..N) for transforms
        # H_n^m = (1-mu^2) dP_n^m/dmu = -n eps_{n+1}^m P_{n+1}^m + (n+1) eps_n^m P_{n-1}^m
        eps = torch.zeros((N + 3, N + 1), device=dev, dtype=dt)  # eps[n,m]
        for m in range(N + 1):
            for n in range(max(m, 1), N + 3):
                val = (n * n - m * m) / (4.0 * n * n - 1.0)
                eps[n, m] = math.sqrt(max(val, 0.0))
        H = torch.zeros((J, N + 1, N + 1), device=dev, dtype=dt)
        for m in range(N + 1):
            for n in range(m, N + 1):
                term = torch.zeros(J, device=dev, dtype=dt)
                if n + 1 <= NP:
                    term = term - n * eps[n + 1, m] * Pf[:, n + 1, m]  # uses P_{n+1} up to N+1
                if n - 1 >= m and n - 1 >= 0:
                    term = term + (n + 1) * eps[n, m] * Pf[:, n - 1, m]
                H[:, n, m] = term
        self.H = H
        w = self.w
        inv = 1.0 / (1 - mu ** 2)
        # analysis weight matrices (fold Gauss weight and 1/(1-mu^2))
        self.Pw0 = w.view(J, 1, 1) * self.P  # scalar analysis
        self.Pw = w.view(J, 1, 1) * self.P * inv.view(J, 1, 1)  # vector analysis (1/(1-mu^2))
        self.Hw = w.view(J, 1, 1) * H * inv.view(J, 1, 1)

    # -----------------------------------------------------------------------
    #  scalar transforms  (grid F[...,J,I] real  <->  spec F[...,N+1,N+1] complex)
    # -----------------------------------------------------------------------
    def grid_to_spec(self, F):
        Fm = torch.fft.rfft(F, dim=-1) / self.I  # (...,J, I//2+1)
        Fm = Fm[..., : self.N + 1]  # keep m=0..N  (...,J,N+1)
        Fnm = torch.einsum("jnm,...jm->...nm", self.Pw0.to(torch.complex128), Fm)
        return Fnm * self.tri  # (...,N+1,N+1)

    def spec_to_grid(self, Fnm):
        Fm = torch.einsum("jnm,...nm->...jm", self.P.to(torch.complex128), Fnm)  # (...,J,N+1) complex
        shape = Fm.shape[:-1] + (self.I // 2 + 1,)
        full = torch.zeros(shape, dtype=Fm.dtype, device=self.dev)
        full[..., : self.N + 1] = Fm
        return torch.fft.irfft(full, n=self.I, dim=-1) * self.I

    # -----------------------------------------------------------------------
    #  vorticity/divergence  <->  wind
    # -----------------------------------------------------------------------
    def uv_to_vortdiv(self, u, v):
        """grid u,v (physical east/north [m/s], [...,J,I]) -> spectral zeta, delta [1/s]."""
        U = u * self.cosphi.view(-1, 1)
        V = v * self.cosphi.view(-1, 1)  # U=u cos, V=v cos
        Um = torch.fft.rfft(U, dim=-1)[..., : self.N + 1] / self.I  # (...,J,N+1)
        Vm = torch.fft.rfft(V, dim=-1)[..., : self.N + 1] / self.I
        m = torch.arange(self.N + 1, device=self.dev).view(1, -1)  # (1,N+1)
        im = 1j * m
        Pw = self.Pw.to(torch.complex128)
        Hw = self.Hw.to(torch.complex128)
        # zeta = (1/a)[ im Pw^T V + Hw^T U ] ;  delta = (1/a)[ im Pw^T U - Hw^T V ]
        PwV = torch.einsum("jnm,...jm->...nm", Pw, Vm)
        PwU = torch.einsum("jnm,...jm->...nm", Pw, Um)
        HwU = torch.einsum("jnm,...jm->...nm", Hw, Um)
        HwV = torch.einsum("jnm,...jm->...nm", Hw, Vm)
        zeta = (im * PwV + HwU) / self.a
        delta = (im * PwU - HwV) / self.a
        return zeta * self.tri, delta * self.tri

    def vortdiv_to_uv(self, zeta, delta):
        """spectral zeta,delta [1/s] -> grid u,v (physical east/north [m/s])."""
        n = torch.arange(self.N + 1, device=self.dev, dtype=self.dtype).view(-1, 1)
        inv = torch.zeros_like(n)
        inv[1:] = -self.a ** 2 / (n[1:] * (n[1:] + 1))
        psi = inv * zeta
        chi = inv * delta  # streamfn / velocity potential
        m = torch.arange(self.N + 1, device=self.dev).view(1, -1)
        im = 1j * m
        P = self.P.to(torch.complex128)
        H = self.H.to(torch.complex128)
        Um = torch.einsum("jnm,...nm->...jm", P, im * chi) - torch.einsum("jnm,...nm->...jm", H, psi)
        Vm = torch.einsum("jnm,...nm->...jm", P, im * psi) + torch.einsum("jnm,...nm->...jm", H, chi)
        Um = Um / self.a
        Vm = Vm / self.a

        def igrid(Xm):
            shape = Xm.shape[:-1] + (self.I // 2 + 1,)
            full = torch.zeros(shape, dtype=Xm.dtype, device=self.dev)
            full[..., : self.N + 1] = Xm
            return torch.fft.irfft(full, n=self.I, dim=-1) * self.I

        U = igrid(Um)
        V = igrid(Vm)  # U=u cos, V=v cos
        return U / self.cosphi.view(-1, 1), V / self.cosphi.view(-1, 1)

    def curldiv_of_grid(self, Fu, Fv):
        """spectral curl (-> d zeta/dt part) and div (-> d delta/dt part) of a grid
        vector field (Fu,Fv) given as physical east/north components."""
        return self.uv_to_vortdiv(Fu, Fv)  # same operator (U=Fu cos etc.)

    # -----------------------------------------------------------------------
    #  grid derivatives of a scalar (spectral-accurate), for advection
    # -----------------------------------------------------------------------
    def grad_grid(self, Fnm):
        """spectral scalar -> grid (dF/dlon)/(a cos), (dF/dlat)/a  (physical grad, 1/m 스케일)."""
        m = torch.arange(self.N + 1, device=self.dev).view(1, -1)
        im = 1j * m
        P = self.P.to(torch.complex128)
        H = self.H.to(torch.complex128)
        dlon_m = torch.einsum("jnm,...nm->...jm", P, im * Fnm)  # d/dlon in Fourier
        dlat_m = torch.einsum("jnm,...nm->...jm", H, Fnm)  # (1-mu^2)dF/dmu

        def igrid(Xm):
            shape = Xm.shape[:-1] + (self.I // 2 + 1,)
            full = torch.zeros(shape, dtype=Xm.dtype, device=self.dev)
            full[..., : self.N + 1] = Xm
            return torch.fft.irfft(full, n=self.I, dim=-1) * self.I

        dlon = igrid(dlon_m)
        dlat = igrid(dlat_m)
        cos = self.cosphi.view(-1, 1)
        return dlon / (self.a * cos), dlat / (self.a * cos)

    def global_mean(self, Fgrid):
        """area-weighted global mean of a grid field (Gaussian quadrature)."""
        wj = (self.w * 1.0).view(-1, 1)  # dmu weight; dlon uniform
        return (Fgrid * wj).sum(dim=(-2, -1)).real / (self.I * self.w.sum())


# 자체진단: 이 모듈에 태깅 안 된 대문자 int/float 상수가 새로 추가되면 즉시 실패.
# (현재 모듈최상위 상수는 FT=torch.float64 하나뿐이고 dtype 객체라 스캔 대상이 아님 —
# 향후 실수로 새 물리상수를 여기 module-level에 추가하는 것을 막기 위한 방어적 호출.)
verify_all_tagged(__name__, globals())
