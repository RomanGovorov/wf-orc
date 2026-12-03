# Component Specifications — wf-orc fix wave (v0.6.6)

**Author:** architecture-planner | **Date:** 2026-12-03
Contracts for the components modified by TSK-001…007. Exact edit locations and verification commands: `implementation-plan.md` §§3–9.

## 1. `scripts/generate_all.py` — header insertion (TSK-001/M4)

- New `FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---(?=\n|$)", re.DOTALL)` and `insert_auto_generated_header(content)`.
- Contract: frontmatter-bearing content → comment inserted after the closing `---` (one blank line before comment; `AUTO_GENERATED_HEADER` already ends `\n\n`); frontmatter-less content → prepended (legacy behavior). Deterministic, idempotent, no change to `validate_generated_content`, `patch_readme`, `validate_versions`, or the AGENTS.md copy step.
- Consumers: Qwen `parseMarkdownCommand` (`/^---\n/` at byte 0) — restored; Claude Code command frontmatter — same convention; GEMINI/AGENTS context loading — unaffected.

## 2. `templates/commands/research-diagnose.md.tmpl` — diagnostic protocol (TSK-001/L5, L6)

- The shared-fragment INCLUDE at line 71 is replaced by an inline adapted verification protocol: launch/status verification and JSON parse with `code-reviewer` examples; P1 (`needs_user_input`) and P3 (`blocked`) handling retained; step 4 = "No Transition Evaluation — STOP".
- Report instruction uses `diagnostic-<TSK-ID-or-slug>-<date>.md`.
- Invariant: `templates/fragments/orchestrator_verification_protocol.md` unchanged → run/research/full command behavior unchanged.

## 3. `workflow.yaml` — PM terminal contract (TSK-003/M2, L4)

- `T_PM_COMPLETE.condition`: `workflow_complete OR documentation_iteration >= 3` (type: terminal, to: `_terminal`).
- `T_PM_FORCE_TERMINATE.condition`: `NOT backlog_approved AND NOT workflow_complete AND NOT documentation_needs_revision AND documentation_iteration < 3`.
- Invariants: 45 transitions, unique IDs, valid from/to, exactly-one-fires for all PM result/state combinations (truth table: plan §5.2), header ASCII map synced, `workflow_complete` reclassified as routing flag, terminal-priority note for contract-violating multi-flag results.
- `modification_rules` artifact-passing rule references `.wf-orc/artifacts/` for working artifacts; `docs/` for project documentation.
- Downstream: `agents/project-manager.md` Phase 7 one-sentence clarification (note :176 unchanged); `templates/fragments/workflow_completion.md` adds "(transition `T_PM_COMPLETE`)"; run.md map regenerates automatically.

## 4. `skills/orchestrate/SKILL.md` — 4-workflow routing (TSK-002/M1)

- Frontmatter description includes diagnostic triggers; `paths:` includes `commands/wf-orc/research-diagnose.md`; Task Types table has 4 rows (diagnose → code-reviewer → CR → diagnostic report → stop); Steps 2/8 and Critical Rules mention diagnose stop-early.
- Invariants: ≤500 lines, valid frontmatter, trigger wording identical to `templates/GEMINI.md.tmpl:11`.

## 5. `tests/test_smoke.py` — consistency gate (TSK-005/L7, ADR-003)

- Entry: `python3 tests/test_smoke.py`; exit 0/1; per-check PASS/FAIL. Deps: stdlib + PyYAML only. Paths resolved relative to `Path(__file__).parent.parent` (scratch-copy testable).
- 8 checks (contract table: plan §7): idempotency (sha256 before/after ×2 generator runs, incl. README), GEMINI≡AGENTS, frontmatter-first + description, version agreement (workflow.yaml + 5 manifests + tests headers, dynamic), diagnose presence + command/template count parity, DSL structure + header-map coverage + README process count, PM terminal truth-table simulation, cross-surface agent/skill counts.
- Invariants: no hardcoded version/counts; zero content diff on tracked files; checks 3/5/7 demonstrably fail on pre-fix defect classes (scratch-copy mutation, never committed).

## 6. `scripts/install_claude.sh` — atomic swap with rollback (TSK-006/L8; usage TSK-004/L2)

- Final `mv staging→plugin` guarded: on failure restore `backup→plugin`, exit 1 with message; on double failure preserve `.bak.$$` with CRITICAL path message.
- Invariants: `set -euo pipefail`; EXIT trap removes STAGING only (no double-move); success path unchanged; idempotent re-runs; no unguarded `rm -rf`; usage echo lists 4 commands.

## 7. Documentation surfaces (TSK-004/M3, L1, L2)

- `README.md`: all command enumerations → 4; process count → 11; natural-language trigger list gains diagnose; marker sections untouched (generator-managed); smoke-test run line.
- `docs/reference/FILE_STRUCTURE.md`: `diagnostics/` in working-artifacts tree + code-reviewer placement, naming identical to component 2/3 contract.
- `tests/*.md`: diagnose coverage cases (presence, frontmatter parse, trigger routing); version headers untouched until TSK-007.

## 8. Version surfaces (TSK-007/L3)

- 0.6.6 in: `workflow.yaml`, `gemini-extension.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `.hermes-plugin/plugin.yaml`, both `tests/*.md` headers — one atomic commit; generator version check passes; historical 0.6.5 references preserved.
