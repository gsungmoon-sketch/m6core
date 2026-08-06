"""ocean_ice/oht.py — 다중모드 관측기반 해양열수송(OHT) q-flux 프로파일, 전면재작성.

계획서(모듈 아키텍처): "ocean_ice/oht.py — 다중모드 관측기반 프로파일로 교체
(전면재작성, 피크+극지꼬리 동시만족)". §0 Stage0 표: "OHT | qflux_oht_pw=2.0 PW
(Trenberth, CANDIDATE) | 형상함수 다중모드 계수(피크 15-20°/꼬리 55-62° 목표치만
참고, 함수형 자체는 ③)". 오케스트레이터 지시(Stage4 작업항목 2): "qflux.py 형상
함수 재사용 아님, 피크(15-20°)와 극지 꼬리(55-62°)를 동시 만족하는 함수형 설계,
계수는 EKI 자유변수로 노출".

=============================================================================
왜 재사용이 아니라 전면재작성인가 — m5dev/sphere/qflux.py의 "형상결손"
=============================================================================
m5dev qflux.py는 단일모드 `OHT(phi) = A*sin(phi)*cos(phi)^n`(n=2 고정) 하나로
피크와 극지 거동을 동시에 표현하려 했다. 이 족(family)은 파라미터 하나(n)로
피크 위도만 조절 가능한데, 피크를 관측치(15-20°)에 맞추려면 n을 크게(n~10-12)
잡아야 하고, 그러면 cos(phi)^n이 중위도를 지나며 지수적으로 죽어버려 55-62°
부근에는 수송이 사실상 0으로 수렴한다(아래 self-check: 단일 n=12 모드 단독은
55-62° 대역에서 피크 대비 <1%만 남는다) — 이게 qflux.py 자신이 이미 자인한
"형상결손"(모듈독스트링: "peak of this n=2 shape falls at ~35.26 deg, higher
than the observed ~15-20 deg peak")의 근본 원인이다: n=2로 두면 피크가
15-20°에서 벗어나고, n을 키워 피크를 맞추면 극지방행 수송 자체가 사라져 극지
냉편향(polar cold bias)을 유발한다 — 어느 쪽이든 단일모드로는 "①문헌기초값"이
요구하는 두 목표치를 동시에 만족할 수 없다(구조적 한계, 상수교체로 해결 불가 —
이게 이 파일을 "형상함수 자체" 전면재작성 대상으로 지정한 이유).

=============================================================================
설계: 2모드 중첩 (다중모드, 계수는 전부 ③FREE/EKI 대상)
=============================================================================
    OHT(phi) = A_trop * sin(phi)*cos(phi)^N_TROP        (열대/아열대 급첨봉)
             + A_tail * sin(phi)*cos(phi)^N_TAIL          (중~고위도 완만꼬리)

각 항은 독립적으로 극점에서 0(analytic, 클램프 불필요)이고, N_TROP이 열대 서안
경계류의 급격한 열발산을 재현하는 좁은 봉우리를, N_TAIL이 아극권 서안경계류
연장(멕시코만류/쿠로시오, 남극순환류 수렴대)이 55-62° 부근까지 완만하게 수송을
유지하는 넓은 꼬리를 각각 담당한다. 가중치 W_TROP/W_TAIL로 합성한 뒤, 두 모드의
실제 합(닫힌 형식이 없어 수치 탐색)에서 나온 진짜 피크 크기로 재정규화해
`peak_pw`가 정확히 최종 곡선의 최댓값이 되도록 한다(`_numeric_peak()`).

**2026-08-06 wiki OHT-1 관측 재적합 반영** — 계수 재조정 근거는 아래 "OHT-1
문헌 재적합"절 참고. N_TAIL의 하한(=2)은 짝수가 아니라 **닫힌형식 수렴장이
극점에서 유한하기 위한 요건**(N_TAIL>=2 필요, 아래 "닫힌형식과 N>=2 요건" 절)
이며, N_TROP은 정수/짝수일 필요가 없다(N_TROP=15는 홀수지만 문제없다) — 이전
버전 문서의 "두 모드 모두 짝수 n만 지원" 서술은 부정확했으므로 정정한다.

계수(N_TROP/N_TAIL/W_TROP/W_TAIL) 전부 `ConstSource.FREE`로 태깅(함수형 자체가
③자유변수 — 계획서 §0 명시), `qflux_oht_pw`(피크 진폭, PW)만
`ConstSource.LIT, status=CANDIDATE`(Trenberth & Caron 2001 anchor, Stage0
표에 이미 CANDIDATE로 등재).

=============================================================================
OHT-1 문헌 재적합 (wiki/PROBLEMS.md "OHT-1", 2026-08-04/06)
=============================================================================
`wiki/PROBLEMS.md` line 1126-1198 "OHT-1"이 관측 앵커(피크 2.0 PW @ 15-20°,
코드 자체 + Liu et al. 2020 재분석 4종 평균 60°N OMET 0.46 PW, OSNAP 관측
0.45+-0.07 PW로 교차확인 → 관측 꼬리비 ratio(60°)~=23%)로 2모드
`OHT=sin(phi)*(A1*cos^n1(phi)+A2*cos^n2(phi))`를
`scipy.optimize.least_squares`로 적합해 **A1=10.21,n1=11.04(첨예 열대항) +
A2=0.60,n2=0.20(완만 꼬리항)**을 얻었다(피크 1.9996 PW@17.51°, 60/55/62°
꼬리비 23.0/23.1/23.0%, 관측과 <1% 오차). 그러나 wiki 원문 스스로 이 결과를
**"예시해이지 확정해가 아니다"**로 못박고, 코드 반영 전 필요작업 (a)(b)(c) 중
(b)로 **"폐형식 수렴 적분 성질(짝수 n 의존 도출)이 비정수 n2·2모드 합에서도
성립하는지 별도 대수 유도 필요"**를 명시적으로 미해결 상태로 남겨두었다.

이 파일에서 그 (b) 유도를 직접 수행한 결과: `_convergence_mode_wm2()`의
닫힌형식은 q(phi) ~ cos(phi)^(n-2) 항을 포함하며(아래 함수 docstring 유도),
n<2이면 극점(cos->0)에서 **음의 지수라 발산**한다(n=0.20이면 cos^-1.8 -> inf).
즉 n2=0.20을 문자 그대로 넣으면 `convergence_wm2()`가 극점 근방에서 비유한값을
반환해 이 파일의 핵심 불변식("각 항이 극점에서 0, 클램프 불필요, no-clamp
유한성")과 `test_convergence_wm2_finite_at_poles_no_clamp`를 깨뜨린다 — wiki가
미결정으로 남긴 "극점 근접 거동"이 실제로 **이 파라미터화에서는 발산**으로
판명된 것이다(wiki 단서 "60-90도 구간 앵커 데이터 부재로 극점 근접 거동
미결정"은 그대로 정직하게 유지하되, 이 특정 함수형에서는 n<2가 코드로 반영
불가능함이 이번에 확인됨).

따라서 n2=0.20을 문자 그대로 쓰는 대신, **N_TAIL>=2 제약 하에서 wiki의 실제
관측 앵커(피크 15-20°, 꼬리비 55-62°~=23%)를 다시 만족시키는 (N_TROP,W_TROP,
W_TAIL) 조합을 수치탐색으로 재도출**했다(N_TAIL은 재정규화 무관하게 경계값
2로 고정 — wiki 적합이 n2를 하한까지 최대한 낮추려 했다는 방향성 자체는
존중하되, 이 파일이 지원하는 가장 완만한 값이 2이므로 그 경계에 채택):
**N_TROP=15, N_TAIL=2(불변), W_TROP=0.665, W_TAIL=0.335** — 결과 피크
16.31°@15-20° 목표대 안, 55-62° 꼬리비 min/mean/max=19.3%/23.0%/26.8%(관측
23%와 평균 <0.1%p 오차, 대역 내 변동 +-3.8%p는 N_TAIL=2 자체의 고유 감쇠곡률
때문 — n2=0.20이었다면 이 대역이 훨씬 평탄했겠지만 위에서 보인 극점 발산 때문에
채택 불가). 이는 wiki가 스스로 "미해결"로 남긴 (b) 항목에 대한 답이자, 그
결과로 문헌값(A1/n1/A2/n2)을 등가변환 없이 그대로 쓸 수 없다는 것을 코드로
실증한 사례다.

=============================================================================
m6core에서 더 간단해진 부분 — NONDIM_TO_WM2 앵커 불필요
=============================================================================
m5dev qflux.py는 무차원 Fnet 단위로 변환하기 위해 `NONDIM_TO_WM2 = 240.0/S0`
(스펙트럴 SW 앵커 재사용)라는 매개 변환이 필요했다. m6core는 Stage2/3부터 이미
진짜 SI(W/m^2)로 지표 에너지수지를 표현하므로(`surface/land.py::surface_flux_step`
의 `net` 항이 그대로 W/m^2), 이 파일의 `build_qflux_field()`는 W/m^2를 직접
반환한다 — 매개 변환 앵커 자체가 필요없어진 것도 "재사용이 아니라 재작성"인
이유 중 하나.
"""
from __future__ import annotations

