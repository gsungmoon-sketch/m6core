"""tests/test_edu_snapshot.py — Phase 0 4h 스냅샷 라이터 검증 (2026-08-06).

PLAN.md §2.3: 4h(=8스텝) 간격 4필드(Ts/cloud/precip/h_ice) float16 npz 누적,
GPU 버퍼 누적→주기 flush, sync_diag=False 경로 유지. 여기서는 CPU 소격자로
프레임 수·청크 분할·포맷(메타/dtype/시간축)·양자화 오차 상한을 검증한다.
"""
import importlib.util
import os

import numpy as np
import torch

from m6core.dycore import coupled_step as cs

# scripts/는 의도적으로 비-패키지(gates/registry.py::all_m6core_submodules 독스트링 —
# 상수 태깅 스캔 대상 제외)라 dotted import 불가 → 파일 경로 로드.
_writer_path = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "scripts",
    "edu_snapshot_writer.py",
)
_spec = importlib.util.spec_from_file_location("edu_snapshot_writer", _writer_path)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
SNAPSHOT_FIELDS = _mod.SNAPSHOT_FIELDS
EduSnapshotWriter = _mod.EduSnapshotWriter
load_snapshots = _mod.load_snapshots

BASE = dict(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)


def test_writer_frames_chunks_meta(tmp_path):
    cfg = cs.Stage3Config(**BASE)
    st = cs.init_state(cfg)
    out = str(tmp_path / "snap")
    last_snap_ts = None
    with EduSnapshotWriter(out, every_steps=4, flush_every=3, dt_seconds=cfg.dt_seconds) as w:
        for _i in range(20):
            st, diag = cs.step(st, cfg, sync_diag=False)
            if w.record(st, diag):
                last_snap_ts = st.Ts.clone()  # 스냅샷 시점의 float64 원본(양자화 오차만 비교)

    frames, t_s, meta = load_snapshots(out)
    # 20회 record, every 4 → 프레임 5장(호출 0,4,8,12,16번째)
    assert frames.shape == (5, 4, st.d.sp.J, st.d.sp.I)
    assert frames.dtype == np.float16
    # 시간축: 첫 프레임 t=dt, 이후 4스텝(=every_steps) 간격
    assert t_s[0] == cfg.dt_seconds
    assert np.all(np.diff(t_s) == 4 * cfg.dt_seconds)
    # 청크 분할: flush_every=3 → 3+2
    assert [c["n_frames"] for c in meta["chunks"]] == [3, 2]
    # 메타 계약
    assert meta["fields"] == list(SNAPSHOT_FIELDS)
    assert meta["final"] is True
    assert meta["n_frames"] == 5
    assert meta["snapshot_interval_s"] == 4 * cfg.dt_seconds
    assert len(meta["lat_deg"]) == st.d.sp.J and len(meta["lon_deg"]) == st.d.sp.I

    # float16 양자화 오차 상한(Ts ~300K에서 상대 ~2^-11): 마지막 프레임 vs 스냅샷 시점 원본
    ts_snap = frames[-1, 0].astype(np.float64)
    rel = np.abs(ts_snap - last_snap_ts.numpy()) / np.abs(last_snap_ts.numpy())
    assert rel.max() < 1.0e-3

    # 필드 물리 범위 새니티: cloud [0,1], precip >= 0, h_ice >= 0
    assert frames[:, 1].min() >= 0.0 and frames[:, 1].max() <= 1.0
    assert frames[:, 2].min() >= 0.0
    assert frames[:, 3].min() >= 0.0


def test_writer_partial_flush_survives_without_close(tmp_path):
    """close() 없이 죽어도 이미 flush된 청크+메타는 읽을 수 있어야 한다(중간 저장)."""
    cfg = cs.Stage3Config(**BASE)
    st = cs.init_state(cfg)
    out = str(tmp_path / "snap2")
    w = EduSnapshotWriter(out, every_steps=2, flush_every=2, dt_seconds=cfg.dt_seconds)
    for _i in range(8):
        st, diag = cs.step(st, cfg, sync_diag=False)
        w.record(st, diag)
    # record 8회, every 2 → 4프레임, flush_every 2 → 2청크 이미 디스크에 존재
    frames, _t, meta = load_snapshots(out)
    assert meta["final"] is False
    assert frames.shape[0] == 4
    w.close()
    _f, _t2, meta2 = load_snapshots(out)
    assert meta2["final"] is True and meta2["n_frames"] == 4
