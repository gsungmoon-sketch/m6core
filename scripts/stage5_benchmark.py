"""scripts/stage5_benchmark.py — Stage5 완료판정 비교벤치마크 실행 (재설계판, 2026-08-06).

계획서 §완료판정기준 1의 실제 실행: G/OLR_clear/SW_CRE/LW_CRE가 현재 프로덕션
(m5dev `p19_CPDF1_ckpt_final.pt`+`cpdf_maineki` 재보정, `gates/benchmark.py`
모듈독스트링 "현재 프로덕션 체크포인트 판단" 참고) 대비 유의하게 악화되지
않는지 실측 확인.

## 방법론 재설계 (2026-08-06, Stage5 독립감사 발견#2에 대한 수정)

이전 버전은 150일 단일스냅샷(마지막 스텝 한 번만 `gates/benchmark.py::
radiative_diagnostics_from_state`로 post-hoc 재계산)이었다 — 프로덕션 참조값
(`cpdf_maineki`)은 365일 적분+tail-window 평균(32멤버 앙상블)으로 만들어졌는데,
이 벤치마크는 완전히 다른 방법론(짧은 적분+단일스냅샷)으로 만든 값을 그 참조값과
비교하고 있었다 — "qv 시점 문제"(이미 gates/benchmark.py 모듈독스트링에서 해결
불필요로 결론남, 이 파일은 건드리지 않음)와 별개로 이게 진짜 방법론 불일치였다.

이 버전은:
  1. **365일**로 적분한다(`wiki/PROBLEMS.md:680-683`이 이미 "120일 부족->실패"로
     확정한 하한선 대비 충분한 여유 — 그 밑으로 낮추지 않는다. 프로덕션과 동일
     적분일수라 방법론이 최소한 "적분 길이" 축에서는 일치한다).
  2. 로깅 스텝(48스텝=~1일)마다 `dycore.coupled_step.step()`을
     `compute_clear_sky=True`로 불러 **그 스텝 자신의 all-sky/clear-sky OLR/ASR을
     동시에** 얻는다(post-hoc 재계산이 아니라 step() 내부에서 직접 계산 —
     `StepDiagnostics.olr_clear`/`asr_clear`, `dycore/coupled_step.py::step()`
     docstring 참고). 로깅스텝 이외에는 `compute_clear_sky=False`(기본값)라 LW
     밴드루프 2배 비용을 매 스텝 지불하지 않는다(스텝당 +44.7%, 2026-08-06 실측 —
     로깅주기에서만 켜면 평균 오버헤드는 무시할만한 수준).
  3. 마지막 `TAIL_DAYS`일을 tail-window로 잘라 평균한다 — **평탄성 자체를
     코드로 검증**한다(window 앞/뒤 절반 평균차가 절반들의 표준오차 대비
     유의한지 2-sigma 기준으로 판정). 조용히 평균만 내고 끝내지 않는다 — 이전
     실패("day146->150에서도 SW_CRE가 하강 중이었다")를 반복하지 않기 위해
     드리프트가 있으면 결과 JSON에 `tail_drift_detected=True`로 명시적으로
     플래그한다(숨기지 않는다).
  4. **단일 결정론적 멤버**로 실행한다 — 32멤버 앙상블(cpdf_maineki가 쓴 방식)은
     이 벤치마크의 GPU 예산 밖이다. 결과 JSON에 `ensemble_members=1`과
     `caveat`을 명시해 "부분적으로만 프로덕션과 동일 방법론"이라는 한계를
     숨기지 않는다(`gates/benchmark.py::ProductionReference.reference_reliable`
     와 동일한 정직성 원칙).

`gates/benchmark.py::radiative_diagnostics_from_state`/`run_benchmark_snapshot`은
이제 이 스크립트의 주 경로에서 쓰이지 않는다(post-hoc 단발 디버깅용으로만 남음
— `gates/benchmark.py` 모듈독스트링 참고). `judge_completion_criterion_1`은
그대로 재사용한다 — tail-window 평균을 담은 `RadiativeDiagnostics`를 만들어
넘기면 되므로 시그니처 변경이 불필요했다(값 하나짜리 스냅샷이든 tail-평균이든
`RadiativeDiagnostics`는 그냥 4~8개 float 필드 묶음이라 판정 로직 입장에서는
구분이 없다).

Stage3/4 스크립트와 동일 관례(pytest 예산 밖 GPU런, 별도 스크립트+PROGRESS.md
기록, `core/smoke_gate.py`의 SNOWBALL 게이트도 함께 확인해 Stage5가 건드리지
않은 물리 자체가 여전히 건강한지 교차확인).

## cpdf_maineki EKI 재보정 배선 (2026-08-06, 감독 지시)

`cs.Stage3Config(...)`는 이제 `gates/registry.py::M5DEV_SEED`의 `rh_crit`
(0.8103)/`a_cloud`(0.2329) 재보정값을 직접 참조해서 넘긴다(하드코딩 아님 —
registry가 갱신되면 자동 추종). 그러나 cpdf_maineki 4노브 중 `sw_scale`
(1.2035)/`eps_c_high`(0.1059) 2개는 **배선하지 않았다** — 배선 못 하는 게
아니라 배선할 대상이 없다: m6core 복사스킴이 Stage2/3에서 완전히 재설계되며
(`radiation/bands.py`가 kappa/tau_dry 스칼라 대신 밴드별 `BAND*_TAU_*_SCALE`을
씀) 전역 SW 재스케일 노브 자체가 사라졌다(`gates/registry.py::
M6CORE_LINEAGE_MAP`에 두 키 모두 빈 리스트로 기록됨, "이식 누락"이 아니라
"아키텍처 불일치"). 즉 이 벤치마크는 4노브 중 2노브만 재보정 반영한 **부분**
apples-to-apples 비교다 — 완전한 비교는 m6core 자체 EKI 재보정 완료 후에만
가능하다(결과 JSON `caveat_partial_eki`/`eki_unwired_knobs`에도 명시).
"""
from __future__ import annotations

