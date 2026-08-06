"""moist/transport.py — 수증기 트레이서(qv) 수송, vorticity-divergence 스펙트럴
프레임에 대한 SI 설계.

계획서(모듈 아키텍처)에는 이 파일이 명시돼 있지 않다(v1/v2 계획 모두 "트레이서
수송을 어디에 어떻게 넣을지"를 Stage3의 **설계 결정 사항**으로 남겨뒀다 —
PROGRESS.md Stage2 "착수 전 확인 필요/함정" #2). 오케스트레이터 지시(Stage3
작업항목 4)에 따라 이 파일이 그 설계 결정의 구현체다.

=============================================================================
설계 결정: 그리드공간 flux-form 수송(스펙트럴 발산연산자 재사용 + 연직 donor-cell)
=============================================================================

## 조사 결과 요약 (근거: m5dev/sphere/spectral_moist.py, spectral_moist_hs.py,
   hpe_si.py 세 파일 비교 조사)

1. 이 코드베이스의 어떤 파일도 트레이서를 "스펙트럴 계수 자체를 시간전진"시키는
   방식으로 수송하지 않는다 — vorticity/divergence처럼 파수공간에서 텐던시를
   적분하는 프로그노스틱 스펙트럴 변수가 아니라, **트레이서는 항상 그리드공간에
   놓이고 그리드공간에서 시간전진**된다. 스펙트럴 변환은 (있다면) 정확한 미분/
   발산 연산자를 얻기 위한 **도구**로만 쓰인다.
2. `spectral_moist.py`(초기판)의 이류형(advective form, `dq/dt=-V.grad(q)`,
   leapfrog)은 **발산유동에서 질량이 새는 결함**(스펙트럴 발산연산자의 n=0 모드가
   항등적으로 0이라는 성질을 못 씀 — advective form은 애초에 전지구 적분이 0이
   되는 구조가 아니라서)이 실측으로 확인돼 production(`spectral_moist_hs.py`)에서
   **flux-form**(`d(ps*q)/dt=-div(ps*q*V)`, forward Euler)으로 교체됐다 — 이
   교체가 이 코드베이스 자체의 감사이력에 남은 "하지 말아야 할 것"의 실증사례다.
3. `hpe_si.py`(격자 유한차분 대안)는 수평도 연직도 모두 1차 donor-cell(upwind)
   flux-form이라 구조가 훨씬 단순하고 본질적으로 양정치이지만(수정 불필요),
   1차 정확도라 확산적(디퓨시브)이다.

## 이 재설계의 선택: 수평은 스펙트럴 발산연산자(production 패턴) + 연직은 donor-cell

`dycore/si_solver.py::SIDycore`는 이미 vorticity-divergence **스펙트럴** 동역학
코어이고(`dycore/harmonics.py::Spectral`), `sp.uv_to_vortdiv(Fu,Fv)`가 이미 grid
벡터장의 스펙트럴 발산을 구하는 검증된 연산자로 존재한다(SIDycore.tendencies()가
자기 자신의 delta 텐던시를 구하는 데 바로 이 연산자를 쓴다). 따라서:

  - **수평**: `spectral_moist_hs.py`의 검증된 patttern(마른 질량 buget과 동일하게
    `d(ps*qv)/dt = -div(ps*qv*V)`)을 그대로 채택하되, `sp.curldiv_of_grid`(=내부적
    으로 `uv_to_vortdiv`) 하나로 발산을 구한다 — 새 그리드 유한체적 발산연산자를
    구면 위에서 처음부터 다시 설계하는 것(hpe_si.py 방식을 구면으로 이식)보다
    **이미 SIDycore 자신이 매 스텝 쓰고 검증한 연산자를 재사용**하는 쪽이 구현
    위험이 훨씬 낮다는 것이 이 선택의 1차 근거(뗏목 원칙 — 검증 안 된 새 수치기법을
    만들지 않는다).
  - **연직**: `spectral_moist_hs.py`와 동일하게 1차 donor-cell(upwind) — 그리고
    **SIDycore.tendencies() 내부와 동일한 공식으로 계산한 계면질량플럭스 Cdot**를
    그대로 재사용해 온도 텐던시와 수증기 텐던시가 "같은 연직수송"을 쓰도록
    일관성을 맞춘다(si_solver.py가 Cdot을 외부에 노출하지 않으므로 이 파일이
    동일 공식을 독립적으로 재계산 — 코드 중복이지만 인터페이스 변경 없이 안전하게
    결합하는 실용적 선택, PROGRESS.md에 기술부채로 기록).
  - **질량일관성 ps-재조정**: 매 스텝 `ps`가 동역학코어에서 진화하므로, 수송
    직전에 `qv *= ps_old/ps_new`로 재조정해 "ps가 바뀌어서 생기는 암묵적 트레이서
    질량 증감"을 흡수한다(production 코드가 겪은 독립적 ~0.3% 누출의 수정과 동일
    조치).
  - **양수보존**: `positivity_fill()` — 클립 후 남은 양수 격자점에서 비례배분으로
    "빌려오는" 질량중립 수정(spectral_moist.py/spectral_moist_hs.py와 동일 알고리즘,
    독립 재구현).
  - **하이퍼확산**: `SIDycore`가 zeta/delta/T에 이미 쓰는 것과 동일한 대각 스펙트럴
    감쇠 연산자(`tau_diff`, `_hyper_n` 패턴)를 `ps*qv`(트레이서 질량, 비습 자체가
    아님 — n=0 모드가 정확히 안 죽어야 총질량이 보존되므로)에 재사용해 그리드스케일
    노이즈를 억제한다(donor-cell만으로는 스펙트럴 코어처럼 격자스케일 잡음이 자연
    감쇠되지 않으므로 필요).

`ql`/`qi`(구름응축수)는 **별도 프로그노스틱 트레이서로 수송하지 않는다** —
`spectral_convect.py`/`spectral_moist_hs.py` production 코드 자체가 이미 이
설계였다(단일 수증기 트레이서 `qv`만 수송하고, 응축수는 매 스텝 국소 초과포화에서
진단적으로 즉시 강수로 제거하는 벌크 스킴 — "별도 ql/qi 저장소가 어디에도 없다"는
것이 digest 조사의 명시적 결론). `radiation/column_rce.py`도 이미 이 설계를
따르고 있다(`qc_diag = (qv-qsat).clamp(min=0)`) — 이 파일은 그 설계를 3D로 그대로
연장할 뿐이다. 완전한 2모멘트 미소물리(ql/qi 프로그노스틱)는 이번 재설계 범위 밖.
"""
from __future__ import annotations

