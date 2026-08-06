"""gates/registry.py — REGISTRY.md 승격판, 코드레벨 태그 강제.

계획서(~/.claude/plans/optimized-sniffing-llama.md, 모듈 아키텍처):
"gates/registry.py — REGISTRY.md 승격판, 코드레벨 태그 강제."
작업항목 1: "wiki/constants/REGISTRY.md를 파싱하거나 핵심 행(kappa/tau_dry/kwv_win/
sw_scale/a_cloud/rh_crit/eps_c_high/qflux_oht_pw 등)을 직접 이식해 core/tags.py의
_REGISTRY(상수 태깅)와 연결된 코드레벨 조회 인터페이스로 승격. m5dev 이력과 m6core
신규 태깅이 같은 근거로 연결되는지 확인."

## 설계 결정: "파싱" 대신 "직접 이식"을 택한 이유

`wiki/constants/REGISTRY.md`는 740줄의 자연어 감사일지(정정 이력·EKI 실험 로그·
문헌대조 서사가 표 셀 안에 그대로 섞여 있음, 예: kappa/tau_dry 행 하나가 4000자
넘는 서사를 담고 있다)이지, 안정된 스키마의 데이터 파일이 아니다. 정규식 파서를
쓰면 "파싱이 성공했다"는 착시가 "값을 정확히 읽었다"를 보장하지 않는 위험한
근사가 된다(이 프로젝트 전체가 반복적으로 겪은 "추측을 확정값처럼 쓰지 않는다"는
감사 규율과 정면으로 충돌). 그래서 이 모듈은 REGISTRY.md의 **최신(2026-08-05)
확정 판정**만 사람이 직접 읽고 `M5DEV_SEED`에 값/출처/판정문구를 그대로 옮겨
적는(직접 이식) 방식을 택했다 — 계획서 문구 "파싱하거나 **직접 이식**해"가 이미
이 선택지를 명시적으로 허용한다. 각 항목은 REGISTRY.md 내 확인 가능한 절 이름을
`registry_section`에 남겨 감사 추적성을 유지한다.

## 코드레벨 조회 인터페이스

`core/tags.py`의 `_REGISTRY`는 (module, name) -> ConstMeta 매핑만 제공하고,
"이 이름이 m5dev의 어느 값과 같은 물리량인가", "동일 이름이 여러 모듈에서
서로 다르게 분류되지 않았는가" 같은 **교차모듈 감사 질문**에는 답하지 않는다
(모듈 단위 조회만 지원하도록 의도적으로 좁게 설계됨, tags.py 자체 독스트링
"한계" 절 참고). 이 파일이 그 위에 얹는 감사 계층이다.
"""
from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..core import tags as _tags
from ..core.tags import ConstMeta, ConstSource, ConstStatus

__all__ = [
    "M5DevRow",
    "M5DEV_SEED",
    "M6CORE_LINEAGE_MAP",
    "LineageVerdict",
    "check_lineage",
    "verify_all_lineage",
    "CrossModuleConflict",
    "find_cross_module_conflicts",
    "list_by_status",
    "unresolved_candidates",
    "all_m6core_submodules",
    "import_all_m6core_submodules",
    "unresolved_candidates_full_scan",
]


# ---------------------------------------------------------------------------
# m5dev REGISTRY.md 핵심 행 직접 이식 (2026-08-05 최신 확정 판정 기준)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class M5DevRow:
    """`wiki/constants/REGISTRY.md`에서 직접 이식한 상수 하나의 감사 스냅샷."""

    key: str
    value: float
    tier: str  # "①입력상수" / "②관측목표" / "③자유변수" / "게이트임계"
    verdict: str  # REGISTRY.md의 최종 판정 문구(요약, 원문 그대로 축약)
    citation: str  # 문헌/출처
    registry_section: str  # REGISTRY.md 내 절 식별자(감사 추적용, 줄번호 아님 — 파일이
    # 자주 append되어 줄번호가 안정적이지 않음. §라벨/이력 날짜로 추적)


