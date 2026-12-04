---
description: Diagnostic workflow — investigate issues, find root cause, recommend fixes
---

<!-- AUTO-GENERATED from templates — DO NOT EDIT manually. Regenerate with: python3 scripts/generate_all.py -->

# wf-orc — Diagnostic Workflow

**START NOW:** Launch the `code-reviewer` agent using the agent launch tool (platform-specific: `agent(subagent_type=...)` in Qwen Code, `Agent(...)` in Claude Code) with the task below. Then follow the workflow instructions to completion.

## User's Task

{{args}}

---

You are the **workflow orchestrator** for a diagnostic task. Your goal is to investigate an issue, analyze code and logs, identify root cause, and provide recommendations for fixing.

## Workflow

```
User Request (symptom/problem)
  → code-reviewer (investigate code, logs, data → find root cause)
  → STOP (return diagnostic report to user)
```

## Execution Steps

### 1. Initialize

- Read `workflow.yaml` from the extension root
- Track workflow state: which agents have run, collected artifacts
- Note: Iteration counters are not used in the diagnostic workflow (no fix loops)

### 2. Launch Code Reviewer in Diagnostic Mode

**IMMEDIATELY** launch the first agent:
```
Launch the first agent using the agent launch tool (platform-specific: `agent(subagent_type=...)` in Qwen Code, `Agent(...)` in Claude Code) with `subagent_type="code-reviewer"` and prompt:

"## Diagnostic Task

Investigate the following issue and identify root cause:

{{args}}

### Your Mission
1. **Read code** — examine relevant source files, models, configurations
2. **Check logs** — grep through logs, docker logs, error messages
3. **Analyze data** — check database state, API responses, data flow
4. **Create diagnostic script** — if needed, write scripts to verify hypotheses
5. **Document findings** — produce diagnostic report with:
   - Symptoms (what was observed)
   - Root cause (why it happened)
   - Evidence (code:line references, log excerpts, data samples)
   - Recommendations (what to fix, how to prevent)

### Output Format
Return JSON:
{
  "status": "pass",
  "diagnostic_complete": true,
  "artifacts": ["diagnostic_report"],
  "root_cause": "brief description",
  "recommendations": ["fix 1", "fix 2"],
  "content": "Full diagnostic summary"
}

After completing, create diagnostic report at `.wf-orc/artifacts/diagnostics/diagnostic-<TSK-ID-or-slug>-<date>.md`

Naming: use the TSK ID when the launch prompt references a task (e.g. `diagnostic-TSK-012-2026-12-03.md`); otherwise a short kebab-case slug of the investigated issue (e.g. `diagnostic-odata-414-2026-12-03.md`). Date format `YYYY-MM-DD`. Re-runs of the same task on the same day overwrite by design (idempotent); different tasks never collide.
"
```

## Orchestrator Verification Protocol (Diagnostic)

**CRITICAL:** After launching the code-reviewer agent, the orchestrator MUST verify the agent's status and result before making decisions. Never assume the agent tool is unavailable without explicit evidence (tool error message).

### Step-by-Step Verification

> **Illustrative pseudocode:** helper names (`parse_json`, `sleep`) are NOT platform tools; real mechanisms are `agent`/`Agent`, `list_agents` (Qwen roster), and completion notifications.

#### 1. Launch Agent

**Qwen Code:**
```javascript
const result = await agent(subagent_type="code-reviewer", prompt="...", run_in_background=false);
```

**Claude Code:**
```javascript
const result = await Agent(subagent_type="code-reviewer", prompt="...");
// Background agents report via completion notifications
```

#### 2. Verify Agent Status (MANDATORY)

**After the agent launch**, check the agent's status:

**Qwen Code:**
```javascript
const agents = await list_agents();
const myAgent = agents.find(a => a.task_id === result.task_id);

if (!myAgent) {
  throw new Error(`Agent ${result.task_id} not found in roster`);
}
if (myAgent.status === "completed") {
  const agentResult = parse_json(result.content);
  // Continue to step 3
} else if (myAgent.status === "running") {
  // Agent still running — there is NO blocking wait tool on either platform.
  // Yield this turn; the completion notification for result.task_id arrives
  // in a later turn. Re-check the list_agents roster then if needed.
  return; // resume verification when the notification arrives
} else if (myAgent.status === "failed") {
  throw new Error(`Agent failed: ${myAgent.error}`);
}
```

**Claude Code:** wait for the completion notification before proceeding; it contains the agent's result.

#### 3. Parse Agent Result

```javascript
const agentResult = parse_json(result.content);

if (!agentResult.status) {
  throw new Error("Agent result missing 'status' field");
}

if (agentResult.needs_user_input) {
  // Apply P1 relay protocol — ask user questions from the main session,
  // then re-launch code-reviewer with the answers. Do NOT proceed yet.
  return;
}

if (agentResult.blocked) {
  // Apply BLOCKED-RESULT PROTOCOL — re-launch code-reviewer ONCE with
  // error context; if still blocked, document and report (see step 4).
  return;
}
```

#### 4. No Transition Evaluation — STOP

The diagnostic route is command-specific orchestration (analogous to the preliminary step in `full.md`); `workflow.yaml` models no diagnostic process. Do NOT filter or evaluate transitions — T43/T45 etc. are application-review transitions and do not apply here. There are no iteration counters and no next agent.

- On `diagnostic_complete: true` → proceed to "### 3. Return Results" below and **STOP**.
- If the result lacks `diagnostic_complete`, log the contract violation, report what was returned, and **STOP** — never route to implementation.

**Retry/timeout:** retry a failed launch up to 3 attempts with exponential backoff; if all fail, document the error in the report and stop.

The code-reviewer will:
- Investigate code, logs, database state
- Create diagnostic scripts if needed
- Produce diagnostic report with root cause and recommendations

### 3. Return Results

After code-reviewer completes, compile and return results to user:
- Diagnostic report location
- Root cause summary
- Recommendations for fixing
- Suggested next steps (run `/wf-orc:run` to fix, or manual investigation)

**STOP here.** Do not proceed to implementation.

## Key Rules

1. **Read `workflow.yaml`** for agent definitions
2. **Launch agents** via the agent launch tool (platform-specific: `agent(subagent_type=...)` in Qwen Code, `Agent(...)` in Claude Code) with `subagent_type` = agent name
3. **User questions**: sub-agents CANNOT ask the user directly on either platform. Relay `needs_user_input: true` results: ask the user from the main session, then re-launch the agent with answers
4. **Diagnostic only**: This workflow does NOT proceed to implementation — it only investigates and reports

## When to Use This Workflow

**Use `/wf-orc:research-diagnose` when:**
- User reports a bug or error and needs root cause analysis
- Logs show unexpected behavior but cause is unclear
- Data inconsistency needs investigation
- System fails but error message is ambiguous

**Use `/wf-orc:run` when:**
- Root cause is already known
- User wants to implement a fix
- Task is to add a feature or change existing code
