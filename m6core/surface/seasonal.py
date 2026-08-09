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
    "orbital_distance_factor",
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


def orbital_distance_factor(
    t_seconds: float,
    eccentricity: float,
    perihelion_doy: float = 0.0,
    t_year_s: float = None,
) -> float:
    """궤도 이심률에 의한 일사 거리인자 `(a/r)^2` [무차원 스칼라] — Phase 0 신규
    (climate-edu PLAN.md §2.2 "이심률 — 구조적 부재" 해소, 2026-08-06).

    타원궤도에서 순간 TOA 일사는 원궤도값에 `(a/r)^2 = (1+e*cos(nu))^2/(1-e^2)^2`
    를 곱한 것과 같다(nu=진근점이각, 표준 궤도역학 — 예: Hartmann *Global Physical
    Climatology* §2 / Berger 1978). 교육용 근사 수준(PLAN.md 명시 허용):
    Kepler 방정식을 풀지 않고 **equation of center 1차 근사** `nu ≈ M + 2e*sin(M)`
    (M=평균근점이각)을 쓴다 — e<=0.3 범위에서 거리인자 상대오차 수 % 이내로 교육
    목적에 충분하며, `e=0`이면 정확히 1.0을 반환한다(호출부 `coupled_step.step()`은
    `eccentricity != 0.0`일 때만 이 함수를 호출·곱셈하므로 기본 경로는 곱셈 연산
    자체가 없어 byte-identical).

    인자:
      t_seconds     : 모델 시각 [s] (t=0 = 북반구 춘분, `declination`과 동일 관례)
      eccentricity  : 궤도 이심률 e [0, 1)
      perihelion_doy: 근일점 통과 시각 [day, t=0 기준] — 지구 현재값은 춘분(3/20)
                      기준 약 −76일(1/3 근일점). 기본 0.0(순수 위상 관례,
                      declination 독스트링과 동일 원칙 — 특정 날짜 위상은 검증
                      대상이 아님)
      t_year_s      : 공전주기 [s] (None -> T_YEAR_S)
    반환: float 스칼라 (a/r)^2
    """
    e = float(eccentricity)
    if e == 0.0:
        return 1.0
    if not (0.0 <= e < 1.0):
        raise ValueError(f"eccentricity는 [0,1) 범위여야 함: {e}")
    t_year = float(T_YEAR_S if t_year_s is None else t_year_s)
    M = 2.0 * math.pi * (float(t_seconds) - float(perihelion_doy) * 86400.0) / t_year
    # equation of center 2차 근사 — 1차(ν=M+2e·sinM)는 e=0.3에서 궤도평균
    # (a/r)²가 +1.4% 편향(≈CO2 배증급). 2차 항 추가로 −0.1%로 축소
    # (2026-08-09, 근일점/원일점 값은 sin2M=0이라 불변).
    nu = M + 2.0 * e * math.sin(M) + 1.25 * e * e * math.sin(2.0 * M)
    return (1.0 + e * math.cos(nu)) ** 2 / (1.0 - e * e) ** 2


verify_all_tagged(__name__, globals())
