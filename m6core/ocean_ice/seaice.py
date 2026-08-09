"""ocean_ice/seaice.py — Semtner(1976) 0층 해빙 상변화 열역학, SI 재유도.

계획서(모듈 아키텍처): "ocean_ice/seaice.py — 상변화 열역학 재사용, PHYS_CAPS/
NUM_REGULARIZERS 네임스페이스 분리". 오케스트레이터 지시(Stage4 작업항목 1):
"seaice.py 상변화 열역학 SI 재유도. PHYS_CAPS(물리적으로 의미있는 상한)와
NUM_REGULARIZERS(순수 수치안정 클램프) 네임스페이스를 명확히 분리 — 수치안정용
캡을 물리값처럼 다루면 안 됨(Stage3 CAPE_MIN 교훈과 같은 맥락). ICE_ALBEDO=0.70은
CANDIDATE/②비교대상으로 시작(§0 "실측"으로 바로 채택 금지)."

=============================================================================
"SI 재유도"가 여기서 의미하는 것 — m5dev/sphere/seaice.py와의 관계
=============================================================================
`m5dev/sphere/seaice.py`(참조 전용, 수정 금지)는 이 모델 전체가 무차원(RGAS=1
등)이던 시절 코드라, 물리상수(RHO_ICE_SI/CP_ICE_SI/LF_SI/K_ICE_SI)를 이 모델
고유의 무차원 스케일(T0=300K, KAPPA_DAY=T_rot/86400s)로 나눠 "무차원 비율"로
바꾸는 변환 계층(`ICE_GROWTH_COEFF`, `K_ICE_NONDIM` 등)이 필요했다. m6core는
Stage2/3에서 이미 "무차원화 스킴 재설계"가 아니라 "값 자체를 SI로 직접 사용"하는
방향으로 정착했다(`dycore/si_solver.py` 모듈독스트링 §핵심판단 참고) — 그래서
이 파일은 m5dev의 수치를 그대로 이식하는 게 아니라, `surface/land.py`가 이미
쓰고 있는 것과 동일한 단위계(Ts[K], 열용량[J/(m^2*K)], 플럭스[W/m^2], dt[s])로
Semtner(1976)의 두 영역(Regime A/B) 에너지수지를 **처음부터 다시 유도**한다.
그 결과 `ice_frac()`/`ice_step()`의 물리적 의미와 두 영역 분기 구조는 m5dev와
동일하지만(같은 문헌·같은 알고리즘), 모든 항이 h_ice[m]*RHO_ICE_SI[kg/m^3]*
LF_SI[J/kg] = 에너지[J/m^2] 같은 실제 SI 항등식으로 바로 검산 가능하다는 점이
다르다(m5dev는 `ICE_GROWTH_COEFF`라는 매개 변환계수 없이는 이 항등식이 보이지
않았다).

=============================================================================
PHYS_CAPS vs NUM_REGULARIZERS — 이 파일이 명시적으로 나누는 두 네임스페이스
=============================================================================
오케스트레이터가 지목한 실제 사례(m5dev `H_ICE_MAX=27.3`m)를 그대로 반영한다:
이 값은 "다년빙 물리 상한"이 아니라 "전도열속 증분이 캡 위에서 침묵 폐기되며
에너지가 누출되는 사고(m5dev E16/L0-1#1)를 막기 위해 절대 안 걸리게 넉넉히
잡은 수치 안전판"이다. Stage3가 `CAPE_MIN`에서 겪은 것과 같은 함정(수치안정용
상수를 물리량인 것처럼 다루면 그 값 자체가 유명무실해지거나, 반대로 물리적
의미를 부여받아 잘못 튜닝됨)을 막기 위해 이 파일은 두 네임스페이스를 물리적으로
분리된 `SimpleNamespace` 객체로 만든다(모듈 하단):

  - `PHYS_CAPS`      — 실제 물리적 의미가 있는 경계값(상변화 온도, 문헌상
                       해빙/해양 알베도 타당범위, 다년빙 두께 참고치). 얼마든지
                       "이 값을 벗어나면 물리적으로 이상하다"고 말할 수 있는 것들.
  - `NUM_REGULARIZERS` — 순수 수치안정 목적의 클램프/평활화 깊이. "이 값을
                       바꿔도 물리는 그대로이고 수치안정성만 바뀐다"고 말할 수
                       있는 것들 — 물리적 유도근거가 없다는 것 자체가 이
                       네임스페이스에 속하는 자격이다.

두 네임스페이스는 서로 값을 공유하지 않으며(같은 상수가 두 곳에 동시에 있을 수
없다), 하단 self-check가 `NUM_REGULARIZERS.H_ICE_MAX_M >
PHYS_CAPS.H_ICE_REALISTIC_MAX_M`(수치안전판이 물리참고치보다 넉넉히 위에 있어야
"안 걸리는 안전판"이라는 설계의도가 실제로 성립)와
`PHYS_CAPS.ICE_ALBEDO_MIN <= ICE_ALBEDO <= PHYS_CAPS.ICE_ALBEDO_MAX`(CANDIDATE
값이 최소한 문헌 타당범위 안에는 있는지)를 강제한다.

=============================================================================
ICE_ALBEDO=0.70의 CANDIDATE 판정 근거 (§0 지시: "실측"으로 바로 채택 금지)
=============================================================================
m5dev의 주석 자신이 "M1cal-v1 3-노브 동시보정값, 개별기여 분리불가"라고 자인한
값이다(REGISTRY.md) — 계획서 §0 표가 이 값을 "①문헌기초값"에서 "②비교대상"으로
강등한 근거와 동일. 이 파일은 `ConstSource.LIT, status=ConstStatus.CANDIDATE`로
시작하고, `scripts/stage4_smoke.py`의 200~300일 GPU 스모크런에서
`core.smoke_gate.judge_snowball`을 실제 궤적에 연결해 판정한 결과를
PROGRESS.md에 ADOPTED/REJECTED로 기록한다(이 파일 자체는 코드 실행 시점에
자동으로 승격시키지 않는다 — 승격은 사람이 스모크 결과를 읽고 결정하는 절차이며,
이 모듈은 그 결정을 기다리는 CANDIDATE 태그만 코드에 박아둔다).
"""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import torch

