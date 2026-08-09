"""tests/test_edu_knobs.py — Phase 0 교육노브 10종 배선 검증 (2026-08-06).

climate-edu PLAN.md §2.2/§7(P0) 임무: 노브 10종(S0/LAND_ALBEDO/ICE_ALBEDO/초기
h_ice/MLD/OMEGA/일조주기/자전축/공전주기/이심률) Stage3Config 배선 + ocean_albedo
'덮어쓰기 함정'(구 seaice.py:504) 해소. 게이트 2종(tests/test_co2_forcing.py의
co2_ppm=280 선례 규율 그대로):

  ① 디폴트 무변경(byte-identical): 기본 cfg vs 노브 10종 전부를 "기본값과 같은
     값"으로 명시 주입한 cfg — 프로그노스틱 전 텐서 해시 + diag bit 일치.
     (코드 수정 전후 비교는 별도 수행: 2026-08-06 스크래치 p0_baseline_hash.py로
     7개 구성(어블레이션 변형 포함) 전부 pre==post 해시 확인 완료 — PROGRESS.md)
  ② 실효성(침묵 no-op 방지): 각 노브를 기본값에서 벗어나게 주입하면 상태/진단이
     실제로 변하고, 방향이 물리적으로 맞는지(가능한 곳은 부호 단언, 아니면
     플럼빙 도달 단언).

전부 CPU N=8/L=4 초단기 — GPU 불사용(ECS 캠페인 공유 규율).
"""
import hashlib
import math

import pytest
import torch

from m6core.core import units as _units
from m6core.dycore import coupled_step as cs
from m6core.gates import benchmark as bm
from m6core.ocean_ice import seaice as _seaice
from m6core.surface import diurnal as _diurnal
from m6core.surface import land as _land
from m6core.surface import seasonal as _seasonal

BASE = dict(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)


def _state_hash(st: "cs.Stage3State") -> str:
    h = hashlib.sha256()
    for t in (st.d.zeta, st.d.delta, st.d.T, st.d.q, st.qv, st.Ts, st.T_sub, st.ps_prev, st.h_ice):
        h.update(t.detach().cpu().numpy().tobytes())
    return h.hexdigest()


def _run(cfg_kwargs: dict, n: int = 10):
    cfg = cs.Stage3Config(**BASE, **cfg_kwargs)
    st = cs.init_state(cfg)
    diag = None
    for i in range(n):
        st, diag = cs.step(st, cfg, sync_diag=(i == n - 1))
    return st, diag


# ---------------------------------------------------------------------------
# ① 디폴트 무변경 게이트
# ---------------------------------------------------------------------------


def test_all_knobs_explicit_defaults_byte_identical():
    """기본 cfg == 노브 10종 명시 기본값 주입 — 해시+진단 bit 일치."""
    st0, d0 = _run({}, n=15)
    st1, d1 = _run(
        dict(
            s0_toa=float(_units.S0_TOA),
            land_albedo=float(_land.LAND_ALBEDO),
            ice_albedo=float(_seaice.ICE_ALBEDO),
            h_ice_init_m=0.0,
            h_ice_init_lat_deg=60.0,
            mld_m=float(_land.OCEAN_MIXED_LAYER_DEPTH_M),
            omega=float(_units.OMEGA),
            t_day_s=float(_diurnal.T_DAY_S),
            obliquity_deg=float(_seasonal.OBLIQUITY_DEG),
            t_year_s=float(_seasonal.T_YEAR_S),
            eccentricity=0.0,
            perihelion_doy=0.0,
        ),
        n=15,
    )
    assert _state_hash(st0) == _state_hash(st1)
    assert d0.olr == d1.olr and d0.asr == d1.asr
    assert d0.sea_ice_area_frac == d1.sea_ice_area_frac


def test_benchmark_explicit_defaults_identical():
    """radiative_diagnostics_from_state 경로도 기본==명시기본 bit 일치."""
    cfg0 = cs.Stage3Config(**BASE)
    st = cs.init_state(cfg0)
    for _ in range(5):
        st, _d = cs.step(st, cfg0, sync_diag=False)
    r0 = bm.radiative_diagnostics_from_state(st, cfg0)
    r1 = bm.radiative_diagnostics_from_state(
        st,
        cs.Stage3Config(
            **BASE,
            s0_toa=float(_units.S0_TOA),
            ice_albedo=float(_seaice.ICE_ALBEDO),
            obliquity_deg=float(_seasonal.OBLIQUITY_DEG),
            t_year_s=float(_seasonal.T_YEAR_S),
            t_day_s=float(_diurnal.T_DAY_S),
            eccentricity=0.0,
        ),
    )
    assert r0 == r1


