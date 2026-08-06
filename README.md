# m6core

**A PyTorch spectral gray-radiation global climate model with fully audited
constant provenance and an honest verification ladder.**

m6core is a T21/T42 spectral global climate model written in pure
PyTorch (GPU-capable, FP64 physics). It couples a semi-implicit
primitive-equation dynamical core with gray 4-band longwave radiation,
moist convection and large-scale condensation, a diagnostic cloud closure,
a 50 m slab ocean with thermodynamic sea ice, prescribed ocean heat
transport, and a land surface with full seasonal and diurnal cycles.

What distinguishes this codebase is not its physics menu — gray-radiation
slab-ocean GCMs are a well-established class (Frierson et al. 2006 lineage) —
but its **engineering discipline**:

- **Every physical constant is source-tagged.** A `@const` provenance system
  (`m6core/core/tags.py`) attaches a literature reference to each constant;
  `verify_all_tagged()` fails tests if any constant is untagged. The full
  bibliography lives in [`REFERENCES.md`](REFERENCES.md) (550+ lines).
- **A 6-level verification ladder.** Conservation alone is treated as
  *necessary but not sufficient*: L1 conservation → L2 budget closure →
  L3 physical inequalities → L4 analytic solutions → L5 qualitative behavior
  → L6 statistical confidence intervals. A result is only "certified" when
  every applicable level passes.
- **An append-only development audit trail.** [`docs/PROGRESS.md`](docs/PROGRESS.md)
  (≈6,000 lines, Korean) records every experiment, including failures,
  wrong hypotheses, and their corrections — mistakes are marked, never deleted.
- **214+ pytest tests**, runnable on CPU.

## Headline result: TOA closure certification (piControl)

Certified 2026-08-06 on an 870-day T21 run, canonical 2-integer-year
averaging window (day 140–870.5, n=731, seasonal phase fully cancelled):

| Component | Measured | Target | Verdict |
|---|---|---|---|
| SW cloud radiative effect | **−45.15 W/m²** | −45.5 ± 2 (CERES EBAF) | PASS (residual +0.35) |
| LW cloud radiative effect | **+26.70 W/m²** | +27 ± 2 | PASS (residual −0.30) |
| Net TOA imbalance | **−0.41 W/m²** | piControl \|N\| < 0.5 | PASS (late-1-yr trend −0.02 W/m²/100d ≈ equilibrium) |

Supporting conditions: no divergence, no runaway (SST max 302.75 K < 305 K),
snowball gate NORMAL, all tests passing. For context, \|N\| = 0.41 is in the
range of CMIP6 piControl ensemble spread (median ≈ 0.24) and PlaSim (−0.11).

The certification history — including the four recalibration campaigns that
reduced the residual from −11.14 W/m², and the demonstration that 500-day
windows carry ±1.4–5 W/m² window-choice noise (hence the 2-year window rule)
— is fully documented in `docs/PROGRESS.md`.

## Quick start

Requirements: Python ≥ 3.10, PyTorch ≥ 2.0 (CUDA optional but strongly
recommended), NumPy.

```bash
pip install -r requirements.txt

# Run the test suite (CPU is fine, a few minutes)
python3 -m pytest tests -q

# Run the coupled model: T21, 300 simulated days
# (~10 min on an RTX 3060 class GPU; pass a smaller day count for CPU)
python3 examples/run_t21_300day.py 300
```

Expected output: a diagnostic line every ~5 simulated days showing
equatorial/polar SST, OLR/ASR (~240 W/m² at equilibrium), net TOA,
precipitation, and cloud fraction; the run must not diverge and the
snowball gate must stay NORMAL.

Longer reference runs and the closure/ablation experiment drivers are in
[`scripts/`](scripts/) (e.g. `stage5_benchmark.py`, `toggle_ablation_sweep.py`)
with their archived result JSONs.

## Architecture

```
m6core/
├── core/        units.py (SI constants), tags.py (@const provenance),
│                smoke_gate.py (divergence/runaway/snowball guards)
├── dycore/      harmonics.py (spectral transforms),
│                si_solver.py (semi-implicit primitive-equation core, L20 σ-levels),
│                coupled_step.py (full coupled model driver: Stage3Config/init_state/step),
│                transform_fp32.py (FP32 transform fast path, FP64 physics preserved)
├── radiation/   bands.py (gray 4-band LW + SW with clear/all-sky diagnostics),
│                column_rce.py (single-column radiative-convective equilibrium)
├── moist/       thermo.py, convect.py (Betts–Miller-type relaxation),
│                transport.py (spectral moisture transport)
├── clouds/      closure.py (diagnostic cloud fraction), coupling.py (radiative coupling)
├── ocean_ice/   oht.py (prescribed ocean heat transport / q-flux),
│                seaice.py (2-layer thermodynamic sea ice)
├── surface/     land.py (land/ocean contrast), seasonal.py (elliptic-orbit
│                declination), diurnal.py (solar zenith diurnal cycle)
├── eki/         free_vars.py (calibration free-variable registry, EKI-ready)
└── gates/       registry.py / harness.py / benchmark.py (verification gates,
                 observation targets, automated judging)
```

Tests live in [`tests/`](tests/) and import the package as `m6core.*`
(the repo root is added to `sys.path` by `tests/conftest.py`; no install step
is required).

## Constants and provenance

Every physical constant is declared via `const(value, ref=..., ...)` from
`m6core/core/tags.py`, carrying its literature source (e.g. US Standard
Atmosphere 1976, Held & Suarez 1994, Kiehl & Trenberth 1997, CERES EBAF).
`verify_all_tagged()` is called in tests so an untagged constant is a test
failure, not a code-review nicety. See [`REFERENCES.md`](REFERENCES.md) for
the full source list.

