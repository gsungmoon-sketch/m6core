"""scripts/perf_profile.py — Stage2(건조단독) vs Stage3(결합) 스텝시간 병목 실측
프로파일링. PROGRESS.md 미결사항(Stage2 9ms/step vs Stage3 35.67ms/step, ~4배)의
실제 원인을 torch.profiler + torch.cuda.Event로 판별한다.

읽기전용 참조만: dycore/coupled_step.py는 import해서 호출만 하고 편집하지 않는다
(감독 지시 — 다른 에이전트가 동시편집 중).

사용:
    python3 -m m6core.scripts.perf_profile
"""
from __future__ import annotations

import sys
import time

import torch
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.dirname(_HERE)

sys.path.insert(0, _ROOT)

from m6core.dycore import si_solver as _si
from m6core.dycore import coupled_step as cs
from m6core.dycore import transform_fp32 as _fp32


def bench_stage2_dycore(dev, n_steps=30, warmup=5):
    """SIDycore.step() 단독(Stage2, 건조코어) — eager 버전."""
    d = _si.SIDycore(N=21, L=20, stretch=1.6, dev=dev, dtype=torch.float64)
    d.set_rest(T0=250.0)
    hs = _si.SIHeldSuarez(d)
    hs.set_reference()
    dt = 1800.0
    for _ in range(warmup):
        hs.apply(dt)
        d.step(dt)
    if dev == "cuda":
        torch.cuda.synchronize()
    t0 = time.time()
    for _ in range(n_steps):
        hs.apply(dt)
        d.step(dt)
    if dev == "cuda":
        torch.cuda.synchronize()
    elapsed = time.time() - t0
    return elapsed / n_steps * 1000.0


def bench_stage2_dycore_fast(dev, n_steps=30, warmup=5):
    """SIDycoreFast.step() — sync-free 버전(transform_fp32.py, 내 편집범위)."""
    d = _fp32.SIDycoreFast(N=21, L=20, stretch=1.6, dev=dev, dtype=torch.float64)
    d.set_rest(T0=250.0)
    hs = _si.SIHeldSuarez(d)
    hs.set_reference()
    dt = 1800.0
    for _ in range(warmup):
        hs.apply(dt)
        d.step(dt)
    if dev == "cuda":
        torch.cuda.synchronize()
    t0 = time.time()
    for _ in range(n_steps):
        hs.apply(dt)
        d.step(dt)
    if dev == "cuda":
        torch.cuda.synchronize()
    elapsed = time.time() - t0
    return elapsed / n_steps * 1000.0


def bench_stage3_coupled(dev, n_steps=30, warmup=5):
    """cs.step() 단독 — Stage3 결합 풀스텝(읽기 전용 호출)."""
    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64)
    state = cs.init_state(cfg)
    for _ in range(warmup):
        state, _diag = cs.step(state, cfg)
    if dev == "cuda":
        torch.cuda.synchronize()
    t0 = time.time()
    for _ in range(n_steps):
        state, _diag = cs.step(state, cfg)
    if dev == "cuda":
        torch.cuda.synchronize()
    elapsed = time.time() - t0
    return elapsed / n_steps * 1000.0


def profile_stage3_breakdown(dev, n_steps=8, warmup=3):
    """torch.profiler로 Stage3 결합스텝의 self-CUDA-time 상위 op + sync 이벤트 카운트."""
    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64)
    state = cs.init_state(cfg)
    for _ in range(warmup):
        state, _diag = cs.step(state, cfg)
    if dev == "cuda":
        torch.cuda.synchronize()

    activities = [torch.profiler.ProfilerActivity.CPU]
    if dev == "cuda":
        activities.append(torch.profiler.ProfilerActivity.CUDA)

    with torch.profiler.profile(activities=activities, record_shapes=False) as prof:
        for _ in range(n_steps):
            state, _diag = cs.step(state, cfg)
        if dev == "cuda":
            torch.cuda.synchronize()

    ka = prof.key_averages()
    print("\n--- Stage3 결합스텝 top-15 (self CUDA time) ---")
    print(ka.table(sort_by="self_cuda_time_total" if dev == "cuda" else "self_cpu_time_total", row_limit=15))

    # D2H(동기화 유발) vs D2D(순수 launch count) memcpy 분리 집계
    dtoh_count = dtoh_time = dtod_count = dtod_time = htod_count = 0
    for row in ka:
        name = row.key
        if "DtoH" in name:
            dtoh_count += row.count
            dtoh_time += getattr(row, "self_cuda_time_total", 0.0)
        elif "DtoD" in name:
            dtod_count += row.count
            dtod_time += getattr(row, "self_cuda_time_total", 0.0)
        elif "HtoD" in name:
            htod_count += row.count
    print(f"\n(D2H, 즉 float()/.item() 스타일 GPU->CPU 동기화) count={dtoh_count}, self_cuda_time={dtoh_time/1000:.3f}ms (n_steps={n_steps} 누적, {dtoh_count/n_steps:.1f}회/step)")
    print(f"(D2D, 즉 순수 텐서 슬라이스/누산 launch, 동기화 아님) count={dtod_count}, self_cuda_time={dtod_time/1000:.3f}ms ({dtod_count/n_steps:.1f}회/step)")
    print(f"(H2D) count={htod_count} ({htod_count/n_steps:.1f}회/step)")
    return prof