# ---------------------------------------------------------------------------
# ② 노브별 실효성 + 방향
# ---------------------------------------------------------------------------


def test_s0_toa_direction():
    """태양 밝기 ↑ → ASR ↑ (같은 초기상태·짧은 적분에서 즉효 방향)."""
    _st0, d0 = _run({}, n=5)
    _st1, d1 = _run(dict(s0_toa=float(_units.S0_TOA) * 1.05), n=5)
    assert d1.asr > d0.asr


def test_land_albedo_wiring_and_direction():
    """녹지 노브: build_surface_params 도달 + 사막화(0.32) → ASR ↓."""
    cfg = cs.Stage3Config(**BASE, land_albedo=0.32)
    st = cs.init_state(cfg)
    lm = st.surf.land_mask
    assert bool(lm.any()), "N=8 격자에 육지 셀이 있어야 이 테스트가 유효"
    assert torch.all(st.surf.albedo[lm] == 0.32)
    assert torch.all(st.surf.albedo[~lm] == cfg.ocean_albedo)
    _st0, d0 = _run(dict(land_albedo=0.18), n=5)
    _st1, d1 = _run(dict(land_albedo=0.32), n=5)
    assert d1.asr < d0.asr


def test_h_ice_init_and_ice_albedo_direction():
    """초기 해빙 주입 → 결빙면적>0, 빙알베도 ↑ → ASR ↓."""
    cfg = cs.Stage3Config(**BASE, h_ice_init_m=2.0, h_ice_init_lat_deg=50.0)
    st = cs.init_state(cfg)
    lat_deg = st.d.sp.lat * 180.0 / torch.pi
    polar_ocean = (lat_deg.abs() >= 50.0).view(-1, 1).expand_as(st.h_ice) & ~st.surf.land_mask
    assert bool(polar_ocean.any())
    assert torch.all(st.h_ice[polar_ocean] == 2.0)
    assert torch.all(st.h_ice[~polar_ocean] == 0.0)

    ice_kw = dict(h_ice_init_m=2.0, h_ice_init_lat_deg=50.0)
    _stl, dl = _run(dict(**ice_kw, ice_albedo=0.45), n=5)
    _sth, dh = _run(dict(**ice_kw, ice_albedo=0.65), n=5)
    assert dl.sea_ice_area_frac > 0.0
    assert dh.asr < dl.asr


def test_h_ice_init_capped_at_regularizer_max():
    cfg = cs.Stage3Config(**BASE, h_ice_init_m=1.0e9)
    st = cs.init_state(cfg)
    assert float(st.h_ice.max()) == float(_seaice.NUM_REGULARIZERS.H_ICE_MAX_M)


def test_ocean_albedo_trap_fixed():
    """ice_enabled=True에서도 cfg.ocean_albedo가 실효(구 seaice.py:504 함정 해소).

    종전엔 effective_surface_fields가 모듈상수 0.06으로 매 스텝 덮어써서 이 노브가
    침묵 no-op이었다 — 지금은 개방해양 알베도가 실제로 바뀌고 ASR이 낮아져야 한다."""
    cfg = cs.Stage3Config(**BASE)  # ice_enabled=True 기본
    assert cfg.ice_enabled
    st = cs.init_state(cfg)
    eff = _seaice.effective_surface_fields(st.surf, st.h_ice, ocean_albedo=0.20)
    open_ocean = ~st.surf.land_mask & (st.h_ice == 0.0)
    assert torch.all(eff.albedo[open_ocean] == 0.20)

    _st0, d0 = _run({}, n=5)
    _st1, d1 = _run(dict(ocean_albedo=0.20), n=5)
    assert d1.asr < d0.asr  # 함정이 살아있다면 d1.asr == d0.asr로 실패한다


def test_mld_wiring():
    """혼합층 깊이 → 해양 열용량 직결(c_ml = rho*cp*mld)."""
    cfg = cs.Stage3Config(**BASE, mld_m=10.0)
    st = cs.init_state(cfg)
    ocean = ~st.surf.land_mask
    expect = float(_land.RHO_WATER) * float(_land.CP_WATER) * 10.0
    assert torch.all(st.surf.heat_capacity[ocean] == expect)
    # 얕은 혼합층 → 같은 강제에 Ts가 더 빨리 움직인다(초기장 대비 변화량으로 비교)
    st50, _ = _run({}, n=8)
    st10, _ = _run(dict(mld_m=10.0), n=8)
    init_ts = cs.init_state(cs.Stage3Config(**BASE)).Ts
    move50 = float((st50.Ts[ocean] - init_ts[ocean]).abs().mean())
    move10 = float((st10.Ts[ocean] - init_ts[ocean]).abs().mean())
    assert move10 > move50