from ..clouds import coupling as _coupling
from ..core.tags import ConstSource, ConstStatus, const, verify_all_tagged
from ..surface import land as _land

__all__ = [
    "PHYS_CAPS",
    "NUM_REGULARIZERS",
    "ice_frac",
    "ice_step",
    "ice_energy_field",
    "effective_surface_fields",
]


# ---------------------------------------------------------------------------
# 물리상수(SI) — Semtner(1976) 문헌값, m5dev와 동일 출처
# ---------------------------------------------------------------------------


@const(source=ConstSource.OBS, ref="해빙 벌크밀도(Semtner 1976, Table 1)")
def RHO_ICE_SI():
    return 917.0  # kg/m^3


@const(
    source=ConstSource.OBS,
    ref="0°C 부근 얼음 비열 표준값(교과서 관행값, m5dev seaice.py와 동일 출처)",
)
def CP_ICE_SI():
    return 2100.0  # J/(kg*K)


@const(
    source=ConstSource.OBS,
    ref=(
        "물/얼음 융해잠열 표준값(core.units.LS(승화잠열)=LV+LF 항등식의 LF와 "
        "동일 물리량, 독립 문헌값으로 직접 인용 — m5dev seaice.py와 동일 출처)"
    ),
)
def LF_SI():
    return 3.34e5  # J/kg


@const(source=ConstSource.OBS, ref="해빙 열전도율(Semtner 1976)")
def K_ICE_SI():
    return 2.03  # W/(m*K)


@const(
    source=ConstSource.OBS,
    ref=(
        "해수 결빙점(염분 ~34psu 표준해수, -1.8°C) — m5dev seaice.py "
        "DESIGN_earthlike.md Sec.3 인용과 동일 문헌값. 순수얼음 융점(T_MELT_ICE, "
        "0°C)과 의도적으로 분리(해빙 저면은 -1.8°C에 고정된 해수와 접하고, "
        "빙 최상면은 0°C 부근에서 녹는 실제 물리 — 근사가 아니라 실제 비대칭)"
    ),
)
def T_FREEZE_SEAWATER():
    return 271.35  # K


@const(source=ConstSource.OBS, ref="순수얼음/눈 융점 표준값(0°C)")
def T_MELT_ICE():
    return 273.15  # K


