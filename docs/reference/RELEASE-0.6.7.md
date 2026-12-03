# Release Notes — wf-orc v0.6.7

**Version:** 0.6.7 | **Date:** 2026-12-03 | **Author:** tech-docs-writer (wf-orc wave-2 workflow)
**Previous release:** 0.6.6 (`github/main` = `e405348`) | **Status:** release-ready — deploy authorized by user decision Q1=A, executed post-workflow by the orchestrator as TSK-019 (not yet deployed at publication; deploy evidence will live in the TSK-019 task file)

## Summary

v0.6.7 ships the **wave-2 fresh-audit fix wave**. The 2026-12-03 independent fresh audit (`.wf-orc/artifacts/diagnostics/diagnostic-fresh-audit-2026-12-03.md`) found **22 findings (2 HIGH + 6 MEDIUM + 14 LOW)**; **all 22 were fixed** across TSK-009…TSK-018 (**10 commits**, `0a5505b`…`012f963`), plus the devops R1 comment-label fix (`3c20a6c`) — **11 local commits** total. The wave also delivered **`docs/reference/AUDIT_CHECKLIST.md`** (user task 1): a standalone, reusable independence-rule audit protocol (Russian, 12 dimensions + live-platform checks). Version bumped atomically 0.6.6 → 0.6.7 across all 8 live surfaces.

## Changes (fix wave, commit order)

| Commit | Task | Findings | Change |
|--------|------|----------|--------|
| `0a5505b` | TSK-009 | user task 1 | `docs/reference/AUDIT_CHECKLIST.md` — standalone independence-rule audit protocol (285 lines, sections a–f, 12 dimensions + live-platform checks, hyphen command form) |
| `29548e9` | TSK-010 | H2 | `orchestrate` skill: `paths:` gating removed — skill visible in target projects, not only in the wf-orc repo |
| `7a8e1ef` | TSK-012 | M2, M3 | Catch-all coverage extended to architecture-planner + Phase-2 auditors; unified 5-step transition-priority scheme (15 winner/loser pairs documented); `flag_registry` + verbatim header Condition Evaluation Map mirror (ADR-004/005/006) |
| `087dee4` | TSK-015 | L11, L10 | Generator guards (INCLUDE traversal validation before join, CRLF-tolerant frontmatter, clean missing-markers error) + `PyYAML>=6.0.1` pin (CVE-2020-14343) |
| `4725d46` | TSK-011 | H1, L8 | Canonical command name `/wf-orc:research-diagnose` everywhere (colon form eliminated from live surfaces); GEMINI/AGENTS Steps list 4/4 commands; smoke check 5 hyphen guard |
| `0699e0b` | TSK-013 | L1, L3, L4, L5, L7, L13 | workflow.yaml LOW cluster: BA `==` operator; `express_lane` state-merge rule; T_EXPRESS_TEST reset trigger + T70_REV express guard paired with T_PM_FORCE_TERMINATE express clause; `deployment_complete` informational annotation; `increment_on` for all 10 counters; business-analyst `quality_metrics` (12/12) |
| `f79b332` | TSK-014 | M1, M5, L12, L6, L3/L4/L7 mirrors | Fragments consistency + regen: FINAL ITERATION injection for all 9 forced-variant agents; collect-all evaluation pseudocode (context scoping, priorities, parallel sets); exponential backoff + Claude completion-notification note; real glossary flag `security_audit_complete_no_findings`; express/reset mirrors |
| `9394d90` | TSK-016 | L2, M6 | Smoke hardening 8 → 17 checks (truth tables, 492-row no-dead-end sweep, flag-contract linter with `PAYLOAD_FIELDS`, header-mirror sync, strict resolver); compatibility-checklist artifact paths corrected |
| `4dbd374` | TSK-017 | M4, L5, L9, L14 | AP `deployment_only` contradiction resolved (findings INCLUDED per T_AGG_TO_DEVOPS); devops informational annotation; RELEASE-0.6.6 deployment section actualized (executed 2026-12-03, push `69a71ea..e405348`); `docs/architecture/` tracked (`.gitignore` exception, 11 design records committed — user Q2=A) |
| `012f963` | TSK-018 | — | Atomic version bump 0.6.6 → 0.6.7: workflow.yaml + 5 plugin manifests + 2 test-checklist headers; historical records untouched |
| `3c20a6c` | devops R1 | review R1 | Finding-ID comment labels corrected (L10 = PyYAML pin, L11 = generator guards) in `generate_all.py` + `requirements.txt` — comment-only, zero behavior change; TSK-019 deploy procedure verified and corrected (concrete H1/H2/gitCommit methods, H2 headless probe validated live pre-deploy) |

> Finding IDs above use the fresh audit's canonical numbering. The `087dee4` commit message carries the pre-R1 swapped labels (L10/L11); historical commit messages are not rewritten — `3c20a6c` corrected the code comments to match the audit.

## User decisions (2026-12-03)

