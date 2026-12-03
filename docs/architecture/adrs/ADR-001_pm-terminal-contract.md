# ADR-001 — PM terminal contract routes on `workflow_complete`

**Date:** 2026-12-03 | **Status:** Accepted | **Task:** TSK-003 (finding M2)

## Context

`T_PM_COMPLETE` required `documentation_complete OR documentation_iteration >= 3`, but PM never emits `documentation_complete` (flag belongs to tech-docs-writer; `agents/project-manager.md:176`). PM's actual final result carries only `workflow_complete: true`. Consequence: normal completion (iter<3) fell into `T_PM_FORCE_TERMINATE` ("log as protocol error"), and express-lane finals fired NO transition (FORCE_TERMINATE required `NOT express_lane`). The happy path was classified as a contract violation; the terminal branch was logically broken though not deadlocking.

## Options considered

1. **Evaluate `documentation_complete` from accumulated workflow state (TDW's T70 result).** Rejected: contradicts the Condition Evaluation Map rule "evaluate conditions against the current agent's JSON result"; introduces hidden state dependency into PM routing and a second source of truth for the same fact.
2. **Add a new PM flag `documentation_approved` and route on it.** Rejected: invents a second terminal flag alongside the already-contracted `workflow_complete` (PM agent doc, workflow_completion fragment, GEMINI.md rule 9 all use it); larger contract change, more surfaces to sync.
3. **Route `T_PM_COMPLETE` on `workflow_complete OR documentation_iteration >= 3`; make `T_PM_FORCE_TERMINATE` a true catch-all.** CHOSEN (PM-prescribed direction, refined here). Minimal: uses the flag PM already emits; the iter≥3 clause preserves the original deadlock guard (PM emitting `documentation_needs_revision` at iter≥3 must still terminate); dropping `NOT express_lane` closes the express gap; dropping dead `NOT documentation_complete` removes noise; adding `AND documentation_iteration < 3` to FORCE_TERMINATE keeps exactly-one-fires with the iter≥3 clause.

## Decision

- `T_PM_COMPLETE`: `workflow_complete OR documentation_iteration >= 3`
- `T_PM_FORCE_TERMINATE`: `NOT backlog_approved AND NOT workflow_complete AND NOT documentation_needs_revision AND documentation_iteration < 3`
- `workflow_complete` reclassified from informational to routing flag (header note updated).
- Terminal-priority note: contract-violating multi-flag results prefer the terminal transition.
- Full truth table (8 rows, all 5 PM outgoing transitions): `implementation-plan.md` §5.2.

## Consequences

- Normal AND express-lane finals terminate via an explicit `_terminal` transition; force-terminate again means only "protocol error".
- Flag-less PM results at iter≥3 terminate via T_PM_COMPLETE (forced progress) instead of FORCE_TERMINATE — documented in the transition note.
- Header ASCII map, PM agent note, transition comments, `agents/project-manager.md` Phase 7, and `workflow_completion.md` fragment synced; run.md map regenerates automatically. Transition count unchanged (45).
- Guarded permanently by smoke-test check 7 (truth-table simulation).
