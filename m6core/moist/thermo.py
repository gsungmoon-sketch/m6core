"""moist/thermo.py — Clausius-Clapeyron qsat(T), 물/얼음 상변화 분기.

계획서(모듈 아키텍처): "moist/thermo.py — C-C·물/얼음 분기, SI 재유도(물리량은
MOIST-1 수정판 승계)". Stage 1 지시(오케스트레이터):

  "core/units.py의 LV(물 승화잠열)을 쓰고, 얼음 승화잠열(LS, 문헌표준값 약
  2.834e6 J/kg)도 새로 상수화해서 분기점(보통 0°C=273.15K 근방, 또는 필요시
  -40°C~0°C 사이 혼합상 구간)을 명시적으로 구현해라(m5dev가 못했던 '빙 승화분기
  미구현' 결함, MOIST-1 상세 후속 결함 해결)."

용어 정정(코드주석으로 명시): 지시문의 "LV=물 승화잠열"은 구어적 표현이고, 물리적으로
LV(core/units.py, 2.501e6 J/kg)는 **증발잠열(vaporization, 액체<->기체)**, 이 파일이
새로 상수화하는 LS(core/units.py, 2.834e6 J/kg)가 **승화잠열(sublimation, 고체<->기체)**
이다. LV+LF(융해잠열, ~0.334e6 J/kg)≈LS(2.835e6≈2.834e6)인 것이 표준 열역학 항등식
자체의 self-check(아래).

MOIST-1 결함 요지: m5dev의 qsat(T)는 물(liquid) 포화증기압 곡선만 구현했고, 저온
(빙정 우세 구간)에서도 항상 물 곡선을 썼다 — 실제로는 T<0°C에서 얼음 포화증기압이
물 포화증기압보다 **낮다**(Bergeron-Findeisen 과정의 물리적 근거 자체가 이 차이에서
나온다). 이 파일은 물/얼음 두 Clausius-Clapeyron 곡선을 삼중점(273.16K)에서 정확히
합류하도록 각각 적분하고, WMO 관행 혼합상 구간(0°C~-40°C)에서 매끄럽게 블렌드한다.
"""
from __future__ import annotations

from dataclasses import dataclass

import torch

from ..core import units as _units
from ..core.tags import ConstSource, const, verify_all_tagged

# LV/LS는 core/units.py에 이미 @const(...)로 태깅·등록돼 있다(등록은 "core.units"
# 모듈 이름으로 돼있음) — 여기서 `from ..core.units import LV, LS`처럼 이름을 이
# 모듈 전역에 그대로(대문자로) 복사해 넣으면, 이 모듈의 verify_all_tagged 스캔
# 기준으로는 "태깅 안 된 대문자 상수"처럼 보여 즉시 import 실패(오탐)한다 —
# 실제로 최초 구현이 이 문제로 깨졌다. 그래서 값을 복사하지 않고 아래 함수들
# 안에서 매번 `_units.LV`/`_units.LS`로 모듈 경유 참조한다(값은 완전히 동일).

__all__ = [
    "esat_water",
    "esat_ice",
    "esat_mixed",
    "qsat",
    "PhaseState",
    "ice_fraction",
]


# ---------------------------------------------------------------------------
# 삼중점 앵커 + 수증기 기체상수 (이 모듈 전용 물리앵커 — core/units.py의 범용
# SI 앵커와 별도로, tags.py 설계가 명시적으로 허용하는 "모듈별 자체 태깅" 패턴을
# 따른다: PROGRESS.md "재사용 가능한 패턴" 참고)
# ---------------------------------------------------------------------------


@const(
    source=ConstSource.OBS,
    ref=(
        "물의 삼중점 온도 — ITS-90(International Temperature Scale)의 정의 앵커, "
        "정확히 273.16K(exact by definition). 물/얼음 포화증기압 곡선이 물리적으로 "
        "정확히 합류해야 하는 지점이므로 두 곡선의 공통 적분기준점으로 쓴다"
    ),
)
def T_TRIPLE():
    return 273.16  # K


@const(
    source=ConstSource.OBS,
    ref=(
        "물의 삼중점 포화증기압 — CIPM/ITS-90 표준값(Wexler 1976 / Goff-Gratch "
        "계열 공식이 공유하는 앵커). 물/얼음 두 C-C 적분의 공통 시작값"
    ),
)
def ES_TRIPLE():
    return 611.657  # Pa


@const(
    source=ConstSource.OBS,
    ref=(
        "수증기 비기체상수 R_v = R*/M_w. CODATA 몰기체상수 8.31446 J/mol/K와 물 "
        "분자량 18.015e-3 kg/mol에서 유도되는 표준값(AMS Glossary)"
    ),
)
def R_V():
    return 461.52  # J/(kg*K)


@const(
    source=ConstSource.OBS,
    ref=(
        "WMO 관행 혼합상(mixed-phase) 구간 하한 — 순수 얼음상으로 취급하는 온도. "
        "WMO/CIMO Guide 및 다수 GCM 미소물리 스킴(예: Morrison 2 관행)이 채택하는 "
        "-40°C(233.15K) 관행 하한"
    ),
)
def T_ICE_MIXED_MIN():
    return 233.15  # K, -40°C


@const(
    source=ConstSource.OBS,
    ref="혼합상 구간 상한 = 통상적 결빙점(0°C=273.15K, 표준대기압 관행값)",
)
def T_FREEZE():
    return 273.15  # K, 0°C


