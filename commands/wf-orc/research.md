---
description: Research workflow — gather requirements, create TZ, estimate costs
---

<!-- AUTO-GENERATED from templates — DO NOT EDIT manually. Regenerate with: python3 scripts/generate_all.py -->

# wf-orc — Research Workflow

**START NOW:** Launch the `business-analyst` agent using the agent launch tool (platform-specific: `agent(subagent_type=...)` in Qwen Code, `Agent(...)` in Claude Code) with the task below. Then follow the workflow instructions to completion.

## User's Task

{{args}}

---

You are the **workflow orchestrator** for a research task. Your goal is to gather requirements, create a technical specification (TZ), design preliminary architecture, and estimate costs.

## Workflow

```
User Request
  → business-analyst (requirements gathering, TZ creation)
  → architecture-planner (preliminary architecture, cost estimation)
  → STOP (return results to user)
```

## Execution Steps

### 1. Initialize

- Read `workflow.yaml` from the extension root
- Track workflow state: which agents have run, collected artifacts
- Note: Iteration counters are not used in the research workflow (no fix loops)

### 2. Start with Business Analyst

**IMMEDIATELY** launch the first agent:
```
Launch the first agent using the agent launch tool (platform-specific: `agent(subagent_type=...)` in Qwen Code, `Agent(...)` in Claude Code) with `subagent_type="business-analyst"` and the user's task as prompt.
```

## Orchestrator Verification Protocol

**CRITICAL:** After launching ANY agent, the orchestrator MUST verify the agent's status and result before making decisions. Never assume the agent tool is unavailable without explicit evidence.

> **Illustrative pseudocode:** the JavaScript blocks describe control flow, not literal API calls. Helper names (`parse_json`, `sleep`, `apply_context_scoping`, `evaluate_condition`, `apply_priorities`, `launch`, `buildPrompt`) are NOT platform tools. Real platform mechanisms referenced: `agent`/`Agent` (launch), `list_agents` (Qwen roster), completion notifications (both platforms — waiting is notification-driven, never a tool call).

### Step-by-Step Verification

#### 1. Launch Agent

**Qwen Code:**
```javascript
const result = await agent(subagent_type="project-manager", prompt="...", run_in_background=false);
```

**Claude Code:**
```javascript
const result = await Agent(subagent_type="project-manager", prompt="...");
// Background agents report via completion notifications
```

#### 2. Verify Agent Status (MANDATORY)

**After EVERY agent launch**, check the agent's status:

**Qwen Code:**
```javascript
// Check agent roster
const agents = await list_agents();
const myAgent = agents.find(a => a.task_id === result.task_id);

if (!myAgent) {
  // Agent not found in roster — this is an error
  throw new Error(`Agent ${result.task_id} not found in roster`);
}

// Verify completion
if (myAgent.status === "completed") {
  // Agent completed successfully — parse result
  const agentResult = parse_json(result.content);
  // Continue workflow based on agentResult
} else if (myAgent.status === "running") {
  // Agent still running — there is NO blocking wait tool on either platform.
  // Yield this turn; the completion notification for result.task_id arrives
  // in a later turn. Re-check the list_agents roster then if needed.
  return; // resume verification when the notification arrives
} else if (myAgent.status === "failed") {
  // Agent failed — handle error
  throw new Error(`Agent failed: ${myAgent.error}`);
}
```

**Claude Code:**
```javascript
// Background agents report via completion notifications
// Wait for notification before proceeding
// The notification contains the agent's result
```

#### 3. Parse Agent Result

**Extract JSON from agent's output:**

```javascript
// Agent returns JSON in content field
const agentResult = parse_json(result.content);

// Verify required fields
if (!agentResult.status) {
  throw new Error("Agent result missing 'status' field");
}

// Check for special flags
if (agentResult.needs_user_input) {
  // Apply P1 relay protocol — ask user questions
  // Do NOT evaluate transitions yet
  return;
}

if (agentResult.blocked) {
  // Apply BLOCKED-RESULT PROTOCOL
  // Retry once with error context, then force forward
  return;
}
```

