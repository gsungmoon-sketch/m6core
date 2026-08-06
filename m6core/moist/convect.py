"""moist/convect.py — 간이 Betts-Miller(SBM) 대류조정, SI 재유도.

계획서(모듈 아키텍처): "moist/convect.py — spectral_convect.py의 SBM 로직 승계,
단위만 SI화(재사용)". 오케스트레이터 지시(작업 참조): "SBM 대류 로직(단위만
SI화해서 재사용 대상)".

`m5dev/sphere/spectral_convect.py::sbm_convect`/`_moist_adiabat_Tref`의 알고리즘
구조(2구간 유사단열 파슬리프트 -> 가상온도 부력 CAPE 트리거 -> 목표프로파일로
이완 -> 엔탈피 정확폐합 오프셋)를 **그대로 승계**한다 — 이 로직은 조사 결과
(m6core/PROGRESS.md Stage3 트레이서수송 조사와 동일 조사에서 확인) "물리적으로
자기완결적이라 RGAS=1 무차원 프레임에 구조적으로 묶여있지 않다"는 판정을 받은
부분이라 알고리즘 재도출이 아니라 **단위만 SI로 치환**하는 포팅이다.

바뀐 것:
  - `RGAS/CP/LV` -> `core.units.R_D/CP_D/LV`(SI), `qsat(T)` -> `moist.thermo.qsat(T,p)`
    (p 의존, MOIST-1 수정판 물/얼음 분기 포함 — 원본은 p 의존 없는 단순 근사였다).
  - `TAU_C`(무차원 0.262, "~2시간")를 실초 `TAU_C_S=7200s`(정확히 2시간)로 재정의
    — STAGE0_BASELINE.md '대류' 행이 이미 LIT/CANDIDATE로 등재해둔 항목과 동일
    문헌근거(Betts & Miller 1986 계열 관행 이완시간)를 승계, 이번 Stage 3D 결합
    스모크에서도 ADOPTED 승격은 보류(3D 장기 검증 전이므로 CANDIDATE 유지).
  - `_geopotential()`은 별도로 재구현하지 않고 `dycore/si_solver.py::SIDycore.
    geopotential(Tg, ps)`(이미 존재·검증된 SB 연직구조 기하퍼텐셜)를 호출부가
    넘겨주는 방식으로 대체 — 같은 물리량을 두 곳에서 다르게 계산하는 위험을
    없앤다(트레이서수송의 Cdot과 달리 이 값은 이미 public 메서드로 노출돼 있어
    중복 재구현이 불필요).
  - `qsat`의 온도미분(Newton solve용)은 원본처럼 상수 `CC`(무차원 C-C 계수)를
    쓰지 않고 Clausius-Clapeyron 근사 `dqsat/dT ~= qsat*L_eff/(R_V*T^2)`를 그
    자리에서 유도(단, 이건 Newton 반복의 수렴만 좌우하고 해(f=0의 근)의 정의에는
    영향 없음 — 반복이 수렴하기만 하면 어떤 근사 도함수를 써도 같은 근에 도달).
"""
from __future__ import annotations

from dataclasses import dataclass

import torch

from ..core import units as _units
from ..core.tags import ConstSource, const, verify_all_tagged
from . import thermo as _thermo

__all__ = [
    "ConvectResult",
    "moist_adiabat_reference",
    "sbm_convect",
]


@const(
    source=ConstSource.LIT,
    ref=(
        "Betts & Miller (1986)/spectral_convect.py 관행 대류이완 시간척도(~2시간). "
        "STAGE0_BASELINE.md '대류' 행 TAU_C=0.262(무차원, ~2시간)와 동일 문헌근거의 "
        "SI 재표현 — 3D 결합 장기검증 전이므로 CANDIDATE 유지(ADOPTED 아님)"
    ),
)
def TAU_C_S():
    return 7200.0  # s, 정확히 2시간


@const(
    source=ConstSource.FREE,
    ref="대류 목표 상대습도(구름층 기준) — spectral_convect.py RH_SBM과 동일 관행값, ③자유변수",
)
def RH_SBM():
    return 0.70


