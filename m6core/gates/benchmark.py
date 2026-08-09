"""gates/benchmark.py — 완료판정용 비교벤치마크.

계획서(모듈 아키텍처): "gates/benchmark.py — **완료판정용**: 현재 프로덕션
체크포인트 대비 비교 벤치마크(신설)." §완료판정기준 1: "`gates/benchmark.py`에서
현재 프로덕션 체크포인트와 동일 조건... 비교했을 때, G/OLR_clear/SW_CRE/LW_CRE
중 어느 것도 기존 대비 유의하게 악화되지 않음."

## 현재 프로덕션 체크포인트 판단 (작업 지시 — "직접 판단해서 근거와 함께 명시")

두 후보를 실제로 대조했다:

1. `p19_HH9FIX2_ckpt_final.pt`(2026-08-04) — REGISTRY.md의 G/OLR_clear 행이
   인용하는 3D ckpt 스냅샷 시대(HH-5/HH-6), kappa=27.239/tau_dry=3.5/kwv_win=0.4,
   rh_crit=0.909/sw_scale=1.263/a_cloud=0.286.
2. `p19_CPDF1_ckpt_final.pt`(2026-08-05, day 시각 12:02) — 구름폐쇄식을
   Sundqvist(1978)에서 Smith(1990) 삼각PDF로 **구조교체**해 "과포화 계단"
   결함(Csat 25~38%->0.0%)을 해소한 코드수정 **이후** 체크포인트. 이후
   `cpdf_reeki`->`cpdf_maineki`(8멤버x4iter x365일) EKI 재보정이 이 체크포인트
   계열에서 이어져 `a_cloud=0.2329/rh_crit=0.8103/eps_c_high=0.1059/
   sw_scale=1.2035`를 "production 값으로 확정 갱신"했다(`wiki/PROBLEMS.md`
   "⑧cpdf_maineki 본탐색 + 최종채택 판정", 2026-08-05).

**판단: `p19_CPDF1_ckpt_final.pt`(+cpdf_maineki 재보정)가 현재 프로덕션이다.**
근거: (a) 시간순으로 더 최신이고 `HH9FIX2_ckpt_final.pt`를 대체했다(HH9FIX2는
CPDF1의 "수정 전 상태"로 REGISTRY.md/PROBLEMS.md에 명시적으로 언급됨). (b) CPDF1이
해소한 결함(과포화 계단)은 이 계획서 §완료판정기준 2번이 정확히 추적하는 지표
(Csat%)의 원인 결함이다 — 즉 "완료판정"이라는 이 작업의 목적 자체가 CPDF1 이후
상태를 기준으로 삼을 것을 요구한다. (c) `a_cloud`/`rh_crit`/`eps_c_high`/`sw_scale`
4개 자유변수가 CPDF1 계열에서 재보정된 값으로 REGISTRY.md에 "확정 갱신" 문구와
함께 등재돼 있다 — HH9FIX2 시대 값(rh_crit=0.909 등)은 이제 진부화됐다.

**단, 정직한 한계**: G/OLR_clear는 `cpdf_maineki` 라운드가 재측정하지 않았다 —
REGISTRY.md 어디에도 "CPDF1+cpdf_maineki 노브 조합에서 G/OLR_clear를 동시 실측"한
단일 기록이 없다(SW_CRE/LW_CRE는 cpdf_maineki it3에서 32멤버 실측됐지만, G/OLR_clear
행 자체는 여전히 HH-5/HH-6 시대 스냅샷 값을 인용한다). 이 모듈은 이 이질성을
숨기지 않고 `ProductionReference.note`에 그대로 남긴다 — G/OLR_clear 비교는
"참고용, 완전히 동일 조건 아님"이라는 caveat 하에서만 쓴다.

## 판정 로직 설계: "값 크기 비교"가 아니라 "관측목표로부터의 이탈 비교"

G/OLR_clear/SW_CRE/LW_CRE는 전부 지구 관측치 대비 편차로 그 의미가 정의되는
지표다(REGISTRY.md 자신이 매 행마다 지구 관측값을 명시). 그래서 "악화"를
`|m6core - obs_target|`이 `|기존프로덕션 - obs_target|`보다 유의하게(허용오차
이상) 커지는 것으로 정의한다 — 단순히 m6core 값이 기존값과 다르다고 악화로
치면, 관측목표에 더 가까워지는 개선까지 "악화"로 오판할 위험이 있다.

## 실측 파이프라인: 왜 새 물리를 만들지 않고 기존 8개 모듈을 "두 번 호출"하는가

`dycore/coupled_step.py::step()`은 이미 검증된 8개 모듈을 매 스텝 배선하지만,
그 결과(`StepDiagnostics`)에는 all-sky OLR/ASR만 있고 청천(clear-sky) 대응값이
없다 — CRE(구름복사강제)는 원리적으로 "같은 대기 상태에서 구름을 껐을 때"와
"구름을 켰을 때"를 **한 스냅샷에서 두 번** 복사계산해야 나오는 진단량이라,
`StepDiagnostics`에 필드 하나를 더 두는 것만으로는 못 만든다(시계열 내내 두
번째 복사패스를 상시 계산하면 스텝비용이 커진다 — Stage4/5가 아직 손대지 않은
성능 이슈, PROGRESS.md Stage4 (g)#7 참고). 그래서 이 모듈은 `dycore/
coupled_step.py`를 **편집하지 않고**(작업 경계: gates/·eki/ 디렉토리에만 쓰기),
그 파일이 이미 쓰는 것과 동일한 공개 함수(`radiation/bands.py`,
`clouds/closure.py`, `clouds/coupling.py`, `moist/thermo.py`, `moist/transport.py`)
를 가져와 **스냅샷 시점에만** 두 번째(구름강제=0) 복사패스를 추가로 계산한다 —
이미 108+18개 테스트로 검증된 물리를 다시 쓰는 게 아니라 다시 **호출**하는
것이므로, `coupled_step.py::step()`의 7단계(복사) 로직과 한 줄씩 대응되게
작성해 드리프트 위험을 최소화했다(주석에 대응 단계 번호를 명시).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import torch

from ..clouds import closure as _closure
from ..clouds import coupling as _coupling
from ..core import units as _units
from ..dycore import coupled_step as _cs
from ..moist import thermo as _thermo
from ..moist import transport as _transport
from ..ocean_ice import seaice as _seaice
from ..radiation import bands as _bands
from ..surface import diurnal as _diurnal
from ..surface import seasonal as _seasonal

__all__ = [
    "RadiativeDiagnostics",
    "radiative_diagnostics_from_state",
    "run_benchmark_snapshot",
    "ProductionReference",
    "PRODUCTION_HH9FIX2",
    "PRODUCTION_CPDF1_CPDF_MAINEKI",
    "OBS_TARGETS",
    "MetricComparison",
    "compare_metric",
    "judge_completion_criterion_1",
]


# ---------------------------------------------------------------------------
# 청천(clear-sky) 대응 복사 진단 — coupled_step.py 7단계와 1:1 대응
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RadiativeDiagnostics:
    g: float  # sigma*Ts^4 - OLR(all-sky), 면적가중 전지구평균 [W/m^2]
    olr_allsky: float
    olr_clear: float
    asr_allsky: float
    asr_clear: float
    sw_cre: float  # asr_allsky - asr_clear (구름의 SW 순effect, 통상 음수)
    lw_cre: float  # olr_clear - olr_allsky (구름의 LW 순effect, 통상 양수)
    mean_cloud_fraction: float


def _lw_pass(
    cf_field: torch.Tensor,
    dry_shape: torch.Tensor,
    h2o_shape: torch.Tensor,
    bands4,
    B_layer: torch.Tensor,
    Ts_clamped: torch.Tensor,
    L: int,
) -> torch.Tensor:
    """`coupled_step.step()` 7단계 LW 루프의 재현 — `cf_field`만 다르게 넣어
    all-sky/clear-sky 양쪽에 재사용한다(clear-sky는 `cf_field=0`으로 호출).
    올림픽(밴드) 루프·상하향 재귀 구조는 원본과 한 줄씩 대응(변수명도 통일)."""
    shape_ji = tuple(Ts_clamped.shape)
    dtype, device = Ts_clamped.dtype, Ts_clamped.device
    olr_total = torch.zeros(shape_ji, dtype=dtype, device=device)

    for band in bands4:
        tr_clear = _bands.band_transmission(band, dry_shape, h2o_shape)
        tr_eff = (tr_clear * (1.0 - _cs.EPSILON_C_DEFAULT * cf_field)).clamp(min=1e-9, max=1.0)
        Bb = band.frac * B_layer

        Dd = torch.zeros((L + 1,) + shape_ji, dtype=dtype, device=device)
        for k in range(L):
            Dd[k + 1] = Dd[k] * tr_eff[k] + Bb[k] * (1.0 - tr_eff[k])

        Uu = torch.zeros((L + 1,) + shape_ji, dtype=dtype, device=device)
        Uu[L] = band.frac * _units.SIGMA_SB_PHYS * Ts_clamped**4
        for k in range(L - 1, -1, -1):
            Uu[k] = Uu[k + 1] * tr_eff[k] + Bb[k] * (1.0 - tr_eff[k])

        olr_total = olr_total + Uu[0]

    return olr_total


def radiative_diagnostics_from_state(state: "_cs.Stage3State", cfg: "_cs.Stage3Config") -> RadiativeDiagnostics:
    """상태 스냅샷 하나에서 G/OLR_clear/SW_CRE/LW_CRE를 계산한다.

    `coupled_step.step()`의 3/5/6/7단계(그리드진단/습윤진단/구름폐쇄/복사) 수식을
    재사용하되, **`state.qv`를 그대로 쓴다(4단계 트레이서수송 재실행 없음)**.

    ⚠️미해결(2026-08-06, Stage5 독립감사에서 발견, 감독이 시도했던 수정을
    되돌림): 이 함수의 이전 docstring은 "3/5/6/7단계를 coupled_step과 동일하게
    재현한다"고 주장했으나, `coupled_step.step()`의 실제 5단계는 `qv=tr.qv`
    (4단계 트레이서수송 직후, 그 스텝 안에서만 존재하는 transient 값)를 쓰고
    이 함수는 `state.qv`(그 스텝이 끝난 뒤 응결·대류조정까지 반영된 최종값)를
    쓴다 — 동일 state에서 step()의 `diag.olr`과 비교하면 5% 안팎 차이가 실측된다.
    **감독이 4단계(트레이서수송)를 이 함수 안에서 재실행해 `tr.qv`를 재현하는
    수정을 시도했으나, 검증 중 그 자체도 물리적으로 의심스럽다는 것을 발견해
    되돌렸다** — `state.qv`(이미 응결·대류조정까지 끝난 최종 프로그노스틱 변수)에
    대고 트레이서수송을 한 번 더 돌리는 것은 "현재 상태의 순간진단"이 아니라
    "가상의 다음 스텝 일부"를 만드는 것이라 오히려 더 부정확할 수 있다(재추가한
    수정도 diag.olr 차이를 줄이지 못했다 — 18.4 W/m²로 오히려 근소 증가, 실측
    확인됨). 즉 "state.qv 그대로 쓰기"(현재 코드)와 "4단계 재실행"(되돌려진 시도)
    둘 다 이 함수가 애초에 어떤 시점의 qv를 의미해야 하는지 architecturally
    불명확한 상태에서 나온 임시방편이다. **진짜 해법은 이 함수를 완전히 별개로
    재계산하는 대신, 실제 적분 루프 안에서 매 스텝 all-sky(이미 `StepDiagnostics.
    olr/asr`로 존재)와 clear-sky(cf=0)를 동시에 계산해 tail-window로 평균하는
    것**(Stage5 감사 발견#2, 150일 단일스냅샷 vs 프로덕션 365일 32멤버 tail평균
    방법론 불일치와 근본원인이 같다) — 다음 세션 재설계 필요, 지금 이 함수를
    조금 고치는 걸로는 해결 안 됨.
    """
    d = state.d
    sp = d.sp
    L = cfg.L

    # ---- 3) 그리드 진단량 (coupled_step 3단계와 동일) ----
    zg, dg, Tg, lnps_g, u, v = d.to_grid()
    ps = d.ps_of(lnps_g)
    qx, qy = sp.grad_grid(d.q)
    vgradq = u * qx.unsqueeze(0) + v * qy.unsqueeze(0)
    Cdot = _transport.vertical_mass_flux(d.dsig, d.sigh, ps, dg, vgradq)
    omega_mid = 0.5 * (Cdot[:-1] + Cdot[1:])
    dp = d._ds * ps.unsqueeze(0)
    p_mid = d.sig.view(L, 1, 1) * ps.unsqueeze(0)

    # ---- 5) 습윤열역학 진단 (coupled_step 5단계와 동일, qv는 상태 스냅샷 그대로
    # — 위 경고 참고, 이게 정답인지 자체가 미해결) ----
    qv = state.qv
    qsat_val = _thermo.qsat(Tg, p_mid).qsat.clamp(min=1e-8)
    rh = (qv / qsat_val).clamp(max=1.5)
    qc_diag = (qv - qsat_val).clamp(min=0.0)
    ice_frac = _thermo.ice_fraction(Tg)
    ql = qc_diag * (1.0 - ice_frac)
    qi = qc_diag * ice_frac

    # ---- 6) 구름폐쇄 (coupled_step 6단계와 동일) ----
    cloud = _closure.cloud_fraction(rh, ql, qi, omega_mid, rh_crit=cfg.rh_crit)
    cf = cloud.cf.clamp(0.0, 1.0)
    c_col = cf.max(dim=0).values
    cf_zero = torch.zeros_like(cf)
    c_col_zero = torch.zeros_like(c_col)

    # ---- 7) 복사: LW 두 번(all-sky/clear-sky) + SW 두 번 ----
    dry_shape = _bands.dry_optical_depth_profile(d.sigh, _cs.TAU_EXP_DEFAULT).view(-1, 1, 1)
    h2o_shape = _bands.h2o_optical_depth_profile(qv, dp, _units.G)
    bands4 = _cs.bands4_from_config(cfg)  # CO2 노브 일관 배선(2026-08-06) — 기본 cfg에서 종전과 byte-identical
    B_layer = _units.SIGMA_SB_PHYS * Tg.clamp(min=50.0) ** 4
    Ts_clamped = state.Ts.clamp(min=50.0)

    olr_allsky = _lw_pass(cf, dry_shape, h2o_shape, bands4, B_layer, Ts_clamped, L)
    olr_clear = _lw_pass(cf_zero, dry_shape, h2o_shape, bands4, B_layer, Ts_clamped, L)

    # Phase 0 교육노브 일관 배선(2026-08-06, coupled_step.step()의 소비 지점과 동일
    # 규약 — 기본 cfg에서는 전부 종전과 byte-identical, cfg 주석 참조).
    effective_surf = (
        _seaice.effective_surface_fields(
            state.surf, state.h_ice, ice_albedo=cfg.ice_albedo, ocean_albedo=cfg.ocean_albedo
        )
        if cfg.ice_enabled
        else state.surf
    )
    decl = _seasonal.declination(
        torch.tensor(state.t_seconds, dtype=cfg.dtype, device=cfg.dev),
        t_year_s=cfg.t_year_s,
        obliquity_deg=cfg.obliquity_deg,
    )
    sw_toa = _diurnal.insolation_toa(
        sp.lat, sp.lon, state.t_seconds, decl, cfg.s0_toa, t_day_s=cfg.t_day_s
    )
    if cfg.eccentricity != 0.0:
        sw_toa = sw_toa * _seasonal.orbital_distance_factor(
            state.t_seconds, cfg.eccentricity, cfg.perihelion_doy, t_year_s=cfg.t_year_s
        )

    sw_all = _coupling.surface_shortwave(
        sw_toa, c_col, cloud_albedo=cfg.cloud_albedo, surface_albedo=effective_surf.albedo
    )
    sw_clear = _coupling.surface_shortwave(
        sw_toa, c_col_zero, cloud_albedo=cfg.cloud_albedo, surface_albedo=effective_surf.albedo
    )

    olr_allsky_m = float(sp.global_mean(olr_allsky))
    olr_clear_m = float(sp.global_mean(olr_clear))
    asr_allsky_m = float(sp.global_mean(sw_all.toa_absorbed_total))
    asr_clear_m = float(sp.global_mean(sw_clear.toa_absorbed_total))
    g_field = _units.SIGMA_SB_PHYS * Ts_clamped**4 - olr_allsky
    g_m = float(sp.global_mean(g_field))
    mean_cf = float(sp.global_mean(c_col))

    return RadiativeDiagnostics(
        g=g_m,
        olr_allsky=olr_allsky_m,
        olr_clear=olr_clear_m,
        asr_allsky=asr_allsky_m,
        asr_clear=asr_clear_m,
        sw_cre=asr_allsky_m - asr_clear_m,
        lw_cre=olr_clear_m - olr_allsky_m,
        mean_cloud_fraction=mean_cf,
    )


def run_benchmark_snapshot(
    cfg: Optional["_cs.Stage3Config"] = None,
    *,
    n_days: float = 100.0,
    seed: int = 0,
    progress_every: Optional[int] = None,
) -> Tuple[RadiativeDiagnostics, "_cs.Stage3State"]:
    """`dycore.coupled_step`의 공개 API(`init_state`/`step`)만 사용해 짧은 적분을
    돌리고 마지막 상태에서 `radiative_diagnostics_from_state`를 계산한다.

    `coupled_step.py`를 편집하지 않고 읽기 전용으로 호출만 한다(작업 경계 준수).
    """
    if cfg is None:
        cfg = _cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)
    torch.manual_seed(seed)
    state = _cs.init_state(cfg)
    n_steps = int(n_days * 86400.0 / cfg.dt_seconds)
    for i in range(n_steps):
        state, _diag = _cs.step(state, cfg)
        if progress_every and (i + 1) % progress_every == 0:
            print(f"[benchmark] step {i + 1}/{n_steps} (day {(i + 1) * cfg.dt_seconds / 86400.0:.1f})")
    diag = radiative_diagnostics_from_state(state, cfg)
    return diag, state


# ---------------------------------------------------------------------------
# 현재 프로덕션(m5dev) 참조값 — 모듈독스트링 "현재 프로덕션 체크포인트 판단" 참고
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProductionReference:
    label: str
    checkpoint: str
    g: Optional[float]
    olr_clear: Optional[float]
    sw_cre: Optional[float]
    lw_cre: Optional[float]
    note: str


PRODUCTION_HH9FIX2 = ProductionReference(
    label="HH9FIX2 시대(2026-08-04, CPDF1 이전 — 참고용, 현재 프로덕션 아님)",
    checkpoint="p19_HH9FIX2_ckpt_final.pt",
    g=171.0,
    olr_clear=237.6,
    sw_cre=None,
    lw_cre=None,
    note=(
        "HH-5/HH-6 3D ckpt 스냅샷(kappa=27.239/tau_dry=3.5/kwv_win=0.4, "
        "rh_crit=0.909/sw_scale=1.263/a_cloud=0.286). CPDF1 구름폐쇄식 구조교체 "
        "(Csat 25~38%->0.0%) 이전 값이라 '현재 프로덕션' 판정에서는 배경 참고용으로만 쓴다."
    ),
)

PRODUCTION_CPDF1_CPDF_MAINEKI = ProductionReference(
    label="CPDF1+cpdf_maineki 시대(2026-08-05, 현재 프로덕션 — 이 비교벤치마크의 기준)",
    checkpoint="p19_CPDF1_ckpt_final.pt (base) + cpdf_maineki it3 노브 갱신",
    g=171.0,  # G 자체는 cpdf_maineki 라운드에서 재측정 안 됨 — 이전 시대값 참고 이월
    olr_clear=237.6,  # 상동
    sw_cre=-25.54,
    lw_cre=12.99,
    note=(
        "a_cloud=0.2329/rh_crit=0.8103/eps_c_high=0.1059/sw_scale=1.2035(cpdf_maineki "
        "it3 채택). SW_CRE/LW_CRE는 32멤버 실측 재확인됨(365일, tail필터). G/OLR_clear는 "
        "이 정확한 4노브 조합에서 REGISTRY.md가 재측정한 기록이 없어 HH9FIX2 시대값을 "
        "그대로 이월 — G/OLR_clear 비교는 참고용(이질적 측정시점 조합)이라는 caveat 필수."
    ),
)

#: 지구 관측값(REGISTRY.md가 인용하는 것과 동일 문헌).
OBS_TARGETS: Dict[str, float] = {
    "g": 151.0,  # Trenberth, Fasullo & Kiehl(2009), BAMS — Earth's Global Energy Budget, ~150~152
    "olr_clear": 264.5,  # Kiehl & Trenberth(1997), BAMS
    "sw_cre": -45.5,  # CERES EBAF 전지구평균 SW CRE ~-45.7~-45.8(Loeb et al. 2018 Ed4.0;
    # Liu et al. 2021 SimCloud 관측목표 -45.8)로 통일 — 2026-08-06 구름계수 4차 재보정에서
    # 기존 -45.0(코드) vs -45.5(wiki §M-4·3차 재보정 목표) 문서-코드 불일치를 CERES 근거로
    # -45.5 단일화(REFERENCES.md §6.3 불일치 항목 해소). 이전 주석: "cpdf_maineki 목표
    # (Trenberth류 전지구평균 SW CRE 근방)" — 단일 문헌 미특정 상태였음.
    "lw_cre": 27.0,  # cpdf_maineki 목표(상동, LW CRE 근방)
}


# ---------------------------------------------------------------------------
# §완료판정기준 1 판정 로직
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MetricComparison:
    metric: str
    m6core_value: Optional[float]
    reference_value: Optional[float]
    obs_target: Optional[float]
    tolerance: float
    worse: Optional[bool]
    reference_reliable: bool
    detail: str


def compare_metric(
    metric: str,
    m6core_value: Optional[float],
    reference_value: Optional[float],
    obs_target: Optional[float],
    *,
    tolerance: float = 0.05,
    reference_reliable: bool = True,
) -> MetricComparison:
    """"기존 대비 유의하게 악화"를 관측목표로부터의 이탈 변화로 판정한다.

    `|m6core - obs_target|`이 `|reference - obs_target| * (1+tolerance)`를
    넘으면 "악화". 값 중 하나라도 없으면(None) 판정 불가(None)를 반환 —
    추측으로 채우지 않는다(이 프로젝트 전체의 감사 규율).
    """
    if m6core_value is None or reference_value is None or obs_target is None:
        return MetricComparison(
            metric, m6core_value, reference_value, obs_target, tolerance, None, reference_reliable,
            f"{metric}: 값 부재로 판정 불가(m6core={m6core_value!r}, ref={reference_value!r}, obs={obs_target!r})",
        )
    d_m6 = abs(m6core_value - obs_target)
    d_ref = abs(reference_value - obs_target)
    threshold = d_ref * (1.0 + tolerance)
    worse = d_m6 > threshold and (d_m6 - d_ref) > 1e-9
    detail = (
        f"{metric}: m6core={m6core_value:.3f} (|Δobs|={d_m6:.3f}) vs 기존프로덕션="
        f"{reference_value:.3f} (|Δobs|={d_ref:.3f}, obs={obs_target:.3f}) tol={tolerance:.0%} "
        f"-> {'악화' if worse else '악화아님(동등 또는 개선)'}"
        + ("" if reference_reliable else " [주의: 참조값 신뢰도 낮음, caveat 참고]")
    )
    return MetricComparison(metric, m6core_value, reference_value, obs_target, tolerance, worse, reference_reliable, detail)


def judge_completion_criterion_1(
    diag: RadiativeDiagnostics,
    reference: ProductionReference = PRODUCTION_CPDF1_CPDF_MAINEKI,
    *,
    tolerance: float = 0.05,
) -> Dict[str, MetricComparison]:
    """§완료판정기준 1: G/OLR_clear/SW_CRE/LW_CRE 각각의 "악화 여부" 딕셔너리.

    G/OLR_clear는 `reference`가 이질적 시대값을 이월한 것이라 `reference_reliable=
    False`로 표시 — 호출자는 이 두 지표의 판정을 "참고"로만 다뤄야 한다.
    """
    return {
        "g": compare_metric("G", diag.g, reference.g, OBS_TARGETS["g"], tolerance=tolerance, reference_reliable=False),
        "olr_clear": compare_metric(
            "OLR_clear", diag.olr_clear, reference.olr_clear, OBS_TARGETS["olr_clear"],
            tolerance=tolerance, reference_reliable=False,
        ),
        "sw_cre": compare_metric(
            "SW_CRE", diag.sw_cre, reference.sw_cre, OBS_TARGETS["sw_cre"], tolerance=tolerance, reference_reliable=True
        ),
        "lw_cre": compare_metric(
            "LW_CRE", diag.lw_cre, reference.lw_cre, OBS_TARGETS["lw_cre"], tolerance=tolerance, reference_reliable=True
        ),
    }