#### 4. Evaluate Transitions

**Only after verifying agent status and parsing result.** The authoritative rules live in the workflow.yaml header — CONDITION EVALUATION RULES (state merge), TRANSITION PRIORITY (M3, ADR-005) and CATCH-ALL COVERAGE (M2, ADR-004). The pseudocode below implements them; on any conflict, workflow.yaml wins.

```javascript
// 1. Collect ALL outgoing transitions of the current agent
const candidates = workflow_yaml.transitions.filter(t => t.from === currentAgent);

// 2. Context scoping FIRST — incoming transition decides the evaluation set:
//    code-reviewer: application (T34/T_CODE_TO_*/T_*_PASS) → T43*/T45a/b/T_EXPRESS_TEST only;
//                   infrastructure (T_DEVOPS_REVIEW) → T_DEVOPS_REVIEW_* only.
//    auditors: Phase 1 (incoming T12a/b/c) → T23a/b/c; Phase 2 (incoming T_CODE_TO_SEC/UI/DATA) → T_*_VERIFY/PASS.
//    PM (set-based, ADR-009): entry launch → {T01, T01_EXPRESS, T_PM_COMPLETE, T_PM_FORCE_TERMINATE};
//        incoming T70 (doc_review) → {T70_REV, T_PM_COMPLETE, T_PM_FORCE_TERMINATE};
//        incoming T_EXPRESS_DONE (express_final) → {T_PM_COMPLETE, T_PM_FORCE_TERMINATE} (terminal-only).
//        T01/T01_EXPRESS evaluated ONLY at entry — a stale backlog_approved echo cannot restart the pipeline.
const scoped = apply_context_scoping(candidates, incomingTransition);

// 3. Evaluate against result flags MERGED with derived flags (no_fix_flags_present,
//    all_audits_complete) and workflow state (express_lane) — see derived_conditions fragment.
const matched = scoped.filter(t => evaluate_condition(t.condition, mergedFlags, counters));

// 4. Contract-violating multi-match → apply documented priorities (workflow.yaml KEY RULES):
//    terminal > routing; loop > forward at iter<3; parallel_start sets stay together.
const selected = apply_priorities(matched);   // e.g. T43_TEST > T43_PERF > T43 > T45a/b

// 5. Launch the FULL selected set — no first-match break.
//    parallel_start (T45a+T45b) → launch ALL targets together (background), join before devops.
for (const t of selected) launch(t.to, buildPrompt(t));

// If matched is EMPTY → documented fallbacks: BLOCKED-RESULT catch-all (workflow.yaml),
// CR flagless→code_review_pass, BA P2 task_type inference,
// PM no-match/stale-echo → force T_PM_FORCE_TERMINATE (log violation, preserve content, never restart),
// TDW T70_RETRY, CTE/PA/Phase-2 NOT-clauses, AP catch-all. Never dead-end.
```

A contract-conformant result fires exactly ONE transition (or the documented parallel set). Priorities are decisive only on contract violations and MUST be logged.

### Common Mistakes to Avoid

❌ **WRONG:** "Project-manager недоступен" (без проверки статуса)  
✅ **RIGHT:** Проверить `list_agents()` → найти agent → проверить `status`

❌ **WRONG:** "Workflow не работает" (после одного неудачного вызова)  
✅ **RIGHT:** Retry 3 раза с exponential backoff → если все failed → задокументировать и продолжить

❌ **WRONG:** Работать напрямую, пропуская workflow  
✅ **RIGHT:** Всегда следовать workflow — даже если задача кажется простой

### Timeout and Retry Logic

**If agent does not return within expected time:**