import json
import math
import statistics
import sys
import time

import torch
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.dirname(_HERE)

sys.path.insert(0, _ROOT)

from m6core.core import smoke_gate as _gate
from m6core.core import units as _units
from m6core.dycore import coupled_step as cs
from m6core.gates import benchmark as bm
from m6core.gates import registry as _registry

#: cpdf_maineki EKI 재보정 노브 배선(2026-08-06, 감독 지시).
#: `gates/registry.py::M5DEV_SEED`/`M6CORE_LINEAGE_MAP`이 이미 확인한 대로 4개
#: 재보정 노브 중 2개만 m6core에 실제 대응 위치가 있다:
#:   - a_cloud(재보정 0.2329)   -> m6core.clouds.coupling.CLOUD_ALBEDO_DEFAULT
#:                                 (=Stage3Config.cloud_albedo)
#:   - rh_crit(재보정 0.8103)   -> m6core.clouds.closure.RH_CRIT_DEFAULT
#:                                 (=Stage3Config.rh_crit)
#: 이 두 값은 하드코딩하지 않고 registry에서 직접 읽는다 — registry 값이 나중에
#: 갱신되면 이 벤치마크도 자동으로 따라가게 하기 위함(순환임포트 없음, 직접 확인:
#: `gates/registry.py`는 `dycore`를 임포트하지 않는다).
#:
#: sw_scale(재보정 1.2035)와 eps_c_high(재보정 0.1059)는 **배선하지 않는다** —
#: `M6CORE_LINEAGE_MAP`에 빈 리스트로 기록된 대로, m6core의 복사스킴이 Stage2/3
#: 에서 완전히 재설계되며(`radiation/bands.py`가 kappa/tau_dry 스칼라 대신
#: 밴드별 BAND*_TAU_*_SCALE을 씀) 이 두 값이 갈 수 있는 코드 위치 자체가 없다.
#: "이식 누락"이 아니라 "아키텍처가 달라져서 대응이 성립 안 함"이다 — 자세한 근거는
#: `gates/registry.py::M6CORE_LINEAGE_MAP`의 sw_scale/eps_c_high 주석 참고.
#: 즉 아래 벤치마크는 4노브 중 2노브만 재보정 반영한 "부분 apples-to-apples"이고,
#: 완전한 비교는 m6core 자체 EKI 재보정이 끝나야 가능하다(숨기지 않고 결과 JSON
#: `caveat_partial_eki`/`unwired_knobs`에도 명시).
_RH_CRIT_EKI = _registry.M5DEV_SEED["rh_crit"].value
_A_CLOUD_EKI = _registry.M5DEV_SEED["a_cloud"].value

