"""tests/test_gates_harness.py — gates/harness.py 검증.

핵심 요구(작업항목 2): "이 러너가 '유도근거(ref) 없는 게이트/문턱 도입을 거부'하는
실제 동작을 테스트로 증명해라 — 예: ref='' 또는 근거 없는 임계값을 등록하려 하면
에러." 그리고 `wiki/constants/GATES.md`의 B-임의 10개를 실제 반례로 사용해 증명한다.
"""
import pytest

from m6core.gates import harness as gh


def test_register_gate_with_empty_ref_is_rejected():
    with pytest.raises(gh.GateRegistrationError):
        gh.register_gate("test_no_ref_gate", 0.05, ref="")


def test_register_gate_with_whitespace_only_ref_is_rejected():
    with pytest.raises(gh.GateRegistrationError):
        gh.register_gate("test_ws_ref_gate", 0.05, ref="   \t  ")


def test_register_gate_with_placeholder_ref_is_rejected():
    for placeholder in ("TBD", "미정", "근거없음", "n/a", "todo"):
        with pytest.raises(gh.GateRegistrationError):
            gh.register_gate("test_placeholder_gate", 1.0, ref=placeholder)


def test_register_gate_with_real_ref_succeeds():
    gate = gh.register_gate(
        "test_real_ref_gate", 240.0, ref="Held & Suarez(1994) 마찰 시간척도 1day"
    )
    assert gate.name == "test_real_ref_gate"
    assert gate.threshold == 240.0
    assert gh.GATE_REGISTRY["test_real_ref_gate"] is gate


def test_all_known_arbitrary_gates_from_gates_md_are_rejected_with_empty_ref():
    """wiki/constants/GATES.md의 B-임의 10개 전부를 ref='' 그대로 등록 시도 —
    이 러너가 있었다면 도입 시점에 전부 막혔을 것임을 실제로 증명한다.

    2026-08-06 Stage5 재검토에서 발견: 개수만 10으로 맞춰져 있고 실제로는
    V_GUST가 빠진 채 SUPERSAT을 warn/abort 2키로 쪼개 개수를 우연히 채웠던
    결함이 있었다(V_GUST 추가로 수정) — 이 회귀를 다시 못 막게, 개수뿐 아니라
    GATES.md B-임의 이름집합 자체와 정확히 일치하는지 검증한다."""
    expected_names = {
        "PE_TH", "DSTORE_TH", "SLOPE_TH", "CSAT_LIMIT", "SNOWBALL_K",
        "_SUPERSAT_WARN", "_SUPERSAT_ABORT", "a_max", "BUDGET_T_K",
        "PERSIST_DAYS", "V_GUST",
    }
    assert set(gh.KNOWN_ARBITRARY_GATES.keys()) == expected_names
    for name, threshold in gh.KNOWN_ARBITRARY_GATES.items():
        with pytest.raises(gh.GateRegistrationError):
            gh.register_gate(name, threshold, ref="")


def test_gate3_prime_with_documented_derivation_would_have_passed():
    """대조군: GATES.md에서 'B-근거있음'(유도과정 문서화됨)으로 분류된 gate3'
    (DETOT_TH)는, 진짜 유도근거 문자열을 주면 정상 등록돼야 한다 — harness가
    "근거 없음"만 거부하지 "값이 작음/보수적임" 자체를 거부하는 게 아님을 확인."""
    gate = gh.register_gate(
        "gate3_prime_DETOT_TH",
        1e-4,
        ref=(
            "VERIFICATION.md 개정1: 냉동코어 d.step의 상태의존 고유 에너지원"
            "(semi-implicit leapfrog+RA필터의 알려진 비보존) 실측 후 재정의"
        ),
    )
    assert gate.threshold == 1e-4


def test_run_sensitivity_test_invariant_when_value_far_from_threshold():
    gate = gh.register_gate(
        "test_sensitivity_wide_margin",
        240.0,
        ref="SSTpole 진짜붕괴 임계(HH-H 실측)",
        direction=gh.Direction.LESS_THAN,
    )
    # HH-H 실측 진짜붕괴 SSTpole~225K는 240K 문턱보다도, 그 절반(120K)보다도
    # 낮다 -> 반/배 스윕 전부 "collapse=True"로 불변이어야 함(진짜 붕괴는
    # 문턱값의 정밀한 크기에 좌우되지 않을 만큼 확고해야 한다는 뜻).
    result = gh.run_sensitivity_test(gate, value=100.0, factor=2.0)
    assert result.invariant
    assert result.base_verdict is True  # 100 < 240 (붕괴 판정)


def test_run_sensitivity_test_flips_when_value_near_threshold():
    gate = gh.register_gate(
        "test_sensitivity_tight_margin", 1.0, ref="테스트용 임의 근접값 문턱"
    )
    # value=0.9는 base(1.0)에서는 통과(<1.0)지만 half(0.5)에서는 실패 -> 뒤집힘
    result = gh.run_sensitivity_test(gate, value=0.9, factor=2.0)
    assert not result.invariant
    assert result.base_verdict is True
    assert result.half_verdict is False


def test_run_sensitivity_test_rejects_factor_le_1():
    gate = gh.register_gate(
        "test_bad_factor_gate", 1.0, ref="테스트용 factor 검증 게이트 근거문구"
    )
    with pytest.raises(ValueError):
        gh.run_sensitivity_test(gate, value=0.5, factor=1.0)


