"""surface/diurnal.py — 일주기(자전에 따른 태양천정각) SI 재유도.

계획서(모듈 아키텍처): "surface/diurnal.py — diurnal.py 일주기 SI 재유도(신설 편입,
v1 누락)". 오케스트레이터 지시(Stage3 작업항목 3).

`m5dev/sphere/diurnal.py`는 편각=0(무계절 전용 M5-1a 범위) 고정 천정각 공식만
구현했다. 이 Stage는 **처음부터 land+계절+일주기를 전부 결합**하므로(계획서 §0
표 마지막 행 사용자 확정), 이 재유도판은 `declination`을 필수 인자로 받아 계절+
일주기를 동시에 반영하는 **완전한 천정각 공식**을 쓴다(m5dev의 `seasonal.py::
combined_weight`가 별도로 하던 걸 이 파일의 단일 함수로 흡수 — 계절과 일주기가
물리적으로 같은 천정각 공식의 두 항이므로 굳이 두 파일에 절반씩 나누지 않는다는
설계 판단).

## 자전주기로 실초일(solar day, 86400s)을 쓰는 이유(SIDycore의 항성일 OMEGA와 무관)

`dycore/si_solver.py`의 `SIDycore.omega`(자전각속도, 항성일 86164.09s 기준)는
**코리올리력**(자전좌표계 자체의 회전)을 결정하고, 이 파일의 `T_DAY_S=86400s`
(태양일)는 **격자에 고정된 경도(body-fixed longitude)를 기준으로 태양이 한 바퀴
도는 시간**을 결정한다 — 둘은 정의상 다른 양이다(항성일이 태양일보다 짧은 이유가
바로 공전 때문). `lon`(격자 경도)은 이미 자전좌표계에 고정된 좌표이므로, "이
좌표계 기준 태양시간각이 2*pi 도는 주기"는 OMEGA 값과 무관하게 **정의상 정확히
태양일(86400s)** — 그래서 이 둘을 서로 다른 상수로 독립적으로 유지하는 것이
맞고, SIDycore.omega를 여기서 재사용하면 오히려 틀린다(항성일-태양일 오차가
200일 적분에 누적되면 반나절 가까이 위상이 어긋난다).
"""
from __future__ import annotations

import math

import torch

from ..core.tags import ConstSource, const, verify_all_tagged

__all__ = [
    "zenith_cosine",
    "insolation_toa",
    "insolation_toa_daily_mean",
    "T_DAY_S",
]


@const(
    source=ConstSource.OBS,
    ref=(
        "평균 태양일(mean solar day) 길이 — 정의상 정확히 86400s(SI 초 자체가 "
        "역사적으로 이 값에서 유도됨). 격자에 고정된 경도 기준 태양 천정각의 "
        "자전주기로 사용(모듈독스트링 근거)"
    ),
)
def T_DAY_S():
    return 86400.0  # s


def zenith_cosine(
    lat: torch.Tensor,
    lon: torch.Tensor,
    t_seconds,
    decl,
    t_day_s: float = None,
) -> torch.Tensor:
    """태양 천정각의 코사인 cos(theta_z) [-1,1] — 계절(편각)+일주기(시간각) 결합.

    cos(theta_z) = sin(delta)*sin(phi) + cos(delta)*cos(phi)*cos(h)
    h = lon + 2*pi*t/T_day (시간각, 임의 위상 기준 — 절대 자오선 위상은 검증
    대상이 아니라 순수 관례).

    인자:
      lat, lon : (J,), (I,) 라디안(가우스 격자)
      t_seconds: 스칼라 또는 브로드캐스트 가능한 텐서 [s]
      decl     : `seasonal.declination(t_seconds)` 반환값 [rad] (필수 — 계절 결합)
    반환: (J,I) (또는 t_seconds/decl가 배치 차원을 가지면 그만큼 선행 차원 추가)
    """
    t_day = T_DAY_S if t_day_s is None else t_day_s
    phi = lat.view(-1, 1)
    lam = lon.view(1, -1)
    h = lam + (2.0 * math.pi) * (t_seconds / t_day)
    delta = decl
    cos_z = torch.sin(delta) * torch.sin(phi) + torch.cos(delta) * torch.cos(phi) * torch.cos(h)
    return cos_z