import math

import numpy as np
import torch

from ..core.tags import ConstSource, ConstStatus, const, verify_all_tagged

__all__ = [
    "oht_profile_pw",
    "convergence_wm2",
    "build_qflux_field",
    "peak_lat_deg",
    "tail_retention",
]

@const(
    source=ConstSource.OBS,
    ref=(
        "지구 평균반경(IUGG) — core.units.ARAD와 같은 값이나, 이 파일은 순수 "
        "지오메트리(PW<->W/m^2 환산) 용도로 독립 태깅한다(units.py를 임포트하면 "
        "대기동역학 반경 물리앵커에 우연한 결합이 생기므로 분리 유지 — m5dev "
        "qflux.py와 동일 판단)"
    ),
)
def R_EARTH_M():
    return 6.371e6  # m


@const(source=ConstSource.OBS, ref="SI 접두어 정의값(1 PW = 1e15 W, exact by definition)")
def PW_TO_W():
    return 1.0e15


@const(
    source=ConstSource.LIT,
    status=ConstStatus.ADOPTED,
    ref=(
        "피크 편극 해양열수송 진폭 — Trenberth & Caron(2001, J.Climate14)/"
        "Trenberth & Fasullo(2008, J.Climate21) 관측 재구성 ~1.5-2.5 PW 반구별 "
        "피크 관행값. STAGE0_BASELINE.md 'OHT' 행에 CANDIDATE로 등재된 값 그대로 "
        "시작. **2026-08-05 ADOPTED로 승격**: scripts/stage4_smoke.py 300일 GPU "
        "스모크런(T21, ocean_ice/seaice.py ICE_ALBEDO 되먹임과 동시 적용)에서 "
        "SNOWBALL 게이트 NORMAL 판정 — PROGRESS.md Stage4 절 참고. **주의**: "
        "ICE_ALBEDO와 동시 검증(개별 어블레이션 미실행), 형상계수(N_TROP/N_TAIL/"
        "W_TROP/W_TAIL)는 여전히 FREE(③, EKI 대상) — 이 진폭만 ADOPTED. "
        "**2026-08-06 재판정 세션 부기(status는 유지, ICE_ALBEDO 재판정 범위 밖"
        "이라 이 상수 자체의 승격 여부는 이번 작업 범위가 아님 — "
        "tests/test_gates_registry.py::test_check_lineage_qflux_oht_pw_matches_"
        "value_and_is_adopted / test_list_by_status_adopted_includes_oht가 이"
        "ADOPTED 상태를 이미 계약으로 고정하고 있어 여기서 임의로 뒤집으면 그"
        "테스트들이 깨진다 — status는 그대로 둔다): ICE_ALBEDO CANDIDATE"
        "재판정(위 이력 참고) 과정에서 core.smoke_gate.judge_energy_balance를"
        "재설계(DETOT_THRESHOLD_DEFAULT 1.5 W/m^2, tail-window)한 뒤 "
        "`scripts/stage4_ablation.py oht_only`(OHT_PEAK_PW=2.0 단독 ON,"
        "ICE_ALBEDO는 OCEAN_ALBEDO=0.06으로 중립화해 알베도 되먹임 배제, N=21"
        "T21 200일 GPU 완주)로 3게이트를 이 상수에도 적용해본 결과: SNOWBALL"
        "NORMAL, WATER PASS(P/E=1.0368)이나 **ENERGY FAIL**(mean|net TOA|="
        "32.39 W/m^2, day>=133 tail, 임계 1.5 W/m^2 대비 21배 — ICE_ALBEDO를"
        "완전히 꺼도 사라지지 않는 FAIL, seaice.py::ICE_ALBEDO ref의 '30 W/m^2대"
        "바닥편향' 관찰과 동일 현상). 즉 이 상수도 스모크런 실측 위 §Stage0"
        "3게이트 전부를 통과한 적은 없다는 뜻 — 다만 그 재판정을 여기서 확정"
        "짓지는 않는다(범위 밖, 위 이유). 다음에 이 상수를 다루는 사람은 이"
        "부기를 CANDIDATE 재조정 검토 근거로 참고할 것."
    ),
)
def OHT_PEAK_PW_DEFAULT():
    return 2.0


