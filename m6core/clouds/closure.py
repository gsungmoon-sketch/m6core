"""clouds/closure.py — 미분가능(비발산) 구름폐쇄식.

계획서(모듈 아키텍처): "clouds/closure.py — ql/qi/omega를 필수 입력으로 받는
미분가능(비발산) 폐쇄식(전면재작성)". Stage 1 지시(오케스트레이터):

  "기존 m5dev가 오늘 Sundqvist(cf=1-sqrt((1-RH)/(1-rh_crit)))의 RH->1 발산+hard
  clamp를 Smith(1990) 삼각PDF 계열로 교체해서 성공했다(Csat 25~38%->0.0%,
  m5dev/sphere/spectral_frierson.py의 _cloud_layer_frac()와 그 백업파일
  .bak-cloudpdf-20260805를 참고자료로 읽어봐도 된다 — 단 베끼지 말고 SI 단위·
  ql/qi/omega를 필수인자로 받는 인터페이스로 재설계해라)."

CLOUD-1/CLOUD-2 결함 요지 (m5dev 감사, wiki/AUDIT-LOG.md 2026-08-05 승계):
구 Sundqvist(1978) 식 `cf = 1 - sqrt((1-RH)/(1-rh_crit))`는 RH->1일 때
dcf/dRH가 발산(수직접선)한다 — 대수적으로도, 실측(체크포인트 RH 유한차분)으로도
확정된 결함으로, "과포화 계단"(Csat 25~38%)의 근본원인이었다. m5dev는 이를
Smith(1990, QJRMS 116) 대칭 삼각 subgrid-RH PDF에서 유도되는 등가 RHcrit
폐쇄식으로 교체해 Csat을 0.0%로 낮췄다 — **형상 자체(u=(1-RH)/(1-rh_crit)의
구간분리 2차식)는 그대로 승계**하되, 이 파일은 그 물리를 베끼는 게 아니라
독립적으로 재도출하고, SI 인터페이스(ql/qi/omega 필수인자)로 재설계한다.

인터페이스 설계 근거: Smith(1990) PDF 폐쇄식은 원래 grid-mean RH만으로 cf를
정의하지만, 이 재설계는 계획서 요구대로 ql(구름수, kg/kg)·qi(구름빙정, kg/kg)·
omega(연직속도, Pa/s)를 **필수 인자**로 받는다 — 이 세 입력은 RH-PDF 항 위에
얹는 두 개의 매끄러운(미분가능) 보정으로 쓰인다:
  1. 이미 응결된 응축수(ql+qi)가 있으면(격자평균 RH가 낮아 보여도 하위격자
     상승기류에서 이미 응결이 일어났을 수 있음) cf를 매끄러운 시그모이드로
     끌어올린다 — hard threshold가 아니라 tanh/sigmoid 램프라 미분가능.
  2. 상승기류(omega<0, 기압좌표계 관행 부호)일수록 유효 rh_crit을 매끄럽게
     낮춰(구름이 더 쉽게 생기도록) 준다 — 역시 시그모이드 램프.
두 보정 다 RH>0에서 유한한 미분을 보존한다(아래 self-check 및
tests/test_closure.py의 수치미분 테스트로 확인).

"비발산(non-divergent)" 요구사항 충족: Smith(1990) 형식의 도함수는 해석적으로
유한(구간별 |dcf/du|<=1, u=0/±1 경계에서도 값과 기울기가 연속) — 구 Sundqvist식의
1/sqrt 특이점이 원천적으로 없다.
"""
from __future__ import annotations

from dataclasses import dataclass

import torch

from ..core.tags import ConstSource, const, verify_all_tagged

__all__ = [
    "CloudClosureResult",
    "cloud_fraction",
    "smith1990_triangular_cf",
]


# ---------------------------------------------------------------------------
# 자유변수(계획서 Stage0 표 "구름폐쇄" 행: "없음(전부 EKI 대상, rh_crit 포함)")
# ---------------------------------------------------------------------------

@const(
    source=ConstSource.FREE,
    ref=(
        "임계 상대습도 rh_crit — 계획서 Stage0 표 '구름폐쇄' 행이 명시적으로 "
        "'전부 EKI 자유변수(rh_crit 포함)'로 분류. m5dev 관행값(0.7 부근)을 "
        "초기값으로만 승계, 문헌 채택값 아님"
    ),
)
def RH_CRIT_DEFAULT():
    return 0.70


