"""surface/land.py — T42 해안선 지표분류 + SI 지표 에너지수지 + 동역학코어 결합 인터페이스.

계획서(모듈 아키텍처): "surface/land.py — spectral_surface.py 승계, T42 해안선
(global_land_mask) 유지(신설 편입, v1 누락)". 오케스트레이터 지시(Stage3 작업항목 1):
"spectral_surface.py 승계, T42 해안선 유지, SI 단위 지표 에너지수지(육지 열용량 vs
해양 슬랩) 설계. Stage2가 남긴 '지표결합 인터페이스' 문제를 여기서 해결 — 경계층
플럭스가 SIDycore 최하층 온도 텐던시에 어떻게 주입되는지 명시."

=============================================================================
Stage2가 남긴 "지표결합 인터페이스" 문제와 이 파일의 해법
=============================================================================

`dycore/si_solver.py::SIDycore`는 대기 전용(대기 최하층 T[L-1]까지만 있고 지표
자체가 없다) — `SIHeldSuarez`의 `T_eq(lat,sigma)`는 관측기반 강제항일 뿐 실제
지표 에너지수지가 아니다(PROGRESS.md Stage2 "착수 전 확인 필요" #1). 이 파일은
`SIHeldSuarez.apply(dt)`가 했던 것과 **동일한 패턴**(그리드로 변환 -> 텐던시
계산 -> 스펙트럴로 복귀)을 따르되, 강제항이 사전고정 T_eq가 아니라 **실제 지표
에너지수지에서 나온 벌크 경계층 플럭스**라는 점이 다르다:

    SH = rho_air * CP_D * C_H * |V_surf| * (Ts - T_atm_lowest)   [W/m^2, 지표->대기 방향 양수]
    LE = LV * evap,  evap = rho_air * C_E * beta * |V_surf| * (qsat(Ts) - qv_atm_lowest)_+

`apply_surface_coupling()`이 이 두 플럭스를 (1) 지표 에너지수지의 손실항으로 빼고
(2) **정확히 같은 크기로** 대기 최하층(k=L-1) 온도/비습 텐던시에 더한다 —
`T_atm[L-1] += dt*SH/(cp*dp[L-1]/g)`, `qv_atm[L-1] += dt*evap/(dp[L-1]/g)`.
이게 "경계층 플럭스가 SIDycore 최하층 텐던시에 주입되는" 구체적 메커니즘이다
(SIHeldSuarez.apply가 Tg를 고쳐서 grid_to_spec으로 되돌리는 것과 완전히 같은
왕복 패턴, 대상만 T_eq 대신 실측 SH/LE).

=============================================================================
지표 열용량: 육지 vs 해양 슬랩
=============================================================================

  - 해양: 혼합층 슬랩 C_ocean = RHO_WATER*CP_WATER*OCEAN_MIXED_LAYER_DEPTH_M
    [J/(m^2 K)] — 수십 m 규모 혼합층은 계절 시간규모에서 열관성이 커서 SST가
    천천히 반응한다(관측 사실, Frierson 등 idealized GCM의 표준 slab 설계와
    동일 취지).
  - 육지: 얇은 단일층 스킨 C_land = RHO_SOIL*CP_SOIL*LAND_SKIN_DEPTH_M — 훨씬
    얇은 유효깊이라 열용량이 해양보다 훨씬 작다(문헌비 ~수십~수백배) -> 육지가
    빨리 데워지고 빨리 식는다(일주기 진폭 크고 계절 반응 빠름) — 이게 육지-해양
    온도대비(land-sea contrast)와 계절 반구비대칭의 1차 물리기전.

`spectral_surface.py`의 5-biome(OCEAN/FOREST/GRASS/DESERT/SNOW) 분류·바이옴별
알베도/증발효율 세분화는 이번 Stage에서 **의도적으로 생략**한다(뗏목 원칙) — 검증
기준(land-sea contrast 정성정합)에는 land/ocean 이분류 + 균일 육지알베도만으로
충분하고, 바이옴별 미세조정은 EKI(Stage5) 몫으로 미룬다. T42 해안선(`global_land_mask`
패키지, 진짜 지형)은 그대로 유지 — 이게 이 파일이 "신설 편입"으로 계획서에 못박힌
핵심 요구사항이다.

=============================================================================
육지 스킨+서브스트레이트 2층 구조 (2026-08-06, "지표결합 코드 정밀감사" 후속구현)
=============================================================================

PROGRESS.md "지표결합 코드 정밀감사"(2026-08-06) 감사 결과: 위 5-biome 생략과는
무관하게, 이 파일이 처음부터 갖고 있지 않았던(승계 누락) 열역학 구조 컴포넌트가
따로 있었다 — `m5dev/sphere/spectral_surface.py`(module docstring)/
`spectral_slab.py`(step() 지표결합부)의 **skin+substrate 2층 conduction-coupled**
구조. 단일층(구 `LAND_SKIN_DEPTH_M=0.5m`, 실제로는 substrate 깊이에 더 가까운 값)
하나가 일주기 반응과 장기 열관성을 동시에 떠맡는 구조는 감독이 직접 관측한
"-20°C~+65°C 진동, 150일 지나도 미수렴" 증상과 부합 — 완충 저장고 없이 대기가
주는 모든 변동을 얇은 층 하나가 그대로 흡수해야 하기 때문(위 감사 섹션 참고).

고친 구조(m5dev와 동일 원칙, m6core는 SI-native라 무차원화 계층 없이 SI로 직접
재유도 — `ocean_ice/seaice.py`가 Semtner 물리를 SI로 직접 재유도한 것과 같은
관례):
  - **스킨**(`LAND_SKIN_DEPTH_M`, 새 이름/새 값, 5~10cm 관행범위): 대기와 직접
    맞닿아 SW/LW/SH/LE를 전부 받는 얇은 활성층. semi-implicit(σT⁴ 항을 Ts_old
    주변에서 선형화)로 갱신 — 저열용량이라도 안정적으로 진동하게.
  - **서브스트레이트**(`LAND_SUBSTRATE_DEPTH_M`, 기존 0.5m 값을 재검증 후 재사용
    — 아래 상수 정의부 주석의 정량 근거 참고): 대기와 직접 접촉하지 않고 스킨과만
    전도(Fourier's law, `k_g=k_soil/L_cond`, `L_cond=0.5*substrate_depth`)로
    연결된 느린 완충 저장고. explicit Euler로 충분(느린 스케일, m5dev도 동일
    결론).
  - 스킨<->서브스트레이트 전도(`Fcond`)는 스킨 예산에서 빼고 서브스트레이트
    예산에는 정확히 같은 크기를 더한다 — **반대부호, 정확히 하나의 텐서를
    재사용**해서 구조적으로 에너지 누출이 불가능하게 만든다(m5dev 주석 "Fcond
    applied with OPPOSITE SIGN to both layers -- exact energy conservation,
    no leak possible"과 동일 불변식, `land_energy_leak_check()`가 매 스텝
    이걸 검산한다).
  - 해양 셀(k_g=0, land_mask False)은 기존 단일층 explicit+클램프 공식을
    **완전히 그대로**(회귀 비트동일) 유지 — 2층 구조는 육지에서만 활성화된다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import torch

from ..core import units as _units
from ..core.tags import ConstSource, ConstStatus, const, verify_all_tagged
from ..moist import thermo as _thermo

__all__ = [
    "SurfaceParams",
    "SurfaceFluxes",
    "build_land_mask",
    "build_surface_params",
    "surface_flux_step",
    "apply_surface_coupling",
    "land_energy_leak_check",
    "land_energy_residual_w_m2",
]


# ---------------------------------------------------------------------------
# 지표 열용량 상수 — 해양 슬랩 vs 육지 스킨
# ---------------------------------------------------------------------------


@const(
    source=ConstSource.OBS,
    ref="액체 물 밀도 표준값(4°C 기준 근사, ISO/기상학 관행 1000 kg/m^3)",
)
def RHO_WATER():
    return 1000.0  # kg/m^3


@const(
    source=ConstSource.OBS,
    ref="액체 물 비열 표준값(AMS Glossary of Meteorology)",
)
def CP_WATER():
    return 4186.0  # J/(kg*K)


@const(
    source=ConstSource.FREE,
    ref=(
        "해양 혼합층 등가깊이 — idealized GCM slab-ocean 관행범위(Frierson 2006 "
        "계열은 1~50m 범위를 계절실험에 씀). 계절순환 검증에 필요한 열관성을 주는 "
        "쪽으로 50m를 채택(③자유변수, EKI 재조정 대상 — Stage4 OHT/해빙 결합 시 "
        "재검토 필요). ⚠️**REGISTRY.md(m5dev, `wiki/constants/REGISTRY.md` §L-1)와의 "
        "미해소 divergence(2026-08-06 Stage5 재검토가 발견·기록)**: REGISTRY.md는 "
        "동일 물리량(c_ml)을 **25m**·①경계조건·'문헌 인용 확정'(APE/Neale&Hoskins(2000) "
        "CONTROL 관측 혼합층 20~100m 범위 하단부, Frierson slab 관행과도 정합, "
        "2026-08-05 Agent+감독관 확인)으로 명시한다 — 여기 50m는 그 값의 2배이고 "
        "분류도 ①확정→③자유변수로 내려가 있다. 이 파일의 위 근거('Frierson 2006 "
        "계열 1~50m 범위 중 계절실험용 50m')는 REGISTRY.md의 25m 확정 존재 자체를 "
        "언급하지 않은 채 내려진 결정으로 보인다 — 의도된 재유도인지 단순 누락인지 "
        "판별할 근거가 이 파일 안에는 없다. c_ml은 C_ocean=RHO_WATER*CP_WATER*"
        "OCEAN_MIXED_LAYER_DEPTH_M로 해양 열용량에 직접 들어가 3D 결합스텝의 "
        "계절진폭·열관성에 실질적 영향을 줄 수 있는 값이라, 검증(스모크런) 없이 "
        "성급하게 25m로 되돌리지 않고 **50m를 유지한 채 이 divergence만 명시적으로 "
        "기록**한다(뗏목 원칙) — 다음 세션이 계절순환 스모크런으로 25m/50m를 비교한 "
        "뒤 결정할 것. 기계적 추적은 `gates/registry.py`의 "
        "`M5DEV_SEED['c_ml']`/`M6CORE_LINEAGE_MAP['c_ml']` + "
        "`check_lineage('c_ml')`(값불일치 플래그로 계속 드러남) 참고"
    ),
)
def OCEAN_MIXED_LAYER_DEPTH_M():
    return 50.0  # m


@const(
    source=ConstSource.OBS,
    ref="건조토양 평균 벌크밀도 관행값(토양물리학 교과서 관행범위 1200~1800 kg/m^3 중간값)",
)
def RHO_SOIL():
    return 1600.0  # kg/m^3


@const(
    source=ConstSource.OBS,
    ref="건조토양 평균 비열 관행값(토양물리학 교과서 관행범위 700~900 J/(kg*K) 중간값)",
)
def CP_SOIL():
    return 800.0  # J/(kg*K)


@const(
    source=ConstSource.FREE,
    ref=(
        "육지 서브스트레이트(느린 완충 저장고) 깊이 — 구 `LAND_SKIN_DEPTH_M`(0.5m)을 "
        "재검증 후 재명명·재사용한 값(PROGRESS.md '지표결합 코드 정밀감사' 다음세션 "
        "실행항목 1 지시대로 직접 계산 검증함, 단순 재명명 아님). 검증: m5dev "
        "`spectral_slab.py::_skin_substrate_constants()`가 5-biome 각각에 대해 "
        "기존 M5-3 C_s 표값에서 역산한 substrate-equivalent 깊이 "
        "d_sub=c_sub_s*(RHO_WATER*CP_WATER)/SUBSOIL_RHOC_SI를 다음과 같이 준다: "
        "desert 0.644m, snow 0.434m, grass 0.698m, forest 1.047m(직접 재계산, "
        "M53B_REPORT.md Sec.2 유도식 그대로 적용) — 즉 m5dev의 실제 검증된 "
        "substrate 깊이는 바이옴에 따라 0.43~1.05m 범위에 걸쳐 있다. m6core의 "
        "균일 육지 0.5m는 이 범위의 하단(snow~desert 근방)에 들어가 **같은 "
        "자릿수·같은 관행범위 안**(자릿수 일치 이상, 값 자체도 범위 내부) — "
        "재유도할 필요 없이 그대로 substrate로 재사용하는 것이 물리적으로 "
        "타당하다고 판단(③자유변수, EKI 재조정 대상은 여전히 유효)"
    ),
)
def LAND_SUBSTRATE_DEPTH_M():
    return 0.5  # m


@const(
    source=ConstSource.FREE,
    ref=(
        "육지 스킨(일주기 활성층) 깊이 — 신규 도입(2026-08-06, 육지 skin+substrate "
        "2층 구조 구현). m5dev `spectral_surface.py::SKIN_DEPTH_M` 바이옴별 표"
        "(desert 5cm 최저~forest 10cm 최고, 표준 force-restore 지표모델 관행범위)의 "
        "대표값으로 중간값 채택 — m6core는 5-biome이 아니라 균일 육지 하나이므로 "
        "바이옴별 값을 전부 유지할 이유가 없다(③자유변수, EKI 재조정 대상)"
    ),
)
def LAND_SKIN_DEPTH_M():
    return 0.075  # m


@const(
    source=ConstSource.OBS,
    ref=(
        "토양 열전도율 k_soil — 표준 토양물리학 교과서 관행범위(건조사질토 ~0.3 "
        "~ 습윤토 ~1.0 W/(m*K)) 중간값. LAND_EVAP_BETA(0.3, '반건조~중습윤 사이 "
        "대표값')와 동일한 성격의 균일-육지 대표값 채택 원칙을 따름. "
        "스킨<->서브스트레이트 전도계수 k_g=k_soil/L_cond 유도에 쓰임"
        "(L_cond=0.5*LAND_SUBSTRATE_DEPTH_M, m5dev와 동일 기하)"
    ),
)
def SOIL_THERMAL_CONDUCTIVITY_W_M_K():
    return 0.65  # W/(m*K)


@const(
    source=ConstSource.FREE,
    ref=(
        "균일 육지알베도 — spectral_surface.py의 5-biome 세분류를 이번 Stage에서 "
        "의도적으로 생략(뗏목 원칙, 모듈독스트링 참고)하고 단일 대표값 채택. "
        "관측 전지구 평균 육지알베도 관행범위(0.15~0.35, IPCC/CERES 관행치) 중간값. "
        "**2026-08-06 0.30 -> 0.25 정정(청천 알베도 결손 교정)**: 기존 값 0.30은 "
        "위 근거문('0.15~0.35 중간값')과 자기모순(산술 중간값=0.25) — 값을 근거문에 "
        "정합시킴. CERES/IPCC 전지구 평균 육지 지표알베도 관행치 ~0.22-0.26과도 "
        "일치. 300일 청천 분해 실측(tail day220-300): 육지 반사 33.2 W/m^2"
        "(일사가중 alpha_land=0.30) -> 본 정정으로 ~27.7 W/m^2(정적 오버레이). "
        "FREE(균일육지 설계값, EKI 재조정 대상) 분류 유지"
    ),
)
def LAND_ALBEDO():
    return 0.25


@const(
    source=ConstSource.FREE,
    ref=(
        "육지 증발효율(potential evap 대비 실제 증발 비율) — 프로그노스틱 토양수분이 "
        "없는 이 Stage의 대리 노브(③자유변수, EKI 대상). 0.3은 반건조~중습윤 사이 "
        "대표값(완전건조 사막 0에서 포화습지 1 사이)"
    ),
)
def LAND_EVAP_BETA():
    return 0.3


@const(
    source=ConstSource.OBS,
    ref=(
        "표면 벌크 현열 교환계수 C_H — STAGE0_BASELINE.md '표면 플럭스' 행이 이미 "
        "'②비교대상, ps0 확정 후 재유도 필요, 직접치환 금지'로 명시한 것과 동일 "
        "성격의 잠정값. radiation/column_rce.py의 C_E(증발계수, 1.3e-3)와 같은 "
        "관행범위를 현열에도 채택(해양 중립성층 관행값)"
    ),
)
def C_H():
    return 1.3e-3


@const(
    source=ConstSource.OBS,
    ref="표준 해면 공기밀도(ISA 15°C, 1013.25 hPa) — column_rce.py RHO_AIR_SURF와 동일 값·근거",
)
def RHO_AIR_SURF():
    return 1.2  # kg/m^3


@const(
    source=ConstSource.LIT,
    status=ConstStatus.CANDIDATE,
    ref=(
        "벌크 증발 교환계수 C_E — 해양 관행값(~1.3e-3, Large & Pond 1982 계열). "
        "2026-08-05 Stage1 감사에서 'Large & Pond 1981'(실제는 운동량플럭스 C_D "
        "논문) 오귀인+source=OBS(검증불필요) 오분류가 radiation/column_rce.py에서 "
        "LIT/CANDIDATE·1982로 정정됐음 — 이 파일의 사본은 그 수정 당시 누락됐다가 "
        "2026-08-05 Stage4 감사에서 재발견돼 감독이 직접 동기화. STAGE0_BASELINE.md "
        "'표면 플럭스' 행 분류(②비교대상, 직접치환 금지, ADOPTED 아님)와 이제 일치"
    ),
)
def C_E():
    return 1.3e-3


@const(
    source=ConstSource.FREE,
    ref=(
        "지표에너지수지 explicit Euler 스텝당 최대 온도변화 클램프[K] — 순수 "
        "수치안정화 노브(radiation/column_rce.py MAX_DT_PER_STEP_K와 동일 성격). "
        "지표는 대기보다 열용량이 훨씬 작을 수 있어(특히 얇은 육지 스킨) 더 "
        "보수적으로 잡음"
    ),
)
def MAX_DT_PER_STEP_K_SURFACE():
    return 5.0  # K


# ---------------------------------------------------------------------------
# T42 해안선 지표분류 (spectral_surface.py 승계) — global_land_mask 우선,
# 패키지 부재 시 이상화 밴드 마스크로 명시적 폴백(침묵 금지)
# ---------------------------------------------------------------------------


def build_land_mask(lat: torch.Tensor, lon: torch.Tensor) -> torch.Tensor:
    """가우스 격자 (J,I) 각 셀 중심의 실제 지형 육지/해양 이진마스크.

    `spectral_surface.py::build_surface_fields`와 동일하게 `global_land_mask`
    패키지(`globe.is_land`)로 실제 T42 해안선을 point-sample한다. 패키지가
    없으면(폴백) `spectral_surface.py::_idealized_band_mask`와 동일 취지의
    이상화 밴드(두 경도대, |lat|<60도)로 대체하되 경고를 출력해 침묵 실패를
    피한다(원본 관례 그대로 승계).
    """
    J, I = lat.shape[0], lon.shape[0]
    lat_deg = (lat * 180.0 / torch.pi).cpu().numpy()
    lon_deg = (lon * 180.0 / torch.pi).cpu().numpy()
    lon_deg = ((lon_deg + 180.0) % 360.0) - 180.0  # [-180,180)
    try:
        from global_land_mask import globe as _glm_globe

        LA = lat_deg.reshape(-1, 1).repeat(I, axis=1)
        LO = lon_deg.reshape(1, -1).repeat(J, axis=0)
        land = _glm_globe.is_land(LA, LO)
        mask = torch.tensor(land, dtype=torch.bool, device=lat.device)
    except Exception as exc:  # pragma: no cover - 환경에 패키지 없을 때만
        print(
            f"[surface/land.py] global_land_mask import/조회 실패({exc!r}) — "
            "이상화 밴드 마스크로 폴백(경고: 실제 T42 해안선이 아님)"
        )
        mask = torch.zeros((J, I), dtype=torch.bool, device=lat.device)
        lat_abs = lat.abs() * 180.0 / torch.pi
        # 두 경도대(스펙트럴_surface.py 폴백과 동일 취지: 임의 두 "대륙" 섹터)
        lon_frac = (lon / (2 * torch.pi)) % 1.0
        band = ((lon_frac >= 0.05) & (lon_frac <= 0.35)) | ((lon_frac >= 0.55) & (lon_frac <= 0.75))
        mask_row = band.view(1, -1) & (lat_abs < 60.0).view(-1, 1)
        mask = mask_row
    return mask


@dataclass
class SurfaceParams:
    """지표 격자 각 셀의 정적 파라미터(land_mask로부터 1회 구성, 런 내내 불변).

    `heat_capacity`: 해양 셀=`c_ml`(기존과 완전히 동일, 변경 없음), 육지 셀=
    **스킨** 열용량(신규, 이전엔 이 필드가 육지의 유일한 층이었으나 이제
    "스킨"으로 재해석됨 — surface_flux_step()의 semi-implicit 갱신 분모가 이
    필드를 쓴다). `heat_capacity_sub`/`k_g`는 육지 skin+substrate 2층 구조
    신규 필드(해양 셀에서는 `heat_capacity_sub=c_ml`(0 아님 — m5dev
    build_skin_fields와 동일하게 0-division 안전 패턴), `k_g=0`이라 Fcond가
    항상 정확히 0이 되어 해양 셀에서는 절대 읽히지 않는 것과 동등하게 안전)."""

    land_mask: torch.Tensor  # (J,I) bool
    albedo: torch.Tensor  # (J,I) [-]
    heat_capacity: torch.Tensor  # (J,I) [J/(m^2*K)] — 해양=c_ml, 육지=C_skin
    heat_capacity_sub: torch.Tensor  # (J,I) [J/(m^2*K)] — 해양=c_ml(미사용, 0나눗셈 방지용), 육지=C_substrate
    k_g: torch.Tensor  # (J,I) [W/(m^2*K)] — 해양=0(Fcond 항상 0), 육지=k_soil/L_cond
    evap_beta: torch.Tensor  # (J,I) [-] 잠재증발 대비 실제증발 비율


def build_surface_params(
    land_mask: torch.Tensor,
    *,
    ocean_albedo: float,
    land_albedo: float = None,
    mld_m: float = None,
    dtype=torch.float64,
) -> SurfaceParams:
    """land_mask로부터 알베도/열용량(스킨+서브스트레이트)/전도계수/증발효율
    필드를 구성한다. 해양 셀은 기존과 완전히 동일(c_ml 단일층, k_g=0으로
    전도경로 자체가 비활성) — 2층 구조는 land_mask로만 게이팅된다.

    Phase 0 교육노브 인자화(2026-08-06, climate-edu PLAN.md §2.2):
    `land_albedo`(None -> 모듈상수 LAND_ALBEDO)·`mld_m`(해양 혼합층 깊이[m],
    None -> OCEAN_MIXED_LAYER_DEPTH_M) — 기존 `ocean_albedo` kwarg 패턴 그대로.
    None 기본값이면 종전 하드코딩 경로와 byte-identical(같은 float 소스)."""
    dev = land_mask.device
    mld = float(OCEAN_MIXED_LAYER_DEPTH_M) if mld_m is None else float(mld_m)
    alpha_land = float(LAND_ALBEDO) if land_albedo is None else float(land_albedo)
    c_ocean = float(RHO_WATER) * float(CP_WATER) * mld
    c_skin = float(RHO_SOIL) * float(CP_SOIL) * float(LAND_SKIN_DEPTH_M)
    c_sub = float(RHO_SOIL) * float(CP_SOIL) * float(LAND_SUBSTRATE_DEPTH_M)
    l_cond = 0.5 * float(LAND_SUBSTRATE_DEPTH_M)  # 스킨<->서브스트레이트 중심간 거리(m5dev와 동일 기하)
    k_g_land = float(SOIL_THERMAL_CONDUCTIVITY_W_M_K) / l_cond  # W/(m^2*K)

    heat_capacity = torch.where(
        land_mask,
        torch.full_like(land_mask, c_skin, dtype=dtype),
        torch.full_like(land_mask, c_ocean, dtype=dtype),
    )
    heat_capacity_sub = torch.where(
        land_mask,
        torch.full_like(land_mask, c_sub, dtype=dtype),
        torch.full_like(land_mask, c_ocean, dtype=dtype),  # 해양=c_ml(0나눗셈 방지, m5dev build_skin_fields와 동일 안전패턴)
    )
    k_g = torch.where(
        land_mask,
        torch.full_like(land_mask, k_g_land, dtype=dtype),
        torch.zeros_like(land_mask, dtype=dtype),  # 해양=0 -> Fcond 항상 정확히 0
    )
    albedo = torch.where(
        land_mask,
        torch.full_like(land_mask, alpha_land, dtype=dtype),
        torch.full_like(land_mask, float(ocean_albedo), dtype=dtype),
    )
    evap_beta = torch.where(
        land_mask,
        torch.full_like(land_mask, float(LAND_EVAP_BETA), dtype=dtype),
        torch.ones_like(land_mask, dtype=dtype),
    )
    return SurfaceParams(
        land_mask=land_mask,
        albedo=albedo,
        heat_capacity=heat_capacity,
        heat_capacity_sub=heat_capacity_sub,
        k_g=k_g,
        evap_beta=evap_beta,
    )


@dataclass(frozen=True)
class SurfaceFluxes:
    """`surface_flux_step()`의 반환값 — 스모크런 로그에서 에너지수지를 즉시 검산할
    수 있게 각 성분을 전부 남긴다(core/smoke_gate.py/clouds/coupling.py와 동일 설계
    패턴)."""

    sh: torch.Tensor  # W/m^2, 지표->대기 현열(양수=대기가열)
    le: torch.Tensor  # W/m^2, 지표->대기 잠열(=LV*evap)
    evap: torch.Tensor  # kg/m^2/s
    lw_up: torch.Tensor  # W/m^2, 지표 흑체 방출(sigma*Ts^4)
    net_surface: torch.Tensor  # W/m^2, 지표(스킨) 에너지수지 순수지(sw_abs+lw_down-lw_up-sh-le, Fcond 제외)
    fcond: torch.Tensor  # W/m^2, 스킨->서브스트레이트 전도(양수=스킨이 잃고 서브스트레이트가 얻음). 해양 셀=항상 0(k_g=0)


def land_energy_leak_check(
    Ts_old: torch.Tensor,
    Ts_new: torch.Tensor,
    T_sub_old: torch.Tensor,
    T_sub_new: torch.Tensor,
    net_surface: torch.Tensor,
    params: SurfaceParams,
    dt: float,
    *,
    atol: float = 1e-6,
) -> torch.Tensor:
    """스킨<->서브스트레이트 전도 에너지교환이 실제로 반대부호·동일크기로
    적용됐는지 **결과 상태(Ts_new/T_sub_new)로부터 역산**해 검산한다(m5dev
    주석 "Fcond applied with OPPOSITE SIGN to both layers -- exact energy
    conservation, no leak possible"과 동일 불변식) — `surface_flux_step`
    내부에서 실제로 쓰인 `Fcond` 변수를 신뢰하는 게 아니라, 두 저장고 각각의
    갱신식을 역으로 풀어 "스킨이 잃었다고 암시하는 전도량"과 "서브스트레이트가
    얻었다고 암시하는 전도량"을 독립적으로 재구성해서 비교한다 — 둘 중 한쪽만
    다른 부호/값의 Fcond를 쓰도록 코드가 깨지면 이 비교가 어긋나 실제로
    잡아낸다(단순히 같은 변수를 두 번 읽는 항등식이 아님). land_mask 밖(해양)은
    이 두 층 자체가 없으므로 검사에서 제외한다.

    스킨 쪽 역산: denom*(Ts_new-Ts_old) = dt*(net_surface - Fcond_skin)
      -> Fcond_skin = net_surface - denom*(Ts_new-Ts_old)/dt
    서브스트레이트 쪽 역산: C_sub*(T_sub_new-T_sub_old) = dt*Fcond_sub
      -> Fcond_sub = C_sub*(T_sub_new-T_sub_old)/dt
    두 역산값이 일치해야 "스킨 손실=서브스트레이트 이득"이 성립.

    `Ts_new`/`T_sub_new`는 물리 하한(50K) 클램프 **및** 스텝당 변화량 클램프
    (`MAX_DT_PER_STEP_K_SURFACE`, 2026-08-06 2차 발산 수정으로 육지 브랜치에도
    추가)를 거친 **출력**이다(surface_flux_step 독스트링 참고) — 둘 중 어느
    클램프든 실제로 발동한 셀에서는 역산 항등식 자체가 더 이상 성립하지 않는
    게 정상이다(클램프가 원래 공식이 내놓은 값을 의도적으로 덮어썼으므로) —
    이건 에너지 버그가 아니라 안전장치가 작동한 것이므로, 그런 셀은 검사에서
    제외한다(정상 물리범위 안에서는 두 클램프 모두 사실상 no-op이라 대부분/
    전부 포함됨)."""
    land_mask = params.land_mask
    denom = params.heat_capacity + 4.0 * _units.SIGMA_SB_PHYS * Ts_old.clamp(min=50.0) ** 3 * dt
    fcond_from_skin = net_surface - denom * (Ts_new - Ts_old) / dt
    fcond_from_sub = params.heat_capacity_sub * (T_sub_new - T_sub_old) / dt
    delta_margin = 1e-9
    not_floor_clamped = (Ts_new > 50.0) & (T_sub_new > 50.0)
    not_delta_clamped = (
        ((Ts_new - Ts_old).abs() < MAX_DT_PER_STEP_K_SURFACE - delta_margin)
        & ((T_sub_new - T_sub_old).abs() < MAX_DT_PER_STEP_K_SURFACE - delta_margin)
    )
    check_mask = land_mask & not_floor_clamped & not_delta_clamped  # 안전장치 발동 셀은 역산 항등식 대상에서 제외
    leak = torch.where(check_mask, fcond_from_skin - fcond_from_sub, torch.zeros_like(fcond_from_skin))
    max_leak = float(leak.abs().max()) if bool(check_mask.any()) else 0.0
    assert max_leak <= atol, (
        f"skin<->substrate 전도 에너지 보존 위반: max|leak|={max_leak} W/m^2 (atol={atol}) "
        "— 스킨이 잃었다고 역산되는 전도량과 서브스트레이트가 얻었다고 역산되는 "
        "전도량이 불일치(Fcond 부호/값이 두 예산에서 어긋났을 가능성)"
    )
    return leak


def land_energy_residual_w_m2(
    Ts_old: torch.Tensor,
    Ts_new: torch.Tensor,
    T_sub_old: torch.Tensor,
    T_sub_new: torch.Tensor,
    net_surface: torch.Tensor,
    params: SurfaceParams,
    dt: float,
) -> torch.Tensor:
    """육지 스킨+서브스트레이트 저장고 전체의 실제 에너지수지 잔차[W/m^2]를
    (J,I) 필드로 반환한다 — `C_skin*dTs + C_sub*dTsub`(이 스텝에 두 저장고에
    실제로 쌓인 에너지)와 `dt*net_surface`(스킨이 대기/우주로부터 받은 외부
    강제, Fcond는 내부교환이라 두 저장고 합산에서는 상쇄되어야 함)의 차이 —
    m5dev G2 게이트(Eresid) 패턴과 같은 취지의 진단(해양 셀은 land_mask로
    걸러서 호출부가 해석할 것, 이 함수 자체는 전체 격자에 대해 계산). 스킨
    갱신이 semi-implicit(σT^4 선형화)이라 정확히 0은 아니고, 그 근사오차의
    크기가 바로 이 진단이 드러내는 값이다."""
    C_skin = params.heat_capacity
    C_sub = params.heat_capacity_sub
    dE = C_skin * (Ts_new - Ts_old) + C_sub * (T_sub_new - T_sub_old)
    return (dE - dt * net_surface) / dt


def surface_flux_step(
    Ts: torch.Tensor,
    T_sub: torch.Tensor,
    params: SurfaceParams,
    *,
    sw_absorbed_by_surface: torch.Tensor,
    lw_down: torch.Tensor,
    t_atm: torch.Tensor,
    qv_atm: torch.Tensor,
    p_atm: torch.Tensor,
    wind_speed: torch.Tensor,
    dt: float,
) -> "tuple[torch.Tensor, torch.Tensor, SurfaceFluxes]":
    """지표 에너지수지 한 스텝 전진 — 벌크 공기역학 플럭스 공식 + 육지
    스킨(semi-implicit)/서브스트레이트(explicit) 2층 conduction-coupled 갱신
    (m5dev `spectral_slab.py:433-457` 정확히 참고, SI 직접 재유도).

    해양 셀(`params.k_g==0`): 기존 단일층 explicit Euler + `MAX_DT_PER_STEP_K_SURFACE`
    클램프 공식을 **완전히 그대로**(회귀 비트동일) 유지.
    육지 셀: `Fcond=k_g*(Ts_old-Tsub_old)`(스킨->서브스트레이트 방향 양수)를
    스킨 예산에서 빼고 서브스트레이트 예산에는 정확히 같은 크기를 더한다
    (반대부호, 하나의 텐서 재사용 — `land_energy_leak_check()`가 이 불변식을
    검산). 스킨은 σT^4 항을 Ts_old 주변에서 선형화한 semi-implicit로, 서브스트
    레이트는 explicit로(느린 스케일이라 안정, m5dev 검증 선례 그대로) 갱신한다.
    대기로 나가는 SH/LE/LW_up은 스킨(Ts) 기준으로만 계산 — 서브스트레이트는
    대기와 직접 접촉하지 않는다(m5dev와 동일, 대기가 보는 건 스킨뿐).

    반환: (Ts_new, T_sub_new, SurfaceFluxes). SH/LE는 "지표->대기 방향 양수"로
    정의돼 있어 `apply_surface_coupling()`이 그대로 대기 최하층 텐던시에
    **더할 수 있다**(지표 쪽에서는 같은 크기를 뺀다 — 에너지가 지표에서
    대기로 넘어가는 왕복이 수식상 대칭이라는 것이 결합 인터페이스의 핵심).
    """
    Ts_old = Ts.clamp(min=50.0)
    lw_up = _units.SIGMA_SB_PHYS * Ts_old ** 4
    sh = float(RHO_AIR_SURF) * _units.CP_D * float(C_H) * wind_speed * (Ts - t_atm)
    qsat_surf = _thermo.qsat(Ts, p_atm).qsat
    evap = (
        float(RHO_AIR_SURF)
        * float(C_E)
        * params.evap_beta
        * wind_speed
        * (qsat_surf - qv_atm)
    ).clamp(min=0.0)
    le = _units.LV * evap
    net = sw_absorbed_by_surface + lw_down - lw_up - sh - le  # 스킨의 외부강제(Fcond 제외)

    # --- 해양 셀: 기존 단일층 explicit + 클램프(회귀 비트동일) ---
    raw_dT = dt * net / params.heat_capacity
    clamped_dT = raw_dT.clamp(min=-MAX_DT_PER_STEP_K_SURFACE, max=MAX_DT_PER_STEP_K_SURFACE)
    Ts_ocean_bulk = Ts + clamped_dT

    # --- 육지 셀: 스킨(semi-implicit) + 서브스트레이트(explicit) 2층 ---
    Fcond = params.k_g * (Ts - T_sub)  # (J,I); 해양은 k_g=0 -> 항상 정확히 0
    denom = params.heat_capacity + 4.0 * _units.SIGMA_SB_PHYS * Ts_old ** 3 * dt
    # 2026-08-06 2차 발산(day130+, 완전 NaN은 아니지만 land_T가 354K까지
    # 치솟는 미봉 안 된 폭주) 수정: `MAX_DT_PER_STEP_K_SURFACE`(이 상수 자체의
    # ref문서가 이미 "지표는... 특히 얇은 육지 스킨 더 보수적으로"라고 명시—
    # 정작 이 클램프를 처음엔 해양 브랜치에만 걸고 육지엔 안 걸었던 게 이번
    # 결손) 클램프를 육지 스텝당 델타에도 동일하게 건다. m5dev 원본(스킨
    # C_skin 200,092~64,883 J/(m^2K) 범위)엔 이 클램프가 없지만, 그건 m5dev
    # 자신의 (dt,C,SH/LE계수) 조합에서 우연히 필요 없었을 뿐 — 단일셀 고정강제
    # 테스트로는 에너지수지 공식 자체가 안정임을 확인했으므로(스크래치패드
    # land_isolated_stability_test 참고), 실제 3D런에서 극야 냉각 같은 극단
    # 순간에 스텝 하나가 과대해지는 것을 막는 게 목적 — 정상적 일교차 크기
    # (<1K/스텝, 위 단일셀 테스트 참고)에는 완전히 no-op.
    land_delta = (dt * (net - Fcond) / denom).clamp(
        min=-MAX_DT_PER_STEP_K_SURFACE, max=MAX_DT_PER_STEP_K_SURFACE
    )
    Ts_land_bulk = Ts + land_delta
    sub_delta = (dt * Fcond / params.heat_capacity_sub).clamp(
        min=-MAX_DT_PER_STEP_K_SURFACE, max=MAX_DT_PER_STEP_K_SURFACE
    )
    T_sub_land_new = T_sub + sub_delta

    # 2026-08-06 발산버그 수정: m5dev `spectral_slab.py:461`
    # `Ts_bulk = torch.where(...).clamp(min=0.05)`을 정확히 따라 병합 직후
    # **출력 자체**를 물리적 하한(50K, 이 코드베이스 전역 관례 — `lw_up`/
    # `coupled_step.py`의 `Ts_clamped`와 동일 바닥)으로 클램프한다. 이게 없으면:
    # `Ts_old=Ts.clamp(min=50.0)`은 분모(semi-implicit σT^4 선형화 안정화항)만
    # 계산할 때 쓰이는 **지역변수**일 뿐이라 raw `Ts`가 50K 밑으로 내려가도
    # 분모 계산은 T=50K에 "고정"돼버리는 반면, `Ts_land_bulk = Ts + ...`의
    # 베이스 `Ts`(및 `sh`/`evap`가 쓰는 `Ts`)는 전혀 안 묶여서 계속 더 내려갈 수
    # 있다 — σT^4 안정화가 실제 상태와 완전히 분리(desync)돼 더 이상 자기교정을
    # 못 하고, 선형(Ts에 비례)인 SH항만 explicit로 계속 증폭되며 기하급수적
    # 발산(150일 GPU런에서 day~120에 -10^15K대까지 실측 확인, PROGRESS.md 기록)
    # 으로 이어진다. 출력을 50K 바닥에 묶어두면 애초에 이 desync 자체가
    # 발생할 수 없다(m5dev가 이미 겪고 고친 것과 동일한 안전장치, 이번엔
    # "정확히" 따른다면서 이 한 줄을 빠뜨렸던 것이 근본원인). 해양 셀도 함께
    # 클램프하지만 원래도 물리범위 안이라 사실상 no-op(회귀 영향 없음).
    Ts_new = torch.where(params.land_mask, Ts_land_bulk, Ts_ocean_bulk).clamp(min=50.0)
    T_sub_new = torch.where(params.land_mask, T_sub_land_new, T_sub).clamp(min=50.0)  # 해양 셀은 원값 유지(50K 위라 no-op), 육지만 실제 바닥 보호

    fluxes = SurfaceFluxes(sh=sh, le=le, evap=evap, lw_up=lw_up, net_surface=net, fcond=Fcond)
    # 매 스텝 실행 — 결과상태에서 역산한 두 저장고의 전도교환량이 일치하는지
    # 검산(land_energy_leak_check 독스트링 참고, 단순 항등식이 아니라 실제
    # Ts_new/T_sub_new로부터 재구성해서 비교하므로 회귀버그를 실제로 탐지한다).
    land_energy_leak_check(Ts, Ts_new, T_sub, T_sub_new, net, params, dt)
    return Ts_new, T_sub_new, fluxes


def apply_surface_coupling(
    Ts: torch.Tensor,
    T_sub: torch.Tensor,
    params: SurfaceParams,
    *,
    Tg: torch.Tensor,
    qv_g: torch.Tensor,
    sw_absorbed_by_surface: torch.Tensor,
    lw_down: torch.Tensor,
    ps: torch.Tensor,
    dp_lowest: torch.Tensor,
    wind_speed: torch.Tensor,
    dt: float,
) -> "tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, SurfaceFluxes]":
    """지표결합 인터페이스 본체 — Stage2가 남긴 "경계층 플럭스가 SIDycore 최하층
    텐던시에 어떻게 주입되는지" 문제의 답. 2026-08-06부터 육지 스킨(`Ts`)+
    서브스트레이트(`T_sub`) 2층 구조를 배선(`surface_flux_step` 독스트링 참고) —
    대기 최하층이 보는 건 항상 스킨(Ts)뿐, 서브스트레이트는 대기와 직접
    결합하지 않는다.

    입력: `Tg`(L,J,I 대기온도 그리드), `qv_g`(L,J,I 대기비습 그리드)는 이미
    `SIDycore.to_grid()`/트레이서 상태에서 뽑아온 것. 이 함수는 최하층(k=L-1)만
    수정하고 나머지 층은 손대지 않는다 — 호출부가 `Tg[-1]`/`qv_g[-1]`를 갱신한
    뒤 `sp.grid_to_spec(Tg)`로 다시 스펙트럴에 넣는 것까지 책임진다(SIHeldSuarez.
    apply()와 동일한 그리드<->스펙트럴 왕복 패턴, 호출부 예시는
    `dycore/coupled_step.py`).

    반환: (Ts_new, T_sub_new, Tg_new, qv_g_new, fluxes). `Tg`/`qv_g`는 최하층만
    갱신된 새 텐서(원본은 변경하지 않음, in-place 아님 — 스펙트럴 상태 관리
    규율과 일관되게 항상 새 텐서를 반환). `T_sub_new`는 해양 셀에서는 원값
    그대로(k_g=0이라 서브스트레이트 개념 자체가 없음, 호출부가 굳이 마스킹할
    필요 없음 — `surface_flux_step`이 이미 `params.land_mask`로 처리함).
    """
    t_atm_lowest = Tg[-1]
    qv_atm_lowest = qv_g[-1]
    p_atm_lowest = ps  # 최하층 sigma~1 근방이라 지표기압으로 근사(단일층 벌크공식 관행)

    Ts_new, T_sub_new, fluxes = surface_flux_step(
        Ts,
        T_sub,
        params,
        sw_absorbed_by_surface=sw_absorbed_by_surface,
        lw_down=lw_down,
        t_atm=t_atm_lowest,
        qv_atm=qv_atm_lowest,
        p_atm=p_atm_lowest,
        wind_speed=wind_speed,
        dt=dt,
    )

    # --- 경계층 플럭스 주입: 최하층 대기 T/qv 텐던시 (지표와 크기는 같고 부호만 반대) ---
    dm_lowest = dp_lowest / _units.G  # kg/m^2, 최하층 단위면적 질량
    dT_atm = dt * fluxes.sh / (_units.CP_D * dm_lowest)
    dqv_atm = dt * fluxes.evap / dm_lowest

    Tg_new = Tg.clone()
    qv_g_new = qv_g.clone()
    Tg_new[-1] = Tg[-1] + dT_atm
    qv_g_new[-1] = (qv_g[-1] + dqv_atm).clamp(min=0.0)

    return Ts_new, T_sub_new, Tg_new, qv_g_new, fluxes


verify_all_tagged(__name__, globals())
