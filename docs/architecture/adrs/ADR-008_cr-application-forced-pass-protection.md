# ADR-008 — CR-application forced-pass truth table + structural loop counter-guard linter

**Date:** 2026-12-04 | **Status:** Accepted | **Task:** TSK-025 (fresh independent audit 2026-12-04, finding M1)
**Extends:** ADR-003 (smoke-test design), ADR-005 (transition priority), ADR-007 (routing-model coverage). Does not supersede them.

## Context

The fresh audit (`.wf-orc/artifacts/diagnostics/diagnostic-fresh-audit-2026-12-04.md` §5/M1) proved a blind spot with mutation probes on a scratch copy: removing `AND code_review_iteration < 3` from T43 (probe M4) or `AND test_fix_review_iteration < 3` from T43_TEST (probe M4b), syncing the header mirror and regenerating commands — a realistic "committed regression" state — passes **18/18** smoke checks. At `code_review_iteration=3, issues_found=True` the mutated model selects T43 (loop) instead of the forced-pass T45a/T45b: the «workflow never deadlocks» property for CR-application rests on an invariant no test protects.

Root cause (verified at planning time on HEAD `c1d6710`):
- `CR_APPLICATION_PRIORITY` (tests/test_smoke.py:611) is applied by `apply_priorities` WITHOUT counter evaluation; the CR/application branch of `_sweep_row` (:1067) asserts only zero-match, PARALLEL-SET SPLIT and EXPRESS/STANDARD OVERLAP — no «conforming XOR → exactly one» and no «iter>=3 → forward» assertions (unlike checks 9/10 for auditors/CTE/PA).
- No smoke check validates `iteration_counters[].increment_on` at all (grep: zero occurrences in test_smoke.py). The counter-guard clauses are unprotected DSL text.

