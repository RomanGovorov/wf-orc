# Release Notes — wf-orc v0.6.6

**Version:** 0.6.6 | **Date:** 2026-12-03 | **Author:** tech-docs-writer (wf-orc audit-fix workflow)
**Previous release:** 0.6.5 (`github/main` = `69a71ea`) | **Status:** released — deployed 2026-12-03 (see below)

## Summary

v0.6.6 ships the `/wf-orc:research-diagnose` workflow (feature commit `31c2be4`) plus an audit fix wave. The 2026-12-03 diagnostic audit found **13 findings (5 MEDIUM + 8 LOW)**; **12 were fixed in-repo** across TSK-001…TSK-007 (**8 local commits**, `dfa360e`…`8ab378f`). The 13th (M5, deployment) was initially **deferred by user decision B (2026-12-03)**, then **executed the same day** with explicit user authorization (TSK-008 — see below).

## Changes (fix wave)

| Commit | Task | Findings | Change |
|--------|------|----------|--------|
| `dfa360e` | TSK-001 | M4, L5, L6 | Generator emits frontmatter-first commands (Qwen `parseMarkdownCommand` requires `---` at byte 0); diagnose template: code-reviewer → STOP protocol, no transition evaluation; task-scoped diagnostic report names (`diagnostic-<TSK-ID-or-slug>-<date>.md`) |
| `6aa328f` | — | — | `.gitignore`: `tasks/` working backlog artifacts (PM task lifecycle) |
| `e0583cf` | TSK-003 | M2, L4 | PM terminal contract: `T_PM_COMPLETE` = `workflow_complete OR documentation_iteration >= 3`; `T_PM_FORCE_TERMINATE` is a true catch-all for flag-less results; artifact-passing rule points to `.wf-orc/artifacts/` |
| `f89f2ee` | TSK-002 | M1 | `orchestrate` skill routes diagnose triggers → `/wf-orc:research-diagnose` |
| `0f2b3e1` | TSK-004 | M3, L1, L2 | README / FILE_STRUCTURE / install usage / test templates synced with the diagnose workflow |
| `7b6d7b0` | TSK-005 | L7 | `tests/test_smoke.py` — 8-check automated regression gate (stdlib + PyYAML only) |
| `3a93f92` | TSK-006 | L8 | `install_claude.sh` rolls back the `.bak` backup when the final `mv` fails |
| `8ab378f` | TSK-007 | L3 | Version bump to 0.6.6 across `workflow.yaml`, 5 platform manifests, 2 test templates |

Feature (pre-wave): `31c2be4` — `/wf-orc:research-diagnose` command, template, and code-reviewer diagnostic mode (investigation only, stops after the diagnostic report).

## Verification (all at HEAD `8ab378f`)

- **Code review:** 0 findings — `.wf-orc/artifacts/reviews/review-audit-fixes-2026-12-03.md`
- **Tests:** 182/182 assertions, 0 bugs — `.wf-orc/artifacts/testing/test-report.md`
- **Performance:** PASS, all SLOs met with 30–100× margin — `.wf-orc/artifacts/performance/profiling-report-2026-12-03.md`
- **DevOps:** RELEASE-READY, zero infra changes; smoke 8/8, manifests valid at 0.6.6, installers idempotent with working rollback (independently re-verified in isolation) — `.wf-orc/artifacts/infrastructure/infrastructure-review-2026-12-03.md`
- **Docs:** smoke 8/8 re-run, generator idempotent, `GEMINI.md` ≡ `AGENTS.md` — `.wf-orc/artifacts/workflow/docs-report-2026-12-03.md`

Working-artifact paths above are gitignored (disposable per-run); the summaries here are the durable record.

## Deployment (M5 / TSK-008) — executed 2026-12-03

**History:** user decision B (2026-12-03) initially deferred deployment — no push, no `~/.qwen/extensions/wf-orc` changes; at that point local `main` was 9 commits ahead of `github/main` (`69a71ea`) and the installed extension predated the diagnose feature. Deployment instructions were recorded in `tasks/done/TSK-008_deploy-push-and-refresh-extension.md` (gitignored working file) and verified accurate and executable by devops.

**Executed 2026-12-03** with explicit user authorization (TSK-008):

1. **Push:** `git push github main` → `69a71ea..e405348` (feature `31c2be4` + fix wave + docs commit, v0.6.6).
2. **Refresh:** `qwen extensions update wf-orc` (extension-manager install) → "successfully updated: 0.6.5 → 0.6.6". Non-interactive runs need `printf 'y\n' |` (the command prompts for confirmation).
3. **Verification (all green):** `commands/wf-orc/` contains all 4 commands incl. `research-diagnose.md` with `---` at line 1 (M4 frontmatter-first live); `gemini-extension.json` version 0.6.6; `cmp GEMINI.md AGENTS.md` identical; install metadata `gitCommit` = `e405348` = `github/main` = repo HEAD **at deploy time**. No other extension files touched; no `.env` changes.

**M5 fully addressed.** Subsequent audit-fix waves (v0.6.7 preparation) are committed locally; their push + refresh is a separate authorized post-workflow deploy (TSK-019).

## Follow-up backlog (devops recommendations — not implemented in this wave)

| # | Priority | Item |
|---|----------|------|
| R1 | medium | Minimal CI gate: GitHub Actions on push/PR to `main` running `pip install -r requirements.txt` + `python3 tests/test_smoke.py` + `bash -n scripts/install_claude.sh scripts/uninstall_claude.sh`. Future user-authorized task; verify action versions at implementation time. |
| R3 | low | When executing TSK-008, prefer `git archive HEAD \| tar -x -C <target>` for the plain-copy extension refresh — copies exactly the tracked surface (auto-excludes gitignored paths). |
| R4 | info | Generator performance quick wins (single YAML parse, CSafeLoader, fragment cache, Counter) — low-priority tooling backlog; no SLO violation. |

R2 (README Step 6 version-surface list omitted `workflow.yaml`) was fixed in the docs commit accompanying these release notes.

## Upgrade notes

- No breaking changes: workflow DSL keeps 45 transitions / 11 processes / 12 agents / 10 counters; the PM terminal-routing fix (M2) affects orchestrator internals only.
- Installed extensions: Qwen Code extension refreshed 2026-12-03 per TSK-008 (0.6.5 → 0.6.6). Claude Code users: `git pull` → `python3 scripts/generate_all.py` → `bash scripts/install_claude.sh`.
- Verify any checkout with `python3 tests/test_smoke.py` (exit 0 = 8/8 checks pass).