@const(
    source=ConstSource.FREE,
    ref=(
        "구름기저(하위구름층, 파슬 출발층) sigma 하한 — spectral_convect.py SIG_CB와 "
        "동일. sigma>=이 값인 층을 하위구름층(파슬 출발 평균)으로 취급. ③자유변수"
    ),
)
def SIG_CB():
    return 0.90


@const(
    source=ConstSource.FREE,
    ref=(
        "CAPE 발동 임계값(J/kg 스케일 부력적분) — spectral_convect.py CAPE_MIN과 "
        "동일 관행값·근거(부호만으로 발동시키면 미세오발동이 잦아 크기임계 도입). "
        "③자유변수, EKI 대상"
    ),
)
def CAPE_MIN():
    return 5.0e-4  # 원본과 동일 수치(무차원 스케일이었으나, 이 재설계에서는 아래
    # sbm_convect()가 posA를 (Tref-Tg)*dm[Pa] 적분으로 계산해 SI 스케일이 원본과
    # 다르다 — 이 상수는 SI 재도출 없이 원본 수치를 그대로 이식했으므로 CANDIDATE
    # 성격이 더 강하다는 것을 명시(3D 스모크에서 실측 후 재조정 필요할 수 있음).


def moist_adiabat_reference(
    Tg: torch.Tensor, qg: torch.Tensor, Phi: torch.Tensor, p_mid: torch.Tensor, sigh: torch.Tensor
) -> "tuple[torch.Tensor, torch.Tensor]":
    """2구간 유사단열 파슬리프트 참조프로파일(Tref, q_par) — SI.

    `spectral_convect.py::_moist_adiabat_Tref`와 동일 알고리즘(모듈독스트링).
    Tg,qg,Phi,p_mid: (L,J,I). sigh: (L+1,).
    """
    L = Tg.shape[0]
    sigc = 0.5 * (sigh[1:] + sigh[:-1])
    cb = sigc >= SIG_CB
    if not bool(cb.any()):
        cb = cb.clone()
        cb[-1] = True
    ds = (sigh[1:] - sigh[:-1]).view(L, 1, 1)
    wsub = torch.where(cb.view(L, 1, 1), ds, torch.zeros_like(ds))
    wsum = wsub.sum(0).clamp(min=1e-12)
    s_b = ((_units.CP_D * Tg + Phi) * wsub).sum(0) / wsum
    q_b = (qg * wsub).sum(0) / wsum
    h_b = s_b + _units.LV * q_b

    Tp_dry = (s_b.unsqueeze(0) - Phi) / _units.CP_D
    qsat_dry = _thermo.qsat(Tp_dry, p_mid).qsat
    sat = qsat_dry <= q_b.unsqueeze(0)

    rhs = h_b.unsqueeze(0) - Phi
    Tr = Tp_dry.clone()
    r_v = 461.52  # moist/thermo.py R_V와 동일 문헌값(수증기 비기체상수) — 여기선
    # Newton 도함수 근사에만 쓰이므로(해의 정의와 무관) 모듈 재수입 없이 국소 사용.
    for _ in range(6):
        ps = _thermo.qsat(Tr, p_mid)
        qs = ps.qsat
        f = _units.CP_D * Tr + _units.LV * qs - rhs
        dq = qs * (_units.LV / r_v) / Tr.clamp(min=150.0) ** 2  # dqsat/dT 근사(C-C)
        fp = _units.CP_D + _units.LV * dq
        Tr = Tr - f / fp.clamp(min=1.0)
    Tref = torch.where(sat, Tr, Tp_dry)
    q_par = torch.where(sat, _thermo.qsat(Tref, p_mid).qsat, q_b.unsqueeze(0).expand_as(Tref))
    return Tref, q_par


