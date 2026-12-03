# Data Flow — wf-orc fix wave (v0.6.6)

**Author:** architecture-planner | **Date:** 2026-12-03
Lean companion to `implementation-plan.md`. Only flows touched by TSK-001…007 are detailed.

## 1. Generation pipeline (M4 change point)

```
templates/commands/<cmd>.md.tmpl ─┐
templates/fragments/*.md ─────────┤ resolve_includes ({{INCLUDE:…}}, depth≤5)
workflow.yaml ────────────────────┤ resolve_generated ({{GENERATED:…}}:
                                  │   agents_table, counters_table,
                                  │   condition_evaluation_map, counter_ownership_table)
                                  ▼
                    validate_generated_content (no unresolved directives)
                                  ▼
                    insert_auto_generated_header(content)   ← NEW (M4)
                      ├─ frontmatter present (^---\n … \n---): comment AFTER block
                      └─ no frontmatter (GEMINI.md.tmpl): comment prepended (unchanged)
                                  ▼
        commands/wf-orc/*.md (4)   GEMINI.md ──copy──▶ AGENTS.md (byte-identical)
                                  ▼
                    patch_readme (BEGIN/END GENERATED markers only)
```

Idempotency invariant: generator input is always templates + workflow.yaml (never its own output) → repeated runs produce identical bytes. Smoke check 1 verifies via sha256 before/after ×2 runs.

## 2. PM terminal routing (M2 change point)

```
tech-docs-writer ──T70 (documentation_complete OR iter≥3)──▶ project-manager (Phase 6 review)
project-manager result:
  backlog_approved (+express_lane?) ──T01 / T01_EXPRESS──▶ architecture-planner / code-implementer
  documentation_needs_revision, iter<3 ──T70_REV──▶ tech-docs-writer (loop)
  workflow_complete  OR  iter≥3 ──T_PM_COMPLETE──▶ _terminal   ← NEW condition
  flag-less, iter<3 ──T_PM_FORCE_TERMINATE──▶ _terminal (protocol error logged)
```

Exactly one transition fires for every result/state combination — full truth table in `implementation-plan.md` §5.2. Express-lane final (`workflow_complete` with `express_lane=true` in state) now terminates via T_PM_COMPLETE (previously: no transition fired).

## 3. Diagnostic artifact flow (L5/L6 change points)

```
user symptom ──/wf-orc:research-diagnose──▶ orchestrator
  ──launch──▶ code-reviewer (Diagnostic Mode)
       reads code/logs/data → writes .wf-orc/artifacts/diagnostics/diagnostic-<TSK-ID-or-slug>-<date>.md
       returns {diagnostic_complete:true, root_cause, recommendations}
  ──NO transition evaluation──▶ orchestrator compiles report location + root cause + recommendations
  ──▶ STOP (user decides whether to run /wf-orc:run)
```

Naming: TSK ID when a task is referenced, else kebab-case issue slug; date YYYY-MM-DD. Same task+date re-run overwrites (idempotent); different tasks never collide. Working artifact stays in gitignored `.wf-orc/artifacts/` (L4 rule reworded accordingly).

## 4. Install flow (L8 change point)

```
repo ──cp──▶ $PLUGIN_DIR.staging.$$   (EXIT trap: rm -rf staging)
$PLUGIN_DIR ──mv──▶ $PLUGIN_DIR.bak.$$
staging ──mv──▶ $PLUGIN_DIR
   ├─ success: rm -rf backup; trap cleared
   └─ FAILURE (new): mv backup ──▶ $PLUGIN_DIR (rollback); exit 1
        └─ rollback also fails: backup preserved, CRITICAL message with path
```

## 5. Artifact-passing rule (L4)

Working agent artifacts are passed by path in `.wf-orc/artifacts/` (reviews, diagnostics, implementation/test/perf reports, findings, workflow completion). Final project documentation stays in `docs/`. The stale `workflow.yaml:1339` "file path in docs/" rule is reworded to match this flow.
