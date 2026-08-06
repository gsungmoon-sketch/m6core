# Contributing

Thanks for your interest. A few ground rules keep this codebase honest:

## Rules of the road

1. **Every physical constant must be tagged.** New constants go through the
   `@const` provenance system (`m6core/core/tags.py`) with a literature
   reference, and the reference is added to `REFERENCES.md`.
   `verify_all_tagged()` is enforced by tests — untagged constants fail CI.
2. **Tests must pass.** `python3 -m pytest tests -q` (214+ tests) must be green
   on CPU. GPU-dependent behavior must degrade gracefully to CPU.
3. **No silent retuning.** Changes to tuned parameters (e.g. `a_cloud`,
   `epsilon_c`) require re-running the closure benchmark and documenting the
   before/after TOA budget in the PR description.
4. **A metric changing is not a fix.** If a diagnostic suddenly improves,
   demonstrate *why* physically (see `docs/PROGRESS.md` for the house
   methodology: conservation ledger first, single-variable probes, and
   "transient is not equilibrium").
5. **Honest reporting.** Known biases are listed in the README; if your change
   affects them, update the list — in either direction.

## Workflow

- Fork, branch, PR. Keep PRs single-topic.
- Include the pytest summary line in the PR description.
- For physics changes, include a short run comparison (T21, >= 300 days).
