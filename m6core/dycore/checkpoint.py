"""dycore/checkpoint.py — Stage3State 체크포인트 저장/복원 (Phase 0, 2026-08-06).

climate-edu PLAN.md §2.3 "체크포인트/재시작 전무" 해소. 장기 앵커 런(15년+) 중단
대비 필수 인프라. 설계 원칙:

  1. **왕복 byte-identical**: `save → load → n스텝`이 `연속 (동일 시점부터) n스텝`과
     프로그노스틱 전 텐서 bit 단위 동일해야 한다(tests/test_checkpoint.py 게이트).
     이를 위해 leapfrog 이전 시간레벨(`d._prev`)까지 저장한다 — 이것이 빠지면 복원
     첫 스텝이 스타트업(Euler) 분기를 타서 궤적이 갈라진다.
  2. **저장 대상 = 진짜 가변 상태만**: SIDycore의 스펙트럴 프로그노스틱
     (zeta/delta/T/q) + Tref/tau_diff + _prev, Stage3State의 qv/Ts/T_sub/t_seconds/
     ps_prev/h_ice/q_oht + SurfaceParams 텐서 5종(land_mask 포함). 반면 SI 행렬
     (_Bmat/_si_G/_si_tau/cn2/_P/_Pinv)·격자(Spectral)·_hyper_n은 전부 (N,L,stretch,
     Tref)의 결정론적 파생물이라 저장하지 않고 복원 시 `init_state`와 동일한 순서
     (`_Bmat=None → _build_si()`)로 재구축한다.
  3. **cfg는 파일에 스냅샷만 저장, 복원은 호출자 cfg 기준**: 구조 파라미터
     (N/L/stretch/dtype/omega)가 다르면 즉시 ValueError(침묵 오복원 방지). dev는
     자유 — cpu 저장분을 cuda로, 또는 그 반대로 복원 가능(map_location).

사용:
    from m6core.dycore import checkpoint as ckpt
    ckpt.save_checkpoint(state, cfg, "run_ckpt.pt")
    state = ckpt.load_checkpoint("run_ckpt.pt", cfg)
"""
from __future__ import annotations

import dataclasses
from typing import Optional

import torch

from ..core import units as _units
from ..surface import land as _land
from .coupled_step import Stage3Config, Stage3State
from .si_solver import SIDycore

__all__ = ["save_checkpoint", "load_checkpoint"]

_FORMAT_VERSION = 1


def _resolved_omega(cfg: Stage3Config) -> float:
    return float(_units.OMEGA) if cfg.omega is None else float(cfg.omega)


def save_checkpoint(state: Stage3State, cfg: Stage3Config, path: str) -> None:
    """`state`의 가변 상태 전부를 `path`에 torch.save. GPU 텐서는 그대로 저장
    (load 시 map_location으로 이동) — 호출 시점에 GPU 동기화 1회 발생하므로
    로깅 주기 등 낮은 빈도로만 부를 것."""
    d = state.d
    prev = None
    if d._prev is not None:
        prev = tuple(t.detach().cpu() for t in d._prev)
    payload = {
        "format_version": _FORMAT_VERSION,
        # --- 구조 파라미터 스냅샷(복원 시 호출자 cfg와 대조) ---
        "meta": {
            "N": d.N,
            "L": d.L,
            "stretch": cfg.stretch,
            "dtype": str(cfg.dtype),
            "omega": d.omega,
        },
        # --- SIDycore 가변 상태 ---
        "d": {
            "zeta": d.zeta.detach().cpu(),
            "delta": d.delta.detach().cpu(),
            "T": d.T.detach().cpu(),
            "q": d.q.detach().cpu(),
            "Tref": d.Tref.detach().cpu(),
            "tau_diff": float(d.tau_diff),
            "prev": prev,
        },
        # --- Stage3State 플랫 텐서 ---
        "state": {
            "qv": state.qv.detach().cpu(),
            "Ts": state.Ts.detach().cpu(),
            "T_sub": state.T_sub.detach().cpu(),
            "t_seconds": float(state.t_seconds),
            "ps_prev": state.ps_prev.detach().cpu(),
            "h_ice": state.h_ice.detach().cpu(),
            "q_oht": state.q_oht.detach().cpu(),
        },
        # --- SurfaceParams(정적이지만 cfg 노브 의존이라 재구축 대신 저장 — 복원이
        # cfg 재해석에 의존하지 않아 노브 기본값이 나중에 바뀌어도 안전) ---
        "surf": {
            "land_mask": state.surf.land_mask.detach().cpu(),
            "albedo": state.surf.albedo.detach().cpu(),
            "heat_capacity": state.surf.heat_capacity.detach().cpu(),
            "heat_capacity_sub": state.surf.heat_capacity_sub.detach().cpu(),
            "k_g": state.surf.k_g.detach().cpu(),
            "evap_beta": state.surf.evap_beta.detach().cpu(),
        },
    }
    torch.save(payload, path)


