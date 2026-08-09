"""tests/test_gates_registry.py — gates/registry.py 검증.

핵심: (1) m5dev 핵심 상수 이식(M5DEV_SEED)이 완전한지, (2) 계보대조(check_lineage)가
§완료판정기준 3(TAU_FRIC/ICE_EDGE_CRIT/qflux_oht_pw 재확인)을 실제로 판정하는지,
(3) 교차모듈 충돌탐지(find_cross_module_conflicts)가 이 세션 Stage1 감사에서 실제로
발견된 C_E 이중분류류 패턴을 잡아내는지, (4) CANDIDATE 종결여부 조회가 동작하는지.
"""
import importlib

import m6core.core.units  # noqa: F401 - 태깅 레지스트리를 채우기 위해 임포트
import m6core.dycore.coupled_step  # noqa: F401
import m6core.dycore.si_solver  # noqa: F401
import m6core.moist.convect  # noqa: F401
import m6core.ocean_ice.oht  # noqa: F401
import m6core.ocean_ice.seaice  # noqa: F401
import m6core.radiation.column_rce  # noqa: F401
import m6core.surface.land  # noqa: F401
from m6core.core.tags import ConstSource, ConstStatus
from m6core.gates import registry as greg


def test_seed_covers_plan_key_constants():
    required = {
        "kappa", "tau_dry", "kwv_win", "sw_scale", "a_cloud", "rh_crit",
        "eps_c_high", "qflux_oht_pw",
    }
    assert required.issubset(set(greg.M5DEV_SEED.keys()))


def test_seed_covers_lineage_integrity_trio():
    """§완료판정기준 3이 명시한 3개 항목이 시드에 있어야 함."""
    for key in ("TAU_FRIC", "ICE_EDGE_CRIT", "qflux_oht_pw"):
        assert key in greg.M5DEV_SEED


def test_check_lineage_tau_fric_matches_value():
    verdict = greg.check_lineage("TAU_FRIC")
    assert verdict.all_found, verdict.flags
    assert all(m is True for m in verdict.value_matches)


def test_check_lineage_qflux_oht_pw_matches_value_and_is_adopted():
    verdict = greg.check_lineage("qflux_oht_pw")
    assert verdict.all_found, verdict.flags
    assert all(m is True for m in verdict.value_matches)
    meta = verdict.m6core_refs[0]
    assert meta.status is ConstStatus.ADOPTED


def test_check_lineage_ice_edge_crit_is_a_known_gap():
    """ICE_EDGE_CRIT은 m6core Stage4가 Budyko식 위도임계값이 아니라 Semtner
    열역학 두께모델을 택해서 코드에 존재하지 않는다 — '미발견'으로 정직하게
    드러나야 하며, 이 사실 자체가 Stage5 감사의 유효한 산출물이다."""
    verdict = greg.check_lineage("ICE_EDGE_CRIT")
    assert not verdict.all_found
    assert any("미이식" in f or "미발견" in f for f in verdict.flags)


def test_verify_all_lineage_runs_for_every_seed_key():
    results = greg.verify_all_lineage()
    assert set(results.keys()) == set(greg.M5DEV_SEED.keys())


def test_c_e_dual_classification_bug_now_fixed_regression():
    """이 세션 Stage1 독립감사가 C_E 이중분류 결함(radiation/column_rce.py=
    LIT/CANDIDATE vs surface/land.py=OBS, 인용연도 오귀인 포함)을 처음 발견해
    column_rce.py만 수정했었고, 그 사본이 surface/land.py에는 누락돼 있던 것을
    감독이 2026-08-05에 직접 동기화했다(land.py도 LIT/CANDIDATE+1982 인용으로
    정정) — 지금은 두 모듈이 일치하므로 더 이상 충돌로 잡히면 안 된다(회귀 확인)."""
    conflicts = greg.find_cross_module_conflicts()
    names = {c.name for c in conflicts}
    assert "C_E" not in names, [c.reason for c in conflicts if c.name == "C_E"]