from dataclasses import dataclass

import torch

from ..core.tags import ConstSource, const, verify_all_tagged
from ..dycore.harmonics import Spectral

__all__ = [
    "TracerTransportResult",
    "vertical_mass_flux",
    "step_tracer",
    "positivity_fill",
]


@const(
    source=ConstSource.FREE,
    ref=(
        "트레이서(ps*qv) 하이퍼확산 e-folding 시간 — dycore/si_solver.py의 "
        "TAU_DIFF_DEFAULT_S(6시간)와 같은 관행범위. 동역학코어의 확산과 별개로 "
        "트레이서 자체에도 그리드스케일 억제가 필요해 독립 노브로 태깅"
    ),
)
def TRACER_TAU_DIFF_DEFAULT_S():
    return 21600.0  # s


def vertical_mass_flux(
    dsig: torch.Tensor, sigh: torch.Tensor, ps: torch.Tensor, dg: torch.Tensor, vgradq: torch.Tensor
) -> torch.Tensor:
    """계면 질량플럭스 Cdot [Pa/s] (L+1,J,I) — `SIDycore.tendencies()` 내부 공식과
    동일(si_solver.py가 이 값을 외부 노출하지 않아 동일 공식을 여기서 재계산,
    모듈독스트링 "연직" 절 참고). Cdot[0]=Cdot[L]=0(TOA/지표 무플럭스 경계조건)."""
    L = dg.shape[0]
    ds = dsig.view(L, 1, 1)
    A = ds * ps.unsqueeze(0) * (dg + vgradq)  # (L,J,I) [Pa/s]
    cumA = torch.cumsum(A, dim=0)
    Dtot = A.sum(0, keepdim=True)
    Cdot = torch.zeros((L + 1,) + dg.shape[1:], device=dg.device, dtype=dg.dtype)
    # 벡터화(원래 `for mm in range(1, L): Cdot[mm] = sigh[mm]*Dtot[0] - cumA[mm-1]`):
    # Cdot[mm]은 다른 Cdot 원소에 의존하지 않는다(진짜 재귀 아님, PROGRESS.md
    # "Stage3 4배 성능저하 프로파일링" — sigh/Dtot/cumA는 전부 루프 밖에서 이미
    # 계산됨) — 완전히 elementwise라 슬라이스 브로드캐스트로 대체 가능.
    if L > 1:
        Cdot[1:L] = sigh[1:L].view(-1, 1, 1) * Dtot[0:1] - cumA[0 : L - 1]
    return Cdot


def positivity_fill(q: torch.Tensor, w: torch.Tensor) -> torch.Tensor:
    """질량중립 clip-and-borrow 양수화. `q`: (...,J,I), `w`: (J,) 가우스 구적가중치.

    음수로 클리핑돼 사라진 질량만큼을 양수 격자점에서 (질량)비례로 빌려온다 —
    `spectral_moist.py::positivity_fill`과 동일 알고리즘, 독립 재구현(§모듈독스트링).
    """
    area = w.view(-1, 1)
    removed = -(q.clamp(max=0.0) * area).sum(dim=(-2, -1), keepdim=True)
    qp = q.clamp(min=0.0)
    pos = (qp * area).sum(dim=(-2, -1), keepdim=True)
    scale = torch.where(pos > removed, 1.0 - removed / pos.clamp(min=1e-30), torch.ones_like(pos))
    return qp * scale