def load_checkpoint(path: str, cfg: Stage3Config) -> Stage3State:
    """`path`의 체크포인트를 `cfg` 기준으로 복원해 Stage3State 반환.

    구조 파라미터(N/L/stretch/dtype/omega)가 저장 시점과 다르면 ValueError.
    dev는 cfg.dev를 따른다(교차 디바이스 복원 허용)."""
    payload = torch.load(path, map_location="cpu", weights_only=False)
    ver = payload.get("format_version")
    if ver != _FORMAT_VERSION:
        raise ValueError(f"체크포인트 포맷 버전 불일치: 파일={ver}, 지원={_FORMAT_VERSION}")
    meta = payload["meta"]
    mismatches = []
    if meta["N"] != cfg.N:
        mismatches.append(f"N: 파일={meta['N']} cfg={cfg.N}")
    if meta["L"] != cfg.L:
        mismatches.append(f"L: 파일={meta['L']} cfg={cfg.L}")
    if float(meta["stretch"]) != float(cfg.stretch):
        mismatches.append(f"stretch: 파일={meta['stretch']} cfg={cfg.stretch}")
    if meta["dtype"] != str(cfg.dtype):
        mismatches.append(f"dtype: 파일={meta['dtype']} cfg={cfg.dtype}")
    if float(meta["omega"]) != _resolved_omega(cfg):
        mismatches.append(f"omega: 파일={meta['omega']} cfg(resolved)={_resolved_omega(cfg)}")
    if mismatches:
        raise ValueError("체크포인트-cfg 구조 불일치: " + "; ".join(mismatches))

    dev = cfg.dev
    d = SIDycore(N=cfg.N, L=cfg.L, stretch=cfg.stretch, omega=cfg.omega, dev=dev, dtype=cfg.dtype)
    dd = payload["d"]
    d.zeta = dd["zeta"].to(dev)
    d.delta = dd["delta"].to(dev)
    d.T = dd["T"].to(dev)
    d.q = dd["q"].to(dev)
    d.Tref = dd["Tref"].to(dev)
    d.tau_diff = float(dd["tau_diff"])
    d._Bmat = None
    d._prev = None
    d._build_si()  # init_state와 동일 순서 — SI 행렬을 Tref로부터 결정론 재구축
    if dd["prev"] is not None:
        d._prev = tuple(t.to(dev) for t in dd["prev"])

    sf = payload["surf"]
    surf = _land.SurfaceParams(
        land_mask=sf["land_mask"].to(dev),
        albedo=sf["albedo"].to(dev),
        heat_capacity=sf["heat_capacity"].to(dev),
        heat_capacity_sub=sf["heat_capacity_sub"].to(dev),
        k_g=sf["k_g"].to(dev),
        evap_beta=sf["evap_beta"].to(dev),
    )
    st = payload["state"]
    return Stage3State(
        d=d,
        qv=st["qv"].to(dev),
        Ts=st["Ts"].to(dev),
        T_sub=st["T_sub"].to(dev),
        t_seconds=float(st["t_seconds"]),
        surf=surf,
        ps_prev=st["ps_prev"].to(dev),
        h_ice=st["h_ice"].to(dev),
        q_oht=st["q_oht"].to(dev),
    )