#: 2026-08-05 기준 최신 확정값. `p19_CPDF1_ckpt_final.pt` 이후 `cpdf_maineki`
#: (8멤버x4iter x365일) 재보정이 a_cloud/rh_crit/eps_c_high/sw_scale 4노브를
#: 갱신했으므로, 이 4개는 그 결과값을 쓴다 — `p19_HH9FIX2_ckpt_final.pt`는
#: CPDF1(구름폐쇄식 Smith90 교체, Csat 25~38%->0.0%) **이전** 체크포인트라
#: "현재 프로덕션"이 아니다(자세한 근거는 gates/benchmark.py 모듈독스트링
#: "현재 프로덕션 체크포인트 판단" 절 참고).
M5DEV_SEED: Dict[str, M5DevRow] = {
    "kappa": M5DevRow(
        key="kappa",
        value=27.239,
        tier="①입력상수(예외)",
        verdict=(
            "채택 거부 확정, 그러나 현재값 자체는 (a)개연성 있음(HH-F 이중검정, "
            "kappa_phys≈0.078 m^2/kg가 문헌 kappa_lit≈0.16~0.20의 2~2.5배 이내). "
            "목표역산값은 부호가 음수로 나와 반박됨 — 결함이 kappa 크기가 아니라 "
            "bands4 구조(tau_dry=3.5 포화)에 있다는 재확인."
        ),
        citation="Williams(2026, JAMES, arXiv:2508.09353) Table 1; Frierson(2006)",
        registry_section="§I-2/§L-3, HH-4~HH-F(2026-08-04/05)",
    ),
    "tau_dry": M5DevRow(
        key="tau_dry",
        value=3.5,
        tier="①입력상수(예외)",
        verdict=(
            "유지 확정(기각 아님). 문헌불일치(HH-G강화: Frierson 원스킴 f_l=0.1 역산 "
            "대비 5.8~7.0배 초과, '개연성 낮음')에도 불구, 실제로 낮춘 대안(0.4~0.6)이 "
            "HH-H 3D 스모크에서 100일 내 SSTpole 225~227K로 즉시 SNOWBALL-FLAG 발동 — "
            "물리건강성 게이트 불통과라 대안이 실행 불가능함을 확인 후 현재값 유지."
        ),
        citation="Frierson(2006)/Isca linear_tau/CESM gray-radiation-aquaplanet",
        registry_section="§I-2, HH-4/HH-G/HH-G강화/HH-H(2026-08-04/05)",
    ),
    "kwv_win": M5DevRow(
        key="kwv_win",
        value=0.4,
        tier="①입력상수(예외)",
        verdict="채택 거부 확정, 미확인((c)대조불가) — MT_CKD 창밴드 2차문헌 못 찾음.",
        citation="미확인(MT_CKD 탐색 실패)",
        registry_section="§I-2, HH-4/HH-E",
    ),
    "sw_scale": M5DevRow(
        key="sw_scale",
        value=1.2035,
        tier="③자유변수",
        verdict=(
            "cpdf_maineki it3 수렴값 — production 확정 갱신. 부수발견: §L0-1 #4 목표"
            "앵커(1.204)와 강제대입 없이 0.3% 오차로 자연 수렴."
        ),
        citation="net CRE 관측화(M5-6) 재균형, EKI5 이후 동결해제",
        registry_section="§F/§L-3, 2026-08-05 cpdf_maineki 채택",
    ),
    "a_cloud": M5DevRow(
        key="a_cloud",
        value=0.2329,
        tier="③자유변수",
        verdict=(
            "cpdf_maineki it3 채택. CLOUD-1 결손을 흡수하는 유효계수(물리 유도 아님, "
            "성격 불변). SW_CRE 잔차(-45 목표 대비 -25~-26)는 채택 후에도 미해소 — "
            "별도 미해결 항목으로 이관(구조적 불가능은 아님, EKI 탐색편중이 원인)."
        ),
        citation="CALIBRATION_PLAN 개정2 이후 재보정, CPDF1 이후 cpdf_maineki",
        registry_section="§F2/§L-3, 2026-08-05 cpdf_maineki 채택",
    ),
    "rh_crit": M5DevRow(
        key="rh_crit",
        value=0.8103,
        tier="③자유변수",
        verdict=(
            "cpdf_maineki it3 채택. 문헌 자신이 '경험상수·조정 파라미터'로 규정, "
            "격자해상도 의존 — corr(rh_crit,meanC)=-0.93 실측으로 코드예측 확인."
        ),
        citation="문헌상 경험적 조정 파라미터(격자의존)",
        registry_section="§L-3, 2026-08-05 cpdf_maineki 채택",
    ),
    "eps_c_high": M5DevRow(
        key="eps_c_high",
        value=0.1059,
        tier="③자유변수",
        verdict=(
            "cpdf_maineki it3 채택. 구름 수액량이 모델에 없어 대응 물리량 자체가 "
            "미정의 — 앵커 불가는 검색 부족이 아니라 구조적 귀결(§I 분류 2)."
        ),
        citation="분류 2: 모델결손 종속 유효상수(구조상 앵커 불가)",
        registry_section="§I-1/§L-3, 2026-08-05 cpdf_maineki 채택",
    ),
    "qflux_oht_pw": M5DevRow(
        key="qflux_oht_pw",
        value=2.0,
        tier="①확정",
        verdict="정합 — Trenberth 관측범위(~1.8-2.0 PW) 안.",
        citation="Trenberth (해양 열수송 관측 추정)",
        registry_section="§L-1, 대조완료(2026-08-05)",
    ),
    "TAU_FRIC": M5DevRow(
        key="TAU_FRIC",
        value=1.0,
        tier="①확정",
        verdict="대조완료 — Held-Suarez(1994) 원논문 마찰 시간척도 k_f^-1=1 day와 정합.",
        citation="Held & Suarez (1994), BAMS",
        registry_section="§L-1, 대조완료(2026-08-05)",
    ),
    "ICE_EDGE_CRIT": M5DevRow(
        key="ICE_EDGE_CRIT",
        value=30.0,
        tier="①확정",
        verdict=(
            "대조완료 — Budyko/Sellers EBM 계열, North(1975) 이후 표준화된 대빙모자 "
            "불안정 임계 ~30도와 정합(Budyko 1969 원논문 1차확인은 페이월로 미완, "
            "표준 2차문헌 경로로 확인)."
        ),
        citation="Budyko(1969)/Sellers(1969)/North(1975)",
        registry_section="§L-1, 대조완료(2026-08-05)",
    ),
    "OCEAN_ALBEDO": M5DevRow(
        key="OCEAN_ALBEDO",
        value=0.06,
        tier="②관측앵커",
        verdict="실측, 단독기여 명확 — 스모크 검증 없이도 채택 가능한 계열.",
        citation="해양 표면 단파 알베도 관측 표준값",
        registry_section="계획서 §Stage0 표",
    ),
    "C_E": M5DevRow(
        key="C_E",
        value=0.0013,
        tier="②비교대상(직접치환 금지)",
        verdict=(
            "무차원계 값이라 SI C_E 직접비교 금지(발굴#23) — ps0 확정(HH-F) 이후에도 "
            "STAGE0_BASELINE.md는 이 항목을 '표면 플럭스: CANDIDATE 없음(②로 강등)'으로 "
            "명시. 인용연도는 원래 'Large & Pond 1981'로 오귀인됐던 것을 이 세션 "
            "Stage1 감사에서 1982(잠열/현열 교환계수 논문)로 정정."
        ),
        citation="(정정) 잠열/현열 벌크교환계수 문헌, 1982",
        registry_section="발굴#23, m6core Stage1 독립감사(2026-08-05, 감독 직접수정)",
    ),
    "ICE_ALBEDO": M5DevRow(
        key="ICE_ALBEDO",
        value=0.70,
        tier="③자유변수(v1 '실측' 분류 철회)",
        verdict=(
            "3-노브 동시보정값(a_cloud/ICE_ALBEDO/eps_c 개정2), 개별기여 분리불가로 "
            "'실측' 분류 철회 — ②비교대상으로 재유도 필요."
        ),
        citation="CALIBRATION_PLAN 개정2(2026-07-28) 3노브 동시조정",
        registry_section="§0(계획서), REGISTRY.md §F2",
    ),
    # -------------------------------------------------------------------
    # 2026-08-06 Stage5 재검토 결함2 확장 — REGISTRY.md §L-1/§L-2/§L-3
    # (발굴#24 51개 3분류 전수 적용, 2026-08-05) 나머지 항목 이식.
    # 기초 SI상수 8종은 REGISTRY.md §L-1 표(620행)에 "✅정합(문헌표준값/정의값),
    # 작업 불필요"로만 요약돼 있어(개별 실행값 미기재), m6core `@const(...)` 태그에
    # 실제로 적힌 값·출처를 그대로 이식하고 REGISTRY.md의 "정합" 판정을 verdict에
    # 옮긴다(값 자체의 1차 출처는 m6core 태그, 판정문의 출처는 REGISTRY.md).
    # -------------------------------------------------------------------
    "RHO_ICE_SI": M5DevRow(
        key="RHO_ICE_SI",
        value=917.0,
        tier="①확정",
        verdict="정합(문헌표준값/정의값), 작업 불필요 — 8종 기초 SI상수 중 하나.",
        citation="Semtner(1976) Table 1",
        registry_section="§L-1(620행), 대조완료(2026-08-05)",
    ),
    "CP_ICE_SI": M5DevRow(
        key="CP_ICE_SI",
        value=2100.0,
        tier="①확정",
        verdict="정합(문헌표준값/정의값), 작업 불필요.",
        citation="0°C 부근 얼음 비열 표준값(교과서 관행값)",
        registry_section="§L-1(620행), 대조완료(2026-08-05)",
    ),
    "K_ICE_SI": M5DevRow(
        key="K_ICE_SI",
        value=2.03,
        tier="①확정",
        verdict="정합(문헌표준값/정의값), 작업 불필요.",
        citation="Semtner(1976) 해빙 열전도율",
        registry_section="§L-1(620행), 대조완료(2026-08-05)",
    ),
    "LF_SI": M5DevRow(
        key="LF_SI",
        value=3.34e5,
        tier="①확정",
        verdict=(
            "정합(문헌표준값/정의값), 작업 불필요 — core.units.LS(승화잠열)=LV+LF "
            "항등식의 LF와 동일 물리량(m6core 쪽 독립 재확인, RHO_ICE_SI/K_ICE_SI와 "
            "동일 모듈에 태깅)."
        ),
        citation="물/얼음 융해잠열 표준값(AMS Glossary/Emanuel 1994 Table 2.1)",
        registry_section="§L-1(620행), 대조완료(2026-08-05)",
    ),
    "RHO_WATER": M5DevRow(
        key="RHO_WATER",
        value=1000.0,
        tier="①확정",
        verdict="정합(문헌표준값/정의값), 작업 불필요.",
        citation="액체 물 밀도 표준값(4°C 기준 근사, ISO/기상학 관행)",
        registry_section="§L-1(620행), 대조완료(2026-08-05)",
    ),
    "CP_WATER": M5DevRow(
        key="CP_WATER",
        value=4186.0,
        tier="①확정",
        verdict="정합(문헌표준값/정의값), 작업 불필요.",
        citation="액체 물 비열 표준값(AMS Glossary of Meteorology)",
        registry_section="§L-1(620행), 대조완료(2026-08-05)",
    ),
    "T0_K": M5DevRow(
        key="T0_K",
        value=300.0,
        tier="①확정",
        verdict=(
            "정합(문헌표준값/정의값), 작업 불필요 — REGISTRY.md 원문은 값만 기재하고 "
            "설명은 생략했다. ⚠️**분류 관점 차이 기록(대조 중 발견, 값 자체는 불일치 "
            "아님)**: m6core `core.units.T0`는 이 300K를 '관측 전구평균기온(~288K)이 "
            "아니라 무차원화 스킴의 자유설계 라운드값'으로 명시하며 의도적으로 "
            "source=FREE로 분류한다(OBS/LIT 아님) — REGISTRY.md가 이 항목을 ①(정의값)에 "
            "놓은 것과 결이 다르다. 값은 300.0으로 완전히 일치하고 units.py 자체 설명이 "
            "논리적으로 방어 가능해 보여 재분류를 강제하지 않지만(units.py는 이 재검토 "
            "범위 밖), 다음 감사가 '같은 이름 다른 분류축' 함정(발굴#23류)으로 추적할 "
            "수 있도록 여기 남긴다."
        ),
        citation="무차원화 기준온도 앵커(m6core) / 정의값(REGISTRY.md 원문 기재 근거 미상)",
        registry_section="§L-1(620행), 대조완료(2026-08-05)",
    ),
    "T_ROT_DAY_SI": M5DevRow(
        key="T_ROT_DAY_SI",
        value=86400.0,
        tier="①확정",
        verdict=(
            "정합(문헌표준값/정의값), 작업 불필요. ⚠️**이름 대응 추정(확정 아님)**: "
            "m6core에는 'T_ROT_DAY_SI'라는 이름의 상수가 없다 — 여기서는 값·설명 "
            "('정의상 정확히 86400s')이 가장 가까운 `surface.diurnal.T_DAY_S`(평균 "
            "태양일)에 매핑했다. REGISTRY.md 쪽 원 용도(예: 자전주기 무차원화 "
            "KAPPA_DAY=T_rot/86400s, ocean_ice/seaice.py 모듈독스트링 참고)가 항성일이 "
            "아니라 태양일인지는 REGISTRY.md 원문에 명시가 없어 완전확정은 아니다."
        ),
        citation="평균 태양일 길이 — SI 초 정의로부터 유도되는 exact 값",
        registry_section="§L-1(620행), 대조완료(2026-08-05)",
    ),
    "kco2_band": M5DevRow(
        key="kco2_band",
        value=0.308,
        tier="①확정(Tier1-A)",
        verdict=(
            "정합 — ckpt 확인 완료(대장 항목 아님). m6core는 kappa/tau_dry/kwv_win과 "
            "같은 이유로 이 스칼라 자체가 아키텍처상 존재하지 않는다(bands4가 밴드별 "
            "BAND*_TAU_*_SCALE 구조로 재설계됨, CO2 floor 로그강제력 스칼라를 별도로 "
            "두지 않음) — 미이식, 재유도 대상 아님."
        ),
        citation="비응결 CO2 floor 계수 — 배증강제 3.7 W/m² 역산 정합값",
        registry_section="§L-1(621행), Tier1-A 확정(2026-08-05)",
    ),
    "H_ICE_MAX": M5DevRow(
        key="H_ICE_MAX",
        value=27.3,
        tier="①확정(예외 — 물리캡)",
        verdict=(
            "★이탈이나 ①(물리캡, 실제로 물림) — 10.0m 캡이 실측 6.9% 셀에서 바인딩돼 "
            "0.33 W/m² 에너지수지 누출을 일으킨 것을 확인 후 27.3m으로 직접대입(EKI "
            "아님). ⚠️**분류 관점 차이**: m6core `ocean_ice.seaice.H_ICE_MAX`는 값은 "
            "27.3으로 동일하게 이식됐으나 source=FREE로 태깅돼 있다(REGISTRY.md는 "
            "①확정) — 독스트링은 '다년빙 캡이 아니라 순수 수치 안전판'이라는 성격을 "
            "강조하는데, 이는 REGISTRY.md의 '물리상한 유도값'이라는 프레이밍과 강조점이 "
            "다르다(둘 다 27.3m 자체를 부정하지는 않음, 이 항목의 '왜 이 값인가' "
            "서사가 두 문서에서 다른 각도로 쓰였다는 뜻). seaice.py는 이 재검토 범위 "
            "밖이라 재분류하지 않고 기록만 남긴다."
        ),
        citation="EKI8 티어2 재보정 사이클(2026-08-04 적용), AUDIT-LOG 2026-07-28 C",
        registry_section="§L-1(624행), 적용완료(2026-08-04)",
    ),
    "SIG_SB": M5DevRow(
        key="SIG_SB",
        value=0.004,
        tier="①확정",
        verdict=(
            "정합(복사이완시간 ~15일 역산이 앵커) — 이전 회색(단일밴드)시대 스킴의 "
            "무차원 스테판-볼츠만 계수. m6core bands4는 SI 단위 SIGMA_SB_PHYS(core.units, "
            "CODATA 2018)만 쓰고 이 무차원 계수 자체는 아키텍처상 존재하지 않는다 — "
            "미이식(kappa/tau_dry류와 동형 간극, 이름이 비슷한 SIGMA_SB_PHYS와 혼동 "
            "금지 — 서로 다른 물리량)."
        ),
        citation="실 대기 복사이완시간척도(~15일) 역산 앵커",
        registry_section="§L-1(625행), 대조완료(2026-08-05)",
    ),
    "SST_EQ": M5DevRow(
        key="SST_EQ",
        value=1.0,  # =300K, m5dev 무차원 스케일
        tier="①경계조건",
        verdict=(
            "대조완료(2026-08-05, Agent+감독관 확인) — APE/Neale&Hoskins(2000) CONTROL "
            "적도 27°C=300K와 정합. m6core는 SST를 이 형태(적도 앵커 스칼라)로 직접 "
            "프로그노스틱하지 않는 결합 해양-대기 구조라 대응 스칼라 상수가 없다 — "
            "미이식(구조적 부재, kappa류와 동형)."
        ),
        citation="APE/Neale & Hoskins(2000) CONTROL 표준 적도 SST",
        registry_section="§L-1(626행), 대조완료(2026-08-05)",
    ),
    "SST_DT": M5DevRow(
        key="SST_DT",
        value=0.13,  # 극 SST ~261K, 적도 대비 낙차 39K(무차원)
        tier="①경계조건(⚠️이탈 확정, 재검토 필요)",
        verdict=(
            "⚠️**이탈 확정(2026-08-05, REGISTRY.md 판정 그대로 이식)**: APE/Neale&Hoskins "
            "표준(적도 27°C·극 0°C, 낙차 27K) 대비 이 값은 낙차 39K로 더 크다(극값도 "
            "273K가 아니라 261K로 더 참음). REGISTRY.md 원문 판정: '①이지만 표준편차 — "
            "의도적 설계(눈덩이 근접 실험류)인지 확인 필요, 아니면 표준값 27K로 정정'. "
            "**이 판정을 그대로 옮긴다 — m6core Stage5 재검토가 이 이탈을 해소했다는 "
            "근거는 없음, 재검토 필요 상태 유지.** m6core는 SST_EQ와 마찬가지로 이 "
            "스칼라 형태의 대응 상수가 아키텍처상 없다(구조적 부재) — 미이식."
        ),
        citation="APE/Neale & Hoskins(2000) CONTROL 표준(낙차 27K) 대비 39K 이탈",
        registry_section="§L-1(627행), ⚠️이탈 확정·재검토 필요(2026-08-05)",
    ),
    "TAU_EXP": M5DevRow(
        key="TAU_EXP",
        value=2.0,
        tier="③자유변수(2026-08-05 재분류, 원 H-S 오귀속)",
        verdict=(
            "⚠️**오귀속 발견(2026-08-05)**: 'Held-Suarez(1994) 관행형' 인용이 부정확 — "
            "원논문 마찰식은 σ에 대해 선형(ramp, 지수=1)이지 σ²가 아니다. 코드 주석은 "
            "실은 수증기 완화시간 연직프로파일용 별개 상수를 H&S로 잘못 귀속시킨 것으로 "
            "보인다 — **재분류: ③자유변수로 격하**(원 문헌 없음 확정), 진짜 출처 "
            "미확인. **m6core 쪽 상태 일치 확인(이 세션 별도 우려사항)**: "
            "`radiation.column_rce.TAU_EXP_DEFAULT`/`dycore.coupled_step.TAU_EXP_DEFAULT` "
            "둘 다 이미 source=FREE로 태깅돼 있고, 두 모듈 독스트링 모두 '2026-08-05 "
            "감사에서 Frierson(2006) sigma^2 관행 인용이 오귀인으로 확인돼 제거됨'을 "
            "명시적으로 인용한다 — REGISTRY.md의 이 판정과 **m6core 코드의 판정이 "
            "동일한 근거로 이미 일치**해 있다(비동기화 없음, 회귀 아님)."
        ),
        citation="Held-Suarez(1994) 오귀속 정정 — 진짜 출처(수증기 완화프로파일 지수) 미확인",
        registry_section="§L-1(630행)/§L-3(662행), 신규편입(2026-08-05)",
    ),
    "epsilon_c": M5DevRow(
        key="epsilon_c",
        value=0.1325,
        tier="③자유변수",
        verdict=(
            "편의보정 적합값끼리 비교였음(HH-5), 대응 물리량 자체가 CLOUD-1 부재로 "
            "미정의. **`eps_c_high`와는 다른 상수**(구름 LW 방출율 tr_eff=tr_clear*"
            "(1-epsilon_c*cf), a_cloud/ICE_ALBEDO와 짝지어 개정2에서 0.10→0.12로 먼저 "
            "조정된 뒤 §L-3에서 0.1325로 최종 확정 — cpdf_maineki 4노브 "
            "a_cloud/rh_crit/eps_c_high/sw_scale와는 별도 이력). m6core "
            "`EPSILON_C_DEFAULT`(현재 0.8, 미재보정 구버전 기본값)가 이 물리량의 실제 "
            "코드 위치 — **이 매핑이 이 재검토 전에는 `eps_c_high` 아래에 잘못 걸려 "
            "있었다(아래 M6CORE_LINEAGE_MAP 주석 참고, 2026-08-06 수정)**."
        ),
        citation="구름 장파 방출률(LWCRE 노브) — CALIBRATION_PLAN 개정2 이후 재보정",
        registry_section="§L-3(657행), 2026-08-05 cpdf_maineki 확정",
    ),
    "C_H": M5DevRow(
        key="C_H",
        value=0.9,
        tier="③자유변수(무차원, 직접치환 금지)",
        verdict=(
            "벌크 교환계수 — 무차원계 값이라 실제 C_H~1.3e-3(SI)와 직접 비교 금지"
            "(발굴#23 C_E와 동형 함정), 그대로 ③. m6core `surface.land.C_H`=1.3e-3은 "
            "SI 단위계 값이라 이 무차원 0.9와 값 자체는 비교 대상이 아니다 — "
            "check_lineage()가 값불일치로 보고하는 것이 정상(C_E 항목과 동일 성격, "
            "결함 아님)."
        ),
        citation="C_E·C_H 벌크 교환계수(무차원계), 직접비교 금지(발굴#23)",
        registry_section="§L-3(660행)",
    ),
    "BETA_ICE": M5DevRow(
        key="BETA_ICE",
        value=0.10,
        tier="③자유변수",
        verdict=(
            "문헌탐색 완료(2026-08-05, Agent+감독관) — CICE 과학문서·Andreas류 극지 "
            "벌크플럭스 연구·이상화GCM '건조도계수 β' 개념은 확인되나, 해빙 특정 "
            "β=0.10 수치의 1차 문헌은 못 찾음(추측 금지 원칙에 따라 확정 보류). "
            "DESIGN_earthlike.md 원출처 부재와 일치 — ③ 유지."
        ),
        citation="DESIGN_earthlike.md Sec.1 표(1차 문헌 미확인)",
        registry_section="§L-3(661행), 문헌탐색 완료(2026-08-05)",
    ),
    "c_ml": M5DevRow(
        key="c_ml",
        value=25.0,  # m, 혼합층 등가깊이
        tier="①경계조건",
        verdict=(
            "✅**대조완료(2026-08-05, Agent+감독관 확인)**: 관측 혼합층 20~100m 범위 "
            "내(하단부), Frierson류 slab 관행과도 정합. 문헌 인용 확정, ①경계조건 유지"
            "(SST_EQ와 같은 행에서 함께 확정됨). ⚠️**m6core와의 값 불일치, 미해결로 "
            "이 세션이 남김(2026-08-06 Stage5 재검토)**: `surface.land."
            "OCEAN_MIXED_LAYER_DEPTH_M`은 **50.0m**·source=FREE(③자유변수)로 유도돼 "
            "있다 — 값이 2배이고 분류도 ①확정→③자유변수로 바뀌어 있다. land.py "
            "독스트링은 이를 'Frierson 2006 계열 1~50m 범위 중 계절실험용으로 50m "
            "채택'이라 정당화하지만, REGISTRY.md의 이 25m 확정(같은 Frierson 계열을 "
            "인용)을 전혀 언급하지 않는다 — Stage4가 겪은 '사본 간 비동기화' 사고와 "
            "같은 패턴일 위험. **판단**: land.py의 50m 채택이 REGISTRY.md 존재 자체를 "
            "모르고 내려진 결정처럼 보이나(반박 근거 부재), c_ml은 해양 열용량 "
            "C_ocean=RHO_WATER*CP_WATER*OCEAN_MIXED_LAYER_DEPTH_M에 직접 들어가 3D "
            "결합스텝의 계절진폭·열관성에 실질적 영향을 줄 수 있어 **뗏목 원칙에 따라 "
            "이 재검토에서 값을 바꾸지 않는다** — 다음 세션이 스모크런(계절순환 진폭 "
            "비교)으로 실측 재검증 후 25m 채택 여부를 결정할 것. `check_lineage('c_ml')`"
            "이 이 불일치를 값불일치 플래그로 기계적으로 계속 드러낸다(아래 회귀 "
            "테스트 참고) — land.py의 `ref=`에도 동일 근거를 명시해 동기화해 두었다."
        ),
        citation="Neale & Hoskins (2000) APE CONTROL; Frierson(2006) slab-ocean 관행",
        registry_section="§L-1(626행), 대조완료(2026-08-05)",
    ),
}