def insolation_toa(
    lat: torch.Tensor,
    lon: torch.Tensor,
    t_seconds,
    decl,
    s0_toa: float,
    t_day_s: float = None,
) -> torch.Tensor:
    """순간 TOA 일사 [W/m^2] = S0_TOA * clamp(cos(theta_z), 0) (밤/극야는 0).

    지구-태양 거리변화(이심률)는 무시(surface/seasonal.py 원궤도 가정과 일관).
    """
    cosz = zenith_cosine(lat, lon, t_seconds, decl, t_day_s=t_day_s)
    return s0_toa * cosz.clamp(min=0.0)


def insolation_toa_daily_mean(
    lat: torch.Tensor,
    decl,
    s0_toa: float,
) -> torch.Tensor:
    """일주기 OFF 어블레이션 모드: 위도별 **하루 평균** TOA 일사 [W/m^2].

    (`dycore/coupled_step.py::Stage3Config.diurnal_cycle_enabled=False`일 때
    `insolation_toa`의 순간값 대신 이 함수를 쓴다 — 결과적으로 경도/시각에
    무관한 값이 되어(아래 유도 참고) "일주기가 있는 3D 결합모델"을 "그 위도의
    하루 적분 에너지량만 같은 무일주기 모델"로 근사한다. Stage1 컬럼모델
    (`radiation/column_rce.py`)이 애초에 일주기 자체가 없는 구조와 가장
    가까운 비교대상이 되는 지점.)

    ## 유도(closed-form daily average, 표준 궤도역학 공식)

    순간 TOA 일사(=`insolation_toa`)는 `S0*max(cos(theta_z),0)`이고
    `cos(theta_z) = sin(delta)*sin(phi) + cos(delta)*cos(phi)*cos(h)`
    (`zenith_cosine` 참고, `h`=시간각, 하루 동안 0~2*pi 전부 훑음). 이를 `h`에
    대해 하루(2*pi) 평균한 닫힌형 적분이 이 함수다(Milankovitch daily-mean
    insolation, 예: Hartmann *Global Physical Climatology* eq. 2.x / Berger
    1978과 동일 공식):

        h0 = arccos( clamp(-tan(phi)*tan(delta), -1, 1) )   -- 일출~일몰 반각
        Q_day = (S0/pi) * ( h0*sin(phi)*sin(delta)
                             + cos(phi)*cos(delta)*sin(h0) )

    `clamp`가 극야/백야를 **분기 없이** 자동 처리한다: `-tan(phi)*tan(delta)`가
    +1을 넘으면(고위도+같은부호 편각, 백야) `h0->pi`이고 `sin(h0)->0`이라
    `Q_day -> S0*sin(phi)*sin(delta)`(하루 내내 해가 떠 있으므로 `cos(h)` 항은
    한 바퀴 평균이 0, 이 값 자체는 항상 >=0 — 백야 조건과 부호가 자동으로
    맞아떨어짐). -1 밑으로 내려가면(극야) `h0->0`이라 `Q_day->0`. 오프라인
    검증: 촘촘한 `h` 그리드에서 `insolation_toa`를 수치적분한 값과 상대오차
    <1e-6(테스트 `test_seasonal_diurnal.py` 참고).

    인자:
      lat : (J,) 라디안
      decl: 스칼라 또는 브로드캐스트 가능 텐서 [rad]
            (`seasonal.declination(t_seconds)` 반환값)
      s0_toa: TOA 총일사상수 [W/m^2]
    반환: (J,1) — **경도(lon) 의존성이 원리적으로 없다**(일주기를 평균해내면
    시간각과 함께 경도의존성도 사라짐, `insolation_toa`가 반환하는 (J,I)와
    달리 lon 축은 브로드캐스트로만 필요). 호출부에서 `(J,I)` 텐서와 곱/연산
    시 torch 브로드캐스트로 자동 확장된다.
    """
    phi = lat.view(-1, 1)
    delta = decl
    cos_h0 = (-torch.tan(phi) * torch.tan(delta)).clamp(min=-1.0, max=1.0)
    h0 = torch.arccos(cos_h0)
    q_day = (s0_toa / math.pi) * (
        h0 * torch.sin(phi) * torch.sin(delta)
        + torch.cos(phi) * torch.cos(delta) * torch.sin(h0)
    )
    return q_day


verify_all_tagged(__name__, globals())
