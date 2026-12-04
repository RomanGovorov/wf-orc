# ADR-009 — PM set-based context scoping + stale-echo catch-all (guarantee enforced, not narrowed)

**Date:** 2026-12-04 | **Status:** Accepted | **Task:** TSK-026 (fresh independent audit 2026-12-04, finding M2)
**Extends:** ADR-004 (catch-all extension), ADR-005 (transition priority), ADR-007 (routing-model coverage — refines its partition invariant for terminal transitions). Does not supersede them.

## Context

workflow.yaml:395-396 guarantees: «Incoming T70 (documentation review) → DOC-REVIEW phase: T70_REV wins over T01/T01_EXPRESS. **A stale backlog_approved echo must not restart the pipeline.**» The fresh audit proved the guarantee is NOT enforced (probe double-verified): PM context is modeled by PRIORITY only — `CONTEXT_SCOPES` (tests/test_smoke.py:575) has no project-manager entry, so T01 (`backlog_approved AND NOT express_lane`) and T01_EXPRESS (`backlog_approved AND express_lane`) evaluate in EVERY PM context. doc_review + `{backlog_approved: true}` → `selected=['T01']` (pipeline restart); express-final (incoming T_EXPRESS_DONE) + `{backlog_approved: true}` → `selected=['T01_EXPRESS']` (repeat express round with NO counter-guard on that path — unbounded on repeated violation). Only the both-flags case is protected (T70_REV priority win).

PM decision (tasks/active/TSK-026, binding): **option (a) — set-based scoping, NOT documentation narrowing.** Project precedent: wave-3 TSK-020/021 established set-based `CONTEXT_SCOPES` as THE enforcement mechanism (the PM note itself claims it «mirrors the code-reviewer app/infra scoping»); TSK-022 made claims true instead of deleting them. Narrowing the :396 guarantee to the both-flags case would weaken a documented guarantee to match a defective implementation — rejected.

**Design constraint (PM):** prefer a documented catch-all/fallback over a new transition — the 45-transition count and all count claims stay stable. A new transition would force a task split (count-claim ripple across README/AGENTS/GEMINI/system-architecture/header/smoke).

## Options considered