@const(
    source=ConstSource.FREE,
    ref="ql+qi 응축수 존재 보정의 중심 임계값(kg/kg) — 방법론적 설계 노브, EKI 대상",
)
def QC_FLOOR():
    return 2.0e-5  # kg/kg


@const(
    source=ConstSource.FREE,
    ref=(
        "ql+qi 응축수 존재 보정의 시그모이드 폭(kg/kg) — 방법론적 설계 노브, EKI 대상. "
        "QC_FLOOR/QC_RAMP_SCALE 비율을 크게(~20) 잡아 qc=0(무응축수)에서 보정이 "
        "사실상 0(sigmoid(-20)~2e-9)이 되도록 함 — 문헌 3점 대조 self-check이 "
        "omega=0/qc=0 기준선에서 순수 RH-PDF 식과 정확히 일치해야 하기 때문"
    ),
)
def QC_RAMP_SCALE():
    return 1.0e-6  # kg/kg


@const(
    source=ConstSource.FREE,
    ref=(
        "상승기류(omega<0) 시 유효 rh_crit을 낮추는 최대 이동폭 — 방법론적 설계 "
        "노브, EKI 대상. rh_crit 자체보다 충분히 작게(<0.3*RH_CRIT_DEFAULT) 잡아 "
        "물리적으로 무의미한 범위(rh_crit<0)로 밀리지 않게 함"
    ),
)
def OMEGA_RHCRIT_SHIFT_MAX():
    return 0.15


@const(
    source=ConstSource.FREE,
    ref="omega 시그모이드 스케일(Pa/s) — 종관 상승기류 전형치(~0.1 Pa/s) 근방으로 설정",
)
def OMEGA_SCALE():
    return 0.10  # Pa/s


# ---------------------------------------------------------------------------
# Smith(1990) 삼각 subgrid-RH PDF 등가 RHcrit 폐쇄식 — 형상 자체는 문헌 승계,
# 코드는 독립 재도출(베끼지 않음). u=(1-RH)/(1-rh_crit) 기준 구간분리 2차식.
# ---------------------------------------------------------------------------


def smith1990_triangular_cf(rh: torch.Tensor, rh_crit: torch.Tensor) -> torch.Tensor:
    """Smith(1990, QJRMS 116) 대칭 삼각 subgrid-PDF 등가 cf(RH; rh_crit).

    u = (1-RH)/(1-rh_crit) 구간분리:
      u >= 1        (RH <= rh_crit)      -> cf = 0
      0 <= u < 1     (rh_crit <= RH <= 1) -> cf = 0.5*(1-u)^2
      -1 <= u < 0    (1 <= RH <= 2-rh_crit) -> cf = 1 - 0.5*(1+u)^2
      u < -1         (RH >= 2-rh_crit)    -> cf = 1

    문헌 3점 대조 self-check(모듈 하단): (rh_crit,0), (1,0.5), (2-rh_crit,1).
    dcf/dRH는 전 구간에서 유한(경계에서도 값·기울기 연속, 구 Sundqvist 1/sqrt
    특이점 없음) — tests/test_closure.py가 수치미분으로 재확인.
    """
    one_minus_crit = (1.0 - rh_crit).clamp(min=1e-6)  # rh_crit=1 특이점 방지
    u = (1.0 - rh) / one_minus_crit
    cf = torch.where(
        u >= 1.0,
        torch.zeros_like(u),
        torch.where(
            u >= 0.0,
            0.5 * (1.0 - u) ** 2,
            torch.where(u >= -1.0, 1.0 - 0.5 * (1.0 + u) ** 2, torch.ones_like(u)),
        ),
    )
    return cf.clamp(0.0, 1.0)


@dataclass(frozen=True)
class CloudClosureResult:
    """`cloud_fraction()`의 반환값 — cf뿐 아니라 중간진단(RH-PDF 성분, 두 보정의
    기여분)을 함께 돌려줘 스모크런 로그에서 "왜 이 cf가 나왔는지" 바로 읽게 한다
    (core/smoke_gate.py의 GateVerdict/SnowballVerdict와 동일한 설계 패턴)."""

    cf: torch.Tensor
    cf_rh_pdf: torch.Tensor  # RH-PDF만으로 계산된 성분(omega/응축수 보정 전)
    rh_crit_eff: torch.Tensor  # omega 보정이 반영된 유효 rh_crit
    condensate_boost: torch.Tensor  # ql+qi 존재 보정으로 추가된 cf 증분