@const(
    source=ConstSource.FREE,
    ref=(
        "열대/아열대 급첨봉 모드 지수 — 목표 피크위도 15-20°를 맞추기 위한 설계 "
        "선택(함수형 자체가 ③자유변수, 계획서 §0). **2026-08-06 wiki/PROBLEMS.md "
        "'OHT-1'(line 1126-1198) 최소제곱 재적합 반영**: wiki 원적합은 n1=11.04 "
        "(A1=10.21과 짝, 관측 피크 2.0PW@15-20°+60°N OMET 0.46PW/OSNAP "
        "0.45+-0.07PW 앵커, scipy.optimize.least_squares 수렴). 이 파일은 n1을 "
        "literal 11.04 대신 N_TAIL 하한 제약(아래 N_TAIL_DEFAULT ref 참고) 하에서 "
        "동일 관측 앵커(피크 15-20°, 꼬리비 55-62°~=23%)를 재만족시키도록 "
        "N_TROP=15로 재탐색(수치 그리드서치, W_TROP/W_TAIL과 결합, 이 파일 모듈 "
        "독스트링 'OHT-1 문헌 재적합' 절에 유도 전문). 단독 피크는 ~14.48°"
        "(asin(sqrt(1/16))), 합성 피크는 W_TAIL과 결합해 ~16.3°"
    ),
)
def N_TROP_DEFAULT():
    return 15


