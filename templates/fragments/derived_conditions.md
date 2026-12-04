## Derived Conditions (Computed by Orchestrator)

Some transition conditions are **derived** — they are not directly returned by agents but computed by the orchestrator based on workflow state.

**State-merge rule (mirror of the workflow.yaml header CONDITION EVALUATION RULES):** conditions are evaluated against the agent's result flags MERGED with:
- DERIVED flags computed by the orchestrator from workflow state (`no_fix_flags_present`, `all_audits_complete` — see `flag_registry.derived`);
- WORKFLOW-STATE flags that persist across agents (`express_lane` — see below and `flag_registry.workflow_state`).

### `no_fix_flags_present`

**Definition:** True when none of the fix completion flags are set in code-implementer's result.

**Evaluation Logic:**
```python
no_fix_flags_present = NOT (
    security_fixes_complete
    OR ui_fixes_complete
    OR data_fixes_complete
    OR test_fixes_complete
    OR perf_fixes_complete
)
```

**Use Case:** Used in T34 transition (standard pass from code-implementer to code-reviewer).

**Exception:** `blocked: true` excludes T34 — handle the BLOCKED-RESULT PROTOCOL (workflow.yaml) BEFORE evaluating transitions.

### `all_audits_complete`

**Definition:** True when all requested Phase 1 audits have returned to architecture-planner for aggregation. A data audit that returned `deployment_only: true` counts as returned (T23c fires for any Phase 1 outcome).

**Evaluation Logic:**
```python
all_audits_complete = (
    (security_audit_not_requested OR security_auditor_returned)
    AND (ui_audit_not_requested OR ui_ux_specialist_returned)
    AND (data_audit_not_requested OR data_engineer_returned)
)
```

**Use Case:** Used in T13 (implementation path) and T_AGG_TO_DEVOPS (deployment_only path) after all requested Phase 1 audits return to architecture-planner — the single aggregation point.

### `express_lane` (workflow state)

**Definition:** Persistent workflow-state flag — emitted ONCE by project-manager at T01_EXPRESS and kept in orchestrator state for the rest of the run. No agent echoes it; the orchestrator merges it into condition evaluation.

**Merge rule (verbatim from the workflow.yaml header, L3):**

> WORKFLOW-STATE flags that persist across agents (L3): express_lane is emitted by project-manager ONCE at T01_EXPRESS (see its note), persists in orchestrator state for the rest of the run, and is MERGED into the evaluation of T45a/T45b and T_EXPRESS_TEST (code-reviewer), T51_6 and T_EXPRESS_DONE (comprehensive-test-engineer), and the PM doc-review transitions T70_REV / T_PM_FORCE_TERMINATE — even though those agents never echo the flag themselves. See flag_registry.workflow_state (machine-readable merge rule).

**Routing effects (mirror of `flag_registry.workflow_state.express_lane.rule`):** selects the PM express route (T01_EXPRESS) and the express final (T_EXPRESS_DONE → project-manager); disables T70_REV in express (`NOT express_lane` guard — express skips tech-docs-writer) and enables the T_PM_FORCE_TERMINATE express clause, which covers the express + documentation_needs_revision + iter<3 violation (completeness pairing, L4). In the express_final PM context (incoming T_EXPRESS_DONE) the evaluation set is terminal-only — T01_EXPRESS cannot re-fire (set-based scoping, ADR-009).

### Informational flags (not used for routing)

Carried in results for logging/context only — NO transition condition consumes them (mirror of the workflow.yaml INFORMATIONAL FLAGS block; machine-readable registry: `flag_registry.informational`):

| Flag | Emitted by |
|---|---|
| `verification_pass_only` | code-reviewer |
| `forced` | various agents (FINAL ITERATION injection — see Forced Progress) |
| `blocked` | any agent (handled by the BLOCKED-RESULT PROTOCOL pre-route) |
| `research_complete` | architecture-planner (research workflow end) |
| `source` | code-reviewer |
| `deployment_complete` | devops-infrastructure-engineer (T67 is deliberately broad) |
| `diagnostic_complete` | code-reviewer (research-diagnose command end) |