# ---------------------------------------------------------------------------
# m5dev 키 <-> m6core (module, name) 계보 매핑
# ---------------------------------------------------------------------------

#: 각 m5dev 키가 m6core 코드에서 재유도된 (module, name) 위치들. 빈 리스트는
#: "m5dev엔 있었지만 m6core엔 아직 이식되지 않았다"는 뜻(예: ICE_EDGE_CRIT —
#: Stage4가 Budyko식 위도임계값이 아니라 Semtner(1976) 열역학 두께모델을 택해서
#: 이 파라미터 자체가 아키텍처상 등장하지 않는다, 아래 unresolved_candidates 참고).
M6CORE_LINEAGE_MAP: Dict[str, List[Tuple[str, str]]] = {
    "kappa": [],  # bands.py는 kappa/tau_dry/kwv_win 스칼라 대신 BAND*_TAU_*_SCALE로 재설계됨(아래 주석)
    "tau_dry": [],
    "kwv_win": [],
    "sw_scale": [],  # m6core에 전역 SW 재스케일 노브 없음(sw_toa/알베도 직접 SI 사용)
    "a_cloud": [("m6core.clouds.coupling", "CLOUD_ALBEDO_DEFAULT")],
    "rh_crit": [
        ("m6core.clouds.closure", "RH_CRIT_DEFAULT"),
        # dycore.coupled_step.Stage3Config.rh_crit는 이 값을 기본값으로 참조하는
        # 런타임 필드일 뿐 별도 @const 태깅 대상이 아니므로 목록에 넣지 않는다.
    ],
    # ⚠️2026-08-06 Stage5 재검토 수정: 이 항목이 이전에는 EPSILON_C_DEFAULT(2곳)를
    # 가리키고 있었으나, EPSILON_C_DEFAULT는 독스트링이 명시하듯 실제로는 "epsilon_c"
    # (구름 LW 방출율)이지 eps_c_high(SW 구름보정 계수, cpdf_maineki 4노브 중 하나)가
    # 아니다 — 이름이 비슷한 별개 상수를 잘못 이은 매핑 결함. m6core에는 eps_c_high에
    # 해당하는 코드 위치가 없다(kappa/tau_dry류와 동형 아키텍처 간극) — 빈 리스트로
    # 정정하고, 진짜 EPSILON_C_DEFAULT 대응은 아래 "epsilon_c" 키로 옮겼다.
    "eps_c_high": [],
    "qflux_oht_pw": [("m6core.ocean_ice.oht", "OHT_PEAK_PW_DEFAULT")],
    "TAU_FRIC": [
        ("m6core.dycore.si_solver", "HS_TAU_FRIC_DAYS"),
        ("m6core.dycore.coupled_step", "BL_FRICTION_TAU_DAYS"),
    ],
    "ICE_EDGE_CRIT": [],  # 의도적 부재 — 아래 unresolved_candidates() 설명 참고
    "OCEAN_ALBEDO": [("m6core.clouds.coupling", "SURFACE_ALBEDO_OCEAN")],
    "C_E": [
        ("m6core.radiation.column_rce", "C_E"),
        ("m6core.surface.land", "C_E"),
    ],
    "ICE_ALBEDO": [("m6core.ocean_ice.seaice", "ICE_ALBEDO")],
    # -------------------------------------------------------------------
    # 2026-08-06 결함2 확장분
    # -------------------------------------------------------------------
    "RHO_ICE_SI": [("m6core.ocean_ice.seaice", "RHO_ICE_SI")],
    "CP_ICE_SI": [("m6core.ocean_ice.seaice", "CP_ICE_SI")],
    "K_ICE_SI": [("m6core.ocean_ice.seaice", "K_ICE_SI")],
    "LF_SI": [("m6core.ocean_ice.seaice", "LF_SI")],
    "RHO_WATER": [("m6core.surface.land", "RHO_WATER")],
    "CP_WATER": [("m6core.surface.land", "CP_WATER")],
    "T0_K": [("m6core.core.units", "T0")],  # 이름 다름(T0) — 값·역할로 대응(위 M5DevRow 주석)
    "T_ROT_DAY_SI": [("m6core.surface.diurnal", "T_DAY_S")],  # 이름 다름, 추정 매핑
    "kco2_band": [],  # bands4 CO2 floor 스칼라 자체가 아키텍처상 부재
    "H_ICE_MAX": [("m6core.ocean_ice.seaice", "H_ICE_MAX")],
    "SIG_SB": [],  # 회색시대 무차원 SB계수 — bands4엔 대응 스칼라 없음(SIGMA_SB_PHYS와 혼동 금지)
    "SST_EQ": [],  # m6core는 SST를 이 형태 스칼라로 프로그노스틱하지 않음(구조적 부재)
    "SST_DT": [],  # 상동
    "TAU_EXP": [
        ("m6core.radiation.column_rce", "TAU_EXP_DEFAULT"),
        ("m6core.dycore.coupled_step", "TAU_EXP_DEFAULT"),
    ],
    "epsilon_c": [
        ("m6core.radiation.column_rce", "EPSILON_C_DEFAULT"),
        ("m6core.dycore.coupled_step", "EPSILON_C_DEFAULT"),
    ],
    "C_H": [("m6core.surface.land", "C_H")],
    "BETA_ICE": [("m6core.ocean_ice.seaice", "BETA_ICE")],
    "c_ml": [("m6core.surface.land", "OCEAN_MIXED_LAYER_DEPTH_M")],
}


