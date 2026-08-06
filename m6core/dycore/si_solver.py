"""dycore/si_solver.py — Simmons-Burridge 연직구조행렬 + 건조 스펙트럴 동역학코어, SI 재유도.

계획서(모듈 아키텍처, §핵심설계결정 1): "dycore/si_solver.py — hpe_si.py의 SB
연직구조행렬 — RGAS/CP/ARAD/OMEGA/하이퍼확산/dt를 하나의 무차원화 스킴으로 동시
재유도(최고난도 모듈)". 이 파일의 모듈독스트링이 그 재유도의 근거 기록이다.

=============================================================================
SI 무차원화 스킴 재유도 (이 세션의 핵심 판단)
=============================================================================

## 1. 기존(hpe_si.py/spectral.py) 무차원화가 실제로 어떤 스킴이었는지 역추적

`hpe_si.py`/`m5dev/sphere/spectral.py`는 `RGAS=1.0, CP=3.5(kappa=2/7), ARAD=1.0`을
쓰고, `spectral_hs.py`의 Held-Suarez 온도프로파일은 `T_SURF_EQ=315.0/300.0,
DTY=60.0/300.0, DTHZ=10.0/300.0, TFLOOR=200.0/300.0`처럼 실제 켈빈값을 항상 300으로
나눈다 — 이건 "온도 스케일 Θ*=300K"를 쓰고 있다는 명시적 증거다. 이 세 앵커
(`L*=ARAD_SI`, `Θ*=300K`, 그리고 이상기체 R*T가 속도^2 차원이라는 사실에서 나오는
속도 스케일 `U*=sqrt(R_SI*Θ*)`)로 전체를 역산하면:

    U* = sqrt(287.05 * 300)              ≈ 293.5 m/s   (RGAS_nondim=1, T_nondim=T/Θ*
                                                          이므로 R_SI*Θ* = U*^2)
    T* = L*/U* = 6.371e6 / 293.5         ≈ 21704 s ≈ 6.03 시간   (이류 시간스케일)
    Omega_nondim = OMEGA_SI * T*
                 = 7.292e-5 * 21704      ≈ 1.583

**정정(2026-08-05, 독립 비판적 감사에서 발견·감독이 직접 원문 재대조 확인)**:
아래 원래 서술은 `SPECTRAL.md`의 **서로 다른 두 실험을 혼동**했다 — Ω=2.0→39.1°는
"코스T21+압축τ" 조건(45일런, 95-103행)이 아니라 **"T42+표준τ=40 평형런(160일,
105-138행)"**에서 나온 결과다(원문 128행 "Definitive standard-τ equilibrium runs
... correct them"이 명시적으로 앞의 압축τ 스윕을 대체한다고 밝힘). 즉 Ω=2.0은
"저해상도+압축타임스케일을 보정하려 우연히 맞춘 값"이 아니라, **T42/표준τ라는
"깨끗한" 기준조건에서도 39.1°를 내는 값**이었다 — 같은 표에서 Ω=1.5(실제지구
무차원값 1.583에 더 가까움)는 오히려 50.7°(목표대 30-45° 밖)로 나온다. 산술
(U*/T*/Ω_nondim≈1.583)은 맞지만, "실제지구 Ω를 쓰면 문제가 저절로 풀린다"는
인과서사는 원문이 뒷받침하지 않는다 — **미해결로 재개방**: T42+표준τ+실제Ω(1.583)
런을 직접 돌려 39.1°/50.7° 사이 어디에 떨어지는지 확인하기 전까지는, 이번 SI
재구현의 T21/150일 결과(30-45° 안쪽)가 "미스터리 해결"이 아니라 "T21 특유의
효과일 수 있다"는 가능성을 배제할 수 없다(§4 아래 결과는 T21에서만 실측됐음,
T42 재확인이 여전히 필요 — PROGRESS.md 미결사항 5번과 동일 항목).

## 2. 이번 재설계의 결정: 무차원화 스킴을 새로 만들지 않고 진짜 SI(차원형)로 간다

Q16.16 고정소수점은 값이 표현범위(대략 [-32768, 32768) 근방, 16비트 소수부 정밀도)를
벗어나면 오버플로/정밀도손실이 나므로 "모든 상태변수가 O(1)"이어야 했다 — 이게
RGAS=1, ARAD=1 무차원화의 존재 이유였다. FP32/FP64는 부동소수점이라 8/11비트
지수부로 072~10^38(FP32)/10^-308~10^308(FP64) 동적범위를 가지므로 이 제약이
원천적으로 없다. 계획서 지시(§핵심설계결정 1) "프로그노스틱 변수는... 전체 SI
단위로 표현(ps[Pa], T[K])"도 이와 일치한다. 따라서:

  - `RGAS=R_D=287.05, CP=CP_D=1004.64, ARAD=6.371e6, OMEGA=7.292e-5`를 core/units.py의
    실측 SI값 그대로 사용(재정의 없음, import) — "상수교체"가 아니라 6개 전부를 동시에
    SI로 놓는 것이 애초에 유일하게 일관된 선택.
  - 상태변수 `zeta,delta`[1/s], `T`[K]는 SI 그대로 저장.
  - `dt`는 실초(seconds), 하이퍼확산은 `tau_diff`(초 단위 e-folding time)로 지정 —
    하이퍼확산 항 자체가 이미 원본에서 `(n(n+1)/(N(N+1)))^p`로 **파수를 truncation
    파수 N으론 정규화**해뒀기 때문에(스케일불변 형태), `a`/`Omega`와 무관하게
    `tau_diff`만 초 단위로 넣으면 끝난다 — 재유도가 필요했던 것은 이 파라미터의
    "물리적으로 타당한 절대값"을 고르는 것(§5)이지 공식 자체가 아니었다.

## 3. 구조적 수정: `q = ln(ps)` -> `q = ln(ps/P0)`

원본은 `ps~1`(무차원, O(1))이라 `q=ln(ps)`가 문제없었다. SI에서 `ps~1e5 Pa`이므로
`ln(ps)`도 수학적으로는 문제없지만(로그는 인자가 무차원이어야 "물리적으로" 정확하나,
`grad(ln ps)=grad(ps)/ps`뿐이라 상수 오프셋은 미분에서 사라짐), 이대로 두면 `q`값이
`ln(1e5)≈11.5`대에 상수항으로 고정돼 있다가 섭동만 미소해서 상대오차 관점에서
컨디셔닝이 나빠진다(FP32에서 11.5+0.0001을 저장하면 유효자리 손실). `P0=1e5 Pa`
(core/units.py 기존 앵커, 재정의 없음)로 나눠 `q=ln(ps/P0)`로 두면 `q~O(±0.05)`
범위로 유지되어 원본의 `q~ln(1±0.05)~O(0.05)` 컨디셔닝을 SI에서도 그대로 재현한다.
**이건 상수교체가 아니라 명시적 구조수정**이므로 여기 기록한다 — `si_solver.py`
전역에서 `ps = P0*exp(q)`, `grad(q) = grad(ps)/ps`(P0는 상수라 미분에서 소거, 원본
수식과 완전히 동일)로 일관되게 적용.

## 4. Held-Suarez 강제: Ω 스윕이 아니라 실제 지구값 + 표준(1994) 타임스케일

이번 SI 재구현은 §1의 발견에 따라 **Ω 스윕으로 "맞는 값"을 찾는 대신, 실제 지구
`OMEGA=7.292e-5/s`와 Held & Suarez(1994) 원논문 표준 타임스케일
(`tau_strat=40일, tau_eq=4일, tau_fric=1일, sigma_b=0.7`)을 그대로 사용해 제트가
어디에 정착하는지 직접 측정한다. `SPECTRAL.md`가 예측한 "T42+표준타임스케일에서
30~45°로 수렴"이 SI 전환 후 실제로 확인되는지가 이번 스모크런의 검증 대상이다(T21로
해상도는 낮추되 타임스케일은 표준값 사용 — 완전한 T42 재현은 계획서 범위 밖의 별도
고해상도 런이므로 이번엔 "방향성 정합"만 확인).

## 5. dt·하이퍼확산의 물리적 절대값 선택 근거(§완료판정기준 "유도근거 의무기록")

  - `DT_DEFAULT_S=1800s`(30분): T21 격자간격(적도 arc length `a*(2*pi/I)`≈625km)에서
    최대 예상 풍속(HS 제트 40~50 m/s)에 대한 명시적 CFL 여유(`cfl_advective_dt_s()`
    헬퍼로 아래 계산 가능, 안전계수 0.35 기준 ~4400s)보다 보수적이며, `m6core`
    Stage1(`radiation/column_rce.py`)에서 이미 같은 값(1800s)이 명시적 안정성 실험
    (explicit Euler 발산 방지)으로 채택된 전례와 일치시켜 Stage 간 시간축 일관성도
    확보(PROGRESS.md Stage1 "수치안정성 함정" 항목 참고). 실측 안정성은
    `tests/test_si_solver.py`의 S-rest 게이트(다수 스텝 무발산)로 재확인한다.
  - `TAU_DIFF_DEFAULT_S=21600s`(6시간): 표준 스펙트럴 GCM(T21급) 하이퍼확산 관행값
    범위(수시간)에서 선택한 **수치 안정화 노브**(FREE 태깅, 문헌 물리량 아님) —
    원본 `tau_diff=0.5`(무차원 시간단위)는 Ω스윕에 따라 T_rot 자체가 바뀌는 상대값이라
    직접 환산이 성립하지 않으므로(§1 참고) 그대로 이식하지 않고 SI 절대값을 새로
    골랐다. 실측은 `tests/test_si_solver.py`의 안정성/스펙트럼 억제 확인으로.

검증: `m6core/tests/test_si_solver.py`가 `hpe_si.py`/`spectral.py` gate_diag(B
양정치성)·S-rest(정지상태 안정성)·S-conserve(질량/에너지/각운동량 보존)를 SI 코드로
재현하고, 저해상도(N=21) GPU 스모크로 Held-Suarez 정상상태 제트를 진단한다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import torch

from ..core import units as _units
from ..core.tags import ConstSource, const, verify_all_tagged
from .harmonics import Spectral

__all__ = [
    "SIDycore",
    "SIHeldSuarez",
    "sigma_half",
    "cfl_advective_dt_s",
]


# ---------------------------------------------------------------------------
# 수치 안정화 노브 (FREE — 문헌 물리량 아님, §5 근거)
# ---------------------------------------------------------------------------


@const(
    source=ConstSource.FREE,
    ref=(
        "T21(격자간격~625km, §5) 기준 시간스텝. m6core Stage1 column_rce.py가 동일한 "
        "1800s를 명시적 안정성 실험(explicit Euler 발산 방지)으로 이미 채택한 전례와 "
        "시간축을 맞춘 수치 선택 — CFL 여유(cfl_advective_dt_s())보다 보수적. "
        "tests/test_si_solver.py S-rest 게이트로 실측 재확인."
    ),
)
def DT_DEFAULT_S():
    return 1800.0  # s


@const(
    source=ConstSource.FREE,
    ref=(
        "하이퍼확산 truncation 파수 e-folding 시간(초). 표준 T21급 스펙트럴 GCM 관행값 "
        "범위(수시간)에서 선택 — 원본 무차원 tau_diff=0.5는 Omega 스윕별 T_rot이 달라 "
        "직접 환산 불가(모듈독스트링 §5)이므로 새로 고른 수치 안정화 노브."
    ),
)
def TAU_DIFF_DEFAULT_S():
    return 21600.0  # s (6h)


@const(
    source=ConstSource.FREE,
    ref="Robert-Asselin 시간필터 계수 표준 관행범위(Robert 1966/Asselin 1972, 통상 0.03~0.2).",
)
def RA_FILTER_DEFAULT():
    return 0.05


@const(
    source=ConstSource.FREE,
    ref="CFL 자문용 안전계수(명시적 이류 리프프로그 한계 대비 여유폭) — 진단 헬퍼 전용 노브.",
)
def CFL_SAFETY_DEFAULT():
    return 0.35


# ---------------------------------------------------------------------------
# Held-Suarez(1994) 표준 강제 상수 — LIT, Stage0 CANDIDATE 규율 승계
# ---------------------------------------------------------------------------
# STAGE0_BASELINE.md가 TAU_FRIC(Held&Suarez 1994, ~1일)을 CANDIDATE로 이미 등재해뒀다.
# 여기서는 그 문헌값 세트를 동역학코어 강제항에 실제로 도입하므로 동일 소스(LIT)로
# 독립 태깅한다(모듈별 자체 태깅 패턴, m6core/PROGRESS.md 승계) — 상태는 기본
# CANDIDATE 유지: 이번 라운드의 T21 스모크런은 "정성적 방향성"만 확인하고, ADOPTED
# 승격은 계획서가 요구하는 완전한 3D 결합+장기 스모크(Stage3+)에서 판단한다.


@const(
    source=ConstSource.LIT,
    ref="Held & Suarez (1994) Table 1: equatorial surface equilibrium temperature.",
)
def HS_T_SURF_EQ_K():
    return 315.0  # K


@const(
    source=ConstSource.LIT,
    ref="Held & Suarez (1994) Table 1: equator-pole equilibrium temperature contrast Delta_y.",
)
def HS_DELTA_Y_K():
    return 60.0  # K


@const(
    source=ConstSource.LIT,
    ref="Held & Suarez (1994) Table 1: vertical potential-temperature contrast Delta_theta_z.",
)
def HS_DELTA_Z_K():
    return 10.0  # K


@const(
    source=ConstSource.LIT,
    ref="Held & Suarez (1994) Table 1: stratospheric equilibrium temperature floor.",
)
def HS_T_STRAT_FLOOR_K():
    return 200.0  # K


@const(
    source=ConstSource.LIT,
    ref="Held & Suarez (1994) Table 1: boundary-layer friction/relaxation onset sigma_b.",
)
def HS_SIGMA_B():
    return 0.7


@const(
    source=ConstSource.LIT,
    ref="Held & Suarez (1994): stratospheric/free-atmosphere Newtonian relaxation time tau_a=40 days.",
)
def HS_TAU_STRAT_DAYS():
    return 40.0


@const(
    source=ConstSource.LIT,
    ref="Held & Suarez (1994): equilibrium (boundary-layer) Newtonian relaxation time tau_s=4 days.",
)
def HS_TAU_EQ_DAYS():
    return 4.0


@const(
    source=ConstSource.LIT,
    ref="Held & Suarez (1994): boundary-layer Rayleigh friction time tau_f=1 day (STAGE0_BASELINE.md TAU_FRIC과 동일 문헌근거).",
)
def HS_TAU_FRIC_DAYS():
    return 1.0


_SECONDS_PER_DAY = 86400.0  # 순수 단위환산(물리상수 아님, 태깅 대상 아님)


# ---------------------------------------------------------------------------
# sigma 좌표 헬퍼 (순수수학, 무차원 — m5dev/config.py::sigma_half와 동일 공식을
# m6core 자체 파일로 재구현. m5dev는 참조 전용이라 import하지 않는다)
# ---------------------------------------------------------------------------


def sigma_half(L: int, stretch: float = 1.0, device=None, dtype=None) -> torch.Tensor:
    """sigma 반정수(half-level, 경계면) 좌표 (L+1,), top=0..surface=1.

    stretch=1.0 -> 균등(uniform). stretch>1 -> 상층에 층 밀집(대류권계면 해상도 개선).
    무차원 순수기하 함수라 SI 재유도 대상 아님(m5dev/config.py::sigma_half와 동일식).
    """
    xi = torch.linspace(0.0, 1.0, L + 1, device=device, dtype=dtype)
    if stretch == 1.0:
        return xi
    return xi.pow(stretch)


def cfl_advective_dt_s(sp: Spectral, u_max: float = 50.0, safety: float = None) -> float:
    """명시적 이류(advection) CFL 자문값 [s] — 실제 채택 dt(DT_DEFAULT_S)를 고르기 위한
    진단 헬퍼(§5). `dt < safety * dx / u_max`, `dx`=적도 호길이 간격 `a*(2*pi/I)`.
    """
    if safety is None:
        safety = CFL_SAFETY_DEFAULT
    dlam = 2.0 * math.pi / sp.I
    dx = sp.a * dlam
    return safety * dx / u_max


# ---------------------------------------------------------------------------
#  SIDycore — 건조 스펙트럴 동역학코어 (vorticity-divergence, sigma, SB vertical), SI
# ---------------------------------------------------------------------------
class SIDycore:
    """`m5dev/sphere/spectral.py::SpectralDycore`의 SI 재유도판.

    상태: `zeta,delta`[1/s] (L,N+1,N+1) complex128, `T`[K] (L,N+1,N+1) complex128,
    `q=ln(ps/P0)`[무차원] (N+1,N+1) complex128(§3). `omega`는 자전각속도[rad/s] —
    기본값은 실제 지구 `core.units.OMEGA`(§4), 필요시 감도시험용으로 override 가능.
    """

    def __init__(
        self,
        N: int = 21,
        L: int = 20,
        stretch: float = 1.6,
        omega: Optional[float] = None,
        dev: str = "cpu",
        dtype=torch.float64,
    ):
        self.sp = Spectral(N=N, dev=dev, dtype=dtype)  # radius=ARAD (SI) by default
        self.N, self.L = N, L
        self.dev, self.dtype = dev, dtype
        self.omega = float(_units.OMEGA) if omega is None else float(omega)
        self.rgas = float(_units.R_D)
        self.cp = float(_units.CP_D)
        self.kappa = float(_units.KAPPA)
        self.p0 = float(_units.P0)
        sp = self.sp
        # --- sigma coordinate + SB half-level weights (알고리즘 verbatim, 무차원) ---
        sigh = sigma_half(L, stretch, device=dev, dtype=dtype)
        self.sigh = sigh
        self.sig = 0.5 * (sigh[:-1] + sigh[1:])
        self.dsig = sigh[1:] - sigh[:-1]
        self._ds = self.dsig.view(L, 1, 1)
        beta = torch.zeros(L, device=dev, dtype=dtype)
        alpha = torch.zeros(L, device=dev, dtype=dtype)
        alpha[0] = math.log(2.0)
        for k in range(1, L):
            beta[k] = math.log((sigh[k + 1] / sigh[k]).item())
            alpha[k] = 1.0 - (sigh[k] / self.dsig[k]).item() * beta[k]
        self._sb_a1d = alpha
        self._sb_b1d = beta
        self._sb_alpha = alpha.view(L, 1, 1)
        self._sb_beta = beta.view(L, 1, 1)
        # --- Coriolis f = 2 Omega sin(lat) [1/s] ---
        self.f = (2 * self.omega * sp.mu).view(-1, 1).expand(sp.J, sp.I).contiguous()
        # --- prognostic spectral state (complex) ---
        cz = lambda: torch.zeros((L, N + 1, N + 1), device=dev, dtype=torch.complex128)
        self.zeta = cz()
        self.delta = cz()
        self.T = cz()
        self.q = torch.zeros((N + 1, N + 1), device=dev, dtype=torch.complex128)  # ln(ps/P0)
        self.Tref = torch.full((L,), float(_units.T0), device=dev, dtype=dtype)  # K
        self._Bmat = None
        self._B_Tref = None
        # 하이퍼확산: 원본과 동일하게 파수를 truncation N으로 정규화(스케일불변, §2) ->
        # tau_diff만 SI 초로 넣으면 됨.
        self.diff_order = 2  # nabla^(2*order); 2 = nabla^4
        nn1 = sp.nn1.squeeze(-1)  # (N+1,)
        self._hyper_n = (nn1 / (N * (N + 1))) ** self.diff_order  # normalized, =1 at n=N
        self.tau_diff = 0.0  # [s] set per-run; 0 = off
        # --- 하이퍼확산 KE 소산 캡처(옵트인, 2026-08-06 문제B 에너지 장부 완성) ---
        # coupled_step.step()이 True로 켜면 step()의 감쇠 직전/직후 u,v를 그리드로
        # 복원해 셀단위 KE 소거량(J/kg, 이번 감쇠 이벤트분)을 last_damp_ke에 남긴다 —
        # 마찰열(frictional heating) 재주입용. False(기본)면 추가 연산 정확히 0이라
        # 순수 dycore 사용처(Held-Suarez 게이트 등)는 bitwise 무영향.
        self.capture_damp_ke = False
        self.last_damp_ke = None  # (L,J,I) J/kg, capture on + tau_diff>0 스텝에서만 실값
        self.ra = RA_FILTER_DEFAULT
        self._prev = None  # previous time level (for leapfrog)

    # ---- SB vertical-structure matrix (알고리즘 verbatim, RGAS만 SI) ----
    def _build_si(self):
        L = self.L
        R = self.rgas
        ds = self.dsig
        Tref = self.Tref
        sigh = self.sigh
        al = self._sb_a1d
        be = self._sb_b1d
        dev, dt = self.dev, self.dtype
        G = torch.zeros((L, L), device=dev, dtype=dt)
        for k in range(L):
            G[k, k] = R * al[k]
            for j in range(k + 1, L):
                G[k, j] = R * be[j]

        def LT(D):
            A = ds * D
            Dtot = A.sum()
            cum = torch.cumsum(A, 0)
            Cdot = torch.zeros(L + 1, device=dev, dtype=dt)
            for mm in range(1, L):
                Cdot[mm] = sigh[mm] * Dtot - cum[mm - 1]
            out = torch.zeros(L, device=dev, dtype=dt)
            for k in range(L):
                up = (Tref[k + 1] - Tref[k]) if k < L - 1 else Tref.new_tensor(0.0)
                dn = (Tref[k] - Tref[k - 1]) if k > 0 else Tref.new_tensor(0.0)
                vadv = -(Cdot[k + 1] * up + Cdot[k] * dn) / (2 * ds[k])
                s_below = cum[k] - A[k]
                omp = -(al[k] * A[k] + (be[k] if k > 0 else 0.0) * s_below) / ds[k]
                out[k] = vadv + self.kappa * Tref[k] * omp
            return out

        tau = torch.zeros((L, L), device=dev, dtype=dt)
        eye = torch.eye(L, device=dev, dtype=dt)
        for j in range(L):
            tau[:, j] = -LT(eye[:, j])
        B = G @ tau + R * torch.outer(Tref, ds)
        self._Bmat = B
        self._B_Tref = Tref.clone()
        self._si_G = G
        self._si_tau = tau
        D12 = torch.diag(torch.sqrt(ds))
        Di12 = torch.diag(1.0 / torch.sqrt(ds))
        Bs = 0.5 * (D12 @ B @ Di12 + (D12 @ B @ Di12).T)
        cn2, Q = torch.linalg.eigh(Bs)
        self.cn2 = cn2  # 등가심도 파속^2 [m^2/s^2] (SI: 물리적으로 의미있는 값)
        self._P = Di12 @ Q
        self._Pinv = Q.T @ D12

    # ---- grid <-> spectral for the whole state ----
    def to_grid(self):
        sp = self.sp
        zg = sp.spec_to_grid(self.zeta)
        dg = sp.spec_to_grid(self.delta)
        Tg = sp.spec_to_grid(self.T)
        qg = sp.spec_to_grid(self.q)
        u, v = sp.vortdiv_to_uv(self.zeta, self.delta)
        return zg, dg, Tg, qg, u, v

    def ps_of(self, qg):
        """q=ln(ps/P0) -> ps [Pa] (§3)."""
        return self.p0 * torch.exp(qg)

    def geopotential(self, Tg, ps):
        L, sp = self.L, self.sp
        ph = self.sigh.view(L + 1, 1, 1) * ps.view(1, sp.J, sp.I)  # half-level pressure [Pa]
        lnph = torch.log(ph.clamp(min=1e-6))
        Phi_half = torch.zeros((L + 1, sp.J, sp.I), device=self.dev, dtype=self.dtype)
        for k in range(L - 1, -1, -1):
            Phi_half[k] = Phi_half[k + 1] + self.rgas * Tg[k] * (lnph[k + 1] - lnph[k])
        return Phi_half[1:] + self.rgas * Tg * self._sb_alpha  # [m^2/s^2]

    def tendencies(self):
        sp = self.sp
        L = self.L
        zg, dg, Tg, qg, u, v = self.to_grid()
        ps = self.ps_of(qg)  # [Pa], §3
        eta = zg + self.f  # absolute vorticity [1/s] (L,J,I)
        # gradients of q and T (physical, 1/m and K/m) via spectral
        qx, qy = sp.grad_grid(self.q)  # grad(ln(ps/P0)) = grad(ps)/ps  (P0 상수라 소거, §3)
        Tx, Ty = sp.grad_grid(self.T)
        Tp = Tg - self.Tref.view(L, 1, 1)  # T' = T - Tref [K]
        # --- vertical mass divergence  A[k] = dsig*div(ps V) = dsig*ps*(delta + v.grad q) ---
        vgradq = u * qx.unsqueeze(0) + v * qy.unsqueeze(0)
        A = self._ds * ps.unsqueeze(0) * (dg + vgradq)
        cumA = torch.cumsum(A, dim=0)
        Dtot = A.sum(0, keepdim=True)
        Cdot = torch.zeros((L + 1, sp.J, sp.I), device=self.dev, dtype=self.dtype)
        for mm in range(1, L):
            Cdot[mm] = self.sigh[mm] * Dtot[0] - cumA[mm - 1]

        def vadv(F):
            dF = torch.zeros((L + 1, sp.J, sp.I), device=self.dev, dtype=self.dtype)
            dF[1:L] = F[1:] - F[:-1]
            return -(Cdot[1:] * dF[1:] + Cdot[:-1] * dF[:-1]) / (2 * self._ds * ps.unsqueeze(0))

        Phi = self.geopotential(Tg, ps)
        K = 0.5 * (u * u + v * v)
        E = Phi + K
        Fu = eta * v + vadv(u) - self.rgas * Tp * qx.unsqueeze(0)
        Fv = -eta * u + vadv(v) - self.rgas * Tp * qy.unsqueeze(0)
        zeta_t, div_F = sp.uv_to_vortdiv(Fu, Fv)
        E_nm = sp.grid_to_spec(E)
        Lam = sp.nn1 / (sp.a ** 2)  # [1/m^2]
        RTref = (self.rgas * self.Tref).view(L, 1, 1)
        delta_t = div_F + Lam * E_nm + Lam * RTref * self.q
        cumA_excl = cumA - A
        omega_over_p = vgradq - (self._sb_alpha * A + self._sb_beta * cumA_excl) / (self._ds * ps.unsqueeze(0))
        dT = -(u * Tx + v * Ty) + vadv(Tg) + self.kappa * Tg * omega_over_p
        T_t = sp.grid_to_spec(dT)
        dq = -(self._ds * (dg + vgradq)).sum(0)
        q_t = sp.grid_to_spec(dq)
        return zeta_t, delta_t, T_t, q_t

    def _si_solve(self, RHSdelta, coef):
        """modal Helmholtz solve  (I + coef*Lam*B) X = RHSdelta  per spectral n."""
        sp = self.sp
        L = self.L
        Lam = (sp.nn1 / (sp.a ** 2)).to(torch.complex128)
        fmod = torch.einsum("lk,knm->lnm", self._Pinv.to(torch.complex128), RHSdelta)
        denom = 1.0 + coef * Lam.view(1, sp.N + 1, 1) * self.cn2.view(L, 1, 1).to(torch.complex128)
        return torch.einsum("kl,lnm->knm", self._P.to(torch.complex128), fmod / denom)

    def _forward_startup(self, dt):
        sp = self.sp
        L = self.L
        self.last_damp_ke = None  # 스타트업 스텝은 감쇠 없음 — 스테일 캡처 방지
        zt, dt_, Tt, qt = self.tendencies()
        a = 0.5 * dt
        RTref = (self.rgas * self.Tref).view(L, 1, 1)
        Lam = (sp.nn1 / (sp.a ** 2)).to(torch.complex128)
        RHSgeo = torch.einsum("kj,jnm->knm", self._si_G.to(torch.complex128), dt * Tt) + RTref * (dt * qt).unsqueeze(0)
        rhs = dt * dt_ + a * Lam * RHSgeo
        dD = self._si_solve(rhs, a * a)
        prev = (self.zeta.clone(), self.delta.clone(), self.T.clone(), self.q.clone())
        self.zeta = self.zeta + dt * zt
        self.delta = self.delta + dD
        self.T = self.T + dt * Tt - a * torch.einsum("kj,jnm->knm", self._si_tau.to(torch.complex128), dD)
        self.q = self.q + dt * qt - a * (self._ds.to(torch.complex128) * dD).sum(0)
        self._prev = prev

    def step(self, dt: float):
        """leapfrog + Robert-Asselin + semi-implicit (Kwizak-Robert). `dt` in SI seconds."""
        sp = self.sp
        L = self.L
        if self._Bmat is None or not torch.equal(self._B_Tref, self.Tref):
            self._build_si()
        if self._prev is None:
            self._forward_startup(dt)
            return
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
        self.last_damp_ke = None  # 이번 스텝 캡처분만 유효(스테일 방지)
        if self.tau_diff > 0:
            damp = 1.0 / (
                1.0 + 2 * dt / self.tau_diff * self._hyper_n.view(1, sp.N + 1, 1).to(torch.complex128)
            )
            if self.capture_damp_ke:
                _ua, _va = sp.vortdiv_to_uv(zeta_new * sp.tri, delta_new * sp.tri)
            zeta_new = zeta_new * damp
            delta_new = delta_new * damp
            T_new = T_new * damp
            if self.capture_damp_ke:
                # 감쇠 이벤트의 셀단위 KE 소거(J/kg). tri 마스크는 저장 규약(아래
                # self.zeta=... * sp.tri)과 동일 — 실제 프로그노스틱 상태 기준 소산.
                # 감쇠는 스펙트럼 대각(진폭 축소)이라 전구적분은 양(Parseval)이지만
                # 국소적으로는 음일 수 있다(∇⁴ 재배치) — 그대로 둔다(정확 장부).
                _ub, _vb = sp.vortdiv_to_uv(zeta_new * sp.tri, delta_new * sp.tri)
                self.last_damp_ke = 0.5 * ((_ua * _ua + _va * _va) - (_ub * _ub + _vb * _vb))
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

    # ---- diagnostics ----
    def max_speed(self):
        u, v = self.sp.vortdiv_to_uv(self.zeta, self.delta)
        return torch.sqrt(u * u + v * v).max().item()

    def wind_grid(self):
        return self.sp.vortdiv_to_uv(self.zeta, self.delta)

    def _wj(self):
        return self.sp.w.view(-1, 1)

    def total_mass(self):
        ps = self.ps_of(self.sp.spec_to_grid(self.q))
        return (ps * self._wj()).sum().item()

    def total_energy(self):
        zg, dg, Tg, qg, u, v = self.to_grid()
        ps = self.ps_of(qg)
        ke = 0.5 * (u * u + v * v)
        col = ((ke + self.cp * Tg) * self._ds).sum(0) * ps
        return (col * self._wj()).sum().item()

    def axial_angular_momentum(self):
        zg, dg, Tg, qg, u, v = self.to_grid()
        ps = self.ps_of(qg)
        cos = self.sp.cosphi.view(-1, 1)
        Mcol = ((self.omega * self.sp.a * cos + u) * self.sp.a * cos * self._ds).sum(0) * ps
        return (Mcol * self._wj()).sum().item()

    def c_eq2(self):
        """external-mode equivalent wave speed^2 [m^2/s^2] = R * mass-weighted Tref."""
        return (self.rgas * (self.dsig * self.Tref).sum()).item()

    # ---- initial states ----
    def set_rest(self, T0: Optional[float] = None):
        T0v = float(_units.T0) if T0 is None else float(T0)
        self.zeta.zero_()
        self.delta.zero_()
        self.T.zero_()
        self.q.zero_()
        self.T[:, 0, 0] = T0v * math.sqrt(2.0)  # P_0^0=1/sqrt2 -> grid value T0
        self.Tref = torch.full((self.L,), T0v, device=self.dev, dtype=self.dtype)
        self._Bmat = None
        self._prev = None


# ---------------------------------------------------------------------------
#  SIHeldSuarez — Held-Suarez(1994) 강제, SI 재유도 (m5dev/sphere/spectral_hs.py 승계)
# ---------------------------------------------------------------------------
class SIHeldSuarez:
    """`spectral_hs.py::HSSpectral`의 SI 재유도판. §4 근거: Ω 스윕이 아니라 실제 지구
    Ω(SIDycore 기본값)와 표준 HS(1994) 타임스케일(초 단위)을 그대로 사용한다."""

    def __init__(self, d: SIDycore, tau_a_days: float = None, tau_s_days: float = None, tau_f_days: float = None):
        self.d = d
        sp = d.sp
        tau_a = HS_TAU_STRAT_DAYS if tau_a_days is None else tau_a_days
        tau_s = HS_TAU_EQ_DAYS if tau_s_days is None else tau_s_days
        tau_f = HS_TAU_FRIC_DAYS if tau_f_days is None else tau_f_days
        self.k_a = 1.0 / (tau_a * _SECONDS_PER_DAY)  # [1/s]
        self.k_s = 1.0 / (tau_s * _SECONDS_PER_DAY)
        self.k_f = 1.0 / (tau_f * _SECONDS_PER_DAY)
        lat = sp.lat.view(-1, 1)
        self.sin2 = torch.sin(lat) ** 2
        self.cos2 = torch.cos(lat) ** 2
        self.cos4 = self.cos2 ** 2
        self.sig = d.sig.view(-1, 1, 1)
        blf = ((self.sig - HS_SIGMA_B) / (1 - HS_SIGMA_B)).clamp(min=0.0)
        self.blf = blf
        self.k_T = self.k_a + (self.k_s - self.k_a) * blf * self.cos4.unsqueeze(0)  # (L,J,1) [1/s]
        self.k_v = (self.k_f * blf).view(d.L)  # (L,) [1/s]

    def T_eq(self, ps):
        """Held & Suarez (1994) 평형온도 [K] — 표준식 그대로, `p/p0` ratio는 SI ps/P0."""
        d = self.d
        p_ratio = (self.sig * ps.unsqueeze(0)) / d.p0  # 무차원 (sigma*ps/p0)
        lnp = torch.log(p_ratio.clamp(min=1e-6))
        Teq = (
            HS_T_SURF_EQ_K - HS_DELTA_Y_K * self.sin2.unsqueeze(0) - HS_DELTA_Z_K * lnp * self.cos2.unsqueeze(0)
        ) * p_ratio.clamp(min=1e-6) ** d.kappa
        return torch.clamp(Teq, min=HS_T_STRAT_FLOOR_K)

    def apply(self, dt: float):
        d = self.d
        fac = (1.0 / (1.0 + dt * self.k_v)).view(d.L, 1, 1).to(torch.complex128)
        d.zeta = d.zeta * fac
        d.delta = d.delta * fac
        Tg = d.sp.spec_to_grid(d.T)
        ps = d.ps_of(d.sp.spec_to_grid(d.q))
        Teq = self.T_eq(ps)
        Tg = (Tg + dt * self.k_T * Teq) / (1.0 + dt * self.k_T)
        d.T = d.sp.grid_to_spec(Tg)

    def set_reference(self):
        d = self.d
        sp = d.sp
        ps = torch.full((sp.J, sp.I), d.p0, dtype=d.dtype, device=d.dev)
        Teq = self.T_eq(ps)
        w = sp.w.view(1, -1, 1)
        d.Tref = (Teq * w).sum(dim=(1, 2)) / (sp.I * sp.w.sum())
        d._Bmat = None
        d._build_si()


@dataclass(frozen=True)
class ZonalMean:
    """zonal-mean(m=0) 진단 결과 — SPECTRAL.md Phase-3 스타일 잭 위치/속도 보고용."""

    ubar: torch.Tensor  # (L,J) [m/s]
    Tbar: torch.Tensor  # (L,J) [K]
    lat_deg: torch.Tensor  # (J,)
    sig: torch.Tensor  # (L,)


def zonal_mean_uT(d: SIDycore) -> ZonalMean:
    u, v = d.wind_grid()
    Tg = d.sp.spec_to_grid(d.T)
    ubar = u.mean(dim=-1)
    Tbar = Tg.mean(dim=-1)
    lat_deg = d.sp.lat * 180.0 / math.pi
    return ZonalMean(ubar=ubar, Tbar=Tbar, lat_deg=lat_deg, sig=d.sig)


verify_all_tagged(__name__, globals())
