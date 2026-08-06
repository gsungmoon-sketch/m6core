"""clouds/coupling.py — 구름-지표 SW 결합, 물리적 차폐순서.

계획서(모듈 아키텍처): "clouds/coupling.py — 구름-지표 SW 물리적 차폐순서 결합
(전면재작성, 곱셈 이중적용 금지)". Stage 1 지시(오케스트레이터):

  "오늘 확인된 결함(m5dev가 (1-a_cloud·C)를 이미 표면알베도로 감쇠된 SW 위에 다시
  곱해 알베도를 이중적용하던 것, HH-9/HH-10)을 피해서, 구름이 두꺼울수록 지표알베도의
  영향이 감쇠되는(구름이 지표를 '가리는') 물리적 차폐순서로 설계해라 — 독립곱셈 금지."

HH-9/HH-10 결함의 정체: `swabs`(지표 SW 흡수, **이미** 지표알베도가 반영된 순흡수량)
위에 `(1-a_cloud*C)`를 **또** 곱해서, "지표알베도로 한 번 줄어든 양"과 "구름알베도로
또 줄어든 양"이 서로 독립적인 두 개의 곱셈 필터인 것처럼 처리됐다. 하지만 실제 광학적
순서는 그렇지 않다 — TOA에서 내려오는 SW는 **먼저 구름을 지나고(구름이 일부를
반사/흡수)**, 그 다음에야 **지표에 도달해서** 지표알베도로 반사/흡수된다. 구름과
지표는 "같은 입력에 각자 독립적으로 곱해지는 두 필터"가 아니라 "직렬로 연결된 광학
경로"다 — 이 순서를 바꾸면 안 된다(직렬 순서를 지키면 구름이 두꺼울수록(C*a_cloud->1)
지표에 도달하는 SW 자체가 0에 가까워지므로, 지표알베도가 얼마든 상관없이 지표흡수가
0으로 수렴한다 — "구름이 지표를 가린다"는 물리가 수식에 자동으로 들어있다).

이 파일의 함수는 **TOA(또는 구름 진입 직전) 원시 SW 플럭스**를 입력으로 받고, 구름과
지표를 하나의 함수 안에서 순서대로(직렬로) 적용한다 — 그래서 "이미 알베도가 반영된
값에 또 곱하는" 실수 자체가 인터페이스상 불가능하다(HH-9/HH-10처럼 서로 다른 코드
경로에서 각각 필터를 곱하는 패턴을 원천적으로 막는 설계).
"""
from __future__ import annotations

from dataclasses import dataclass

import torch

from ..core.tags import ConstSource, const, verify_all_tagged

__all__ = [
    "CloudSurfaceSWResult",
    "surface_shortwave",
    "SURFACE_ALBEDO_OCEAN",
    "CLOUD_ALBEDO_DEFAULT",
]


@const(
    source=ConstSource.OBS,
    ref=(
        "해양 지표알베도 — STAGE0_BASELINE.md '해빙 알베도' 행의 OCEAN_ALBEDO=0.06 "
        "(실측, 단독기여 명확)을 그대로 승계. 원 출처는 REGISTRY.md/문헌대조 완료 "
        "항목(계획서 §완료판정기준 3: 이미 문헌대조 완료된 항목은 재유도 후에도 "
        "동일 근거로 재확인돼야 함 — 이 값이 그 재확인 대상)"
    ),
)
def SURFACE_ALBEDO_OCEAN():
    return 0.06


