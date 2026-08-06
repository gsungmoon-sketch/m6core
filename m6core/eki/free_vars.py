"""eki/free_vars.py — ③FREE만 노출하는 EKI 대상 레지스트리.

계획서(모듈 아키텍처): "eki/free_vars.py — ③FREE만 노출하는 EKI 대상 레지스트리."
§핵심설계결정 3: "③FREE — 자유변수(EKI 튜닝 대상). 문헌 대조 자체가 성립하지
않는 설계/적합 파라미터."

`core/tags.py`의 `_REGISTRY`를 순회해 `source=ConstSource.FREE`인 항목만 필터링한다
— LIT(문헌후보, 스모크검증 대상)와 OBS(관측앵커, 검증불필요)는 EKI가 건드릴 대상이
아니므로 여기 노출되지 않는다. 이 배타성 자체가 "발굴#24 3분류 규율"(m5dev
REGISTRY.md §K/§L: ①입력상수는 EKI 금지, ②관측목표는 fit 금지, ③자유변수만 EKI의
정당한 노브)을 코드 레벨에서 강제하는 지점이다 — m5dev는 이 규율을 감사문서로만
지켰지만("발굴#24 3분류 전수 적용"), m6core는 `ConstSource` 열거형 자체가 이 배타를
구조적으로 강제한다(①/②를 이 레지스트리에 넣을 방법이 없다).
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Dict, List

from ..core import tags as _tags
from ..core.tags import ConstMeta, ConstSource

__all__ = [
    "FreeVarSpec",
    "free_vars",
    "free_var_names",
    "free_vars_by_module",
    "as_eki_vector",
    "duplicate_free_var_names",
    "NUMERIC_STABILITY_EXCLUDE",
]


# ---------------------------------------------------------------------------
# 수치안정성 파라미터 제외목록 (Stage5 재검토 결함 수정, 2026-08-06)
# ---------------------------------------------------------------------------
#
# `source=ConstSource.FREE`는 "문헌 대조가 성립하지 않는 설계/적합 파라미터"를
# 뜻하지만(`core/tags.py` §ConstSource 문서), 이 정의는 "관측에 맞춰 캘리브레이션할
# 물리 노브"(RH_CRIT_DEFAULT, CLOUD_ALBEDO_DEFAULT 등)와 "적분 자체의 수치안정성만
# 으로 결정되는 솔버 설정값"(적분 타임스텝, CFL 안전계수, 하이퍼확산 시간척도,
# Robert-Asselin 필터계수, 스텝당 변화량 클램프)을 형식상 구분하지 못한다.
#
# EKI 앙상블이 후자를 초기분포 중심값 삼아 흔들면:
#   - dt/CFL 자체가 적분을 발산시킬 수 있고(물리와 무관한 실패),
#   - 필터/클램프 완화가 관측적합도를 "물리적으로" 개선한 것처럼 보이는 가짜
#     신호를 만들 수 있다(수치안정화 노브를 물리 캘리브레이션 노브로 오인).
#
# 근본 해결책(`ConstSource`에 별도 값 추가)은 이 상수들이 `dycore/coupled_step.py`,
# `dycore/si_solver.py`, `surface/land.py`, `ocean_ice/seaice.py`,
# `radiation/column_rce.py`, `moist/transport.py` 6개 파일에 흩어져 있고, 그 중
# `dycore/coupled_step.py`/`surface/land.py`는 이 세션에서 다른 에이전트가 동시편집
# 중이라 건드리면 충돌 위험이 있어 보류했다 — 대신 이 모듈(`free_vars.py`)에서
# 노출 시점에 걸러내는 쪽을 택한다(태그 자체는 FREE로 두되, EKI 벡터화 대상에서만
# 제외). `core/tags.py`는 API를 건드리지 않았다.
#
# (module, name) 완전일치로만 제외한다 — 이름 부분일치/패턴매칭은 오탐 위험이 있어
# 쓰지 않는다(예: "TAU_EXP_DEFAULT"는 이름에 tau가 들어가지만 물리 캘리브레이션
# 노브이므로 제외 대상이 아니다).
NUMERIC_STABILITY_EXCLUDE: frozenset = frozenset(
    {
        # 적분 타임스텝/CFL/필터 — dycore/si_solver.py
        ("m6core.dycore.si_solver", "DT_DEFAULT_S"),
        ("m6core.dycore.si_solver", "CFL_SAFETY_DEFAULT"),
        ("m6core.dycore.si_solver", "TAU_DIFF_DEFAULT_S"),
        ("m6core.dycore.si_solver", "RA_FILTER_DEFAULT"),
        # 트레이서 하이퍼확산 시간척도 — si_solver.py TAU_DIFF_DEFAULT_S와 동일
        # 성격(모듈 docstring이 명시적으로 "같은 관행범위" 사본이라고 밝힘)
        ("m6core.moist.transport", "TRACER_TAU_DIFF_DEFAULT_S"),
        # 스텝당 최대 온도변화 클램프류 — explicit Euler 안정화 노브, 각 모듈이
        # 정의 자체에서 "물리상수가 아니라 순수 수치안정화 노브"라고 명시
        ("m6core.radiation.column_rce", "MAX_DT_PER_STEP_K"),
        ("m6core.surface.land", "MAX_DT_PER_STEP_K_SURFACE"),
        ("m6core.dycore.coupled_step", "MAX_DT_PER_STEP_K_3D"),
        ("m6core.ocean_ice.seaice", "MAX_DT_PER_STEP_K_ICE"),
    }
)


@dataclass(frozen=True)
class FreeVarSpec:
    """EKI가 다룰 자유변수 하나 — 이름/모듈/현재값/근거문구."""

    module: str
    name: str
    value: float
    ref: str

    @property
    def qualified_name(self) -> str:
        return f"{self.module}.{self.name}"


def free_vars() -> List[FreeVarSpec]:
    """`core.tags`에 태깅된 상수 전체를 스캔해 `source=FREE`인 것만 추출한다.

    호출 시점의 `_REGISTRY` 스냅샷을 매번 새로 읽는다(모듈이 계속 임포트되며
    누적되는 전역 레지스트리이므로, 이 함수를 호출하기 전에 EKI 대상 모듈들이
    전부 임포트돼 있어야 완전한 목록이 나온다 — `core/tags.py`의 "자기 모듈이
    자기 자신을 검증"하는 임포트시점 강제와 같은 이유로, 이 함수 자체는 임포트를
    강제하지 않는다: 어떤 서브시스템의 자유변수까지 EKI 대상에 포함할지는 호출자
    책임 범위이지 이 레지스트리가 임의로 결정할 일이 아니다).
    """
    out: List[FreeVarSpec] = []
    for (module, name), meta in sorted(_tags._REGISTRY.items()):
        meta: ConstMeta
        if meta.source is not ConstSource.FREE:
            continue
        if (module, name) in NUMERIC_STABILITY_EXCLUDE:
            # 수치안정성 솔버 설정값 — source=FREE 태그는 유지하되(다른 감사도구가
            # ConstSource 3분류 자체를 신뢰하므로 태그를 바꾸지 않는다) EKI 벡터화
            # 대상에서는 배제한다. 근거는 모듈 docstring의 NUMERIC_STABILITY_EXCLUDE
            # 참고.
            continue
        try:
            value = float(meta.value)
        except (TypeError, ValueError):
            # BAND_FRACS처럼 튜플/비-스칼라 FREE 상수는 EKI 스칼라 벡터화 대상이
            # 아니므로 이름 목록에는 남기되(free_var_names) 스칼라 값 추출은
            # 건너뛴다(as_eki_vector에서 자동 제외).
            value = float("nan")
        out.append(FreeVarSpec(module=module, name=name, value=value, ref=meta.ref))
    return out


def free_var_names() -> List[str]:
    return [f"{fv.module}.{fv.name}" for fv in free_vars()]


def free_vars_by_module() -> Dict[str, List[FreeVarSpec]]:
    grouped: Dict[str, List[FreeVarSpec]] = {}
    for fv in free_vars():
        grouped.setdefault(fv.module, []).append(fv)
    return grouped


def duplicate_free_var_names() -> Dict[str, List[str]]:
    """같은 이름(모듈 접두어 제외)의 FREE 상수가 둘 이상의 모듈에서 노출되는 경우를 찾는다.

    Stage4의 "C_E 이중분류" 사고(같은 물리량이 두 모듈에 독립 사본으로 태깅돼
    비동기화됨)의 EKI판을 잡기 위한 것 — `EPSILON_C_DEFAULT`/`TAU_EXP_DEFAULT`가
    `radiation/column_rce.py`와 `dycore/coupled_step.py` 양쪽에 각각 독립
    `@const(source=FREE, ...)`로 태깅돼 있어, EKI가 이걸 서로 다른 두 자유변수로
    보고 따로 흔들면 같은 물리량의 두 사본이 갈라질 수 있다.

    `gates/registry.py::find_cross_module_conflicts`는 동일 이름이 서로 *다른*
    source/status로 태깅된 경우만 잡는다 — 이 두 상수처럼 양쪽 다 source=FREE로
    "일치"하는 중복은 그 검사를 통과해버리므로 걸리지 않는다. 이 함수가 그 사각을
    메운다(단, `gates/registry.py`는 이 세션에서 다른 에이전트가 동시편집 중이라
    직접 수정하지 않고 이 모듈에 자체 로직으로 둔다).

    반환: {bare_name: [qualified_name, ...]} — 중복이 없으면 빈 dict.
    """
    by_bare: Dict[str, List[str]] = {}
    for fv in free_vars():
        by_bare.setdefault(fv.name, []).append(fv.qualified_name)
    return {name: qs for name, qs in by_bare.items() if len(qs) > 1}


def _warn_on_duplicates() -> None:
    dupes = duplicate_free_var_names()
    for name, qualified in dupes.items():
        warnings.warn(
            f"EKI free var '{name}'이(가) 서로 다른 모듈에 중복 태깅됨: "
            f"{qualified} — 같은 물리량의 비동기화된 사본일 위험(Stage4 C_E 이중분류 "
            "사고와 동형 패턴). as_eki_vector()는 두 사본을 각각 별개 자유변수로 "
            "노출한다 — 의도한 것이 맞는지 확인할 것.",
            stacklevel=3,
        )


def as_eki_vector() -> Dict[str, float]:
    """스칼라로 환산 가능한 FREE 상수만 {qualified_name: value} 딕셔너리로.

    EKI 앙상블 초기화(사전분포 중심값)에 바로 쓸 수 있는 형태 — 비-스칼라
    FREE 상수(예: `radiation.bands.BAND_FRACS`)는 NaN 값으로 걸러 자동 제외한다.
    키는 `module.name` fully-qualified 형태이므로, 같은 이름이 여러 모듈에
    중복 노출되는 경우(`duplicate_free_var_names()` 참고)도 값이 서로 덮어쓰지
    않고 별개 항목으로 남는다 — 다만 그 자체가 잠재 결함 신호이므로 호출 시
    경고를 낸다.
    """
    _warn_on_duplicates()
    return {
        fv.qualified_name: fv.value
        for fv in free_vars()
        if fv.value == fv.value  # NaN 제외(자기자신과 다른 유일한 float)
    }
