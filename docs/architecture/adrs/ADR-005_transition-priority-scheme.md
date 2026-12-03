# ADR-005 — Unified transition priority scheme for contract-violating multi-matches

**Date:** 2026-12-03 | **Status:** Accepted | **Task:** TSK-012 (finding M3, fresh audit)

## Context

The audit's programmatic truth tables found five overlap classes where ≥2 transitions fire on contract-violating results with NO documented winner: Phase-2 auditors (VERIFY+PASS both flags), CTE (T51_3+T51_6 / T_EXPRESS_DONE), PA (T52_3+T52_6), AP (T12*+T13 when no_specialized_audits_needed coexists with audit-needed flags), PM (T01+T70_REV routing+routing). Existing precedent: CR has explicit priorities (T43_TEST > T43_PERF > T43 > T45a/b, :573–599), code-implementer has SEC>UI>DATA>TEST>PERF>T34 (:993–997), PM has terminal-preference (:836–845). Without a rule, an LLM orchestrator routes nondeterministically — worst case launching a fix loop and a forward branch simultaneously.

## Options considered

1. **Rewrite conditions to be strictly disjoint** (add NOT-clauses everywhere). Rejected: bloats every condition, obscures the happy path, and cannot express context-dependent choices (PM phase) or state-dependent choices (AP audits) at all.
2. **YAML-order first-match.** Rejected: contradicts parallel_start (T45a+T45b must fire together) and the existing most-specific-flag-wins CR rule; YAML order is not semantic.
3. **One unified documented rule + per-pair notes (CHOSEN).** Extends the proven CR/CI comment pattern; zero condition changes except the separately-decided express guard (TSK-013).

## Decision

Header KEY RULES gain a single TRANSITION PRIORITY rule, applied ONLY on contract-violating multi-match (conforming results fire exactly one transition or the documented parallel set):

1. **Context scoping first** — incoming transition selects the evaluation set (CR app/infra; auditors Phase 1/2; PM backlog vs doc-review).
2. **Terminal beats routing** (existing PM note, unchanged, highest).
3. **Loop beats forward at iter<3** (fix-first); at iter>=3 forced-forward wins.
4. **parallel_start sets fire together** — priority never splits T45a+T45b or the requested T12a/b/c subset.
5. Every priority application is logged as a contract violation.

Decisive winners: `T_*_VERIFY > T_*_PASS` (iter<3); `T51_3 > T51_6` and `T51_3 > T_EXPRESS_DONE` (express bug-fix loop stays inside the express route); `T52_3 > T52_6`; `T12* > T13` when any audit-needed flag is true AND NOT all_audits_complete (audits-first; after aggregation the existing NOT-all_audits_complete guard disables T12*).

**PM T01 vs T70_REV — context-dependent** (mirrors CR scoping): entry launch → backlog phase, T01/T01_EXPRESS win; incoming T70 → doc-review phase, T70_REV wins; incoming T_EXPRESS_DONE → express final, terminal preference applies and T70_REV is disabled by the TSK-013 `NOT express_lane` guard. Rationale: routing to tech-docs before architecture exists (initial-phase violation) is worse than re-approving a backlog; in doc-review phase a stale backlog_approved echo must not restart the pipeline.

Each winner is documented as a comment next to BOTH affected transitions + a header note; smoke truth tables assert the winner and the note presence (mutation probe: removing a note/guard FAILs).

## Consequences

- Deterministic routing on every violation path; exactly-one-fires invariant preserved for conforming results.
- No new transitions, no condition rewrites (except TSK-013's express guard, which is completeness-driven, not priority-driven).
- The rule is orchestrator-owned (comments/header), consistent with the core convention "orchestrator owns ALL transition logic" (system-architecture.md:8); agents are unaffected.
