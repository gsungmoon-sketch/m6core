"""core/tags.py 단위테스트 — 태깅 데코레이터와 '도입 시점 강제' 메커니즘을 확인한다."""
import pytest

from m6core.core.tags import (
    ConstSource,
    ConstStatus,
    ConstTagError,
    UntaggedConstantError,
    const,
    get_meta,
    verify_all_tagged,
)


def test_const_obs_registers_and_returns_plain_value():
    @const(source=ConstSource.OBS, ref="테스트용 관측앵커")
    def MY_OBS_CONST():
        return 42.0

    assert MY_OBS_CONST == 42.0  # 데코레이터가 순수값으로 치환
    meta = get_meta(__name__, "MY_OBS_CONST")
    assert meta is not None
    assert meta.source is ConstSource.OBS
    assert meta.status is None  # OBS는 상태 없음


def test_const_lit_defaults_to_candidate_status():
    @const(source=ConstSource.LIT, ref="테스트용 문헌후보값")
    def MY_LIT_CONST():
        return 1.0

    meta = get_meta(__name__, "MY_LIT_CONST")
    assert meta.status is ConstStatus.CANDIDATE


def test_const_lit_can_be_explicitly_adopted_or_rejected():
    @const(source=ConstSource.LIT, ref="스모크 통과", status=ConstStatus.ADOPTED)
    def MY_ADOPTED_CONST():
        return 2.0

    @const(source=ConstSource.LIT, ref="스모크 실패", status=ConstStatus.REJECTED)
    def MY_REJECTED_CONST():
        return 3.0

    assert get_meta(__name__, "MY_ADOPTED_CONST").status is ConstStatus.ADOPTED
    assert get_meta(__name__, "MY_REJECTED_CONST").status is ConstStatus.REJECTED


def test_const_obs_with_status_raises():
    with pytest.raises(ConstTagError):

        @const(source=ConstSource.OBS, ref="상태 있으면 안 됨", status=ConstStatus.CANDIDATE)
        def BAD_OBS():
            return 1.0


def test_const_free_with_status_raises():
    with pytest.raises(ConstTagError):

        @const(source=ConstSource.FREE, ref="상태 있으면 안 됨", status=ConstStatus.ADOPTED)
        def BAD_FREE():
            return 1.0


def test_verify_all_tagged_passes_when_everything_tagged():
    ns = {}

    @const(source=ConstSource.OBS, ref="ok")
    def GOOD_CONST():
        return 5.0

    ns["GOOD_CONST"] = GOOD_CONST
    # 모듈 이름을 이 테스트 함수의 __module__으로 맞춰야 레지스트리가 매치된다.
    verify_all_tagged(__name__, ns)  # 예외 없이 통과해야 함


def test_verify_all_tagged_fails_on_untagged_uppercase_constant():
    # 데코레이터 없이 모듈 최상위에 상수를 정의한 상황을 시뮬레이션.
    fake_module_globals = {"UNTAGGED_CONST": 123.0, "__name__": "fake.module"}
    with pytest.raises(UntaggedConstantError):
        verify_all_tagged("fake.module", fake_module_globals)


def test_verify_all_tagged_ignores_lowercase_and_private_and_nonnumeric():
    fake_module_globals = {
        "_private": 1.0,
        "lowercase_var": 2.0,
        "SomeClass": type("SomeClass", (), {}),
        "SOME_STRING": "not a number",
        "__name__": "fake.module2",
    }
    verify_all_tagged("fake.module2", fake_module_globals)  # 예외 없이 통과
