"""radiation/bands.py — bands4 재설계: dry/water 텐서필드 배타분리.

계획서(~/.claude/plans/optimized-sniffing-llama.md, 모듈 아키텍처):
"radiation/bands.py — bands4 재설계, dry/water/위도구조를 별도 텐서필드로 배타분리
(전면재작성)". Stage 1 지시(오케스트레이터):
  "기존 m5dev spectral_frierson.py의 _tau_water()가 위도구조 tau_s와 kappa·W를
  이중으로 더하던 결함(RAD-1)을 피하기 위해, dry(위도구조 없는 well-mixed 성분)와
  water(위도·습윤도 의존 성분)를 처음부터 별도 텐서필드(tau_dry_band, tau_h2o_band)로
  명확히 분리해서 절대 더해지지 않게(또는 더해질 때 이중이 아님을 assert로 보장)
  설계해라."

RAD-1 결함의 정체 (m5dev/sphere/spectral_frierson.py 감사로 확인, wiki/AUDIT-LOG.md
2026-07-28 "RAD-1"): 원래 `tau_int`(= tau_s(phi)*sigmah^TAU_EXP, TAU_EQ>TAU_POLE인
위도구조)가 수증기 온실효과를 "대리"하던 항이었는데, 나중에 `_tau_water()`가
`kappa*W`(실제 수증기 경로적분)를 그 위에 또 더해서 같은 물리효과(수증기 온실)가
두 항에 걸쳐 이중계상됐다. 이 파일은 애초에 그 둘을 절대 같은 텐서에 합쳐두지 않는
방식으로 재설계한다:

  - `tau_dry_band` : well-mixed 건조기체(CO2 등) 성분. **위도/습윤도 구조 없음** —
    연직(sigma) 형상함수만 가진다. 물리적으로 "well-mixed"란 정의상 수평균질이므로
    위도 의존성을 갖는 것 자체가 구조적 오류(RAD-1의 근본원인)였다.
  - `tau_h2o_band` : 수증기 경로(W, 실제 qv 적분) 의존 성분. 위도/습윤도 구조는
    W 자체(실제 습윤장)로부터만 들어온다 — 정적 위도 프로파일을 따로 갖지 않는다.

두 텐서는 `combined_tau()` **단 하나의 함수**에서만 합산이 허용된다 — 다른 어디서도
`tau_dry_band + tau_h2o_band` 형태의 덧셈을 하지 않는다는 것이 "이중계상 원천봉쇄"의
핵심 설계 규율이다(RAD-1은 두 항이 서로 다른 코드 경로에서 따로 계산되다 합쳐진 것이
문제였음 — 단일 진입점으로 좁히면 재발이 구조적으로 불가능해진다).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import torch

from ..core.tags import ConstSource, const, verify_all_tagged

__all__ = [
    "Band",
    "CO2_PPM_REF",
    "K_CO2_BAND3",
    "K_CO2_BAND3_CLEAR",
    "default_bands4",
    "dry_optical_depth_profile",
    "h2o_optical_depth_profile",
    "combined_tau",
    "band_transmission",
    "check_band_saturation",
    "BandSaturationReport",
]


# ---------------------------------------------------------------------------
# 밴드 스펙: dry/water 스케일은 계획서 Stage0 표가 이미 ③FREE로 명시한 항목
# ("복사" 행: "밴드별 tau_scale/kwv_scale") — 여기서도 동일하게 FREE 태깅한다.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Band:
    """picket-fence 밴드 하나의 스펙(전부 무차원 스케일 인자 + Planck 가중치).

    `tau_dry_scale`/`tau_h2o_scale`는 아래 `dry_optical_depth_profile`/
    `h2o_optical_depth_profile`이 만든 "형상함수"(sigma 프로파일 / 실제 수증기
    경로적분)에 곱해지는 밴드별 배율일 뿐 — 형상 자체를 밴드가 다시 정의하지
    않는다(형상과 스케일의 분리도 이중계상 방지 설계의 일부).
    """

    name: str
    frac: float  # Planck weight b_i, sum_i frac_i == 1
    tau_dry_scale: float  # ③FREE, well-mixed(dry) 성분 배율(위도구조 없음)
    tau_h2o_scale: float  # ③FREE, 수증기경로(water) 성분 배율
    has_dry: bool = True
    has_h2o: bool = True


@const(
    source=ConstSource.FREE,
    ref=(
        "밴드1(H2O 원적외 회전대) dry 배율 — 계획서 Stage0 표 '복사' 행이 명시한 "
        "③자유변수(밴드별 tau_scale). 오늘(2026-08-05) tau_dry=3.5만으로 H2O "
        "코어밴드가 완전포화된 반례가 확인됐으므로, 이 기본값은 sub-saturated "
        "영역이 남도록 작게 시작한다(check_band_saturation으로 실증, 아래 self-check)"
    ),
)
def BAND1_TAU_DRY_SCALE():
    return 0.15


@const(
    source=ConstSource.FREE,
    ref=(
        "밴드1(H2O 원적외) water 배율 — ③자유변수(밴드별 kwv_scale). "
        "2026-08-06 clear-sky OLR 잔차 보정(2차): 구조수정 4건(convect β 물보존, "
        "leapfrog 양 시간레벨, 마찰·하이퍼확산 KE 열환원, Tref 가중 교정) 반영 "
        "300일 통합검증 기준선 OLR_clear=262.69(tail day220-300, obs 264.5 대비 "
        "잔차 -1.81). 이 밴드는 line-core 선포화 영역이라 문헌 앵커 부재 = "
        "OLR_clear 관측 타깃팅이 유일한 보정 경로(FREE). frozen-state 오버레이 "
        "스윕(300일, B1x B2 7x5=35조합) + 실측 되먹임 편향 보정(직전 에피소드 "
        "frozen ΔOLR +20.95 vs 실측 +16.89, gain=0.806 — 기록관 의문⑥ 회신)으로 "
        "frozen 목표 Δ=+1.81/0.806=+2.25에 최근접한 (B1=0.95, B2=0.475) 조합 "
        "채택(frozen +2.24, 단독 delta 가법성 확인: B1단독 +0.77 + B2단독 +1.47 "
        "= 조합 +2.24). 500일 프로그노스틱 확정 런 검증은 PROGRESS.md 참고. "
        "1.0 → **0.95**."
    ),
)
def BAND1_TAU_H2O_SCALE():
    return 0.95


@const(
    source=ConstSource.FREE,
    ref="밴드2(H2O 진동-회전대) dry 배율 — ③자유변수",
)
def BAND2_TAU_DRY_SCALE():
    return 0.10


@const(
    source=ConstSource.FREE,
    ref=(
        "밴드2(H2O 진동-회전대) water 배율 — ③자유변수. "
        "2026-08-06 clear-sky OLR 잔차 보정(2차): BAND1_TAU_H2O_SCALE 독스트링과 "
        "같은 세션·같은 근거(300일 기준선 262.69, 잔차 -1.81, frozen 스윕+gain "
        "0.806 편향보정, B3/4는 문헌범위 앵커 유지·tau_dry 불변). "
        "0.55 → **0.475**."
    ),
)
def BAND2_TAU_H2O_SCALE():
    return 0.475


@const(
    source=ConstSource.FREE,
    ref=(
        "밴드3(CO2 15um 인접) dry 배율 — well-mixed CO2 성분이 주력이므로 dry가 "
        "상대적으로 크고 water는 약한 continuum만. ③자유변수"
    ),
)
def BAND3_TAU_DRY_SCALE():
    return 0.55


@const(
    source=ConstSource.FREE,
    ref=(
        "밴드3(CO2 15um 인접) water 배율(약한 continuum) — ③자유변수. "
        "2026-08-06 clear-sky OLR 결손(-22.4 W/m², 242.1 vs obs 264.5) 수정: "
        "코드조사(PROGRESS.md '형상함수 스케일 불일치' 절)+병렬 문헌조사(HITRAN2016/"
        "Koll et al. 2026 continuum kappa≈0.004 m²/kg)가 독립적으로 확인한 대로, "
        "기존 0.08은 문헌 continuum 값 대비 ~20배 과대(h2o_shape가 실제 수증기경로 "
        "W[kg/m²]인데 dry_shape의 [0,1] 무차원 스케일과 같은 배율 관례를 썼던 결함 — "
        "tau_dry_scale은 이 조사에서 미수정, 판단은 co2_15um/window만). GPU 150일 "
        "결합런 실측(frozen-state 사전스윕 + 실제 프로그노스틱 재실행, 아래 "
        "BAND4_TAU_H2O_SCALE 독스트링·PROGRESS.md 참고)으로 문헌범위(0.004~0.01) "
        "상단(0.01, 최소축소=가장 보수적) 선택 — 0.004~0.008은 frozen-state 사전스윕에서 "
        "이미 목표(264.5)를 더 크게 초과했다. 0.08 → **0.01**."
    ),
)
def BAND3_TAU_H2O_SCALE():
    return 0.01


@const(
    source=ConstSource.FREE,
    ref=(
        "밴드4(대기창 8-12um) dry/water 배율 — 정의상 거의 투명해야 하므로 둘 다 "
        "작게. ③자유변수"
    ),
)
def BAND4_TAU_DRY_SCALE():
    return 0.03


@const(
    source=ConstSource.FREE,
    ref=(
        "밴드4(대기창) water 배율(약한 continuum, 온난화 시 창이 닫히는 효과) — "
        "③자유변수. 2026-08-06 clear-sky OLR 결손(-22.4 W/m², 242.1 vs obs 264.5) "
        "수정: 병렬 문헌조사(Isca GEEN continuum 스킴 실제 GCM 재보정치 0.004~0.0144 "
        "m²/kg)가 기존 0.05를 3.5~12.5배 과대로 판정(BAND3_TAU_H2O_SCALE 독스트링과 "
        "동일 근거·같은 세션). GPU 150일 결합런 실측(N=21,L=20,dt=1800s,float64,cuda, "
        "land_enabled=True, tail day100-150 n=51): 수정 전 baseline OLR_clear=245.96 "
        "(SW_CRE=-56.68/LW_CRE=32.66/net_toa=+7.62, a_cloud=0.4696/epsilon_c=0.3719 "
        "기준, coupled_step.py net_toa 면적가중 수정 반영 후). frozen-state(대기상태 "
        "고정, 되먹임 미반영) 1차근사 스윕으로 문헌범위 그리드(BAND3 0.004~0.01 x "
        "BAND4 0.01~0.0144) 12조합 전수조사 — 전 조합이 목표(+18.54 필요)를 초과했고 "
        "그 중 (BAND3=0.01, BAND4=0.0144)가 초과폭 최소(frozen 근사 OLR_clear≈266.91, "
        "+2.4 초과)라 최종후보로 선택. 실제 프로그노스틱 재실행(피드백 포함, 150일)으로 "
        "재검증한 최종수치는 PROGRESS.md 'water 밴드계수 클리어스카이 OLR 수정' 절 참고 "
        "— frozen 근사는 exp(-(tau_dry+tau_h2o)) 비선형성 때문에 실제와 다를 수 있다는 "
        "경고를 그대로 실증(뗏목 원칙, '해결'로 사전기록하지 않음). 0.05 → **0.0144**."
    ),
)
def BAND4_TAU_H2O_SCALE():
    return 0.0144


@const(
    source=ConstSource.FREE,
    ref=(
        "4개 밴드의 Planck 가중치(sum=1). 문헌 스펙트럼 분해가 아니라 picket-fence "
        "근사의 설계선택이므로 FREE — spectral_band.py 원 설계(50/30/20, 3밴드)를 "
        "4밴드로 재분해한 근사치일 뿐 문헌 대조 대상 아님"
    ),
)
def BAND_FRACS():
    # 반환은 튜플이라 verify_all_tagged의 int/float 스캔 대상이 아니지만(대문자
    # 상수 관례는 지키되 실제로는 편의상 태깅), 아래 default_bands4()에서 그대로
    # 풀어쓴다. 각 원소를 여기 한곳에 모아 sum==1 self-check을 걸기 위함.
    return (0.40, 0.25, 0.25, 0.10)


assert abs(sum(BAND_FRACS) - 1.0) < 1e-12, "밴드 Planck 가중치 합은 반드시 1"


# ---------------------------------------------------------------------------
# CO2 농도 노브 (2026-08-06, PROGRESS.md "CO2 표현 적절성 검토" 후속 구현):
# BAND3(co2_15um) tau_dry_scale에 로그법칙 가산 k·ln(co2_ppm/280)을 적용한다 —
# m5dev sphere/spectral_band.py의 성숙한 선행 설계(tau_CO2=kco2·ln(ppm/280))의
# BAND3 이식. co2_ppm=280(기본)이면 가산 연산 자체가 없어 종전과 byte-identical
# (PROBE-08 dry-gate 관례).
# ---------------------------------------------------------------------------


@const(
    source=ConstSource.OBS,
    ref=(
        "CO2 기준(산업화 이전) 농도 280 ppm — Myhre et al. 1998(GRL 25, 2715) "
        "단순화 강제력식 F=5.35·ln(C/C0)의 표준 기준점이자 m5dev "
        "sphere/spectral_band.py 로그법칙(tau_CO2=kco2·ln(ppm/280))과 동일 앵커. "
        "정의상의 기준점(비튜닝)이므로 OBS. co2_ppm==CO2_PPM_REF이면 ln항=0 → "
        "가산 경로 자체를 타지 않음(byte-identical dry-gate)"
    ),
)
def CO2_PPM_REF():
    return 280.0


@const(
    source=ConstSource.FREE,
    ref=(
        "BAND3(co2_15um) 로그법칙 CO2 가산계수(all-sky-cal, 1차 권고) — "
        "PROGRESS.md 'CO2 표현 적절성 검토' §2 frozen 순간강제력 실측(2026-08-06, "
        "300일 결합런 tail day220-300 n=81, 항등성 maxdiff 0.0)에서 F_allsky="
        "3.7 W/m²(Myhre 1998, 5.35·ln2) 역산: allsky-cal m*=1.54 → Δτ₃=+0.295 → "
        "k=Δτ/ln2=0.426≈0.43. Myhre 3.7은 all-sky 조정강제력이고 IPCC ECS 대역도 "
        "all-sky 기준이므로 all-sky 보정이 정합(1차 권고). 보정은 2xCO2 한 점 — "
        "배증당 강제력 감쇠 −12%/배증 실측(같은 절 §2), 4x급 실험 시 재보정 권장"
    ),
)
def K_CO2_BAND3():
    return 0.43


@const(
    source=ConstSource.FREE,
    ref=(
        "BAND3 CO2 가산계수(clear-sky-cal, 비교용 옵션) — 같은 frozen 실측에서 "
        "F_clear=3.7 W/m² 역산: clear-cal m*=1.39 → Δτ₃=+0.214 → k=0.309≈0.31. "
        "m5dev fco2_diag.py 독립 보정치 kco2_band=0.308(frac 0.30 밴드계)과 사실상 "
        "일치(교차검증). m5dev C4a의 청천 +3.67 관례와의 비교 가능성 유지용 — "
        "default_bands4(co2_ppm, k_co2_band3=K_CO2_BAND3_CLEAR)로 선택"
    ),
)
def K_CO2_BAND3_CLEAR():
    return 0.31


def default_bands4(
    co2_ppm: float = CO2_PPM_REF, *, k_co2_band3: Optional[float] = None
) -> Tuple[Band, Band, Band, Band]:
    """bands4 기본 스펙 4개. 전부 dry/water 스케일 별도 지정(RAD-1 재발 방지).

    CO2 농도 노브(2026-08-06 후속 구현): `co2_ppm != CO2_PPM_REF`이면 BAND3
    (co2_15um)의 tau_dry_scale에 로그법칙 가산 `k·ln(co2_ppm/CO2_PPM_REF)`를
    적용한다. dry 형상(σ^TAU_EXP)에 실리므로 연직형상은 기존 well-mixed와 동일 —
    스케일만 커진다. k 선택: `k_co2_band3=None`(기본) → K_CO2_BAND3(all-sky-cal
    0.43, 1차 권고), K_CO2_BAND3_CLEAR(0.31) 전달 시 clear-cal 비교용.

    **dry-gate(byte-identical) 보장**: co2_ppm == CO2_PPM_REF(기본)이면 아래
    분기가 가산 부동소수 연산을 아예 수행하지 않고 종전과 완전히 동일한 튜플
    구성을 반환한다 — 기존 무인자 호출과 결과 byte-identical(PROBE-08 게이트
    관례, tests/test_co2_forcing.py가 상시 검증).
    """
    f1, f2, f3, f4 = BAND_FRACS
    band3_dry = BAND3_TAU_DRY_SCALE
    if co2_ppm != CO2_PPM_REF:
        if not (co2_ppm > 0.0):
            raise ValueError(f"co2_ppm은 양수여야 한다: {co2_ppm!r}")
        k = float(K_CO2_BAND3 if k_co2_band3 is None else k_co2_band3)
        band3_dry = float(BAND3_TAU_DRY_SCALE) + k * math.log(
            co2_ppm / float(CO2_PPM_REF)
        )
        if band3_dry < 0.0:
            raise ValueError(
                f"co2_ppm={co2_ppm}에서 BAND3 tau_dry_scale이 음수({band3_dry:.4f}) — "
                "로그법칙 가산의 유효범위를 벗어남(광학두께 성분은 음수 불가, "
                "combined_tau 규율과 동일)"
            )
    return (
        Band("h2o_far_ir", f1, BAND1_TAU_DRY_SCALE, BAND1_TAU_H2O_SCALE),
        Band("h2o_vib_rot", f2, BAND2_TAU_DRY_SCALE, BAND2_TAU_H2O_SCALE),
        Band("co2_15um", f3, band3_dry, BAND3_TAU_H2O_SCALE),
        Band("window_8_12um", f4, BAND4_TAU_DRY_SCALE, BAND4_TAU_H2O_SCALE),
    )


# ---------------------------------------------------------------------------
# dry/water 형상함수 — 서로 다른 물리 입력을 받는 별도 함수(같은 텐서를 재사용하지
# 않는다는 것 자체가 이중계상 방지의 1차 방어선)
# ---------------------------------------------------------------------------


def dry_optical_depth_profile(
    sigma_interfaces: torch.Tensor, tau_exp: float = 2.0
) -> torch.Tensor:
    """well-mixed(dry) 기체의 연직 형상함수: sigma^tau_exp (위도/습윤도 무관).

    반환은 인터페이스에서의 **형상값**(0..1 근방, 표면=1)일 뿐 아직 밴드 스케일이
    곱해지지 않은 상태 — `Band.tau_dry_scale`은 이 형상 위에 밴드별로 곱해진다.
    """
    return sigma_interfaces.clamp(min=0.0) ** tau_exp


def h2o_optical_depth_profile(qv: torch.Tensor, dp: torch.Tensor, g: float) -> torch.Tensor:
    """수증기 경로(water path) 누적 형상함수: TOA(k=0)부터 인터페이스 k까지의
    비습 qv[L]와 층 압력두께 dp[L](Pa)로부터 실제 수증기 질량경로 W(interface)[L+1]
    (kg/m^2)를 적분한다 — 위도구조를 따로 갖지 않고, 실제 습윤장(qv)에서만 구조가
    들어온다는 것이 RAD-1 수정의 핵심.

    W(0) = 0 (TOA 위는 수증기 없음), W(k+1) = W(k) + qv[k]*dp[k]/g.

    Stage3(3D 결합) 확장: `qv`/`dp`가 (L,)뿐 아니라 (L,J,I)(격자 전체)여도 그대로
    동작하도록 누적버퍼 shape을 `wl.shape`(선행 L차원 제외 나머지 유지)에서
    따온다 — Stage1(단일 컬럼, `wl.shape=(L,)`) 호출부와 완전히 하위호환.
    """
    dm = (dp / g).clamp(min=0.0)  # layer mass per area, kg/m^2
    wl = qv.clamp(min=0.0) * dm
    L = wl.shape[0]
    w_cum = torch.zeros((L + 1,) + wl.shape[1:], dtype=wl.dtype, device=wl.device)
    w_cum[1:] = torch.cumsum(wl, dim=0)
    return w_cum


def combined_tau(
    tau_dry_band: torch.Tensor,
    tau_h2o_band: torch.Tensor,
    *,
    _allow_add: bool = True,
) -> torch.Tensor:
    """두 텐서를 합치는 **유일한 진입점**.

    RAD-1 방지 규율: 이 함수 밖에서 `tau_dry_band + tau_h2o_band` 형태의 덧셈을
    직접 쓰지 않는다 — 코드리뷰/grep 한 번으로 위반을 잡을 수 있게 좁혀둔 것.
    각 입력이 서로 다른 텐서 객체(동일 객체를 dry/water 양쪽에 실수로 넘기는
    aliasing 실수)가 아닌지, 그리고 두 텐서 모두 음수가 아닌지를 assert로 확인한
    뒤에만 더한다.
    """
    if not _allow_add:  # pragma: no cover - 방어적 스위치, 정상 경로에서는 항상 True
        raise AssertionError("combined_tau() 외부 경로에서의 dry+water 합산은 금지")
    if tau_dry_band.data_ptr() == tau_h2o_band.data_ptr():
        raise AssertionError(
            "tau_dry_band와 tau_h2o_band가 같은 텐서 객체를 가리킨다 — RAD-1과 "
            "동일한 aliasing 이중계상 위험, 반드시 별도 텐서로 계산해서 넘길 것"
        )
    if (tau_dry_band < 0).any() or (tau_h2o_band < 0).any():
        raise AssertionError("광학두께 성분은 음수일 수 없다(dry/water 각각)")
    return tau_dry_band + tau_h2o_band


def band_optical_depth(
    band: Band, dry_shape: torch.Tensor, h2o_shape: torch.Tensor
) -> Tuple[torch.Tensor, torch.Tensor]:
    """밴드 하나의 (tau_dry_band, tau_h2o_band)를 **분리된 채로** 반환한다.

    호출부가 두 성분을 각각 들고 있다가 `combined_tau()`로만 합치도록 강제하는
    인터페이스 — 이 함수 자신은 절대 더하지 않는다.
    """
    tau_dry_band = (band.tau_dry_scale * dry_shape) if band.has_dry else torch.zeros_like(dry_shape)
    tau_h2o_band = (band.tau_h2o_scale * h2o_shape) if band.has_h2o else torch.zeros_like(h2o_shape)
    return tau_dry_band, tau_h2o_band


def band_transmission(
    band: Band, dry_shape: torch.Tensor, h2o_shape: torch.Tensor, *, dtau_min: float = 1e-6
) -> torch.Tensor:
    """밴드 하나의 층별 투과율 tr=exp(-dtau), dtau = 인터페이스 tau의 층간 차분.

    dry/water를 `band_optical_depth`로 분리 계산한 뒤 `combined_tau()`를 거쳐서만
    합친다 — 이 함수가 bands.py 안에서 dry+water를 실제로 결합하는 유일한 소비자.
    """
    tau_dry_band, tau_h2o_band = band_optical_depth(band, dry_shape, h2o_shape)
    tau_total = combined_tau(tau_dry_band, tau_h2o_band)  # (L+1,)
    dtau = (tau_total[1:] - tau_total[:-1]).clamp(min=dtau_min)  # (L,)
    return torch.exp(-dtau)


# ---------------------------------------------------------------------------
# 밴드 포화 스윕 (Stage 1 필수 요구사항): sub-saturated 영역이 실제로 존재하는지
# 사전 검증. 오늘 감사에서 확인된 반례(H2O 코어밴드가 tau_dry=3.5만으로 이미
# 투과율≈0으로 완전포화)가 새 설계에서 재발하지 않는지 스윕으로 실증한다.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BandSaturationReport:
    """밴드 하나에 대한 포화 스윕 결과."""

    name: str
    w_values: List[float]  # 스윕한 표면 수증기경로 값들 (kg/m^2)
    transmission_at_surface: List[float]  # 각 W에서의 지표 인터페이스 투과율
    min_transmission: float
    max_transmission: float
    has_subsaturated_regime: bool  # 스윕 범위 내 transmission > SATURATION_TR_FLOOR인 지점 존재?


@const(
    source=ConstSource.FREE,
    ref=(
        "포화 판정 하한 — 투과율이 이 값 미만이면 사실상 '완전포화'(그 밴드는 그 "
        "수증기경로 이상에서 더 이상 정보를 나르지 못함)로 간주한다. 문헌값이 아니라 "
        "check_band_saturation()의 진단 임계값(방법론적 선택)이므로 FREE"
    ),
)
def SATURATION_TR_FLOOR():
    return 1.0e-3


def check_band_saturation(
    bands: Sequence[Band],
    *,
    sigma_top: float = 0.02,
    tau_exp: float = 2.0,
    w_surface_max_kg_m2: float = 60.0,
    n_sweep: int = 25,
) -> List[BandSaturationReport]:
    """dry 형상(고정) + water path W를 0..w_surface_max_kg_m2까지 스윕하며 각 밴드의
    "표면(지표 인터페이스) 투과율"이 W 전 구간에서 완전포화(≈0)로 죽어있지 않은지
    확인한다.

    설계 근거: 오늘 감사에서 기존 모델의 H2O 코어밴드가 `tau_dry=3.5`만으로(즉
    W=0인 완전 건조 상태에서도) 이미 투과율≈0이었다 — dry 성분 단독으로 밴드를
    포화시켜버리면 그 위에 water 성분을 얼마나 더해도 밴드가 나르는 정보가 없어져
    수증기 되먹임 신호 자체가 사라진다. 이 함수는 W=0(dry-only)부터
    W=w_surface_max_kg_m2(습윤 열대 컬럼 수준)까지 스윕해서, 적어도 스윕 구간
    일부에서는 `SATURATION_TR_FLOOR`보다 투과율이 큰(=sub-saturated) 지점이
    있는지를 밴드마다 보고한다.
    """
    sigma_if = torch.tensor([sigma_top, 1.0])  # TOA/지표 2점만으로 표면 형상값 산출
    dry_shape_surface = float(dry_optical_depth_profile(sigma_if, tau_exp)[-1])

    w_values = [w_surface_max_kg_m2 * i / (n_sweep - 1) for i in range(n_sweep)]
    reports: List[BandSaturationReport] = []
    for band in bands:
        trs = []
        for w in w_values:
            tau_dry = band.tau_dry_scale * dry_shape_surface if band.has_dry else 0.0
            tau_h2o = band.tau_h2o_scale * w if band.has_h2o else 0.0
            tau_dry_t = torch.tensor([0.0, tau_dry])
            tau_h2o_t = torch.tensor([0.0, tau_h2o])
            tau_total = combined_tau(tau_dry_t, tau_h2o_t)
            dtau = float((tau_total[1] - tau_total[0]).clamp(min=1e-6))
            trs.append(float(torch.exp(torch.tensor(-dtau))))
        has_sub = any(t > float(SATURATION_TR_FLOOR) for t in trs)
        reports.append(
            BandSaturationReport(
                name=band.name,
                w_values=w_values,
                transmission_at_surface=trs,
                min_transmission=min(trs),
                max_transmission=max(trs),
                has_subsaturated_regime=has_sub,
            )
        )
    return reports


# 자체진단: 태깅 누락 시 임포트 시점 즉시 실패.
verify_all_tagged(__name__, globals())