def test_find_cross_module_conflicts_detects_synthetic_dual_classification():
    """`find_cross_module_conflicts`가 특정 상수 이름을 하드코딩한 검사가 아니라
    레지스트리 전수 스캔이라는 것을, 합성(synthetic) 충돌 항목을 임시로 레지스트리에
    주입해 확인한다 — C_E 실사례가 고쳐졌어도 탐지 로직 자체는 여전히 살아있어야 함."""
    from m6core.core.tags import ConstMeta, ConstSource, ConstStatus

    key_a = ("m6core._test_synth_module_a", "SYNTH_DUAL_CONST")
    key_b = ("m6core._test_synth_module_b", "SYNTH_DUAL_CONST")
    reg = greg._tags._REGISTRY
    reg[key_a] = ConstMeta(
        name="SYNTH_DUAL_CONST", module=key_a[0], value=1.0,
        source=ConstSource.LIT, ref="합성 테스트용", status=ConstStatus.CANDIDATE,
    )
    reg[key_b] = ConstMeta(
        name="SYNTH_DUAL_CONST", module=key_b[0], value=1.0,
        source=ConstSource.OBS, ref="합성 테스트용", status=None,
    )
    try:
        conflicts = greg.find_cross_module_conflicts()
        names = {c.name for c in conflicts}
        assert "SYNTH_DUAL_CONST" in names
    finally:
        del reg[key_a]
        del reg[key_b]


def test_unresolved_candidates_returns_lit_candidates_only():
    candidates = greg.unresolved_candidates()
    assert len(candidates) > 0  # Stage2/3/4가 남긴 HS_* 등 CANDIDATE가 실제로 존재
    for meta in candidates:
        assert meta.source is ConstSource.LIT
        assert meta.status is ConstStatus.CANDIDATE


def test_list_by_status_adopted_includes_oht():
    adopted = greg.list_by_status(ConstStatus.ADOPTED)
    names = {(m.module, m.name) for m in adopted}
    assert ("m6core.ocean_ice.oht", "OHT_PEAK_PW_DEFAULT") in names


def test_ice_albedo_reverted_to_candidate_pending_full_gate_reapplication():
    """2026-08-06: ICE_ALBEDO는 SNOWBALL 게이트 1개만으로 ADOPTED 승격됐었으나
    (계획서 §Stage0의 "3게이트 전부 통과" 조건 위반), 물수지/에너지수지 게이트를
    실제 300일 궤적에 사후적용한 결과 에너지수지가 FAIL해 CANDIDATE로 되돌려짐
    (seaice.py::ICE_ALBEDO ref 참고). ADOPTED 목록에 없어야 한다."""
    adopted = greg.list_by_status(ConstStatus.ADOPTED)
    names = {(m.module, m.name) for m in adopted}
    assert ("m6core.ocean_ice.seaice", "ICE_ALBEDO") not in names
    candidate = greg.list_by_status(ConstStatus.CANDIDATE)
    names_c = {(m.module, m.name) for m in candidate}
    assert ("m6core.ocean_ice.seaice", "ICE_ALBEDO") in names_c


# ---------------------------------------------------------------------------
# 2026-08-06 Stage5 재검토 결함1: unresolved_candidates()의 임포트 순서 의존성
# ---------------------------------------------------------------------------


def test_all_m6core_submodules_finds_the_known_physics_modules():
    """`all_m6core_submodules()`가 m6core 물리 서브패키지의 실제 .py 모듈 전부를
    찾는지 확인 — 2026-08-06 기준 실측 23개(디렉토리 직접 스캔과 대조 확인됨),
    이 재검토가 실제로 놓쳤던 `radiation.column_rce`가 반드시 포함돼야 한다.

    2026-08-06 climate-edu Phase 0: `dycore.checkpoint`(체크포인트 저장/복원, 신규
    모듈 — 의도적 추가) 편입으로 23→24. 이 카운트는 "모듈이 몰래 추가되면 걸리는"
    트립와이어라 의도적 추가 시에만 여기서 함께 올린다(checkpoint.py는 수치 상수
    없음 — @const 태깅 대상 0건, 스캔에 포함돼도 레지스트리 무영향)."""
    mods = greg.all_m6core_submodules()
    assert len(mods) == 24, mods
    assert "m6core.dycore.checkpoint" in mods
    assert "m6core.radiation.column_rce" in mods
    assert "m6core.radiation.bands" in mods
    # tests/scripts는 __init__.py가 없는 비-패키지 디렉토리라 스캔 대상이 아니다.
    assert not any(m.startswith("m6core.tests.") for m in mods)
    assert not any(m.startswith("m6core.scripts.") for m in mods)


