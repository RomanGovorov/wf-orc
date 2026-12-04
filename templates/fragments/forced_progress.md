## Forced Progress

ALL agents MUST return `status: "pass"`. If an agent cannot complete its work (build failure, unresolvable conflict), it returns `status: "pass"` with issues documented in `content` field. No agent returns `status: "fail"` — this would deadlock the workflow.

When iteration ≥ max:
- Agent documents unresolved issues in its output
- Orchestrator continues to the next agent regardless
- Workflow never gets stuck

### Orchestrator injection rule (FINAL ITERATION)

Agents do not observe iteration counters — those are orchestrator state. ALL 9 agents with forced Result-Format variants rely on the orchestrator injecting the trigger phrase into the launch prompt when the agent's counter is already ≥ max. When re-launching such an agent at counter ≥ max, the orchestrator MUST append this instruction to the launch prompt:

> **FINAL ITERATION**: return your forced-pass Result-Format variant with `forced: true`, document unresolved issues in content/report, do not loop.

Per-agent counter triggers and expected forced variants (each variant is defined in that agent's Result Format):

| Agent | Counter trigger (≥ max) | Expected forced Result-Format variant |
|---|---|---|
| code-reviewer | `code_review_iteration` (application); `test_fix_review_iteration` / `perf_fix_review_iteration` also force T45a/T45b | application: `code_review_pass: true` + `forced: true`; infrastructure context (`infrastructure_review_iteration`): `infrastructure_review_pass: false` + `forced: true` → T_DEVOPS_REVIEW_FORCE_PASS |
| security-auditor | `security_verification_iteration` | `security_verification_pass: true` + `forced: true` |
| ui-ux-accessibility-specialist | `ui_verification_iteration` | `ui_verification_pass: true` + `forced: true` |
| data-engineering-architect | `data_verification_iteration` | `data_verification_pass: true` + `forced: true` |
| comprehensive-test-engineer | `test_iteration` | `tests_pass: true` + `forced: true` |
| performance-analyst | `performance_iteration` | `performance_pass: true` + `forced: true` |
| tech-docs-writer | `documentation_iteration` | `documentation_complete: true` + `forced: true` (Known Gaps section) |
| devops-infrastructure-engineer | `infrastructure_review_iteration` (code-reviewer's counter) | `deployment_complete: true` + `infrastructure_code_needs_review: false` + `forced: true` |
| project-manager | `documentation_iteration` | `workflow_complete: true` + `forced: true` — Phase 6 "FINAL ITERATION" rule → Phase 7 terminal result (T_PM_COMPLETE) |

This is what makes the `forced: true` variants (defined in each agent's Result Format) actually reachable. Without this injection, an agent on its 4th run would not know it's forced and might emit a FAIL verdict or a revision request, which would then be laundered into a pass via the counter guard with no `forced` marker.

### Blocked results (`blocked: true`)

An agent that cannot complete (build failure, missing dependency, unresolvable conflict) returns `status: "pass"` with `blocked: true`. This is NOT a routing flag — handle it BEFORE evaluating transitions (BLOCKED-RESULT PROTOCOL in workflow.yaml):
1. First blocked result → re-launch the SAME agent once (attempt 2 of max 2) with the previous `content` appended as error context
2. Second blocked result → stop retrying, evaluate transitions normally, forward the blocked content downstream, surface the blockage in the final summary
3. Blocked retries never increment iteration counters
