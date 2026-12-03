# Implementation Plan — Wave 2 (fresh independent audit fixes, v0.6.7)

**Date:** 2026-12-03 | **Author:** architecture-planner | **Baseline:** main @ `e405348`, v0.6.6, tree clean
**Inputs:** `.wf-orc/artifacts/diagnostics/diagnostic-fresh-audit-2026-12-03.md` (22 findings: 2 HIGH + 6 MEDIUM + 14 LOW), `tasks/backlog.md` (Wave 2 section), `tasks/active/TSK-009…TSK-019`
**User decisions (binding, 2026-12-03):** Q1=A — TSK-019 deploy AUTHORIZED as the FINAL post-workflow step (orchestrator-only, after full pipeline green). Q2=A — `docs/architecture/` becomes a tracked `.gitignore` exception (TSK-017).
**ADRs:** ADR-004 (catch-all extension), ADR-005 (transition priority scheme), ADR-006 (flag registry + exact-text header mirror).
**Supersedes nothing:** wave-1 `implementation-plan.md` stays as the historical record of TSK-001…008.

> Line anchors below were re-verified against the baseline files on 2026-12-03. Lines SHIFT as edits land — always locate by transition ID / section name / quoted text, not by raw line number. Generated files (`AGENTS.md`, `GEMINI.md`, `commands/wf-orc/*.md`) are NEVER hand-edited: change `templates/` + regenerate. README has exactly two generated marker sections (`agents_table` ~line 230, `counters_table` ~line 249, see `patch_readme` in `scripts/generate_all.py`); everything else in README is manual.

---

## 1. Design decisions (binding for implementers)

### D1 — H2: remove `paths:` gating from orchestrate skill entirely (TSK-010)

`skills/orchestrate/SKILL.md:5–10` gates visibility on `commands/wf-orc/*.md` — files that exist only in the extension repo, never in target projects. Per `docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md` §2.6 (Path Gating): a skill is invisible to the model until a matching file is touched; globs are project-root-relative. The gate therefore never opens in the main usage scenario and AUTO-ACTIVATION (GEMINI.md CRITICAL rule) is unexecutable.

**Decision:** delete the whole `paths:` block (keys + 4 list items). Keep `name`, `description`, `priority: 10` unchanged. Auto-activation by description is the design intent; there is no reliable target-project file pattern for a workflow orchestrator.

**Other skills verified (grep `paths:` over all 14 `skills/*/SKILL.md`):** 13 other skills use gating — domain skills gate on source-code globs (`**/*.py` etc.), `pm-task-tracker` gates on `tasks/backlog.md`, `tasks/active/**`, `tasks/done/**` which wf-orc itself creates in target projects. All correct by design — DO NOT touch them. Only orchestrate's patterns are extension-repo-specific.

Live visibility verification (skill visible in a TARGET project without touching any file) is a post-install check — recorded in AUDIT_CHECKLIST §live-platform (TSK-009) and executed at TSK-019.

### D2 — M2: catch-all extension, hybrid DSL + orchestrator rule (TSK-012, ADR-004)

**Phase-2 auditors (security/ui-ux/data) — DSL-level fix (option b, T51_6/T52_6 pattern):** extend the three PASS conditions with a `NOT findings` clause:

| Transition | Anchor | New condition |
|---|---|---|
| `T_SEC_PASS` | id :914, condition :917 | `security_verification_pass OR security_verification_iteration >= 3 OR NOT security_findings_not_resolved` |
| `T_UI_PASS` | id :942, condition :945 | `ui_verification_pass OR ui_verification_iteration >= 3 OR NOT ui_findings_not_resolved` |
| `T_DATA_PASS` | id :971, condition :974 | `data_verification_pass OR data_verification_iteration >= 3 OR NOT data_findings_not_resolved` |

Each gets a comment mirroring the T51_6/T52_6 broadening notes (:743–744, :766–767): flagless/partial results at iter<3 now fire PASS instead of dead-ending. VERIFY conditions are UNCHANGED. Conforming results (findings XOR pass) still fire exactly one transition; the both-flags overlap is resolved by D3 priority.