@const(
    source=ConstSource.LIT,
    status=ConstStatus.CANDIDATE,
    ref=(
        "m5dev seaice.py ICE_ALBEDO=0.70(M1cal-v1, 2026-07-28) — REGISTRY.md 자인: "
        "a_cloud/epsilon_c와 3-노브 동시보정값, 개별기여 분리불가. 계획서 §0가 "
        "'①문헌기초값'에서 '②비교대상'으로 강등한 값 그대로 CANDIDATE로 시작. "
        "**2026-08-05 ADOPTED로 승격했다가 2026-08-06 CANDIDATE로 되돌림**: "
        "scripts/stage4_smoke.py 300일 GPU 스모크런(T21, 진짜 빙-알베도 되먹임 "
        "활성, ocean_ice/oht.py OHT_PEAK_PW_DEFAULT=2.0 PW와 동시 적용)에서 "
        "core.smoke_gate.judge_snowball만 NORMAL 판정을 근거로 승격했으나, 계획서"
        "§Stage0은 SNOWBALL+물수지+에너지수지 **3개 게이트 전부 통과**를 승격조건으로"
        "명시한다 — judge_water_balance/judge_energy_balance는 코드에 구현·단위"
        "테스트까지 됐지만 이 300일 실궤적(scripts/stage4_smoke_result.json)에는"
        "한 번도 배선된 적이 없었다(절차 위반, Stage5 독립검토에서 발견). 저장된"
        "궤적에 사후 적용한 결과: 물수지는 스핀업 첫 로그(day0) 제외 시 PASS"
        "(day≥270 P/E=1.006, 임계 0.05 여유통과), 그러나 **에너지수지는 명백히"
        "FAIL**(day≥200 평균 net TOA(asr-olr)=-46.6 W/m², day180 이후 -42~-47"
        "W/m²에서 정체, 코드 기본임계 DETOT_THRESHOLD_DEFAULT=1e-3 W/m² 대비 4자리"
        "이상 초과). 다만 이 FAIL이 ICE_ALBEDO 자체의 물리결함인지, 미검증 상태인"
        "DETOT_THRESHOLD_DEFAULT(원본 const_table.py 자인: '유도 미확인')가 300일"
        "미완주기(연주기~330일) 런에 부적합한 것인지, ICE_ALBEDO/OHT_PEAK_PW 번들"
        "적용으로 개별기여 미분리인지 구분이 안 돼 REJECTED 확정도 아직 이르다 —"
        "**재판정 보류, CANDIDATE로 되돌림**. 재승격 전 필요: (1) DETOT_THRESHOLD_"
        "DEFAULT를 연주기 인지형 tail-window로 재설계, (2) ICE_ALBEDO/OHT_PEAK_PW"
        "개별 어블레이션으로 기여분리, (3) 그 후 3게이트 전부 재적용. PROGRESS.md"
        "Stage5 절 참고. **2026-08-06 재판정(이 CANDIDATE 확정) — 위 (1)(2)(3) 전부"
        "실행 완료**: (1) `core.smoke_gate.DETOT_THRESHOLD_DEFAULT`를 1e-3(유도"
        "미확인 자리표시자) -> 1.5 W/m^2로 재설계(Trenberth & Fasullo 2008/Loeb"
        "et al. 2012 CERES 관측잔여 ~0.6-0.85 W/m^2 앵커 + tail-window 표본오차"
        "여유, `ENERGY_TAIL_FRACTION_DEFAULT=1/3`/`WATER_TAIL_FRACTION_DEFAULT=0.1`"
        "로 스핀업 배제 — core/smoke_gate.py 모듈독스트링 참고). 이 재설계된 임계로"
        "재판정해도 300일 궤적은 여전히 FAIL(46.55 W/m^2, 30배 초과) — 즉 이전"
        "FAIL은 '임계값이 비현실적으로 빡빡해서'가 아니라 진짜 잔여편향이었다는"
        "것이 이 재설계로 오히려 더 분명해짐. (2) `scripts/stage4_ablation.py`로"
        "ICE_ALBEDO/OHT_PEAK_PW 개별 어블레이션 GPU런 실행(N=21 T21, 200일, 실제"
        "GPU 완주 확인): "
        "**ice_only**(ICE_ALBEDO=0.70 되먹임 ON, OHT OFF) -> SNOWBALL NORMAL,"
        "WATER PASS(P/E=1.0235), **ENERGY FAIL**(mean|net TOA|=43.84 W/m^2,"
        "day>=133 tail). "
        "**oht_only**(OHT_PEAK_PW=2.0 ON, ICE_ALBEDO를 OCEAN_ALBEDO=0.06으로"
        "중립화해 알베도 되먹임 제거) -> SNOWBALL NORMAL, WATER PASS(P/E=1.0368),"
        "**ENERGY FAIL도 마찬가지**(mean|net TOA|=32.39 W/m^2, 동일 tail창)."
        "결정적 관찰: **ICE_ALBEDO를 완전히 중립화(되먹임 0)해도 에너지수지 FAIL이"
        "사라지지 않는다** — 32.39 W/m^2는 새 임계(1.5 W/m^2)의 21배, ice_only의"
        "43.84 W/m^2와 같은 자릿수. 두 변형 다 결합런(같은 200일 창 기준"
        "40.91 W/m^2)과 같은 자릿수로 FAIL한다 — ICE_ALBEDO 단독기여(ice_only"
        "43.84 vs oht_only 32.39, 차이 ~11.5 W/m^2)는 존재하지만 부분적일 뿐,"
        "**30 W/m^2대 바닥편향은 ICE_ALBEDO/OHT_PEAK_PW 어느 쪽도 끄면 사라지는"
        "구조가 아니다** — 이 Stage4 T21/N=21 설정 자체(방사 스킴, 격자 조도,"
        "300일 미만 스핀업 등, 이 재판정 범위 밖)에 공유된 더 근본적인 원인이"
        "있다는 강한 정황증거. (3) 3게이트 전부 재적용 — 위 결과가 그것이다."
        "**최종 판정: ADOPTED 승격 보류, CANDIDATE 유지**(REJECTED로도 확정하지"
        "않음 — ICE_ALBEDO 자체가 '물리적으로 틀렸다'는 근거는 아니다, 되먹임을"
        "꺼도 유사한 FAIL이 남기 때문). 재승격 조건: Stage4 T21/N=21 기준선 자체의"
        "에너지수지 바닥편향(두 노브 다 끈 상태의 3번째 어블레이션 변형 필요,"
        "이번엔 예산상 미실행) 원인 규명 및 해소가 선행돼야 함. "
        "**2026-08-06 재유도(0.70 -> 0.55, 청천 알베도 결손 교정 — 관측 기반 독립"
        "근거, 3-노브 얽힘 아님)**: 300일 통합검증 tail(day220-300) 실측"
        "ASR_clear=268.0 W/m^2 vs 관측(CERES 청천 흡수태양 ~287) — 청천 반사 계측"
        "분해(scratchpad albedo_decomp_300day) 결과 해빙 초과반사 25.2 W/m^2"
        "(NH 0.06 / SH 25.17)가 결손의 주범. SH 여름(tail이 남반구 하지 포함)"
        "빙선이 -53.7~-59도에서 완전피복(zonal f=1, h~3m)으로 정체 — 관측 남극"
        "여름 빙연(-65~-70도, 2월 최소 ~3e6 km^2) 대비 극단 과대이며, q_oht SH"
        "수렴은 +5~12 W/m^2로 정상 방향(OHT 결함 정황 없음)·NH 빙선 64.5도N은"
        "관측 겨울범위 내 건전 — 즉 빙선 과대는 외부 결함이 아니라 0.70 자체가"
        "만든 빙쇄정착(여름 융해 차단 -> 다년빙화 -> 재반사)이라는 귀속. 물리"
        "근거: m6core에는 눈(snow-on-ice) 모델이 없으므로 이 상수는 적설빙"
        "(0.7~0.85)이 아니라 **나맨빙(bare ice) 대표값**이어야 한다 — Perovich"
        "et al.(2002, SHEBA) 융빙기 나맨빙 0.4~0.5, CICE 관행 bare-ice ~0.51,"
        "Brandt et al.(2005) 남극 해빙대 여름 area-avg 0.4~0.6. 반사가 실제로"
        "일어나는 계절(일사가중)=융빙기라는 점에서도 융빙기 값이 대표값. 보수측"
        "상단 0.55 채택(PHYS_CAPS [0.45,0.85] 내부). frozen 오버레이(최종상태"
        "h_ice 동결) 사전확인: 0.55+ramp0.5 단독 276.2, +LAND_ALBEDO 0.25 병행"
        "281.7 — 잔여는 프로그노스틱 빙연 후퇴 되먹임으로 회수(300일 재검증으로"
        "실측, PROGRESS.md 참고). CANDIDATE 유지(3게이트 승격절차는 별도)."
    ),
)
def ICE_ALBEDO():
    return 0.55