def test_omega_wiring():
    """자전 노브: si_solver 기존 override 배선(코리올리 f 스케일) 도달."""
    cfg2 = cs.Stage3Config(**BASE, omega=2.0 * float(_units.OMEGA))
    st2 = cs.init_state(cfg2)
    assert st2.d.omega == 2.0 * float(_units.OMEGA)
    st1 = cs.init_state(cs.Stage3Config(**BASE))
    assert torch.allclose(st2.d.f, 2.0 * st1.d.f)


def test_t_day_s_wiring():
    """일조주기 노브: 시간각 진행 속도가 바뀌어 궤적이 갈라져야 한다(플럼빙 단언)."""
    st0, _ = _run({}, n=6)
    st1, _ = _run(dict(t_day_s=43200.0), n=6)
    assert _state_hash(st0) != _state_hash(st1)


def test_obliquity_wiring():
    """자전축 노브: declination 인자 도달(0도=편각 소멸) + 궤적 분기."""
    t = torch.tensor(1.0e7, dtype=torch.float64)
    assert float(_seasonal.declination(t, obliquity_deg=0.0)) == 0.0
    assert float(_seasonal.declination(t, obliquity_deg=45.0)) > float(_seasonal.declination(t))
    st0, _ = _run({}, n=6)
    st1, _ = _run(dict(obliquity_deg=90.0), n=6)
    assert _state_hash(st0) != _state_hash(st1)


def test_t_year_s_wiring():
    """공전주기 노브: 계절 위상 진행 속도 변경 — 수학 항등 + 궤적 분기."""
    t = torch.tensor(3.0e6, dtype=torch.float64)
    half = float(_seasonal.T_YEAR_S) / 2.0
    assert torch.allclose(
        _seasonal.declination(t, t_year_s=half), _seasonal.declination(2.0 * t)
    )
    st0, _ = _run({}, n=6)
    st1, _ = _run(dict(t_year_s=float(_seasonal.T_YEAR_S) / 10.0), n=6)
    assert _state_hash(st0) != _state_hash(st1)


def test_eccentricity_distance_factor_math():
    """거리인자 신규 함수: e=0 정확 1.0 / 근일점·원일점 닫힌값 / 가드."""
    assert _seasonal.orbital_distance_factor(0.0, 0.0) == 1.0
    e = 0.3
    ty = float(_seasonal.T_YEAR_S)
    # t=근일점(M=0, nu=0): (1+e)^2/(1-e^2)^2
    f_peri = _seasonal.orbital_distance_factor(0.0, e, perihelion_doy=0.0)
    assert f_peri == pytest.approx((1.0 + e) ** 2 / (1.0 - e * e) ** 2)
    # 원일점(M=pi → sin=0 → nu=pi 정확): (1-e)^2/(1-e^2)^2 = 1/(1+e)^2
    f_apo = _seasonal.orbital_distance_factor(ty / 2.0, e, perihelion_doy=0.0)
    assert f_apo == pytest.approx(1.0 / (1.0 + e) ** 2)
    assert f_peri > 1.0 > f_apo
    with pytest.raises(ValueError):
        _seasonal.orbital_distance_factor(0.0, 1.5)
    with pytest.raises(ValueError):
        _seasonal.orbital_distance_factor(0.0, -0.1)


def test_eccentricity_direction():
    """근일점 부근 시작(perihelion_doy=0, t≈0) → 초기 ASR ↑."""
    _st0, d0 = _run({}, n=5)
    _st1, d1 = _run(dict(eccentricity=0.3, perihelion_doy=0.0), n=5)
    assert d1.asr > d0.asr


# ---------------------------------------------------------------------------
# §2.3 cloud_field 노출
# ---------------------------------------------------------------------------


def test_cloud_field_exposed_both_sync_modes():
    cfg = cs.Stage3Config(**BASE)
    st = cs.init_state(cfg)
    st, d_nosync = cs.step(st, cfg, sync_diag=False)
    assert isinstance(d_nosync.cloud_field, torch.Tensor)
    assert d_nosync.cloud_field.shape == st.Ts.shape
    st, d_sync = cs.step(st, cfg, sync_diag=True)
    cf = d_sync.cloud_field
    assert cf.shape == st.Ts.shape
    assert float(cf.min()) >= 0.0 and float(cf.max()) <= 1.0
    # 스칼라 진단(column_cloud_fraction)과 정합: 면적가중 평균이 같아야 한다
    assert float(st.d.sp.global_mean(cf)) == pytest.approx(d_sync.column_cloud_fraction)
