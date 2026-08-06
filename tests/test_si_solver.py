"""tests/test_si_solver.py — dycore/si_solver.py SI 동역학코어 검증.

`hpe_si.py`/`m5dev/sphere/spectral_gates.py`의 Phase-1/2 게이트(S-diag/S-rest/
S-conserve/S-balance)를 SI 코드로 재현한다. bit-exact는 요구하지 않되(계획서
Stage2 검증기준), 원본이 PASS로 판정한 정성적 기준(양정치성/무발산/보존오차 유계)은
그대로 유지한다. 절대 임계값은 SI 단위(초/미터/켈빈)로 다시 골랐으며 그 근거는
`si_solver.py` 모듈독스트링 §5에 기록돼 있다.

전체 150일 Held-Suarez 평형 스모크(실측: 제트 최대 +29.1 m/s @ 위도 -32.2도,
표준 30~45도 아열대 목표대 안쪽 — 계획서 SPECTRAL.md의 "T42+표준타임스케일에서
30~45도로 수렴 기대"를 T21에서 이미 확인)는 `PROGRESS.md`/오케스트레이터 보고서에
기록돼 있다 — pytest 스위트 자체는 실행시간 예산 때문에 짧은 스모크만 포함한다.
"""
from __future__ import annotations

import math

import torch

from m6core.dycore.si_solver import SIDycore, SIHeldSuarez, sigma_half

DEV = "cuda" if torch.cuda.is_available() else "cpu"


def _init_zonal_jet(d, U0=20.0, T0=250.0):
    """gradient-wind-balanced 고체회전 zonal jet (m5dev/sphere/spectral_gates.py
    ::_init_zonal_jet의 SI 재유도판 — 공식형태 자체는 ps 스케일에 무관해서 그대로
    q=ln(ps/P0)에 적용해도 동일하게 성립)."""
    sp = d.sp
    u = U0 * sp.cosphi.view(1, -1, 1) * torch.ones(d.L, sp.J, sp.I, dtype=sp.dtype, device=d.dev)
    v = torch.zeros_like(u)
    d.zeta, d.delta = sp.uv_to_vortdiv(u, v)
    d.T = torch.zeros_like(d.T)
    d.T[:, 0, 0] = T0 * math.sqrt(2.0)
    lnps_ratio = ((2 * d.omega * U0 + U0 * U0) / (2 * d.rgas * T0)) * (sp.cosphi.view(-1, 1) ** 2)
    lnps_ratio = lnps_ratio * torch.ones(sp.J, sp.I, dtype=sp.dtype, device=d.dev)
    d.q = sp.grid_to_spec(lnps_ratio)
    d.Tref = torch.full((d.L,), T0, device=d.dev, dtype=d.dtype)
    d._Bmat = None
    d._prev = None


def test_sigma_half_uniform_and_stretched():
    sh = sigma_half(10, stretch=1.0)
    assert torch.allclose(sh, torch.linspace(0.0, 1.0, 11))
    sh2 = sigma_half(10, stretch=1.6)
    assert sh2[0] == 0.0 and abs(sh2[-1].item() - 1.0) < 1e-10
    # stretch>1 -> 상층(작은 인덱스) 층이 더 얇음(계수 밀집)
    assert (sh2[1] - sh2[0]) < (sh[1] - sh[0])


def test_omega_default_is_real_earth_rotation():
    d = SIDycore(N=12, L=6, dev="cpu")
    from m6core.core import units as _units

    assert d.omega == _units.OMEGA
    assert d.omega < 1.0  # SI 재유도 확인: 무차원 Omega=0.5~2.0 스윕값이 아니다


def test_s_diag_positive_definite():
    """gate_diag/S-diag: SB 연직구조행렬 B가 양정치(c_n^2>0)여야 A-stable 반암시적
    솔브가 성립 — hpe_si.py 헤더 주석의 핵심 불변량을 SI로 재현."""
    d = SIDycore(N=21, L=20, stretch=1.6, dev="cpu")
    d.set_rest(T0=250.0)
    d._build_si()
    cn2 = d.cn2
    assert (cn2 > 0).all(), f"음수/영 모드 발견: {cn2[cn2 <= 0]}"
    Bs = torch.diag(d.dsig) @ d._Bmat
    asym = (Bs - Bs.T).norm().item()
    assert asym < 1e-9, f"질량가중 B 비대칭 {asym:.2e} (에너지 비보존 신호)"
    # 외부모드 등가파속 c_eq는 물리적으로 합당한 대기 중력파 속도(~200~350 m/s)여야 함
    c_eq = math.sqrt(d.c_eq2())
    assert 150.0 < c_eq < 400.0, f"외부모드 파속 {c_eq:.1f} m/s이 물리적 범위 밖"