@const(
    source=ConstSource.FREE,
    ref=(
        "해빙 증발효율(potential evap 대비) — m5dev seaice.py BETA_ICE=0.10과 "
        "동일값(DESIGN_earthlike.md Sec.1 표, 단독기여 분리불가라 FREE — "
        "surface/land.py LAND_EVAP_BETA와 동일 성격의 설계노브)"
    ),
)
def BETA_ICE():
    return 0.10


# ---------------------------------------------------------------------------
# NUM_REGULARIZERS 전용 원소값 — 물리적 유도근거 없음, 순수 수치안정 목적
# ---------------------------------------------------------------------------


@const(
    source=ConstSource.FREE,
    ref=(
        "Semtner 제로층(무열용량) 가정을 explicit Euler로 적분하기 위한 얇은 빙 "
        "스킨 등가깊이 — m5dev seaice.py C_ICE_SKIN_DEPTH_M과 동일값(0.10m, "
        "해양슬랩 50m보다 훨씬 얇게 잡아 스킨이 대기/해양보다 빠르게 반응하도록 "
        "만드는 것 자체가 존재 이유). 물리적 '얼음 표층 두께'가 아니라 순수 "
        "수치정칙화 — PHYS_CAPS에 넣지 않는 이유"
    ),
)
def C_ICE_SKIN_DEPTH_M():
    return 0.10  # m


