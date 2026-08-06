"""core/units.py — 물리앵커 SI 상수 레지스트리.

계획서(~/.claude/plans/optimized-sniffing-llama.md, 모듈 아키텍처):
"core/units.py — 물리앵커 레지스트리(P0=1e5 Pa, T0=300K, R_D=287.05, CP_D=1004.64,
LV, G, ARAD=6.371e6m, OMEGA=7.292e-5/s, SIGMA_SB_PHYS, S0_TOA 등 명시적 SI 상수 —
RGAS 하나가 아니라 전체 셋을 여기서 일괄 정의)"

Q16.16 고정소수점·무차원 RGAS=1.0 유산(m5dev/hpe_si.py)을 걷어내고, 전체 SI 단위로
명시 재정의한다. m5dev/hpe_si.py는 참조/비교용으로만 남기고 이 트리에서는 건드리지
않는다(오케스트레이터 지시).

모든 상수는 `core.tags.const(...)` 데코레이터로 태깅해야 한다 — 안 그러면 파일 맨
끝의 `verify_all_tagged()` 자체호출이 임포트 시점에 즉시 실패시킨다(강제 메커니즘
상세는 `core/tags.py` 참고).
"""
from __future__ import annotations

from .tags import ConstSource, const, verify_all_tagged

__all__ = [
    "P0",
    "T0",
    "R_D",
    "CP_D",
    "KAPPA",
    "LV",
    "LS",
    "G",
    "ARAD",
    "OMEGA",
    "SIGMA_SB_PHYS",
    "S0_TOA",
]


@const(
    source=ConstSource.OBS,
    ref=(
        "기상학 표준 기준기압 1000 hPa = 1e5 Pa (AMS Glossary of Meteorology, "
        "온위(potential temperature) 정의식의 관행적 기준압력 p0)"
    ),
)
def P0():
    return 1.0e5  # Pa, 기준 지표기압


@const(
    source=ConstSource.FREE,
    ref=(
        "무차원화 기준온도 앵커. 관측 전구평균기온(~288K)이 아니라 설계상 라운드 "
        "스케일값(300K) — 문헌 대조 대상이 아니라 무차원화 스킴의 자유설계 선택이므로 "
        "OBS가 아닌 FREE로 분류"
    ),
)
def T0():
    return 300.0  # K


@const(
    source=ConstSource.OBS,
    ref=(
        "건조공기 비기체상수 R_d = R*/M_d. CODATA 몰기체상수 R*=8.31446 J/mol/K와 "
        "US Standard Atmosphere 1976 건조공기 평균분자량 M_d=28.9647e-3 kg/mol에서 "
        "유도되는 표준값(AMS Glossary / Emanuel 1994 'Atmospheric Convection' Table 2.1)"
    ),
)
def R_D():
    return 287.05  # J/(kg*K)


@const(
    source=ConstSource.OBS,
    ref=(
        "건조공기 정압비열 표준값(AMS Glossary of Meteorology / Emanuel 1994 "
        "Table 2.1)"
    ),
)
def CP_D():
    return 1004.64  # J/(kg*K)


@const(
    source=ConstSource.OBS,
    ref=(
        "파생량 KAPPA = R_D/CP_D (이상기체 포아송 지수, 온위 정의식 지수). m5dev "
        "Q16.16 레거시 커널이 관행적으로 근사해온 2/7≈0.2857과 근사일치해야 한다는 "
        "것이 회귀앵커 — 아래 assert로 코드에 박아둔다"
    ),
)
def KAPPA():
    return R_D / CP_D


# 회귀앵커(계획서 지시): KAPPA = R_D/CP_D가 기존(m5dev) Q16.16 커널의 근사값 2/7과
# 근사일치해야 한다. 이 assert가 실패하면 R_D/CP_D 값 자체를 먼저 재점검할 것 —
# m5dev는 건드리지 않고 이쪽(units.py)의 정의를 재검토하는 방향이 기본이다.
assert abs(KAPPA - 2.0 / 7.0) < 1.0e-2, (
    f"KAPPA={KAPPA!r}이 레거시 근사값 2/7={2.0 / 7.0:.6f}에서 1e-2 넘게 벗어났다 — "
    "회귀앵커 위반(m5dev Q16.16 커널이 R_D/CP_D를 2/7로 근사해온 것과의 근사일치가 "
    "깨졌다는 뜻)"
)


@const(
    source=ConstSource.OBS,
    ref="0°C 기준 물의 증발잠열 표준값(AMS Glossary / Emanuel 1994 Table 2.1)",
)
def LV():
    return 2.501e6  # J/kg (liquid<->vapor, 0°C 기준)


@const(
    source=ConstSource.OBS,
    ref=(
        "0°C 기준 얼음의 승화잠열(ice<->vapor, sublimation) 표준값(AMS Glossary / "
        "Emanuel 1994 Table 2.1) — LV(액체<->증기, 2.501e6)+LF(융해, ~0.334e6)와 "
        "합치가 근사일치(2.501+0.334=2.835 ≈ 2.834)하는 것이 문헌 정합성 체크. "
        "moist/thermo.py의 물/얼음 상변화 분기(MOIST-1 후속 결함 해결)에서 사용"
    ),
)
def LS():
    return 2.834e6  # J/kg (solid<->vapor, sublimation)


@const(
    source=ConstSource.OBS,
    ref="표준중력가속도 — CODATA/ISO 80000-3 정의값(exact by definition)",
)
def G():
    return 9.80665  # m/s^2


@const(
    source=ConstSource.OBS,
    ref="지구 평균반경 — IUGG(International Union of Geodesy and Geophysics) 평균반경 관행값",
)
def ARAD():
    return 6.371e6  # m


@const(
    source=ConstSource.OBS,
    ref=(
        "지구 자전각속도 — 항성일 86164.09s 기준 2*pi/86164.09 표준 지구물리 상수 "
        "(Held & Suarez 1994 등 GCM 벤치마크 관행값과 일치)"
    ),
)
def OMEGA():
    return 7.292e-5  # rad/s


@const(
    source=ConstSource.OBS,
    ref="스테판-볼츠만 상수 — CODATA 2018 권고값(SI 기본상수로부터 정의되는 exact 값)",
)
def SIGMA_SB_PHYS():
    return 5.670e-8  # W/(m^2*K^4)


@const(
    source=ConstSource.OBS,
    ref=(
        "태양상수(TOA 전천 일사 진폭) — 현재 컨센서스 TSI ~1361 W/m^2 "
        "(Kopp & Lean 2011; IPCC AR5/AR6 관행값)"
    ),
)
def S0_TOA():
    return 1361.0  # W/m^2


# 자체진단: 이 모듈에서 대문자 상수명인데 @const(...) 없이 정의된 게 있으면
# 여기서 UntaggedConstantError(ImportError)로 즉시 실패한다 — "도입 시점 강제".
verify_all_tagged(__name__, globals())