# ---------------------------------------------------------------------------
# 계보 대조 판정
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LineageVerdict:
    key: str
    m5dev: M5DevRow
    m6core_refs: List[Optional[ConstMeta]]
    all_found: bool
    value_matches: List[Optional[bool]]  # None = 값 비교 불가(m6core에 없음)
    flags: List[str] = field(default_factory=list)


def _get_meta(module: str, name: Optional[str]) -> Optional[ConstMeta]:
    if name is None:
        return None
    return _tags.get_meta(module, name)


def check_lineage(key: str, *, rel_tol: float = 0.02) -> LineageVerdict:
    """m5dev 키 하나를 m6core 태깅 레지스트리와 대조한다.

    §완료판정기준 3("REGISTRY.md 승계 무결성")의 실제 판정 로직 — TAU_FRIC/
    ICE_EDGE_CRIT/qflux_oht_pw 등이 재유도 후에도 동일 근거로 재확인되는지를
    코드로 확인한다.
    """
    m5 = M5DEV_SEED[key]
    refs = M6CORE_LINEAGE_MAP.get(key, [])
    metas = [_get_meta(mod, name) for mod, name in refs]
    all_found = len(refs) > 0 and all(m is not None for m in metas)

    value_matches: List[Optional[bool]] = []
    flags: List[str] = []
    if not refs:
        flags.append("m6core_미이식(계보 없음)")
    for (mod, name), meta in zip(refs, metas):
        if meta is None:
            value_matches.append(None)
            flags.append(f"미발견: {mod}.{name}")
            continue
        try:
            denom = max(abs(m5.value), 1e-12)
            matches = abs(float(meta.value) - m5.value) / denom <= rel_tol
        except (TypeError, ValueError):
            matches = None
        value_matches.append(matches)
        if matches is False:
            flags.append(
                f"값불일치: {mod}.{name}={meta.value!r} vs m5dev {key}={m5.value!r}"
            )

    return LineageVerdict(
        key=key,
        m5dev=m5,
        m6core_refs=metas,
        all_found=all_found,
        value_matches=value_matches,
        flags=flags,
    )


