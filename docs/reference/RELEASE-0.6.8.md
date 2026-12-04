# Release Notes — wf-orc v0.6.8

**Version:** 0.6.8 | **Date:** 2026-12-04 | **Author:** tech-docs-writer (wf-orc wave-3 workflow)
**Previous release:** 0.6.7 (`github/main` was `edf4555`) | **Status:** released — deployed 2026-12-04 (TSK-024, authorized post-workflow; see Deployment below)

## Summary

v0.6.8 ships the **wave-3 audit-checklist fix wave**. The 2026-12-04 independent audit (`.wf-orc/artifacts/diagnostics/diagnostic-audit-checklist-2026-12-04.md`, run per `docs/reference/AUDIT_CHECKLIST.md`, rating **90.25 → A**) found **3 findings (0 CRITICAL / 0 HIGH / 2 MEDIUM + 1 LOW)**; **all 3 were fixed** across TSK-020…TSK-022, plus the atomic version bump TSK-023 — **4 commits** (`95b8ed0`…`6785f67`). The wave also delivered **ADR-007** (smoke routing-model coverage design) and closed the audit-confirmed smoke blind spot with an **18th check**. Version bumped atomically 0.6.7 → 0.6.8 across all 8 live surfaces. The wave itself was repo-only (Q2=A); deployment executed 2026-12-04 post-workflow with explicit user authorization (TSK-024 — see below).

## Changes (fix wave, commit order)

| Commit | Task | Finding | Change |
|--------|------|---------|--------|
| `95b8ed0` | TSK-020 | M1 | Application-scoping «Evaluate ONLY» lists now include `T_EXPRESS_TEST` + express fallback wording synced — 5 surfaces incl. the GEMINI template rule 10 found by PM (`workflow.yaml` comment, `code_reviewer_context.md` fragment → regenerated `run.md`, `templates/GEMINI.md.tmpl` → GEMINI/AGENTS, code-reviewer DoD). Comments/docs-only: DSL conditions, counters, flag registry untouched; infrastructure lists correctly unchanged |
| `23a9921` | TSK-021 | M2 + ADR-007 | Smoke check 18 «routing-model coverage completeness»: every `transitions[]` ID must be evaluated by ≥1 truth table + scoped-agent partition/disjointness checks; `PARALLEL_SETS` literal removed — now YAML-derived via `derive_parallel_sets` (`type: parallel_start` cofire sets; auditor subset via `phase: initial_audit_collect`); `SWEEP_PLAN` single-sourced for checks 13/18. Factual correction honored (V1/amended AC4): T12a/b/c are `type: conditional`, NOT `parallel_start` — no DSL change. README smoke description 17→18 + ADR tree line; **ADR-007 committed** (`docs/architecture/adrs/ADR-007_smoke-routing-model-coverage.md`, extends ADR-003/006 without editing them) |
| `0dd6848` | TSK-022 | L1 (Q1=A) | PM explicit forced JSON variant added to Result Format (`{"status":"pass","workflow_complete":true,"forced":true,…}`); `forced_progress.md` PM row synced (fragment ≡ generated `run.md`). The «9 agents with forced Result-Format variants» claim stays UNCHANGED and is now true (9/9 agents grep-verified); Phase 6/7 references consistent; zero routing impact (`forced` is informational) |
| `6785f67` | TSK-023 | — (Q2=A) | Atomic version bump 0.6.7 → 0.6.8: workflow.yaml + 5 plugin manifests + 2 test-checklist headers (README Step 6 convention, 8/8 surfaces); generator embeds no version (regen ×2 zero drift); historical records untouched; release notes deferred to this docs stage |

> Finding IDs use the audit's canonical numbering (§5). Wave diffstat `edf4555..6785f67`: 19 files, +216/−64 — all in agents/, commands/, templates/, tests/, docs/architecture/adrs/, workflow.yaml, README.md, GEMINI/AGENTS.md, manifests. **Zero infrastructure-code changes** (`scripts/`, `requirements.txt`, CI surfaces — empty diff, devops-verified).

## User decisions (2026-12-04)

- **Q1=A — PM explicit forced JSON variant (L1 option A):** add the forced variant to `agents/project-manager.md` rather than rewording the «9 variants» claim. The header/fragment claim and injection instruction stay unchanged and become accurate; minimal churn, no registry/linter/DSL edits.
- **Q2=A — bump in-wave, deploy separately authorized:** TSK-023 atomic bump as the LAST implementation task; release notes at docs stage; wave is **repo-only** — NO push, NO extension update. `github/main` stayed at `edf4555` and the installed extension at 0.6.7 throughout the wave. Deployment is a separate post-workflow authorized procedure (TSK-019 wave-2 precedent).

## Verification (wave-3, all green)