# ---------------------------------------------------------------------------
# self-check: LV+LF ≈ LS 표준 열역학 항등식 (LF는 여기서 새로 상수화하지 않고
# 항등식 검산에만 사용 — 융해잠열 표준값 0.334e6 J/kg, AMS Glossary)
# ---------------------------------------------------------------------------
_LF_LITERATURE_REF = 0.334e6  # J/kg, 융해잠열 문헌값(검산 전용, 모듈 상수로 태깅하지 않음)
assert abs((_units.LV + _LF_LITERATURE_REF) - _units.LS) < 0.01 * _units.LS, (
    f"LV+LF={_units.LV + _LF_LITERATURE_REF:.4g} 가 LS={_units.LS:.4g} 와 1% 넘게 "
    "어긋남 — 증발+융해=승화 열역학 항등식 위반(LV/LS 상수 정의 재점검 필요)"
)


# ---------------------------------------------------------------------------
# Clausius-Clapeyron 적분: des/dT = L*es/(R_v*T^2) -> es(T) = es_tr*exp(L/R_v*(1/T_tr-1/T))
# ---------------------------------------------------------------------------


def esat_water(T: torch.Tensor) -> torch.Tensor:
    """물(액체) 포화수증기압 [Pa] — LV로 적분한 C-C 곡선, 삼중점에서 ES_TRIPLE로 앵커."""
    return ES_TRIPLE * torch.exp((_units.LV / R_V) * (1.0 / T_TRIPLE - 1.0 / T))


def esat_ice(T: torch.Tensor) -> torch.Tensor:
    """얼음(고체) 포화수증기압 [Pa] — LS로 적분한 C-C 곡선, 삼중점에서 ES_TRIPLE로
    esat_water와 정확히 합류(같은 (T_TRIPLE, ES_TRIPLE) 앵커를 공유하므로 self-check
    이하에서 T=T_TRIPLE일 때 두 곡선이 byte 수준으로 일치함을 확인)."""
    return ES_TRIPLE * torch.exp((_units.LS / R_V) * (1.0 / T_TRIPLE - 1.0 / T))


def ice_fraction(T: torch.Tensor) -> torch.Tensor:
    """혼합상 구간(T_ICE_MIXED_MIN~T_FREEZE)에서의 얼음분율(WMO 선형 관행).

    T >= T_FREEZE(0°C)          -> 0 (전량 액체)
    T <= T_ICE_MIXED_MIN(-40°C) -> 1 (전량 얼음)
    사이                        -> 선형 램프 (T_FREEZE-T)/(T_FREEZE-T_ICE_MIXED_MIN)
    """
    span = (T_FREEZE - T_ICE_MIXED_MIN)
    raw = (T_FREEZE - T) / span
    return raw.clamp(0.0, 1.0)


def esat_mixed(T: torch.Tensor) -> torch.Tensor:
    """물/얼음 혼합상 포화증기압 — WMO 관행 혼합상 구간에서 두 C-C 곡선을 얼음분율로
    블렌드(MOIST-1 결함 해결: 저온에서 항상 물 곡선을 쓰던 m5dev와 달리, T<0°C에서는
    esat이 물 곡선보다 낮은 얼음 곡선 쪽으로 이동한다 — Bergeron-Findeisen 과정의
    물리적 근거)."""
    fi = ice_fraction(T)
    return (1.0 - fi) * esat_water(T) + fi * esat_ice(T)


@dataclass(frozen=True)
class PhaseState:
    """qsat() 호출 시 함께 반환되는 상변화 진단 — 어떤 곡선이 지배적이었는지
    스모크런 로그에서 바로 확인할 수 있게 함(core/smoke_gate.py 반환 패턴 승계)."""

    qsat: torch.Tensor
    esat: torch.Tensor
    ice_frac: torch.Tensor


def qsat(T: torch.Tensor, p: torch.Tensor) -> PhaseState:
    """포화비습 qsat(T,p) [kg/kg] — 혼합상 C-C es(T)로부터 표준 변환식.

    qsat = eps*es / (p - (1-eps)*es), eps = R_D/R_V (core/units.R_D, 이 모듈의 R_V).
    p는 국지 기압[Pa](예: sigma*ps). es가 p에 근접(포화)하면 분모가 0에 가까워지는
    특이점을 방지하기 위해 분모를 물리적으로 유의미한 하한으로 clamp한다.
    """
    es = esat_mixed(T)
    eps = _units.R_D / R_V
    denom = (p - (1.0 - eps) * es).clamp(min=1.0)  # Pa, 0 근접 특이점 방지
    q = eps * es / denom
    return PhaseState(qsat=q, esat=es, ice_frac=ice_fraction(T))


# ---------------------------------------------------------------------------
# self-check: 삼중점에서 물/얼음 곡선 합류 + qsat 단조성(온도가 높을수록 qsat 증가)
# ---------------------------------------------------------------------------
_t_tr = torch.tensor([float(T_TRIPLE)])
_ew = esat_water(_t_tr)
_ei = esat_ice(_t_tr)
assert torch.allclose(_ew, _ei, atol=1e-6), (
    f"삼중점에서 물/얼음 포화증기압 곡선이 합류하지 않음: water={float(_ew):.6f}, "
    f"ice={float(_ei):.6f} (둘 다 ES_TRIPLE={float(ES_TRIPLE):.6f} 이어야 함)"
)

_t_cold = torch.tensor([250.0])  # -23.15°C, 물보다 얼음 es가 낮아야 함(Bergeron-Findeisen 근거)
assert float(esat_ice(_t_cold)) < float(esat_water(_t_cold)), (
    "저온에서 얼음 포화증기압이 물 포화증기압보다 낮아야 하는 물리(Bergeron-Findeisen "
    "과정의 근거)가 깨짐 -- MOIST-1 재발"
)

verify_all_tagged(__name__, globals())
