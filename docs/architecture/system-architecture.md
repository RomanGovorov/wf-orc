# System Architecture — wf-orc (fix-wave notes, v0.6.6)

**Author:** architecture-planner | **Date:** 2026-12-03
Lean companion to `implementation-plan.md` for the audit fix wave (TSK-001…007). The existing architecture is unchanged; this document records only what the wave touches.

## What wf-orc is

A multi-platform (Qwen Code / Claude Code / Gemini / Codex / Cursor / Hermes) extension that orchestrates 12 specialized agents through a YAML-defined state machine (`workflow.yaml`, 45 transitions, 10 counters, 11 processes). The orchestrator (main session) owns ALL transition logic; agents never launch sub-agents.

## Layered source-of-truth model (unchanged)

```
workflow.yaml (DSL: agents, transitions, counters, processes, rules)
templates/GEMINI.md.tmpl + templates/commands/*.md.tmpl + templates/fragments/*.md
        │  scripts/generate_all.py  ({{INCLUDE:…}}, {{GENERATED:…}}, README markers)
        ▼
GENERATED: AGENTS.md ≡ GEMINI.md (byte-identical), commands/wf-orc/*.md, README marker tables
HAND-AUTHORED: agents/*.md (12), skills/*/SKILL.md (14), README prose, docs/reference/*,
               scripts/install_claude.sh, scripts/uninstall_claude.sh, tests/*
MANIFESTS (version-synced): gemini-extension.json + 4 plugin manifests (.claude-plugin, .codex-plugin, .cursor-plugin, .hermes-plugin) — 5 manifests total
```

Rules: generated files are never hand-edited; `workflow.yaml` changes propagate to `run.md`'s Condition Evaluation Map automatically (`{{GENERATED:condition_evaluation_map}}`), while the ASCII map in the workflow.yaml header is maintained manually and must stay in sync.

## Changes introduced by this wave

1. **PM terminal contract (M2, ADR-001):** `T_PM_COMPLETE` now routes on `workflow_complete OR documentation_iteration >= 3` — the flag PM actually emits. `T_PM_FORCE_TERMINATE` becomes a true catch-all (`NOT backlog_approved AND NOT workflow_complete AND NOT documentation_needs_revision AND documentation_iteration < 3`), covering express-lane finals and flag-less results. `workflow_complete` moves from informational to routing flag.
2. **Command frontmatter integrity (M4, ADR-002):** generator inserts the AUTO-GENERATED comment AFTER frontmatter for command files (Qwen `parseMarkdownCommand` requires `/^---\n/` at byte 0); context files (GEMINI/AGENTS, no frontmatter) keep comment-first.
3. **Diagnose workflow fully integrated (M1/M3/L1/L2/L5/L6):** 4th command `/wf-orc:research-diagnose` (code-reviewer → diagnostic report → STOP; command-specific orchestration, no workflow.yaml process) now present in orchestrate skill, README, FILE_STRUCTURE, install usage, test checklists; task-scoped report names `diagnostic-<TSK-ID-or-slug>-<date>.md`; template boilerplate adapted (no transition evaluation).
4. **Automated consistency gate (L7, ADR-003):** `tests/test_smoke.py` (stdlib + PyYAML) guards generation idempotency, frontmatter layout, version agreement, diagnose presence, DSL structure, and the PM terminal truth table.
5. **Install robustness (L8):** rollback restores the previous installation if the final staging→plugin `mv` fails.
6. **Version 0.6.6 (L3):** atomic bump across workflow.yaml + 5 manifests + 2 test headers.

## Out of scope

M5 deployment (push + refresh `~/.qwen/extensions/wf-orc`) — user decision B, 2026-12-03; TSK-008 DEFERRED with instructions in `tasks/done/`. No changes to the installed extension, no `git push`, no `.env` edits, no file deletions.

## Risk posture

Single points of failure: the generator (guarded by smoke check 1–3) and workflow.yaml validity (guarded by `validate_workflow` + smoke check 6). No new security, UI, or data surfaces → no Phase 1 audits (see implementation-plan §12).

## Wave 8 addendum (2026-12-06, target v0.6.13) — regression-protection layer + CI gate

Wave 8 (TSK-042…046, audit-15 M1+L1; plan: implementation-plan Wave 8 section) adds two architectural elements. The DSL, generator, and orchestration model are UNCHANGED (workflow.yaml edits are comment-only + version-line-only; 45 transitions / 10 counters byte-frozen). The v0.6.6 notes above are a historical record — byte-unchanged.

1. **Surface-consistency guards (ADR-010):** `tests/test_smoke.py` extended with dynamic structural + surface guards closing the audit's 7 mutation blind-spot classes — agent/skill frontmatter contract (incl. the architecturally critical `disallowedTools` agent-launch block on all 12 agents), manifest required-fields schema cross-checked against the README platform table, skill splitting ≤500, fence-aware README live-version scan, code-block-aware cross-link linter with a narrow documented allowlist, and the three-surface artifact-path contract (`file_conventions` ≡ FILE_STRUCTURE ≡ agents' File Naming Notes). The live check-count claim remains single-carrier (README §Automated Smoke Test); this addendum deliberately states no count.
2. **CI gate (ADR-011):** NEW `.github/workflows/ci.yml` — minimal push(main)/pull_request gate (requirements + smoke + `bash -n` + runner-side shellcheck), `permissions: contents: read`, no secrets, no event-payload interpolation. Local smoke remains the primary gate; CI is an additive external enforcement layer. First real run verifies on the next AUTHORIZED push (W8-D1 runbook, TSK-047 DEFERRED).

Phase 1 audits: none needed (test/docs/CI-additive; rationale in implementation-plan W8.11). This addendum rides in the TSK-044 commit (the CI component materializes there).