- **Code review:** PASS — **0 findings** (0 CRITICAL / 0 HIGH / 0 MEDIUM / 0 LOW); 19/19 changed files verified programmatically (6 static blocks + 4 independent mutation probes + 7 dynamic gates); implementation-report claims cross-verified; DSL/conditions/counters/flag_registry identical to `edf4555` — `.wf-orc/artifacts/reviews/review-wave3.md`
- **Tests:** **PASS, 0 bugs** — smoke **18/18** (direct + pytest `18 passed`, equivalent); **6/6 mutation probes caught** incl. P1 = the exact audit M2 blind spot (fully-synced `T43_NEW` duplicate passes checks 1–17, **fails check 18**); 6/6 generator loud-failure probes; 5/5 install/uninstall lifecycle scenarios (scratch `CLAUDE_HOME`, version 0.6.8 verified); 2/2 manual checklists current; 4/4 post-wave consistency groups — `.wf-orc/artifacts/testing/test-report-wave3.md`
- **Coverage:** **81%** of `scripts/generate_all.py` (296 statements, 57 missed — all defensive/error branches), >80% target met; smoke alone 74%, combined with error-path probes on a byte-identical scratch copy; shell scripts exercised behaviorally — `.wf-orc/artifacts/testing/coverage-report-wave3.md`
- **Performance:** PASS — no regressions; smoke mean **0.79 s** (0.73–0.88, n=5) vs <5 s budget (**5.7× headroom** at worst run); generator **0.06 s** ×2 zero drift (33× vs <2 s); check-18 logic ≈0.2 ms, linear O(n); wave delta ≈+37 ms = one extra YAML parse (structural, ADR-003 self-contained-check design); R2 `CSafeLoader` re-verified **13.9×** (36.85 → 2.64 ms/parse, outputs equal) — `.wf-orc/artifacts/performance/profiling-report-wave3-2026-12-04.md`, `benchmarks-wave3-2026-12-04.md`
- **DevOps:** **DEPLOY-READY (deferred)** — zero infra-code changes (empty diff verified); 8/8 version surfaces + 2 test headers at 0.6.8; installers release-safe (`bash -n` + lifecycle green); deploy procedure verified against README/TSK-019 with wave-3 expected values; installed copy read-only verified in correct pre-deploy state (0.6.7, gitCommit == `edf4555`, no unexpected drift) — `.wf-orc/artifacts/infrastructure/infrastructure-review-wave3.md`
- **Docs (this stage):** RELEASE-0.6.8.md created; README tree actualized (RELEASE-0.6.8 line; ADR-007 already added by TSK-021 — `docs/architecture/` subtree = 12 tracked files, verified vs disk); FILE_STRUCTURE tracking-convention ADR enumeration actualized (001…007); README 18-check smoke description verified current; generator zero drift, `GEMINI.md` ≡ `AGENTS.md`, smoke 18/18 re-run — `.wf-orc/artifacts/workflow/docs-report-wave3-2026-12-04.md`

Working-artifact paths above are gitignored (disposable per-run); the summaries here are the durable record.

## Deployment (W3-D1 / TSK-024) — executed 2026-12-04

**History:** user decision Q2=A (2026-12-04) made the wave repo-only — at publication repo `main` was 5 commits ahead of `github/main` (`edf4555`) and the installed Qwen extension stayed **0.6.7**. Deployment was deferred to a separate post-workflow authorized procedure (`.wf-orc/artifacts/infrastructure/infrastructure-review-wave3.md` §2.2; TSK-019 = authoritative template).

**Executed 2026-12-04** with explicit user authorization («выполни TSK-024, деплой авторизую»), after full pipeline green → PM `workflow_complete: true` → clean tree at HEAD `0503632`:

1. **Push:** `git push github main` → `edf4555..0503632` (5 commits: TSK-020 `95b8ed0`, TSK-021 `23a9921`, TSK-022 `0dd6848`, TSK-023 `6785f67`, docs stage `0503632`). No force-push; push preceded update (extension `type=git`).
2. **Update:** `printf 'y\n' | qwen extensions update wf-orc` → «Extension "wf-orc" successfully updated: 0.6.7 → 0.6.8». No hand-copy.
3. **Verification (all green):** installed ≡ repo (`diff -rq` agents/skills/commands/templates/scripts/tests/docs/reference/docs/architecture + `cmp` workflow.yaml/GEMINI/AGENTS/README → zero differences); **ADR-007 installed**, `docs/architecture/` = 12 files; versions **0.6.8** in installed gemini-extension.json / qwen-extension.json / workflow.yaml; **H1 live** — `qwen extensions list`: wf-orc 0.6.8, 4 hyphen commands (/wf-orc:run, /wf-orc:research, /wf-orc:research-diagnose, /wf-orc:full), no colon form; **H2 live regression guard** — headless probe in target project `/home/gans/ai/expert_calls`: `wf-orc:orchestrate` present in available-skills (installed orchestrate SKILL.md `paths:` count 0); `cmp` installed GEMINI ≡ AGENTS identical; `gitCommit` metadata = `0503632` = HEAD at update time; AUDIT_CHECKLIST.md present; **installed smoke 18/18**. No `.env` changes, no force-push, no deletions.
4. **Evidence:** `tasks/done/TSK-024_deploy-push-and-extension-update-0-6-8.md` (gitignored working file, status DONE with actuals). The recording commit actualizing this section lands after the update, so installed `gitCommit` metadata stays `0503632` and the installed copy of this file retains the publication wording until the next authorized update — expected divergence, documented in TSK-024; no re-update performed for metadata alone (all functional surfaces byte-identical at 0.6.8).

