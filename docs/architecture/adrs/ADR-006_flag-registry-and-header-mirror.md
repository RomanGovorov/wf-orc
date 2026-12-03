# ADR-006 — Machine-readable flag_registry + exact-text header mirror as the smoke-hardening foundation

**Date:** 2026-12-03 | **Status:** Accepted | **Tasks:** TSK-013 (registries), TSK-016 (checks) — findings L2, L3, L5

## Context

The audit proved four smoke blind spots by mutation: (1) flag typos between YAML conditions and agent contracts pass silently (`tests_pass→tests_passed` in T51_6 NOT caught); (2) unknown identifiers evaluate to silent False; (3) YAML condition drift without header-map update is NOT caught (check 6 tests ID presence only); (4) BA conditions are untokenizable (single `=` + string literals). Root causes: the flag vocabulary is scattered across prose comments (INFORMATIONAL FLAGS block, derived_conditions fragment, T01_EXPRESS note) with no machine-readable source, and the header Condition Evaluation Map is ABBREVIATED prose (e.g. the T43 row omits `NOT test_fix_review AND NOT perf_fix_review`), so normalized text comparison against it is impossible without false positives.

## Options considered

1. **Linter parses prose comments** (INFORMATIONAL FLAGS block, notes). Rejected: brittle regex over natural language; breaks on any rewording; the express_lane state-merge rule lives in a transition note, not a registry.
2. **Registry in a separate JSON/YAML file.** Rejected: second source of truth beside workflow.yaml; drift risk between registry and DSL; generator/smoke would need a new file dependency.
3. **Header sync via identifier-subset comparison** (keep prose header). Rejected: abbreviation makes both directions lossy — the audit's weakening mutation would still escape.
4. **Machine-readable `flag_registry` section in workflow.yaml + header converted to a verbatim condition mirror (CHOSEN).**

## Decision

- **`flag_registry`** — new optional top-level workflow.yaml section (placed before `iteration_counters:`, outside the header region so the smoke `\nagents:` split is unaffected; `validate_workflow` ignores unknown keys). Three categories: `derived` (no_fix_flags_present, all_audits_complete — with computation rules), `workflow_state` (express_lane — emitted_by project-manager, persists, merged into CR/CTE evaluation), `informational` (verification_pass_only, forced, blocked, research_complete, source, **deployment_complete** [L5], diagnostic_complete [consumed by research-diagnose command]). The prose INFORMATIONAL FLAGS comment stays with a pointer to the registry; `derived_conditions.md` fragment mirrors it (TSK-014).
- **Header mirror** — TSK-012 converts the box-table Condition Evaluation Map to a flat comment list, one line per transition: `# <ID> | <from> → <to> | <condition VERBATIM>`. KEY RULES / P1-P3 / NOTEs preserved as prose. TSK-016 check compares id-set, from, to and whitespace-normalized condition text against YAML transitions in BOTH directions — exact equality.
- **Linter (TSK-016):** forward — every condition identifier must be a counter name, appear in the source agent's contract (JSON-block keys + backticked identifiers), or be registered derived/workflow_state; reverse — every emitted routing flag (minus the universal result envelope and documented PM payload fields) must be consumed by ≥1 condition or registered informational. Unknown identifier in the evaluator → raise, never silent False (absent-within-universe flags still default False).
- **BA DSL:** TSK-013 unifies the only two single-`=` conditions to `==`; TSK-016 adds string-literal tokenization + BA truth table. Single `=` is not supported afterwards.

## Consequences

- All four mutation classes become loud failures; the header can no longer drift from the DSL (and the flat list is ~40% smaller than the box table — token economy win).
- workflow.yaml remains the single source of truth: registry, conditions, counters and header live in one file; generated run.md map is untouched (generator reads transitions, not the header).
- Cost: a one-time large comment diff in TSK-012 (mechanical, comment-only, zero runtime behavior change) and a new YAML section that future flags must be registered in — enforced by the linter itself.
- Runtime stays within budget: all new checks are pure parsing (<5s target including the two generator runs).
