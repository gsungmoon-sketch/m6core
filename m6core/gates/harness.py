"""gates/harness.py — 민감도시험(허용오차 반/배 판정 불변성) 표준 러너.

계획서(모듈 아키텍처): "gates/harness.py — 민감도시험(허용오차 반/배 판정 불변성)
표준 러너." 위험표: "무근거 게이트 재도입 | `gates/harness.py`가 유도근거 없는
게이트 도입 자체를 거부."

## 두 가지 책임

1. **도입 차단(`register_gate`)**: `ref`(유도근거) 없이는 게이트를 레지스트리에
   등록할 수 없다 — `core/tags.py::const()`가 상수 도입에 거는 강제와 정확히
   같은 패턴을 게이트/문턱값에도 적용한다.
2. **민감도시험(`run_sensitivity_test`)**: 등록된 게이트의 문턱값을 반/배(기본
   factor=2.0)로 흔들어도 판정(P19 gate1~6류의 pass/fail 논리)이 뒤집히지
   않는지 확인한다 — **뒤집히면 안 된다는 뜻이 아니라, 뒤집힌다면 그 게이트가
   "판정 결과가 문턱값의 정밀한 소수점 자리에 민감하게 의존하는 임의값"이라는
   신호**임을 드러낸다(`wiki/constants/GATES.md`의 "B-임의" 판정과 같은 질문을
   코드로 재현).

## `wiki/constants/GATES.md`가 이 러너의 실제 반례 목록인 이유

이 세션 초반에 만든 GATES.md는 `scratch_p19_run.py`/`stabguard.py`/`sphere/*.py`
전수조사로 23개 개별 문턱을 A(관측앵커 있음)/B-근거있음(안전장치이나 근거문서화됨)/
B-임의(근거문장 전수 그렙으로도 미발견) 3분류했다 — **B-임의 10개**
(`PE_TH`/`DSTORE_TH`/`SLOPE_TH`/`CSAT_LIMIT`/`SNOWBALL_K`/`_SUPERSAT_WARN`·
`_SUPERSAT_ABORT`/`a_max`/`BUDGET_T_K`/`PERSIST_DAYS`/`V_GUST`)는 전부 **`ref`
필드가 애초에 존재하지 않았던 채로 도입된 게이트들**이다. `register_gate`가
이 세션 이전부터 존재했다면 이 10개는 도입 시점에 `GateRegistrationError`로
막혔을 것이라는 게 이 모듈의 핵심 주장이고, `test_gates_harness.py`가 그 10개
이름 그대로(빈 ref로) 등록을 시도해 실제로 막히는지 증명한다.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, List, Optional

__all__ = [
    "Direction",
    "GateDefinition",
    "GateRegistrationError",
    "register_gate",
    "GATE_REGISTRY",
    "SensitivityResult",
    "run_sensitivity_test",
    "KNOWN_ARBITRARY_GATES",
    "_MIN_REF_LENGTH",
    "_looks_like_meaningless_ref",
]


class Direction(Enum):
    """게이트 판정 방향 — "값이 문턱보다 [방향]이면 통과"."""

    LESS_THAN = "lt"  # value < threshold 이면 통과 (예: |P/E-1| < 0.05)
    GREATER_THAN = "gt"  # value > threshold 이면 통과
    ABS_LESS_THAN = "abs_lt"  # |value| < threshold 이면 통과


class GateRegistrationError(ValueError):
    """`ref`(유도근거) 없이 게이트를 등록하려 할 때 던져지는 예외.

    `core/tags.py::ConstTagError`/`UntaggedConstantError`와 동일한 설계철학 —
    "완벽한 정적강제보다 실용적으로 빠뜨리기 어렵게"를 게이트 도입 시점에도
    적용한다.
    """


@dataclass(frozen=True)
class GateDefinition:
    name: str
    threshold: float
    ref: str
    direction: Direction = Direction.ABS_LESS_THAN
    unit: str = ""


#: 등록된 게이트 전역 레지스트리 — `core/tags.py::_REGISTRY`와 동일한 "모듈이
#: 자기 자신을 임포트 시점에 등록" 패턴을 게이트에도 적용할 수 있게 노출.
GATE_REGISTRY: Dict[str, GateDefinition] = {}


#: 2026-08-06 Stage5 재검토 발견 보완: 정확 6문자열(`placeholder_markers`) 일치
#: 검사만으로는 "asdfasdf"/"충분함"/"검토완료"/"ㅁㄴㅇㄹ"/"." 같은 무의미 문자열이
#: 전부 통과했다(6개 정확 문구를 실수로 치는 확률보다 "대충 아무 말"을 적을 확률이
#: 훨씬 높음). `m6core/core/tags.py` 태깅 상수 + 이 파일 `KNOWN_ARBITRARY_GATES`
#: 반례가 인용하는 실제 문헌 100개 `ref=` 문자열 전수(ast로 추출, 2026-08-06)를
#: 실측한 결과 최단 문자열이 18자("순수얼음/눈 융점 표준값(0°C)")였고 전부 공백을
#: 포함한 다중 토큰(단일 단어짜리 ref는 0개)이었다. 반면 "이유는 나중에 적을
#: 예정"(13자, 공백 있음)처럼 그럴듯해 보이는 무의미 placeholder는 13자로 실측
#: 최단값(18자)에 못 미친다 — 14자를 문턱으로 잡으면 실제 근거는 전부 통과시키고
#: "asdfasdf"류 무의미 채우기는 걸러낼 수 있는 여유(14~18자 구간)가 확보된다.
_MIN_REF_LENGTH = 14


def _looks_like_meaningless_ref(ref: str) -> bool:
    """길이+공백 이중 휴리스틱 — "완벽한 자연어 이해로 100% 차단"이 목표가 아니라
    "의미없는 짧은/단일토큰 문자열을 실용적으로 걸러내면서 진짜 유도근거 문장은
    오탐으로 막지 않는" 균형점이다(모듈 docstring의 설계철학과 동일선상).

    두 조건 중 하나라도 걸리면 거부:
    1. 공백 제거 후 길이가 `_MIN_REF_LENGTH` 미만 — 실측(코드베이스 전체 진짜
       ref= 100개) 최단값 18자보다 확실히 짧게 잡은 하한.
    2. 공백(스페이스/탭)이 전혀 없는 단일 토큰 — 실측 100개 전부 공백을 포함한
       여러 단어짜리 문장이었다("asdfasdf"/"ㅁㄴㅇㄹ" 같은 단일 토큰은 아무리
       길어도 문장이 아니라서 유도근거일 수 없다는 신호).

    한계(의도적으로 수용하는 한계): "가나다라마바사 아자차카타파하"처럼 공백 있고
    14자 이상인 완전 무의미 문자열은 여전히 통과한다 — 이건 적대적 회피 시나리오
    까지 막으려는 게 아니라, 무근거 게이트가 "귀찮아서 대충 채운" 흔한 실수를
    막는 실용적 필터이기 때문이다(모듈 상단 철학 참조).
    """
    stripped = ref.strip()
    if len(stripped) < _MIN_REF_LENGTH:
        return True
    if " " not in stripped and "\t" not in stripped:
        return True
    return False


def register_gate(
    name: str,
    threshold: float,
    ref: str,
    *,
    direction: Direction = Direction.ABS_LESS_THAN,
    unit: str = "",
) -> GateDefinition:
    """게이트/문턱값을 레지스트리에 등록한다 — `ref`가 비어있으면 즉시 거부.

    이것이 계획서 위험표가 요구한 "유도근거 없는 게이트 도입 자체를 거부"의
    실제 동작이다. `ref`는 단순히 "존재"만으로 통과되지 않는다 — 공백/only-
    whitespace 문자열, 그리고 "TBD"/"미정"/"근거없음" 같은 자기고백형 placeholder
    문구도 명시적으로 거부한다(GATES.md의 BUDGET_T_K처럼 "자기신고형"으로 근거
    없음을 스스로 밝힌 게이트조차, ref 필드에 진짜 유도문장 없이는 통과 못 함).
    """
    if not isinstance(name, str) or not name.strip():
        raise GateRegistrationError("게이트 이름이 비어있음")
    if not isinstance(ref, str) or not ref.strip():
        raise GateRegistrationError(
            f"게이트 '{name}' 등록 거부: ref(유도근거) 없이는 게이트를 도입할 수 "
            f"없다(계획서 위험표 '무근거 게이트 재도입' 완화책). threshold={threshold!r}"
        )
    placeholder_markers = ("tbd", "미정", "근거없음", "unknown", "n/a", "todo")
    ref_norm = ref.strip().lower()
    if ref_norm in placeholder_markers:
        raise GateRegistrationError(
            f"게이트 '{name}' 등록 거부: ref='{ref}'는 근거 placeholder 문구로 "
            f"판정됨 — 진짜 유도근거(문헌/코드유도/실측대조)를 적어야 한다"
        )
    if _looks_like_meaningless_ref(ref):
        raise GateRegistrationError(
            f"게이트 '{name}' 등록 거부: ref='{ref}'는 무의미한 채우기 문구로 "
            f"판정됨(길이 {_MIN_REF_LENGTH}자 미만이거나 공백 없는 단일 토큰) — "
            f"'{ref}' 같은 6개 정확문자열 회피만으로는 통과하지 않는다. 진짜 "
            f"유도근거(문헌명+연도, 파일경로/모듈, 구체적 수치대조 등을 포함하는 "
            f"문장)를 적어야 한다"
        )
    if not isinstance(threshold, (int, float)):
        raise GateRegistrationError(f"게이트 '{name}' threshold는 숫자여야 함: {threshold!r}")

    gate = GateDefinition(name=name, threshold=float(threshold), ref=ref, direction=direction, unit=unit)
    GATE_REGISTRY[name] = gate
    return gate


# ---------------------------------------------------------------------------
# 민감도시험: 허용오차 반/배 판정 불변성
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SensitivityResult:
    gate_name: str
    factor: float
    base_threshold: float
    half_threshold: float
    double_threshold: float
    base_verdict: bool
    half_verdict: bool
    double_verdict: bool
    invariant: bool
    detail: str


def _judge(direction: Direction, value: float, threshold: float) -> bool:
    if direction is Direction.LESS_THAN:
        return value < threshold
    if direction is Direction.GREATER_THAN:
        return value > threshold
    return abs(value) < threshold


def run_sensitivity_test(
    gate: GateDefinition, value: float, *, factor: float = 2.0
) -> SensitivityResult:
    """게이트 문턱값을 `1/factor`, `factor`로 흔들어 판정이 불변인지 확인한다.

    "판정 불변성"은 값이 문턱에서 충분히 멀리 떨어져 있어(=여유가 커서) 문턱값
    자체의 정밀한 크기가 통과/실패를 가르지 않는다는 뜻이다. 반대로 반/배 스윕
    에서 판정이 뒤집히면, 그 게이트의 pass/fail이 "물리적으로 건강한 상태와
    병리적 상태를 가르는 넓은 여유"가 아니라 "문턱값의 정확한 숫자"에 의존하고
    있다는 뜻 — 이는 GATES.md의 B-임의 판정 기준("숫자 자체의 근거문장 없음")과
    독립적이지만 상호보완적인 신호다(근거가 있어도 여유가 없으면 위험하고, 근거가
    없어도 여유가 크면 실용적으로 덜 위험하다 — 둘 다 체크해야 한다는 것이 이
    러너의 설계 취지).

    주의(2026-08-06, Stage5 독립감사에서 발견): `half_threshold`/`double_threshold`는
    단순히 `threshold/factor`/`threshold*factor`(0을 향해/0에서 멀어지는 방향으로
    크기 스케일)일 뿐이며, threshold가 음수이고 `direction`이 GREATER_THAN/
    LESS_THAN이면 "half=완화/double=강화"라는 이름의 직관이 뒤집힌다(예:
    threshold=-10, GREATER_THAN일 때 half_th=-5는 실제로는 더 엄격한 문턱이고
    double_th=-20이 더 느슨한 문턱). 단, `invariant` 판정(base/half/double 세
    검증값이 전부 같은지) 자체는 half/double 중 어느 쪽이 "완화"인지와 무관하게
    순서독립적으로 옳다 — 두 스케일 방향 모두를 테스트해서 "어느 쪽으로든 뒤집히면
    invariant=False"이기 때문이다. 즉 결함은 필드명이 암시하는 방향성 해석에만
    있고, invariant 결론 자체는 부호와 무관하게 정확하다. 음수 threshold 게이트를
    새로 등록할 때는 이 점을 반드시 인지할 것(가능하면 half/double 각각의 verdict를
    직접 확인하고, 이름의 "완화/강화" 함의로 해석하지 말 것).
    """
    if factor <= 1.0:
        raise ValueError("factor는 1.0보다 커야 함(반/배 스윕이 의미 있으려면)")

    half_th = gate.threshold / factor
    double_th = gate.threshold * factor

    base_v = _judge(gate.direction, value, gate.threshold)
    half_v = _judge(gate.direction, value, half_th)
    double_v = _judge(gate.direction, value, double_th)

    invariant = (base_v == half_v == double_v)
    detail = (
        f"gate={gate.name} value={value!r} base_th={gate.threshold!r}(v={base_v}) "
        f"half_th={half_th!r}(v={half_v}) double_th={double_th!r}(v={double_v}) "
        f"-> {'불변' if invariant else '뒤집힘(임의문턱 의심)'}"
    )
    return SensitivityResult(
        gate_name=gate.name,
        factor=factor,
        base_threshold=gate.threshold,
        half_threshold=half_th,
        double_threshold=double_th,
        base_verdict=base_v,
        half_verdict=half_v,
        double_verdict=double_v,
        invariant=invariant,
        detail=detail,
    )


def run_sensitivity_suite(
    gate: GateDefinition, values: List[float], *, factor: float = 2.0
) -> List[SensitivityResult]:
    """여러 실측값(예: 여러 EKI 멤버, 여러 스모크런)에 대해 일괄 민감도시험."""
    return [run_sensitivity_test(gate, v, factor=factor) for v in values]


# ---------------------------------------------------------------------------
# wiki/constants/GATES.md B-임의 10개 — 이 러너가 막았어야 할 실제 반례 목록
# ---------------------------------------------------------------------------

#: `wiki/constants/GATES.md`(2026-08-05 제정) 전수조사에서 "B-임의"(근거문장
#: 전수 그렙으로도 미발견)로 분류된 10개 게이트/문턱. name -> (threshold, 근거
#: 부재 사유 한줄). `ref=""`으로 그대로 등록을 시도하면 `register_gate`가
#: `GateRegistrationError`를 던진다는 것을 `test_gates_harness.py`가 증명한다
#: (실제 m5dev 코드를 수정하는 게 아니라, 이 러너가 있었다면 도입 시점에
#: 무엇을 막았을지를 재현하는 것).
KNOWN_ARBITRARY_GATES: Dict[str, float] = {
    "PE_TH": 0.05,  # gate1, P/E_win — 전수 그렙으로도 유도문장 미발견
    "DSTORE_TH": 1e-2,  # gate2, dStore_win/day — 감도분석 기록 없음
    "SLOPE_TH": 1e-3,  # gate4, SST slope_win — 정성적 "평탄함" 기준일 뿐
    "CSAT_LIMIT": 5.0,  # gate5, Csat% — rc95 계단붕괴 검출용 편의값(GATE5-1 확정)
    "SNOWBALL_K": 240.0,  # SSTpole guard — 유도문장 없음(로그경고일 뿐 단독중단 아님)
    "_SUPERSAT_WARN": 0.02,  # 재시작 정합성 2% 경고
    "_SUPERSAT_ABORT": 0.10,  # 재시작 정합성 10% 중단
    "a_max": 0.8,  # SW 감쇠 clamp — 사실상 사문화(도달 불가능한 클램프)
    "BUDGET_T_K": 262.0,  # B1 예산 컷오프 — 코드 자체가 "물리판정 아님" 자기신고
    "PERSIST_DAYS": 30.0,  # AND게이트 지속요구 — 정확히 30일이어야 하는 근거 없음
    "V_GUST": 0.05,  # 지표 gustiness 바닥(무차원) — "calm tropics" 목적설명은
    # 있으나 0.05 숫자 자체 문헌대조 없음(const_table.py "유도 미확인" 자인).
    # 2026-08-06 Stage5 재검토에서 누락 발견(SUPERSAT을 warn/abort 2키로 쪼개며
    # dict 개수가 우연히 10 유지돼 이 항목 누락이 가려져 있었음) — 추가.
}