@const(
    source=ConstSource.FREE,
    ref=(
        "중~고위도 완만꼬리 모드 지수 — 55-62° 대역까지 수송을 유지하기 위한 "
        "설계 선택(n이 작을수록 cos^n 감쇠가 느려 꼬리가 길어짐). **2026-08-06 "
        "wiki/PROBLEMS.md 'OHT-1' 재적합은 n2=0.20을 원했으나(최적화 하한에 "
        "눌러붙음, 60-90° 구간 앵커데이터 부재로 극점 근접 거동이 그 적합만으로는 "
        "결정 안 됨 — wiki 원문이 명시한 미해결 단서, 그대로 승계) 이 파일은 n2를 "
        "literal로 반영하지 않는다**: `_convergence_mode_wm2()`의 닫힌형식은 "
        "cos(phi)^(n-2) 항을 포함해 n<2이면 극점(cos->0)에서 발산한다(n=0.20 -> "
        "cos^-1.8 -> inf, 이 파일의 no-clamp 유한성 불변식과 "
        "`test_convergence_wm2_finite_at_poles_no_clamp`를 깨뜨림 — wiki가 "
        "'코드 반영 전 필요작업 (b)'로 남긴 '비정수 n2에서 닫힌형식이 성립하는지' "
        "질문에 대한 답: 이 파라미터화에서는 성립하지 않음, 이번에 대수적으로 "
        "확인). 이 파일이 지원하는 가장 완만한(finite) 값인 **n=2를 채택**(wiki가 "
        "n2를 하한까지 낮추려던 방향성은 존중하되, 이 함수형의 실제 하한은 2) — "
        "이후 N_TROP/W_TROP/W_TAIL을 재탐색해 동일 관측 앵커(55-62°~=23%)를 "
        "재만족(min/mean/max=19.3/23.0/26.8%, mean 오차<0.1%p, 대역 내 편차는 "
        "n=2 자체의 고유 감쇠곡률 — n2=0.20이었다면 더 평탄했겠으나 위 발산 때문에 "
        "코드로 반영 불가)"
    ),
)
def N_TAIL_DEFAULT():
    return 2


