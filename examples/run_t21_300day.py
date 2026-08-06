"""Quick-start example: T21, 300 simulated days, coupled model.

Runs the full coupled model (spectral dycore + gray 4-band radiation +
moist physics + clouds + slab ocean/sea ice + land/seasonal/diurnal)
at T21 / L20 / dt=1800 s and prints a one-line diagnostic every ~5 days.

On an RTX 3060 class GPU this takes on the order of 10 minutes
(FP64 throughput bound); on CPU it is much slower — reduce n_days
for a first smoke test.

Usage (from the repository root):

    python3 examples/run_t21_300day.py [n_days]

Expected behavior: SST fields spin up from the idealized initial state,
global OLR/ASR approach ~240 W/m^2, no divergence, SNOWBALL gate NORMAL.
"""
from __future__ import annotations

import os
import sys
import time

import torch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from m6core.dycore import coupled_step as cs


def main() -> None:
    n_days = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device={dev}  n_days={n_days}  (T21, L20, dt=1800s, FP64)")

    cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev,
                          dtype=torch.float64)
    state = cs.init_state(cfg)

    steps_per_day = int(86400.0 / cfg.dt_seconds)
    n_steps = n_days * steps_per_day
    log_every = 5 * steps_per_day  # ~5 days

    t0 = time.time()
    for i in range(1, n_steps + 1):
        sync = (i % log_every == 0) or (i == 1)
        state, diag = cs.step(state, cfg, sync_diag=sync)
        if sync:
            day = state.t_seconds / 86400.0
            print(
                f"day {day:7.1f} | sst_eq {diag.sst_eq:7.2f} K"
                f" | sst_pole {diag.sst_pole:7.2f} K"
                f" | OLR {diag.olr:7.2f} | ASR {diag.asr:7.2f}"
                f" | net_toa {diag.asr - diag.olr:+6.2f} W/m^2"
                f" | P {diag.precip_conv + diag.precip_ls:6.2f} mm/d"
                f" | cf {diag.column_cloud_fraction:5.3f}",
                flush=True,
            )

    dt_wall = time.time() - t0
    print(f"done: {n_days} days in {dt_wall/60.0:.1f} min "
          f"({n_days / (dt_wall/60.0):.1f} sim-days/min)")


if __name__ == "__main__":
    main()
