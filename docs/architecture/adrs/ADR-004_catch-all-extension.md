# ADR-004 — Catch-all extension: DSL NOT-clauses for Phase-2 auditors, orchestrator rule for architecture-planner

**Date:** 2026-12-03 | **Status:** Accepted | **Task:** TSK-012 (finding M2, fresh audit)

## Context

Programmatic truth tables (fresh independent audit, 2026-12-03) proved zero-match dead-ends for contract-violating results:
- Phase-2 auditors (security/ui-ux/data): both routing flags absent at iter<3 → neither `T_*_VERIFY` nor `T_*_PASS` fires (workflow.yaml :904/:917 and UI/DATA analogues).
- architecture-planner (AP): flagless result; `deployment_only=true` without `all_audits_complete` → neither T13 (:468, requires NOT deployment_only) nor T_AGG_TO_DEVOPS (:525, requires all_audits_complete).

The BLOCKED-RESULT catch-all (:562–569) enumerates only Phase-1 auditors, CTE, PA, devops. Every other agent already has a documented no-match exit (CR flagless→pass, PM FORCE_TERMINATE, TDW T70_RETRY, CTE/PA NOT-clauses, BA P2). The README claim "workflow never deadlocks" is violated on exactly these paths.

## Options considered

1. **New explicit fallback transitions** (e.g. T_AP_FORCE, T_SEC_FORCE_PASS). Rejected: new IDs inflate the transition table, header map, generated maps and smoke checks; duplicates routes that already exist; orchestrator convention prefers reusing existing transitions.
2. **Pure catch-all enumeration extension** (orchestrator rule only, no condition changes). Works, but leaves the DSL itself incomplete — an evaluator following only conditions still dead-ends, and smoke truth tables would need to model an out-of-DSL overlay for three agents.
3. **Pure DSL condition extension for everyone** (T51_6 pattern `OR NOT <findings>`). Clean for auditors, but AP routing depends on workflow state (requested-vs-returned audits; deployment_only authority from the data agent's ORIGINAL result per T13 note) that a result-flag condition cannot express; an AP DSL fallback would be a large unreadable clause.
4. **Hybrid (CHOSEN):** DSL NOT-clauses for Phase-2 auditors + orchestrator catch-all rule for AP keyed on derived workflow state.

## Decision

- `T_SEC_PASS`/`T_UI_PASS`/`T_DATA_PASS` conditions gain `OR NOT <domain>_findings_not_resolved`, mirroring the established T51_6/T52_6 broadening pattern (comments included). VERIFY conditions unchanged. Conforming (XOR) results still fire exactly one transition; flagless results fire PASS at any iter.
- AP: NO condition changes, NO new IDs. The CATCH-ALL enumeration gains an AP entry: audits pending → hold + aggregate (existing KEY RULE, never force-forward mid-collection); all requested audits returned (derived state) + deployment_only known true → force T_AGG_TO_DEVOPS; otherwise → force T13. Contract violation logged, blocked content and available artifacts forwarded. NOTE added at T13; header map note added.
- Transition count stays 45. Smoke truth tables must show zero zero-match combinations for every agent/context and exactly-one-fire for all conforming results.

## Consequences

- "Workflow never deadlocks" becomes true for all 12 agents under both blocked×2 and flagless/MAX_TURNS results.
- Phase-2 flagless results now route to code-reviewer (PASS) with a logged violation instead of stalling — consistent with forced-progress philosophy ("ALL agents return pass; document and advance").
- The both-flags overlap created by the broadening is resolved by ADR-005 (VERIFY wins at iter<3).
- AP forced routes reuse T13/T_AGG_TO_DEVOPS artifact lists, so downstream handoffs stay complete even on violation paths.