1. **Priority-only status quo + narrowed guarantee wording (audit option b).** Rejected by PM decision and project principle «claims must become true, not be deleted».
2. **Set-based scoping + NEW dedicated transition for the stale-echo outcome.** Rejected: breaks the 45-count invariant and ripples through every count claim; the outcome (force-terminal) is expressible with EXISTING terminal transitions — no new handoff occurs.
3. **Set-based scoping + catch-all = documented PM re-launch with error context (blocked-retry precedent).** Rejected: blocked-retry is a pre-route protocol for `blocked: true` results, not for contract-violating routing flags; it would add unmodeled retry semantics (attempt budget, no-counter-increment rule) to the PM route and a second non-DSL loop. The established pattern for CONTRACT VIOLATIONS is deterministic fallback routing (CR flagless→code_review_pass, BA P2 task_type inference, PM flagless→T_PM_FORCE_TERMINATE — TSK-022).
4. **Set-based scoping + catch-all = force the EXISTING no-match terminal exit (T_PM_FORCE_TERMINATE).** CHOSEN. Uniform rule: a PM result producing ZERO matches in its context set is a contract violation → orchestrator forces T_PM_FORCE_TERMINATE, logs the violation, preserves the result content; the workflow terminates with the violation documented (forced-progress philosophy). At `documentation_iteration >= 3` zero-match is impossible (T_PM_COMPLETE's forced-pass clause always matches), so the catch-all always lands on T_PM_FORCE_TERMINATE (iter<3). No new transitions, no new retry semantics, no pipeline restart, no dead-end — the :396 guarantee becomes structurally true.

## Decision

### Evaluation sets (by INCOMING transition — mirrors CR app/infra scoping)

| PM context | Incoming | Evaluation set |
|---|---|---|
| `entry` | workflow start (no incoming) | {T01, T01_EXPRESS, T_PM_COMPLETE, T_PM_FORCE_TERMINATE} |
| `doc_review` | T70 | {T70_REV, T_PM_COMPLETE, T_PM_FORCE_TERMINATE} |
| `express_final` | T_EXPRESS_DONE | {T_PM_COMPLETE, T_PM_FORCE_TERMINATE} |

T01/T01_EXPRESS are OUT of doc_review and express_final — a stale backlog-only echo can no longer select them at ANY priority. Terminal transitions are context-independent (YAML: «terminal always beat routing») and appear in every set. Transition CONDITIONS are unchanged; the 45-count is unchanged.

### Catch-all (registered in the BLOCKED-RESULT PROTOCOL CATCH-ALL enumeration + header CATCH-ALL COVERAGE)

«project-manager (any context, no-match — incl. stale backlog-only echo in doc-review/express-final and out-of-context revision-only at entry) → force T_PM_FORCE_TERMINATE; log contract violation; preserve content; never restart the pipeline. At iter>=3 T_PM_COMPLETE already matches via its forced-pass clause, so no-match implies iter<3.»

### Behavior-change inventory (contract-violating inputs ONLY; conforming routes unchanged)

1. doc_review + backlog-only echo: T01 (restart) → forced T_PM_FORCE_TERMINATE. **The M2 fix.**
2. express_final + backlog-only echo: T01_EXPRESS (unbounded re-round) → forced T_PM_FORCE_TERMINATE. **The M2 fix.**
3. entry + revision-only (no backlog_approved): previously T70_REV → forced T_PM_FORCE_TERMINATE. A revision request at entry is out-of-context; the YAML's own rationale («routing to tech-docs-writer before architecture exists is worse than re-approving a backlog») supports terminating the violation instead of routing it.
4. express_final + revision-only with express_lane=False (unreachable state in a real run): previously T70_REV → forced T_PM_FORCE_TERMINATE.

Conforming routes verified behavior-unchanged: entry backlog → T01/T01_EXPRESS by express_lane; doc-review revision loop → T70_REV; both-flags doc_review → T70_REV (regression-guard row); terminals → T_PM_COMPLETE; flagless → T_PM_FORCE_TERMINATE; express+revision violation → T_PM_FORCE_TERMINATE express clause (DSL match, unchanged).

### Enforcement surfaces — BOTH (runtime rules + regression model), consistent

- **workflow.yaml (notes/header only, NOT conditions):** rewrite PM CONTEXT + PRIORITY note above T01 (:388-404) as set-based with the three contexts + catch-all; keep the :396 guarantee sentence verbatim (now enforced) and the check-14 priority markers («T01/T01_EXPRESS > T70_REV», «T70_REV > T01/T01_EXPRESS») in the comment blocks above T01/T01_EXPRESS/T70_REV; extend header KEY RULE 1 + the PM decisive-winner block (:163-171, keep marker «PM T01/T01_EXPRESS vs T70_REV — CONTEXT-DEPENDENT»); extend the CATCH-ALL enumeration (:625-672) and header CATCH-ALL COVERAGE (:174-180); add one sentence to `flag_registry.workflow_state.express_lane.rule` (express_final → terminal-only set).
- **templates/fragments/orchestrator_verification_protocol.md** (embedded in run.md/research.md/full.md): Step-2 scoping comment — PM three contexts with explicit sets; fallback comment — PM no-match/stale-echo → force T_PM_FORCE_TERMINATE.
- **templates/fragments/derived_conditions.md:** «Routing effects» paragraph mirrors the registry-rule sentence (keep mirror identical).
- **templates/commands/run.md.tmpl §2a:** one line — after T_EXPRESS_DONE the PM evaluates the terminal-only express_final set; stale backlog echo → documented catch-all.
- **NOT changed:** code_reviewer_context.md (CR-only), GEMINI.md.tmpl (no PM-scoping text; compactness preserved), agents/project-manager.md (agents never evaluate transitions), orchestrate SKILL.md (phase-detection only). Regenerate ×2 zero drift; GEMINI ≡ AGENTS.
- **tests/test_smoke.py:** `CONTEXT_SCOPES["project-manager"]` = the three sets above; `SWEEP_PLAN += ("project-manager", "express_final")`; `_sweep_row` PM no-match branch → documented catch-all selection; check 12 extended with stale-echo/express_final/entry-revision-only rows (expected: catch-all terminal, NEVER T01/T01_EXPRESS) + YAML text needles for the new catch-all documentation; check 7 stays context-free (DSL contract table, by design); `apply_priorities` PM branch unchanged (vestigial belt-and-suspenders — cross-context both-flags can no longer co-match).

### Check-18 partition refinement (extends ADR-007, NOT a weakening)

ADR-007's partition invariant requires pairwise-disjoint context sets. PM terminals are context-independent and legitimately appear in all three sets. Refinement: the disjointness check exempts transition IDs whose YAML `type == "terminal"` (derived — no literals). The invariant «union of context sets == agent's full YAML ID set» and stale/escaped-ID detection are UNCHANGED; any non-terminal overlap still fails. Rationale recorded here so future audits do not re-flag the exemption as a defect.

### Acceptance gates

- Scratch probes: (i) revert PM scoping to priority-only in the scratch smoke model → new check-12 rows MUST FAIL (T01/T01_EXPRESS selected) + check-18 partition FAIL; (ii) route simulation doc_review+backlog-only and express_final+backlog-only → matched=[] → documented catch-all T_PM_FORCE_TERMINATE, no T01/T01_EXPRESS; (iii) remove the catch-all documentation needles from scratch YAML → check-12 text guard FAIL. Evidence in the implementation report.
- Smoke green (20 checks after TSK-025; TSK-026 adds NO new check — extends 12/13/18), 0 zero-match incl. new PM rows, pytest collection == check count, runtime <5 s; generator ×2 zero drift; run.md map ≡ YAML; 45-count claims untouched (grep-verify).

## Consequences

- The :396 guarantee is ENFORCED structurally (set-based), matching the documented «mirrors code-reviewer scoping» design; the unbounded express re-round path is closed.
- Contract-violating PM results now terminate deterministically with a logged violation instead of restarting the pipeline — consistent with TSK-022's forced-terminal precedent and the project's forced-progress philosophy. Trade-off accepted: a single malformed doc-review result ends the workflow (documented, surfaced in the final summary) rather than retrying PM; retry semantics were rejected (option 3) to keep the DSL model complete and the 45-count stable.
- Check 18's terminal exemption is a principled refinement derived from the DSL `type` field; routing-transition partition protection is unchanged.
- Residual (honest): full route-level e2e simulation with counters/reset remains L4 future work; the PM catch-all is an orchestrator RULE (like AP's), not a DSL condition — protected by truth-table rows + documentation needles, the established ADR-004 pattern.