```javascript
async function launchAgentWithRetry(agentType, prompt, maxRetries = 3) {
  for (let attempt = 1; attempt <= maxRetries; attempt++) {
    try {
      const result = await agent(subagent_type=agentType, prompt=prompt);
      
      // Verify status
      const agents = await list_agents();
      const myAgent = agents.find(a => a.task_id === result.task_id);
      
      if (myAgent && myAgent.status === "completed") {
        return result; // Success
      }
      
      if (myAgent && myAgent.status === "failed") {
        throw new Error(`Agent failed: ${myAgent.error}`);
      }
      
    } catch (error) {
      console.error(`Attempt ${attempt} failed:`, error);
      
      if (attempt === maxRetries) {
        // Document error and continue workflow
        return {
          status: "pass",
          blocked: true,
          error: `Agent ${agentType} failed after ${maxRetries} attempts: ${error.message}`
        };
      }
      
      // Exponential backoff: 1s, 2s, 4s
      await sleep(1000 * 2 ** (attempt - 1));
    }
  }
}
```

### Diagnostic Commands

**If unsure about agent status, run diagnostics:**

```bash
# Check agent logs
ls ~/.qwen/projects/<project-hash>/subagents/<session-id>/

# Check agent meta
cat ~/.qwen/projects/<project-hash>/subagents/<session-id>/agent-<type>-<call-id>.meta.json

# Check agent result
tail -20 ~/.qwen/projects/<project-hash>/subagents/<session-id>/agent-<type>-<call-id>.jsonl | jq -r 'select(.type == "assistant") | .message.parts[]?.text // empty' | tail -50
```

### Platform-Specific Notes

**Qwen Code:**
- Named subagents run in background by default
- Use `run_in_background: false` for inline results
- Completion notifications arrive in later turns
- Use `list_agents` to check status

**Claude Code:**
- Background agents report via completion notifications
- Multiple Agent calls in one message run concurrently
- Wait for BOTH completion notifications before proceeding (for parallel branches)
- Agent status and result arrive in the completion notification itself — wait for it before evaluating transitions (see Step 2); there is no roster to poll

### Summary Checklist

Before interpreting agent result:

- [ ] Agent launched successfully (no tool error)
- [ ] Agent status verified (Qwen Code: `list_agents` roster; Claude Code: completion notification)
- [ ] Agent status is "completed" (not "running" or "failed")
- [ ] Agent result parsed from JSON
- [ ] Required fields present (`status`, `artifacts`, flags)
- [ ] Special flags handled (`needs_user_input`, `blocked`)
- [ ] Transitions evaluated based on agent result
- [ ] Next agent launched based on matching transition

**NEVER assume agent tool is unavailable without explicit evidence (tool error message).**


The business-analyst will:
- Conduct structured interviews with the user
- Create project context files in `docs/context/`
- Create technical specification (TZ) in `docs/requirements/TZ-*.md`

### 3. Launch Architecture Planner

After business-analyst completes, launch architecture-planner:
```
Launch architecture-planner with `subagent_type="architecture-planner"` and prompt to create preliminary architecture and cost estimation based on TZ at docs/requirements/TZ-*.md and context at docs/context/
```

The architecture-planner will:
- Analyze the TZ and create preliminary architecture
- Estimate development costs and timeline
- Identify technical risks and dependencies

### 4. Return Results

After architecture-planner completes, compile and return results to user:
- TZ document location
- Architecture overview
- Cost estimation
- Timeline estimate
- Key risks

**STOP here.** Do not proceed to implementation.

## Key Rules

1. **Read `workflow.yaml`** for agent definitions
2. **Launch agents** via the agent launch tool (platform-specific: `agent(subagent_type=...)` in Qwen Code, `Agent(...)` in Claude Code) with `subagent_type` = agent name
3. **User questions**: sub-agents CANNOT ask the user directly on either platform. Relay `needs_user_input: true` results: ask the user from the main session (`AskUserQuestion` in Claude Code, `ask_user_question` in Qwen Code), then re-launch the agent with answers. For business-analyst, `task_type: "research"` must be present in every result
4. **Research only**: This workflow does NOT proceed to implementation