def test_run_sensitivity_test_invariant_is_sign_independent_for_negative_threshold():
    """Stage5 독립감사 발견(2026-08-06): half_threshold/double_threshold의
    '완화/강화' 이름 직관은 threshold<0 + GREATER_THAN/LESS_THAN일 때 뒤집히지만,
    invariant 판정 자체(base/half/double 세 검증값 일치 여부)는 half/double 중
    어느 쪽이 진짜 완화인지와 무관하게 순서독립적으로 옳아야 한다 — 이걸
    직접 수치로 고정하는 회귀테스트."""
    gate = gh.register_gate(
        "test_negative_threshold_gt_gate",
        -10.0,
        ref="Stage5 감사 반례 고정용 테스트 게이트",
        direction=gh.Direction.GREATER_THAN,
    )
    # value=-8.0: base(-10)=True, half(-5)=False, double(-20)=True -> 뒤집힘
    # (이름상 "half=완화"라는 직관과 반대로 half가 더 엄격해서 뒤집히는 사례,
    # 하지만 invariant=False라는 결론 자체는 half/double 순서와 무관하게 맞다).
    result = gh.run_sensitivity_test(gate, value=-8.0, factor=2.0)
    assert result.half_threshold == -5.0
    assert result.double_threshold == -20.0
    assert result.half_verdict is False
    assert result.double_verdict is True
    assert not result.invariant


def test_direction_variants_judge_correctly():
    gt_gate = gh.register_gate(
        "test_gt_gate",
        5.0,
        ref="테스트용 GREATER_THAN 방향 검증 근거문구",
        direction=gh.Direction.GREATER_THAN,
    )
    lt_gate = gh.register_gate(
        "test_lt_gate",
        5.0,
        ref="테스트용 LESS_THAN 방향 검증 근거문구",
        direction=gh.Direction.LESS_THAN,
    )
    assert gh._judge(gt_gate.direction, 6.0, gt_gate.threshold) is True
    assert gh._judge(lt_gate.direction, 6.0, lt_gate.threshold) is False


# ---------------------------------------------------------------------------
# 2026-08-06 Stage5 독립감사 발견: placeholder 거부가 정확 6문자열 일치에만
# 의존해 "asdfasdf"/"충분함" 류 무의미 문자열이 전부 통과하던 결함 회귀테스트.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "meaningless_ref",
    [
        "asdfasdf",
        "ㅁㄴㅇㄹ",
        "충분함",
        "검토완료",
        "이유는 나중에 적을 예정",
        ".",
        "na",
        "to-do",
        "적당히",
        "   ",  # whitespace-only는 기존 검사로도 막히지만 회귀 확인 겸 포함
    ],
)
def test_register_gate_with_meaningless_filler_ref_is_rejected(meaningless_ref):
    """이전 재검토(Stage5)가 실증한 반례들 — 정확 6문자열(tbd/미정/근거없음/
    unknown/n a/todo) 일치 검사만으로는 전부 통과했었다. 길이+공백(다중토큰)
    이중 휴리스틱(`_MIN_REF_LENGTH=14`)이 이제 이들을 전부 걸러내는지 확인."""
    with pytest.raises(gh.GateRegistrationError):
        gh.register_gate("test_meaningless_ref_gate", 1.0, ref=meaningless_ref)


def test_looks_like_meaningless_ref_helper_directly():
    assert gh._looks_like_meaningless_ref("asdfasdf") is True
    assert gh._looks_like_meaningless_ref("ㅁㄴㅇㄹ") is True
    assert gh._looks_like_meaningless_ref("충분함") is True
    assert (
        gh._looks_like_meaningless_ref(
            "Held & Suarez(1994) 마찰 시간척도 1day"
        )
        is False
    )


def test_all_real_ref_strings_in_codebase_pass_new_heuristic():
    """회귀 방지 핵심: `core/tags.py::const()`로 태깅된 실제 상수들의 `ref=`
    문자열이 새 길이+공백 휴리스틱 때문에 오탐으로 막히면 안 된다. m6core
    패키지 전체를 임포트해 `core.tags._REGISTRY`를 채운 뒤, 등록된 모든 진짜
    ref를 실제로 `register_gate`에 통과시켜 본다 — 나중에 누군가 극단적으로
    짧은 ref로 상수를 태깅해도 이 테스트가 바로 잡아준다."""
    import importlib
    import pkgutil

    import m6core
    from m6core.core import tags as core_tags

    for _finder, module_name, _is_pkg in pkgutil.walk_packages(
        m6core.__path__, prefix="m6core."
    ):
        if ".tests" in module_name or module_name.startswith("m6core.tests"):
            continue
        importlib.import_module(module_name)

    assert len(core_tags._REGISTRY) > 0, "레지스트리가 비어있음 — 임포트가 실패했을 가능성"

    checked = 0
    for idx, ((module, name), meta) in enumerate(core_tags._REGISTRY.items()):
        gate_name = f"regress_real_ref_{idx}_{module}_{name}".replace(".", "_")
        gate = gh.register_gate(gate_name, 1.0, ref=meta.ref)
        assert gate.ref == meta.ref
        checked += 1
    assert checked == len(core_tags._REGISTRY)