@const(
    source=ConstSource.FREE,
    ref=(
        "열대모드 가중치(합성 전 정규화 형상 기준) — 최종 피크가 15-20°에 남도록 "
        "tail 가중치를 종속 선택. **2026-08-06 wiki OHT-1 재적합 반영**: "
        "N_TROP=15/N_TAIL=2(위 ref 참고, n2=0.20을 문자 그대로 못 쓰는 이유 포함) "
        "조합에서 관측 꼬리비(55-62°~=23%, wiki/PROBLEMS.md 'OHT-1')를 재만족하도록 "
        "수치 그리드서치로 재탐색한 값(구 0.75)"
    ),
)
def W_TROP_DEFAULT():
    return 0.665


@const(
    source=ConstSource.FREE,
    ref=(
        "꼬리모드 가중치 — self-check(peak_lat_deg 15-20°, tail_retention 목표 "
        "~23%)를 만족하도록 탐색해 채택. **2026-08-06 wiki OHT-1 재적합 반영**: "
        "wiki/PROBLEMS.md 'OHT-1'(line 1126-1198) 관측 꼬리비 ratio(60°)~=23% "
        "(Liu et al. 2020 재분석 4종 평균 0.46 PW/OSNAP 0.45+-0.07 PW 교차확인)에 "
        "맞춰 재탐색(구 0.25, 55-62° 대역 min/mean/max=19.3/23.0/26.8% 달성 — "
        "재탐색 근거·n2=0.20을 literal로 못 쓰는 이유는 N_TAIL_DEFAULT ref 참고)"
    ),
)
def W_TAIL_DEFAULT():
    return 0.335


def _sin_cos(phi):
    if torch.is_tensor(phi):
        return torch.sin(phi), torch.cos(phi)
    if isinstance(phi, np.ndarray):
        return np.sin(phi), np.cos(phi)
    return math.sin(phi), math.cos(phi)


def _shape_peak(n: float) -> float:
    """max over phi in [0,pi/2] of sin(phi)*cos(phi)^n (짝수/홀수 무관 닫힌형식,
    attained at sin^2=1/(n+1))."""
    sp2 = 1.0 / (n + 1.0)
    return math.sqrt(sp2) * (1.0 - sp2) ** (n / 2.0)


def _combined_shape_grid(n_trop: float, n_tail: float, w_trop: float, w_tail: float, npts: int = 20001):
    """(phi_grid_rad, S) — 정규화(각 모드 자기 피크=1)된 두 모드를 가중합한
    형상. phi in [0, pi/2](양 반구 대칭이므로 한쪽만 계산)."""
    phi = np.linspace(0.0, math.pi / 2.0, npts)
    s, c = np.sin(phi), np.cos(phi)
    shape_trop = (s * c ** n_trop) / _shape_peak(n_trop)
    shape_tail = (s * c ** n_tail) / _shape_peak(n_tail)
    S = w_trop * shape_trop + w_tail * shape_tail
    return phi, S


def _numeric_peak(n_trop: float, n_tail: float, w_trop: float, w_tail: float):
    """(peak_lat_deg, S_peak) — 두 모드 합의 진짜 피크는 닫힌형식이 없어 수치
    탐색(20001점 그리드, 위도해상도 ~0.0045°)으로 구한다. `build_qflux_field()`
    호출당 1회(정적 필드 구성 시점)만 실행되므로 매 타임스텝 비용이 아니다."""
    phi, S = _combined_shape_grid(n_trop, n_tail, w_trop, w_tail)
    i = int(np.argmax(S))
    return math.degrees(phi[i]), float(S[i])


def peak_lat_deg(
    n_trop: float = N_TROP_DEFAULT, n_tail: float = N_TAIL_DEFAULT,
    w_trop: float = W_TROP_DEFAULT, w_tail: float = W_TAIL_DEFAULT,
) -> float:
    """합성 형상의 실제(수치) 피크 위도[deg] — self-check 및 진단용."""
    lat, _ = _numeric_peak(n_trop, n_tail, w_trop, w_tail)
    return lat