def verify_all_lineage() -> Dict[str, LineageVerdict]:
    """`M5DEV_SEED`의 모든 키에 대해 `check_lineage`를 실행한 스냅샷."""
    return {key: check_lineage(key) for key in M5DEV_SEED}


# ---------------------------------------------------------------------------
# 교차모듈 감사: 같은 이름의 상수가 모듈마다 다르게 분류되지 않았는지
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CrossModuleConflict:
    name: str
    metas: List[ConstMeta]
    reason: str


def find_cross_module_conflicts() -> List[CrossModuleConflict]:
    """`core.tags._REGISTRY`를 전수 스캔해 동일 상수명이 서로 다른 모듈에서
    다른 source/status로 태깅된 사례를 찾는다.

    이 세션 Stage1 독립감사에서 실제로 발견된 결함(C_E가 `radiation/column_rce.py`
    에서는 source=LIT/status=CANDIDATE, `surface/land.py`에서는 source=OBS로
    이중분류돼 있던 것, 감독이 column_rce.py 쪽만 수정)과 **완전히 동형인 패턴**을
    일반화해 코드로 감지한다 — 특정 상수 이름을 하드코딩하지 않고 레지스트리
    전체를 스캔하므로, 앞으로 추가되는 상수에서 같은 결함이 재발해도 잡힌다.
    """
    by_name: Dict[str, List[ConstMeta]] = {}
    for (_mod, _name), meta in _tags._REGISTRY.items():
        by_name.setdefault(meta.name, []).append(meta)

    conflicts: List[CrossModuleConflict] = []
    for name, metas in by_name.items():
        if len(metas) < 2:
            continue
        sources = {m.source for m in metas}
        statuses = {m.status for m in metas}
        if len(sources) > 1:
            conflicts.append(
                CrossModuleConflict(
                    name=name,
                    metas=metas,
                    reason=(
                        f"동일 이름 '{name}'이 모듈마다 다른 source로 태깅됨: "
                        f"{sorted(s.value for s in sources)}"
                    ),
                )
            )
        elif len(statuses) > 1:
            conflicts.append(
                CrossModuleConflict(
                    name=name,
                    metas=metas,
                    reason=(
                        f"동일 이름 '{name}'이 모듈마다 다른 status로 태깅됨: "
                        f"{sorted(s.value if s else 'None' for s in statuses)}"
                    ),
                )
            )
    return conflicts