**Bug Fix Extension inventory (binding, verified at planning time):** workflow.yaml has **17 `type: loop` transitions**:
- **11 guarded loops named in `increment_on`** (counter → transition): T43 (`code_review_iteration`), T43_TEST (`test_fix_review_iteration`), T43_PERF (`perf_fix_review_iteration`), T_DEVOPS_REVIEW_FAIL (`infrastructure_review_iteration`), T_SEC_VERIFY / T_UI_VERIFY / T_DATA_VERIFY (domain verification counters), T51_3 (`test_iteration`), T52_3 (`performance_iteration`), T70_REV + T70_RETRY (`documentation_iteration`, documented dual-path exception). All 11 carry `<counter> < 3` clauses today.
- **6 dispatch loops NOT named in any `increment_on`**: T_CODE_TO_SEC/UI/DATA/TEST/PERF (from code-implementer, no counter clause — by design, documented in the NOTE above T_CODE_TO_TEST, workflow.yaml:1171-1176: guards live on the REVIEWING agent's outgoing transitions) and T_DEVOPS_REVIEW (from devops; carries its own `infrastructure_review_iteration < 3` clause; paired with T_DEVOPS_REVIEW_FAIL per the Counter Increment Rules comment, :1801-1810).
- Other forced-pass invariants are ALREADY protected: auditors (check 9, full `range(4)`), CTE/PA (check 10, standard+express), PM (checks 7/12). TDW (T70_RETRY→T70) and the devops infra loop were protected only by the sweep's zero-match assertion — the linter below closes their guard-removal class too.

## Options considered

1. **CR-application truth table only (audit recommendation, part 1).** Catches M4/M4b behaviorally, but a guard removed from a loop with no dedicated table (T70_RETRY, T_DEVOPS_REVIEW_FAIL, T_DEVOPS_REVIEW) still passes — the class is broader than CR.
2. **Structural counter-guard linter only (audit recommendation, part 2).** Catches guard removal everywhere, but not priority-model errors (e.g. `apply_priorities` selecting a loop at iter>=3 when the DSL is intact) and not the conforming-XOR property.
3. **Both: truth table (check 19) + fully YAML-derived linter (check 20).** CHOSEN. Behavioral protection for the CR-application route (the audit's exact probe class) plus structural protection for ALL loop guards of ALL agents — the Bug Fix Extension Protocol applied to the whole defect class.
4. **Linter scoped to «reviewing agents» via an agent-name literal list.** Rejected: TSK-025 acceptance forbids hardcoded transition-ID literals and the agent list would drift. The `increment_on` mapping already enumerates every guarded loop of every reviewing agent (CR, auditors, CTE, PA, TDW, PM-adjacent doc loop) — derivation covers them all without literals.
5. **Whitelist the 6 dispatch loops by transition-ID literal.** Rejected (no-literals acceptance). They are derivable: a `type: loop` transition not named in any `increment_on` is a dispatch loop iff its `to` agent owns (is `from` of) at least one `increment_on` transition. All 6 satisfy this (T_CODE_TO_* → auditors/code-reviewer; T_DEVOPS_REVIEW → code-reviewer). The justification is already documented in workflow.yaml (NOTE :1171 + Counter Increment Rules :1801) — the linter asserts those documentation needles stay present.

## Decision

- **Check 19 «CR-application forced-pass truth table»** (appended; checks 1–18 keep numbers and behavior). Pattern: checks 9/10 — strict resolver + flag universe, `simulate(..., context="application")`, expected values from the documented contract rules (workflow.yaml:694-698, :731-766):
  - Conforming result combos ({code_review_pass}, {issues_found}, {test_fix_review+issues_found}, {perf_fix_review+issues_found}) × express {False,True} × own counter `range(4)` × other two counters boundary {0,3}. Own counter <3 and all counters <3 → **exactly one** matched ID (the loop) or the derived full co-fire set (pass → T45a+T45b standard / T_EXPRESS_TEST express); own counter >=3 → forced forward, NEVER T43*.
  - Stale-counter rows (another counter >=3, reset-miss scenario): priority resolves to the loop at own-iter<3 per the documented CONTRACT VIOLATION PRIORITY; multi-match allowed ONLY as loop+full-forward-set, resolved by `CR_APPLICATION_PRIORITY` applied WITH counter evaluation (the model already evaluates conditions before priorities — the table asserts the outcome).
  - Both-flags violation rows (code_review_pass+issues_found; test_fix_review+perf_fix_review+issues_found): iter<3 → issues-first loop; iter>=3 → forced forward.
  - Flagless rows → documented `code_review_pass` fallback → forward set (behavior preserved from `_sweep_row`).
  - Express/standard overlap re-asserted per row (T_EXPRESS_TEST never alongside T45a/b).
- **Check 20 «structural loop counter-guard linter»** — fully derived from `iteration_counters` + `transitions[]`, zero transition-ID literals:
  - **R1 (increment guard):** for every counter (name, max, `increment_on` normalized to list): each named transition exists, is `type: loop`, and its condition contains a `\b<name>\s*<\s*<max>\b` clause. Max comes from `counters:` — a max change without guard sync fails.
  - **R2 (loop boundedness):** every `type: loop` transition: every counter identifier appearing in its condition must appear as that counter's `< max` guard clause. Implementation refinement (TSK-025, probe-verified): a full clause removal deletes the counter identifier too, so the reference-only rule passes vacuously on the devops entry loop; therefore a loop outside `increment_on` that is NOT in the guard-free dispatch enumeration (derived from the NOTE text, never hardcoded) must additionally carry its cycle partner's counter guard (the `increment_on` transition returning to its source agent). This catches T_DEVOPS_REVIEW guard removal (probe M4d) while the documented T_CODE_TO_* dispatch loops stay exempt by derivation.
  - **R3 (dispatch linkage):** every `type: loop` transition is either named in some `increment_on` or its `to` agent owns an `increment_on` transition (dispatch-into-guarded-loop rule). An orphan loop with no counter linkage fails loudly.
  - **R4 (documentation sync):** text needles «loop transitions WITHOUT their own iteration guards» (NOTE :1171) and «Entry/paired transitions» / «do NOT increment» (Counter Increment Rules) must survive in workflow.yaml.
- **Acceptance gate:** scratch-copy probes M4/M4b (guard removal + mirror sync + regen) MUST FAIL (checks 19 and 20 independently); recommended extra probes M4c (T70_RETRY guard) / M4d (T_DEVOPS_REVIEW guard) MUST FAIL via check 20 — evidence in the implementation report.
- **Claims sync:** README:618 «18 checks» → «20 checks» + enumeration (grep-verify ALL live surfaces at implementation time); module docstring history note. Historical surfaces immutable.

## Consequences

- The M1 defect class is closed for EVERY loop guard of EVERY agent, not only the two audited transitions: guard removal, max-drift, and orphan-loop additions fail at the smoke gate even when truth tables are bypassed.
- The CR-application route gains the same behavioral protection auditors/CTE/PA already had (conforming XOR → exactly one; forced forward at iter>=3; flagless fallback).
- Existing 18 checks are untouched in behavior; the sweep keeps its zero-match/split/overlap guards. Runtime growth ≈ +0.2–0.4 s (≈300 new rows + trivial set ops) — ADR-006 <5 s budget preserved (measure at implementation).
- The dispatch-loop design exception stays documented in workflow.yaml (single source of truth); the linter derives it, never re-encodes it as literals. TSK-025 needs NO workflow.yaml edit (read-only per task file).
- Residual (honest): the linter protects guard STRUCTURE; full route-level e2e simulation with counter budgets/reset order remains audit §5.1 future work (L4). `apply_priorities` literals remain documented-model literals guarded by check 14 (ADR-007 option-1 territory).