@const(
    source=ConstSource.FREE,
    ref=(
        "전도항 K_ICE_SI*(Tf-Ts)/h 의 분모 h가 0으로 갈 때 explicit Euler가 "
        "발산하는 것을 막는 바닥값 — m5dev seaice.py H_ICE_MIN과 동일 근거(CICE "
        "'minimum new-ice thickness' 카테고리와 같은 취지). 실제 프로그노스틱 "
        "두께 자체엔 영향 없음(전도항 분모에서만 사용)"
    ),
)
def H_ICE_MIN():
    return 0.05  # m


@const(
    source=ConstSource.FREE,
    ref=(
        "H_ICE_MAX=27.3m — 오케스트레이터 지시가 명시한 실제 사례 그대로 승계: "
        "m5dev L0-1 대장#1(2026-08-04)이 확인한 대로, 원래 10.0m 캡이 실제로 "
        "바인딩되며(6.9% 셀 캡 도달) 전도열속 증분이 캡 위에서 침묵 폐기돼 "
        "0.33 W/m^2 에너지수지 누출을 일으켰다. 27.3m은 '절대 안 걸리는 안전판'을 "
        "실제로 달성하기 위해 물리적 다년빙 두께(PHYS_CAPS.H_ICE_REALISTIC_MAX_M "
        "~10m)보다 넉넉히 위로 잡은 순수 수치값 — 다년빙 캡이 아니다(모듈독스트링 "
        "PHYS_CAPS/NUM_REGULARIZERS 절 참고)"
    ),
)
def H_ICE_MAX():
    return 27.3  # m


@const(
    source=ConstSource.FREE,
    ref=(
        "빙 스킨 explicit Euler 스텝당 최대 온도변화 클램프[K] — "
        "surface/land.py MAX_DT_PER_STEP_K_SURFACE(5K)와 동일 성격의 수치안정화 "
        "노브. C_ICE(스킨 열용량)가 land 스킨보다 작은 자릿수라 별도 값으로 "
        "분리(공용 재사용하지 않는 이유: 물리량이 다른 층이라 우연한 값 일치에 "
        "기대지 않는다)"
    ),
)
def MAX_DT_PER_STEP_K_ICE():
    return 5.0  # K


@const(
    source=ConstSource.FREE,
    ref=(
        "지표알베도/증발효율을 OCEAN->ICE 값으로 블렌드하는 h_ice 램프 깊이 — "
        "m5dev seaice.py H_ICE_REF(0.1m)와 동일 근거(빙 발생 시점의 계단불연속을 "
        "피하기 위한 순수 평활화, 물리적 '빙 알베도 전이층 두께'로 문헌대조된 값 "
        "아님). **2026-08-06 0.10 -> 0.50 재조정(청천 알베도 결손 교정)**: 해빙 "
        "알베도의 두께의존은 ~0.5m 부근에서 포화(Maykut 1982 박빙 광학, CICE "
        "두께의존 알베도 파라미터화 관행) — 0.1m 포화는 신빙/박빙(실제 알베도 "
        "0.2~0.4)에 성숙빙 알베도를 즉시 부여해 한계빙역(MIZ) 반사를 과대평가 "
        "했다(300일 분해 실측에서 SH 빙연 -53.7도 셀들이 h~0.16m로 f=0.92). "
        "FREE(평활화 파라미터) 분류는 유지하되 스케일만 문헌 포화두께로 정합"
    ),
)
def H_ICE_ALBEDO_RAMP_M():
    return 0.50  # m


# ---------------------------------------------------------------------------
# PHYS_CAPS 전용 원소값 — 문헌 타당범위 참고치(진단/self-check용, 적분 클램프 아님)
# ---------------------------------------------------------------------------


@const(
    source=ConstSource.OBS,
    ref=(
        "나맨빙(bare sea ice)~적설빙 알베도 문헌 타당범위 하한 — Curry et al. "
        "(1995) 'Sea ice-albedo climate feedback mechanism', Perovich & "
        "Polashenski(2012) 관행범위(나맨 다년빙 ~0.5부터). CANDIDATE ICE_ALBEDO가 "
        "이 범위 안에 있는지 self-check하는 용도일 뿐, 적분 중 어떤 클램프에도 "
        "쓰이지 않음(NUM_REGULARIZERS와의 구조적 차이)"
    ),
)
def ICE_ALBEDO_PHYS_MIN():
    return 0.45


@const(
    source=ConstSource.OBS,
    ref="적설 신빙 알베도 문헌 타당범위 상한(Curry et al. 1995/Perovich 관행값, 습설~0.85)",
)
def ICE_ALBEDO_PHYS_MAX():
    return 0.85


