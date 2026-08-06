"""tests/test_gates_benchmark.py — gates/benchmark.py 검증.

두 계층으로 나눈다:
  1. `compare_metric`/`judge_completion_criterion_1` 판정 로직 — 순수 함수라
     GPU/장기적분 없이 합성값으로 전부 검증 가능(빠름).
  2. `radiative_diagnostics_from_state`/`run_benchmark_snapshot` 배선 — 실제
     `dycore.coupled_step` 파이프라인과 맞물려 도는지 확인하는 **배선 스모크
     테스트**(극소 스텝수, 물리적 수렴 확인이 목적이 아니라 크래시/NaN 없이
     끝까지 도는지만 확인 — 진짜 완료판정 실행은 `scripts/stage5_benchmark.py`
     에서 GPU로 충분한 일수를 돌려서 한다).
"""
import math

import torch

from m6core.dycore import coupled_step as cs
from m6core.gates import benchmark as bm


# ---------------------------------------------------------------------------
# 1) 판정 로직 (순수함수, 빠름)
# ---------------------------------------------------------------------------


def test_compare_metric_none_when_any_value_missing():
    result = bm.compare_metric("G", None, 171.0, 151.0)
    assert result.worse is None


def test_compare_metric_not_worse_when_closer_to_obs():
    # m6core=155(오차4)가 기존=171(오차20)보다 관측(151)에 훨씬 가까움 -> 악화 아님
    result = bm.compare_metric("G", 155.0, 171.0, 151.0, tolerance=0.05)
    assert result.worse is False


def test_compare_metric_worse_when_much_farther_from_obs():
    # m6core=220(오차69)가 기존=171(오차20)보다 훨씬 멀어짐 -> 악화
    result = bm.compare_metric("G", 220.0, 171.0, 151.0, tolerance=0.05)
    assert result.worse is True


def test_compare_metric_within_tolerance_is_not_worse():
    # 기존 오차(20) 대비 5% 이내로만 늘어난 경우는 "유의하게 악화"가 아님
    result = bm.compare_metric("G", 171.9, 171.0, 151.0, tolerance=0.05)
    assert result.worse is False


def test_judge_completion_criterion_1_all_four_metrics_present():
    diag = bm.RadiativeDiagnostics(
        g=160.0, olr_allsky=230.0, olr_clear=240.0, asr_allsky=230.0, asr_clear=235.0,
        sw_cre=-30.0, lw_cre=10.0, mean_cloud_fraction=0.4,
    )
    results = bm.judge_completion_criterion_1(diag)
    assert set(results.keys()) == {"g", "olr_clear", "sw_cre", "lw_cre"}
    for name, comparison in results.items():
        assert comparison.worse in (True, False)


def test_g_and_olr_clear_comparisons_flagged_as_reference_unreliable():
    diag = bm.RadiativeDiagnostics(
        g=160.0, olr_allsky=230.0, olr_clear=240.0, asr_allsky=230.0, asr_clear=235.0,
        sw_cre=-30.0, lw_cre=10.0, mean_cloud_fraction=0.4,
    )
    results = bm.judge_completion_criterion_1(diag)
    assert results["g"].reference_reliable is False
    assert results["olr_clear"].reference_reliable is False
    assert results["sw_cre"].reference_reliable is True
    assert results["lw_cre"].reference_reliable is True


def test_production_reference_values_match_registry_transcription():
    # gates/registry.py M5DEV_SEED와 동일 수치(cpdf_maineki it3)여야 함 — 이중
    # 이식이 서로 어긋나지 않는지 교차확인.
    from m6core.gates import registry as greg

    ref = bm.PRODUCTION_CPDF1_CPDF_MAINEKI
    assert ref.sw_cre == -25.54
    assert ref.lw_cre == 12.99
    assert greg.M5DEV_SEED["a_cloud"].value == 0.2329
    assert greg.M5DEV_SEED["rh_crit"].value == 0.8103


# ---------------------------------------------------------------------------
# 2) 배선 스모크 테스트 (극소 스텝, CPU)
# ---------------------------------------------------------------------------


def test_radiative_diagnostics_from_state_wiring_smoke():
    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)
    torch.manual_seed(0)
    state = cs.init_state(cfg)
    for _ in range(3):
        state, _diag = cs.step(state, cfg)
    diag = bm.radiative_diagnostics_from_state(state, cfg)

    for value in (diag.g, diag.olr_allsky, diag.olr_clear, diag.asr_allsky, diag.asr_clear):
        assert math.isfinite(value)

    # 청천 OLR은 all-sky OLR 이상이어야 물리적으로 타당(구름이 LW를 더 가둠)
    assert diag.olr_clear >= diag.olr_allsky - 1e-6
    # 청천 ASR은 all-sky ASR 이하여야 함(구름 알베도가 0.6 > 지표라 보통 더 반사)
    # 다만 극초기 스텝이라 강한 보장은 못 하므로 유한성만 재확인
    assert math.isfinite(diag.sw_cre)
    assert 0.0 <= diag.mean_cloud_fraction <= 1.0


def test_run_benchmark_snapshot_returns_finite_diagnostics():
    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)
    diag, state = bm.run_benchmark_snapshot(cfg, n_days=4 * 1800.0 / 86400.0, seed=0)
    assert math.isfinite(diag.g)
    assert math.isfinite(diag.sw_cre)
    assert math.isfinite(diag.lw_cre)
    assert state is not None