@dataclass(frozen=True)
class TracerTransportResult:
    qv: torch.Tensor  # (L,J,I) 갱신된 비습
    horiz_tendency: torch.Tensor  # 진단용, 1/s
    vert_tendency: torch.Tensor  # 진단용, 1/s
    max_negative_before_fill: float  # 양수화 전 최대음수 크기(진단)


def step_tracer(
    sp: Spectral,
    qv: torch.Tensor,
    *,
    ps_old: torch.Tensor,
    ps_new: torch.Tensor,
    u: torch.Tensor,
    v: torch.Tensor,
    dg: torch.Tensor,
    vgradq: torch.Tensor,
    dsig: torch.Tensor,
    sigh: torch.Tensor,
    dt: float,
    tau_diff: float = None,
    hyper_n: torch.Tensor = None,
) -> TracerTransportResult:
    """qv 한 스텝 수평+연직 flux-form 수송(질량일관성 ps-재조정 포함, 소스항 없음
    — 증발/응결 소스는 호출부가 별도로 더한다, `dycore/coupled_step.py` 참고).

    인자(전부 SI):
      qv          : (L,J,I) kg/kg, 수송 전 비습
      ps_old/new  : (J,I) Pa, 이번 동역학 스텝 전/후 지표기압
      u,v         : (L,J,I) m/s, 스텝 후(post-dynamics) 그리드 바람
      dg          : (L,J,I) 1/s, 스텝 후 발산 그리드(`SIDycore.to_grid()`의 dg)
      vgradq      : (L,J,I) 1/s, V.grad(ln(ps/P0)) — Cdot 계산용(si_solver와 동일 입력)
      dsig, sigh  : (L,), (L+1,) 무차원 시그마 좌표
      tau_diff    : 초, None이면 `TRACER_TAU_DIFF_DEFAULT_S` 사용, 0/음수면 하이퍼확산 끔
      hyper_n     : (N+1,) 정규화된 파수 하이퍼확산 프로파일(si_solver의 `_hyper_n`과
                    동일 형식). None이면 하이퍼확산 생략(단독 단위테스트 편의)
    """
    L = qv.shape[0]
    # 1) 질량일관성 ps-재조정 (production 패턴, 모듈독스트링)
    qv_scaled = qv * (ps_old / ps_new.clamp(min=1.0)).unsqueeze(0)

    # 2) 수평: flux-form, 스펙트럴 발산연산자 재사용
    Fu = ps_new.unsqueeze(0) * qv_scaled * u
    Fv = ps_new.unsqueeze(0) * qv_scaled * v
    _, divF_spec = sp.curldiv_of_grid(Fu, Fv)
    divF_grid = sp.spec_to_grid(divF_spec)
    horiz_tend = -divF_grid / ps_new.clamp(min=1.0).unsqueeze(0)

    # 3) 연직: donor-cell, si_solver와 동일 Cdot
    Cdot = vertical_mass_flux(dsig, sigh, ps_new, dg, vgradq)
    VF = torch.zeros((L + 1,) + qv.shape[1:], device=qv.device, dtype=qv.dtype)
    # 벡터화(원래 `for k in range(1, L): VF[k] = Cdot[k]*where(Cdot[k]>=0, qv_scaled[k-1], qv_scaled[k])`):
    # VF[k]도 다른 VF 원소에 의존하지 않는 elementwise donor-cell 선택이라 진짜
    # 재귀가 아니다 — vertical_mass_flux와 동일 근거로 슬라이스 벡터화.
    if L > 1:
        Cdot_mid = Cdot[1:L]
        VF[1:L] = Cdot_mid * torch.where(Cdot_mid >= 0, qv_scaled[0 : L - 1], qv_scaled[1:L])
    ds = dsig.view(L, 1, 1)
    vert_tend = -(VF[1:] - VF[:-1]) / (ds * ps_new.clamp(min=1.0).unsqueeze(0))

    qv_new = qv_scaled + dt * (horiz_tend + vert_tend)

    # 4) 하이퍼확산(트레이서 질량 ps*qv에, n=0 보존)
    tau = TRACER_TAU_DIFF_DEFAULT_S if tau_diff is None else tau_diff
    if tau is not None and tau > 0 and hyper_n is not None:
        mass = ps_new.unsqueeze(0) * qv_new.clamp(min=0.0)
        mass_spec = sp.grid_to_spec(mass)
        damp = 1.0 / (1.0 + dt / tau * hyper_n.view(1, -1, 1).to(mass_spec.dtype))
        mass_spec = mass_spec * damp
        mass = sp.spec_to_grid(mass_spec)
        qv_new = mass / ps_new.clamp(min=1.0).unsqueeze(0)

    max_neg = float((-qv_new.clamp(max=0.0)).max()) if qv_new.numel() else 0.0
    qv_filled = positivity_fill(qv_new, sp.w)

    return TracerTransportResult(
        qv=qv_filled,
        horiz_tendency=horiz_tend,
        vert_tendency=vert_tend,
        max_negative_before_fill=max_neg,
    )


verify_all_tagged(__name__, globals())