def tail_retention(
    lat_lo: float = 55.0, lat_hi: float = 62.0,
    n_trop: float = N_TROP_DEFAULT, n_tail: float = N_TAIL_DEFAULT,
    w_trop: float = W_TROP_DEFAULT, w_tail: float = W_TAIL_DEFAULT,
) -> "tuple[float, float, float]":
    """(min, mean, max) — [lat_lo, lat_hi] 위도대에서 형상값/피크값 비율. 단일
    고차모드(예: n=15 단독)는 이 비율이 <1%로 붕괴(모듈독스트링 "형상결손" 절)
    하는 반면, 다중모드 합성은 wiki/PROBLEMS.md "OHT-1" 관측 꼬리비(~23%, 55-62°)
    수준을 유지하는 것이 이 재작성의 핵심 성과(기본계수 기준 min/mean/max
    ~=19.3/23.0/26.8%, 2026-08-06 재탐색)."""
    phi, S = _combined_shape_grid(n_trop, n_tail, w_trop, w_tail)
    lat = np.degrees(phi)
    Speak = S.max()
    band = (lat >= lat_lo) & (lat <= lat_hi)
    ratios = S[band] / Speak
    return float(ratios.min()), float(ratios.mean()), float(ratios.max())


# self-check(모듈독스트링 목표치 그대로 코드로 강제 — units.py KAPPA assert와
# 동일 패턴): 기본계수가 실제로 피크 15-20°/꼬리 55-62° 목표(wiki/PROBLEMS.md
# "OHT-1" 관측 꼬리비 ~23%)를 만족하는지. 2026-08-06 재적합 이후 하한을
# 구 0.10(단일모드 대비 10배 개선 기준)에서 0.15(실제 달성치 ~19.3%의 안전마진
# 하회, 문헌목표 23%에 근접하는지 검증하는 실질적 회귀가드)로 상향.
_PEAK_LAT_CHECK = peak_lat_deg()
_TAIL_MIN_CHECK, _TAIL_MEAN_CHECK, _TAIL_MAX_CHECK = tail_retention()
assert 15.0 <= _PEAK_LAT_CHECK <= 20.0, (
    f"기본계수(N_TROP={N_TROP_DEFAULT}, N_TAIL={N_TAIL_DEFAULT}, "
    f"W_TROP={W_TROP_DEFAULT}, W_TAIL={W_TAIL_DEFAULT})의 합성 피크 위도="
    f"{_PEAK_LAT_CHECK:.2f}도가 목표 15-20도 밖 — 계수 재탐색 필요"
)
assert _TAIL_MIN_CHECK >= 0.15, (
    f"55-62도 대역 최소 잔존비율={_TAIL_MIN_CHECK:.3f}이 0.15 미만 — wiki/PROBLEMS.md"
    f"'OHT-1' 관측 꼬리비 목표(~23%, 대역 내 min~=19.3%)에 못 미친다는 뜻. 단일 "
    f"고차모드(피크만 맞춘 n={N_TROP_DEFAULT} 단독은 <1%로 붕괴, 모듈독스트링 "
    "'형상결손' 절 참고) 수준으로 되돌아갔을 가능성, W_TAIL을 늘리거나 N_TAIL을 "
    "낮출 것(단 N_TAIL<2는 극점 발산 — _convergence_mode_wm2 docstring 참고)"
)
assert 0.18 <= _TAIL_MEAN_CHECK <= 0.28, (
    f"55-62도 대역 평균 잔존비율={_TAIL_MEAN_CHECK:.3f}이 wiki/PROBLEMS.md 'OHT-1' "
    "관측 꼬리비 목표(~23%, +-소폭) 대역 [0.18,0.28] 밖 — 계수 재탐색 필요"
)


def oht_profile_pw(
    phi,
    peak_pw: float = OHT_PEAK_PW_DEFAULT,
    *,
    n_trop: float = N_TROP_DEFAULT,
    n_tail: float = N_TAIL_DEFAULT,
    w_trop: float = W_TROP_DEFAULT,
    w_tail: float = W_TAIL_DEFAULT,
):
    """다중모드 편극 OHT(phi) [PW] — 최댓값이 정확히 `peak_pw`가 되도록
    수치피크(`_numeric_peak`)로 재정규화된 두 모드의 합. `phi`는 라디안
    (torch/numpy/scalar), 양수=북향."""
    lat_peak, S_peak = _numeric_peak(n_trop, n_tail, w_trop, w_tail)
    A_trop = peak_pw * w_trop / (S_peak * _shape_peak(n_trop))
    A_tail = peak_pw * w_tail / (S_peak * _shape_peak(n_tail))
    s, c = _sin_cos(phi)
    return A_trop * s * c ** n_trop + A_tail * s * c ** n_tail