@const(
    source=ConstSource.FREE,
    ref=(
        "구름(광학적으로 두꺼운 덮개 가정) SW 알베도 — m5dev spectral_frierson.py "
        "PROBE-19 주석이 '물리적 범위 0.5~0.8'이라 밝혔지만 실제로는 다른 노브와 "
        "동시보정된 값(문헌 단독채택 아님) — 계획서 Stage0 표가 구름폐쇄 전체를 "
        "③FREE(EKI 대상)로 분류한 것과 동일하게 여기서도 FREE. 0.5~0.8 범위는 "
        "sanity bound로만 참고. **2026-08-06 재보정(1차)**: 미조정 0.60(구조기본값)이 "
        "OLR초과원인 조사에서 SW_CRE 과다(-81.3 vs 참조 -25~-45)의 핵심 원인으로 "
        "확정돼, `gates/registry.py::M5DEV_SEED['a_cloud']`의 cpdf_maineki "
        "프로덕션 재보정값(0.2329)으로 1차 교체. **2026-08-06 재보정(2차, 최종)**: "
        "cpdf_maineki값은 m5dev(무차원 코드)에서 역산된 값이라 m6core(SI 재설계)에 "
        "그대로 맞다는 보장이 없음을 인지, net_toa 하나만 보고 맞추면 SW_CRE/LW_CRE "
        "가 서로 다른 방향으로 어긋난 채 상쇄만 되는 '보상오차' 함정(CMIP6급 모델도"
        "겪는 것으로 문헌조사 확인, PROGRESS.md 참고)을 피하기 위해 SW_CRE(-45)/"
        "LW_CRE(27) **개별** 관측목표를 동시에 만족하는 조합을 60일 진단 3점+선형"
        "민감도 역산으로 직접 탐색 — 결과 a_cloud=0.3433에서 SW_CRE=-45.46(거의 "
        "정확), epsilon_c=0.1277과 함께 LW_CRE=28.00(거의 정확) 동시 달성 실측 "
        "확인(단, net_toa는 여전히 -17.3 잔차 — 구름계수와 무관한 별도원인이 있다는 "
        "뜻, 대류조정 저온편향 조사로 이관, PROGRESS.md 참고). "
        "**2026-08-06 재보정(3차, 옵션C 이후 재탐색)**: 그 직후 moist/convect.py의 "
        "대류트리거를 Isca식 deep/shallow 분리(옵션C)로 재설계하면서 구름장(공간분포)이 "
        "바뀌어 2차값(0.3433/0.1277)이 stale해짐 - 별도 clear-sky 조사에서 all-sky "
        "SW_CRE가 -45.46(2차 달성치)에서 -76.03으로 재이탈한 것을 부수적으로 발견"
        "(cf는 오히려 0.577에서 0.4235로 감소했는데도 반사는 심해짐, 계수는 그대로인데 "
        "그 계수가 곱해지는 구름장 자체가 달라졌다는 뜻). 이번 재탐색은 먼저 이전과 "
        "동일하게 60일 진단 3점+선형민감도로 시도했으나(a_cloud*=0.3994/epsilon_c*=0.1677, "
        "60일 tail에서 SW_CRE=-44.99/LW_CRE=27.86로 거의 정확해 보였음) 그 계수로 실제 "
        "150일 검증런을 돌리자 tail(day>=100)에서 SW_CRE=-37.73/LW_CRE=14.28로 크게 "
        "벗어남을 확인(LW_CRE가 day30=40.06에서 day150=12.78까지 단조감소 - 60일 "
        "시점은 아직 전이상태였다는 뜻, 60일 진단 자체가 옵션C 이후 구름장에서는 "
        "신뢰불가로 판정). 이에 탐색 전체를 150일 tail(day>=100) 기준으로 재수행"
        "(기준점 재측정 SW_CRE=-32.74/LW_CRE=11.41, a_cloud/epsilon_c 개별 프로브로 "
        "dSW_CRE/da_cloud=-89.07, dLW_CRE/depsilon_c=68.00 재산정) - 1차 역산점"
        "(a_cloud=0.4866/epsilon_c=0.3569)의 150일 검증이 SW_CRE=-47.01/LW_CRE=25.98로 "
        "근접했으나 잔차가 남아 있어 그 결과를 새 기준점 삼아 뉴턴보정 1회 추가 수행, "
        "최종 a_cloud=0.4696/epsilon_c=0.3719에서 150일 tail(day>=100, n=51) 실측 "
        "SW_CRE=-46.08(목표 -45.5, 오차 0.58)과 LW_CRE=26.39(목표 27.0, 오차 0.61) "
        "동시 달성 확인(net_toa=-19.57, SNOWBALL=NORMAL, diverged=False). 재현성 검증: "
        "동일 파라미터(0.3433/0.1277)로 완전히 새 프로세스에서 150일런을 재실행해 "
        "기준점이 소수점까지 정확히 재현됨을 확인(SW_CRE=-32.74/LW_CRE=11.41 동일) - "
        "이 코드베이스에 물리경로상 RNG가 없어(전수 grep 확인) 모델이 결정론적이고, "
        "따라서 60일-150일 괴리는 chaos/난수가 아니라 순수 전이상태(spin-up) 차이임을 "
        "확정(PROGRESS.md 참고). "
        "**2026-08-06 재보정(4차, TOA 폐합 최종 — 청천 알베도 보정 이후)**: 청천 알베도 "
        "보정(ICE_ALBEDO 0.55/H_ICE_ALBEDO_RAMP_M 0.50/LAND_ALBEDO 0.25, ASR_clear "
        "287.44 명중) 후 신기준선(300일 tail day220-300)에서 SW_CRE=-61.02로 재이탈 "
        "(목표 -45.5 — CERES EBAF ~-45.7/-45.8, Loeb et al. 2018·Liu et al. 2021 근거로 "
        "gates/benchmark.py OBS_TARGETS와 단일화). frozen-state 오버레이 2D 스윕(고정 "
        "상태에서 SW_CRE(a)=-<S(1-alb_sfc)c_col>a 정확 선형, 실측 기울기 -129.94 W/m2/"
        "단위 a, 오버레이-실경로 항등성 오차 0.0)과 '적분 중 상태 재조정' frozen 편향 "
        "gain=0.9(3차 프로브 실측 0.93, 3차 최종스텝 LW 비율 0.90, OLR 에이전트 0.806 "
        "하한 — PROGRESS.md 4차 재보정 절)을 반영해 0.4696 -> 0.335 채택"
        "(epsilon_c=0.331과 동시, 500일 프로그노스틱 확정런 실측은 PROGRESS.md 참고). "
        "**뉴턴 1스텝 재조정(같은 날)**: 0.335의 500일 확정런 실측이 온난화 표류 "
        "미평형(late day460-500 SW_CRE=-36.63/net_toa=+7.75/sst_eq 303.2 상승 지속, "
        "fullyear SW_CRE=-42.08로 하한 +1.4 이탈) - 워밍 상태에서 구름 차폐가 추가 "
        "약화되는 양의 상태 되먹임으로 frozen gain 가정(0.9)이 과소 판명. 2-상태 "
        "보간(a=0.4696 냉각상태 vs a=0.335 온난상태 실측: dSW_CRE/da=-181, "
        "dnet_toa/da=-140, 되먹임 포함 기울기)으로 SW_CRE=-45.5와 net_toa=+0.75가 "
        "동시 수렴하는 0.335 -> 0.385 채택(epsilon_c=0.331 유지 - LW_CRE 전 창 "
        "목표권), 500일 재검증 실측은 PROGRESS.md 4차 재보정 절 참고. "
        "**브래키팅 보간 최종 런(같은 날, 관리자 승인)**: 0.385의 500일 실측이 "
        "반대편(한랭측) 이탈(full-year SW_CRE=-48.75/net_toa=-4.10) - 1차(0.335, "
        "온난측 SW -42.08/net +4.67)와 목표를 양쪽에서 브래키팅. full-year 실측 "
        "민감도 dnet_toa/da=-175.3, dSW_CRE/da=-133.4의 선형보간 근(net=+0.75 기준 "
        "a=0.3573, SW=-45.5 기준 a=0.3606)에서 가장 타이트한 net 밴드(+0.6~1) "
        "중심을 우선해 0.385 -> **0.357** 채택(epsilon_c=0.331 유지). 확정 판정은 "
        "870일 런의 2년 정수 평균 창(day140-870.5, 계절위상 완전 소거) - 실측은 "
        "PROGRESS.md 4차 재보정 최종 절 참고. "
        "**EEI 미세조준(같은 날, 관리자 결정)**: 0.357의 870일 2년 창 실측이 "
        "SW_CRE=-45.15/LW_CRE=+26.70 PASS·net_toa=-0.41(균형 폐합급이나 기준상태를 "
        "'현재 지구 EEI 재현 +0.6~1'로 확정) - 실측 민감도 dnet/da=-175.3으로 "
        "net -0.41 -> +0.8(밴드 중심) 조준 Δa=-0.0069 -> 0.357 -> 0.350 시도. 870일 "
        "재검증 실측 net_toa=+2.06(2년 창, 말기 추세 +0.79/100d 온난 표류)으로 밴드 "
        "상한 초과 - Δa=-0.007에 Δnet=+2.47(유효 기울기 -353, 선형 예측 -175의 2배) "
        "= 런간 재현성 ±1 W/m2급, 폭 0.4의 EEI 밴드는 단일런 노브 조준 불가 실측. "
        "**최종 확정(같은 날, 관리자 최종 결정)**: 기준상태를 EEI 재현이 아니라 "
        "**균형 piControl(net≈0)**로 재정의(CO2 실험 컨트롤의 정석) - a_cloud "
        "**0.357 복귀**(0.350 시도는 민감도·노이즈 실측 자료로 보존, PROGRESS.md "
        "참고). 0.357/eps_c=0.331의 870일 2년 창 실측 SW_CRE=-45.15/LW_CRE=+26.70/"
        "net_toa=-0.41(|N|<0.5, piControl 관행 충족, 말기 추세 -0.02/100d 평형)로 "
        "**TOA 폐합 인증** - 이 상태가 CO2 abrupt2x 실험의 piControl 기준(컨트롤 런)"
    ),
)
def CLOUD_ALBEDO_DEFAULT():
    return 0.357