**architecture-planner — orchestrator-level catch-all (option a), NO condition changes, NO new transition IDs.** AP routing depends on workflow state (requested-vs-returned audits, `deployment_only` authority from the data agent's ORIGINAL Phase-1 result per the T13 note :455–463) that cannot be expressed as a pure result-flag condition. Extend the BLOCKED-RESULT PROTOCOL CATCH-ALL enumeration (:562–569) with:

```
#    - architecture-planner (flagless / blocked×2):
#      * audits requested and NOT all returned → NOT a force-forward case: hold the result,
#        collect remaining T23a/b/c results, then re-launch AP for aggregation (KEY RULE
#        "Phase 1 aggregation"). The workflow waits; it never dead-ends.
#      * all requested audits returned (or none requested), deployment_only=true known from
#        the data agent's original Phase-1 result → force T_AGG_TO_DEVOPS
#      * otherwise → force T13 (implementation proceeds with available architecture artifacts)
#      Log a contract-violation incident; forward blocked content + available artifacts.
```

Add a matching NOTE next to T13 (:451–464 comment block) and a header-map note. Rationale: `all_audits_complete` is a DERIVED flag (computed from workflow state, `derived_conditions.md`); in normal operation derivation already routes AP correctly — the catch-all is the documented guarantee for blocked×2 / MAX_TURNS results where the echo is missing. Reusing T13/T_AGG_TO_DEVOPS keeps the transition count at 45 and the exactly-one-fires invariant intact for conforming results.

**Completeness after fix (programmatic truth tables must confirm):** zero zero-match combinations for every agent/context; Phase-1 auditors, CTE, PA, devops, CR, PM, TDW, BA fallbacks unchanged (already covered — see §5 sweep).

### D3 — M3: unified transition priority scheme (TSK-012, ADR-005)

Add to header KEY RULES (~:131–145) a single documented rule, then per-pair notes next to the affected transitions:

> **TRANSITION PRIORITY (contract-violating multi-match only):**
> 1. Context scoping applies FIRST (incoming transition decides the evaluation set — code-reviewer app/infra, auditors Phase 1/2, PM backlog/doc-review).
> 2. Terminal beats routing (existing T_PM_COMPLETE note :836–845).
> 3. Loop beats forward at iter<3 (fix-first — same principle as the CR contract-violation priority :592–599). At iter>=3 the forced-forward transition wins.
> 4. parallel_start sets (T45a+T45b; requested T12a/b/c subset) fire TOGETHER — priority never splits a parallel set.
> 5. Contract-conformant results fire exactly one transition (or the documented parallel set); priorities are decisive only on violations and MUST be logged.

Decisive winners per overlap pair (each documented as a comment next to BOTH transitions + header note):

| Pair | Trigger (violation) | Winner | Anchor for notes |
|---|---|---|---|
| `T_SEC_VERIFY` vs `T_SEC_PASS` (analogous UI/DATA) | both flags true, iter<3 | **VERIFY** (fix-first) | :901/:914, :929/:942, :957/:971 |
| `T51_3` vs `T51_6` | bugs_found + tests_pass, iter<3 | **T51_3** | :735/:748 |
| `T51_3` vs `T_EXPRESS_DONE` | bugs_found + tests_pass, express, iter<3 | **T51_3** (express bug-fix loop stays inside express route) | :735/:721 |
| `T52_3` vs `T52_6` | bottlenecks_found + performance_pass, iter<3 | **T52_3** | :758/:771 |
| `T12a/b/c` vs `T13` | no_specialized_audits_needed + any audit-needed flag, NOT all_audits_complete | **T12\*** (audits-first when requested-and-not-returned); after aggregation `NOT all_audits_complete` guards T12* off | :376/:388/:400/:465 |
| `T01`/`T01_EXPRESS` vs `T70_REV` | backlog_approved + documentation_needs_revision, iter<3 | **Context-dependent** (below) | :349/:826 |

**PM context rule (mirrors CR scoping):** the orchestrator determines PM's phase from the INCOMING transition:
- Entry launch (workflow start, no incoming transition) → **backlog phase**: `T01`/`T01_EXPRESS` win over `T70_REV`.
- Incoming `T70` (documentation review) → **doc-review phase**: `T70_REV` wins over `T01`/`T01_EXPRESS`.
- Incoming `T_EXPRESS_DONE` (express final) → PM should emit `workflow_complete` (terminal preference); in express, `T70_REV` is disabled by the `NOT express_lane` guard added in TSK-013, so express routing follows `T01_EXPRESS`/terminal transitions only.
- `T_PM_COMPLETE` terminal preference is unchanged and stays highest.

No condition changes for M3 except the TSK-013 express guard — priorities are documented orchestrator rules (comments + header), exactly like the existing CR (:573–599) and code-implementer (:993–997) patterns.

### D4 — M4: canonical deployment_only handoff INCLUDES findings artifacts (TSK-017)

**Canonical = findings INCLUDED.** Authority: `workflow.yaml` T_AGG_TO_DEVOPS comment (:518–521, "Artifacts deliberately include security/ui findings so devops receives the FULL aggregated audit context in one handoff") + transition artifacts list (:526–536, includes `security_findings_report`, `ui_findings_report`) + devops Input Data (`agents/devops-infrastructure-engineer.md:89` "**Conditional** — From architecture-planner (deployment-only path)" expects the findings reports). The AP agent's own deployment_only example (:215–231) already includes them.

**Fix:** rewrite `agents/architecture-planner.md:238–240` IMPORTANT point 1 — remove the prohibition ("Do not include audit findings reports…") and replace with a forwarding explanation: findings artifacts ARE included in the aggregate result and forwarded to devops via T_AGG_TO_DEVOPS so devops receives the full aggregated audit context in one handoff; include all available audit artifacts, do not strip findings. Keep point 2 (routing note) and the example as canonical. No workflow.yaml change (comment already correct).

### D5 — M5: evaluation pseudocode rewrite (TSK-014)

Replace `templates/fragments/orchestrator_verification_protocol.md` Step 4 (~:90–99, first-match + `break`) with collect-all semantics. Single source = the fragment; regeneration propagates to run/research/full commands. Replacement (illustrative but correct; workflow.yaml header remains authoritative):

```javascript
// 1. Collect ALL outgoing transitions of the current agent
const candidates = workflow_yaml.transitions.filter(t => t.from === currentAgent);

// 2. Context scoping FIRST — incoming transition decides the evaluation set:
//    code-reviewer: application (T34/T_CODE_TO_*/T_*_PASS) → T43*/T45a/b/T_EXPRESS_TEST only;
//                   infrastructure (T_DEVOPS_REVIEW) → T_DEVOPS_REVIEW_* only.
//    auditors: Phase 1 (incoming T12a/b/c) → T23a/b/c; Phase 2 (incoming T_CODE_TO_SEC/UI/DATA) → T_*_VERIFY/PASS.
//    PM: entry launch → backlog routing; incoming T70 → doc-review routing (see workflow.yaml notes).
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
// CR flagless→code_review_pass, BA P2 task_type inference, PM T_PM_FORCE_TERMINATE,
// TDW T70_RETRY, CTE/PA/Phase-2 NOT-clauses, AP catch-all. Never dead-end.
```

### D6 — H1/L8: canonical command name = `/wf-orc:research-diagnose` (hyphen) (TSK-011)

Actual registration on both platforms is hyphen (live Qwen registry; `CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md:360` `commands/<name>.md → /plugin-name:command-name`; install flattens to `commands/research-diagnose.md`). **Do NOT restructure the command layout.** File names stay unchanged.

Verified inventory — ALL 35 grep hits of `research:diagnose` (2026-12-03):

| Surface | Spots (baseline lines) | Edit path |
|---|---|---|
| `templates/GEMINI.md.tmpl` | 11, 28, 92, 112 (+ Steps :97 lists 3/4 commands — L8: add `/wf-orc:research-diagnose`) | template → regen |
| `templates/commands/research-diagnose.md.tmpl` | 171 | template → regen |
| `skills/orchestrate/SKILL.md` | 22, 28, 47 | direct |
| `agents/code-reviewer.md` | 106 | direct |
| `scripts/install_claude.sh` | 162 (usage echo) | direct |
| `README.md` | 71, 156, 178, 197, 228, 367, 456 — ALL outside the GENERATED markers (230–~260) | direct |
| `tests/qwen-compatibility-test.md` | 24, 28 | direct |
| `tests/claude-compatibility-test.md` | 21, 43 | direct |
| `tests/test_smoke.py` | 192, 193 (needles), 214 (slash formula) | see below |
| `docs/reference/RELEASE-0.6.6.md` | 8, 17, 23 | NAME-ONLY replacements (TSK-017 owns the deployment-section actualization — no double-edit conflict) |
| Generated: `AGENTS.md`/`GEMINI.md` 13, 30, 128, 148; `commands/wf-orc/research-diagnose.md` 173 | — | regeneration only |

**Smoke check 5 changes (`tests/test_smoke.py`):**
- :192–193 needles → hyphen form only (`"research-diagnose"`).
- :214 `slash = "/wf-orc:" + path.stem.replace("-", ":")` → `slash = "/wf-orc:" + path.stem` (enforces the actual registered name).
- NEW negative assertion: colon form `research:diagnose` must NOT appear in any live surface: README.md, AGENTS.md, GEMINI.md, `templates/**`, `commands/wf-orc/*.md`, `skills/orchestrate/SKILL.md`, `agents/code-reviewer.md`, `scripts/install_claude.sh`, `tests/*.md`, `docs/reference/*.md`. Historical/working surfaces (`.wf-orc/artifacts/*`, `tasks/*`, `docs/audits/*`) are EXCLUDED — immutable evidence.

### D7 — Smoke hardening architecture (TSK-013 registries + TSK-016 checks, ADR-006)

**(a) `flag_registry` — new machine-readable top-level section in workflow.yaml** (created by TSK-013, placed immediately BEFORE `iteration_counters:` ~:1554, i.e. after the header region so the smoke `\nagents:` header split is unaffected; `validate_workflow` only requires agents/transitions/iteration_counters — a new optional key is safe):

```yaml
flag_registry:
  derived:
    no_fix_flags_present:
      computed_from: code-implementer result
      rule: true when none of security/ui/data/test/perf_fixes_complete is set
    all_audits_complete:
      computed_from: workflow state (requested vs returned Phase 1 audits)
      rule: every requested audit returned; deployment_only counts as returned (T23c)
  workflow_state:
    express_lane:
      emitted_by: project-manager
      persists: true
      merged_into_evaluation_of: [code-reviewer, comprehensive-test-engineer]
  informational:
    verification_pass_only: {emitted_by: code-reviewer}
    forced: {emitted_by: various agents}
    blocked: {emitted_by: any agent}
    research_complete: {emitted_by: architecture-planner}
    source: {emitted_by: code-reviewer}
    deployment_complete: {emitted_by: devops-infrastructure-engineer}
    diagnostic_complete: {emitted_by: code-reviewer, consumed_by: research-diagnose command}
```

The existing INFORMATIONAL FLAGS comment block (:185–199) stays, gains `deployment_complete` (L5) and a pointer "machine-readable registry: `flag_registry`". `derived_conditions.md` fragment mirrors it (TSK-014).

**(b) Flag-contract linter (TSK-016, new smoke check):**
- FORWARD: extract every identifier from all 45 conditions (existing tokenizer). Each must be (1) a counter name (`iteration_counters` keys), (2) present in the source agent's contract (`agents/<from>.md`: keys of fenced ```json blocks + backticked identifier tokens), or (3) in `flag_registry.derived`/`workflow_state`. Anything else → hard FAIL.
- REVERSE: every emitted routing flag (agent JSON-block keys minus the universal result envelope `{status, artifacts, content, needs_user_input, questions, interview_round}` and documented PM payload fields `{tasks, task_ids, tasks_closed}`) must appear in ≥1 transition condition (any agent — e.g. `deployment_only` emitted by data agent, consumed by T23c/T13/T_AGG) OR be listed in `flag_registry.informational`. Orphans → FAIL (catches L5 class).
- STRICT evaluator: `resolve(name)` raises for identifiers outside the declared universe (all condition identifiers + counters + registry); within the universe, absent-from-row flags default False. Typos (`tests_pass→tests_passed`) become loud failures, never silent False.

**(c) Header-map exact-text mirror (TSK-012 converts, TSK-016 enforces):** the current header box-table (:26–129) uses ABBREVIATED prose (e.g. T43 row omits the `NOT test_fix_review` clauses) — normalized text comparison against it is impossible without false positives. **Decision:** TSK-012 converts the header Condition Evaluation Map to a flat, machine-parseable comment list carrying the VERBATIM YAML condition:

```
# CONDITION EVALUATION MAP (exact mirror of transitions[].condition — smoke-enforced):
# T_BA_EXIT | business-analyst → project-manager | task_type == "full"
# T01 | project-manager → architecture-planner | backlog_approved AND NOT express_lane
...one line per transition, all 45...
```

Keep the KEY RULES prose, protocol notes (P1/P2/P3) and per-agent NOTEs as comments. TSK-016 check: parse `^# (T\w+) \| (.+) → (.+) \| (.*)$` lines from the header region (before `\nagents:`), compare id-set, from, to and whitespace-normalized condition text against YAML transitions — BOTH directions, exact. Any YAML condition drift without header update now FAILs (the audit's uncaught mutation). Bonus: flat list is ~40% smaller than the box table (token economy). The generated run.md map is unaffected (generator reads transitions, not the header).

**(d) BA truth table + parser string literals (TSK-016):** after TSK-013's `==` unification, extend `_TOKEN_RE` with quoted string literals (`"[^"]*"`), `parse_atom` returns str for them; `==`/`!=` already work. Single `=` is NOT supported (none remains after TSK-013). BA rows: `task_type=="full"` → T_BA_EXIT only; `"research"` → T_BA_RESEARCH only; absent → P2 fallback (assert the documented fallback note exists; no DSL row). Existing NOT/AND/OR priorities unchanged — re-run the differential sanity.

**(e) Mutation self-probes (scratch copy via `--root`, revert):** T45a weakening → FAIL (header sync + truth table); `tests_pass→tests_passed` in T51_6 → FAIL (linter + strict resolver); header condition-text drift → FAIL; unknown flag in any condition → FAIL. Runtime target <5s (hard acceptance <30s); no network; writes only generator's own in-sync rewrites.

### D8 — AUDIT_CHECKLIST.md language and structure (TSK-009)

**Language: Russian.** Rationale: the checklist belongs to the audit/diagnostic document family — diagnostic reports are Russian by documented convention (code-reviewer.md:118 / research-diagnose template), both `*OFFICIAL-REQUIREMENTS.md` reference docs are Russian, and the user launches audits in Russian. Technical identifiers, paths, flag names, commands stay verbatim (English). Structure exactly per task file sections (a)–(f): independence rule FIRST, 4 core + 8 extended dimensions with concrete check items, live-platform checks (hyphen command form!), automation ideas, severity/report/rating conventions (4 axes /100, mean → A≥90/B≥80/C≥70/D≥60/F<60), launch via `/wf-orc:research-diagnose`. ≤500 lines. Tracked: verify `git check-ignore docs/reference/AUDIT_CHECKLIST.md` matches nothing (the `*-AUDIT*.md` ignore pattern requires a hyphen before AUDIT — `AUDIT_CHECKLIST.md` is safe; confirm at implementation).

---

## 2. Per-task change specs

### TSK-009 — docs/reference/AUDIT_CHECKLIST.md (Wave 1, ~15 turns)

- **Create** `docs/reference/AUDIT_CHECKLIST.md` (hand-written reference doc, NOT generated), Russian, ≤500 lines, structure (a)–(f) per D8 and the task file. Source material: fresh-audit report §1 (methodology/independence), §2–3 (dimensions 1–12), §5 (clean-check evidence patterns), §6 (automation ideas), §7 (rating). Reading prior reports is allowed for THIS creation task only — the independence rule governs future audit RUNS.
- Independence rule prominent and first: never read `.wf-orc/artifacts/*` prior reports / `docs/audits/` / historical reviews as evidence; `tasks/` + ADRs only as intended-design description; every conclusion from current files; double-verify each finding (file:line + excerpt + second targeted grep/read/run); programmatic checks preferred; git state only for orientation.
- Live-platform section: registered command/skill names vs documented (HYPHEN `wf-orc:research-diagnose`), orchestrate visibility in a TARGET project without touching files (H2 class), `qwen extensions update wf-orc` [Y/n] flow.
- **Acceptance:** task file criteria 1–5. **Verify:** `wc -l ≤500`; `grep -c "research:diagnose" → 0`; `git check-ignore docs/reference/AUDIT_CHECKLIST.md` → no match; all referenced paths exist; `python3 tests/test_smoke.py` green; generator ×2 zero drift.

### TSK-010 — orchestrate paths-gating removal (Wave 1, ~5 turns)

- **Edit** `skills/orchestrate/SKILL.md` frontmatter: delete `paths:` + its 4 list items (baseline lines 5–10). Keep name/description/priority. Body unchanged.
- **Acceptance:** task criteria 1–4. **Verify:** frontmatter `yaml.safe_load` parses, no `paths` key, `name == orchestrate`; `grep -n "paths:" skills/orchestrate/SKILL.md` → 0; smoke green; generator ×2 zero drift (skills not generated). Record in task file: live visibility check deferred to TSK-019 / AUDIT_CHECKLIST §live-platform.

### TSK-012 — catch-all + priorities + truth-table smoke (Wave 1, ~20 turns)

All `workflow.yaml` edits + `tests/test_smoke.py` extension. **Do NOT touch** reset rules, increment wording, BA `=` syntax, express guards (TSK-013 scope).

1. **Header conversion (D7c):** replace the box-table Condition Evaluation Map (:26–129) with the flat exact-text mirror list (45 lines, verbatim conditions). Preserve KEY RULES, P1/P2/P3 protocols, per-agent NOTEs.
2. **M2 (D2):** extend T_SEC_PASS/T_UI_PASS/T_DATA_PASS conditions (+ broadening comments); extend CATCH-ALL enumeration (:562–569) with the AP rule; add AP NOTE at T13 comment block; header notes.
3. **M3 (D3):** add unified TRANSITION PRIORITY rule to KEY RULES; per-pair winner comments at the anchors in the D3 table; PM context rule notes at T01/T70_REV + header.
4. **Smoke extension:** generalize `evaluate_condition` to accept a full counters dict (all 10) + flags dict (keep the existing PM check signature working). New truth-table check covering: Phase-2 auditors (all flag combos × iter 0..3 — zero zero-match; both-flags iter<3 → exactly VERIFY wins; conforming rows exactly one), CTE/PA both-flags rows (T51_3/T52_3 win; express variant T51_3 > T_EXPRESS_DONE), AP rows with simulated audit state (derived all_audits_complete; flagless → documented catch-all route; assert the CATCH-ALL comment enumerates AP and Phase-2 coverage), PM violation rows (backlog_approved+doc_needs_revision with context → documented winner). Assert priority-note presence in YAML (mutation probe: removing a note/guard FAILs).
5. **Regenerate** `commands/wf-orc/run.md` (condition map reflects new PASS conditions) + GEMINI/AGENTS if header-driven text propagated.
- **Acceptance:** task criteria 1–6 (45 transitions, no new IDs; zero zero-match; conforming exactly-one; smoke green; regen zero drift; `cmp GEMINI.md AGENTS.md`).
- **Verify:** `python3 -c "import yaml; yaml.safe_load(open('workflow.yaml'))"`; `python3 tests/test_smoke.py`; `python3 -m pytest tests/test_smoke.py --collect-only -q`; generator ×2 + `git status --porcelain` empty of unintended drift.

### TSK-015 — generator guards + PyYAML pin (Wave 1, ~10 turns)

- `scripts/generate_all.py:158` (`resolve_includes.replace_include`): validate `fragment_path` BEFORE joining — reject absolute paths and any `..` component (or resolve + require `is_relative_to(TEMPLATES_DIR)`); raise clean loud `ValueError` naming the offending directive.
- `:351` `FRONTMATTER_RE`: `\A---\r?\n.*?\r?\n---(?=\r?\n|$)` (CRLF tolerance; frontmatter stays at byte 0).
- `:495` `main()`: wrap `patch_readme(workflow)` in `try/except ValueError` → clean stderr message + `return 1` (same pattern as other generation failures).
- `requirements.txt:2`: `PyYAML>=5.0` → `PyYAML>=6.0.1` (lower-bound pin convention, no lockfile).
- **Acceptance:** task criteria 1–4 — guards must NOT alter valid-input behavior (generated output byte-identical). **Verify:** generator ×2 zero drift; /tmp probes: `{{INCLUDE:/etc/passwd}}` and `{{INCLUDE:../x}}` → clean ValueError exit 1; CRLF fixture → frontmatter at byte 0; README-without-markers fixture → clean message, no traceback; `pip install -r requirements.txt`; smoke green; `bash -n` unaffected; no eval/exec; safe_load preserved.

### TSK-011 — hyphen unification + check 5 + Steps 4/4 (Wave 2, ~18 turns; after TSK-010, TSK-012)

- Execute D6 inventory EXACTLY (all listed spots; re-grep `research:diagnose` first to confirm no new spots). README spots are all outside GENERATED markers → direct edits. Templates → regenerate. RELEASE-0.6.6.md: name-only replacements (leave deployment-section actualization to TSK-017).
- L8: `templates/GEMINI.md.tmpl:97` Steps item 2 → list all 4 commands incl. `/wf-orc:research-diagnose`.
- Smoke check 5: hyphen-only needles, `slash = "/wf-orc:" + path.stem`, negative colon-form assertion over live surfaces (D6).
- **Acceptance:** task criteria 1–5. **Verify:** `grep -rn "research:diagnose"` over tracked live surfaces → 0; mutation probe (reintroduce colon form in README in scratch → smoke FAIL, revert); GEMINI Steps lists 4/4; `cmp GEMINI.md AGENTS.md`; generator ×2 zero drift; smoke green; pytest collection; `bash -n scripts/install_claude.sh` + usage echo hyphen.

### TSK-013 — workflow.yaml LOW cluster (Wave 2, ~18 turns; after TSK-012)

All edits in `workflow.yaml` ONLY (fragment mirrors → TSK-014; devops annotation → TSK-017):

1. **L1:** T_BA_EXIT :326 / T_BA_RESEARCH :335 `task_type = "…"` → `==` (keep string literals). Update the two header mirror lines.
2. **L3:** header CONDITION EVALUATION RULES — add explicit merge rule: result flags are MERGED with derived flags (`no_fix_flags_present`, `all_audits_complete` — see flag_registry/derived_conditions) and workflow-state `express_lane` (emitted by PM at T01_EXPRESS :372–376, persists, merged into evaluation of T45a/T45b :669/:684, T_EXPRESS_TEST :703, T51_6 :748, T_EXPRESS_DONE :721 even though CR/CTE never emit it).
3. **L4:** `RST_APP_REVIEW_ON_T45` (:1623) trigger → "T45a/T45b fire (standard) OR T_EXPRESS_TEST fires (express equivalent) — workflow advances from application code review into the test phase". Same reset_to_zero/must_not_reset. Rationale: in express, CR CAN re-run via the T51_3→CI→T34 bug-fix loop, so the same stale-counter protection applies. `T70_REV` (:829) condition += ` AND NOT express_lane`; **completeness preservation:** extend `T_PM_FORCE_TERMINATE` (:861) with ` OR (express_lane AND documentation_needs_revision AND NOT backlog_approved AND NOT workflow_complete AND documentation_iteration < 3)` — otherwise express+doc_revision+iter<3 becomes a NEW zero-match. The extension is disjoint from all other PM transitions (verify in truth table). Notes + header mirror lines for both.
4. **L5:** `deployment_complete` → INFORMATIONAL FLAGS comment (:185–199) + `flag_registry.informational`.
5. **L7:** rewrite increment comment (:1548–1553) + add `increment_on` per counter in `iteration_counters` (:1554+):

   | Counter | increment_on |
   |---|---|
   | code_review_iteration | T43 |
   | test_fix_review_iteration | T43_TEST |
   | perf_fix_review_iteration | T43_PERF |
   | infrastructure_review_iteration | T_DEVOPS_REVIEW_FAIL |
   | security_verification_iteration | T_SEC_VERIFY |
   | ui_verification_iteration | T_UI_VERIFY |
   | data_verification_iteration | T_DATA_VERIFY |
   | test_iteration | T51_3 |
   | performance_iteration | T52_3 |
   | documentation_iteration | T70_REV, T70_RETRY |

   Rule text: "Increment exactly once per fix cycle — when the enumerated `increment_on` transition fires (AFTER evaluating the result, BEFORE launching its target). Entry/paired transitions (T_CODE_TO_*, T_DEVOPS_REVIEW, T34, T70) do NOT increment." **Documented exception:** documentation_iteration lists TWO triggers because T70_REV (PM-requested revision) and T70_RETRY (TDW self-retry) are disjoint re-launch paths — exactly one fires per TDW re-launch; T70_RETRY must increment or its iter>=3 forced exit (T70) would be unreachable. This satisfies the acceptance intent (unambiguous enumeration, one increment per cycle).
6. **L13:** `quality_metrics` (:1188–~1269) — add `business-analyst` entry (12/12): e.g. "TZ/context documents complete" target 100%, "task_type present in every result" target true, "Interview state file maintained" target true.
7. **flag_registry section (D7a)** created here (derived / workflow_state / informational incl. deployment_complete + diagnostic_complete).
- **Acceptance:** task criteria 1–6. **Verify:** YAML parses; `grep 'task_type =' workflow.yaml` → only `==`; header mirror lines match changed conditions; smoke green (PM rows unaffected — row 7 still fires base FORCE_TERMINATE clause); generator ×2 zero drift; regen run.md if propagated; `cmp`.

### TSK-014 — fragments consistency + regen (Wave 3, ~20 turns; after TSK-011/012/013)

Edits in `templates/fragments/` + `templates/commands/run.md.tmpl` + `templates/GEMINI.md.tmpl` + `skills/orchestrate/SKILL.md` (reset bullet), then ONE regeneration pass:

1. **M1:** `forced_progress.md:12–14` injection rule → ALL 9 forced-variant agents, each with its counter trigger and forced flag: CR (`code_review_iteration`, also test_fix/perf_fix counters for T45 force → `code_review_pass`), SEC (`security_verification_iteration` → `security_verification_pass`), UI (`ui_verification_iteration` → `ui_verification_pass`), DATA (`data_verification_iteration` → `data_verification_pass`), CTE (`test_iteration` → `tests_pass`), PA (`performance_iteration` → `performance_pass`), TDW (`documentation_iteration` → `documentation_complete`), DEVOPS (`infrastructure_review_iteration` → `deployment_complete:true` + `infrastructure_code_needs_review:false`), PM (`documentation_iteration` → `workflow_complete`). Generalized injection text: "FINAL ITERATION: return your forced-pass Result-Format variant with `forced: true`, document unresolved issues in content/report, do not loop." Checklists expecting forced:true from CTE/PA (qwen:52, claude:42) become spec-backed — no checklist change.
2. **M5:** pseudocode rewrite per D5 (fragment Step 4).
3. **L12:** Claude Platform-Specific Note — remove "Use `list_agents` to check status" bullet, replace with completion-notification mechanism (already described in the Claude Step-2 block); backoff code → `await sleep(1000 * 2 ** (attempt - 1));` (1s/2s/4s — matches "Exponential backoff" text and research-diagnose guidance). Qwen-section `list_agents` usage stays (out of finding scope).
4. **L6:** `glossary.md:6` example → `security_audit_complete_no_findings: true` (grep-verified real flag).
5. **L3 mirror:** `derived_conditions.md` — add `express_lane` workflow-state section with the merge rule, text identical to TSK-013 YAML header; note derived flags merge into evaluation.
6. **L7 mirror:** the ambiguous increment wording lives in `templates/commands/run.md.tmpl:123` (NOT a fragment — verified): replace "each time a **loop transition fires**" with the explicit `increment_on` rule (one increment per fix cycle, named transition; entry transitions do not increment). `initialize_counters.md` — add pointer line to `increment_on` enumeration.
7. **L4 mirror:** reset wording "when T45a/T45b fire" → add T_EXPRESS_TEST in `initialize_counters.md`, `templates/GEMINI.md.tmpl` reset Rule, `skills/orchestrate/SKILL.md` counter-reset bullet (workflow.yaml already canonical from TSK-013).
- **Acceptance:** task criteria 1–6. **Verify:** `grep "FINAL ITERATION" templates/` covers 9 agents; no first-match `break`; no `list_agents` in Claude note; glossary flag grep-verified; derived_conditions ≡ YAML header text; generated commands carry no "each time a loop transition fires"; generator ×2 zero drift; `cmp`; run.md map ≡ YAML; smoke green.

### TSK-016 — smoke hardening + checklist paths (Wave 3, ~20 turns; after TSK-011/012/013)

- `tests/test_smoke.py`: implement D7(b) linter (forward + reverse + strict resolver), D7(c) header exact-text sync check, D7(d) string-literal parser + BA truth table, D7(e) mutation self-probes. New checks registered in CHECKS + pytest `test_*` wrappers. Keep all existing checks green; runtime <5s target.
- **M6:** `tests/qwen-compatibility-test.md:58` and `tests/claude-compatibility-test.md:51`: `docs/testing/coverage-report.md` → `.wf-orc/artifacts/testing/coverage-report.md`.
- Optional if budget allows: express/deployment_only end-to-end mini-simulation. Full simulator / installer fuzz+shellcheck CI / token-budget regression → backlog follow-up, NOT this task.
- **Acceptance:** task criteria 1–5. **Verify:** smoke all PASS; pytest collection includes every check; 4 mutation probes FAIL in scratch (`--root` copy) and revert; `grep -rn "docs/testing/coverage-report" tests/` → 0; git tree clean after run.

### TSK-017 — AP contradiction + devops note + RELEASE actualization + docs/architecture tracking (Wave 3, ~12 turns; after TSK-013)

1. **M4 (D4):** `agents/architecture-planner.md:238–240` — rewrite IMPORTANT point 1 (findings INCLUDED, forwarding explanation); example :215–231 stays canonical.
2. **L5 agent side:** `agents/devops-infrastructure-engineer.md` Result Format (:169, :190) — annotate `deployment_complete` as informational (not consumed by routing; mirrors flag_registry). Keep the flag.
3. **L9:** `docs/reference/RELEASE-0.6.6.md:35–37` — replace stale "deferred / 9 commits ahead / installed pre-diagnose" claims with the executed deployment record (2026-12-03, TSK-008, push `69a71ea..e405348`, extension 0.6.6), preserving the deferral decision as history. Do not revert TSK-011's name fixes.
4. **L14 (Q2=A):** `.gitignore` — add `!docs/architecture/` + `!docs/architecture/**` after the `docs/*` rule (mirror the docs/reference convention). `git add docs/architecture/` — 7 existing files (4 docs + ADR-001…003) PLUS this plan + ADR-004…006 = 11 files at execution time; track ALL present. Update `docs/reference/FILE_STRUCTURE.md` docs-convention note (docs/reference + docs/architecture tracked in the extension repo).
- **Acceptance:** task criteria 1–5. **Verify:** no "Do not include audit findings reports" remains; `git check-ignore docs/architecture/system-architecture.md` → no match; `git ls-files docs/architecture` lists all files; smoke green; generator ×2 zero drift; no deletions.

### TSK-018 — atomic version bump 0.6.7 (Wave 4, ~8 turns; after TSK-009…017)

Per README Step 6 (:394–414, list includes workflow.yaml): `workflow.yaml` version field + 5 manifests (gemini-extension.json, .claude-plugin/plugin.json, .codex-plugin/plugin.json, .cursor-plugin/plugin.json, .hermes-plugin/plugin.yaml) + 2 test-checklist headers + README live mentions (outside GENERATED markers) + any other live `0.6.6` spots. **EXCLUDE historical records:** `docs/reference/RELEASE-0.6.6.md`, `.wf-orc/artifacts/*`, `tasks/done/*`. Regenerate; `cmp GEMINI.md AGENTS.md`; smoke (check 4 enforces); ONE atomic commit. Do NOT push, touch `~/.qwen/extensions`, or create RELEASE-0.6.7.md (tech-docs-writer at docs stage).
- **Verify:** programmatic version sweep over tracked live files → 0 discrepancies; smoke green; generator ×2 zero drift; exactly one bump commit; tree clean.

### TSK-019 — deploy (Wave 5, POST-WORKFLOW, orchestrator-only, ~6 turns)

AUTHORIZED (Q1=A). Execute ONLY after: code-reviewer pass → tests pass → performance pass → devops review → docs complete → PM `workflow_complete: true` → tree clean (everything committed). Procedure per task file: `git push github main` → `printf 'y\n' | qwen extensions update wf-orc` → verify installed copy ≡ repo (`diff -rq`), versions 0.6.7, **H1 live** (registered `wf-orc:research-diagnose`, no colon form), **H2 live** (orchestrate visible in a TARGET project session without touching extension files), `cmp` installed GEMINI/AGENTS, gitCommit metadata == pushed HEAD, AUDIT_CHECKLIST present. Record evidence in task file → DONE. NO deploy during waves 1–4 or review/test/docs stages.

---

## 3. Wave sequencing, parallelism, commits

| Wave | Tasks | Parallelism | Gate before next wave |
|---|---|---|---|
| 1 | TSK-009, TSK-010, TSK-012, TSK-015 | parallel-safe (disjoint files: new doc / skill / workflow.yaml+smoke / scripts+requirements) | smoke green; generator ×2 zero drift; `cmp` |
| 2 | TSK-011, TSK-013 | sequential recommended (TSK-011 touches smoke check 5; TSK-013 touches workflow.yaml after TSK-012 surgery; disjoint files otherwise) | smoke green incl. hyphen check 5; `grep research:diagnose` live → 0 |
| 3 | TSK-014 → TSK-016 → TSK-017 | TSK-014 first (regen order: YAML canonical → fragments → one regen); TSK-016 after (consumes registries + flat header); TSK-017 independent of 014/016 (agents/docs/.gitignore) — may run parallel with TSK-016 | smoke green with ALL new checks; mutation probes pass; docs/architecture tracked |
| 4 | TSK-018 | single atomic bump | version sweep 0 discrepancies; one commit |
| 5 | TSK-019 | orchestrator, post-workflow only | full pipeline green + PM workflow_complete + clean tree |

- One LOCAL commit per task (`TSK-0NN: <summary>`); TSK-018 exactly one atomic commit. **No push during implementation** (constraint lifted solely for TSK-019).
- Same-file ordering hazards resolved by waves: workflow.yaml (012→013), test_smoke.py (012→011→016), SKILL.md (010→011→014 reset bullet), RELEASE-0.6.6.md (011 name-only → 017 section), templates/GEMINI.md.tmpl (011 → 014 reset rule), tests checklists (011 names → 016 paths).
- After EVERY wave: `python3 scripts/generate_all.py` ×2 → `git status --porcelain` shows only intended changes; `cmp GEMINI.md AGENTS.md`; `python3 tests/test_smoke.py`.

## 4. Bug-fix extension sweep (analogous-pattern coverage)

The fresh audit already swept programmatically (full truth tables, flag inventory, 35-spot grep). This plan closes the WHOLE class, not just reported instances:

- **M2 dead-ends:** ALL 12 agents now have a documented no-match exit — CR (flagless→pass fallback), PM (FORCE_TERMINATE + terminal), TDW (T70_RETRY), CTE/PA (NOT-clauses), devops (broad T67), CI (derived no_fix_flags_present), BA (P2), Phase-1 auditors (catch-all T23a/b/c), **AP + Phase-2 auditors (this wave)**. No agent remains without a fallback.
- **M3 overlaps:** every multi-match pair found by the audit gets a decisive winner (D3 table) — including the express variant T51_3 vs T_EXPRESS_DONE the audit noted parenthetically.
- **M1 injection:** all 9 forced-variant agents covered (not just the 4 reported); checklist expectations become spec-backed.
- **H1 naming:** all 35 grep hits inventoried incl. generated surfaces, install usage, nested command prompt, smoke needles — not only the README spots.
- **L7 increments:** all 10 counters enumerated (incl. the documentation_iteration dual-path exception), not just the cited example pairs.
- **L14 tracking:** exception covers the whole docs/architecture tree incl. new wave-2 artifacts.
- **H2 gating:** all 14 skills' `paths:` reviewed — only orchestrate wrongly gated; pm-task-tracker/domain gating confirmed correct-by-design.

## 5. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Header box-table → flat mirror conversion (TSK-012) is a large comment diff | review noise; accidental condition-text typo | flat lines are VERBATIM copies of YAML conditions; TSK-016 sync check enforces equality both directions; conversion is comment-only (zero runtime behavior change) |
| Smoke parser changes (string literals, strict resolver, counters dict) break existing 8 checks | false FAILs block waves | keep PM check signature/rows intact; differential sanity re-run; strict resolver raises only OUTSIDE the declared universe (absent-within-universe still defaults False) |
| T70_REV express guard creates a new PM zero-match | deadlock regression | paired T_PM_FORCE_TERMINATE extension (TSK-013 item 3) + truth-table row proving completeness |
| Phase-2 PASS broadening changes conforming-result routing | wrong route on normal results | NOT-clause only fires when findings flag absent/false; conforming XOR results provably fire exactly one (truth tables mandatory) |
| Regen diffs expected beyond the edited task (run.md map, GEMINI/AGENTS) | perceived drift | expected and reviewed: condition changes propagate to run.md map via generator; zero-drift check run after every regen |
| .gitignore exception semantics (parent-dir exclusion) | files silently stay untracked | mirror the proven docs/reference two-line pattern; verify `git check-ignore` + `git ls-files` in TSK-017 acceptance |
| RELEASE-0.6.6.md double-edit conflict (011 vs 017) | lost edits | strict scope split: 011 = name-only string replacements; 017 = deployment section; sequential waves |
| Flag-linter false positives on payload/envelope keys | smoke red on clean tree | explicit envelope exclusion set (D7b); registry created BEFORE linter (wave 2 → wave 3) |
| Turn budgets (≤25/task): TSK-012 (header conversion + tables) and TSK-016 (4 new checks) are the tightest | LOOP_DETECTED / incomplete task | mechanical edits are batch-scriptable; if a task approaches budget, split smoke additions into a follow-up commit WITHIN the same task scope — do not drop acceptance criteria |
| AUDIT_CHECKLIST.md accidentally gitignored (`*-AUDIT*.md` patterns) | protocol file absent on github | pattern requires hyphen before AUDIT; `git check-ignore` verification in acceptance |
| Deploy before pipeline green | partial state pushed | TSK-019 gated on PM workflow_complete + clean tree; orchestrator-only execution |

## 6. Phase 1 audit decision

**No specialized audits needed** (`security_requirements_exist=false`, `ui_needed=false`, `data_design_needed=false`, `no_specialized_audits_needed=true`, `deployment_only=false`):

- **Security:** changes are DSL comments/conditions, documentation, test tooling and defensive generator guards on a TRUSTED input surface (repo templates). No auth, API, PII, secrets or new external attack surface is introduced; the generator guards (L11) and PyYAML pin (L10) are themselves the security hardening, fully specified here. The fresh audit's security dimension (§3.3) found no exploitable issue beyond these LOW items.
- **UI/UX:** no user-facing application interface is created or changed (markdown docs and CLI tooling only); WCAG not applicable.
- **Data engineering:** no ETL/SQL/data modeling; workflow.yaml is a configuration DSL, not a data pipeline.

Standard post-implementation pipeline (code-reviewer → tests+performance → devops review → tech-docs → PM) still applies in full; TSK-019 deploy follows it.

## 7. Definition-of-Done cross-check (architecture task)

1. Mandatory architecture files exist (wave 1: system-architecture.md, implementation-plan.md, data-flow.md, component-specifications.md) + this wave-2 plan ✓
2. ADRs for every significant new decision: ADR-004 (catch-all), ADR-005 (priorities), ADR-006 (registry + header mirror) ✓ — H1/H2/M4/M5 resolutions follow existing canonical sources (no new decision, documented in plan)
3. Audit flags explicit (§6) ✓
4. Bug-fix extension sweep (§4) ✓
5. Risk assessment (§5) ✓
6. deployment_only=false ✓
7. Not a research workflow ✓