- **Q1=A — deploy authorized, post-workflow:** push + extension refresh executed by the orchestrator as TSK-019 only AFTER the docs stage + PM `workflow_complete`. No push during implementation; `github/main` stayed at `e405348` and the installed extension at 0.6.6 throughout the wave.
- **Q2=A — `docs/architecture/` tracked:** `.gitignore` exceptions `!docs/architecture/` + `!docs/architecture/**` (mirrors the `docs/reference/` pattern); all 11 design records committed (5 architecture docs + ADR-001…006). Historical design records were NOT rewritten (colon-form meta-references inside them are intentional grep needles / defect descriptions — review adjudication §4.4).

## Verification (wave-2, all green)

- **Code review:** PASS — 0 CRITICAL / 0 HIGH / 0 MEDIUM; all 22 findings verified fixed against actual files + independent mutation/generator probes; 3 LOW non-blocking (R1 fixed in `3c20a6c`, R2 fixed in this docs stage, R3 → backlog) — `.wf-orc/artifacts/reviews/review-wave2-2026-12-03.md`
- **Infrastructure review (R1 commit):** PASS — diff scope exactly 4 comment lines, zero behavior change — `.wf-orc/artifacts/reviews/review-wave2-infra-2026-12-03.md`
- **Tests:** 45 distinct checks across 6 suites, 0 failures, **0 bugs**; smoke **17/17** (492-row no-dead-end sweep, 16 agent-context pairs, 0 zero-match); all 4 mutation classes caught — `.wf-orc/artifacts/testing/test-report-wave2.md`
- **Performance:** PASS — every budget met with **≥6.7× headroom** (generator 33×, smoke 6.7×; ~0.68–0.75 s vs <5 s budget) — `.wf-orc/artifacts/performance/profiling-report-wave2-2026-12-03.md`
- **DevOps:** **RELEASE-READY** — manifests valid at 0.6.7 (8/8 live surfaces), installers release-safe (9/9 lifecycle + rollback, `bash -n`), TSK-019 procedure verified/corrected, no push, installed copy untouched — `.wf-orc/artifacts/infrastructure/infrastructure-review-wave2-2026-12-03.md`
- **Docs (this stage):** R2 checklist wording extended to the implemented `PAYLOAD_FIELDS` set; README tree actualized (AUDIT_CHECKLIST + RELEASE-0.6.7 + `docs/architecture/` subtree); generator zero drift, `GEMINI.md` ≡ `AGENTS.md`, smoke 17/17 re-run — `.wf-orc/artifacts/workflow/docs-report-wave2-2026-12-03.md`

Working-artifact paths above are gitignored (disposable per-run); the summaries here are the durable record.

## Follow-up backlog (recorded, NOT implemented in this wave — require user authorization)

| # | Priority | Item |
|---|----------|------|
| W2-R3 | low | Permanent smoke check-12 truth-table row for the express+`documentation_needs_revision` PM case: flags `{express_lane: True, documentation_needs_revision: True}`, iter 0..2, contexts entry/doc_review → expected `[T_PM_FORCE_TERMINATE]`. Closes the synced-mirror guard-removal probe gap (review P5b). Recorded in `tasks/backlog.md`. |
| CI gate (wave-1 R1) | medium | Minimal GitHub Actions gate on push/PR to `main`: `pip install -r requirements.txt` + `python3 tests/test_smoke.py` + `bash -n scripts/install_claude.sh scripts/uninstall_claude.sh`. Verify action versions at implementation time. |
| Perf R1 | low | Parse-once: in-process workflow.yaml parses **worsened 4 → 13** with check-count growth (~72% of smoke runtime is YAML parsing). No SLO violation (6.7× headroom); single-parse refactor is a quick win. |
| Perf R2 | low | `CSafeLoader` with `SafeLoader` fallback in generator + smoke: **12.4× measured** (40.64 → 3.28 ms/parse), libyaml availability + loader output equivalence verified. Would cut ~430 ms from smoke even without R1. |
| Perf R5 | info | `flag_universe` cache (perf backlog; no SLO violation). |
| Installer fuzz | info | Installer property/fuzz test + shellcheck CI — AUDIT_CHECKLIST §5 automation idea (also TSK-016 report §6); future test-hardening wave. |

## Upgrade notes

- **No breaking changes:** workflow DSL keeps 45 transitions / 11 processes / 12 agents / 10 counters / 14 skills / 4 commands. All wave-2 changes are orchestrator internals, documentation consistency, and tooling hardening.
- **Smoke suite grew 8 → 17 checks** (~0.7 s, budget <5 s per ADR-006). Verify any checkout with `python3 tests/test_smoke.py` (exit 0 = 17/17 pass).
- **Command name:** the canonical diagnostic command is `/wf-orc:research-diagnose` (hyphen). The colon-separated variant of the name never matched a command file and is now eliminated from all live surfaces (smoke check 5 enforces the hyphen form).
- **Installed extensions:** Qwen Code extension remains 0.6.6 until the authorized TSK-019 deploy (push `e405348..3c20a6c`+docs commit, then `printf 'y\n' | qwen extensions update wf-orc`). Claude Code users: `git pull` → `python3 scripts/generate_all.py` → `bash scripts/install_claude.sh`.
- **Dependency:** `PyYAML>=6.0.1` pinned (CVE-2020-14343 mitigation); `pip install -r requirements.txt`.