def test_s_rest_stays_at_rest():
    """gate0/S-rest: 등온 정지상태는 정지상태를 유지해야 함(무발산, 질량보존)."""
    d = SIDycore(N=21, L=10, stretch=1.6, dev=DEV)
    d.set_rest(T0=250.0)
    d._build_si()
    m0 = d.total_mass()
    vmax = 0.0
    dt = 1800.0
    for _ in range(200):
        d.step(dt=dt)
        vmax = max(vmax, d.max_speed())
        assert torch.isfinite(d.q).all(), "정지상태에서 발산 발생"
    mass_drift = abs(d.total_mass() - m0) / abs(m0)
    assert vmax < 1e-6, f"정지상태 최대풍속 {vmax:.2e} m/s (기대: 기계정밀도 근접)"
    assert mass_drift < 1e-8, f"질량 드리프트 {mass_drift:.2e}"


def test_s_conserve_balanced_jet_mass_energy_am():
    """S-conserve: 균형잡힌 zonal jet, 하이퍼확산 OFF, 질량/에너지/축각운동량 보존
    (SI 단위에서는 bit-exact는 아니지만 유계여야 함, 계획서 "정합범위" 기준)."""
    d = SIDycore(N=21, L=10, stretch=1.6, dev=DEV)
    _init_zonal_jet(d, U0=20.0, T0=250.0)
    d._build_si()
    d.tau_diff = 0.0
    m0 = d.total_mass()
    e0 = d.total_energy()
    am0 = d.axial_angular_momentum()
    dt = 1800.0
    for _ in range(200):
        d.step(dt=dt)
        assert torch.isfinite(d.q).all(), "balanced jet 적분 중 발산"
    md = abs(d.total_mass() - m0) / abs(m0)
    ed = abs(d.total_energy() - e0) / abs(e0)
    amd = abs(d.axial_angular_momentum() - am0) / abs(am0)
    assert md < 1e-2, f"질량 드리프트 {md:.2e}"
    assert ed < 1e-2, f"에너지 드리프트 {ed:.2e}"
    assert amd < 1e-2, f"축각운동량 드리프트 {amd:.2e}"


def test_s_balance_jet_persists_with_coriolis():
    """S-balance: Coriolis ON인 상태에서 지균균형 jet이 스퓨리어스 스핀업 없이
    유지돼야 함(원본이 cubed-sphere 대비 판정 포인트로 삼은 게이트)."""
    d = SIDycore(N=21, L=10, stretch=1.6, dev=DEV)
    _init_zonal_jet(d, U0=20.0, T0=250.0)
    d._build_si()
    u0, _ = d.wind_grid()
    u0m = u0[d.L - 1].max().item()
    dt = 1800.0
    for _ in range(300):
        d.step(dt=dt)
        assert torch.isfinite(d.q).all()
    u1, _ = d.wind_grid()
    u1m = u1[d.L - 1].max().item()
    chg = abs(u1m - u0m) / u0m
    assert chg < 0.05, f"jet 풍속 변화 {chg * 100:.2f}% (스퓨리어스 스핀업 의심)"


def test_held_suarez_short_smoke_runs_stable_and_bounded():
    """짧은(5일) Held-Suarez 스모크 — 실제 지구 Omega + 표준 HS(1994) 강제가
    무발산으로 돌아가고 각운동량 드리프트가 유계인지만 확인(빠른 pytest 예산).
    150일 평형 결과(제트 -32.2도, +29.1 m/s)는 PROGRESS.md에 별도 기록."""
    d = SIDycore(N=21, L=10, stretch=1.6, dev=DEV)
    hs = SIHeldSuarez(d)
    hs.set_reference()
    ps1 = torch.full((d.sp.J, d.sp.I), d.p0, dtype=d.dtype, device=d.dev)
    Tg = hs.T_eq(ps1)
    torch.manual_seed(0)
    Tg = Tg + 0.5 * torch.randn_like(Tg)
    d.T = d.sp.grid_to_spec(Tg)
    d.zeta.zero_()
    d.delta.zero_()
    d.q.zero_()
    d.tau_diff = 21600.0
    am0 = d.axial_angular_momentum()
    dt = 1800.0
    steps = int(5.0 * 86400.0 / dt)
    for _ in range(steps):
        d.step(dt=dt)
        hs.apply(dt)
        assert torch.isfinite(d.q).all(), "Held-Suarez 스모크 중 발산"
    amd = abs(d.axial_angular_momentum() - am0) / abs(am0)
    assert amd < 0.2, f"축각운동량 드리프트 {amd:.2e} (5일 스모크치고 과도)"