@const(
    source=ConstSource.OBS,
    ref=(
        "다년빙(multi-year ridged ice) 두께 문헌 참고치 — 관측 범위 대체로 "
        "2~5m, 극단 리징 지역도 10m 안팎(CICE/관측 관행). NUM_REGULARIZERS의 "
        "H_ICE_MAX(27.3m, 수치안전판)와 대조하는 진단 전용 값 — 이 값 자체로 "
        "적분을 제한하지 않는다"
    ),
)
def H_ICE_REALISTIC_MAX_M():
    return 10.0  # m


PHYS_CAPS = SimpleNamespace(
    T_FREEZE_SEAWATER_K=T_FREEZE_SEAWATER,
    T_MELT_ICE_K=T_MELT_ICE,
    ICE_ALBEDO_MIN=ICE_ALBEDO_PHYS_MIN,
    ICE_ALBEDO_MAX=ICE_ALBEDO_PHYS_MAX,
    H_ICE_REALISTIC_MAX_M=H_ICE_REALISTIC_MAX_M,
)

NUM_REGULARIZERS = SimpleNamespace(
    C_ICE_SKIN_DEPTH_M=C_ICE_SKIN_DEPTH_M,
    H_ICE_MIN_M=H_ICE_MIN,
    H_ICE_MAX_M=H_ICE_MAX,
    MAX_DT_PER_STEP_K_ICE=MAX_DT_PER_STEP_K_ICE,
    H_ICE_ALBEDO_RAMP_M=H_ICE_ALBEDO_RAMP_M,
)

# self-check(§핵심설계결정4 요구 그대로): 두 네임스페이스가 실제로 분리된 목적을
#갖는지 코드로 강제 — "수치 안전판이 물리 참고치보다 넉넉히 위" +
# "CANDIDATE 물리값이 최소 문헌범위 안에는 있는지".
assert NUM_REGULARIZERS.H_ICE_MAX_M > PHYS_CAPS.H_ICE_REALISTIC_MAX_M, (
    "NUM_REGULARIZERS.H_ICE_MAX_M은 PHYS_CAPS.H_ICE_REALISTIC_MAX_M보다 넉넉히 "
    "위에 있어야 '절대 안 걸리는 안전판'이라는 설계의도가 성립한다(m5dev E16 "
    "에너지누출 반례) — 이 assert가 실패하면 수치캡이 물리캡보다 낮아 다시 "
    "침묵 폐기 버그가 재발할 위험이 있다는 뜻"
)
assert PHYS_CAPS.ICE_ALBEDO_MIN <= ICE_ALBEDO <= PHYS_CAPS.ICE_ALBEDO_MAX, (
    f"ICE_ALBEDO(CANDIDATE)={ICE_ALBEDO}가 문헌 타당범위 "
    f"[{PHYS_CAPS.ICE_ALBEDO_MIN}, {PHYS_CAPS.ICE_ALBEDO_MAX}] 밖 — CANDIDATE로 "
    "시작하더라도 최소한 물리적으로 타당한 범위 안에 있어야 함"
)


# ---------------------------------------------------------------------------
# 상변화 열역학 본체 (SI)
# ---------------------------------------------------------------------------


def ice_frac(h_ice: torch.Tensor) -> torch.Tensor:
    """(J,I) 알베도/증발효율 블렌드 전용 면적등가 빙분율 — 이 아쿠아플래닛+육지
    모델엔 셀 내부 빙 농도(sub-grid concentration) 프로그노스틱이 없으므로, 순수
    두께 h_ice가 `NUM_REGULARIZERS.H_ICE_ALBEDO_RAMP_M`을 넘으면 이미 알베도가
    완전히 포화됐다고 보는 선형 램프(m5dev sw_ice_factor와 동일 근거)."""
    return (h_ice / float(NUM_REGULARIZERS.H_ICE_ALBEDO_RAMP_M)).clamp(0.0, 1.0)


