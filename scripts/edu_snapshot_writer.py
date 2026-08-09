"""scripts/edu_snapshot_writer.py — 4시간(8스텝) 주기 4필드 스냅샷 라이터 (Phase 0).

climate-edu PLAN.md §2.3 "주기 스냅샷 라이터 부재" 해소(2026-08-06). 웹 재생/이미터
피팅용 원자료: `Ts`(지표온도)·`cloud_field`(컬럼 최대 구름분율)·`precip_field`(강수)·
`h_ice`(해빙두께) 4필드를 float16으로 양자화해 npz 청크로 누적한다.

설계(성능·유실 방지):
  - **GPU 버퍼 누적 → 주기 flush**: 매 스냅샷은 GPU 위에서 float16 (4,J,I)로
    stack만 하고(동기화 없음), `flush_every`(기본 100)프레임마다 한 번만 CPU로
    내려 npz 압축 저장 — `sync_diag=False` 성능 경로를 깨지 않는다. diag의
    `cloud_field`/`precip_field`는 텐서 그대로라(스칼라 NaN 플레이스홀더와 달리)
    sync_diag=False에서도 항상 실값(coupled_step.StepDiagnostics 주석 참조).
  - **청크 단위 중간 저장**: flush마다 완결된 `chunk_NNNNNN.npz`(frames float16
    (n,4,J,I) + t_seconds float64 (n,))를 쓰고 meta.json을 갱신 — 장기 런이 중간에
    죽어도 이미 flush된 구간은 유실되지 않는다.
  - 포맷 소비자: Phase 1 웹 자산 패커(base/patterns/planetlab bin, uint8 재양자화는
    그쪽 소관 — 여기는 원자료 float16 보존), `load_snapshots()`가 표준 리더.

사용(러너 루프):
    writer = EduSnapshotWriter(out_dir, dt_seconds=cfg.dt_seconds)
    for i in range(n_steps):
        state, diag = cs.step(state, cfg, sync_diag=False)
        writer.record(state, diag)
    writer.close()
"""
from __future__ import annotations

import json
import math
import os
from typing import Optional

import numpy as np
import torch

__all__ = ["EduSnapshotWriter", "load_snapshots"]

# 스냅샷 4필드 순서(프레임 axis=0) — meta.json "fields"와 동일, 소비자 계약
SNAPSHOT_FIELDS = ("ts_k", "cloud_frac", "precip_kg_m2_s", "h_ice_m")


class EduSnapshotWriter:
    """4h(=`every_steps`×dt) 간격 4필드 float16 npz 누적 라이터.

    `record(state, diag)`를 **매 스텝** 호출하면 내부 카운터가 `every_steps`(기본 8
    = dt 1800s 기준 4시간)마다 한 프레임을 GPU 버퍼에 쌓고, `flush_every`(기본 100)
    프레임마다 청크 파일로 내린다. `close()`(또는 context manager 종료)가 잔여
    프레임 flush + meta.json 확정을 수행한다."""

    def __init__(
        self,
        out_dir: str,
        *,
        every_steps: int = 8,
        flush_every: int = 100,
        dt_seconds: float = 1800.0,
    ):
        if every_steps < 1 or flush_every < 1:
            raise ValueError(f"every_steps/flush_every는 1 이상: {every_steps}/{flush_every}")
        self.out_dir = out_dir
        self.every_steps = int(every_steps)
        self.flush_every = int(flush_every)
        self.dt_seconds = float(dt_seconds)
        os.makedirs(out_dir, exist_ok=True)
        self._buf: list[torch.Tensor] = []  # GPU(또는 상태 디바이스) float16 (4,J,I)
        self._buf_t: list[float] = []
        self._step_count = 0
        self._n_frames = 0
        self._chunk_idx = 0
        self._chunks: list[dict] = []
        self._grid_meta: Optional[dict] = None
        self._closed = False

    # ------------------------------------------------------------------
    def record(self, state, diag) -> bool:
        """매 스텝 호출. 이번 호출이 스냅샷 프레임을 남겼으면 True."""
        if self._closed:
            raise RuntimeError("close()된 라이터에 record() 호출")
        take = self._step_count % self.every_steps == 0
        self._step_count += 1
        if not take:
            return False
        if self._grid_meta is None:
            sp = state.d.sp
            self._grid_meta = {
                "J": int(sp.J),
                "I": int(sp.I),
                "lat_deg": (sp.lat * 180.0 / math.pi).tolist(),
                "lon_deg": (sp.lon * 180.0 / math.pi).tolist(),
            }
        frame = torch.stack(
            (state.Ts, diag.cloud_field, diag.precip_field, state.h_ice)
        ).to(torch.float16)  # (4,J,I), 디바이스 유지 — 여기서는 sync 없음
        self._buf.append(frame)
        self._buf_t.append(float(state.t_seconds))
        if len(self._buf) >= self.flush_every:
            self._flush()
        return True

    # ------------------------------------------------------------------
    def _flush(self) -> None:
        if not self._buf:
            return
        frames = torch.stack(self._buf).cpu().numpy()  # (n,4,J,I) float16 — 유일한 sync 지점
        t_arr = np.asarray(self._buf_t, dtype=np.float64)
        name = f"chunk_{self._chunk_idx:06d}.npz"
        np.savez_compressed(os.path.join(self.out_dir, name), frames=frames, t_seconds=t_arr)
        self._chunks.append({"file": name, "n_frames": int(frames.shape[0])})
        self._chunk_idx += 1
        self._n_frames += frames.shape[0]
        self._buf.clear()
        self._buf_t.clear()
        self._write_meta(final=False)

    def _write_meta(self, *, final: bool) -> None:
        meta = {
            "format": "m6core-edu-snapshot-v1",
            "fields": list(SNAPSHOT_FIELDS),
            "field_dtype": "float16",
            "every_steps": self.every_steps,
            "dt_seconds": self.dt_seconds,
            "snapshot_interval_s": self.every_steps * self.dt_seconds,
            "n_frames": self._n_frames,
            "chunks": self._chunks,
            "final": final,
        }
        if self._grid_meta is not None:
            meta.update(self._grid_meta)
        tmp = os.path.join(self.out_dir, "meta.json.tmp")
        with open(tmp, "w") as f:
            json.dump(meta, f)
        os.replace(tmp, os.path.join(self.out_dir, "meta.json"))

    # ------------------------------------------------------------------
    def close(self) -> None:
        if self._closed:
            return
        self._flush()
        self._write_meta(final=True)
        self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def load_snapshots(out_dir: str):
    """표준 리더: (frames (n,4,J,I) float16, t_seconds (n,) float64, meta dict)."""
    with open(os.path.join(out_dir, "meta.json")) as f:
        meta = json.load(f)
    frames_list, t_list = [], []
    for ch in meta["chunks"]:
        with np.load(os.path.join(out_dir, ch["file"])) as z:
            frames_list.append(z["frames"])
            t_list.append(z["t_seconds"])
    if not frames_list:
        return (
            np.zeros((0, len(SNAPSHOT_FIELDS), 0, 0), dtype=np.float16),
            np.zeros((0,), dtype=np.float64),
            meta,
        )
    return np.concatenate(frames_list), np.concatenate(t_list), meta