**W3-D1 fully addressed — v0.6.8 live.** Rollback (if ever needed): reinstall from previous state/tag (TSK-008/019 precedent); Claude install script has built-in backup-rollback.

## Follow-up backlog (recorded, NOT implemented in this wave — require user authorization)

| # | Priority | Item |
|---|----------|------|
| W3-D1 | ✅ done 2026-12-04 | **Deploy 0.6.8** — executed (TSK-024, authorized): push `edf4555..0503632`, extension 0.6.7 → 0.6.8, all post-deploy checks green (see Deployment above) |
| CI gate (wave-1 R1) | medium | Minimal GitHub Actions gate on push/PR to `main`: `pip install -r requirements.txt` + `python3 tests/test_smoke.py` + `bash -n scripts/install_claude.sh scripts/uninstall_claude.sh`; audit §7 extends with **shellcheck**. No CI configuration exists in repo (devops-verified). Verify action versions at implementation time |
| Perf R1 | low | Parse-once cache: **14** workflow.yaml parses/run (check 18 added +1) = **76%** of smoke runtime (511 of 673 ms). No SLO violation (5.7× headroom); with R2 projected smoke ~0.17–0.2 s |
| Perf R2 | low | `CSafeLoader` with `SafeLoader` fallback in generator + smoke: re-verified **13.9×** (36.85 → 2.64 ms/parse) on HEAD YAML, outputs asserted equal; would cut ~475 ms from smoke even without R1 |
| Artifact-path contract test | medium | Automated cross-check File Naming Notes × `file_conventions` × FILE_STRUCTURE × manual checklists (audit §7 idea 3; wave-3 audit did this manually/programmatically one-off) |
| Token-budget regression | low | Alert on context-size growth >10% without justification; baseline fixed in audit §3.10 (GEMINI/AGENTS 148 lines / 9061 B; run.md 720 lines / 42277 B; workflow.yaml ~94 KB) |

Also recorded: remaining audit §7 automation ideas (agent/skill frontmatter + manifest-structure checks in smoke, live platform-registration test, end-to-end route simulator with state propagation); ADR-007 Consequences documents the residual unscoped-agent overlap-detection gap (accepted trade-off); wave-2 backlog items (incl. W2-R3) remain in `tasks/backlog.md`.

## Upgrade notes

- **No breaking changes:** workflow DSL identical to 0.6.7 — 45 transitions / 11 processes / 12 agents / 10 counters / 14 skills / 4 commands. All wave-3 changes are documentation consistency, test-model hardening, and the PM forced contract.
- **Smoke suite grew 17 → 18 checks** (~0.79 s mean, budget <5 s per ADR-006). Check 18 enforces routing-model coverage: a new transition that escapes the smoke context model now FAILS the suite by design — extend `CONTEXT_SCOPES`/truth tables when adding transitions (ADR-007). Verify any checkout with `python3 tests/test_smoke.py` (exit 0 = 18/18 pass).
- **PM forced contract:** project-manager now has an explicit forced Result-Format variant (`workflow_complete: true` + `forced: true`), uniform with the other 8 forced-variant agents; orchestrator FINAL ITERATION injection unchanged.
- **Express-mode scoping:** code-reviewer application-context «Evaluate ONLY» lists now explicitly include `T_EXPRESS_TEST` (matches KEY RULES, pseudocode, and the smoke model); express fallback: flagless → `code_review_pass`, standard → T45a/T45b, express → T_EXPRESS_TEST.
- **Installed extensions:** Qwen Code extension updated to **0.6.8** on 2026-12-04 (authorized deploy TSK-024: push `edf4555..0503632`, then `printf 'y\n' | qwen extensions update wf-orc`). Claude Code users: `git pull` → `python3 scripts/generate_all.py` → `bash scripts/install_claude.sh`.
- **Dependency unchanged:** `PyYAML>=6.0.1` (CVE-2020-14343 mitigation); `pip install -r requirements.txt`.