# ---------------------------------------------------------------------------
# §0 CANDIDATE 종결 여부 조회 (§완료판정기준 4)
# ---------------------------------------------------------------------------


def list_by_status(status: ConstStatus) -> List[ConstMeta]:
    """LIT 소스 상수 중 특정 status(CANDIDATE/ADOPTED/REJECTED)인 것 전부."""
    return sorted(
        (m for m in _tags._REGISTRY.values() if m.source is ConstSource.LIT and m.status is status),
        key=lambda m: (m.module, m.name),
    )


def unresolved_candidates() -> List[ConstMeta]:
    """status=CANDIDATE로 남아 ADOPTED/REJECTED 종결이 안 된 LIT 상수 전부.

    §완료판정기준 4 "§0 표의 모든 CANDIDATE가 ADOPTED 또는 명시적 REJECTED+재분류로
    종결"의 실제 판정 함수. 반환이 비어있어야 기준 4가 통과한다.

    ⚠️**임포트 순서 의존 결함(2026-08-06 Stage5 재검토, 실측 확인)**: 이 함수는
    `core.tags._REGISTRY`(전역, 프로세스 생존 기간 누적)만 읽는다 — `@const(...)`
    데코레이터는 그 모듈이 실제로 **임포트된 시점**에만 실행되므로, 호출 직전까지
    무엇이 임포트됐는지에 따라 반환 개수가 달라진다. 실측: `scripts/stage5_benchmark.py`
    가 실제로 밟는 임포트 경로(`core.smoke_gate`/`dycore.coupled_step`/`gates.benchmark`만
    — `dycore.coupled_step`이 8개 물리모듈을 전이임포트하지만 `radiation.column_rce`는
    임포트하지 않는다)로만 이 함수를 부르면 12개가 나오고, `radiation.column_rce`를
    추가로 임포트하면 13개로 늘어난다(새로 나타나는 항목: `radiation.column_rce.C_E`).
    즉 **완료판정을 이 함수 단독 호출로 내리면 코드베이스 전체에 CANDIDATE가 남아있어도
    적게 보고될 수 있다** — 호출자가 우연히 일부만 임포트한 상태에 결과가 좌우되는
    구조적 결함. §완료판정기준 4의 실제 판정에는 이 함수를 직접 쓰지 말고 아래
    `unresolved_candidates_full_scan()`(m6core 전체 서브모듈을 먼저 강제 임포트한 뒤
    이 함수를 호출하는 안전판)을 쓴다. 이 함수 자체는 "이미 임포트된 것만 본다"는
    저수준 동작을 그대로 유지한다(기존 호출자 호환성 — 의미를 바꾸지 않는다).
    """
    return list_by_status(ConstStatus.CANDIDATE)


