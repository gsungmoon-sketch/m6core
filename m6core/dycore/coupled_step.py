"""dycore/coupled_step.py — Stage1(복사+구름+습윤)+Stage2(SI 동역학)+Stage3(지표+
계절+일주기+트레이서수송+대류)+Stage4(해빙+슬랩해양OHT) 전체 결합 3D 통합 스텝 함수.

오케스트레이터 지시(Stage3 작업항목 5): "Stage1 + Stage2 + 이번 Stage(지표+계절+
일주기+트레이서수송)을 전부 결합한 3D 통합 스텝 함수 작성."

이 파일이 하는 일은 **새 물리를 만드는 게 아니라 이미 각자 검증된 8개 모듈
(harmonics/si_solver의 동역학, bands/closure/coupling/thermo의 복사-구름-습윤,
land/seasonal/diurnal의 지표-계절-일주기, transport/convect의 트레이서-대류)을
하나의 시간스텝 순서로 배선**하는 것이다. `radiation/column_rce.py`(Stage1)가
"지표=최하층 대기 공유, 대류조정 없음"으로 뒀던 단순화 두 가지를 이 배선에서
**명시적으로 걷어낸다**(Stage1이 스스로 남긴 "Stage3에서 재검토 대상" 메모,
PROGRESS.md Stage2 확인사항 #1과 정확히 일치):
  - 지표: `surface/land.py`의 진짜 지표 에너지수지(육지 얇은 스킨 vs 해양 슬랩)로
    교체, LW 표면원(source)도 최하층 대기온도가 아니라 실제 `Ts`의 sigma*Ts^4.
  - 대류: `moist/convect.py`의 간이 Betts-Miller 조정을 추가.
Held-Suarez의 `T_eq` 뉴턴이완은 **완전히 제거**한다 — 온도장을 미는 것은 이제
사전고정 목표가 아니라 실제 복사+대류+지표플럭스다(이게 이 Stage에서 처음으로
진짜 빙-알베도 되먹임 루프가 생기는 이유: 극지 SST가 낮아지면 -> 지표알베도가
바뀌진 않지만(해빙모듈은 Stage4) -> 최소한 복사수지 자체가 극저온에서 스스로
닫히거나 안 닫히는지가 실측 가능해진다).

## 한 스텝의 물리 순서 (임의 선택이며, 그 이유를 여기 명시 — 재현성을 위해 고정)

  1. `SIDycore.step(dt)` — 순수 동역학(이류/기압경도/코리올리), 외부가열 없음.
  2. 경계층 레일리 마찰(운동량만, Held-Suarez sigma_b 프로파일 재사용) — 지표항력의
     단순화된 대리(완전한 난류경계층 종결식은 이번 Stage 범위 밖, 명시적 한계).
  3. 그리드 진단량 계산(Tg, ps, Phi, u, v, 연직질량플럭스 Cdot, omega).
  4. 트레이서(qv) 수평+연직 수송(`moist/transport.py`, 소스항 없음).
  5. 습윤열역학 진단(qsat, RH, 응축수 qc, 얼음분율) — 수송 후 qv 기준.
  6. 구름폐쇄(`clouds/closure.py`) — omega는 3에서 나온 **진짜** 연직속도(Stage1은
     omega=0 고정이었던 것을 이 Stage에서 실측값으로 교체).
  7. 복사: LW(bands.py, 지표원=sigma*Ts^4) + SW(seasonal+diurnal 순간일사 ->
     clouds/coupling.py 직렬 차폐).
  8. 지표결합(`surface/land.py::apply_surface_coupling`) — Ts 갱신 + 최하층
     대기 T/qv에 SH/증발 플럭스 주입. **Stage4**: 이 단계 직전에 그 스텝의
     `state.h_ice`로부터 `ocean_ice/seaice.py::effective_surface_fields()`가
     알베도/증발효율을 다시 계산하고(7의 SW 차폐에도 이 알베도를 씀), 이 단계가
     반환하는 지표 Ts는 **개방해양/육지에만** 그대로 쓰고 **해빙 셀은
     `ocean_ice/seaice.py::ice_step()`으로 다시 계산**해 덮어쓴다(아래 §Stage4
     참고) — SH/LE 플럭스 자체(대기로 가는 양)는 land.py 계산 그대로 유지.
  9. 대규모 응결(순간 포화조정, 잠열방출) — 6에서 진단한 qc를 실제로 제거.
  10. 대류조정(`moist/convect.py`) — 9 이후 상태에 대해 CAPE 트리거 이완.
  11. 온도/비습 텐던시 전부 합산 -> 그리드 전진 -> 스펙트럴 복귀(`d.T = sp.
      grid_to_spec(Tg_new)`), qv/Ts는 그리드 그대로 보관(모듈 아키텍처, 트레이서는
      스펙트럴 프로그노스틱이 아니라는 설계결정과 일관).

## Stage4 — 해빙/슬랩해양 OHT 결합 (오케스트레이터 지시, 작업항목 3)

Stage3까지는 `state.surf.albedo`가 land_mask로만 결정되는 **정적** 필드였다 —
극지 SST가 아무리 낮아져도 알베도는 바뀌지 않았으므로(PROGRESS.md Stage3 (g)#6
"해빙-알베도 되먹임 부재"), SNOWBALL 게이트의 NORMAL 판정이 "되먹임이 없어서
안전한 것"인지 "되먹임이 있어도 안전한 것"인지 이 Stage 이전엔 원리적으로 구분
불가능했다. 이 Stage가 그 구분을 가능하게 만드는 지점은 정확히 두 곳이다:

  (a) **SW 알베도**: 7의 `_coupling.surface_shortwave(..., surface_albedo=...)`에
      Stage3까지는 `state.surf.albedo`(정적)를 넘겼지만, 이제
      `effective_surf.albedo`(그 스텝의 h_ice로부터 매 스텝 재계산)를 넘긴다 —
      해빙이 생기면 다음 스텝 SW 흡수가 실제로 줄어드는 진짜 되먹임 경로.
  (b) **지표 온도 갱신**: 해양 셀의 Ts는 더 이상 land.py의 평범한 클램프-Euler
      (`Ts + dt*net/c_ml`)로 갱신되지 않고, `seaice.ice_step(Ts, h_ice, Fnet, c_ml,
      dt)`이 대신 계산한다 — `Fnet`엔 `ocean_ice/oht.py::build_qflux_field()`가
      만든 정적 OHT 수렴장(`state.q_oht`, 초기화 시 1회 계산, land_mask 불변이므로
      매 스텝 재계산 불필요)이 더해진다. 이 두 단계가 합쳐져 "SST 하강 -> 결빙 ->
      알베도 상승 -> SW 흡수 감소 -> 추가 냉각"의 닫힌 루프가 생긴다.

`cfg.ice_enabled`/`cfg.oht_enabled`(기본 둘 다 True) 플래그로 이 Stage4 물리를
끌 수 있다 — Stage3 회귀비교나 향후 EKI 민감도실험에서 유용.

## 구조요소 디버그/어블레이션 토글 (2026-08-06, net TOA 불균형 원인규명)

Stage1(`radiation/column_rce.py`, 단일칼럼, 미조정 기본값)은 net_toa=+3.02
W/m^2로 건강한데 Stage3(이 파일, 3D 결합)는 같은 값으로도 net_toa=-30~-48
W/m^2 FAIL(ICE_ALBEDO/OHT 무관 — Stage4 이전부터 존재)이었다. Stage1엔 없고
Stage3엔 있는 구조요소는 정확히 넷: **일주기·계절성·실지리·3D동역학**. 이
넷을 개별적으로 "Stage1과 비슷한 단순 상태"로 되돌릴 수 있는 토글을 `ice_
enabled`/`oht_enabled`와 같은 패턴(bool 필드, 기본 True=현재 동작 그대로)으로
추가한다 — 전부 `scripts/toggle_ablation_sweep.py`로 조합 스윕 가능.

  - `diurnal_cycle_enabled`(기본 True): False면 §Stage4보다 앞선 7)단계에서
    `_diurnal.insolation_toa`(순간 일사, lon+시각 의존) 대신
    `_diurnal.insolation_toa_daily_mean`(그 위도의 하루평균 일사, lon/시각
    무관 닫힌형 적분식 — 함수 독스트링에 유도 전문)을 쓴다. "OFF"의 의미가
    정확히 이 닫힌형 수식이라는 것이 핵심(모호한 "일주기 무시" 아님).
  - `seasonal_cycle_enabled`(기본 True): False면 `_seasonal.declination()`을
    아예 호출하지 않고 `decl=0`(영구 춘분/추분, 원궤도 무기울기 등가)으로
    고정한다 — 계절성이 0이 되면 일주기 켜짐 여부와 무관하게 위도별 강제가
    완전히 정상(perpetual equinox)이 된다.
  - `land_enabled`(기본 True): False면 `init_state`에서 `_land.build_land_mask`
    호출 자체를 건너뛰고 `land_mask`를 전부 False(전해양, 아쿠아플랜트)로
    강제한다 — 이 마스크가 `state.surf`(알베도/열용량/증발효율)와 Stage4
    `q_oht` 마스크(`~land_mask`)까지 단일 지점에서 전부 지배하므로, 여기
    한 곳만 바꾸면 실지리 관련 모든 하류 분기가 자동으로 아쿠아플랜트가 된다.
  - `wind_scale`(기본 1.0, float): 3D 동역학은 완전 bool OFF가 불가능하다
    (`SIDycore.step()`이 만드는 zeta/delta 없이는 geopotential/기압장 자체가
    안 서고, 구름폐쇄가 쓰는 omega도 정의 불능 — 끄면 Stage3가 아니라 아예
    다른 모델이 된다, 억지로 만들지 않는다는 설계 원칙). 대신 절충안: 3)
    그리드진단에서 `u,v`를 뽑은 직후 `wind_scale`을 곱해 **하류(downstream)
    사용처만** 약화한다 — (i) 연속방정식의 `vgradq`(lnps 이류항, 진짜 연직속도
    omega에 기여), (ii) `moist/transport.py::step_tracer`의 수평 수분이류,
    (iii) 지표 벌크플럭스의 `wind_speed`. `SIDycore`의 zeta/delta 프로그노스틱
    진화 자체는 건드리지 않는다(수치안정성 유지 목적, 이 스칼라를 1.0에서
    움직이면 "바람에 의한 수송/혼합 기여가 있는가"를 테스트하는 것이지 동역학
    완전차단은 아니라는 점을 명시). `wind_scale=1.0`이 기본값이자 정확한
    항등(identity, 1.0 곱은 부동소수 완전 동일)이다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import torch

from ..clouds import closure as _closure
from ..clouds import coupling as _coupling
from ..core import units as _units
from ..core.tags import ConstSource, ConstStatus, const, verify_all_tagged
from ..moist import convect as _convect
from ..moist import thermo as _thermo
from ..moist import transport as _transport
from ..ocean_ice import oht as _oht
from ..ocean_ice import seaice as _seaice
from ..radiation import bands as _bands
from ..surface import diurnal as _diurnal
from ..surface import land as _land
from ..surface import seasonal as _seasonal
from . import si_solver as _si_solver
from .si_solver import SIDycore

__all__ = [
    "Stage3Config",
    "Stage3State",
    "init_state",
    "step",
    "StepDiagnostics",
]


@const(
    source=ConstSource.FREE,
    ref=(
        "스테판-볼츠만 두께지수 TAU_EXP=2 — 2026-08-05 Stage1 감사에서 "
        "'Frierson(2006) sigma^2 관행' 인용이 오귀인으로 확인돼 radiation/"
        "column_rce.py에서 제거됐음(원논문 실제식은 선형+4차 혼합·위도의존형). "
        "이 파일의 사본은 그 수정 당시 누락됐다가 2026-08-05 Stage4 감사에서 "
        "재발견돼 감독이 직접 동기화 — 근거 없는 설계값이므로 LIT가 아니라 "
        "FREE(문헌 대조 불성립)"
    ),
)
def TAU_EXP_DEFAULT():
    return 2.0


@const(
    source=ConstSource.FREE,
    ref=(
        "구름 LW 방출율 — radiation/column_rce.py EPSILON_C_DEFAULT와 동일 근거·값. "
        "**2026-08-06 재보정**: 미조정 0.8(구조기본값)이 OLR초과원인 조사에서 "
        "LW_CRE 과다(+60.1 vs 참조 13~27)의 핵심 원인으로 확정돼, "
        "`gates/registry.py::M5DEV_SEED['epsilon_c']`의 cpdf_maineki 프로덕션 "
        "재보정값(0.1325)으로 1차 교체(CLOUD_ALBEDO_DEFAULT 0.2329와 동시 적용) — "
        "150일 격리실험에서 net_toa가 -30.2->-19.4 W/m^2로 개선 확인(PROGRESS.md 참고). "
        "**2026-08-06 재보정(2차, 최종)**: SW_CRE(-45)/LW_CRE(27) 개별 관측목표를 "
        "동시만족하는 조합을 60일 진단+선형민감도 역산으로 재탐색(보상오차 함정 회피, "
        "CLOUD_ALBEDO_DEFAULT 독스트링 참고) — a_cloud=0.3433과 함께 epsilon_c=0.1277에서 "
        "LW_CRE=28.00(거의 정확) 달성 확인. "
        "**2026-08-06 재보정(3차, 옵션C 이후 재탐색)**: moist/convect.py 대류트리거를 "
        "Isca식 deep/shallow 분리(옵션C)로 재설계한 뒤 구름장(공간분포)이 바뀌어 2차값이 "
        "stale해짐(SW_CRE가 -45.46에서 -76.03으로 재이탈, 상세는 CLOUD_ALBEDO_DEFAULT "
        "독스트링 참고). 60일 진단은 이번 옵션C 이후 구름장에서 신뢰불가로 판명(60일 "
        "solved_check가 SW_CRE=-44.99/LW_CRE=27.86로 정확해 보였으나 실제 150일 "
        "tail(day>=100)에서는 SW_CRE=-37.73/LW_CRE=14.28로 크게 벗어남 — LW_CRE가 "
        "day30=40.06에서 day150=12.78까지 단조감소하는 전이상태를 60일 시점이 아직 "
        "못 벗어났던 것) — 탐색 전체를 150일 tail(day>=100) 기준으로 재수행 후 "
        "뉴턴보정 1회 추가, 최종 epsilon_c=0.3719와 a_cloud=0.4696에서 150일 tail "
        "실측 SW_CRE=-46.08(목표 -45.5)/LW_CRE=26.39(목표 27.0) 동시 달성 확인"
        "(net_toa=-19.57, SNOWBALL=NORMAL, diverged=False, PROGRESS.md 참고). "
        "**2026-08-06 재보정(4차, TOA 폐합 최종 — 청천 알베도 보정 이후)**: 청천 알베도 "
        "보정(ASR_clear 287.44 명중) 후 신기준선(300일 tail day220-300)에서 "
        "LW_CRE=+29.60(목표 +27)·SW_CRE=-61.02(목표 -45.5) 재이탈 — frozen-state "
        "오버레이 스윕(LW_CRE(eps) 국소 기울기 ~63 W/m2/단위 eps, 오버레이-실경로 "
        "항등성 오차 0.0)과 frozen 편향 gain=0.9~1.0 반영해 0.3719 -> 0.331 채택"
        "(a_cloud=0.335와 동시 — CLOUD_ALBEDO_DEFAULT 독스트링·PROGRESS.md 4차 "
        "재보정 절 참고, radiation/column_rce.py 사본 동기화). 뉴턴 1스텝 재조정에서 "
        "a_cloud만 0.335 -> 0.385로 상향(1차 500일런 온난화 표류 미평형), "
        "epsilon_c=0.331은 LW_CRE 전 창 목표권(+27±2)이라 유지. 브래키팅 보간 최종 "
        "런(관리자 승인)에서도 a_cloud만 0.385 -> 0.357 재조정, epsilon_c=0.331 유지. "
        "EEI 미세조준 시도(0.350, net +2.06 밴드 초과)를 거쳐 관리자 최종 결정(기준상태"
        "=균형 piControl)으로 a_cloud=0.357 복귀·TOA 폐합 인증 - epsilon_c=0.331은 "
        "전 과정 유지, 이 조합이 CO2 abrupt2x의 piControl 기준"
    ),
)
def EPSILON_C_DEFAULT():
    return 0.331


@const(
    source=ConstSource.FREE,
    ref=(
        "explicit 온도 텐던시 결합 스텝당 최대 변화 클램프[K] — column_rce.py "
        "MAX_DT_PER_STEP_K와 동일 성격의 수치안정화 노브. 3D 결합 후 복사+대류+"
        "지표플럭스가 한 스텝에 동시에 실리므로 같은 값을 유지"
    ),
)
def MAX_DT_PER_STEP_K_3D():
    return 3.0  # K


@const(
    source=ConstSource.LIT,
    ref=(
        "Held & Suarez(1994) 경계층 레일리마찰 — dycore/si_solver.py의 HS_TAU_FRIC_DAYS/"
        "HS_SIGMA_B(모듈 재사용, 재태깅 아님)와 동일 문헌근거. 지표항력의 단순화된 "
        "대리(모듈독스트링 한계 명시) — 완전한 경계층 종결식은 범위 밖"
    ),
)
def BL_FRICTION_TAU_DAYS():
    return 1.0


def _lw_scan_down(a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
    """복사밴드 Dd(TOA->지표 하향) 1차 선형재귀의 벡터화된 닫힌형 해.

    원 재귀: `x[0]=0; x[k+1]=a[k]*x[k]+b[k]`, k=0..L-1 (`a`=tr_eff in [1e-9,1],
    `b`=Bb*(1-tr_eff)>=0, 둘 다 (L,J,I)) — 진짜 1차원 의존성이 있는 재귀라
    `moist/transport.py`의 Cdot/VF 루프처럼 단순 슬라이스로는 대체 불가.
    표준 해 `x[k] = P[k] * sum_{j<k} b[j]/P[j+1]` (P[k]=prod_{i<k} a[i])를
    cumprod+cumsum 두 커널로 계산 — Python 레벨루프(스텝당 L회 D2D memcpy,
    PROGRESS.md "Stage3 4배 성능저하 프로파일링" 참고)를 제거한다.

    수치안전성(직접 검증, 이 파일 편집 시 실측): `a`는 호출부에서 이미
    [1e-9,1] 클램프됨. 이 코드베이스 실사용 최대 L=20에서 전층 완전불투명
    (a=1e-9 전부) 극단조건일 때 P 최솟값은 실측 ~1e-180 — float64 정상범위
    (~1e-308) 대비 128자리 여유가 있어 0으로 언더플로하지 않는다. 랜덤/전층
    불투명/하층집중불투명 3가지 케이스에서 순수 Python 루프 대비 최대오차
    ~1.7e-13(요구 절대오차 1e-10 대비 3자리 여유). `.clamp(min=1e-300)`은 이
    코드베이스 실사용 범위를 훨씬 넘는 L에 대한 방어적 안전장치일 뿐, 실사용
    L=20에서는 아무 값도 클램프되지 않는다(검증됨)."""
    L = a.shape[0]
    ones = torch.ones((1,) + a.shape[1:], dtype=a.dtype, device=a.device)
    P = torch.cat([ones, torch.cumprod(a, dim=0)], dim=0).clamp(min=1e-300)
    ratio = b / P[1:]
    cum_ratio = torch.cumsum(ratio, dim=0)
    x = torch.zeros((L + 1,) + a.shape[1:], dtype=a.dtype, device=a.device)
    x[1:] = P[1:] * cum_ratio
    return x


def _lw_scan_up(a: torch.Tensor, b: torch.Tensor, boundary: torch.Tensor) -> torch.Tensor:
    """복사밴드 Uu(지표->TOA 상향) 1차 선형재귀의 벡터화된 닫힌형 해.

    원 재귀: `x[L]=boundary; x[k]=a[k]*x[k+1]+b[k]`, k=L-1..0 — 레벨축을 뒤집으면
    `_lw_scan_down`과 정확히 동일 형태가 되므로 같은 닫힌형+같은 수치안전성
    근거가 그대로 적용된다(독립적으로도 동일 3케이스 실측 검증)."""
    L = a.shape[0]
    a_rev = a.flip(0)
    b_rev = b.flip(0)
    ones = torch.ones((1,) + a.shape[1:], dtype=a.dtype, device=a.device)
    P = torch.cat([ones, torch.cumprod(a_rev, dim=0)], dim=0).clamp(min=1e-300)
    ratio = b_rev / P[1:]
    cum_ratio = torch.cumsum(ratio, dim=0)
    y = P[1:] * boundary.unsqueeze(0) + P[1:] * cum_ratio
    y_full = torch.cat([boundary.unsqueeze(0), y], dim=0)
    return y_full.flip(0)


def _lw_olr_pass(
    cf_field: torch.Tensor,
    dry_shape: torch.Tensor,
    h2o_shape: torch.Tensor,
    bands4,
    B_layer: torch.Tensor,
    Ts_clamped: torch.Tensor,
) -> torch.Tensor:
    """`step()` 7단계 LW 밴드루프의 `cf_field`-인자화 재사용 버전(all-sky/clear-sky
    겸용) — `gates/benchmark.py::_lw_pass`와 동등 로직이되, 여기서는 이미 이 파일이
    갖고 있는 벡터화 스캔(`_lw_scan_down`/`_lw_scan_up`)을 그대로 재사용한다(원
    본문 loop는 성능 프로파일링으로 이미 폐기된 형태 — PROGRESS.md "Stage3 4배
    성능저하" 참고). `step()`의 all-sky 호출(`cf`)과 opt-in clear-sky 호출
    (`cf_field=torch.zeros_like(cf)`) 둘 다 이 함수 하나로 받는다 — 단, 현재
    `step()`의 all-sky 경로 자체는(드리프트 위험 최소화를 위해) 기존 인라인 루프를
    그대로 두고, 이 함수는 `compute_clear_sky=True`일 때의 두 번째 패스에만 쓴다."""
    shape_ji = tuple(Ts_clamped.shape)
    dtype, device = Ts_clamped.dtype, Ts_clamped.device
    olr_total = torch.zeros(shape_ji, dtype=dtype, device=device)

    for band in bands4:
        tr_clear = _bands.band_transmission(band, dry_shape, h2o_shape)
        tr_eff = (tr_clear * (1.0 - EPSILON_C_DEFAULT * cf_field)).clamp(min=1e-9, max=1.0)
        Bb = band.frac * B_layer
        b_emit = Bb * (1.0 - tr_eff)
        surf_source = band.frac * _units.SIGMA_SB_PHYS * Ts_clamped**4
        Uu = _lw_scan_up(tr_eff, b_emit, surf_source)
        olr_total = olr_total + Uu[0]

    return olr_total


@dataclass
class Stage3Config:
    N: int = 21
    L: int = 20
    stretch: float = 1.6
    dt_seconds: float = 1800.0
    tau_diff_s: float = 21600.0
    tracer_tau_diff_s: float = 21600.0
    rh_crit: float = _closure.RH_CRIT_DEFAULT
    cloud_albedo: float = _coupling.CLOUD_ALBEDO_DEFAULT
    ocean_albedo: float = _coupling.SURFACE_ALBEDO_OCEAN
    dev: str = "cpu"
    dtype: torch.dtype = torch.float64
    # --- Stage4(해빙/슬랩해양 OHT) 추가 필드 — 기본 둘 다 True(모듈독스트링 §Stage4) ---
    ice_enabled: bool = True
    oht_enabled: bool = True
    oht_peak_pw: float = _oht.OHT_PEAK_PW_DEFAULT
    # --- 구조요소 디버그/어블레이션 토글 — 기본 전부 현재 동작 그대로(모듈독스트링
    # §구조요소 디버그/어블레이션 토글, 2026-08-06 net TOA 불균형 원인규명) ---
    diurnal_cycle_enabled: bool = True
    seasonal_cycle_enabled: bool = True
    land_enabled: bool = True
    wind_scale: float = 1.0
    # --- CO2 농도 노브 (2026-08-06, PROGRESS.md "CO2 표현 적절성 검토" 후속 구현:
    # step()의 default_bands4() 하드코딩 해소 — bands4_from_config() 참조) ---
    co2_ppm: float = _bands.CO2_PPM_REF  # 280.0(기본) → dry-gate byte-identical
    co2_k_band3: Optional[float] = None  # None → bands.K_CO2_BAND3(allsky-cal 0.43);
    #   비교용 clear-cal은 bands.K_CO2_BAND3_CLEAR(0.31) 전달
    bands4: "Optional[tuple]" = None  # 완전 커스텀 밴드 주입(지정 시 co2_ppm/co2_k_band3 무시,
    #   _bands.Band 튜플이어야 함 — frozen 오버레이·어블레이션 실험용 공개 API)
    # --- Phase 0 교육노브 10종 (2026-08-06, climate-edu PLAN.md §2.2 — 전부 기본값이면
    # 종전과 byte-identical: None 기본은 하류 함수가 종전 모듈상수를 그대로 쓰고,
    # float 기본은 종전 하드코딩과 같은 소스의 같은 값. co2_ppm=280 선례와 동일 규율) ---
    s0_toa: float = _units.S0_TOA  # 태양상수 [W/m^2] — step()의 insolation 호출에 직접 전달
    land_albedo: Optional[float] = None  # None -> surface/land.LAND_ALBEDO(0.25). init_state 1회 소비
    ice_albedo: Optional[float] = None  # None -> ocean_ice/seaice.ICE_ALBEDO(0.55). 매 스텝 소비
    #   (ocean_albedo는 기존 필드 재사용 — effective_surface_fields 인자화로 '0.06 덮어쓰기
    #   함정'(seaice.py 구 :504) 해소, ice_enabled=True에서도 이제 실효)
    h_ice_init_m: float = 0.0  # >0이면 초기 해빙: |lat|>=h_ice_init_lat_deg 해양셀 균일 두께[m]
    h_ice_init_lat_deg: float = 60.0  # 위 초기장의 위도 임계 [deg]
    mld_m: Optional[float] = None  # 해양 혼합층 깊이[m], None -> land.OCEAN_MIXED_LAYER_DEPTH_M(50)
    omega: Optional[float] = None  # 자전각속도[rad/s], None -> core/units.OMEGA. si_solver의
    #   기존 override 배선(SIDycore(omega=...))에 연결. ⚠️자전 변경 시 t_day_s와 한 쌍으로
    t_day_s: Optional[float] = None  # 일조(태양일) 주기[s], None -> surface/diurnal.T_DAY_S(86400)
    obliquity_deg: Optional[float] = None  # 자전축 기울기[deg], None -> seasonal.OBLIQUITY_DEG(23.44)
    t_year_s: Optional[float] = None  # 공전주기[s], None -> seasonal.T_YEAR_S(365.25d)
    eccentricity: float = 0.0  # 궤도 이심률 [0,1). 0이면 거리인자 곱 연산 자체를 스킵(byte-identical)
    perihelion_doy: float = 0.0  # 근일점 통과 시각[day, t=0=춘분 기준] — eccentricity>0일 때만 의미


def bands4_from_config(cfg: "Stage3Config") -> tuple:
    """`cfg` → bands4 해석의 **단일 공개 진입점**(2026-08-06, "CO2 표현 적절성
    검토"가 지적한 "step()의 default_bands4() 하드코딩 → 공개 API로는 2xCO2 실험
    불가능" 해소).

    우선순위: ① `cfg.bands4`(완전 커스텀 밴드 튜플)가 있으면 그대로 ② 없으면
    `default_bands4(cfg.co2_ppm, k_co2_band3=cfg.co2_k_band3)` — 기본 cfg
    (co2_ppm=280, bands4=None)에서는 종전 `_bands.default_bands4()` 무인자 호출과
    byte-identical(bands.py의 dry-gate 보장 참조). 소비 경로 4곳(step() 인라인
    루프/_lw_olr_pass clear-sky 패스/gates/benchmark.py::radiative_diagnostics_
    from_state) 중 Stage3Config를 받는 전부가 이 함수를 거친다(radiation/
    column_rce.py는 자체 ColumnConfig의 co2_ppm/co2_k_band3로 동일 노브 배선)."""
    if cfg.bands4 is not None:
        return cfg.bands4
    return _bands.default_bands4(cfg.co2_ppm, k_co2_band3=cfg.co2_k_band3)


@dataclass
class Stage3State:
    d: SIDycore
    qv: torch.Tensor  # (L,J,I) kg/kg
    Ts: torch.Tensor  # (J,I) K — 육지 셀에서는 "스킨" 온도(2026-08-06 스킨+서브스트레이트
    #                             2층 구조 도입 후 재해석, 해양 셀은 기존과 동일한 슬랩/해빙 Ts)
    T_sub: torch.Tensor  # (J,I) K — 육지 서브스트레이트 온도(신규, Stage3State 프로그노스틱).
    #                                해양 셀에서는 의미없음(land_mask 밖은 절대 안 읽힘,
    #                                surface/land.py::surface_flux_step이 항상 land_mask로 게이팅)
    t_seconds: float
    surf: _land.SurfaceParams
    ps_prev: torch.Tensor  # (J,I) Pa — 직전 스텝 ps(트레이서 질량일관성 재조정용)
    h_ice: torch.Tensor  # (J,I) m — Stage4, 육지셀은 항상 0
    q_oht: torch.Tensor  # (J,I) W/m^2 — Stage4, 정적(land_mask에서만 유도, 매 스텝 불변)


@dataclass(frozen=True)
class StepDiagnostics:
    olr: float
    asr: float
    # --- Stage5 opt-in(기본 미계산, NaN): compute_clear_sky=True일 때만 실값,
    # False면 NaN(모듈독스트링 §Stage5 clear-sky, sync_diag=False 패턴과 동일 원칙) ---
    olr_clear: float
    asr_clear: float
    surface_absorbed_sw: float
    surface_lw_down: float
    column_cloud_fraction: float
    precip_conv: float
    precip_ls: float
    evap: float
    sh: float
    mean_rh: float
    sst_eq: float
    sst_pole: float
    sst_pole_nh: float
    sst_pole_sh: float
    land_mean_t: float  # 육지 스킨(Ts) 평균 — 2026-08-06 스킨+서브스트레이트 2층 구조 도입 후 재해석
    land_sub_mean_t: float  # 육지 서브스트레이트(T_sub) 평균, 신규(느린 완충 저장고 진단용)
    land_energy_resid_w_m2: float  # 육지 스킨+서브스트레이트 합산 에너지수지 잔차[W/m^2], 신규
    #   (land.py::land_energy_residual_w_m2, m5dev G2 Eresid 패턴과 동일 취지 진단 — semi-implicit
    #   선형화 근사오차 크기를 드러낸다, 0이 아니어도 버그가 아니라 근사오차일 수 있음)
    ocean_mean_t: float
    t_lowest_max: float
    qv_max: float
    precip_field: torch.Tensor  # (J,I) kg/m^2/s, 진단용 전체 격자 강수(대류+대규모)
    cloud_field: torch.Tensor  # (J,I) [-] 컬럼 최대(max-overlap) 구름분율 c_col — Phase 0
    #   (2026-08-06, climate-edu PLAN.md §2.3 "2D 구름장 미노출" 해소). precip_field와
    #   동일하게 텐서 그대로라 sync 비용이 없어 sync_diag=False에서도 항상 실값.
    # --- Stage4 진단 ---
    sea_ice_area_frac: float  # 해양 면적 대비 결빙 셀 면적비(가우스 구적 가중)
    h_ice_max: float  # m, 이 스텝의 최대 빙두께
    h_ice_mean_ocean: float  # m, 해양 전체(빙무 셀 포함) 면적가중 평균 두께
    # --- 에너지 장부 진단(2026-08-06 문제B 장부 완성, 둘 다 전구 면적가중 W/m²) ---
    fric_heating_w_m2: float  # 마찰열 재주입(BL 마찰 + 하이퍼확산 KE×0.5) — 물리 항
    lh_ice_excess_w_m2: float  # 얼음상 응결 장부외 잠열 (LS−LV)·qi — 진단 전용 장부항.
    #   물리는 무변경: E_lat 장부가 LV·qv 기준이라 얼음상 응결 가열 L_eff=(1-f)LV+f·LS의
    #   초과분 (LS−LV)·qi 가 장부 밖 주입(+0.5 W/m² 규모)으로 잡히는 것을 명시 계상
    #   (동결 강수가 지표에서 녹을 때 LF를 되갚는 경로가 없는 설계 갭의 크기 지표 —
    #   전지구 수지 검증은 gap에서 이 항을 명시 차감해 잔차를 판정한다)


def init_state(cfg: Stage3Config, *, t_surf_eq_k: float = 300.0, t_surf_pole_k: float = 260.0, qv_init: float = 3.0e-3) -> Stage3State:
    """초기상태: 정지대기, 위도의존 초기 Ts/T 프로파일(관측 유사 형태, 평형은
    스핀업 동안 스스로 찾아가야 함 — 정확한 초기조건이 검증기준이 아니다)."""
    d = SIDycore(N=cfg.N, L=cfg.L, stretch=cfg.stretch, omega=cfg.omega, dev=cfg.dev, dtype=cfg.dtype)
    sp = d.sp
    sin2 = torch.sin(sp.lat) ** 2
    Ts_zonal = t_surf_eq_k - (t_surf_eq_k - t_surf_pole_k) * sin2
    Ts = Ts_zonal.view(-1, 1).expand(sp.J, sp.I).contiguous()

    # 어블레이션: land_enabled=False면 build_land_mask 호출 자체를 건너뛰고 전해양
    # (아쿠아플랜트)으로 강제 — 이 마스크가 surf/Stage4 q_oht까지 전부 지배하므로
    # 여기 한 곳만 바꾸면 하류 전부가 자동으로 아쿠아플랜트가 된다(모듈독스트링
    # §구조요소 디버그/어블레이션 토글).
    if cfg.land_enabled:
        land_mask = _land.build_land_mask(sp.lat, sp.lon)
    else:
        land_mask = torch.zeros((sp.J, sp.I), dtype=torch.bool, device=cfg.dev)
    surf = _land.build_surface_params(
        land_mask,
        ocean_albedo=cfg.ocean_albedo,
        land_albedo=cfg.land_albedo,
        mld_m=cfg.mld_m,
        dtype=cfg.dtype,
    )

    T_atm_zonal = Ts_zonal - 10.0  # 대기 초기온도는 지표보다 살짝 낮게(안정성)
    d.zeta.zero_()
    d.delta.zero_()
    d.q.zero_()
    Tgrid = T_atm_zonal.view(1, -1, 1).expand(cfg.L, sp.J, sp.I).contiguous()
    d.T = sp.grid_to_spec(Tgrid)
    # Tref는 SI 선형화 기준온도 = 수평 면적평균 — 가우스 노드 무가중 .mean()은
    # 극지를 과대가중해 ~1-2K 한랭편향(문제A 잔재 교정 2026-08-06,
    # si_solver.py::_build_si 옆 Teq 가중식과 동일 패턴).
    tref_val = float((T_atm_zonal * sp.w).sum() / sp.w.sum())
    d.Tref = torch.full((cfg.L,), tref_val, device=cfg.dev, dtype=cfg.dtype)
    d.tau_diff = cfg.tau_diff_s
    d._Bmat = None
    d._prev = None
    d._build_si()

    qv = torch.full((cfg.L, sp.J, sp.I), qv_init, device=cfg.dev, dtype=cfg.dtype)
    ps_prev = torch.full((sp.J, sp.I), d.p0, device=cfg.dev, dtype=cfg.dtype)

    # --- Stage4: 해빙 초기상태(기본 전무) + OHT 수렴장(정적, 1회 구성) ---
    # Phase 0 교육노브 h_ice_init_m(2026-08-06, PLAN.md §2.2): >0이면 위도 임계
    # 초기장(|lat|>=h_ice_init_lat_deg 해양셀 균일 두께). 기본 0.0이면 종전과
    # 동일한 zeros — 조건 분기 자체가 안 타서 byte-identical.
    h_ice = torch.zeros((sp.J, sp.I), device=cfg.dev, dtype=cfg.dtype)
    if cfg.h_ice_init_m > 0.0:
        lat_deg = sp.lat * 180.0 / torch.pi
        polar = (lat_deg.abs() >= cfg.h_ice_init_lat_deg).view(-1, 1).expand(sp.J, sp.I)
        h_init = min(float(cfg.h_ice_init_m), float(_seaice.NUM_REGULARIZERS.H_ICE_MAX_M))
        h_ice = torch.where(polar & ~land_mask, torch.full_like(h_ice, h_init), h_ice)
    if cfg.oht_enabled:
        q_oht = _oht.build_qflux_field(sp, cfg.oht_peak_pw, ocean_mask=~land_mask)
    else:
        q_oht = torch.zeros((sp.J, sp.I), device=cfg.dev, dtype=cfg.dtype)

    # --- 육지 스킨+서브스트레이트 2층(2026-08-06): 서브스트레이트 초기온도는 스킨과
    # 동일하게 시작(합리적 초기값 — 스핀업 동안 스킨<->서브스트레이트 전도로 자연히
    # 갈라짐, 정확한 초기조건이 검증기준이 아니라는 이 함수 독스트링 원칙 그대로) ---
    T_sub = Ts.clone()

    return Stage3State(
        d=d, qv=qv, Ts=Ts, T_sub=T_sub, t_seconds=0.0, surf=surf, ps_prev=ps_prev, h_ice=h_ice, q_oht=q_oht
    )


def _apply_bl_friction(d: SIDycore, dt: float) -> torch.Tensor:
    """경계층 레일리마찰(운동량만) — SIHeldSuarez.apply()의 마찰 부분만 분리 재사용
    (모듈독스트링 §순서 2). T 이완은 절대 하지 않는다(그건 이제 실제 복사가 한다).

    2026-08-06 문제B 에너지 장부 완성:
    (1) leapfrog 양 시간레벨 일관 적용 — T 물리증분과 동일 규약(step() 말미 주석 참조)
        으로 prev(zeta/delta)에도 같은 감쇠 인자를 적용한다. center-only였을 때는
        체인당 2Δt에 dt-감쇠 1회만 걸려 유효 마찰이 절반이었고(에너지 장부 실측
        유효 드레인 −0.38 = 이벤트 −0.77의 절반), T 물리와 같은 체인 간 비대칭을
        남겼다. 양 레벨 적용으로 유효 마찰이 명목 강도(BL_FRICTION_TAU_DAYS)로
        정상화된다.
    (2) 감쇠 인자 fac(=(L,) real, 1/(1+dt·k_v))를 반환 — step()이 마찰로 소거된
        KE를 같은 층 현열로 재주입(frictional heating)하는 데 쓴다. u,v가
        zeta/delta에 선형이므로 그리드 u,v도 층별로 정확히 fac배 — 셀단위 소산이
        닫힌형으로 정확하다(step()의 fric_ke 주석 참조)."""
    sig = d.sig.view(-1, 1, 1)
    sigma_b = float(_si_solver.HS_SIGMA_B)  # 모듈 재사용(si_solver.py가 이미 태깅), 재태깅 아님
    blf = ((sig - sigma_b) / (1.0 - sigma_b)).clamp(min=0.0)
    k_f = 1.0 / (float(BL_FRICTION_TAU_DAYS) * 86400.0)
    k_v = (k_f * blf).squeeze(-1).squeeze(-1)  # (L,)
    fac_r = 1.0 / (1.0 + dt * k_v)  # (L,) real
    fac = fac_r.view(d.L, 1, 1).to(torch.complex128)
    d.zeta = d.zeta * fac
    d.delta = d.delta * fac
    if d._prev is not None:
        _zp, _dp, _Tp, _qp = d._prev
        d._prev = (_zp * fac, _dp * fac, _Tp, _qp)
    return fac_r


def step(
    state: Stage3State, cfg: Stage3Config, *, sync_diag: bool = True, compute_clear_sky: bool = False
) -> "tuple[Stage3State, StepDiagnostics]":
    """`sync_diag`(기본 True, 하위호환): False면 `StepDiagnostics`의 float()/bool()
    GPU->CPU 동기화 변환을 전부 스킵한다(PROGRESS.md "Stage3 4배 성능저하
    프로파일링" — 스텝당 52회 강제 sync가 비동기 커널 오버랩을 깨는 것이 원인
    중 하나로 확인됨). False일 때 diag의 스칼라 필드는 전부 NaN 플레이스홀더이고
    (물리에는 전혀 영향 없음 — `new_state`는 diag 이전에 이미 완전히 계산됨),
    `precip_field`(텐서, sync 비용 없음)만 그대로 채워진다. 호출부는 diag를 실제로
    쓰는 로깅 스텝에서만 `sync_diag=True`로 불러야 한다(`scripts/stage3_smoke.py`,
    `scripts/stage4_smoke.py` 참고).

    `compute_clear_sky`(기본 False, opt-in, Stage5 완료판정 재설계): True면 7단계
    복사 계산을 `cf=0`으로 한 번 더 돌려(`gates/benchmark.py::radiative_diagnostics_
    from_state`가 이미 쓰던 "cf 다르게 넣어 두 번 계산" 패턴을 이 파일 안으로 이식)
    `diag.olr_clear`/`diag.asr_clear`를 실값으로 채운다 — LW 밴드루프가 스텝비용의
    ~96%를 차지해 매 스텝 켜면 25.4->36.8ms/step(+44.7%, 2026-08-06 실측)로 너무
    비싸므로 반드시 opt-in이다(로깅주기에서만 True, `scripts/stage5_benchmark.py`
    참고). `sync_diag=False`면 이 옵션과 무관하게 `olr_clear`/`asr_clear`도 NaN이다
    (다른 스칼라 필드와 동일하게 sync_diag가 GPU->CPU 동기화 자체를 전면 스킵하는
    상위 스위치이기 때문 — `compute_clear_sky=True`를 실제로 쓰려면 `sync_diag=True`
    도 같이 켜야 한다)."""
    d = state.d
    sp = d.sp
    L = cfg.L
    dt = cfg.dt_seconds

    # ---- 1) 순수 동역학 ----
    d.capture_damp_ke = True  # 하이퍼확산 KE 소산 캡처(마찰열 재주입용, si_solver.py)
    d.step(dt)

    # ---- 2) 경계층 마찰(운동량만) ----
    fric_fac = _apply_bl_friction(d, dt)

    # ---- 3) 그리드 진단량 ----
    zg, dg, Tg, lnps_g, u, v = d.to_grid()

    # ---- 2b) 마찰열 재주입 소스 계산 (2026-08-06 문제B 에너지 장부 완성) ----
    # (i) BL 마찰: u,v는 마찰 "후" 그리드이고 마찰은 층별 스칼라 fac배(선형)이므로
    #     이번 이벤트의 셀단위 KE 소거 = 0.5(u²+v²)(fac⁻²−1) 이 정확(J/kg). 이 dt-강도
    #     이벤트를 양 시간레벨 물리규약(total_dT가 center+prev에 적용)으로 되돌리면
    #     체인당 가열률 = 체인당 마찰 드레인율로 정합(Frierson 2006 frictional heating).
    # (ii) 하이퍼확산 KE: si_solver 감쇠는 leapfrog 2Δt 전진에 1회 2Δt-강도 이벤트
    #     (damp가 2dt/tau 사용) — per-dt 물리율로 환산해 이벤트의 0.5를 재주입한다.
    #     양 레벨 적용 시 체인당 가열률 = 2×0.5×이벤트/2Δt = 장부 드레인율(실측
    #     유효 −0.84 W/m² = 이벤트 −1.67의 절반)과 정확히 정합. 채택 근거: KE를
    #     장부에 넣는 순간 미환원 하이퍼확산 소거는 평형 TOA에 동크기 영구 편향을
    #     남긴다(CAM Eulerian 코어의 수평 운동량확산 마찰열 항과 동형 처리; 전구
    #     고정자(fixer) 대안은 국소성 상실이라 기각 — 국소 정확 소산이 저비용으로
    #     가용, 복사 밴드루프가 스텝비용 ~96%라 u,v 역변환 2회 추가는 미미).
    #     국소적으로 음일 수 있으나(∇⁴ 재배치) 전구적분은 양(Parseval).
    fric_ke = 0.5 * (u * u + v * v) * (1.0 / fric_fac**2 - 1.0).view(L, 1, 1)  # J/kg, 이번 이벤트
    if d.last_damp_ke is not None:
        fric_ke = fric_ke + 0.5 * d.last_damp_ke
    dT_fric = fric_ke / _units.CP_D  # K (per-step 증분, dt 곱 불필요 — 이벤트 자체가 스텝분)
    # 어블레이션: wind_scale!=1.0이면 하류(연속방정식 vgradq/수분이류/지표벌크플럭스)
    # 사용처만 약화(SIDycore의 zeta/delta 프로그노스틱 자체는 미변경 — 모듈독스트링
    # §구조요소 디버그/어블레이션 토글, "완전 OFF 불가" 근거). 기본 1.0은 완전
    # 항등(부동소수 동일값, 회귀비교 안전).
    if cfg.wind_scale != 1.0:
        u = u * cfg.wind_scale
        v = v * cfg.wind_scale
    ps = d.ps_of(lnps_g)
    Phi = d.geopotential(Tg, ps)
    qx, qy = sp.grad_grid(d.q)
    vgradq = u * qx.unsqueeze(0) + v * qy.unsqueeze(0)
    Cdot = _transport.vertical_mass_flux(d.dsig, d.sigh, ps, dg, vgradq)
    omega_mid = 0.5 * (Cdot[:-1] + Cdot[1:])  # (L,J,I) Pa/s, layer-center omega
    dp = d._ds * ps.unsqueeze(0)  # (L,J,I) Pa
    p_mid = d.sig.view(L, 1, 1) * ps.unsqueeze(0)

    # ---- 4) 트레이서 수송(소스항 없음) ----
    tr = _transport.step_tracer(
        sp,
        state.qv,
        ps_old=state.ps_prev,
        ps_new=ps,
        u=u,
        v=v,
        dg=dg,
        vgradq=vgradq,
        dsig=d.dsig,
        sigh=d.sigh,
        dt=dt,
        tau_diff=cfg.tracer_tau_diff_s,
        hyper_n=d._hyper_n,
    )
    qv = tr.qv

    # ---- 5) 습윤열역학 진단 ----
    qsat_val = _thermo.qsat(Tg, p_mid).qsat.clamp(min=1e-8)
    rh = (qv / qsat_val).clamp(max=1.5)
    qc_diag = (qv - qsat_val).clamp(min=0.0)
    ice_frac = _thermo.ice_fraction(Tg)
    ql = qc_diag * (1.0 - ice_frac)
    qi = qc_diag * ice_frac

    # ---- 6) 구름폐쇄(진짜 omega 사용) ----
    cloud = _closure.cloud_fraction(rh, ql, qi, omega_mid, rh_crit=cfg.rh_crit)
    cf = cloud.cf
    c_col = cf.clamp(0.0, 1.0).max(dim=0).values  # (J,I) max-overlap, column_rce.py와 동일 근거

    # ---- 7) 복사 ----
    dry_shape = _bands.dry_optical_depth_profile(d.sigh, TAU_EXP_DEFAULT).view(-1, 1, 1)
    h2o_shape = _bands.h2o_optical_depth_profile(qv, dp, _units.G)
    bands4 = bands4_from_config(cfg)  # 하드코딩 해소(2026-08-06) — 기본 cfg에서 종전과 byte-identical

    fnet_total = torch.zeros((L + 1,) + Tg.shape[1:], dtype=Tg.dtype, device=Tg.device)
    olr_total = torch.zeros(Tg.shape[1:], dtype=Tg.dtype, device=Tg.device)
    lw_down_surf = torch.zeros(Tg.shape[1:], dtype=Tg.dtype, device=Tg.device)
    B_layer = _units.SIGMA_SB_PHYS * Tg.clamp(min=50.0) ** 4  # (L,J,I)
    Ts_clamped = state.Ts.clamp(min=50.0)

    for band in bands4:
        tr_clear = _bands.band_transmission(band, dry_shape, h2o_shape)  # (L,J,I)
        tr_eff = (tr_clear * (1.0 - EPSILON_C_DEFAULT * cf)).clamp(min=1e-9, max=1.0)
        Bb = band.frac * B_layer
        b_emit = Bb * (1.0 - tr_eff)

        # 벡터화(원래 레벨별 for-loop 상하향 재귀, `_lw_scan_down`/`_lw_scan_up`
        # 독스트링에 닫힌형 유도·수치안전성 검증 근거 전부 기록됨).
        Dd = _lw_scan_down(tr_eff, b_emit)

        surf_source = band.frac * _units.SIGMA_SB_PHYS * Ts_clamped ** 4  # 진짜 지표원(Stage1 단순화 걷어냄)
        Uu = _lw_scan_up(tr_eff, b_emit, surf_source)

        fnet_total = fnet_total + (Uu - Dd)
        olr_total = olr_total + Uu[0]
        lw_down_surf = lw_down_surf + Dd[L]

    dT_lw = _units.G / (_units.CP_D * dp) * (fnet_total[1:] - fnet_total[:-1])

    # ---- Stage4: h_ice로부터 이 스텝의 유효 지표장(알베도/증발효율) 재계산 ----
    # 되먹임의 실제 배선 지점(a) — 모듈독스트링 §Stage4. ice_enabled=False면
    # Stage3와 완전히 동일한 정적 state.surf 그대로 사용(회귀비교용).
    effective_surf = (
        _seaice.effective_surface_fields(
            state.surf, state.h_ice, ice_albedo=cfg.ice_albedo, ocean_albedo=cfg.ocean_albedo
        )
        if cfg.ice_enabled
        else state.surf
    )

    # 어블레이션: seasonal_cycle_enabled=False면 declination() 자체를 호출하지 않고
    # decl=0(영구 춘분/추분)으로 고정. diurnal_cycle_enabled=False면 순간일사 대신
    # 하루평균 닫힌형 일사(insolation_toa_daily_mean, lon/시각 무관)를 쓴다(모듈독
    # 스트링 §구조요소 디버그/어블레이션 토글 — 각 토글의 정확한 수식 근거).
    if cfg.seasonal_cycle_enabled:
        decl = _seasonal.declination(
            torch.tensor(state.t_seconds, dtype=cfg.dtype, device=cfg.dev),
            t_year_s=cfg.t_year_s,
            obliquity_deg=cfg.obliquity_deg,
        )
    else:
        decl = torch.zeros((), dtype=cfg.dtype, device=cfg.dev)
    if cfg.diurnal_cycle_enabled:
        sw_toa = _diurnal.insolation_toa(
            sp.lat, sp.lon, state.t_seconds, decl, cfg.s0_toa, t_day_s=cfg.t_day_s
        )
    else:
        sw_toa = _diurnal.insolation_toa_daily_mean(sp.lat, decl, cfg.s0_toa)
    # Phase 0 이심률 노브(PLAN.md §2.2 신규): e=0(기본)이면 곱 연산 자체를 스킵해
    # byte-identical. 거리인자는 스칼라라 (J,I) 브로드캐스트 곱 1회 비용뿐.
    if cfg.eccentricity != 0.0:
        sw_toa = sw_toa * _seasonal.orbital_distance_factor(
            state.t_seconds, cfg.eccentricity, cfg.perihelion_doy, t_year_s=cfg.t_year_s
        )
    sw_result = _coupling.surface_shortwave(
        sw_toa, c_col, cloud_albedo=cfg.cloud_albedo, surface_albedo=effective_surf.albedo
    )

    # ---- 8) 지표결합: Ts(스킨) 갱신 + T_sub(서브스트레이트) 갱신 + 최하층 대기 SH/증발 주입 ----
    # 2026-08-06: 육지 스킨+서브스트레이트 2층 구조(surface/land.py::apply_surface_coupling
    # 독스트링 참고) — T_sub는 여기서만 갱신되고 아래 Stage4 해빙/OHT 분기(land_mask로
    # 이미 게이팅됨)의 영향을 받지 않는다(육지 셀은 항상 Ts_bulk를 그대로 쓰므로).
    wind_speed = torch.sqrt((u[-1] ** 2 + v[-1] ** 2).clamp(min=1.0))  # 최소풍속 바닥(0풍속 특이점 방지)
    Ts_bulk, T_sub_new, Tg_bl, qv_bl, sfluxes = _land.apply_surface_coupling(
        state.Ts,
        state.T_sub,
        effective_surf,
        Tg=Tg,
        qv_g=qv,
        sw_absorbed_by_surface=sw_result.absorbed_by_surface,
        lw_down=lw_down_surf,
        ps=ps,
        dp_lowest=dp[-1],
        wind_speed=wind_speed,
        dt=dt,
    )

    # ---- Stage4: 해빙 되먹임의 실제 배선 지점(b) — 해양 셀 Ts를 land.py의 평범한
    # 클램프-Euler(Ts_bulk, 위에서 계산됨) 대신 ice_step()으로 다시 계산해 덮어쓴다.
    # SH/LE(대기로 가는 플럭스, sfluxes)는 이미 유효 evap_beta로 올바르게 계산됐으므로
    # 그대로 쓰고(육지/해양/해빙 전부), 오직 "지표 자신의 온도 갱신 방식"만 해양셀에서
    # 교체한다. Fnet엔 OHT 수렴장(state.q_oht, 육지셀은 build_qflux_field가 이미
    # 정확히 0으로 마스킹)이 더해진다.
    land_mask = state.surf.land_mask
    if cfg.ice_enabled:
        fnet_ocean = sfluxes.net_surface + state.q_oht
        Ts_ice_branch, h_ice_raw = _seaice.ice_step(
            state.Ts, state.h_ice, fnet_ocean, state.surf.heat_capacity, dt
        )
        Ts_new = torch.where(land_mask, Ts_bulk, Ts_ice_branch)
        h_ice_new = torch.where(land_mask, torch.zeros_like(h_ice_raw), h_ice_raw)
    elif cfg.oht_enabled:
        # 2026-08-05 Stage4 감사 결함수정: ice_enabled=False일 때 state.q_oht가
        # 계산만 되고 어디에도 반영 안 되는 조용한 no-op이었음(두 플래그가 비직교
        # 라는 문서주장과 모순). ice_step()의 Regime A(개방해양) 벌크갱신
        # `Ts+dt*Fnet/c_ml`과 동일 공식을 해빙열역학 없이 그대로 적용해 OHT만
        # 단독으로 반영 — land.py의 Ts_bulk는 애초에 q_oht를 모르므로 사후보정.
        ocean_dT = dt * state.q_oht / state.surf.heat_capacity
        Ts_new = torch.where(land_mask, Ts_bulk, Ts_bulk + ocean_dT)
        h_ice_new = state.h_ice
    else:
        Ts_new = Ts_bulk
        h_ice_new = state.h_ice

    # ---- 9) 대규모 응결(순간 포화조정) ----
    L_eff = (1.0 - ice_frac) * _units.LV + ice_frac * _units.LS
    dT_latent = L_eff * qc_diag / _units.CP_D
    qv_after_cond = (qv_bl - qc_diag).clamp(min=0.0)
    precip_ls = (qc_diag * dp / _units.G).sum(0) / dt  # kg/m^2/s

    # SW는 지표에서만 흡수한다(대기 SW흡수 없음 — clouds/coupling.py의 투명대기
    # 가정을 그대로 승계, Stage1 column_rce.py와 동일 명시적 한계). 흡수된 SW는
    # 이미 위 8)의 `apply_surface_coupling`에서 지표 Ts 텐던시로 전량 반영됐으므로
    # 대기 온도장에 별도 SW 텐던시를 더하지 않는다(0으로 둔다는 것 자체가 이
    # 가정의 코드상 표현).
    # 마찰열(dT_fric, §2b)은 LW와 같은 자리에서 주입 — 대류조정 전에 들어가므로
    # BL 가열이 대류를 구동하는 물리 순서도 자연스럽다. dT_fric은 이미 per-step
    # 증분(K)이라 dt를 곱하지 않는다.
    Tg_rad = Tg_bl + dt * dT_lw + dT_fric
    Tg_pre_conv = (Tg_rad + dT_latent).clamp(min=100.0)

    # ---- 10) 대류조정 ----
    conv = _convect.sbm_convect(Tg_pre_conv, qv_after_cond, ps, Phi, d.sigh, dt)

    total_dT = (conv.T - Tg).clamp(min=-MAX_DT_PER_STEP_K_3D * (dt / 1800.0), max=MAX_DT_PER_STEP_K_3D * (dt / 1800.0))
    Tg_new = Tg + total_dT
    qv_new = conv.qv.clamp(min=0.0)
    qv_new = _transport.positivity_fill(qv_new, sp.w)

    d.T = sp.grid_to_spec(Tg_new)
    d.q = sp.grid_to_spec(torch.log((ps / d.p0).clamp(min=1e-6)))  # q=ln(ps/P0) 정규화 일관 유지(작업항목 6)

    # ---- 물리증분 leapfrog 양 시간레벨 일관 적용 (2026-08-06, 문제B 시간이산화 +4.37 W/m² 수정) ----
    # si_solver.step()은 T_new = T_prev + 2dt·NL(center)로 "prev 기반" 전진하므로,
    # 물리증분을 center(d.T)에만 기록하면 각 leapfrog 체인(짝/홀 시간레벨)이 물리증분을
    # 한 스텝 걸러서만 받는다 → 체인 간 비대칭이 2Δt 컴퓨테이셔널 모드(스텝 std 9.1)를
    # 만들고 E=cp·mean(T·ps) 비선형 정류로 가짜 에너지 주입 +4.37 W/m²를 낳았다
    # (PROGRESS.md "§3) 주범(+4.37)의 정체" 정확 장부). 물리증분을 상태조정으로 취급해
    # 양 시간레벨에 동일하게 적용하면(표준 split-physics leapfrog 규약) 체인 간 물리
    # 비대칭이 소멸한다. ps는 물리로 안 변하고(qp 불변), 운동량 물리(경계층 마찰)는
    # 위 _apply_bl_friction이 동일 원리로 center에만 적용되나 T 장부(DA) 주범이 아니므로
    # 이번 범위 밖. sp.tri 곱은 prev 저장 규약(si_solver.py:528)과 동일한 절단 마스크.
    if d._prev is not None:
        _zp, _dp, _Tp, _qp = d._prev
        d._prev = (_zp, _dp, _Tp + sp.grid_to_spec(total_dT) * sp.tri, _qp)

    new_state = Stage3State(
        d=d, qv=qv_new, Ts=Ts_new, T_sub=T_sub_new, t_seconds=state.t_seconds + dt, surf=state.surf,
        ps_prev=ps, h_ice=h_ice_new, q_oht=state.q_oht,
    )

    # ---- 진단(SNOWBALL 게이트용 SSTeq/SSTpole + ITCZ/land-sea/계절 진단 포함) ----
    # precip_field는 텐서 그대로 두는 값이라 sync 비용이 없어 sync_diag와 무관하게
    # 항상 계산한다(호출부의 30*log_every_steps 조건은 log_every_steps 조건의
    # 부분집합이라 실제 접근 시점엔 항상 sync_diag=True로 호출됨, scripts/*_smoke.py
    # 참고). 나머지 스칼라 필드는 sync_diag=False면 전부 NaN(물리에 영향 없음 —
    # new_state는 이 지점 이전에 이미 완전히 확정됨).
    precip_field = conv.precip + precip_ls

    if sync_diag:
        lat_deg = sp.lat * 180.0 / torch.pi
        ocean = ~land_mask
        eq_band = (lat_deg.abs() < 10.0).view(-1, 1) & ocean
        pole_band = (lat_deg.abs() > 60.0).view(-1, 1) & ocean
        nh_pole_band = (lat_deg > 60.0).view(-1, 1) & ocean
        sh_pole_band = (lat_deg < -60.0).view(-1, 1) & ocean

        # 가우스 구적 면적가중(w2d) — plain .mean()은 극지 셀을 과대가중한다(문제A 잔재
        # 교정, 2026-08-06). 마스크 서브셋 평균은 sp.global_mean 치환이 불가하므로
        # "마스크 영역 내 가중평균" (x*w)[m].sum()/w[m].sum() 형태를 쓴다.
        w2d = sp.w.view(-1, 1).expand(sp.J, sp.I)

        def _wmean_masked(x, m):
            return float((x * w2d)[m].sum() / w2d[m].sum())

        sst_eq = _wmean_masked(Ts_new, eq_band) if bool(eq_band.any()) else float(sp.global_mean(Ts_new))
        sst_pole = _wmean_masked(Ts_new, pole_band) if bool(pole_band.any()) else float(Ts_new.min())
        sst_pole_nh = _wmean_masked(Ts_new, nh_pole_band) if bool(nh_pole_band.any()) else float("nan")
        sst_pole_sh = _wmean_masked(Ts_new, sh_pole_band) if bool(sh_pole_band.any()) else float("nan")
        land_mean_t = _wmean_masked(Ts_new, land_mask) if bool(land_mask.any()) else float("nan")
        land_sub_mean_t = _wmean_masked(T_sub_new, land_mask) if bool(land_mask.any()) else float("nan")
        ocean_mean_t = _wmean_masked(Ts_new, ocean) if bool(ocean.any()) else float("nan")

        # --- 육지 스킨+서브스트레이트 에너지수지 잔차 진단(m5dev G2 Eresid 패턴,
        # land.py::land_energy_residual_w_m2 독스트링 참고) — 육지 셀에서만 의미있음.
        # Ts_new는 land_mask에서 Ts_bulk와 정확히 같으므로(Stage4 분기가 해양 셀만
        # 덮어씀) 여기서 그대로 써도 안전하다.
        if bool(land_mask.any()):
            _resid_field = _land.land_energy_residual_w_m2(
                state.Ts, Ts_new, state.T_sub, T_sub_new, sfluxes.net_surface, effective_surf, dt
            )
            land_energy_resid_w_m2 = _wmean_masked(_resid_field.abs(), land_mask)
        else:
            land_energy_resid_w_m2 = float("nan")

        # --- Stage4 진단: 결빙 면적비/두께(가우스 구적 면적가중, w2d는 위에서 정의) ---
        ocean_f = ocean.to(cfg.dtype)
        ocean_area = (w2d * ocean_f).sum().clamp(min=1e-30)
        ice_present_mask = (h_ice_new > 0.0) & ocean
        sea_ice_area_frac = float((w2d * ice_present_mask.to(cfg.dtype)).sum() / ocean_area)
        h_ice_max_diag = float(h_ice_new.max())
        h_ice_mean_ocean = float((h_ice_new * w2d * ocean_f).sum() / ocean_area)

        # --- Stage5 opt-in: clear-sky(cf=0) 두 번째 복사패스 ---
        if compute_clear_sky:
            cf_zero = torch.zeros_like(cf)
            c_col_zero = torch.zeros_like(c_col)
            olr_clear_total = _lw_olr_pass(cf_zero, dry_shape, h2o_shape, bands4, B_layer, Ts_clamped)
            sw_clear = _coupling.surface_shortwave(
                sw_toa, c_col_zero, cloud_albedo=cfg.cloud_albedo, surface_albedo=effective_surf.albedo
            )
            olr_clear_val = float(sp.global_mean(olr_clear_total))
            asr_clear_val = float(sp.global_mean(sw_clear.toa_absorbed_total))
        else:
            olr_clear_val = float("nan")
            asr_clear_val = float("nan")

        diag = StepDiagnostics(
            # 면적가중(Gaussian quadrature) 전구평균 — 순수 .mean()은 격자점 단순평균이라
            # 고위도 셀(면적 작음)을 과대반영하는 편향이 있다(2026-08 self-check 발견,
            # gates/benchmark.py는 처음부터 sp.global_mean()을 썼음 — 여기만 누락돼 있었음).
            olr=float(sp.global_mean(olr_total)),
            asr=float(sp.global_mean(sw_result.toa_absorbed_total)),
            olr_clear=olr_clear_val,
            asr_clear=asr_clear_val,
            surface_absorbed_sw=float(sp.global_mean(sw_result.absorbed_by_surface)),
            surface_lw_down=float(sp.global_mean(lw_down_surf)),
            column_cloud_fraction=float(sp.global_mean(c_col)),
            precip_conv=float(sp.global_mean(conv.precip)),
            precip_ls=float(sp.global_mean(precip_ls)),
            evap=float(sp.global_mean(sfluxes.evap)),
            sh=float(sp.global_mean(sfluxes.sh)),
            # rh는 (L,J,I) 3D — global_mean은 (J,I)면적가중만 하고 레벨축은 그대로
            # 남기므로(반환 shape (L,)), 레벨평균은 기존과 동일하게 단순평균으로 합성.
            mean_rh=float(sp.global_mean(rh).mean()),
            sst_eq=sst_eq,
            sst_pole=sst_pole,
            sst_pole_nh=sst_pole_nh,
            sst_pole_sh=sst_pole_sh,
            land_mean_t=land_mean_t,
            land_sub_mean_t=land_sub_mean_t,
            land_energy_resid_w_m2=land_energy_resid_w_m2,
            ocean_mean_t=ocean_mean_t,
            t_lowest_max=float(Tg_new[-1].max()),
            qv_max=float(qv_new.max()),
            precip_field=precip_field,
            cloud_field=c_col,
            sea_ice_area_frac=sea_ice_area_frac,
            h_ice_max=h_ice_max_diag,
            h_ice_mean_ocean=h_ice_mean_ocean,
            # 에너지 장부 진단(§2b/§9): 둘 다 dp 질량가중 연직적분의 전구 면적가중.
            fric_heating_w_m2=float(sp.global_mean((fric_ke * dp / _units.G).sum(0))) / dt,
            lh_ice_excess_w_m2=float(
                sp.global_mean(((_units.LS - _units.LV) * qi * dp / _units.G).sum(0))
            )
            / dt,
        )
    else:
        _nan = float("nan")
        diag = StepDiagnostics(
            olr=_nan,
            asr=_nan,
            olr_clear=_nan,
            asr_clear=_nan,
            surface_absorbed_sw=_nan,
            surface_lw_down=_nan,
            column_cloud_fraction=_nan,
            precip_conv=_nan,
            precip_ls=_nan,
            evap=_nan,
            sh=_nan,
            mean_rh=_nan,
            sst_eq=_nan,
            sst_pole=_nan,
            sst_pole_nh=_nan,
            sst_pole_sh=_nan,
            land_mean_t=_nan,
            land_sub_mean_t=_nan,
            land_energy_resid_w_m2=_nan,
            ocean_mean_t=_nan,
            t_lowest_max=_nan,
            qv_max=_nan,
            precip_field=precip_field,
            cloud_field=c_col,
            sea_ice_area_frac=_nan,
            h_ice_max=_nan,
            h_ice_mean_ocean=_nan,
            fric_heating_w_m2=_nan,
            lh_ice_excess_w_m2=_nan,
        )
    return new_state, diag


verify_all_tagged(__name__, globals())