## Known limitations (honest list)

This is an idealized gray-radiation model. Known biases are stated, not hidden:

- **Gray 4-band radiation** — no correlated-k, crude band overlap; clear-sky
  OLR is biased **+7.8 W/m²** (272.3 vs CERES-era 264.5) and clear-sky ASR
  **+3.3 W/m²** in the certified control state. CO₂ forcing must be anchored
  by definition (3.7 W/m² per doubling) rather than emerging from spectroscopy.
- **No stratosphere** — L20 σ-levels are troposphere-focused; instantaneous ≈
  effective forcing is assumed (Gregory-intercept cross-checks recommended).
- **Slab ocean (50 m)** — no ocean dynamics, no heat uptake delay or pattern
  effect; the observed Earth Energy Imbalance (+0.6–1 W/m²) is *by
  construction* not reproducible, which is why the control target is
  piControl \|N\| < 0.5 rather than the observed EEI.
- **Diagnostic clouds** — cloud fraction closure with fixed emissivity/albedo
  parameters; no cloud-height (FAT) or optical-depth feedback.
- **Low resolution** — T21 default (T42 supported); storm tracks and jets are
  coarse.
- **P/E ratio ≈ 0.90** in the control run — global water budget gate is a
  known open item.

## Development history (why this model exists)

m6core is a from-scratch redesign after the predecessor codebase (m5dev)
reached its structural limits. The two formative investigations, recorded in
full in `docs/PROGRESS.md`, are worth reading as a case study in model
debugging:

- **Problem A** — a global-mean **area-weighting defect** in the energy
  ledger diagnostics (≈27 W/m² apparent imbalance) that had contaminated
  budget verdicts.
- **Problem B** — a +20–35 W/m² gap between dE/dt and net TOA that was traced
  not to a physics leak but to **diagnostic time-level inconsistencies**
  (mixed-basis subtraction, Jensen-inequality effects in band averaging).
  After the instrument was fixed, the residual closed to +0.012 W/m².

The lesson both times: *the instrument can lie before the physics does.*
This is codified in the house rules — "a metric disappearing is not a fix",
"transient is not equilibrium" — and in the verification ladder above.
The predecessor's ECS estimate (m5dev C4a, rejected at 1.0→1.65 K) failed
precisely on instrument and detection-power grounds; m6core was designed so
that those failure modes (band saturation, unmeasurable cloud feedback,
chronic +2.6 W/m² budget leak) are structurally excluded from the start.

Current status: piControl certified; CO₂ forcing knob (log-law on band 3,
byte-identical dry gate at 280 ppm) designed and under implementation;
abrupt2xCO₂ / Gregory-regression ECS experiments are the next milestone.

## References (selection)

- Frierson, D. M. W., I. M. Held, P. Zurita-Gotor (2006): A gray-radiation
  aquaplanet moist GCM. *J. Atmos. Sci.*, 63.
- Held, I. M., M. J. Suarez (1994): A proposal for the intercomparison of the
  dynamical cores of atmospheric general circulation models. *BAMS*, 75.
- Kiehl, J. T., K. E. Trenberth (1997): Earth's annual global mean energy
  budget. *BAMS*, 78.
- Betts, A. K., M. J. Miller (1986): A new convective adjustment scheme.
  *QJRMS*, 112.
- Andrews, T., J. M. Gregory et al. (2012): Forcing, feedbacks and climate
  sensitivity in CMIP5 models. *GRL*, 39.
- Full constant-level bibliography: [`REFERENCES.md`](REFERENCES.md).

## License / citation

MIT (draft — final license pending administrator confirmation; see
[`LICENSE`](LICENSE)). To cite, see [`CITATION.cff`](CITATION.cff).

---

## 한국어 요약

m6core는 PyTorch로 작성된 T21/T42 스펙트럴 전지구 기후모델이다(FP64 물리,
GPU 가속). 반암시적 프리미티브 방정식 역학코어 + 회색 4밴드 장파복사 +
습윤대류/대규모응결 + 진단 구름폐쇄 + 50 m 슬랩해양·2층 열역학 해빙 +
육지/계절/일주기 순환을 결합한다.

- **폐합 인증**: piControl 870일 런, 2년 정본 창(day 140–870.5)에서
  net TOA −0.41 W/m² (\|N\|<0.5 기준 PASS), SW_CRE −45.15 / LW_CRE +26.70
  W/m² (CERES 대비 잔차 ±0.35) — 3/3 성분 PASS.
- **상수 전수 출처 태깅**: `@const` 체계로 모든 물리상수에 문헌 출처를 강제
  (`REFERENCES.md`), 미태깅 상수는 테스트 실패.
- **6층 인증 사다리**: 보존(L1)→예산(L2)→부등식(L3)→해석해(L4)→거동(L5)→
  통계 CI(L6). 보존은 필요조건일 뿐 충분조건이 아니다.
- **정직한 한계 명시**: 회색복사(OLR_clear +7.8 W/m² 편향), 성층권 부재,
  슬랩해양(EEI 재현 원리상 불가), 진단구름, 저해상도, P/E 0.90.
- **개발사 전체 공개**: `docs/PROGRESS.md`(약 6,000줄) — 실패·오판 포함
  전 실험의 감사추적. 문제A(면적가중 결함)·문제B(진단 시간레벨 불일치)
  규명 서사가 이 모델의 방법론("계기가 물리보다 먼저 거짓말한다",
  "지표 소멸 ≠ 해결")을 형성했다.

빠른 시작: `pip install -r requirements.txt` 후
`python3 -m pytest tests -q`(214+ 테스트), 예시 실행은
`python3 examples/run_t21_300day.py 300`.