# ---------------------------------------------------------------------------
# §0-보강: 임포트 순서 의존성을 구조적으로 없애는 전체스캔 안전판
# (2026-08-06 Stage5 재검토 결함1 수정 — 위 unresolved_candidates() docstring 참고)
# ---------------------------------------------------------------------------


def all_m6core_submodules() -> List[str]:
    """m6core 패키지 트리 전체를 재귀 스캔해 임포트 가능한 서브모듈의 dotted-path
    목록을 반환한다("m6core의 알려진 전체 서브모듈 목록").

    하드코딩 목록 대신 `pkgutil.walk_packages`로 `m6core.__path__`를 실제로 스캔한다 —
    새 물리모듈이 추가돼도 이 목록이 저절로 따라가므로, 하드코딩 목록이 누락되는
    (=이 결함과 동형의) 사고를 원천적으로 피한다. `tests/`·`scripts/`는 `__init__.py`가
    없어(의도적으로 패키지가 아님) 이 스캔에 애초에 잡히지 않는다 — 진단 스크립트·테스트는
    상수 태깅 대상이 아니므로 빠져도 무방하다(실측: 2026-08-06 기준 m6core 물리 서브패키지
    아래 `.py` 모듈 23개, 이 중 `@const(...)`를 실제로 쓰는 모듈은 14개 — 나머지 9개는
    임포트해도 레지스트리에 아무것도 추가하지 않는다).
    """
    import m6core  # 지연 임포트 — registry.py는 m6core 패키지 내부라 순환참조 회피

    names = [
        name
        for _finder, name, is_pkg in pkgutil.walk_packages(m6core.__path__, prefix="m6core.")
        if not is_pkg
    ]
    return sorted(names)


