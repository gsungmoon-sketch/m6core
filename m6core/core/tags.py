"""core/tags.py — 상수 도입 강제 태깅 시스템.

계획서(~/.claude/plans/optimized-sniffing-llama.md §핵심설계결정 3):
"상수 도입 시 ①②③ 분류를 코드 데코레이터로 강제: `@const(source=LIT/OBS/FREE, ref=...)`
없이는 임포트 실패. 단 ①(LIT) 태그는 '채택 완료'가 아니라 '스모크 검증 대기 후보'로
시작하고, 물리건강성 게이트를 통과해야 status=ADOPTED로 승격되는 2단계 상태를 갖는다."

강제 메커니즘 설계 (완벽한 메타프로그래밍 강제보다 "실용적으로 빠뜨리기 어렵게" 우선 —
계획 위임 문구 그대로):
  1. `@const(...)` 데코레이터 — 상수 정의를 0-인자 함수로 감싸 태깅하고, 데코레이터가
     즉시 그 함수를 호출해 반환값(순수 float 등)으로 이름을 치환한다. 이후 코드에서는
     그냥 보통 상수처럼 쓰면 된다(연산 오버헤드·래퍼객체 없음).
  2. 데코레이터가 호출될 때마다 (module, name) -> ConstMeta 를 전역 레지스트리에 기록한다.
  3. `verify_all_tagged(module_name, module_globals)` — 자체진단 함수. 대문자 상수
     명명관례(`P0`, `R_D` 같은 전체대문자 이름)를 따르는 모듈전역 int/float 값인데
     레지스트리에 없으면 `UntaggedConstantError`(ImportError 서브클래스)를 던진다.
     각 상수 모듈은 **자기 파일 맨 끝에서 이 함수를 자기 자신에게 호출**한다
     (예: `core/units.py` 맨 끝의 `verify_all_tagged(__name__, globals())`) —
     이러면 데코레이터 없이 상수를 추가하는 실수가 그 모듈을 import하는 순간 바로
     드러난다("도입 시점 강제"). CI 훅에서 동일 함수를 다시 호출해 이중으로 걸 수도 있다.

한계(의도적으로 인정): 이 메커니즘이 잡는 것은 "대문자 이름 관례를 따르는 모듈최상위
int/float 값"뿐이다. 소문자 임시변수·클래스 속성·함수 내부 상수·비-숫자 상수는
대상이 아니다 — 완전한 정적 강제가 아니라 "빠뜨리기 어렵게 만드는 게이트"를 의도한
계획서 요구를 그대로 따른 실용적 설계다.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, Optional, Tuple


class ConstSource(Enum):
    """상수 출처 분류 (계획서 §0 / §핵심설계결정 3의 ①②③).

    LIT  — ①문헌 기초값(Frierson 2006/Isca/Held-Suarez 1994/CESM 등). 스모크 검증
           전엔 무조건 CANDIDATE — "문헌값=안전"으로 가정하지 않는다(§0 tau_dry 반례).
    OBS  — ②관측앵커 또는 SI/지구물리 표준 정의값(단독 기여가 명확해 스모크 검증 없이도
           바로 쓸 수 있는 것). 상태(status) 개념이 없다.
    FREE — ③자유변수(EKI 튜닝 대상). 문헌 대조 자체가 성립하지 않는 설계/적합 파라미터.
           상태(status) 개념이 없다.
    """

    LIT = "LIT"
    OBS = "OBS"
    FREE = "FREE"


class ConstStatus(Enum):
    """LIT 소스 전용 2단계 승격 상태 (§0 tau_dry 반례 반영).

    문헌값은 "채택 확정"이 아니라 CANDIDATE로 시작한다. `core/smoke_gate.py`의
    물리건강성 게이트(SNOWBALL/물수지/에너지수지)를 통과해야 ADOPTED로 승격.
    실패하면 REJECTED로 표시하고 ②(비교대상) 또는 ③(자유변수)으로 재분류한다
    (계획서: "실패=구조버그"뿐 아니라 "실패=이 문헌값이 이 모델 근사구조와 안 맞음"
    이라는 제3의 판정도 명시적으로 허용).
    """

    CANDIDATE = "CANDIDATE"
    ADOPTED = "ADOPTED"
    REJECTED = "REJECTED"


class ConstTagError(ValueError):
    """@const(...) 태그 인자 자체가 모순일 때(예: OBS/FREE인데 status 지정)."""


class UntaggedConstantError(ImportError):
    """모듈 최상위 상수가 @const(...) 데코레이터 없이 정의됐을 때의 임포트 시점 강제실패."""


@dataclass(frozen=True)
class ConstMeta:
    """태깅된 상수 하나의 메타데이터(레지스트리에 저장되는 불변 레코드)."""

    name: str
    module: str
    value: Any
    source: ConstSource
    ref: str
    status: Optional[ConstStatus]

    def __repr__(self) -> str:  # pragma: no cover - 표시용
        st = f", status={self.status.value}" if self.status else ""
        return (
            f"ConstMeta({self.module}.{self.name}={self.value!r}, "
            f"source={self.source.value}{st}, ref={self.ref!r})"
        )


# 전역 레지스트리: (module, name) -> ConstMeta. 프로세스 생존 기간 동안 누적된다.
_REGISTRY: Dict[Tuple[str, str], ConstMeta] = {}


def const(
    *, source: ConstSource, ref: str, status: Optional[ConstStatus] = None
) -> Callable[[Callable[[], Any]], Any]:
    """상수 태깅 데코레이터.

    사용법::

        @const(source=ConstSource.OBS, ref="CODATA 2018 Stefan-Boltzmann constant")
        def SIGMA_SB_PHYS():
            return 5.670e-8

    데코레이트된 0-인자 함수는 데코레이터 적용 즉시 호출되고, 모듈 최상위 이름은
    그 반환값으로 치환된다 — 이후 코드는 일반 상수처럼 그냥 쓴다.

    규칙(§핵심설계결정 3): `source=LIT`는 status가 의미있는 2단계 상태를 가진다
    (생략하면 기본값 CANDIDATE — "문헌값=안전"으로 가정하지 않는다). `OBS`/`FREE`는
    상태가 무의미하므로 status를 넘기면 즉시 `ConstTagError`.
    """
    if source is ConstSource.LIT:
        if status is None:
            status = ConstStatus.CANDIDATE
    elif status is not None:
        raise ConstTagError(
            f"source={source.value}는 상태(status) 개념이 없다(LIT 전용) — "
            f"status={status!r} 전달 금지"
        )

    def decorator(fn: Callable[[], Any]) -> Any:
        if not callable(fn):
            raise ConstTagError("@const(...)는 0-인자 함수(값 생산자)에만 적용한다")
        value = fn()
        module = fn.__module__
        name = fn.__name__
        meta = ConstMeta(
            name=name, module=module, value=value, source=source, ref=ref, status=status
        )
        _REGISTRY[(module, name)] = meta
        return value

    return decorator


def get_meta(module: str, name: str) -> Optional[ConstMeta]:
    """레지스트리 조회 — smoke_gate/문서화 도구가 상수 출처를 역추적할 때 사용."""
    return _REGISTRY.get((module, name))


def registry_for_module(module: str) -> Dict[str, ConstMeta]:
    """해당 모듈에서 태깅된 전체 상수 스냅샷(이름 -> 메타)."""
    return {name: meta for (mod, name), meta in _REGISTRY.items() if mod == module}


def _looks_like_constant_name(name: str) -> bool:
    """대문자 상수 명명관례 판정: 밑줄/숫자 포함 전체대문자, dunder/사설(_) 이름 제외."""
    if name.startswith("_"):
        return False
    if not name[0].isalpha():
        return False
    return name == name.upper() and any(c.isalpha() for c in name)


def verify_all_tagged(module_name: str, module_globals: Dict[str, Any]) -> None:
    """모듈 자체진단: 대문자 상수명인데 @const(...)로 태깅 안 된 게 있으면 즉시 실패.

    상수 모듈은 파일 맨 끝에서::

        verify_all_tagged(__name__, globals())

    를 자기 자신에게 호출한다 — "데코레이터 없이 상수를 정의"하는 실수가 그 모듈을
    import하는 시점에 `UntaggedConstantError`로 즉시 드러난다(계획서 "도입 시점 강제"
    요구사항). CI 훅에서 여러 모듈에 대해 다시 호출해도 안전(멱등)하다.
    """
    tagged = {name for (mod, name) in _REGISTRY if mod == module_name}
    offenders = []
    for name, value in module_globals.items():
        if not _looks_like_constant_name(name):
            continue
        if isinstance(value, (type, Enum)) or callable(value):
            continue
        if not isinstance(value, (int, float)):
            continue
        if name not in tagged:
            offenders.append(name)
    if offenders:
        raise UntaggedConstantError(
            f"{module_name}: @const(...) 데코레이터 없이 정의된 상수 발견: "
            f"{sorted(offenders)} — 반드시 @const(source=..., ref=...)로 태깅할 것"
        )
