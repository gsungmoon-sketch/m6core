"""surface/seasonal.py — 궤도계절성(적경 편각) SI 재유도.

계획서(모듈 아키텍처): "surface/seasonal.py — seasonal.py 궤도계절성 SI 재유도
(신설 편입, v1 누락)". 오케스트레이터 지시(Stage3 작업항목 2): "seasonal.py의
궤도계절성 SI 재유도".

`m5dev/sphere/seasonal.py`는 원궤도(이심률=0) 가정 + 황도경사(obliquity)만으로
태양편각(declination) 사인근사를 쓴다. 이 SI 재유도판은 **동일한 물리적
근사수준**(원궤도, 사인 근사 declination)을 유지하되:

  1. 시간 단위를 모델 무차원 시간(`t`, `T_rot`)이 아니라 **실초(seconds)**로 바꾼다
     (`t_seconds`, `T_YEAR_S=365.25*86400s`).
  2. m5dev가 "day-averaged forcing shape 보존"을 위해 뒀던 `seasonal_annual_norm`/
     `combined_annual_norm` 이산 재정규화는 **포팅하지 않는다** — 그 정규화는
     m5dev가 `T_eq(lat,sigma)` 강제식의 "형상함수"를 유지하기 위한 부기(bookkeeping)
     장치였는데, 이 재설계는 `S0_TOA*cos(theta_z)` 순간 일사를 물리적으로 직접
     방사수지에 넣는 방식(`radiation/column_rce.py`가 이미 이렇게 함, `insolation_
     geom_factor` 대신 실제 천정각을 씀)이라 원리적으로 재정규화가 불필요하다
     (명시적 설계 결정, 생략이 아님).

이심률 0(원궤도) 가정은 그대로 유지(문헌적으로는 지구 이심률 0.0167이 작아 계절
비대칭에 대한 1차 근사에서 무시 가능 — m5dev 설계 코멘트 "원궤도 우선"과 동일 근거를
승계). 근일점 편심 계절비대칭(북반구 겨울이 남반구 겨울보다 살짝 짧은 등)은 이번
Stage 범위 밖으로 명시.
"""
from __future__ import annotations

import math

import torch

from ..core.tags import ConstSource, const, verify_all_tagged

__all__ = [
    "declination",
    "T_YEAR_S",
]


@const(
    source=ConstSource.OBS,
    ref="지구 자전축 기울기(황도경사) 평균값 — IAU/Astronomical Almanac 관행값 23.44도",
)
def OBLIQUITY_DEG():
    return 23.44


@const(
    source=ConstSource.OBS,
    ref=(
        "회귀년(tropical year) 길이 — 계절순환의 기준주기(Astronomical Almanac 관행값"
        "365.25 solar day). T_DAY_S(surface/diurnal.py)*365.25로 구성"
    ),
)
def T_YEAR_S():
    return 365.25 * 86400.0  # s


def declination(
    t_seconds: torch.Tensor,
    t_year_s: float = None,
    obliquity_deg: float = None,
) -> torch.Tensor:
    """태양 편각(declination) [rad] — 원궤도 사인근사.

    `m5dev/sphere/seasonal.py::declination`과 동일한 형태(`obliq*sin(2*pi*t/T_year)`)
    를 실초 단위로 재유도. `t_seconds=0`을 (북반구 기준) 춘분으로 잡는다(순수 위상
    관례 — 계절순환의 존재 자체가 검증 대상이지 특정 날짜 위상은 아님).
    """
    t_year = T_YEAR_S if t_year_s is None else t_year_s
    obliq_deg = OBLIQUITY_DEG if obliquity_deg is None else obliquity_deg
    obliq = math.radians(obliq_deg)
    return obliq * torch.sin(2.0 * math.pi * t_seconds / t_year)


verify_all_tagged(__name__, globals())
