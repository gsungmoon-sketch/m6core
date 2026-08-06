"""radiation/column_rce.py — 단일칼럼 복사-대류평형(RCE) 서러게이트.

계획서(모듈 아키텍처): "radiation/column_rce.py — 단일칼럼 서러게이트(빌드 1단계
핵심 도구, 신설)". Stage 1 지시(오케스트레이터): "동역학(수평이류) 없이, 연직
sigma레벨 격자 위에서 복사+구름폐쇄+습윤열역학만으로 시간적분해서 평형온도
프로파일을 구하는 최소 모델. core/units.py의 SI 상수만 쓰고(무차원 상수 재도입
금지), core/tags.py로 이 모듈이 쓰는 자유변수를 ③FREE로 태깅해라."

이 모듈은 `radiation/bands.py`(dry/water 분리 밴드) + `clouds/closure.py`(미분가능
구름폐쇄) + `clouds/coupling.py`(구름-지표 SW 차폐순서) + `moist/thermo.py`
(C-C qsat, 물/얼음 분기)를 하나의 시간적분 루프로 묶는다. **동역학코어 없음** —
연직 1차원, 수평이류/코리올리/기압경도 전부 없음(Stage 2 몫).

설계상 단순화(명시적으로 인정, Stage 3+에서 재검토 대상):
  - 지표는 별도 슬랩이 아니라 **최하층 대기 레이어(k=L-1)와 온도를 공유**한다
    (surface/land.py 같은 지표 모듈이 아직 없음 — Stage 3에서 편입 예정).
  - SW는 대기 흡수 없이 구름+지표에서만 상호작용(`clouds/coupling.py`) — 대기
    SW 흡수 프로파일은 Stage 1 범위 밖.
  - 대류조정(convective adjustment)이 없다 — `moist/convect.py`는 이번 라운드
    과제에 포함되지 않았음(계획서 모듈 아키텍처상 별도 항목). 이 모델은 "복사-습윤
    평형"이며, 검증기준(TOA/지표 에너지수지 W/m² 수렴)은 대류조정 유무와 무관하게
    성립한다(에너지보존은 방사+습윤 물리만으로도 폐합됨) — 다만 연직 프로파일의
    사실감(대류권 감률)은 이 Stage에서 보장하지 않는다는 한계를 명시.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

import torch

from ..clouds import closure as _closure
from ..clouds import coupling as _coupling
from ..core import units as _units
from ..core.tags import ConstSource, ConstStatus, const, verify_all_tagged
from ..moist import thermo as _thermo
from . import bands as _bands

__all__ = [
    "ColumnConfig",
    "ColumnState",
    "StepDiagnostics",
    "build_sigma_grid",
    "step",
    "integrate",
]


# ---------------------------------------------------------------------------
# 자유변수/표면플럭스 상수 — 전부 core/tags.py로 강제 태깅. 표면 교환계수는
# STAGE0_BASELINE.md '표면 플럭스' 행이 "②비교대상, C_D SI 재유도는 ps0 확정 후
# 별도 검증 필요(직접치환 금지)"로 명시한 항목을 그대로 승계 — 여기서는 컬럼
# 모델을 굴리기 위한 잠정값으로만 쓰고, 정식 채택(ADOPTED)은 아니다.
# ---------------------------------------------------------------------------


@const(
    source=ConstSource.FREE,
    ref=(
        "연직 레이어 수(격자 해상도) — 물리상수가 아니라 이산화 설계 선택. "
        "Stage1 검증기준이 요구하는 '격자점 1개 컬럼, 수십~수백 스텝'의 컬럼 방향 "
        "해상도로 20을 채택(성층권~지표 대류권 프로파일을 분해하기에 충분한 최소치)"
    ),
)
def N_LAYERS_DEFAULT():
    return 20


@const(
    source=ConstSource.OBS,
    ref=(
        "표준 해면 공기밀도(ISA 15°C, 1013.25 hPa 관행값) — 표면 벌크 플럭스 "
        "공식의 밀도 인자. STAGE0_BASELINE.md '표면 플럭스' 행이 C_E와 함께 "
        "재검증 대상으로 남긴 계열의 일부이므로 여기서는 잠정값으로만 사용"
    ),
)
def RHO_AIR_SURF():
    return 1.2  # kg/m^3


@const(
    source=ConstSource.FREE,
    ref=(
        "표면 벌크 증발/현열 플럭스의 대표 풍속 — 이 컬럼모델에는 동역학이 없어 "
        "실제 풍속을 계산할 수 없으므로 자유설계값으로 고정(EKI 대상 후보)"
    ),
)
def WIND_SPEED_REF():
    return 5.0  # m/s


@const(
    source=ConstSource.LIT,
    status=ConstStatus.CANDIDATE,
    ref=(
        "벌크 증발 교환계수 C_E — 해양 관행값(~1.3e-3, Large & Pond 1982 계열 "
        "전형치, 2026-08-05 감사에서 '1981'은 운동량플럭스(C_D) 논문 오귀인으로 "
        "정정됨 — 잠열/현열 교환계수 논문은 1982). STAGE0_BASELINE.md '표면 플럭스' "
        "행: 'C_D SI 재유도는 ps0 확정 후 별도 검증 필요(발굴#23, 직접치환 금지) "
        "— 그 전까진 ②비교대상' — 이 값도 동일하게 잠정 승계, source=OBS(검증불필요) "
        "가 아니라 LIT/CANDIDATE(스모크 검증 전 ADOPTED 아님)로 2026-08-05 감사에서 "
        "재분류 — 이전 OBS 태깅은 tags.py 정의상 '즉시 사용 가능'을 뜻해 프로젝트 "
        "자신의 '미검증' 판단과 모순됐음"
    ),
)
def C_E():
    return 1.3e-3


@const(
    source=ConstSource.FREE,
    ref=(
        "스테판-볼츠만 두께지수 TAU_EXP=2 — 2026-08-05 감사에서 'Frierson(2006) "
        "원논문 sigma^2 관행' 인용이 오귀인으로 확인돼 제거됨: 원논문 실제 공식은 "
        "tau=[f_l*sigma+(1-f_l)*sigma^4]*[tau_e+(tau_p-tau_e)sin^2(theta)]로 "
        "선형+4차 혼합·위도의존형이며 순수 sigma^2 단항식이 아니다. m5dev 원본"
        "(spectral_frierson.py)도 이 값에 문헌 인용을 달지 않았다 — 근거 없는 "
        "설계값이므로 LIT가 아니라 FREE로 재분류(문헌 대조 자체가 성립하지 않음)"
    ),
)
def TAU_EXP_DEFAULT():
    return 2.0


@const(
    source=ConstSource.FREE,
    ref=(
        "구름 LW 방출율 epsilon_c — m5dev PROBE-19/M5-4 계열과 동일 성격의 "
        "자유변수(EKI 대상). tr_eff = tr_clear*(1-epsilon_c*cf) 형태로 밴드 "
        "투과율에 곱해짐. **2026-08-06 재보정**: dycore/coupled_step.py 사본과 "
        "동시에 cpdf_maineki 프로덕션 재보정값(0.1325)으로 1차 동기화(LW_CRE 과다 "
        "원인 확정, PROGRESS.md 참고) — 두 사본 비동기화 재발 방지. "
        "**2026-08-06 재보정(2차, 최종)**: SW_CRE/LW_CRE 개별 목표 동시만족 재탐색 "
        "결과(`dycore/coupled_step.py` EPSILON_C_DEFAULT 독스트링 참고)로 0.1277에 "
        "동기화. "
        "**2026-08-06 재보정(3차, 옵션C 이후 재탐색)**: 대류트리거 재설계(옵션C)가 "
        "구름장을 바꿔 2차값이 stale해진 것을 재탐색(150일 tail 기준, 60일 진단은 "
        "이 옵션C 이후 구름장에서 신뢰불가로 판명 - 상세는 dycore/coupled_step.py "
        "EPSILON_C_DEFAULT 독스트링 참고)해 0.3719로 동기화 - 두 사본 비동기화 "
        "재발 방지 원칙 동일 적용. "
        "**2026-08-06 재보정(4차, TOA 폐합 최종)**: 청천 알베도 보정 후 신기준선에서 "
        "frozen-state 오버레이 스윕+편향 보정으로 0.331로 동기화(a_cloud=0.335, "
        "뉴턴 1스텝 재조정 0.385·브래키팅 보간 0.357(EEI 미세조준 0.350 시도 후 "
        "piControl 기준으로 0.357 최종 복귀·TOA 폐합 인증)과 동시 — 상세는 "
        "dycore/coupled_step.py EPSILON_C_DEFAULT 독스트링·PROGRESS.md 4차 재보정 "
        "절 참고) - 두 사본 비동기화 재발 방지 원칙 동일 적용"
    ),
)
def EPSILON_C_DEFAULT():
    return 0.331


@const(
    source=ConstSource.FREE,
    ref=(
        "explicit Euler 안정화용 스텝당 최대 온도변화 클램프 [K] — 물리상수가 "
        "아니라 순수 수치안정화 노브(방법론적 선택). 표면층(최하층, 질량이 가장 "
        "작아 SB T^4 되먹임이 가장 빠른 층)의 explicit 스텝이 dt=반나절~1일 규모 "
        "에서 진동(overshoot)하는 것이 실측으로 확인돼 도입 — semi-implicit "
        "Jacobian solve 대신 쓰는 실용적 CFL류 안전장치이며, Stage2 SI 동역학코어 "
        "(반암시적 Helmholtz solve)로 가면 원리적으로 불필요해질 잠정 조치"
    ),
)
def MAX_DT_PER_STEP_K():
    return 3.0  # K


# ---------------------------------------------------------------------------
# 격자
# ---------------------------------------------------------------------------


def build_sigma_grid(n_layers: int) -> Dict[str, torch.Tensor]:
    """sigma 인터페이스/중간층 격자. sigh[0]=0(TOA), sigh[L]=1(지표)."""
    sigh = torch.linspace(0.0, 1.0, n_layers + 1, dtype=torch.float64)
    sig = 0.5 * (sigh[1:] + sigh[:-1])
    return {"sigh": sigh, "sig": sig}


@dataclass
class ColumnConfig:
    """컬럼 시간적분 설정 — 전부 SI 단위."""

    n_layers: int = N_LAYERS_DEFAULT
    ps: float = _units.P0  # Pa, 지표기압 고정(동역학 없음)
    insolation_geom_factor: float = 0.25  # 구면평균 기하계수(1/4), 순수 기하 상수
    dt_seconds: float = 86400.0  # 1일 스텝
    n_steps: int = 300
    epsilon_c: float = EPSILON_C_DEFAULT
    cloud_albedo: float = _coupling.CLOUD_ALBEDO_DEFAULT
    surface_albedo: float = _coupling.SURFACE_ALBEDO_OCEAN
    rh_crit: float = _closure.RH_CRIT_DEFAULT
    t_init_k: float = 260.0
    qv_init: float = 2.0e-3  # kg/kg
    # --- CO2 농도 노브 (2026-08-06, coupled_step.Stage3Config와 동일 배선 —
    # RCE 대리 경로도 같은 노브를 받아야 사전탐색/본탐색 일관) ---
    co2_ppm: float = _bands.CO2_PPM_REF  # 280.0(기본) → 종전과 byte-identical
    co2_k_band3: Optional[float] = None  # None → bands.K_CO2_BAND3(allsky-cal 0.43)


@dataclass
class ColumnState:
    T: torch.Tensor  # (L,) K
    qv: torch.Tensor  # (L,) kg/kg


@dataclass(frozen=True)
class StepDiagnostics:
    """한 스텝의 진단값 — smoke_gate 스타일로 "왜 이 상태가 나왔는지"를 로그에
    남기기 위한 중간값 전부 포함."""

    olr: float  # W/m^2, TOA 상향 LW
    asr: float  # W/m^2, TOA 순흡수 SW
    surface_absorbed_sw: float
    surface_net_lw: float  # W/m^2, 지표 순 LW(하향-상향)
    column_cloud_fraction: float  # 무차원, random-overlap 컬럼결합
    precip_kg_m2_s: float
    evap_kg_m2_s: float
    mean_rh: float


def _column_cloud_cover(cf_layers: torch.Tensor) -> torch.Tensor:
    """max-overlap 컬럼결합: C = max_k(cf_k).

    random overlap(C=1-prod_k(1-cf_k))은 층수가 많아지면(여기 L=20) 개별 층
    cf가 작아도 곱셈이 누적돼 컬럼운량이 급격히 1에 근접하는 것으로 알려져
    있다(m5dev spectral_frierson.py 주석: "20층, cf=0.2 x10층 -> C=0.89" —
    같은 함정을 이 최소모델에서도 그대로 밟을 뻔했다, 실측으로 확인). 이 재설계는
    max-overlap(Geleyn & Hollingsworth 1979 계열의 반대극단 근사, m5dev가
    'maxrand' 옵션으로 개선했던 방향과 동일 취지)을 채택해 과대운량 인플레이션을
    피한다 — 단일 컬럼이라 연직으로 뚜렷이 분리된 다중 운층 구조를 구분할 근거가
    없으므로, 최댓값(가장 두꺼운 단일 층이 컬럼 SW 차폐를 대표)이 random overlap의
    곱셈 폭주보다 보수적이고 해석 가능한 근사다."""
    return cf_layers.clamp(min=0.0, max=1.0).max()


def step(state: ColumnState, cfg: ColumnConfig) -> "tuple[ColumnState, StepDiagnostics]":
    """한 시간스텝 전진(explicit Euler): 복사 -> 구름결합 SW -> 포화조정 -> 표면증발."""
    grid = build_sigma_grid(cfg.n_layers)
    sigh, sig = grid["sigh"], grid["sig"]
    p_if = sigh * cfg.ps
    p_mid = sig * cfg.ps
    dp = (p_if[1:] - p_if[:-1]).clamp(min=1.0)  # (L,) Pa

    T = state.T
    qv = state.qv.clamp(min=0.0)

    # ---- 습윤열역학: 포화비습·상변화 분기 ----
    phase = _thermo.qsat(T, p_mid)
    qsat_val = phase.qsat.clamp(min=1e-8)
    rh = (qv / qsat_val).clamp(max=1.5)

    # ---- 구름폐쇄 (omega=0: Stage1에 동역학이 없어 연직속도가 원리적으로 0) ----
    qc_diag = (qv - qsat_val).clamp(min=0.0)  # 진단용 응축수(포화조정 전, cf 입력용)
    ice_frac = _thermo.ice_fraction(T)
    ql = qc_diag * (1.0 - ice_frac)
    qi = qc_diag * ice_frac
    omega = torch.zeros_like(T)
    cloud = _closure.cloud_fraction(rh, ql, qi, omega, rh_crit=cfg.rh_crit)
    cf = cloud.cf  # (L,)

    # ---- LW 복사: bands.py dry/water 분리 -> combined_tau는 band_transmission
    # 내부에서만 호출(이중계상 방지 규율 준수) ----
    dry_shape = _bands.dry_optical_depth_profile(sigh, TAU_EXP_DEFAULT)
    h2o_shape = _bands.h2o_optical_depth_profile(qv, dp, _units.G)
    bands = _bands.default_bands4(cfg.co2_ppm, k_co2_band3=cfg.co2_k_band3)  # CO2 노브(2026-08-06)

    fnet_total = torch.zeros(cfg.n_layers + 1, dtype=T.dtype)
    olr_total = torch.tensor(0.0, dtype=T.dtype)
    B_layer = _units.SIGMA_SB_PHYS * T.clamp(min=50.0) ** 4  # (L,)

    for band in bands:
        tr_clear = _bands.band_transmission(band, dry_shape, h2o_shape)  # (L,)
        tr_eff = (tr_clear * (1.0 - cfg.epsilon_c * cf)).clamp(min=1e-9, max=1.0)
        Bb = band.frac * B_layer  # (L,)

        D = torch.zeros(cfg.n_layers + 1, dtype=T.dtype)
        for k in range(cfg.n_layers):
            D[k + 1] = D[k] * tr_eff[k] + Bb[k] * (1.0 - tr_eff[k])

        U = torch.zeros(cfg.n_layers + 1, dtype=T.dtype)
        U[cfg.n_layers] = Bb[cfg.n_layers - 1]  # 지표=최하층 대기와 동일 온도(블랙바디)
        for k in range(cfg.n_layers - 1, -1, -1):
            U[k] = U[k + 1] * tr_eff[k] + Bb[k] * (1.0 - tr_eff[k])

        fnet_total = fnet_total + (U - D)
        olr_total = olr_total + U[0]

    dT_lw = _units.G / (_units.CP_D * dp) * (fnet_total[1:] - fnet_total[:-1])

    # ---- SW: 구름-지표 직렬 차폐(clouds/coupling.py) ----
    sw_toa_col = _units.S0_TOA * cfg.insolation_geom_factor
    c_col = _column_cloud_cover(cf)
    sw_result = _coupling.surface_shortwave(
        torch.tensor(sw_toa_col, dtype=T.dtype),
        c_col,
        cloud_albedo=cfg.cloud_albedo,
        surface_albedo=cfg.surface_albedo,
    )
    dT_sw = torch.zeros_like(T)
    dT_sw[-1] = _units.G * float(sw_result.absorbed_by_surface) / (_units.CP_D * dp[-1])

    # ---- 포화조정(instant condensation/deposition, 상변화 잠열 방출) ----
    L_eff = (1.0 - ice_frac) * _units.LV + ice_frac * _units.LS  # (L,) 물/얼음 혼합 잠열
    qv_after_cond = (qv - qc_diag).clamp(min=0.0)
    dT_latent = L_eff * qc_diag / _units.CP_D  # 순간 방출(스텝 단위 온도증분, 속도 아님)
    precip_flux = float((qc_diag * dp / _units.G).sum()) / cfg.dt_seconds  # kg/m^2/s

    # ---- 표면 증발(벌크 공식, 잠정 승계값) — 최하층에 수증기·잠열소비 공급 ----
    qsat_surf = qsat_val[-1]
    evap_flux = float(
        (RHO_AIR_SURF * C_E * WIND_SPEED_REF * (qsat_surf - qv_after_cond[-1])).clamp(min=0.0)
    )  # kg/m^2/s, 음의 증발(이슬)은 이 최소모델에서 생략
    dqv_evap = torch.zeros_like(T)
    dqv_evap[-1] = evap_flux * _units.G / dp[-1]  # kg/kg per second
    dT_evap_cooling = torch.zeros_like(T)
    dT_evap_cooling[-1] = -(_units.LV * evap_flux) / (_units.CP_D * dp[-1] / _units.G)

    # ---- 시간전진 (explicit Euler + 스텝당 변화폭 클램프, MAX_DT_PER_STEP_K 참고) ----
    dt = cfg.dt_seconds
    raw_dT = dt * (dT_lw + dT_sw + dT_evap_cooling) + dT_latent
    clamped_dT = raw_dT.clamp(min=-MAX_DT_PER_STEP_K, max=MAX_DT_PER_STEP_K)
    T_new = T + clamped_dT
    qv_new = (qv_after_cond + dt * dqv_evap).clamp(min=0.0)

    diag = StepDiagnostics(
        olr=float(olr_total),
        asr=float(sw_result.toa_absorbed_total),
        surface_absorbed_sw=float(sw_result.absorbed_by_surface),
        # fnet_total(모든 밴드 가중합 완료, 마지막 band 루프 변수 D/U 아님) = U-D
        # 누적 상향순플럭스 -> 하향-상향(net downward) 부호로 뒤집어 보고
        surface_net_lw=float(-fnet_total[-1]),
        column_cloud_fraction=float(c_col),
        precip_kg_m2_s=precip_flux,
        evap_kg_m2_s=evap_flux,
        mean_rh=float(rh.mean()),
    )
    return ColumnState(T=T_new, qv=qv_new), diag


def integrate(cfg: ColumnConfig) -> List[dict]:
    """`cfg.n_steps`만큼 시간적분해 궤적을 반환한다.

    반환 스키마는 `core/smoke_gate.py`의 list-of-dict Trajectory와 호환(이중스키마
    궤적 추출 관례 승계) — 나중에 `judge_energy_balance` 등에 그대로 넣을 수 있다.
    """
    n_layers = int(cfg.n_layers)
    state = ColumnState(
        T=torch.full((n_layers,), cfg.t_init_k, dtype=torch.float64),
        qv=torch.full((n_layers,), cfg.qv_init, dtype=torch.float64),
    )
    traj: List[dict] = []
    for i in range(cfg.n_steps):
        state, diag = step(state, cfg)
        traj.append(
            {
                "day": i * cfg.dt_seconds / 86400.0,
                "olr": diag.olr,
                "asr": diag.asr,
                "net_toa": diag.asr - diag.olr,
                "surface_absorbed_sw": diag.surface_absorbed_sw,
                "surface_net_lw": diag.surface_net_lw,
                "column_cloud_fraction": diag.column_cloud_fraction,
                "precip": diag.precip_kg_m2_s,
                "evap": diag.evap_kg_m2_s,
                "mean_rh": diag.mean_rh,
                "t_surf": float(state.T[-1]),
                "t_toa_layer": float(state.T[0]),
            }
        )
    return traj


verify_all_tagged(__name__, globals())
