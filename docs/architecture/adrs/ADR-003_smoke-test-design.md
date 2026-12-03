# ADR-003 — Stdlib-only non-mutating smoke test as the consistency gate

**Date:** 2026-12-03 | **Status:** Accepted | **Task:** TSK-005 (finding L7)

## Context

`tests/` held only manual compatibility checklists; regressions of the M1–M4 class (feature not propagated to derived surfaces, generator layout defects, terminal-contract drift) were caught only by periodic manual audits — the same process gap reproduced across three audit cycles. An executable gate is needed, runnable in CI and locally with zero setup friction.

## Options considered

1. **pytest suite + new dev dependencies.** Rejected: adds a dependency surface to a repo whose only runtime dep is PyYAML; pytest is not installed by `requirements.txt`; overkill for ~8 consistency checks.
2. **Shell script with grep/cmp assertions.** Rejected: cannot parse YAML/JSON manifests or simulate transition conditions without brittle sed/awk; poor failure diagnostics.
3. **Plain Python entry `tests/test_smoke.py`, stdlib + PyYAML, per-check PASS/FAIL, exit 0/1.** CHOSEN. pytest-compatible `test_*` function names as a bonus (discoverable if pytest ever exists), but no pytest requirement.

## Decision

- **Non-mutating idempotency check:** sha256 of generated outputs (incl. README) before/after two real generator runs — content-wise zero diff, safe on a dirty tree; no reliance on `git diff` (chosen over the clean-tree-only git approach because PM task files make the tree dirty during the workflow).
- **Dynamic assertions only:** versions and counts read from the files themselves (workflow.yaml, manifests, globs, README regex claims) — never hardcode "0.6.6" or absolute counts that the next release invalidates.
- **PM contract simulation:** a mini evaluator over the documented flag vocabulary (AND/OR/NOT, flags default False, numeric `documentation_iteration`) asserts the ADR-001 truth table — exactly one transition fires per row.
- **Scratch-copy testability:** paths resolve from `Path(__file__).parent.parent`, so a copied tree tests itself; pre-fix failure of checks 3/5/7 is spot-verified by mutating a /tmp copy, never the repo.

## Consequences

- `python3 tests/test_smoke.py` becomes the standard post-change gate (README one-liner; run after every regeneration and at TSK-007).
- The M1–M4 defect classes are now caught mechanically instead of by manual audit; future feature waves must extend check 5's surface list when adding commands.
- No new dependencies; `requirements.txt` unchanged. The test executes trusted in-repo code only (the generator) — no security surface added.