def ice_step(
    Ts: torch.Tensor,
    h_ice: torch.Tensor,
    Fnet: torch.Tensor,
    c_ml: torch.Tensor,
    dt: float,
) -> "tuple[torch.Tensor, torch.Tensor]":
    """한 스텝 explicit Semtner-0 상변화 갱신(SI) — (J,I) 해양 셀에서만 물리적
    의미가 있다(호출부가 land_mask로 최종 합성). 반환: (Ts_new, h_new).

    Regime A(h_ice==0, 개방해양): 벌크 혼합층 업데이트 `Ts + dt*Fnet/c_ml`(land.py
    surface_flux_step과 동일 수치안정 클램프 `MAX_DT_PER_STEP_K_SURFACE` 재사용,
    독립 재정의 아님 — Stage1 교훈 "모듈째 임포트" 패턴). 그 결과가 결빙점
    아래로 내려가면 c_ml 전체 컬럼을 결빙점에 고정하고, 냉각이 저지된 만큼의
    현열 결손(deficit_K*c_ml[J/m^2])을 정확히 같은 크기의 잠열
    (RHO_ICE_SI*LF_SI*h_from_open)로 전환한다 — 에너지 손실/생성 없음(대수적으로
    정확, test_seaice.py에서 수치 검증).

    Regime B(h_ice>0, 빙피복): Ts를 빙/눈 스킨온도로 재해석, 작은 명시적 열용량
    C_ICE=RHO_ICE_SI*CP_ICE_SI*C_ICE_SKIN_DEPTH_M(NUM_REGULARIZERS)로
    (Fnet+F_cond)에 대해 전진한다. F_cond=K_ICE_SI*(Tf-Ts)/h_safe는 저면에서
    스킨으로 올라오는 Semtner 전도플럭스이며, 동시에 저면 결빙/융해를 구동한다
    (dh/dt=F_cond/(RHO_ICE_SI*LF_SI)). 상면 융해는 T_MELT_ICE 클램프+초과에너지의
    상면 삭마로 별도 처리. H_ICE_MAX(NUM_REGULARIZERS) 캡이 성장을 차단하면
    차단된 잠열 상당분을 스킨에서 회수해 에너지를 보존한다(m5dev E16과 동일
    보정, SI 형태로 재유도)."""
    ice_present = h_ice > 0.0
    h_safe = h_ice.clamp(min=float(NUM_REGULARIZERS.H_ICE_MIN_M))
    Tf = float(T_FREEZE_SEAWATER)
    Tm = float(T_MELT_ICE)
    rho_L = float(RHO_ICE_SI) * float(LF_SI)  # J/m^3, meters<->energy 변환계수
    C_ICE = float(RHO_ICE_SI) * float(CP_ICE_SI) * float(NUM_REGULARIZERS.C_ICE_SKIN_DEPTH_M)  # J/(m^2*K)
    dt_clamp_open = float(_land.MAX_DT_PER_STEP_K_SURFACE)
    dt_clamp_ice = float(NUM_REGULARIZERS.MAX_DT_PER_STEP_K_ICE)

    # ---- Regime A: 벌크 혼합층 + 결빙 개시 ----
    raw_dT_open = (dt * Fnet / c_ml).clamp(min=-dt_clamp_open, max=dt_clamp_open)
    Ts_open_raw = Ts + raw_dT_open
    deficit_K = (Tf - Ts_open_raw).clamp(min=0.0)  # >0 이면 결빙점 아래로 내려갔을 것
    Ts_open = torch.where(deficit_K > 0.0, torch.full_like(Ts, Tf), Ts_open_raw)
    h_from_open = deficit_K * c_ml / rho_L  # m, 새로 생긴 빙(결손 현열 == 방출 잠열)

    # ---- Regime B: 빙 스킨 + 저면 전도성장/융해 ----
    F_cond = float(K_ICE_SI) * (Tf - Ts) / h_safe  # W/m^2, >0이면 스킨 가열+빙 성장
    raw_dT_ice = (dt * (Fnet + F_cond) / C_ICE).clamp(min=-dt_clamp_ice, max=dt_clamp_ice)
    Ts_ice_raw = Ts + raw_dT_ice
    surplus_K = (Ts_ice_raw - Tm).clamp(min=0.0)  # >0 이면 0도 넘었을 것(상면삭마)
    Ts_ice = torch.where(surplus_K > 0.0, torch.full_like(Ts, Tm), Ts_ice_raw)
    h_topmelt = surplus_K * C_ICE / rho_L  # m, 이번스텝 상면삭마량

    h_from_ice_raw = h_ice + dt * F_cond / rho_L - h_topmelt
    fully_melted = (h_from_ice_raw <= 0.0) & ice_present
    # 완전융해 시 스킨온도는 더는 의미없음 -- 노출된 하부해양은 Tf에 고정된
    # 저빙 저장고였다고 취급(Regime A로 전환하는 다음 스텝과 연속적, m5dev와 동일).
    Ts_ice = torch.where(fully_melted, torch.full_like(Ts, Tf), Ts_ice)

    # H_ICE_MAX 캡 차단분의 에너지 보존 복원(m5dev E16, SI 재유도).
    blocked = (h_from_ice_raw - float(NUM_REGULARIZERS.H_ICE_MAX_M)).clamp(min=0.0)
    Ts_ice = Ts_ice - blocked * rho_L / C_ICE
    h_from_ice = h_from_ice_raw.clamp(min=0.0, max=float(NUM_REGULARIZERS.H_ICE_MAX_M))

    Ts_new = torch.where(ice_present, Ts_ice, Ts_open)
    h_new = torch.where(ice_present, h_from_ice, h_from_open).clamp(
        min=0.0, max=float(NUM_REGULARIZERS.H_ICE_MAX_M)
    )
    return Ts_new, h_new