def cloud_fraction(
    rh: torch.Tensor,
    ql: torch.Tensor,
    qi: torch.Tensor,
    omega: torch.Tensor,
    *,
    rh_crit: float = RH_CRIT_DEFAULT,
) -> CloudClosureResult:
    """미분가능 구름폐쇄식 — ql/qi/omega 필수 인자 SI 인터페이스.

    인자(전부 SI):
      rh    : 상대습도 [0,1] 근방 무차원 (qv/qsat)
      ql    : 구름액수(liquid water content) [kg/kg]
      qi    : 구름빙정(ice water content) [kg/kg]
      omega : 연직속도 [Pa/s] (음수=상승기류, 기압좌표계 관행)
      rh_crit: 임계 상대습도(③FREE, EKI 대상)

    반환: `CloudClosureResult` (cf는 [0,1]로 클램프된 최종 구름분율).
    """
    if not (rh.shape == ql.shape == qi.shape == omega.shape):
        raise ValueError(
            f"rh/ql/qi/omega shape 불일치: {rh.shape}/{ql.shape}/{qi.shape}/{omega.shape}"
        )

    # 1) omega 보정: 상승기류(omega<0)일수록 유효 rh_crit을 매끄럽게 낮추고,
    #    하강기류(omega>0)일수록 매끄럽게 높인다(구름 억제). tanh(-omega/scale)는
    #    기함수라 omega=0에서 정확히 0 -> "보정 없음" 기준선이 문헌 3점 대조
    #    self-check과 정확히 일치한다(sigmoid였다면 omega=0에서 0.5가 되어 기준선이
    #    깨졌을 것 — 최초 구현 시 실제로 이 문제로 self-check가 실패해 tanh로 교체함).
    updraft_signal = torch.tanh(-omega / OMEGA_SCALE)  # in (-1,1), 0 at omega=0
    rh_crit_eff = rh_crit - OMEGA_RHCRIT_SHIFT_MAX * updraft_signal
    rh_crit_eff = rh_crit_eff.clamp(min=0.05, max=0.98)  # 물리적으로 유효한 범위 방어

    cf_rh_pdf = smith1990_triangular_cf(rh, rh_crit_eff)

    # 2) 응축수(ql+qi) 존재 보정: 이미 응결된 물이 있으면 cf를 매끄럽게 끌어올림.
    qc = (ql.clamp(min=0.0) + qi.clamp(min=0.0))
    condensate_signal = torch.sigmoid((qc - QC_FLOOR) / QC_RAMP_SCALE)
    condensate_boost = (1.0 - cf_rh_pdf) * condensate_signal

    cf = (cf_rh_pdf + condensate_boost).clamp(0.0, 1.0)
    return CloudClosureResult(
        cf=cf, cf_rh_pdf=cf_rh_pdf, rh_crit_eff=rh_crit_eff, condensate_boost=condensate_boost
    )


# ---------------------------------------------------------------------------
# self-check: Smith(1990) 문헌 3점 대조 (rh_crit, 1, 2-rh_crit) -> (0, 0.5, 1)
# omega=0, ql=qi=0 이면 rh_crit_eff=rh_crit(보정 0)이므로 순수 PDF 식과 일치해야
# 함 — 이 3점이 어긋나면 형상 재도출 자체가 틀렸다는 뜻.
# ---------------------------------------------------------------------------
_rc = float(RH_CRIT_DEFAULT)
_zero = torch.zeros(3)
_check_rh = torch.tensor([_rc, 1.0, 2.0 - _rc])
_check = cloud_fraction(_check_rh, _zero, _zero, _zero, rh_crit=_rc)
_expected = torch.tensor([0.0, 0.5, 1.0])
assert torch.allclose(_check.cf, _expected, atol=1e-6), (
    f"Smith(1990) 문헌 3점 대조 실패: got={_check.cf.tolist()}, expected={_expected.tolist()}"
)

verify_all_tagged(__name__, globals())