@dataclass(frozen=True)
class CloudSurfaceSWResult:
    """`surface_shortwave()`의 반환값 — 각 단계별 플럭스를 전부 남겨 에너지보존을
    스모크런에서 즉시 검산할 수 있게 한다(core/smoke_gate.py의 판정 dataclass와
    동일한 설계 패턴: 불리언 하나만 주지 않고 중간 진단을 함께 반환)."""

    sw_toa: torch.Tensor
    reflected_by_cloud: torch.Tensor  # 구름이 우주로 직접 반사(지표를 아예 못 봄)
    transmitted_to_surface: torch.Tensor  # 구름을 통과해 지표에 실제 도달한 몫
    absorbed_by_surface: torch.Tensor  # 지표가 흡수(순수 지표에너지수지 입력)
    reflected_by_surface: torch.Tensor  # 지표가 반사(우주로 재이탈, 구름 재흡수는 미모델링)
    toa_absorbed_total: torch.Tensor  # ASR = sw_toa - reflected_by_cloud - reflected_by_surface


def surface_shortwave(
    sw_toa: torch.Tensor,
    cloud_fraction: torch.Tensor,
    *,
    cloud_albedo: float = CLOUD_ALBEDO_DEFAULT,
    surface_albedo: float = SURFACE_ALBEDO_OCEAN,
) -> CloudSurfaceSWResult:
    """TOA(구름 진입 직전) SW로부터 구름->지표 **직렬** 차폐순서로 지표흡수를 구한다.

    순서(물리적 광학경로, 절대 병렬/독립곱셈으로 바꾸지 않는다):
      1. 구름이 `cloud_fraction*cloud_albedo` 몫을 우주로 직접 반사 —
         이 몫은 지표를 전혀 보지 못하므로 `surface_albedo`와 무관.
      2. 나머지(`1 - C*a_cloud`)만 지표에 실제 도달(transmitted_to_surface).
      3. 지표는 도달한 몫 중 `surface_albedo`만큼 반사, 나머지를 흡수.

    "구름이 두꺼울수록 지표알베도의 영향이 감쇠"됨을 함수적으로 보장: C*a_cloud->1
    이면 transmitted_to_surface->0 이므로, surface_albedo 값과 무관하게
    absorbed_by_surface->0 (지표알베도가 곱해질 대상 자체가 사라짐 — 구름이 지표를
    "가린다"는 물리가 자동으로 성립).

    HH-9/HH-10 재발 방지 assert: `sw_toa`가 이미 알베도로 감쇠된 값이 아니라
    순수 입사 플럭스라는 것을 완전히 보장할 수는 없지만(호출부 책임), 적어도
    반환값들이 에너지보존(sw_toa = reflected_by_cloud + absorbed_by_surface +
    reflected_by_surface)을 만족하는지는 이 함수 안에서 항상 self-check한다 —
    독립곱셈 버그가 있었다면 이 항등식이 깨진다.
    """
    if not (0.0 <= cloud_albedo <= 1.0):
        raise ValueError(f"cloud_albedo는 [0,1] 이어야 함: {cloud_albedo}")
    # Stage3 확장: surface_albedo가 스칼라(float)뿐 아니라 (J,I) 격자 텐서(land/ocean
    # 알베도 분포, surface/land.py::SurfaceParams.albedo)로도 들어올 수 있다 —
    # `0.0 <= tensor <= 1.0` 형태의 파이썬 체인비교는 다중원소 텐서에서 즉시 에러이므로
    # 텐서화해서 범위검사(원래 스칼라 경로와 완전히 동일한 유효범위 판정을 유지).
    sa = torch.as_tensor(surface_albedo)
    if bool((sa < 0.0).any()) or bool((sa > 1.0).any()):
        raise ValueError(f"surface_albedo는 [0,1] 이어야 함: {surface_albedo}")
    if (cloud_fraction < 0.0).any() or (cloud_fraction > 1.0).any():
        raise ValueError("cloud_fraction은 [0,1] 이어야 함")

    cloud_reflect_frac = (cloud_fraction * cloud_albedo).clamp(0.0, 1.0)
    reflected_by_cloud = sw_toa * cloud_reflect_frac

    transmitted_to_surface = sw_toa * (1.0 - cloud_reflect_frac)  # 1단계 통과 후 지표행

    absorbed_by_surface = transmitted_to_surface * (1.0 - surface_albedo)
    reflected_by_surface = transmitted_to_surface * surface_albedo

    toa_absorbed_total = sw_toa - reflected_by_cloud - reflected_by_surface

    # self-check: 직렬 차폐 항등식(에너지보존) — HH-9/HH-10류 독립곱셈 버그였다면
    # sw_toa != reflected_by_cloud + absorbed_by_surface + reflected_by_surface 가 된다.
    residual = sw_toa - (reflected_by_cloud + absorbed_by_surface + reflected_by_surface)
    max_residual = float(residual.abs().max()) if residual.numel() else 0.0
    if max_residual > 1e-6 * (float(sw_toa.abs().max()) + 1.0):
        raise AssertionError(
            f"구름-지표 SW 직렬 차폐 에너지보존 위반(잔차={max_residual:.3e}) — "
            "이중곱셈/이중차감 버그 의심(HH-9/HH-10 재발 점검)"
        )
    # absorbed_by_surface는 toa_absorbed_total과 항상 같아야 한다(투명대기 가정:
    # 대기 자체는 SW를 흡수하지 않고 구름/지표만 상호작용) — 컬럼모델이 대기 SW
    # 흡수를 도입하면 이 항등식도 함께 갱신해야 한다는 것을 명시.
    consistency = float((toa_absorbed_total - absorbed_by_surface).abs().max()) if residual.numel() else 0.0
    if consistency > 1e-6 * (float(sw_toa.abs().max()) + 1.0):
        raise AssertionError(
            f"TOA 흡수와 지표흡수 불일치(투명대기 가정 위반, 잔차={consistency:.3e})"
        )

    return CloudSurfaceSWResult(
        sw_toa=sw_toa,
        reflected_by_cloud=reflected_by_cloud,
        transmitted_to_surface=transmitted_to_surface,
        absorbed_by_surface=absorbed_by_surface,
        reflected_by_surface=reflected_by_surface,
        toa_absorbed_total=toa_absorbed_total,
    )


verify_all_tagged(__name__, globals())