#: tail-window 길이[일] — `wiki/PROBLEMS.md:680-683`이 확정한 120일 하한선과는
#: 별개 축(그건 "총 적분일수" 하한, 이건 "그 중 몇 일을 평균창으로 쓸지").
#: 계획서가 준 범위(60~90일) 중 넉넉한 쪽을 택함 — 정확한 길이보다 아래
#: `_tail_flatness`의 평탄성 자체검증이 더 중요하다는 게 설계 원칙.
TAIL_DAYS = 90.0


def _tail_flatness(values: list, *, label: str) -> dict:
    """window를 앞/뒤 절반으로 나눠 평균차가 표준오차 대비 유의한지 판정한다.

    "조용히 평균만 내지 마라"는 지시에 대한 직접 구현 — `traj_tail`이 실제로는
    아직 하강/상승 중인데 평균만 보고서에 내면 "평형 도달"로 오독될 위험이 있다.
    2-sigma(정규분포 가정 시 약 95% 신뢰수준) 기준: `|back_mean - front_mean|`이
    `2 * sqrt(front_std^2/n_front + back_std^2/n_back)`을 넘으면 "드리프트 감지"로
    표시한다(엄밀한 통계검정이 목적이 아니라, 침묵 없이 판단 근거를 남기는 것이
    목적이라 이 정도 휴리스틱으로 충분하다고 판단).
    """
    n = len(values)
    if n < 4:
        return dict(
            label=label, n=n, front_mean=None, back_mean=None, diff=None, se=None,
            flat=None, detail=f"{label}: n={n} 표본 부족(<4), 평탄성 판정 불가",
        )
    half = n // 2
    front, back = values[:half], values[-half:]
    front_mean = statistics.fmean(front)
    back_mean = statistics.fmean(back)
    front_std = statistics.pstdev(front) if len(front) > 1 else 0.0
    back_std = statistics.pstdev(back) if len(back) > 1 else 0.0
    se = math.sqrt(front_std**2 / len(front) + back_std**2 / len(back))
    diff = back_mean - front_mean
    flat = abs(diff) <= 2.0 * se if se > 0 else abs(diff) < 1e-12
    detail = (
        f"{label}: n={n} front_half_mean={front_mean:.4f} back_half_mean={back_mean:.4f} "
        f"diff={diff:+.4f} se={se:.4f} (|diff|<=2*se -> 평탄) -> "
        f"{'평탄(준평형 진입 가능성)' if flat else 'DRIFT 감지(아직 준평형 아닐 수 있음)'}"
    )
    return dict(label=label, n=n, front_mean=front_mean, back_mean=back_mean, diff=diff, se=se, flat=bool(flat), detail=detail)