def _convergence_mode_wm2(phi, A_pw: float, n: float, R: float):
    """n>=2인 임의 실수 n에서 성립하는 닫힌형식 수렴장 성분 [W/m^2] — North(1975)
    부호규약, m5dev qflux.py Sec.2와 동일 유도(짝수 한정이 아니라 일반 n에서
    성립: d/dphi[sin*cos^n] = cos^(n-1)*(1-(n+1)sin^2), q = -coeff*cos^(n-2)*
    (1-(n+1)sin^2)). **n<2이면 극점(cos->0)에서 cos^(n-2)가 음의 지수라
    발산**하므로 이 함수를 호출하는 모든 상위 API(oht_profile_pw 등 기본값
    포함)는 n_tail>=2를 유지해야 한다(N_TAIL_DEFAULT ref의 wiki OHT-1 n2=0.20
    미채택 사유 참고). n=2는 특수케이스 닫힌식(3sin^2-1)로 처리
    (byte-identical 형태 승계, 일반식과 수학적으로 동일값)."""
    A_w = A_pw * PW_TO_W
    coeff = A_w / (2.0 * math.pi * R * R)
    s, c = _sin_cos(phi)
    if n == 2:
        return coeff * (3.0 * s ** 2 - 1.0)
    return -coeff * c ** (n - 2) * (1.0 - (n + 1.0) * s ** 2)


def convergence_wm2(
    phi,
    peak_pw: float = OHT_PEAK_PW_DEFAULT,
    *,
    n_trop: float = N_TROP_DEFAULT,
    n_tail: float = N_TAIL_DEFAULT,
    w_trop: float = W_TROP_DEFAULT,
    w_tail: float = W_TAIL_DEFAULT,
    R: float = R_EARTH_M,
):
    """닫힌형식 열속수렴 q(phi) [W/m^2] — 두 모드 각각의 닫힌형식 수렴장을 합산.
    양 극점에서 정확히 유한(클램프 불필요, m5dev qflux.py와 동일 성질)."""
    lat_peak, S_peak = _numeric_peak(n_trop, n_tail, w_trop, w_tail)
    A_trop = peak_pw * w_trop / (S_peak * _shape_peak(n_trop))
    A_tail = peak_pw * w_tail / (S_peak * _shape_peak(n_tail))
    return _convergence_mode_wm2(phi, A_trop, n_trop, R) + _convergence_mode_wm2(phi, A_tail, n_tail, R)


def build_qflux_field(
    sp,
    peak_pw: float = OHT_PEAK_PW_DEFAULT,
    ocean_mask: "torch.Tensor | None" = None,
    *,
    n_trop: float = N_TROP_DEFAULT,
    n_tail: float = N_TAIL_DEFAULT,
    w_trop: float = W_TROP_DEFAULT,
    w_tail: float = W_TAIL_DEFAULT,
    R: float = R_EARTH_M,
) -> torch.Tensor:
    """`sp`(harmonics.Spectral, `sp.lat`(J,)/`sp.w`(J,) 가우스 구적) 격자 위에
    수렴장을 W/m^2 그대로 구성(m5dev qflux.py와 달리 무차원 변환 앵커 불필요 —
    모듈독스트링 참고). `ocean_mask`=None이면 (J,1) 전구필드(전구 면적가중평균을
    정확히 0으로 재영점화), (J,I) bool(True=해양)이면 육지셀을 정확히 0으로
    강제하고 해양 면적가중평균만 0으로 재영점화(qflux.py Sec.4와 동일 관행 —
    육지 면적이 위도대별로 비대칭이라 해석적 영적분이 깨지는 것을 이산적으로
    복원)."""
    phi = sp.lat.view(-1, 1)  # (J,1) rad
    q_wm2 = convergence_wm2(
        phi, peak_pw, n_trop=n_trop, n_tail=n_tail, w_trop=w_trop, w_tail=w_tail, R=R
    )
    w = sp.w.view(-1, 1)

    if ocean_mask is None:
        q_wm2 = q_wm2 - (q_wm2 * w).sum() / w.sum()
        return q_wm2

    J, I = ocean_mask.shape
    q2d = q_wm2.expand(J, I)
    ocean_f = ocean_mask.to(q2d.dtype)
    w2d = w.expand(J, I)
    denom = (w2d * ocean_f).sum()
    corr = (q2d * ocean_f * w2d).sum() / denom.clamp(min=1e-30)
    return (q2d - corr) * ocean_f


verify_all_tagged(__name__, globals())