def test_unresolved_candidates_import_order_dependency_reproduced():
    """결함1 실측 재현: `scripts/stage5_benchmark.py`가 실제로 밟는 임포트 경로만
    거치면 `radiation.column_rce.C_E`가 레지스트리에 없어 `unresolved_candidates()`가
    그 항목을 놓친다. 별도 서브프로세스에서 그 경로만 재현해, 전체스캔
    (`unresolved_candidates_full_scan()`)이 찾는 CANDIDATE 개수보다 적게 나옴을
    확인한다 — 이게 바로 "호출자가 우연히 일부만 임포트하면 결과가 달라지는" 결함."""
    import subprocess
    import sys

    script = (
        "from m6core.core import smoke_gate as _gate\n"
        "from m6core.dycore import coupled_step as cs\n"
        "from m6core.gates import benchmark as bm\n"
        "from m6core.gates import registry as greg\n"
        "c = greg.unresolved_candidates()\n"
        "names = sorted(f'{m.module}.{m.name}' for m in c)\n"
        "print(len(c))\n"
        "print('m6core.radiation.column_rce.C_E' in names)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stderr
    lines = result.stdout.strip().splitlines()
    minimal_count = int(lines[0])
    column_rce_c_e_present = lines[1] == "True"
    assert not column_rce_c_e_present, (
        "stage5_benchmark 임포트 경로만으로도 radiation.column_rce.C_E가 이미 잡히면 "
        "이 결함이 이 코드베이스 상태에서 재현되지 않는다는 뜻 — 전제 재확인 필요"
    )

    full = greg.unresolved_candidates_full_scan()
    full_names = {f"{m.module}.{m.name}" for m in full}
    assert "m6core.radiation.column_rce.C_E" in full_names
    assert len(full) > minimal_count, (
        f"전체스캔({len(full)})이 부분임포트 경로({minimal_count})보다 많아야 "
        "결함1이 실제로 고쳐졌다고 볼 수 있다"
    )


def test_unresolved_candidates_full_scan_is_stable_regardless_of_prior_imports():
    """`unresolved_candidates_full_scan()`은 호출 전에 아무것도 임포트하지 않은
    새 프로세스에서 불러도, 이 테스트 파일 맨 위에서 이미 여러 모듈을 임포트해둔
    상태에서 불러도 같은 결과를 내야 한다(그게 이 함수의 존재 이유)."""
    import subprocess
    import sys

    script = (
        "from m6core.gates import registry as greg\n"
        "c = greg.unresolved_candidates_full_scan()\n"
        "print(len(c))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stderr
    fresh_process_count = int(result.stdout.strip())

    already_imported_count = len(greg.unresolved_candidates_full_scan())
    assert fresh_process_count == already_imported_count


# ---------------------------------------------------------------------------
# 2026-08-06 Stage5 재검토 결함2: M5DEV_SEED REGISTRY.md §L-1/§L-2/§L-3 확장
# ---------------------------------------------------------------------------


def test_seed_covers_registry_l1_l2_l3_expansion():
    """REGISTRY.md §L-1(①입력상수)/§L-2(②관측목표)/§L-3(③자유변수) 나머지 항목
    최소 세트가 이식됐는지 확인."""
    required = {
        "CP_ICE_SI", "CP_WATER", "K_ICE_SI", "LF_SI", "RHO_ICE_SI", "RHO_WATER",
        "T0_K", "T_ROT_DAY_SI", "kco2_band", "H_ICE_MAX", "SIG_SB", "SST_EQ",
        "SST_DT", "TAU_EXP", "epsilon_c", "C_H", "BETA_ICE", "c_ml",
    }
    assert required.issubset(set(greg.M5DEV_SEED.keys()))
    # 확장된 키 전부가 계보맵에도 있어야 verify_all_lineage()가 KeyError 없이 돈다.
    assert required.issubset(set(greg.M6CORE_LINEAGE_MAP.keys()))


def test_sst_dt_deviation_flag_carried_over_from_registry():
    """REGISTRY.md가 SST_DT에 이미 붙여둔 '⚠️이탈 확정, 재검토 필요' 플래그가
    그대로 이식됐는지 확인 — 조용히 누락되면 안 된다."""
    row = greg.M5DEV_SEED["SST_DT"]
    assert "이탈" in row.verdict
    assert "재검토" in row.verdict


def test_tau_exp_m6core_status_matches_registry_no_desync():
    """이 세션이 별도로 우려했던 지점: TAU_EXP는 REGISTRY.md에서 'Held-Suarez 오귀속'
    으로 이미 재분류(③)됐다 — m6core의 두 사본(column_rce/coupled_step)이 실제로
    같은 재분류(source=FREE)로 이미 일치해 있는지 기계적으로 확인한다(비동기화면
    check_lineage가 아니라도 여기서 바로 드러나야 함)."""
    from m6core.core.tags import ConstSource as _CS

    verdict = greg.check_lineage("TAU_EXP")
    assert verdict.all_found, verdict.flags
    assert all(m is True for m in verdict.value_matches), verdict.flags
    for meta in verdict.m6core_refs:
        assert meta.source is _CS.FREE


def test_eps_c_high_mapping_bug_fixed_no_longer_points_to_epsilon_c():
    """이 재검토가 발견한 결함: 이전 M6CORE_LINEAGE_MAP은 `eps_c_high`(SW 구름보정
    계수, cpdf_maineki 4노브 중 하나)를 `EPSILON_C_DEFAULT`(실제로는 별개 상수인
    "epsilon_c", 구름 LW 방출율)에 잘못 이어뒀다. 지금은 `eps_c_high`가 m6core에
    재유도된 위치가 없다는 정직한 '미이식' 상태여야 하고, `EPSILON_C_DEFAULT`는
    올바른 이름의 `epsilon_c` 키가 가리켜야 한다."""
    eps_c_high_refs = greg.M6CORE_LINEAGE_MAP["eps_c_high"]
    assert eps_c_high_refs == []

    verdict = greg.check_lineage("eps_c_high")
    assert not verdict.all_found
    assert any("미이식" in f or "미발견" in f for f in verdict.flags)

    epsilon_c_refs = set(greg.M6CORE_LINEAGE_MAP["epsilon_c"])
    assert ("m6core.radiation.column_rce", "EPSILON_C_DEFAULT") in epsilon_c_refs
    assert ("m6core.dycore.coupled_step", "EPSILON_C_DEFAULT") in epsilon_c_refs


def test_c_ml_land_py_regression_flagged_not_silently_dropped():
    """이 재검토가 발견한 회귀: REGISTRY.md는 c_ml=25m을 ①경계조건·문헌 인용
    확정으로 명시하는데, `surface.land.OCEAN_MIXED_LAYER_DEPTH_M`은 50m·FREE로
    유도돼 있다(값 2배, 분류도 다름). 뗏목 원칙에 따라 이 재검토는 값을 바꾸지
    않았다 — 대신 `check_lineage`가 이 divergence를 값불일치로 계속 드러내야
    한다(조용히 넘어가면 Stage4류 사본 비동기화 사고가 재발한다)."""
    verdict = greg.check_lineage("c_ml")
    assert verdict.all_found, verdict.flags
    assert verdict.value_matches == [False]
    assert any("c_ml" in f and "OCEAN_MIXED_LAYER_DEPTH_M" in f for f in verdict.flags)

    meta = verdict.m6core_refs[0]
    assert meta.value == 50.0
    assert meta.source is ConstSource.FREE


def test_basic_si_constants_from_registry_l1_match_seaice_and_land_tags():
    """REGISTRY.md §L-1의 '8종 기초 SI상수' 문구가 가리키는 실제 값들이 seaice.py/
    land.py의 @const 태그와 정합하는지(값 불일치 없이) 확인 — c_ml류 회귀가 이
    8종에는 없다는 것을 실측으로 보장."""
    for key in (
        "CP_ICE_SI", "CP_WATER", "K_ICE_SI", "LF_SI", "RHO_ICE_SI", "RHO_WATER",
        "T0_K", "T_ROT_DAY_SI",
    ):
        verdict = greg.check_lineage(key)
        assert verdict.all_found, (key, verdict.flags)
        assert all(m is True for m in verdict.value_matches), (key, verdict.flags)


def test_verify_all_lineage_still_runs_for_expanded_seed():
    """확장된 M5DEV_SEED 전체에 대해 verify_all_lineage()가 예외 없이 돌고, 모든 키를
    커버하는지 확인."""
    results = greg.verify_all_lineage()
    assert set(results.keys()) == set(greg.M5DEV_SEED.keys())