def main():
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    cfg = cs.Stage3Config(
        N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64,
        rh_crit=_RH_CRIT_EKI, cloud_albedo=_A_CLOUD_EKI,
    )
    torch.manual_seed(0)
    state = cs.init_state(cfg)

    n_days = 365  # wiki/PROBLEMS.md:680-683 확정 하한선(120일) 대비 충분한 여유,
    # 프로덕션(cpdf_maineki)과 동일 적분일수 — §방법론 재설계 참고. 절대 낮추지 말 것.
    n_steps = int(n_days * 86400.0 / cfg.dt_seconds)
    log_every_steps = 48  # ~1일

    sigma_sb = float(_units.SIGMA_SB_PHYS)
    traj = []
    t0 = time.time()
    for i in range(1, n_steps + 1):
        is_log = (i % log_every_steps == 0) or (i == 1)
        # G = sigma*Ts^4 - OLR(all-sky) — 두 항 다 이 스텝이 실제로 쓴 시점값이어야
        # 하므로, LW 표면원으로 쓰인 "이 스텝 시작 시점의 Ts"(step() 8단계 이전,
        # 아직 갱신 안 된 state.Ts)를 미리 붙잡아둔다(diag.olr과 동일 스텝의 짝).
        ts_before = state.Ts
        state, diag = cs.step(state, cfg, sync_diag=True, compute_clear_sky=is_log)
        if is_log:
            day = state.t_seconds / 86400.0
            # mean(Ts^4)도 diag.olr과 같은 가우스 구적 면적가중 기저여야 한다
            # (무가중 mean에서 가중 olr을 빼면 혼합기저 — 문제A 잔재 교정 2026-08-06,
            # Jensen: mean(Ts^4)!=mean(Ts)^4이므로 "Ts^4 필드의 가중평균"이 정의,
            # PROGRESS.md 해당 항목 참고).
            g_val = sigma_sb * float(state.d.sp.global_mean(ts_before.clamp(min=50.0).pow(4))) - diag.olr
            traj.append(dict(
                day=day, sst_eq=diag.sst_eq, sst_pole=diag.sst_pole,
                olr=diag.olr, asr=diag.asr, olr_clear=diag.olr_clear, asr_clear=diag.asr_clear,
                g=g_val,
            ))
        if i % (log_every_steps * 10) == 0:
            elapsed = time.time() - t0
            day_now = state.t_seconds / 86400.0
            print(f"[stage5_benchmark] step {i}/{n_steps} day={day_now:.1f} elapsed={elapsed:.1f}s", flush=True)

    elapsed = time.time() - t0
    print(f"[stage5_benchmark] integration done: {n_steps} steps, {elapsed:.1f}s, dev={dev}", flush=True)

    # 1) SNOWBALL 게이트 — Stage5가 건드리지 않은 물리 자체가 여전히 건강한지 확인
    verdict = _gate.judge_snowball(traj)
    print(f"[stage5_benchmark] SNOWBALL verdict: {verdict}", flush=True)

    # 2) tail-window 추출 + 평탄성 자체검증(조용히 평균만 내지 않는다)
    tail_entries = [e for e in traj if e["day"] >= (n_days - TAIL_DAYS)]
    olr_tail = [e["olr"] for e in tail_entries]
    asr_tail = [e["asr"] for e in tail_entries]
    olr_clear_tail = [e["olr_clear"] for e in tail_entries]
    asr_clear_tail = [e["asr_clear"] for e in tail_entries]
    g_tail = [e["g"] for e in tail_entries]

    flatness = {
        "olr": _tail_flatness(olr_tail, label="OLR(all-sky)"),
        "asr": _tail_flatness(asr_tail, label="ASR(all-sky)"),
        "olr_clear": _tail_flatness(olr_clear_tail, label="OLR_clear"),
        "asr_clear": _tail_flatness(asr_clear_tail, label="ASR_clear"),
        "g": _tail_flatness(g_tail, label="G"),
    }
    for name, f in flatness.items():
        print(f"[stage5_benchmark] tail flatness[{name}]: {f['detail']}", flush=True)
    tail_drift_detected = any(f["flat"] is False for f in flatness.values())
    if tail_drift_detected:
        print("[stage5_benchmark] WARNING: tail-window에서 유의한 드리프트 감지됨 — "
              "아래 tail-window 평균은 아직 준평형이 아닐 수 있는 상태에서 낸 값이다.", flush=True)

    # 3) tail-window 평균 -> RadiativeDiagnostics(스텝별 값 평균, raw olr/asr/
    # olr_clear/asr_clear는 traj에 남겨 사후 재계산/분산진단 가능하게 둠)
    olr_mean = statistics.fmean(olr_tail) if olr_tail else float("nan")
    asr_mean = statistics.fmean(asr_tail) if asr_tail else float("nan")
    olr_clear_mean = statistics.fmean(olr_clear_tail) if olr_clear_tail else float("nan")
    asr_clear_mean = statistics.fmean(asr_clear_tail) if asr_clear_tail else float("nan")
    g_mean = statistics.fmean(g_tail) if g_tail else float("nan")
    sw_cre_tail_mean = asr_mean - asr_clear_mean
    lw_cre_tail_mean = olr_clear_mean - olr_mean

    tail_diag = bm.RadiativeDiagnostics(
        g=g_mean, olr_allsky=olr_mean, olr_clear=olr_clear_mean,
        asr_allsky=asr_mean, asr_clear=asr_clear_mean,
        sw_cre=sw_cre_tail_mean, lw_cre=lw_cre_tail_mean,
        mean_cloud_fraction=float("nan"),  # tail-window 경로에서는 별도 추적 안 함(범위 밖)
    )
    print(f"[stage5_benchmark] tail-window({TAIL_DAYS:.0f}d, n={len(tail_entries)}) "
          f"radiative diagnostics: {tail_diag}", flush=True)

    # 4) §완료판정기준 1 판정 — 단일스냅샷이 아니라 tail-window 평균 diag로.
    # judge_completion_criterion_1은 RadiativeDiagnostics 하나를 받는 순수함수라
    # 시그니처 변경 없이 그대로 재사용(값의 출처가 post-hoc 스냅샷이든 tail-평균
    # 이든 판정 로직 입장에서는 구분이 없음 — gates/benchmark.py 편집 불필요,
    # `judge_completion_criterion_1`/`RadiativeDiagnostics`는 grep으로 다른 호출부
    # 없음을 확인했으므로 여기서 안전하게 재사용).
    comparisons = bm.judge_completion_criterion_1(tail_diag)
    for name, comp in comparisons.items():
        print(f"[stage5_benchmark] criterion1[{name}]: {comp.detail}", flush=True)

    result = dict(
        n_days=n_days,
        n_steps=n_steps,
        elapsed_s=elapsed,
        dev=dev,
        ensemble_members=1,
        caveat="single deterministic member, production reference used 32-member ensemble",
        eki_wired_knobs=dict(rh_crit=_RH_CRIT_EKI, a_cloud=_A_CLOUD_EKI),
        eki_unwired_knobs=["sw_scale", "eps_c_high"],
        caveat_partial_eki=(
            "cpdf_maineki EKI 재보정 4노브(sw_scale/a_cloud/rh_crit/eps_c_high) 중 "
            "rh_crit/a_cloud 2개만 이 벤치마크에 배선됨(Stage3Config.rh_crit/"
            "cloud_albedo). sw_scale/eps_c_high는 m6core 아키텍처에 대응 위치가 "
            "없어 배선 불가(구조적으로 다른 복사스킴 — bands.py가 밴드별 "
            "BAND*_TAU_*_SCALE을 쓰고 전역 SW 재스케일 노브가 없음, 상세 근거는 "
            "gates/registry.py::M6CORE_LINEAGE_MAP의 sw_scale/eps_c_high 항목 참고). "
            "즉 이 결과는 '부분' apples-to-apples 비교이고, 완전한 비교는 m6core "
            "자체 EKI 재보정 완료 후에만 가능하다."
        ),
        tail_window_days=TAIL_DAYS,
        tail_window_n=len(tail_entries),
        tail_flatness=flatness,
        tail_drift_detected=bool(tail_drift_detected),
        snowball_verdict=dict(
            flag=verdict.flag,
            sst_eq_min=verdict.sst_eq_min,
            sst_pole_min=verdict.sst_pole_min,
            rebound_detected=verdict.rebound_detected,
            is_snowball=verdict.is_snowball,
            detail=verdict.detail,
        ),
        radiative_diagnostics_tail_mean=dict(
            g=tail_diag.g, olr_allsky=tail_diag.olr_allsky, olr_clear=tail_diag.olr_clear,
            asr_allsky=tail_diag.asr_allsky, asr_clear=tail_diag.asr_clear,
            sw_cre=tail_diag.sw_cre, lw_cre=tail_diag.lw_cre,
        ),
        criterion1=dict(
            (name, dict(
                m6core_value=c.m6core_value, reference_value=c.reference_value,
                obs_target=c.obs_target, worse=c.worse,
                reference_reliable=c.reference_reliable, detail=c.detail,
            ))
            for name, c in comparisons.items()
        ),
        traj_tail=traj[-5:],
    )
    with open(_os.path.join(_HERE, "stage5_benchmark_result.json"), "w") as f:
        json.dump(result, f, indent=2)
    print("[stage5_benchmark] result saved to scripts/stage5_benchmark_result.json", flush=True)


if __name__ == "__main__":
    main()
