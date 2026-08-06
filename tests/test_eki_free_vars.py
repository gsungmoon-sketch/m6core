"""tests/test_eki_free_vars.py — eki/free_vars.py 검증.

핵심: core.tags._REGISTRY를 순회해 source=FREE만 노출하는지, LIT/OBS가 절대
섞여 들어오지 않는지(발굴#24 3분류 규율의 코드레벨 강제 확인). 그리고 Stage5
재검토가 찾은 결함 2건의 회귀방지: (1) DT_DEFAULT_S/CFL_SAFETY_DEFAULT류 수치
안정성 솔버 설정값이 EKI 자유변수 목록에서 배제되는지, (2) EPSILON_C_DEFAULT/
TAU_EXP_DEFAULT처럼 같은 이름이 여러 모듈에 중복 FREE 태깅된 경우가 감지되는지.
"""
import warnings

import m6core.clouds.closure  # noqa: F401
import m6core.clouds.coupling  # noqa: F401
import m6core.core.units  # noqa: F401
import m6core.dycore.coupled_step  # noqa: F401
import m6core.dycore.si_solver  # noqa: F401
import m6core.moist.convect  # noqa: F401
import m6core.moist.transport  # noqa: F401
import m6core.ocean_ice.oht  # noqa: F401
import m6core.ocean_ice.seaice  # noqa: F401
import m6core.radiation.bands  # noqa: F401
import m6core.radiation.column_rce  # noqa: F401
import m6core.surface.land  # noqa: F401
from m6core.core.tags import ConstSource
from m6core.eki import free_vars as efv


def test_free_vars_only_contains_free_source():
    for fv in efv.free_vars():
        meta = None
        from m6core.core import tags as _tags

        meta = _tags.get_meta(fv.module, fv.name)
        assert meta is not None
        assert meta.source is ConstSource.FREE


def test_free_vars_excludes_known_lit_and_obs_names():
    names = efv.free_var_names()
    # LIT(CANDIDATE/ADOPTED 불문) 예시
    assert "m6core.dycore.si_solver.HS_TAU_FRIC_DAYS" not in names
    assert "m6core.ocean_ice.oht.OHT_PEAK_PW_DEFAULT" not in names
    assert "m6core.ocean_ice.seaice.ICE_ALBEDO" not in names
    # OBS 예시
    assert "m6core.core.units.P0" not in names
    assert "m6core.core.units.R_D" not in names


def test_free_vars_includes_known_free_examples():
    names = efv.free_var_names()
    assert "m6core.clouds.closure.RH_CRIT_DEFAULT" in names
    assert "m6core.clouds.coupling.CLOUD_ALBEDO_DEFAULT" in names


def test_free_vars_excludes_numeric_stability_solver_params():
    """Stage5 재검토 결함: dt/CFL/하이퍼확산시간척도/RA필터/스텝클램프는 물리
    캘리브레이션 노브가 아니라 수치안정성 솔버 설정값 — EKI 자유변수 목록에
    노출되면 안 된다(source=FREE 태그 자체는 유지, EKI 벡터화 대상에서만 배제)."""
    names = efv.free_var_names()
    for module, name in efv.NUMERIC_STABILITY_EXCLUDE:
        assert f"{module}.{name}" not in names, f"{module}.{name}는 수치안정성 노브 — EKI 노출 금지"
        # 태그 자체(ConstSource.FREE)는 건드리지 않았는지 재확인
        from m6core.core import tags as _tags

        meta = _tags.get_meta(module, name)
        assert meta is not None
        assert meta.source is ConstSource.FREE

    vec = efv.as_eki_vector()
    for module, name in efv.NUMERIC_STABILITY_EXCLUDE:
        assert f"{module}.{name}" not in vec


def test_duplicate_free_var_names_detects_epsilon_c_and_tau_exp():
    """radiation/column_rce.py와 dycore/coupled_step.py 양쪽에 독립적으로
    FREE 태깅된 EPSILON_C_DEFAULT/TAU_EXP_DEFAULT — Stage4 C_E 이중분류 사고의
    EKI판. 중복 감지 함수가 둘 다 잡아내야 한다."""
    dupes = efv.duplicate_free_var_names()
    assert "EPSILON_C_DEFAULT" in dupes
    assert "TAU_EXP_DEFAULT" in dupes
    assert set(dupes["EPSILON_C_DEFAULT"]) == {
        "m6core.radiation.column_rce.EPSILON_C_DEFAULT",
        "m6core.dycore.coupled_step.EPSILON_C_DEFAULT",
    }
    assert set(dupes["TAU_EXP_DEFAULT"]) == {
        "m6core.radiation.column_rce.TAU_EXP_DEFAULT",
        "m6core.dycore.coupled_step.TAU_EXP_DEFAULT",
    }


def test_as_eki_vector_warns_on_duplicate_free_vars():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        efv.as_eki_vector()
    messages = "\n".join(str(w.message) for w in caught)
    assert "EPSILON_C_DEFAULT" in messages
    assert "TAU_EXP_DEFAULT" in messages


def test_free_vars_by_module_groups_correctly():
    grouped = efv.free_vars_by_module()
    assert "m6core.clouds.closure" in grouped
    for mod, items in grouped.items():
        assert all(fv.module == mod for fv in items)


def test_as_eki_vector_is_scalar_float_dict_without_nan():
    vec = efv.as_eki_vector()
    assert len(vec) > 0
    for key, value in vec.items():
        assert isinstance(value, float)
        assert value == value  # NaN 제외 확인


def test_free_vars_nonempty_after_importing_all_stages():
    assert len(efv.free_vars()) >= 20  # Stage0~4가 태깅한 FREE 상수 총량 하한선
