# ADR-007 — Smoke routing-model coverage completeness + YAML-derived parallel sets

**Date:** 2026-12-04 | **Status:** Accepted | **Task:** TSK-021 (independent audit 2026-12-04, finding M2)
**Extends:** ADR-003 (smoke-test design), ADR-006 (flag registry + header mirror). Does not supersede them.

## Context

The smoke routing model hardcoded its context sets: `CONTEXT_SCOPES` (tests/test_smoke.py:567 at baseline `edf4555`) and `PARALLEL_SETS` (:588 — a dead literal, unused by any check; the split guard hardcoded `{"T45a","T45b"}` inline in `_sweep_row`). The 2026-12-04 independent audit proved a blind spot on a scratch copy: a NEW transition `T43_NEW` (from code-reviewer, verbatim duplicate of T43's condition, type loop) with a synced header mirror row and regenerated commands passed **17/17** — no truth table evaluated it, because scoped agents' evaluation sets are literals. Check 1's generation-drift insurance disappears after legitimate regeneration. The existing 45 transitions are fully covered (audit independent sweep); the gap is protection for FUTURE transitions.

**Factual correction (verified at planning time, binding for future waves):** the audit recommendation and the PM task premise assumed `T12a/b/c` carry `type: parallel_start`. They do NOT — all three are `type: conditional` in workflow.yaml; only T45a/T45b are `parallel_start` (exactly 2 occurrences). The header PER-AGENT note («T12a/b/c are parallel_start — launch ALL requested audits simultaneously») and KEY RULE 4 document the parallel-set SEMANTICS, but the DSL `type` field encodes a real distinction: `parallel_start` = full-set co-firing (T45a/T45b always fire together), `conditional` T12* = flag-gated SUBSET co-firing (only requested audits match; a partial match is legitimate, not a split).

## Options considered

1. **Full derivation of CONTEXT_SCOPES from YAML incoming-transition semantics.** Rejected for this wave: audit §9.2 explicitly permits the completeness-check approach; full derivation re-models phase/context detection inside the test (duplicate orchestrator logic, higher turn cost and false-positive risk). Remains optional future work.
2. **Coverage-completeness check reusing the existing enumerations.** CHOSEN. Every `transitions[].id` must be evaluated by at least one truth-table mechanism; the evaluated set is built from the SAME mechanisms the tables use (sweep plan + `scoped_transitions`, BA from-enumeration) — no second hardcoded list.
3. **PARALLEL_SETS: pure `type: parallel_start` grouping.** Insufficient alone — cannot reproduce the T12 audit set (factual correction above).
4. **Change T12a/b/c DSL `type` → `parallel_start` to make grouping uniform.** Rejected: (a) outside TSK-021's approved file scope (tests + README); (b) erases the meaningful full-set vs subset distinction — a naive split guard on T12* would false-positive on legitimate requested-subset results; (c) workflow.yaml is the single source of truth — the test model derives from the DSL, never the reverse.
5. **Hybrid derivation: parallel_start grouping + audit subset from documented phase semantics.** CHOSEN. The audit subset = architecture-planner transitions whose `to` is a Phase-1 auditor, where Phase-1 auditors are the `from`-agents of `phase: initial_audit_collect` transitions (T23a/b/c). Pure YAML fields, no literals, DSL untouched.

## Decision

- **Check 18 «routing-model coverage completeness»** (appended; checks 1–17 keep their numbers), three runtime-derived invariants:
  1. *Coverage:* all transition IDs ∈ union of `scoped_transitions` over the shared `SWEEP_PLAN` (extracted verbatim from check 13's local `plan` — single source) ∪ BA transitions (`from == "business-analyst"`, check 17's enumeration). Membership ≡ evaluation: the sweep evaluates every scoped transition on every flag combo; PM/BA tables evaluate all their transitions.
  2. *Partition:* for each scoped agent, the union of its `CONTEXT_SCOPES` context sets equals its full YAML transition-ID set (catches new escaped IDs AND stale literal IDs); context sets pairwise disjoint.
  3. *Agent completeness:* SWEEP_PLAN agents ∪ {business-analyst} == all `from`-agents in transitions[].
  Uncovered/stale/overlapping IDs → loud FAIL naming them. Root-parameterized like every check (scratch-copy testability, ADR-003); pure set ops, runtime negligible (ADR-006 <5s budget preserved).
- **`derive_parallel_sets(workflow)`** replaces the dead `PARALLEL_SETS` literal: returns `parallel_start` groups by `from` (full-set co-firing) + the AP→Phase-1-auditor audit subset (flag-gated co-firing). Flat form equals the old literal `[("T45a","T45b"),("T12a","T12b","T12c")]` — equivalence verified at development time on HEAD, then the literal removed.
- **Wiring:** the derived code-reviewer co-fire set replaces the hardcoded `{"T45a","T45b"}` in `_sweep_row`'s PARALLEL-SET SPLIT guard (behavior identical on current YAML; guard now extends to future `parallel_start` sets). NO split guard on the audit subset (subset semantics). `apply_priorities` priority tuples and the `T_EXPRESS_TEST` overlap guard remain documented priority-model literals (guarded by check 14 notes) — deriving them is option 1's territory.
- **Acceptance gate:** the T43_NEW mutation probe (scratch copy + mirror + regen) must FAIL via check 18. Planning-time PoC reproduced the 17/17 blind spot and confirmed the design catches it (`uncovered: ['T43_NEW']`, partition FAIL).
- **Claims sync:** README «17 checks» → 18 (the only live count claim; outside GENERATED markers). Historical surfaces (RELEASE-0.6.7.md, prior plans/ADRs) immutable.

## Consequences

- Any future transition that escapes the smoke model fails loudly at the gate instead of passing silently — the M2 defect class is closed for scoped agents (code-reviewer, auditors) and for new agents; unscoped-agent transitions are already evaluated by the sweep and constrained by the dedicated exactly-one truth tables.
- `CONTEXT_SCOPES` literals remain, but are now guarded by the partition invariant: they can no longer silently diverge from the DSL in either direction.
- The T12 `type: conditional` factual correction is recorded in tracked history — future audits/PMs must not repeat the «T12a/b/c are parallel_start» premise. The header prose terminology looseness pre-exists and is deliberately untouched (docs-only, out of wave scope).
- **Residual gaps (honest, future work):** unscoped agents without dedicated truth tables (devops, tech-docs-writer) get evaluation but not overlap detection from the sweep (multi-match is priority-resolved, not flagged); full CONTEXT_SCOPES derivation (option 1) remains optional; audit §9.4 backlog ideas (artifact-path contract test, CI gate, token-budget baseline, frontmatter/manifest automation) are not addressed by this wave.
- No new dependencies; no DSL/condition changes; generator surfaces unaffected (check 18 lives only in tests/test_smoke.py).
