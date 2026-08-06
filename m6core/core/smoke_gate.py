"""core/smoke_gate.py — Stage 0 물리건강성 스모크 표준 러너.

계획서(~/.claude/plans/optimized-sniffing-llama.md, §Stage 0 / 모듈 아키텍처):
"core/smoke_gate.py — Stage 0 물리건강성 스모크 표준 러너(SNOWBALL/물수지/에너지수지
게이트, 모든 Stage의 GPU런에서 공용, 신설)". "이 Stage부터 모든 GPU런에 smoke_gate.py의
극지붕괴 체크 상시 적용"(§Stage 2).

아직 실제 GPU 모델이 없으므로(이번 라운드는 Stage 0, GPU 실행 없음) 여기 함수들은
전부 **가상의 로그/궤적 데이터(dict 또는 list-of-dict)를 입력받는 순수함수**로 설계돼
있다. 나중에 Stage 2+에서 실제 GPU런 출력(p19_* 스타일 jsonl 궤적 등)을 그대로 넣을 수
있도록 입력 스키마를 유연하게 받는다(`_extract_series` 참고).

SNOWBALL-FLAG 판별 로직 출처(계획서 지시 그대로 승계):
  - `wiki/AUDIT-LOG.md` 2026-07-27 "M5-INT 눈덩이가드 극야 오탐" — 무계절 모델용으로
    설계된 SSTpole<240K 단일임계값 가드가, 계절 도입 후에는 정상적인 극야 겨울철
    저온을 매번 오탐한다는 것이 최초로 확정된 사건.
  - 오늘(2026-08-05) HH-H 세션의 tau_dry 스모크 최종판정(AUDIT-LOG 5210-5239행) —
    진짜붕괴 vs 극야오탐을 실측 궤적으로 구분한 절차를 그대로 함수화했다:
      "SSTeq(적도)"가 열대정상(296.6~298.2K, 변동폭<2K)을 유지하는 채로
      "SSTpole(극지)"만 95일 창 내내 반등 없이 단조·비가역으로 무너지면(260→225K대,
      슬로프는 감속하되 부호반전 없음) 진짜 극지 국소 런어웨이 붕괴로 판정한다.
      계절 반전(반등)이 있었다면 극야오탐 의심 여지가 있었을 것이라는 것이 핵심 논거
      — 즉 "반등의 유무"가 계절오탐과 진짜붕괴를 가르는 결정적 신호.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Union

Trajectory = Union[Dict[str, Sequence[float]], Sequence[Dict[str, float]]]

# ---------------------------------------------------------------------------
# 게이트 임계값 (§핵심설계결정 4: "모든 게이트/문턱값은 도입 시 유도근거 의무기록")
# ---------------------------------------------------------------------------

#: SSTpole 눈덩이가드 절대임계값. AUDIT-LOG 2026-07-27 "M5-INT 눈덩이가드 극야 오탐"
#: 항목이 계승한 원 정의(무계절 모델 시절부터 쓰인 값) 그대로 유지 — 이 임계값 자체는
#: 바꾸지 않고, "임계값을 넘었을 때의 판정 로직"만 계절순환을 고려하도록 고친 것이
#: 이번 재설계의 핵심.
SNOWBALL_K = 240.0  # K

#: SSTeq(적도) 열대정상 판정 하한. 계획서 §Stage0 절차 원문: "SSTeq(적도)가 열대정상
#: (290K 이상)을 유지하는지". 오늘 HH-H 실측(296.6~298.2K)보다 다소 보수적인 하한을
#: 취해 여유를 둔다.
TROPICAL_HEALTHY_MIN = 290.0  # K

#: 이 이상 반등하면 "계절 반전"으로 인정(관측/모델 잡음이 아니라 진짜 계절순환).
#: HH-H 로그의 계절오탐 사례(극 221~251K, 진폭 ~30K급)와 진짜붕괴 사례(반등 0K)
#: 사이에 뚜렷한 간극이 있어 5K를 보수적 문턱으로 채택 — 이 값 자체는 아직 GPU
#: 실측으로 재보정 전이므로 CANDIDATE 성격의 방법론 노브임을 명시(§완료판정기준 4
#: 처럼 Stage 2 스모크런에서 실측 재확인 필요).
REBOUND_MIN_K = 5.0  # K

#: 반등이 이 정도 지속돼야 "단발성 노이즈"가 아니라 계절 반전으로 인정.
REBOUND_MIN_DAYS = 10.0  # days

#: 물수지 게이트 P/E 허용오차. const_table.py `PE_TH` 주석 "gate1 |P/E-1|<0.05" 승계.
PE_THRESHOLD_DEFAULT = 0.05

#: 물수지 게이트 tail-window 비율(0~1) — 마지막 `tail_fraction`만큼만 남기고
#: 앞부분(스핀업)은 판정에서 제외한다. 실측 근거(2026-08-06 재판정,
#: `scripts/stage4_smoke_result.json` 300일 T21 런): 첫 로그 시점(day=0.02)은
#: evap≈8.4e-6(거의 0)이라 P/E=284배라는 순수 "로그시작 아티팩트"이고, day>=1부터는
#: 즉시 P/E≈1.02로 수렴해 그 뒤로는 쭉 0.05 임계 안에 머무른다(day>=270 tail 평균
#: 1.006). 마지막 10%(=300일 런에서 day>=270)만 남겨도 이 스파이크를 확실히
#: 배제하면서 물리적으로 의미 있는 정상상태 구간은 넉넉히 포함한다 — 절대 day
#: 하드코딩 대신 비율로 둬서 150~200일짜리 어블레이션 런에도 같은 "성숙도 비율"
#: 기준이 자동으로 맞춰지게 한다. `day` 시계열이 traj에 없으면(과거 합성 테스트
#: 등) 조용히 비활성화되고 전체 평균으로 폴백한다(하위호환).
WATER_TAIL_FRACTION_DEFAULT = 0.1

#: 에너지수지 게이트 tail-window 비율 — 실측(위와 동일 300일 런)에서 net
#: TOA(asr-olr)가 day 0~150 구간 동안 -26 -> -45 W/m^2로 단조 이동하다가(스핀업
#: 열적 재조정, 아직 평형 아님) day~180 이후부터는 -42~-47 W/m^2 협소 구간에서
#: 정체한다(day>=200 표준편차 ~3.7 W/m^2, 평균 -46.6 W/m^2 — day>=270 평균도
#: -46.7 W/m^2로 사실상 동일, 재판정 절 참고). 마지막 1/3(tail_fraction=1/3)은
#: 300일 런에서 정확히 day>=200에 해당해 이 정체구간 시작과 일치한다 — 절대 day
#: 하드코딩 대신 비율로 둬서 다른 길이의 런에도 같은 기준이 자동 적용되게 한다.
#: (중요: 이 tail-window는 "봐줘서 통과시키는" 장치가 아니라 "스핀업 전이구간을
#: 빼고 진짜 정상상태 편향을 정직하게 재는" 장치다 — 실측에서 tail 평균이 전체
#: 평균보다 오히려 더 나쁘다는 것 자체가 이 FAIL이 스핀업 아티팩트가 아니라는
#: 증거 중 하나, §재판정 참고.)
ENERGY_TAIL_FRACTION_DEFAULT = 1.0 / 3.0

#: 에너지수지 게이트 |dEtot/dt|(실전 입력에선 ≈|net TOA| = |asr-olr|, TOA만이
#: 유일한 경계인 전지구 컬럼 에너지보존 항등식으로 동치) 허용오차[W/m^2].
#: 이전 값(1e-3)은 `m5dev/const_table.py`가 스스로 "gate3' — 유도 미확인"이라 자인한
#: 자리표시자였다. 2026-08-06 재판정에서 이 값이 사실상 "300일 런으로는 무엇을
#: 넣어도 통과 불가능한" 수준이었음이 드러났다(스핀업 재조정 후 tail-window
#: 평균조차 실측 -46.6 W/m^2, 4자리 이상 초과 — 아래 참고).
#: 재설계 근거: 실제 지구 TOA 에너지수지 관측잔여 불균형은 Trenberth & Fasullo
#: (2008, J.Climate 21, "An Observational Estimate of Inferred Global Warming")/
#: Loeb et al.(2012, Nature Geosci, CERES EBAF) 재구성 기준 대체로 ~0.6-0.85 W/m^2
#: — 이 프로젝트가 `ocean_ice/oht.py` OHT_PEAK_PW 앵커에 이미 쓰고 있는 것과 동일
#: 문헌계열(Trenberth & Caron 2001 / Trenberth & Fasullo 2008)이므로 새 임계값도
#: 같은 계열에서 앵커링한다. 이 관측값을 그대로 쓰지 않고 여유를 두는 이유: tail-
#: window 평균은 유한 표본(300일 런 tail 1/3 ≈ 100개 일별 샘플)의 평균이라 표본
#: 오차가 남는다 — 실측 tail 표준편차 ~3.7 W/m^2(day>=200)를 표본크기 ~100으로
#: 나눈 표준오차는 ~0.37 W/m^2이므로, 관측값 상한(0.85 W/m^2) 위에 이 정도 여유를
#: 더한 값을 취한다: 0.85 + 2*0.37 ≈ 1.6 -> 1.5 W/m^2로 반올림. 그래도 이번 실측
#: -46.6 W/m^2 FAIL은 이 새 임계값으로도 30배 이상 초과라, "임계값이 너무
#: 빡빡해서 FAIL"이 아니라 "진짜 에너지수지 결함"이라는 것이 이 재설계로 오히려
#: 더 분명해진다(§재판정 — ICE_ALBEDO/OHT_PEAK_PW 개별 어블레이션 참고).
DETOT_THRESHOLD_DEFAULT = 1.5


# ---------------------------------------------------------------------------
# 입력 정규화 헬퍼 — dict-of-array 또는 list-of-record(dict) 양쪽 다 지원
# ---------------------------------------------------------------------------


def _extract_series(traj: Trajectory, *keys: str) -> List[float]:
    """궤적 데이터에서 시계열 하나를 뽑는다.

    두 입력 형태를 모두 지원한다:
      - dict-of-array: ``{"day": [...], "sst_pole": [...], ...}``
      - list-of-record: ``[{"day": 0, "sst_pole": 260.6, ...}, ...]``

    ``keys``에 별칭을 여러 개 주면(첫 매치 우선) 로그 포맷마다 다른 필드명
    표기(`sst_pole` vs `SSTpole` 등)를 흡수한다.
    """
    if isinstance(traj, dict):
        for k in keys:
            if k in traj:
                return [float(x) for x in traj[k]]
        raise KeyError(f"traj(dict)에 {keys} 중 어느 키도 없음: {sorted(traj.keys())}")

    records = list(traj)
    if not records:
        raise ValueError("빈 궤적 데이터로는 게이트 판정을 할 수 없다")
    for k in keys:
        if k in records[0]:
            return [float(r[k]) for r in records]
    raise KeyError(
        f"traj(list of dict)에 {keys} 중 어느 키도 없음: {sorted(records[0].keys())}"
    )


def _mean(xs: Sequence[float]) -> float:
    xs = list(xs)
    if not xs:
        raise ValueError("빈 시계열의 평균은 정의 불가")
    return sum(xs) / len(xs)


def _has_rebound(
    day: Sequence[float],
    series: Sequence[float],
    min_k: float = REBOUND_MIN_K,
    min_days: float = REBOUND_MIN_DAYS,
) -> bool:
    """단조하강 궤적 속에 "계절 반전"급 반등이 있는지 스캔.

    직전까지의 최저점(running min)을 추적하다가, 그 최저점보다 ``min_k`` 이상
    높아진 채로 ``min_days`` 이상 유지되면 반등으로 인정한다. 진짜 런어웨이
    붕괴(HH-H 실측, 95일간 260→225K 단조하강, 반등 0)에서는 running min이
    끝까지 갱신되기만 하므로 이 조건이 결코 성립하지 않는다. 반대로 계절순환
    (겨울 저점 -> 봄 회복 -> 여름 고점)에서는 한 계절만 지나도 수십 K급 반등이
    수개월 유지되므로 즉시 True.
    """
    n = len(series)
    if n == 0:
        return False
    running_min = series[0]
    running_min_day = day[0]
    for i in range(1, n):
        if series[i] < running_min:
            running_min = series[i]
            running_min_day = day[i]
            continue
        rise = series[i] - running_min
        duration = day[i] - running_min_day
        if rise >= min_k and duration >= min_days:
            return True
    return False


def _optional_day_series(traj: Trajectory) -> Optional[List[float]]:
    """traj에 `day` 시계열이 있으면 뽑고, 없으면(과거 합성 테스트 등) None —
    tail-window 필터를 "day가 있을 때만 켜지는" 하위호환 opt-in으로 만들기 위한
    헬퍼."""
    try:
        return _extract_series(traj, "day")
    except (KeyError, ValueError):
        return None


def _tail_mask(day: Sequence[float], tail_fraction: float) -> List[bool]:
    """day 시계열에서 마지막 `tail_fraction`(0~1) 구간에 속하는 인덱스만 True.

    절대 day 값이 아니라 (day_max - day_min)에 대한 비율로 자른다 — 300일 런과
    150~200일 어블레이션 런처럼 길이가 다른 궤적에도 "같은 성숙도 비율" 기준이
    자동으로 맞춰지게 하기 위함(WATER_TAIL_FRACTION_DEFAULT/
    ENERGY_TAIL_FRACTION_DEFAULT 모듈독스트링 참고). 구간 폭이 0이거나(단일
    시점) tail_fraction이 전체를 덮으면 전부 True.
    """
    if not day:
        return []
    d_min, d_max = min(day), max(day)
    span = d_max - d_min
    if span <= 0:
        return [True] * len(day)
    cutoff = d_max - span * tail_fraction
    return [dd >= cutoff for dd in day]


def _select_tail(
    day: Optional[Sequence[float]], series: Sequence[float], tail_fraction: Optional[float]
) -> List[float]:
    """(day, tail_fraction)이 둘 다 주어졌을 때만 series를 tail-window로 잘라
    반환한다. 어느 한쪽이라도 없으면(하위호환 폴백) series 그대로 반환. 필터링
    결과가 빈 리스트가 되는 경우(방어적, 정상적으론 발생 안 함)에도 원본으로
    폴백해 ValueError 유발을 막는다."""
    series = list(series)
    if day is None or tail_fraction is None:
        return series
    n = min(len(day), len(series))
    mask = _tail_mask(list(day[:n]), tail_fraction)
    picked = [s for m, s in zip(mask, series[:n]) if m]
    return picked if picked else series


# ---------------------------------------------------------------------------
# (a) SNOWBALL-FLAG 판정
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SnowballVerdict:
    """`judge_snowball`의 판정 결과."""

    flag: str  # "NORMAL" / "SEASONAL_FALSE_POSITIVE" / "POLAR_COLLAPSE" / "GLOBAL_COLLAPSE"
    sst_eq_min: float
    sst_pole_min: float
    rebound_detected: bool
    is_snowball: bool  # True면 실제 abort/REJECTED 판정 대상(POLAR/GLOBAL_COLLAPSE)
    detail: str


def judge_snowball(traj: Trajectory) -> SnowballVerdict:
    """SNOWBALL-FLAG 판정 — 계절오탐(극야) vs 진짜붕괴를 구분한다.

    입력: ``day``/``sst_eq``(별칭 ``SSTeq``, ``sst_equator``)/
    ``sst_pole``(별칭 ``SSTpole``, ``sst_polar``) 세 시계열.

    판정 순서:
      1. SSTpole이 한 번도 `SNOWBALL_K`(240K) 밑으로 내려가지 않으면 NORMAL.
      2. 내려갔는데 SSTeq(적도)까지 `TROPICAL_HEALTHY_MIN`(290K) 밑으로 무너졌으면
         극지 국소 문제가 아니라 GLOBAL_COLLAPSE(전지구 붕괴) — 계절오탐 판정 로직
         자체가 부적용되는 더 심각한 상태이므로 반등 유무와 무관하게 붕괴로 등급.
      3. SSTeq는 정상인데 SSTpole에 `_has_rebound`가 검출한 유의미한 반등이 있으면
         SEASONAL_FALSE_POSITIVE(극야오탐) — 계절이 도는 중이라는 뜻.
      4. SSTeq도 정상, 반등도 없으면 POLAR_COLLAPSE(진짜 극지 국소 런어웨이 붕괴) —
         오늘 HH-H tau_dry 스모크가 확정한 바로 그 패턴.
    """
    day = _extract_series(traj, "day")
    sst_eq = _extract_series(traj, "sst_eq", "SSTeq", "sst_equator")
    sst_pole = _extract_series(traj, "sst_pole", "SSTpole", "sst_polar")
    if not (len(day) == len(sst_eq) == len(sst_pole)):
        raise ValueError(
            f"day/sst_eq/sst_pole 길이 불일치: {len(day)}/{len(sst_eq)}/{len(sst_pole)}"
        )

    order = sorted(range(len(day)), key=lambda i: day[i])
    day = [day[i] for i in order]
    sst_eq = [sst_eq[i] for i in order]
    sst_pole = [sst_pole[i] for i in order]

    eq_min = min(sst_eq)
    pole_min = min(sst_pole)
    eq_ok = eq_min >= TROPICAL_HEALTHY_MIN

    if pole_min >= SNOWBALL_K:
        flag = "NORMAL"
        rebound = False
    else:
        rebound = _has_rebound(day, sst_pole)
        if not eq_ok:
            flag = "GLOBAL_COLLAPSE"
        elif rebound:
            flag = "SEASONAL_FALSE_POSITIVE"
        else:
            flag = "POLAR_COLLAPSE"

    is_snowball = flag in ("POLAR_COLLAPSE", "GLOBAL_COLLAPSE")
    detail = (
        f"SSTeq_min={eq_min:.2f}K(정상기준{TROPICAL_HEALTHY_MIN:.0f}K↑), "
        f"SSTpole_min={pole_min:.2f}K(임계{SNOWBALL_K:.0f}K↓), "
        f"rebound={rebound} -> {flag}"
    )
    return SnowballVerdict(
        flag=flag,
        sst_eq_min=eq_min,
        sst_pole_min=pole_min,
        rebound_detected=rebound,
        is_snowball=is_snowball,
        detail=detail,
    )


# ---------------------------------------------------------------------------
# (b)/(c) 공용 게이트 판정 결과
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GateVerdict:
    """물수지/에너지수지 등 스칼라 임계값 게이트의 공용 판정 결과."""

    name: str
    passed: bool
    value: float
    threshold: float
    detail: str


# ---------------------------------------------------------------------------
# (b) 물수지 게이트
# ---------------------------------------------------------------------------


def judge_water_balance(
    traj: Trajectory,
    *,
    pe_threshold: float = PE_THRESHOLD_DEFAULT,
    tail_fraction: Optional[float] = WATER_TAIL_FRACTION_DEFAULT,
) -> GateVerdict:
    """P/E(강수/증발) 물수지 게이트.

    입력: ``precip``(별칭 ``P``)/``evap``(별칭 ``E``) 시계열(또는 상수 배열),
    선택적으로 ``day`` 시계열.
    판정: 두 시계열 평균의 비 |P/E - 1| < ``pe_threshold`` 이면 통과.
    임계값 근거: `m5dev/const_table.py`의 `PE_TH` 주석 "gate1 |P/E-1|<0.05" 승계.

    ``tail_fraction``(기본 `WATER_TAIL_FRACTION_DEFAULT`): traj에 ``day``가
    있으면 마지막 이 비율 구간만 남기고 평균을 낸다(스핀업 로그시작 P/E 스파이크
    배제 — 모듈독스트링 참고). ``day``가 없으면(과거 합성 테스트 등) 조용히
    비활성화되고 하위호환대로 전체 평균을 쓴다. 명시적으로 `None`을 넘기면
    tail-window 자체를 끄고 항상 전체 평균을 쓴다(레거시 동작 재현용).
    """
    precip = _extract_series(traj, "precip", "P")
    evap = _extract_series(traj, "evap", "E")
    day = _optional_day_series(traj)
    precip = _select_tail(day, precip, tail_fraction)
    evap = _select_tail(day, evap, tail_fraction)
    p_mean = _mean(precip)
    e_mean = _mean(evap)
    if e_mean == 0:
        raise ValueError("증발량 평균이 0 — P/E 비를 정의할 수 없음")
    ratio = p_mean / e_mean
    passed = abs(ratio - 1.0) < pe_threshold
    window_note = (
        f"tail_fraction={tail_fraction}(n={len(precip)})"
        if day is not None and tail_fraction is not None
        else "전체평균(day 없음 또는 tail_fraction=None)"
    )
    return GateVerdict(
        name="water_balance",
        passed=passed,
        value=ratio,
        threshold=pe_threshold,
        detail=f"P/E={ratio:.4f} (|비-1|={abs(ratio - 1.0):.4f}, 임계 {pe_threshold}, "
        f"{window_note}) -> {'PASS' if passed else 'FAIL'}",
    )


# ---------------------------------------------------------------------------
# (c) 에너지수지 게이트
# ---------------------------------------------------------------------------


def _has_key(traj: Trajectory, key: str) -> bool:
    if isinstance(traj, dict):
        return key in traj
    return bool(traj) and key in traj[0]


def judge_energy_balance(
    traj: Trajectory,
    *,
    detot_threshold: float = DETOT_THRESHOLD_DEFAULT,
    tail_fraction: Optional[float] = ENERGY_TAIL_FRACTION_DEFAULT,
) -> GateVerdict:
    """dEtot/dt 에너지수지 게이트.

    입력은 셋 중 하나(우선순위 순):
      1. ``detot_dt`` 시계열(이미 미분된 값, W/m^2 등)을 직접 준 경우 그대로 사용.
      2. ``asr``(흡수 SW)/``olr``(방출 LW) 시계열을 준 경우 net TOA = asr-olr을
         dEtot/dt의 실측 대리값으로 쓴다 — TOA가 유일한 경계인 전지구 컬럼
         에너지보존 항등식(dEtot/dt = 순입력 - 순출력 = ASR - OLR, 표면/해양
         저류항까지 포함한 전 컬럼 기준)으로 정확히 동치이며, 실제 GPU 스모크런
         궤적(`scripts/stage4_smoke.py`)이 etot를 직접 적분·기록하지 않고
         asr/olr만 남기므로 이 경로가 실전 배선 경로다.
      3. ``day`` + ``etot``(총 에너지 시계열)을 준 경우 유한차분으로 dEtot/dt를 계산.

    판정: (선택적으로 tail-window를 거친) |dEtot/dt|의 평균이 ``detot_threshold``
    미만이면 통과. 임계값/tail_fraction 근거는 `DETOT_THRESHOLD_DEFAULT`/
    `ENERGY_TAIL_FRACTION_DEFAULT` 모듈독스트링 참고(2026-08-06 재설계 — 이전
    1e-3 W/m^2는 `m5dev/const_table.py`가 자인한 유도 미확인 자리표시자였다).

    ``tail_fraction``이 주어지고 traj에 ``day``가 있으면 마지막 그 비율 구간만
    남기고 평균을 낸다(etot 유한차분 경로는 차분으로 한 점 줄어든 series_day를
    쓴다). ``day``가 없으면(과거 합성 테스트 등, detot_dt만 주는 경우) 조용히
    비활성화되고 하위호환대로 전체 평균을 쓴다.
    """
    day = _optional_day_series(traj)

    if _has_key(traj, "detot_dt"):
        series = _extract_series(traj, "detot_dt")
        series_day = day
    elif _has_key(traj, "asr") and _has_key(traj, "olr"):
        asr = _extract_series(traj, "asr")
        olr = _extract_series(traj, "olr")
        if len(asr) != len(olr):
            raise ValueError(f"asr/olr 길이 불일치: {len(asr)}/{len(olr)}")
        series = [a - o for a, o in zip(asr, olr)]
        series_day = day
    else:
        if day is None:
            raise KeyError(
                "etot로 dEtot/dt를 구하려면 'day' 시계열이 필요(detot_dt/asr+olr도 없음)"
            )
        etot = _extract_series(traj, "etot", "Etot")
        if len(day) < 2:
            raise ValueError("etot로부터 dEtot/dt를 구하려면 최소 2개 시점이 필요")
        series = [
            (etot[i + 1] - etot[i]) / (day[i + 1] - day[i]) for i in range(len(day) - 1)
        ]
        series_day = day[1:]  # 유한차분으로 한 점 줄어든 만큼 day도 같이 시프트

    series = _select_tail(series_day, series, tail_fraction)

    mean_drift = _mean([abs(x) for x in series])
    passed = mean_drift < detot_threshold
    window_note = (
        f"tail_fraction={tail_fraction}(n={len(series)})"
        if series_day is not None and tail_fraction is not None
        else "전체평균(day 없음 또는 tail_fraction=None)"
    )
    return GateVerdict(
        name="energy_balance",
        passed=passed,
        value=mean_drift,
        threshold=detot_threshold,
        detail=f"mean|dEtot/dt|={mean_drift:.6g} (임계 {detot_threshold}, {window_note}) -> "
        f"{'PASS' if passed else 'FAIL'}",
    )