def import_all_m6core_submodules() -> List[str]:
    """`all_m6core_submodules()`가 찾은 전체 서브모듈을 강제 임포트해
    `core.tags._REGISTRY`를 완전히 채운다.

    호출자가 우연히 일부만 임포트한 상태에서 `unresolved_candidates()`가 불완전한
    결과를 반환하는 것을 구조적으로 막는 핵심 장치 — 이 함수를 부른 뒤에는 어떤
    호출 경로로 여기 도달했는지와 무관하게 레지스트리가 동일한 최종 상태다(멱등,
    이미 임포트된 모듈은 `importlib.import_module`이 캐시를 재사용한다).
    """
    imported: List[str] = []
    for name in all_m6core_submodules():
        importlib.import_module(name)
        imported.append(name)
    return imported


def unresolved_candidates_full_scan() -> List[ConstMeta]:
    """`unresolved_candidates()`의 완료판정용 안전판 — m6core 전체 서브모듈을 먼저
    강제 임포트한 뒤 호출하므로 결과가 호출자의 기존 임포트 상태에 좌우되지 않는다.

    §완료판정기준 4("§0 표의 모든 CANDIDATE가 ADOPTED 또는 명시적 REJECTED+재분류로
    종결")의 판정에는 `unresolved_candidates()`가 아니라 **이 함수**를 쓴다.
    """
    import_all_m6core_submodules()
    return unresolved_candidates()
