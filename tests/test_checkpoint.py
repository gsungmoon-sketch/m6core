"""tests/test_checkpoint.py — Phase 0 체크포인트 저장/복원 검증 (2026-08-06).

핵심 게이트(PLAN.md §9 P0): **왕복 byte-identical** — `k스텝 → save → load →
m스텝`이 `연속 k+m스텝`과 프로그노스틱 전 텐서 bit 단위로 동일해야 한다.
leapfrog 이전 시간레벨(d._prev) 저장 누락 시 복원 첫 스텝이 스타트업(Euler)
분기를 타서 즉시 실패하는 구조라, 이 테스트가 _prev 왕복까지 함께 검증한다.
"""
import hashlib

import pytest
import torch

from m6core.core import units as _units
from m6core.dycore import checkpoint as ckpt
from m6core.dycore import coupled_step as cs

BASE = dict(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)


def _hash(st: "cs.Stage3State") -> str:
    h = hashlib.sha256()
    tensors = [st.d.zeta, st.d.delta, st.d.T, st.d.q, st.d.Tref, st.qv, st.Ts, st.T_sub,
               st.ps_prev, st.h_ice, st.q_oht, st.surf.albedo, st.surf.heat_capacity,
               st.surf.heat_capacity_sub, st.surf.k_g, st.surf.evap_beta]
    if st.d._prev is not None:
        tensors += list(st.d._prev)
    for t in tensors:
        h.update(t.detach().cpu().numpy().tobytes())
    return h.hexdigest()


def test_roundtrip_resume_byte_identical(tmp_path):
    cfg = cs.Stage3Config(**BASE)
    st = cs.init_state(cfg)
    for _ in range(6):
        st, _d = cs.step(st, cfg, sync_diag=False)
    path = str(tmp_path / "ckpt.pt")
    ckpt.save_checkpoint(st, cfg, path)

    # 연속 경로: 4스텝 더
    st_cont = st
    d_cont = None
    for i in range(4):
        st_cont, d_cont = cs.step(st_cont, cfg, sync_diag=(i == 3))

    # 복원 경로: load 후 4스텝
    st_res = ckpt.load_checkpoint(path, cfg)
    assert st_res.t_seconds == 6 * cfg.dt_seconds
    d_res = None
    for i in range(4):
        st_res, d_res = cs.step(st_res, cfg, sync_diag=(i == 3))

    assert _hash(st_cont) == _hash(st_res)
    assert d_cont.olr == d_res.olr and d_cont.asr == d_res.asr
    assert d_cont.sea_ice_area_frac == d_res.sea_ice_area_frac


def test_immediate_roundtrip_state_identical(tmp_path):
    """스텝 없이 save→load만으로도 전 텐서·시각 bit 일치(+_prev None 보존)."""
    cfg = cs.Stage3Config(**BASE)
    st = cs.init_state(cfg)
    path = str(tmp_path / "ckpt0.pt")
    ckpt.save_checkpoint(st, cfg, path)
    st2 = ckpt.load_checkpoint(path, cfg)
    assert _hash(st) == _hash(st2)
    assert st2.d._prev is None and st2.t_seconds == 0.0


def test_roundtrip_with_knobs(tmp_path):
    """노브 조합(cfg 비기본)에서도 왕복 재개 byte-identical."""
    kw = dict(
        s0_toa=1400.0, land_albedo=0.30, ice_albedo=0.60, h_ice_init_m=1.0,
        mld_m=25.0, omega=2.0 * float(_units.OMEGA), t_day_s=43200.0,
        obliquity_deg=45.0, eccentricity=0.2,
    )
    cfg = cs.Stage3Config(**BASE, **kw)
    st = cs.init_state(cfg)
    for _ in range(5):
        st, _d = cs.step(st, cfg, sync_diag=False)
    path = str(tmp_path / "ckpt_knobs.pt")
    ckpt.save_checkpoint(st, cfg, path)
    st_cont = st
    for _ in range(3):
        st_cont, _d = cs.step(st_cont, cfg, sync_diag=False)
    st_res = ckpt.load_checkpoint(path, cfg)
    for _ in range(3):
        st_res, _d = cs.step(st_res, cfg, sync_diag=False)
    assert _hash(st_cont) == _hash(st_res)


def test_structural_mismatch_raises(tmp_path):
    cfg = cs.Stage3Config(**BASE)
    st = cs.init_state(cfg)
    path = str(tmp_path / "ckpt_m.pt")
    ckpt.save_checkpoint(st, cfg, path)
    with pytest.raises(ValueError, match="N"):
        ckpt.load_checkpoint(path, cs.Stage3Config(**{**BASE, "N": 10}))
    with pytest.raises(ValueError, match="omega"):
        ckpt.load_checkpoint(path, cs.Stage3Config(**BASE, omega=1.0e-4))