@dataclass(frozen=True)
class ConvectResult:
    T: torch.Tensor  # (L,J,I) K, 갱신된 온도
    qv: torch.Tensor  # (L,J,I) kg/kg, 갱신된 비습
    precip: torch.Tensor  # (J,I) kg/m^2/s, 대류강수(질량제거율)
    active: torch.Tensor  # (J,I) bool, 이번 스텝 대류 발동 컬럼


def sbm_convect(
    Tg: torch.Tensor,
    qg: torch.Tensor,
    ps: torch.Tensor,
    Phi: torch.Tensor,
    sigh: torch.Tensor,
    dt: float,
    *,
    tau: float = None,
    rh: float = None,
) -> ConvectResult:
    """간이 Betts-Miller 대류조정 한 스텝. `spectral_convect.py::sbm_convect` 승계(모듈독스트링)."""
    L = Tg.shape[0]
    tau_s = TAU_C_S if tau is None else tau
    rh_target = RH_SBM if rh is None else rh
    ds = (sigh[1:] - sigh[:-1]).view(L, 1, 1)
    dm = ds * ps.unsqueeze(0)  # (L,J,I) Pa, 층질량(압력단위)
    p_mid = 0.5 * (sigh[1:] + sigh[:-1]).view(L, 1, 1) * ps.unsqueeze(0)
    r = dt / tau_s

    Tref, q_par = moist_adiabat_reference(Tg, qg, Phi, p_mid, sigh)
    qref = (rh_target * _thermo.qsat(Tref, p_mid).qsat).clamp(min=0.0)

    Tv_ref = Tref * (1.0 + 0.608 * q_par)
    Tv_env = Tg * (1.0 + 0.608 * qg)
    buoy = Tv_ref > Tv_env
    cloud = torch.cumsum(buoy.to(torch.int32), dim=0) > 0
    bm = cloud.to(Tg.dtype)
    dmb = dm * bm
    Mb = dmb.sum(0)

    posA = ((Tref - Tg).clamp(min=0.0) * dm).sum(0)
    dq = (qref - qg) * r * bm
    active = posA > CAPE_MIN  # 옵션C: 온도트리거는 posA(CAPE)만 — Isca 1차트리거와 동형, P_col 무관

    # ---- 옵션C: Isca `level_of_zero_precip` 동형 층별 재탐색(벡터화) ----
    # PROGRESS.md §"SBM `P_col>0` 게이트 재설계" §4 옵션C / Isca qe_moist_convection.F90의
    # deep/shallow 2차분기와 동형: 순가습(qref>qv)이 지배적인 최상층 구간은 습도완화에서
    # 제외(dq=0, 온도는 여전히 완화)하고, 그 아래(지표 방향)만 dq를 적용해 강수를 산출한다.
    # s_l = -dq_l*dm_l/g : 층별 "건조화(=강수)" 기여, 기존 P_col과 동일 부호규약
    #   (P_col_old = sum_l s_l 은 옵션C에서도 진단상 재현 가능하나 트리거/폐합엔 쓰지 않음).
    s = -dq * dm / _units.G  # (L,J,I) kg/m^2, 층별 기여(상층 index 0 -> 지표 index L-1)
    S = torch.cumsum(s, dim=0)  # 최상층부터 지표 방향 누적합
    # bm(구름) 밖 층은 s=0(dq가 이미 bm로 마스킹됨)이라 누적값이 0으로 트리거될 수 있음 —
    # 크로싱 탐색은 반드시 구름층(bm=1) 내부로만 제한(가짜 0 크로싱 방지).
    nonneg_in_cloud = (S >= 0.0) & cloud
    any_nonneg = nonneg_in_cloud.any(dim=0)  # (J,I)
    first_idx = torch.argmax(nonneg_in_cloud.to(torch.int64), dim=0)  # 못 찾으면 0(아래서 L로 보정)
    k_top = torch.where(any_nonneg, first_idx, torch.full_like(first_idx, L))  # (J,I)
    layer_idx = torch.arange(L, device=Tg.device).view(L, 1, 1)
    keep_dq_mask = layer_idx >= k_top.unsqueeze(0)  # (L,J,I) True=k_top 아래(지표 방향, dq 적용)

    dq_kept = torch.where(keep_dq_mask, dq, torch.zeros_like(dq))
    # ---- 물보존 재정규화 (문제B 주범 수정, PROGRESS.md 2026-08-06) ----
    # 이전 구현은 keep영역 합이 순가습(Σs<0)인 컬럼에서 precip만 0으로 클램프하고
    # dq_kept 가습은 그대로 적용해 수증기를 무에서 주입했다(전구 +5.27e-6 kg/m^2/s,
    # LV환산 +13.19 W/m^2 — 문제B 격차의 주범). 대류는 컬럼 내 물 재분배와 강수
    # 제거만 할 수 있으므로, 가습층(dq>0)의 총량이 건조화층(dq<0)의 총량(=응결수
    # 공급원)을 초과하는 컬럼은 가습을 β=P_dry/P_moist(<1)로 축소해 컬럼 물적분을
    # 정확히 0으로 만든다 — 무강수 얕은대류(Frierson 2007 shallow convection 동형,
    # Isca qe_moist_convection의 shallow 분기와 같은 역할). 순건조 컬럼은 β=1로
    # 기존 경로와 동일(회귀 항등식 유지: deep 사례 precip = Σs_keep 그대로).
    # 결과: 전 컬럼에서 Σdq_kept·dm/G + precip_col = 0 (물폐합 항등식, FP 반올림
    # 이내)이고, 엔탈피폐합(dT_off)이 그 precip을 타깃하므로 에너지도 폐합된다.
    # active 트리거(posA)와 온도완화 경로는 일절 건드리지 않는다(옵션C 검증자산
    # active_frac 35-55% 보존).
    s_kept = torch.where(keep_dq_mask, s, torch.zeros_like(s))
    P_dry = s_kept.clamp(min=0.0).sum(0)  # (J,I) kg/m^2, 건조화(강수 공급원) 총량 >=0
    P_moist = (-s_kept).clamp(min=0.0).sum(0)  # (J,I) kg/m^2, 가습 총량 >=0
    beta = torch.where(
        P_moist > P_dry,
        P_dry / P_moist.clamp(min=torch.finfo(P_moist.dtype).tiny),
        torch.ones_like(P_dry),
    )
    dq_kept = torch.where(dq_kept > 0.0, dq_kept * beta.unsqueeze(0), dq_kept)
    # precip_col = Σs_keep(재정규화 후) = P_dry - β·P_moist: 순가습 컬럼은 정확히 0
    # (β 정의에 의해), 순건조 컬럼은 기존 keep영역 재적분과 동일. clamp는 FP 반올림
    # 잔재(~1e-16 상대)만 자르는 안전핀으로 강등 — 더 이상 물리량을 버리지 않는다.
    precip_col = (P_dry - beta * P_moist).clamp(min=0.0)

    dT_raw = (Tref - Tg) * r * bm  # 온도는 posA 트리거만으로 전체 구름층 완화(습도게이트 무관)
    H_raw = (_units.CP_D * dT_raw * dm / _units.G).sum(0)  # J/m^2 (per step)
    P_col_energy_equiv = _units.LV * precip_col  # 재정의된 precip으로 엔탈피폐합 재계산
    dT_off = (P_col_energy_equiv - H_raw) / (_units.CP_D * (Mb / _units.G).clamp(min=1e-30))
    dT = dT_raw + dT_off.unsqueeze(0) * bm

    mask = active.unsqueeze(0)
    dT = torch.where(mask, dT, torch.zeros_like(dT))
    dq_kept = torch.where(mask, dq_kept, torch.zeros_like(dq_kept))

    T_new = Tg + dT
    qv_new = (qg + dq_kept).clamp(min=0.0)
    precip = torch.where(active, precip_col / dt, torch.zeros_like(precip_col))  # kg/m^2/s, 항상 >=0

    return ConvectResult(T=T_new, qv=qv_new, precip=precip, active=active)


verify_all_tagged(__name__, globals())