def profile_stage2_breakdown(dev, n_steps=8, warmup=3):
    d = _si.SIDycore(N=21, L=20, stretch=1.6, dev=dev, dtype=torch.float64)
    d.set_rest(T0=250.0)
    hs = _si.SIHeldSuarez(d)
    hs.set_reference()
    dt = 1800.0
    for _ in range(warmup):
        hs.apply(dt)
        d.step(dt)
    if dev == "cuda":
        torch.cuda.synchronize()

    activities = [torch.profiler.ProfilerActivity.CPU]
    if dev == "cuda":
        activities.append(torch.profiler.ProfilerActivity.CUDA)

    with torch.profiler.profile(activities=activities, record_shapes=False) as prof:
        for _ in range(n_steps):
            hs.apply(dt)
            d.step(dt)
        if dev == "cuda":
            torch.cuda.synchronize()

    ka = prof.key_averages()
    print("\n--- Stage2 건조코어 단독 top-15 (self CUDA time) ---")
    print(ka.table(sort_by="self_cuda_time_total" if dev == "cuda" else "self_cpu_time_total", row_limit=15))
    return prof


def count_item_sync_calls_per_stage3_step():
    """coupled_step.py의 diag 구성부(float() 호출)가 스텝당 몇 회의 D2H 동기화를
    유발하는지 소스 검사로 정적 확인(읽기전용 grep, 편집 아님)."""
    import re
    path = _os.path.join(_ROOT, "m6core/dycore/coupled_step.py")
    with open(path) as f:
        src = f.read()
    n_float = len(re.findall(r"\bfloat\(", src))
    n_item = len(re.findall(r"\.item\(\)", src))
    print(f"\n(정적 검사, coupled_step.py) float(...) 호출 {n_float}회, .item() {n_item}회 "
          f"— 이 중 diag(StepDiagnostics) 필드용 float()는 매 스텝 CUDA 텐서 D2H 동기화를 유발")


def bench_dstep_inside_stage3_context(dev, n_steps=30, warmup=5):
    """Stage3 state.d (즉 SIDycore) 안의 .step(dt)만 직접 호출·타이밍 — cs.step() 전체가
    아니라 그 안에서 실제 호출되는 것과 동일한 d.step(dt) 단독 비용을 Stage3 컨텍스트
    (Tref/q/T 등 실제 결합런 이후의 실제 state)에서 측정. coupled_step.py는 읽기만
    (edit 없음) — cs.step 내부와 동일하게 state.d.step(dt)를 그대로 호출."""
    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64)
    state = cs.init_state(cfg)
    # 몇 스텝 결합런으로 실제와 가까운 state로 진행(초기상태 아님)
    for _ in range(10):
        state, _diag = cs.step(state, cfg)
    dt = cfg.dt_seconds
    d = state.d
    for _ in range(warmup):
        d.step(dt)
    if dev == "cuda":
        torch.cuda.synchronize()
    t0 = time.time()
    for _ in range(n_steps):
        d.step(dt)
    if dev == "cuda":
        torch.cuda.synchronize()
    elapsed = time.time() - t0
    return elapsed / n_steps * 1000.0


def main():
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device={dev}")
    if dev == "cuda":
        free, total = torch.cuda.mem_get_info()
        print(f"GPU free/total: {free/1e9:.2f}/{total/1e9:.2f} GB")

    ms_stage2 = bench_stage2_dycore(dev)
    print(f"\n[1] Stage2 SIDycore.step() eager  : {ms_stage2:.3f} ms/step (T21/L20)")

    ms_stage2_fast = bench_stage2_dycore_fast(dev)
    print(f"[2] Stage2 SIDycoreFast.step() sync-free: {ms_stage2_fast:.3f} ms/step (T21/L20)")

    ms_stage3 = bench_stage3_coupled(dev)
    print(f"[3] Stage3 cs.step() 결합풀스텝    : {ms_stage3:.3f} ms/step (T21/L20)")
    print(f"[4] 배수(Stage3/Stage2 eager)      : {ms_stage3/ms_stage2:.2f}x")

    ms_dstep_in_ctx = bench_dstep_inside_stage3_context(dev)
    print(f"[5] Stage3 컨텍스트 안 state.d.step(dt) 단독: {ms_dstep_in_ctx:.3f} ms/step")
    print(f"[6] d.step()이 Stage3 총시간에서 차지하는 비중: {ms_dstep_in_ctx/ms_stage3*100:.1f}%")
    print(f"[7] Stage3에서 d.step() 외 나머지(물리+진단) 비용: {ms_stage3-ms_dstep_in_ctx:.3f} ms/step")

    count_item_sync_calls_per_stage3_step()

    profile_stage2_breakdown(dev)
    profile_stage3_breakdown(dev)


if __name__ == "__main__":
    main()