def ice_energy_field(Ts: torch.Tensor, h_ice: torch.Tensor, c_ml: torch.Tensor) -> torch.Tensor:
    """(J,I) 진단용 컬럼 에너지[J/m^2] — 에너지수지 게이트(judge_energy_balance)에
    ice-off `c_ml*Ts`를 그대로 쓰면 빙 형성/융해 순간에 불연속이 생긴다(잠열이
    반영 안 됨). m5dev ice_energy_field와 동일 구조를 SI 단위[J/m^2]로 재유도:

        h_ice==0:  c_ml*Ts                                            (개방해양)
        h_ice>0 :  c_ml*T_FREEZE_SEAWATER                              (저빙 해양,
                                                                          동결저장고)
                    + C_ICE*(Ts - T_FREEZE_SEAWATER)                    (스킨 현열 편차)
                    - RHO_ICE_SI*LF_SI*h_ice                            (빙에 갇힌
                                                                          잠열, 뺄셈)
    """
    ice_present = h_ice > 0.0
    Tf = float(T_FREEZE_SEAWATER)
    C_ICE = float(RHO_ICE_SI) * float(CP_ICE_SI) * float(NUM_REGULARIZERS.C_ICE_SKIN_DEPTH_M)
    rho_L = float(RHO_ICE_SI) * float(LF_SI)
    e_open = c_ml * Ts
    e_ice = c_ml * Tf + C_ICE * (Ts - Tf) - rho_L * h_ice
    return torch.where(ice_present, e_ice, e_open)


def effective_surface_fields(
    surf: "_land.SurfaceParams",
    h_ice: torch.Tensor,
    *,
    ice_albedo: float = None,
    ocean_albedo: float = None,
) -> "_land.SurfaceParams":
    """빙-알베도 되먹임 루프의 실제 배선 지점 — 매 스텝 h_ice로부터 (J,I)
    알베도/증발효율을 다시 계산해 `surf`(정적 land_mask/heat_capacity는 그대로,
    albedo/evap_beta만 h_ice 함수로 교체)를 반환한다.

    육지 셀은 h_ice와 무관하게 항상 원래 값(LAND_ALBEDO/LAND_EVAP_BETA) 유지 —
    이 Stage에 육지 적설(snow-on-land)은 범위 밖(m5dev seaice.py 모듈독스트링과
    동일 스코핑, "M5-2 Land snow ... out of scope" 그대로 승계).

    해양 셀은 `ice_frac(h_ice)`로 OCEAN_ALBEDO(clouds.coupling.SURFACE_ALBEDO_OCEAN,
    모듈째 임포트 — Stage1 교훈)에서 ICE_ALBEDO(CANDIDATE)로, evap_beta는 1.0에서
    BETA_ICE로 선형 블렌드된다 — h_ice가 0으로 돌아가면 두 필드 모두 정확히
    해빙 이전 값으로 복귀(비트동일은 아니지만 함수적으로 연속).

    Phase 0 교육노브 인자화(2026-08-06, climate-edu PLAN.md §2.1-2.2):
    `ice_albedo`(None -> 모듈상수 ICE_ALBEDO 0.55)·`ocean_albedo`(None -> 종전
    하드코딩 그대로 clouds.coupling.SURFACE_ALBEDO_OCEAN 0.06). **ocean_albedo
    인자화가 곧 '덮어쓰기 함정' 해소**: 종전엔 호출부(cfg.ocean_albedo)가 뭘
    넣었든 이 함수가 모듈상수 0.06으로 매 스텝 덮어썼다 — 이제 coupled_step이
    cfg.ocean_albedo를 명시 전달한다. 기본값(None/0.06 동일 float)이면 종전과
    byte-identical."""
    land_mask = surf.land_mask
    f = ice_frac(h_ice)
    alpha_ice = float(ICE_ALBEDO) if ice_albedo is None else float(ice_albedo)
    ocean_albedo = (
        float(_coupling.SURFACE_ALBEDO_OCEAN) if ocean_albedo is None else float(ocean_albedo)
    )
    alpha_ocean_eff = ocean_albedo + (alpha_ice - ocean_albedo) * f
    beta_ocean_eff = 1.0 + (float(BETA_ICE) - 1.0) * f

    albedo = torch.where(land_mask, surf.albedo, alpha_ocean_eff)
    evap_beta = torch.where(land_mask, surf.evap_beta, beta_ocean_eff)
    return dataclasses.replace(surf, albedo=albedo, evap_beta=evap_beta)


verify_all_tagged(__name__, globals())
