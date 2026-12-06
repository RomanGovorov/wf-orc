# Implementation Plan — wf-orc Audit Fix Wave (v0.6.6)

**Author:** architecture-planner | **Date:** 2026-12-03 | **Target version:** 0.6.6
**Source:** diagnostic audit `.wf-orc/artifacts/diagnostics/diagnostic-2026-12-03.md` (5 MEDIUM + 8 LOW, all verified at HEAD `31c2be4`), approved backlog `tasks/backlog.md`, task files `tasks/active/TSK-001..007`.
**Scope:** 12 findings fixed in-repo (M1–M4, L1–L8). M5 (deployment) is OUT OF SCOPE — user decision B (2026-12-03), TSK-008 DEFERRED in `tasks/done/`.

---

## 1. Hard constraints (apply to every task)

1. **NO `git push`. NO changes to `~/.qwen/extensions/wf-orc`.** All commits LOCAL.
2. **Generated files** (`AGENTS.md`, `GEMINI.md`, `commands/wf-orc/*.md`, README marker sections) change ONLY via `templates/` + `scripts/generate_all.py`. Never hand-edit. `GEMINI.md` must stay byte-identical to `AGENTS.md` (`cmp`).
3. **workflow.yaml is single source of truth:** transition IDs unique, `from`/`to` valid, mutual exclusivity intact, header Condition Evaluation Map in sync. The map inside `commands/wf-orc/run.md` is auto-generated (`{{GENERATED:condition_evaluation_map}}` at `templates/commands/run.md.tmpl:106`) — it propagates via regeneration, never hand-edit.
4. Do not delete files. Do not modify `.env`.
5. Version bump 0.6.6 happens ONLY in TSK-007 (atomic, after all fixes).
6. Each task ≤25 code-implementer turns; one local commit per task after its verification passes.

## 2. Waves, ordering, commits

| Wave | Tasks | Notes |
|---|---|---|
| 1 | TSK-001 → TSK-003 → TSK-002 | File-independent, but 001 and 003 both regenerate — run **sequentially** in this order to avoid interleaved regeneration diffs. 002 (SKILL.md, hand-edited, no regeneration) may run any time. |
| 2 | TSK-004 | Needs final transition semantics (003) and diagnostic naming (001). |
| 3 | TSK-005, then TSK-006 | 005 depends on 001–004; 006 depends on 004 (same file `install_claude.sh` — usage text first, rollback second). |
| 4 | TSK-007 | Single atomic version bump + final full verification. |

Commit message convention: `fix(<area>): <summary> (TSK-00N, <findings>)`, e.g. `fix(generator): frontmatter-first command generation (TSK-001, M4/L5/L6)`. TSK-007: `chore(release): bump version to 0.6.6 (TSK-007, L3)`. **7 local commits, no push.**

After EVERY task that touches templates/generator/workflow.yaml: run `python3 scripts/generate_all.py` twice → second run zero diff (`git diff --stat` on generated files empty relative to first run), `cmp GEMINI.md AGENTS.md` identical.

---

## 3. TSK-001 — Generator frontmatter order + diagnose template fixes (M4, L5, L6)

### 3.1 M4 — AUTO-GENERATED comment after frontmatter

**Files:** `scripts/generate_all.py` (edit), regenerate all 4 commands.

Current state (verified): `AUTO_GENERATED_HEADER` defined at `scripts/generate_all.py:346`; prepended unconditionally at `:362` (`content = AUTO_GENERATED_HEADER + content`). Qwen `parseMarkdownCommand` requires `/^---\n/` at byte 0 → description lost for all 4 commands.

**Exact change:**

1. Keep `AUTO_GENERATED_HEADER` unchanged (line ~346).
2. Add above `generate_file`:

```python
# Qwen parseMarkdownCommand requires frontmatter at byte 0 (/^---\n/).
# Insert the AUTO-GENERATED comment AFTER the frontmatter block when present;
# prepend it for files without frontmatter (GEMINI.md/AGENTS.md context files).
FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---(?=\n|$)", re.DOTALL)

def insert_auto_generated_header(content):
    m = FRONTMATTER_RE.match(content)
    if m:
        rest = content[m.end():].lstrip("\n")
        return content[:m.end()] + "\n\n" + AUTO_GENERATED_HEADER + rest
    return AUTO_GENERATED_HEADER + content
```

3. Replace line ~362 `content = AUTO_GENERATED_HEADER + content` with `content = insert_auto_generated_header(content)`.

**Resulting command layout (all 4 files):**
```
---
description: ...
---

<!-- AUTO-GENERATED from templates — DO NOT EDIT manually. Regenerate with: python3 scripts/generate_all.py -->

# wf-orc — ...
```

**GEMINI.md/AGENTS.md ordering — verified, keep comment-first:** `templates/GEMINI.md.tmpl:1` starts with `# wf-orc` (no frontmatter). Qwen loads context files as raw text (no frontmatter parsing); current comment-first layout is proven working. The regex simply doesn't match → prepend path unchanged → zero content change for GEMINI/AGENTS from M4 alone. Do NOT add frontmatter to GEMINI.md.tmpl.

**Acceptance:** all 4 `commands/wf-orc/*.md` match `^---\n`, contain non-empty `description:` inside frontmatter, comment appears after the closing `---`; Claude Code also uses frontmatter-first convention, so the flattened copies installed by `install_claude.sh` benefit without script changes.
**Verify:**
```bash
python3 scripts/generate_all.py && python3 scripts/generate_all.py && git diff --stat
for f in commands/wf-orc/*.md; do head -1 "$f" | grep -q '^---$' || echo "FAIL $f"; done
cmp GEMINI.md AGENTS.md
```

### 3.2 L5 — diagnose template boilerplate (CR → STOP, no transitions)

**File:** `templates/commands/research-diagnose.md.tmpl` (edit TEMPLATE, not the generated copy).

Current state: line 71 `{{INCLUDE:fragments/orchestrator_verification_protocol.md}}` pulls the shared fragment whose examples use `subagent_type="project-manager"` and whose "#### 4. Evaluate Transitions" section filters `workflow_yaml.transitions` — contradicting the diagnose route (code-reviewer → report → STOP; no diagnostic process exists in workflow.yaml).

**Exact change:** replace the INCLUDE directive at line 71 with an inline adapted section (~40–60 lines) in the diagnose template ONLY:
- Keep steps 1–3 of the protocol (launch verification via `list_agents`/status check, JSON parse, `needs_user_input` → P1 relay, `blocked` → P3 retry-once-then-report), with ALL examples using `subagent_type="code-reviewer"`.
- Replace "Evaluate Transitions" with **"#### 4. No Transition Evaluation — STOP"**: the diagnostic route is command-specific orchestration (analogous to the preliminary step in `full.md`); `workflow.yaml` models no diagnostic process. Do NOT filter/evaluate transitions (T43/T45 etc. are application-review transitions and do not apply). On `diagnostic_complete: true` → proceed to "### 3. Return Results" and STOP. If the result lacks `diagnostic_complete`, log the contract violation, report what was returned, and STOP — never route to implementation.
- Keep a one-line retry/timeout note (3 attempts, then document and stop).

**Do NOT modify `templates/fragments/orchestrator_verification_protocol.md`** — shared by run/research/full; their behavior must stay unchanged.

**Acceptance:** generated `commands/wf-orc/research-diagnose.md` contains no `project-manager` launch example, no "Evaluate Transitions" section, explicit STOP-after-report instruction; `grep -c 'project-manager' commands/wf-orc/research-diagnose.md` = 0.

### 3.3 L6 — task-scoped diagnostic report names

**Files:** `agents/code-reviewer.md:115` and `:134` (direct edit — agent files are not generated); `templates/commands/research-diagnose.md.tmpl:67`.

**Exact change:** replace all three occurrences of
`.wf-orc/artifacts/diagnostics/diagnostic-<date>.md` with
`.wf-orc/artifacts/diagnostics/diagnostic-<TSK-ID-or-slug>-<date>.md`
and add a naming note (once in `agents/code-reviewer.md` Diagnostic Review section, once in the template's report instruction):
> Use the TSK ID when the launch prompt references a task (e.g. `diagnostic-TSK-012-2026-12-03.md`); otherwise a short kebab-case slug of the investigated issue (e.g. `diagnostic-odata-414-2026-12-03.md`). Date format `YYYY-MM-DD`. Re-runs of the same task on the same day overwrite by design (idempotent); different tasks never collide.

**Class check (bug-fix extension):** grep for date-only artifact names across agents/templates/skills/commands found ONLY this cluster (3 source locations + 1 generated copy). All other agent artifacts are already task-scoped (`review-<TSK-ID>.md`, `implementation-report-<TSK-ID>.md`, etc.). The manual `tests/*-compatibility-test-<date>.md` copy convention is a human checklist, not an agent artifact — out of scope, noted.

**Acceptance + verify:**
```bash
python3 scripts/generate_all.py   # ×2, zero diff on second run
grep -rn "diagnostic-<date>" agents/ templates/ commands/   # → no matches
grep -c "diagnostic-<TSK-ID-or-slug>-<date>" agents/code-reviewer.md templates/commands/research-diagnose.md.tmpl  # ≥2 / ≥1
cmp GEMINI.md AGENTS.md
```

**Expected diff:** all 4 command files (header relocation), `agents/code-reviewer.md`. GEMINI/AGENTS unchanged by this task.

---

## 4. TSK-002 — orchestrate skill diagnose routing (M1)

**File:** `skills/orchestrate/SKILL.md` (hand-edited, NOT generated). Currently 0 occurrences of "diagnose" (verified).

**Exact changes** (wording source: `templates/GEMINI.md.tmpl:11` auto-activation row and `:29` Quick Start row):
1. Frontmatter `description` (line 3): add diagnostic triggers — `'diagnose', 'investigate', 'check why', 'root cause', 'debug'` — to the trigger list.
2. `paths:` (lines 5–9): add `- commands/wf-orc/research-diagnose.md`.
3. Task Types table (lines 15–21): add row
   `| "diagnose", "investigate", "check why", "root cause", "debug" | /wf-orc:research-diagnose | code-reviewer | CR → diagnostic report → stop |`
   (place between research and full rows, matching GEMINI.md.tmpl order).
4. Step 2 (line 26): command list → `(/wf-orc:run, /wf-orc:research, /wf-orc:research-diagnose, /wf-orc:full)`.
5. Step 8 (line 33): "or stops (research)" → "or stops (research / diagnose)".
6. Critical Rules: extend "Research stops early" bullet → "**Research/diagnose stop early**: `/wf-orc:research` stops after architecture-planner; `/wf-orc:research-diagnose` stops after code-reviewer (no implementation)".

**Acceptance:** `grep -c diagnose skills/orchestrate/SKILL.md` ≥ 4; 4 table rows ↔ 4 commands; entry agent code-reviewer; file ≤500 lines (currently ~50; skill-splitting standard safe); frontmatter valid YAML.
**Verify:** `python3 -c "import yaml,io; t=open('skills/orchestrate/SKILL.md').read(); fm=t.split('---')[1]; yaml.safe_load(fm); print('OK')"` + `wc -l skills/orchestrate/SKILL.md`.

---

## 5. TSK-003 — workflow.yaml PM terminal contract + stale rule (M2, L4)

### 5.1 M2 — design decision (see ADR-001)

**New conditions (final, exact):**

```yaml
# T_PM_COMPLETE (workflow.yaml ~line 843)
condition: workflow_complete OR documentation_iteration >= 3

# T_PM_FORCE_TERMINATE (workflow.yaml ~line 858)
condition: NOT backlog_approved AND NOT workflow_complete AND NOT documentation_needs_revision AND documentation_iteration < 3
```

Rationale:
- `workflow_complete` is the flag PM actually emits (`agents/project-manager.md` Result Format "Workflow complete"; note at `:176` "PM never emits documentation_complete" stays TRUE).
- The `OR documentation_iteration >= 3` clause is REQUIRED, not optional: it preserves the original deadlock guard — PM returning `documentation_needs_revision: true` at iter≥3 (T70_REV requires `<3`) must still terminate. Dropping it (bare `workflow_complete`) would re-open that deadlock.
- `NOT express_lane` is DROPPED from FORCE_TERMINATE: express-lane finals emit `workflow_complete` → T_PM_COMPLETE; an express-lane flag-less result is a contract violation and must hit the catch-all (previously NO transition fired — the express gap).
- `NOT documentation_complete` is DROPPED: PM never emits it (dead clause).
- `AND documentation_iteration < 3` is ADDED to FORCE_TERMINATE to keep mutual exclusivity with the iter≥3 clause of T_PM_COMPLETE (flag-less result at iter≥3 → forced termination via T_PM_COMPLETE, exactly one transition).

### 5.2 M2 truth table — ALL PM outgoing transitions

Flags from the PM **result**; `doc_iter` = `documentation_iteration` from workflow state; `express_lane` below = PM result flag for T01/T01_EXPRESS (state tracking for downstream agents is unchanged). Contract-conformant PM results carry exactly one routing flag.

| # | PM result | doc_iter | T01 | T01_EXPRESS | T70_REV | T_PM_COMPLETE | T_PM_FORCE_TERMINATE | Fires |
|---|-----------|----------|-----|-------------|---------|---------------|----------------------|-------|
| 1 | `backlog_approved`, ¬express_lane | 0 | **T** | F | F | F | F | T01 → architecture-planner |
| 2 | `backlog_approved`, `express_lane` | 0 | F | **T** | F | F | F | T01_EXPRESS → code-implementer |
| 3 | `documentation_needs_revision` | <3 | F | F | **T** | F | F | T70_REV → tech-docs-writer |
| 4 | `documentation_needs_revision` | ≥3 | F | F | F | **T** | F | T_PM_COMPLETE (forced pass; protocol violation documented) |
| 5 | `workflow_complete` (normal final, any iter) | any | F | F | F | **T** | F | T_PM_COMPLETE → _terminal |
| 6 | `workflow_complete` (express-lane final; express_lane=true in state) | any (0 in express) | F | F | F | **T** | F | T_PM_COMPLETE → _terminal |
| 7 | flag-less / invalid result | <3 | F | F | F | F | **T** | T_PM_FORCE_TERMINATE (log protocol error) |
| 8 | flag-less / invalid result | ≥3 | F | F | F | **T** | F | T_PM_COMPLETE (forced progress) |

- Rows 1–2: `doc_iter=0` at backlog stage (counter only increments in the documentation phase, which follows backlog approval) → no overlap with the iter≥3 clause. A PM result re-emitting `backlog_approved` at the final stage is a contract violation.
- Row 6: T01_EXPRESS evaluates `backlog_approved` from the RESULT (absent at final) — state `express_lane` no longer blocks any terminal transition.
- **Exactly one transition fires in every row.** Catch-all coverage: rows 7–8 (any result matching nothing else terminates).
- Contract-violating multi-flag results (e.g. `backlog_approved` + `workflow_complete` both true) are outside the contract; add a priority note to T_PM_COMPLETE: *"If a contract-violating result matches both a routing and a terminal transition, prefer the terminal one."*

### 5.3 Exact edit list (workflow.yaml)

| Location (current lines) | Change |
|---|---|
| Header map PM rows `:42–46` | T_PM_COMPLETE row → `workflow_complete OR documentation_iteration >= 3`; T_PM_FORCE_TERMINATE row → `NOT backlog_approved AND NOT workflow_complete AND NOT doc_needs_revision AND iter < 3` (keep box formatting) |
| Informational-flags bullet `:186–187` | REMOVE `workflow_complete` from the "not used for routing" list (it is now consumed by T_PM_COMPLETE). Add a line to KEY RULES or the PM agent note: "`workflow_complete` (project-manager): routing flag consumed by T_PM_COMPLETE (terminal)." |
| PM agent note `:218–225` | "T_PM_COMPLETE fires when documentation is complete OR documentation_iteration >= 3" → "T_PM_COMPLETE fires when PM sets `workflow_complete=true` OR `documentation_iteration >= 3` (forced pass)". Keep "PM MUST set workflow_complete=true". |
| T_PM_COMPLETE comment `:836–839` + condition `:843` + note `:846–850` | New condition per §5.1; rewrite comment/note: covers normal final, express-lane final, forced pass (iter≥3, incl. PM still emitting documentation_needs_revision — protocol violation, force-terminate); add terminal-priority note per §5.2. |
| T_PM_FORCE_TERMINATE comment `:851–854` + condition `:858` + note `:860–863` | New condition per §5.1; rewrite: true catch-all for flag-less/invalid PM results at iter<3; express_lane no longer excluded; iter≥3 flag-less results terminate via T_PM_COMPLETE instead. |
| modification_rules `:1339` (L4) | `- rule: When passing artifacts, always reference the file path in docs/` → `- rule: When passing working artifacts between agents, reference their path in .wf-orc/artifacts/ (project documentation stays in docs/)` |

**Do NOT touch** any other transition, counter, or reset rule. Transition count stays **45**; processes stay **11**; no new IDs.

### 5.4 Downstream surfaces (M2)

- `agents/project-manager.md`: note `:176` remains true — keep. Phase 7 step 5: append one sentence: "The orchestrator ends the workflow via `T_PM_COMPLETE` (`workflow_complete OR documentation_iteration >= 3`)." No other PM contract changes.
- `templates/fragments/workflow_completion.md:3`: already consistent (completes on `workflow_complete: true`); add "(transition `T_PM_COMPLETE`)" after the first mention for explicitness. This fragment is included by `run.md.tmpl:152` only → affects `commands/wf-orc/run.md` after regeneration.
- `templates/GEMINI.md.tmpl:77` (rule 9) already says completion = `workflow_complete: true` — consistent, no change.
- `docs/reference/*`: grep verified NO stale terminal-condition statements — no changes.
- `commands/wf-orc/run.md` Condition Evaluation Map: auto-regenerated from workflow.yaml — **no hand edit**.

**Acceptance + verify:**
```bash
python3 - <<'EOF'
import yaml, re
wf = yaml.safe_load(open('workflow.yaml'))
ts = wf['transitions']; ids = [t['id'] for t in ts]
assert len(ids) == len(set(ids)) == 45
agents = {a['id'] for a in wf['agents']}
assert all(t['from'] in agents and (t['to'] in agents or t['to'] == '_terminal') for t in ts)
header = open('workflow.yaml').read().split('\nagents:')[0]
assert all(i in header for i in ids), 'header map gap'
pm = {t['id']: t['condition'] for t in ts if t['from'] == 'project-manager'}
print(pm)  # eyeball against §5.1
EOF
python3 scripts/generate_all.py   # ×2, zero diff; run.md map shows new PM conditions
grep -n "file path in docs/" workflow.yaml   # → no matches
cmp GEMINI.md AGENTS.md
```
Plus the TSK-005 smoke check 7 (PM simulation) once available; until then, manual evaluation of the §5.2 truth table against the two new condition strings.

---

## 6. TSK-004 — docs surfaces sync (M3, L1, L2)

Depends on TSK-001 (naming) + TSK-003 (semantics/counts). **Re-grep every line reference before editing — lines shift after earlier waves.**

### 6.1 README.md (hand-authored sections only)

Marker sections `:222–239` (agents_table) and `:241–256` (counters_table) are generator-managed — content unchanged this wave, do NOT hand-edit.

| Location (diagnostic refs) | Change |
|---|---|
| `:69–71` tree `commands/wf-orc/` | add `research-diagnose.md` |
| `:153` "yields …" | add `/wf-orc:research-diagnose` |
| `:173–175` Claude Usage table | add row `\| /wf-orc:research-diagnose <task> \| Investigate issues, find root cause \|` |
| `:191–193` Qwen Commands table | add row `\| /wf-orc:research-diagnose \| Diagnostic \| code-reviewer \| Investigate issues, find root cause \|` |
| `:196–200` "Other Platforms" natural-language trigger list (verified missing) | add line: `"diagnose", "investigate", "check why", "root cause", "debug" → Diagnostic workflow` |
| `:282–284` "What gets generated" | add research-diagnose row |
| `:325–327` tree `templates/commands/` | add `research-diagnose.md.tmpl` |
| `:354–356`, `:367–369` Step 2/Step 3 | enumerate 4 commands/templates |
| `:440`, `:466`, `:536` audit verification prompts | enumerate 4 commands |
| `:517` "Process definitions (10 processes)" | → **11** (verified `len(wf['processes'])=11`) |
| any other counts | transitions stay 45, agents 12, skills 14, fragments 15 — verify against post-TSK-003 reality |
| testing/verification section | add one line: `python3 tests/test_smoke.py` (automated smoke test, TSK-005; coordinate wording — if TSK-005 lands later, it adds this line itself) |

### 6.2 tests/*.md (M3 tests part)

`tests/qwen-compatibility-test.md`, `tests/claude-compatibility-test.md`: add diagnose test cases — (a) 4th command present (`commands/wf-orc/research-diagnose.md` / flattened `commands/research-diagnose.md`), (b) frontmatter parsed: `description` visible in slash-command registry (M4 regression check), (c) trigger routing: "diagnose"/"root cause" → orchestrate skill → `/wf-orc:research-diagnose` → code-reviewer → STOP. **Do NOT touch version headers** (TSK-007 owns them).

### 6.3 docs/reference/FILE_STRUCTURE.md (L1)

- Working-artifacts tree (after `reviews/` block, ~`:101`): add
  ```
  ├── diagnostics/               # Diagnostic reports (code-reviewer, diagnostic mode)
  │   └── diagnostic-<TSK-ID-or-slug>-<date>.md
  ```
- code-reviewer placement section (`:193–194`): add line
  `- **Diagnostic reports** (working): .wf-orc/artifacts/diagnostics/diagnostic-<TSK-ID-or-slug>-<date>.md`
  — naming MUST match TSK-001 exactly.

### 6.4 scripts/install_claude.sh (L2 — usage text ONLY)

Post-install echo block (`:149–152`): add
`echo "  /wf-orc:research-diagnose <task> -- Investigate issues, find root cause"`
between research and full lines. Rollback logic is TSK-006 — do not touch here.

**Acceptance + verify:**
```bash
grep -c "research-diagnose\|research:diagnose" README.md        # covers all enumerations
grep -rn "wf-orc:full" README.md | wc -l                        # no 3-command-only list remains (manual review of each hit)
grep -n "11 processes" README.md
grep -n "diagnostics/" docs/reference/FILE_STRUCTURE.md
grep -n "research:diagnose" scripts/install_claude.sh
grep -c diagnose tests/qwen-compatibility-test.md tests/claude-compatibility-test.md  # ≥1 each
grep -n "0\.6\.5" tests/*.md                                    # still 0.6.5 (untouched)
python3 scripts/generate_all.py && cmp GEMINI.md AGENTS.md      # idempotency preserved
```

---

## 7. TSK-005 — automated smoke test (L7)

**Create:** `tests/test_smoke.py`. **Design:** ADR-003. Stdlib + PyYAML only (`requirements.txt` already has `PyYAML>=5.0` — unchanged). Entry: `python3 tests/test_smoke.py` → exit 0/1, per-check `PASS/FAIL` lines. pytest-compatible function names (`test_*`) as a bonus, no pytest dependency.

**Check contract (all assertions DYNAMIC — no hardcoded "0.6.6" or absolute counts):**

| # | Check | Guards | Method |
|---|---|---|---|
| 1 | Generation idempotency | generator drift | sha256 of `AGENTS.md`, `GEMINI.md`, `commands/wf-orc/*.md`, `README.md` BEFORE; run `subprocess.run([sys.executable, 'scripts/generate_all.py'])` ×2; hashes AFTER identical. Non-mutating content-wise (generator rewrites identical bytes); safe on dirty tree — no `git diff` reliance. |
| 2 | GEMINI ≡ AGENTS | context drift | byte comparison |
| 3 | Command frontmatter first | **M4** | every `commands/wf-orc/*.md` matches `^---\n`, frontmatter block parses, non-empty `description:`; AUTO-GENERATED comment NOT before first `---` |
| 4 | Version agreement | **L3** | `workflow.yaml.version` == 5 manifests (`gemini-extension.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `.hermes-plugin/plugin.yaml`) == `tests/*.md` header regex `wf-orc version:\*\* ([0-9.]+)` |
| 5 | Diagnose presence | **M1/M3** | `research-diagnose`/`research:diagnose` in `skills/orchestrate/SKILL.md`, `README.md`, `AGENTS.md`, both `tests/*.md`; template + generated command exist; `len(glob templates/commands/*.md.tmpl) == len(glob commands/wf-orc/*.md)`; every command stem appears in README |
| 6 | workflow.yaml structure | DSL integrity | parses; unique transition IDs; from/to valid (`_terminal` allowed); every agent has ≥1 outgoing; counter owners exist; every transition ID appears in header text before `\nagents:` (Condition Evaluation Map coverage); README process-count claim (regex `(\d+) processes`) == `len(wf['processes'])` |
| 7 | PM terminal contract | **M2** | mini condition evaluator over the flag vocabulary (AND/OR/NOT, identifiers → result flags default False, `documentation_iteration` numeric from simulated state). Assert the §5.2 truth table rows 1–8: exactly one transition fires per row; `{workflow_complete:true}` ± express_lane → T_PM_COMPLETE; flag-less iter<3 → T_PM_FORCE_TERMINATE |
| 8 | Cross-surface counts | drift | `len(glob agents/*.md) == len(wf['agents'])`; skills count (`glob skills/*/SKILL.md`) == README claim if present (regex), else report count informationally |

**Pre-fix failure requirement:** checks 3, 5, 7 must FAIL on the pre-fix state classes. Spot-verify by temporary mutation in a **scratch copy** (`cp -r` to /tmp, mutate, run, discard): (a) prepend a comment before frontmatter in a command → check 3 fails; (b) remove diagnose row from SKILL.md copy → check 5 fails; (c) restore old T_PM conditions in workflow.yaml copy → check 7 fails. Never commit mutations. (Checks 1–2 run the real generator — in scratch-copy mode point the test at the copy via a `--root` argument or cwd-relative resolution; simplest: resolve all paths relative to `Path(__file__).parent.parent` so a copied tree tests itself.)

**Acceptance:** exits 0 on the fixed repo; per-check output; no new dependencies; zero content diff on tracked files after run; README/tests mention the run command.
**Verify:** `python3 tests/test_smoke.py; echo $?` → 0; `git diff --stat` → empty (content-wise).

---

## 8. TSK-006 — install_claude.sh rollback (L8)

**File:** `scripts/install_claude.sh`, atomic-swap block (`:127–136`).

**Exact change** — replace the unconditional `mv "$STAGING_DIR" "$PLUGIN_DIR"` with a guarded move + rollback:

```bash
BACKUP_DIR="${PLUGIN_DIR}.bak.$$"
if [[ -d "$PLUGIN_DIR" ]]; then
    mv "$PLUGIN_DIR" "$BACKUP_DIR"
fi
if ! mv "$STAGING_DIR" "$PLUGIN_DIR"; then
    echo "Error: failed to install staged files; rolling back previous installation..." >&2
    if [[ -d "$BACKUP_DIR" ]]; then
        if ! mv "$BACKUP_DIR" "$PLUGIN_DIR"; then
            echo "CRITICAL: rollback failed. Previous installation preserved at: $BACKUP_DIR" >&2
        fi
    fi
    exit 1
fi
rm -rf "$BACKUP_DIR"
trap - EXIT  # Clear the trap since staging dir is now the plugin dir
```

Invariants preserved:
- `set -euo pipefail` unchanged; `if ! mv` is exempt from `set -e` by design.
- EXIT trap (`rm -rf "$STAGING_DIR"`) unchanged — after a failed final mv it cleans the leftover staging dir; it never touches BACKUP_DIR/PLUGIN_DIR → no double-move, no deletion of the restored installation.
- First `mv` failure (PLUGIN→BACKUP): `set -e` aborts, PLUGIN_DIR intact, trap cleans staging — already safe, unchanged.
- Success path (backup removal, trap clear) byte-identical behavior.
- Rollback-failure path leaves `.bak.$$` in place with an explicit message (uninstall's orphan cleanup remains a separate, later concern — unchanged).
- No new unguarded `rm -rf`.

**Acceptance + verify:**
```bash
bash -n scripts/install_claude.sh
shellcheck scripts/install_claude.sh   # if available — no new warnings
# Failure simulation in scratch dir (CLAUDE_HOME override):
#   install once normally; then make final mv fail (e.g. chattr +i on target parent
#   or a same-name FILE at $PLUGIN_DIR path created after backup move via a wrapper);
#   simplest deterministic harness: run with a PATH-shim `mv` that fails on the
#   staging→plugin argument pair, in a scratch CLAUDE_HOME.
# Assert: previous installation intact at $PLUGIN_DIR, exit ≠ 0, clear message.
# Normal path: run twice → idempotent, same result.
```
Do NOT run the failure simulation against the real `~/.claude` — scratch `CLAUDE_HOME` only. (Note: `~/.qwen/extensions/wf-orc` is untouched by this script anyway.)

---

## 9. TSK-007 — atomic version bump 0.6.6 (L3)

Depends on TSK-001…006. ONE commit.

**Surfaces (verified):**
1. `workflow.yaml:2` — `version: "0.6.5"` → `"0.6.6"` (verified: line 1 is the title comment, version key at :2)
2. `gemini-extension.json:4`
3. `.claude-plugin/plugin.json:5`
4. `.codex-plugin/plugin.json:4`
5. `.cursor-plugin/plugin.json:5`
6. `.hermes-plugin/plugin.yaml:2`
7. `tests/qwen-compatibility-test.md:8` (`wf-orc version:** 0.6.5`)
8. `tests/claude-compatibility-test.md:8`

Then sweep: `grep -rn "0\.6\.5"` over tracked files — update any reference denoting the CURRENT version (README examples, docs/reference, templates); LEAVE historical references (docs/reviews/*, docs/audits/*, changelog-style mentions, task files, diagnostic reports) intact. Generator embeds no version in output (only `validate_versions()` consistency check) — regeneration after the bump must report "all manifests at 0.6.6" and stay idempotent.

**Acceptance + verify:**
```bash
python3 scripts/generate_all.py    # "Version check: all manifests at 0.6.6"; ×2 zero diff
python3 tests/test_smoke.py        # exit 0 incl. dynamic version check
grep -rn "0\.6\.5" --include="*.md" --include="*.json" --include="*.yaml" . | grep -v -e docs/reviews -e docs/audits -e tasks/ -e .wf-orc -e docs/audit -e review-  # only intentional historical refs
cmp GEMINI.md AGENTS.md
git add -A && git commit -m "chore(release): bump version to 0.6.6 (TSK-007, L3)"   # LOCAL only
```

**End of workflow execution:** TSK-008 stays DEFERRED (do not re-open). Deployment instructions live in `tasks/done/TSK-008_deploy-push-and-refresh-extension.md`.

---

## 10. Bug-fix extension analysis (class coverage)

| Bug class | All vulnerable locations checked | Covered by |
|---|---|---|
| M4 comment-before-frontmatter | Only generator output has this pattern; agents (12/12) and skills (14/14) are hand-authored with frontmatter at line 1 (diagnostic-verified); GEMINI/AGENTS have no frontmatter (context loading, proven safe) | TSK-001 generator fix + smoke check 3 |
| M1/M3 feature-not-propagated | Full surface inventory: orchestrate SKILL.md, README (12+ spots incl. natural-language trigger list), FILE_STRUCTURE.md, install usage, tests/*.md, version manifests. `uninstall_claude.sh` verified: no command enumeration → no change needed | TSK-002/004/007 + smoke checks 4/5/8 |
| L6 date-only artifact names | grep across agents/templates/skills/commands: only the diagnose cluster (3 source spots). All other artifacts task-scoped | TSK-001 |
| M2 terminal-contract gap | All 5 PM outgoing transitions analyzed (§5.2 truth table); other 11 agents' terminal/catch-all branches verified clean by diagnostic §5 — untouched | TSK-003 + smoke check 7 |
| L8 failed-mv stranding | install_claude.sh only atomic-swap site; uninstall orphan cleanup analyzed, left unchanged | TSK-006 |

## 11. Risk notes

1. **Expected regeneration diff:** M4 relocates the comment in ALL 4 command files — large-looking but mechanical diff; review by layout, not line-by-line. TSK-003 additionally changes the PM rows of run.md's auto-generated map (+ workflow_completion fragment sentence). GEMINI/AGENTS content changes ONLY if GEMINI.md.tmpl changes — not planned this wave.
2. **Two regenerators in wave 1:** run TSK-001 → TSK-003 sequentially; regenerate + zero-diff check after each. Parallel execution in one tree risks interleaved diffs.
3. **M2 forced-pass semantics:** flag-less PM result at iter≥3 now terminates via T_PM_COMPLETE (row 8) instead of FORCE_TERMINATE — intentional (forced progress); FORCE_TERMINATE note must say it fires only at iter<3. Express-lane flag-less finals now force-terminate (previously: no transition) — intentional gap closure.
4. **Smoke test false confidence:** dynamic assertions only; a hardcoded "0.6.6" would break at the next bump. Pre-fix failure spot-verification (scratch copies) is an acceptance criterion, not optional.
5. **M5 remains open by user decision:** installed extension stays stale (no diagnose command) until TSK-008 is executed manually later. Nothing in this wave may touch `~/.qwen/extensions/wf-orc` or push.
6. **L8 rollback vs trap:** EXIT trap removes STAGING only; rollback moves BACKUP→PLUGIN. On double failure, `.bak.$$` is preserved with a CRITICAL message — never auto-deleted.
7. **README line drift:** all §6 line refs are pre-wave; re-grep before each edit.
8. **Version sweep over-reach:** historical audit/review documents legitimately contain 0.6.5 — do not "fix" history.

## 12. Phase 1 audit decision

- `security_requirements_exist: false` — no auth, network, PII, or compliance surface changes. L8 is local-file robustness in an install script that already has guarded `rm` and staging; the rollback adds no new attack surface. The smoke test executes only trusted in-repo code (generator) and reads repo files — no external input.
- `ui_needed: false` — no user interface; all surfaces are CLI/docs/config.
- `data_design_needed: false` — no ETL, data model, or query work; workflow.yaml is a DSL config, not a data pipeline.
- `deployment_only: false` — code changes required (generator, shell, python test, DSL).

No specialized audits requested → proceed directly to code-implementer after this plan.

---
---

# Wave 5 — twelfth independent audit fixes (TSK-032…034, target v0.6.10)

**Author:** architecture-planner | **Date:** 2026-12-04 | **Baseline:** main @ `0c367a7` == `github/main`, tree clean, v0.6.9 (installed Qwen + Claude ≡ repo)
**Inputs:** `.wf-orc/artifacts/diagnostics/diagnostic-fresh-audit-12-2026-12-04.md` (rating A/94.0; 0 CRITICAL / 0 HIGH / 1 MEDIUM / 4 LOW, all PM-re-verified), `tasks/backlog.md` Wave 5 section (APPROVED, Q1=A round 2), `tasks/active/TSK-032…034`.
**Document relationship:** sections 1–12 above are the HISTORICAL wave-1 record (v0.6.6, TSK-001…007) — byte-unchanged by this append. Wave-2 plan: `implementation-plan-wave2.md`; wave-3/4 plans: `.wf-orc/artifacts/implementation/implementation-plan-wave{3,4}.md` (working artifacts). This Wave 5 section is the live plan for TSK-032…034.
**User decision (binding):** Q1=A — bump 0.6.9→0.6.10 inside the wave, repo-only (TSK-034 LAST implementation task, local commit, NO push). Deploy = W5-D1 follow-up, DEFERRED, separate authorization.

> **Token hygiene (D5, binding for this document and all wave edits):** the verbatim M1 fabricated-tool identifier and the verbatim L1 old attribution phrase are deliberately NOT reproduced in this plan — they live in `tasks/active/TSK-032/033` and audit §5 (gitignored surfaces). TSK-032's acceptance greps `docs/` for the M1 identifier (must stay 0 hits) and TSK-033's acceptance requires no live surface to carry the L1 old phrase. Edits below are anchored by file:line + branch/section, which uniquely identifies each spot. Line anchors are baseline-relative — re-grep before editing; lines SHIFT as edits land.

## W5.1 Hard constraints (apply to every wave-5 task)

1. **Repo-only:** NO `git push`, NO `qwen extensions update`, NO Claude install. Installed copies stay 0.6.9. No `.env` changes. No deletions.
2. **Generated files** (`AGENTS.md`, `GEMINI.md`, `commands/wf-orc/*.md`, README marker blocks 252–286) change ONLY via `templates/` + `python3 scripts/generate_all.py` ×2 zero drift; `cmp GEMINI.md AGENTS.md` byte-identical.
3. **DSL frozen:** all 45 transition conditions, counters, states, processes, flag_registry, header Condition Evaluation Map — BYTE-UNCHANGED. workflow.yaml edits are confined to `file_conventions.agent_file_responsibilities` (L2 cluster), the P1 orchestrator-protocol COMMENT block (L4 note), and the `version:` field (TSK-034). No new transitions, no condition edits → no ADR required (see D4).
4. **Historical surfaces byte-immutable:** `docs/reference/RELEASE-*.md` (0.6.6…0.6.9), `tasks/done/`, `docs/audits/`, `docs/reviews/`, past audit artifacts/reports, wave-1/2 plan sections, ADR-001…009. Wave-1 design records (e.g. component-specifications "8 checks", implementation-plan §7) keep their historical counts BY DESIGN — they describe the wave-1 state, not the live system; do NOT "actualize" them.
5. One local commit per task (git-log style, see W5.7); ≤25 code-implementer turns per task; smoke 20/20 after every task (check count stays 20 — no smoke edits planned).
6. Mutation/probe runs ONLY on scratch copies (`/tmp`, `--root`); repo tree clean after every run.

## W5.2 Design decisions (binding for implementers)

**D1 — M1: real wait semantics + illustrative-pseudocode marker (TSK-032).** Replace the fabricated blocking-await call in the `status === "running"` branch with notification-driven semantics consistent with the fragment's existing Platform-Specific Notes (Qwen: completion notifications in later turns + `list_agents` roster; Claude: completion notification carries the result, no roster). Add a one-line illustrative-pseudocode note listing the helper names as NON-platform-tools. The platform-tool-name linter (audit §7.8) is OUT of scope → follow-up W5-LINT (PM decision 2). Both template sources get the fix; the 4 generated commands change via regeneration only.

**D2 — L4: mapping note, NOT format unification (TSK-033).** Justification (per TSK-033's "justify if unifying" clause — we do NOT unify): the two BA `questions` shapes are contracts of DIFFERENT protocol stages — `{id,text,type}` is the agent→orchestrator interview-result shape whose `id`s are functionally required to correlate answers in the relaunch prompt (`"User answers: q1='…'"`); `{question,options}` is the Ask-User decision shape shared by all 12 agents. The live tool payload `{question, header, options(2-4)}` is a THIRD shape (orchestrator→tool). Unifying the agent-side shapes would ripple into the P2 contract, interview-state persistence, the relaunch-prompt format and 7+ rendered surfaces for a LOW finding — disproportionate. The transformation belongs to the orchestrator's relay step and is documented there (mapping note in BA + `user_interaction.md` P1 + workflow.yaml P1 comment). Precedent: TSK-022 «make claims true», low-ripple.

**D3 — L2 whole-class completion (TSK-033).** The extension protocol (W5.3) found 5 additional inventory gaps of the same class as L2. All are fixed in the SAME TSK-033 commit (same YAML section + FILE_STRUCTURE, zero DSL impact, no new files) — fixing only the audited spot would leave the class alive (Bug Fix Extension Protocol). Style follows the PM precedent at workflow.yaml:1598 (wildcard family + explicit task-specific variant annotation) and FILE_STRUCTURE's wildcard placement families.

**D4 — No new ADR.** Wave 5 makes no architectural decision: no DSL/contract/structure change, no new component, no pattern selection. It corrects documentation to match the EXISTING architecture (conventions already established by TSK-022/028 and ADR-001…009). Decision rationale is recorded here (D1–D3) and in the implementation report; ADR numbering stays at 009.

**D5 — Token hygiene.** See the note above. Additionally: do not quote the L3 old MANIFESTS line (it reads as 6 manifests; acceptance forbids any live surface claiming 6) — reference it by `system-architecture.md:20` and write only the NEW wording.

## W5.3 Bug Fix Extension Protocol — results (mandatory, completed 2026-12-04)

Method: full grep census over `templates/`, `agents/`, `skills/`, `commands/`, `GEMINI.md`, `AGENTS.md`, `workflow.yaml`, `docs/`, `tests/` on baseline HEAD. Illustrative pseudocode helpers (control-flow stand-ins, never claimed as platform mechanisms) are distinguished from platform-mechanism claims (identifiers presented as real tools inside «Qwen Code:»/«Claude Code:» blocks or platform notes).

| Class | Census result | Disposition |
|---|---|---|
| **M1** (invented platform tools) | Awaited-identifier census across orchestration surfaces: `agent` (real), `Agent` (real, Claude), `list_agents` (real), `sleep` (illustrative backoff helper), and the M1 fabricated identifier — **exactly 6 occurrences: 2 template sources + 4 generated commands, no others**. Backtick tool-call census: `agent(`/`Agent(`/`list_agents(` only, plus `get_nomenclature(` in architecture-planner.md:137 — an illustrative DOMAIN-function example in the Bug Fix Extension Protocol text, not a platform claim. `parallel_execution.md`, orchestrate SKILL.md, GEMINI/AGENTS, workflow.yaml protocol comments: real mechanisms only (completion notifications, `run_in_background`, roster). No `send_message`/`task_stop`/`tool_search` claims anywhere. Helper names (`parse_json`, `sleep`, `apply_context_scoping`, `evaluate_condition`, `apply_priorities`, `launch`, `buildPrompt`) exist ONLY in the same 2 template sources → covered by D1's note. | **No scope extension.** TSK-032 as scoped covers the whole class. |
| **L2** (inventory gaps) | L2 confirmed (data-findings-report: FILE_STRUCTURE:132 + data agent:223, YAML grep=0). **5 analogues found:** (a) `docs/performance/optimization-recommendations.md` — in PA agent:147 + FILE_STRUCTURE:70/:209, YAML grep=0; (b–e) four task-specific variant families documented in agents + FILE_STRUCTURE wildcard families but absent from YAML creates: `implementation-report-<TSK-ID>` (CI:319), `profiling-report-<TSK-ID>` (PA:142), `load-test-results-<TSK-ID>` (PA:143), `infrastructure-review-<TSK-ID>` (devops:148); (f) FILE_STRUCTURE's own data-agent placement section (:192–195) omits data-findings-report.md although its tree (:132) lists it. All other working/final artifact paths: 3-source agreement verified (BA/PM/AP/security/ui-ux/CTE/TDW families clean; PM wildcard :1598 covers both workflow-complete names). | **All folded into TSK-033** (W5.5 L2 block) — same section, same commit. |
| **L3** (double-counts / inaccurate enumerations) | system-architecture.md:20 is the ONLY double-count (Hermes listed twice → reads as 6). All other count claims verified consistent: 12 agents / 45 transitions / 10 counters / 11 processes / 7 states / 14 skills / 4 commands / 15 fragments / 20 smoke checks (README, system-architecture:8/:32, component-specifications:34 «5 manifests», orchestrate SKILL, test checklists). **1 analogue found:** README verification prompts omit `.claude-plugin/plugin.json` from BOTH manifest enumerations — §7 «Plugin manifests» (:510–512) and code-reviewer prompt §2 (:561) list 4 of 5. Hand-authored sections (outside GENERATED markers 252–286). Wave-1 historical records («8 checks» etc.) are NOT defects (constraint 4). | **README analogue folded into TSK-033** (W5.5 L3 block). |
| **L4** (questions/JSON contract divergence) | `{id,text,type}` exists ONLY in business-analyst.md:40–41; all 12 agents share the `{question,options}` Ask-User shape — no other divergent format. P1 relay surfaces mapped: workflow.yaml comment :192–207; `user_interaction.md` (INCLUDE'd ONLY into run.md.tmpl:150); one-line summaries in full/research/diagnose templates + GEMINI.md.tmpl:76 (no format detail → no change needed there). Smoke: `questions` is envelope (RESULT_ENVELOPE :483); check_ba_contract needles only the YAML P2 FALLBACK phrases (untouched by the note); no P1-format needle exists. | **Mapping note per D2**, placed in BA + user_interaction.md + YAML P1 comment; needle phrases preserved. |

**Observation (no edit, not wave scope):** `.wf-orc/artifacts/implementation/` also holds ad-hoc `implementation-plan-wave{3,4}.md` working files not listed in FILE_STRUCTURE's implementation/ tree. That area is gitignored/disposable and no agent File Naming Notes claims those names — optional follow-up for the artifact-path contract test (W4-FUZZ), NOT a defect of the L2 class (which concerns documented contract surfaces).

## W5.4 TSK-032 — M1 real wait semantics (wave 1, ~8 turns)

**Files (edit ONLY these 2 sources):** `templates/fragments/orchestrator_verification_protocol.md`, `templates/commands/research-diagnose.md.tmpl`. Generated renders (via generator only): run.md, full.md, research.md (fragment INCLUDE at run.md.tmpl:54 / full.md.tmpl:57 / research.md.tmpl:41) + research-diagnose.md (adapted inline copy).

**Edit 1 — fragment, Step 2 Qwen block, `status === "running"` branch (:40–43).** Replace the fabricated await statement with notification-driven semantics. Binding replacement (CI may adapt wording, not semantics):

```javascript
} else if (myAgent.status === "running") {
  // Agent still running — there is NO blocking wait tool on either platform.
  // Yield this turn; the completion notification for result.task_id arrives
  // in a later turn. Re-check the list_agents roster then if needed.
  return; // resume verification when the notification arrives
}
```

**Edit 2 — fragment, illustrative-pseudocode note.** Insert after the intro CRITICAL paragraph (before `### Step-by-Step Verification`):

```markdown
> **Illustrative pseudocode:** the JavaScript blocks describe control flow, not literal API calls. Helper names (`parse_json`, `sleep`, `apply_context_scoping`, `evaluate_condition`, `apply_priorities`, `launch`, `buildPrompt`) are NOT platform tools. Real platform mechanisms referenced: `agent`/`Agent` (launch), `list_agents` (Qwen roster), completion notifications (both platforms — waiting is notification-driven, never a tool call).
```

**Edit 3 — diagnose template, adapted Step 2 Qwen block (:107–109).** Same branch replacement as Edit 1 (code-reviewer context; keep the surrounding adapted prose).

**Edit 4 — diagnose template, one-line note** before its Step 1 launch block:

```markdown
> **Illustrative pseudocode:** helper names (`parse_json`, `sleep`) are NOT platform tools; real mechanisms are `agent`/`Agent`, `list_agents` (Qwen roster), and completion notifications.
```

**Do NOT touch:** the Claude blocks (already real semantics), Platform-Specific Notes, retry/backoff block (`sleep` is covered by the note), Common Mistakes, Diagnostic Commands (real shell), Summary Checklist. GEMINI.md.tmpl does not INCLUDE this fragment → GEMINI/AGENTS content unchanged by TSK-032.

**Acceptance (task file + these):**
- `grep -rn "<M1 identifier>" templates/ commands/ agents/ skills/ docs/ workflow.yaml` → **0 hits** (identifier verbatim in TSK-032/audit §5; this plan deliberately does not reproduce it — keep it that way in ALL wave edits and reports placed under docs/).
- Both sources carry real wait semantics consistent with surrounding prose + the illustrative note; all 4 commands updated via generator only.
- Regen ×2 zero drift; `cmp GEMINI.md AGENTS.md`; smoke 20/20 exit 0 (check_diagnose needles unaffected); tree clean.
- One local commit; NO push; installed untouched.

## W5.5 TSK-033 — L1–L4 docs/inventory cluster + extension analogues (wave 2, ~12 turns, after TSK-032)

One commit covering all items below + regeneration. Source files disjoint from TSK-032 except shared regen surfaces.

### L1 — Phase-1 launch attribution

**File:** `templates/fragments/phase1_aggregation.md:3` (renders ONLY into `commands/wf-orc/run.md` — INCLUDE at run.md.tmpl:56; verify render set via generator). Replace the sentence's attribution (old wording quoted in TSK-033/audit §5 L1) with:

```markdown
Phase 1 audits (security, UI/UX, data) are **requested by** `architecture-planner` (result flags) and **launched by the orchestrator** based on the architecture document. They may all be needed, none, or any subset.
```

Must stay consistent with the fan-out sentence at :6 («the orchestrator launches all matching auditors in one message») — unchanged. No other fragment carries the wrong attribution (census W5.3; BA:122 «launched by the orchestrator» is correct).

### L2 + extension — workflow.yaml inventory (file_conventions ONLY) + FILE_STRUCTURE

All edits in `file_conventions.agent_file_responsibilities` (section :1578+). Neither the generator nor smoke parses this section (verified) → zero generated-surface impact; regen still run per convention. `yaml.safe_load` must stay valid.

1. **data-engineering-architect creates** — insert BEFORE the findings entry (:1642), matching FILE_STRUCTURE tree order:
   `- .wf-orc/artifacts/data/data-findings-report.md (working artifact)`
2. **performance-analyst creates** — add the missing final doc (near the benchmarks entry):
   `- docs/performance/optimization-recommendations.md (final documentation)`
3. **Variant-family alignment (PM precedent :1598)** — convert these exact-name entries to wildcard + variant annotation:
   - CI :1651 → `- .wf-orc/artifacts/implementation/implementation-report*.md (working artifact; task-specific variant implementation-report-<TSK-ID>.md)`
   - PA :1685 → `- .wf-orc/artifacts/performance/profiling-report*.md (working artifact; task-specific variant profiling-report-<TSK-ID>.md)`
   - PA :1686 → `- .wf-orc/artifacts/performance/load-test-results*.md (working artifact; task-specific variant load-test-results-<TSK-ID>.md)`
   - devops :1699 → `- .wf-orc/artifacts/infrastructure/infrastructure-review*.md (working artifact; task-specific variant infrastructure-review-<TSK-ID>.md)`
4. **FILE_STRUCTURE.md data-agent placement (:192–195)** — add:
   `- **Data findings report** (working): `.wf-orc/artifacts/data/data-findings-report.md``
   (tree :132 already lists it; this makes all three sources fully agree).

**Acceptance:** `grep -c data-findings-report workflow.yaml` ≥ 1; `grep -c optimization-recommendations workflow.yaml` ≥ 1; programmatic 3-source cross-check (YAML × FILE_STRUCTURE × agents' File Naming Notes) passes for ALL families incl. the 4 variants (TSK-028 precedent); DSL sections byte-unchanged (`git diff workflow.yaml` touches only file_conventions + P1 comment); smoke 20/20.

### L3 + extension — manifest enumerations

1. **`docs/architecture/system-architecture.md:20`** — replace the MANIFESTS line (old wording double-counts Hermes; see audit §5 L3) with:
   `MANIFESTS (version-synced): gemini-extension.json + 4 plugin manifests (.claude-plugin, .codex-plugin, .cursor-plugin, .hermes-plugin) — 5 manifests total`
   The actual version-synced file set is unchanged (smoke check 4 unaffected). Do NOT touch the historical «Changes introduced by this wave» section or any other wave-1 doc.
2. **README.md :510–512 (§7 Plugin manifests) and :561 (code-reviewer prompt §2)** — add `.claude-plugin/plugin.json` to both enumerations (currently 4 of 5). Hand-authored sections, outside GENERATED markers (252–286) — direct edit allowed. No other README count claim changes.

**Acceptance:** MANIFESTS line reads as exactly 5; no live surface claims 6; both README lists enumerate all 5 manifests; README tree ≡ disk (no files added/removed).

### L4 — questions mapping note (D2)

Three placements; existing P1 needle phrases («Extract the `questions` array», «Re-launch the SAME agent», «User answers: q1='…'», P2 FALLBACK phrases) stay byte-intact — insert, don't rewrite.

1. **`templates/fragments/user_interaction.md`** — after Relay Protocol step 6 (end of the numbered list, before the business-analyst task_type paragraph), add:

```markdown
**Question-format mapping (orchestrator relay):** agent results carry `questions` in one of two shapes — the Ask-User shape `{question, options:[{label, description}]}` (all 12 agents) or the BA interview shape `{id, text, type}` (business-analyst interview rounds). Both are agent→orchestrator result contracts, NOT tool-call payloads. At relay time the orchestrator maps them into the live question tool (`ask_user_question` / `AskUserQuestion`: `{question, header, options(2-4)}`): `question`/`text` → `question`; synthesize a short `header`; `options` → tool options (normalize to 2–4). Open text questions (`type:"text"`, no options) get synthesized plausible options or rely on the tool's automatic free-text «Other» escape. Interview `id`s (q1, q2, …) correlate answers in the relaunch prompt.
```

2. **`agents/business-analyst.md`** — in the User Interaction Protocol section, after the relaunch-prompt line (~:48), add:

```markdown
**Relay mapping:** the interview `{id, text, type}` shape is the agent→orchestrator result contract. The orchestrator transforms it into the live `ask_user_question`/`AskUserQuestion` payload `{question, header, options(2-4)}` at relay time (`text`→`question`, synthesized `header`; open text questions rely on the automatic free-text «Other» escape); your `id`s correlate the answers in the relaunch prompt. Do NOT emit tool-call payloads yourself — option-based decisions use the Ask User When Uncertain shape below.
```

3. **`workflow.yaml` P1 comment block** — insert new comment lines immediately AFTER the step-4 line («When a result no longer carries needs_user_input, evaluate transitions normally.»), keeping ALL existing P1 lines byte-unchanged:

```yaml
#        Question-format mapping: agent `questions` arrive as {question, options}
#        (Ask-User shape, all agents) or {id, text, type} (BA interview shape).
#        The orchestrator maps them to the live tool payload {question, header,
#        options(2-4)}: text/question → question, synthesize header, normalize
#        options to 2-4; open text questions rely on the automatic free-text
#        «Other» escape. Interview ids correlate answers in the relaunch prompt.
```

The one-line relay summaries (full/research/diagnose templates, GEMINI.md.tmpl:76) carry no format detail → unchanged. After edit: verify P1 needle phrases identical across YAML/fragment/run.md (manual needle check, audit §2.4 precedent); smoke check_ba_contract unaffected.

**TSK-033 wave acceptance:** regen ×2 zero drift; GEMINI ≡ AGENTS; smoke 20/20 exit 0; tree clean; historical surfaces empty diff; one local commit; NO push; installed untouched.

## W5.6 TSK-034 — atomic bump 0.6.9 → 0.6.10 (wave 3, LAST implementation task, ~6 turns)

Per README Step 6 (:415–437). Baseline census (verified 2026-12-04): exactly **8 live surfaces** carry 0.6.9; README/GEMINI/AGENTS/FILE_STRUCTURE/docs-architecture/orchestrate-SKILL carry NO live current-version claim (only historical RELEASE pointers + illustrative 0.6.3→0.6.4 sed examples — leave untouched). Re-verify by grep at implementation time.

| # | Surface | Anchor | Form |
|---|---|---|---|
| 1 | `workflow.yaml` | :2 | `version: "0.6.10"` (quoted) |
| 2 | `gemini-extension.json` | :4 | `"version": "0.6.10"` |
| 3 | `.claude-plugin/plugin.json` | :5 | `"version": "0.6.10"` |
| 4 | `.codex-plugin/plugin.json` | :4 | `"version": "0.6.10"` |
| 5 | `.cursor-plugin/plugin.json` | :5 | `"version": "0.6.10"` |
| 6 | `.hermes-plugin/plugin.yaml` | :2 | `version: 0.6.10` (unquoted) |
| 7 | `tests/qwen-compatibility-test.md` | :8 | `- **wf-orc version:** 0.6.10` |
| 8 | `tests/claude-compatibility-test.md` | :8 | `- **wf-orc version:** 0.6.10` |

Generator embeds no version (TSK-029 precedent) → regen ×2 zero drift expected; run it anyway. Do NOT create RELEASE-0.6.10.md (tech-docs-writer at docs stage). Historical surfaces (RELEASE-0.6.6…0.6.9.md, tasks/done/, docs/audits/, docs/reviews/) byte-IMMUTABLE.

**Acceptance:** smoke 20/20 (check 4 version agreement ×8); regen ×2 zero drift; GEMINI ≡ AGENTS; ONE atomic local commit, LAST implementation task; NO push / NO extension update / NO Claude install; installed stays 0.6.9.

## W5.7 Ordering, commits, regeneration

Sequential waves (shared regeneration surfaces; source files disjoint):

1. **TSK-032** → commit `fix(templates): real wait semantics + illustrative-pseudocode note in verification protocol (TSK-032, M1)`
2. **TSK-033** → commit `fix(docs): phase1 attribution + artifact inventory completion + manifest enumerations + questions mapping note (TSK-033, L1-L4 + extension analogues)`
3. **TSK-034** → commit `chore(release): bump version to 0.6.10 (TSK-034, Q1=A)`

After EVERY task: `python3 scripts/generate_all.py` ×2 → second run zero diff; `cmp GEMINI.md AGENTS.md`; `python3 tests/test_smoke.py` → 20/20 exit 0; `git status` clean after commit. Expected regenerated diffs: TSK-032 → 4 commands (run/full/research/research-diagnose); TSK-033 → run.md only (phase1 + user_interaction fragments render into run.md; BA agent + FILE_STRUCTURE + system-architecture + README hand-authored sections are direct edits); TSK-034 → none (no version in generated output). GEMINI/AGENTS content unchanged across the whole wave (no GEMINI.md.tmpl edit planned).

## W5.8 Wave-level acceptance criteria

- All 5 audit findings + 6 extension analogues (W5.3: L2 ×5 incl. FILE_STRUCTURE placement line, L3 ×1 README) dispositioned in TSK-032/033; coverage 5/5 + class-complete.
- M1 identifier grep over `templates/ commands/ agents/ skills/ docs/ workflow.yaml` → 0 hits.
- `grep -c data-findings-report workflow.yaml` ≥ 1; 3-source inventory agreement programmatic check passes.
- No live surface claims 6 manifests; both README verification lists enumerate 5.
- P1 needle phrases intact across YAML/fragment/commands; mapping note present in 3 placements.
- DSL: `git diff 0c367a7..HEAD -- workflow.yaml` shows changes ONLY in file_conventions, P1 comment, version field — 45 conditions / 10 counters / 7 states / 11 processes / flag_registry / header map byte-unchanged.
- Smoke 20/20 (check count unchanged), pytest 20 passed; generator ×2 zero drift; GEMINI ≡ AGENTS.
- Historical surfaces: `git diff 0c367a7..HEAD -- docs/reference/RELEASE-*.md tasks/done/ docs/audits/ docs/reviews/` EMPTY.
- 3 local commits, NO push; installed copies untouched (0.6.9); no `.env`; no deletions; tree clean.

## W5.9 Risk notes

1. **Regeneration diff shape:** TSK-032 changes the shared fragment → 3 commands + the adapted diagnose copy; review by semantics (running-branch + note), not line-by-line. The note adds ~2 lines per command — token-budget impact negligible (<0.5%).
2. **Needle fragility:** L4 inserts into the P1 comment block — insert AFTER existing lines, never reflow them; smoke check_ba_contract + audit needle checks depend on exact phrases.
3. **Inventory wildcard semantics:** converting exact names to `*` families matches FILE_STRUCTURE/PM precedent; no consumer parses these strings programmatically today (verified) — the future artifact-path contract test (W4-FUZZ) will.
4. **Over-reach guards:** do NOT actualize wave-1 historical counts («8 checks»), do NOT touch ADR-001…009, do NOT add the M1 identifier to any docs/ surface (incl. implementation reports placed there — reports go to `.wf-orc/artifacts/implementation/`, gitignored).
5. **Version sweep:** historical 0.6.9 references (RELEASE pointers, gitCommit convention records) legitimately remain — bump ONLY the 8 live surfaces.
6. **SPOF posture unchanged:** generator + workflow.yaml validity remain the single points of failure, guarded by smoke checks 1–3/6; this wave adds no new failure mode (docs/inventory only).

## W5.10 Phase 1 audit decision

- `security_requirements_exist: false` — no auth, secrets, network, PII, input-handling or compliance surface changes. Edits are prose/pseudocode wording, YAML inventory comments, manifest version strings. The M1 fix REMOVES a nonexistent-tool call instruction; no new trust boundary.
- `ui_needed: false` — no user interface; all surfaces are CLI/docs/config.
- `data_design_needed: false` — no ETL, data model, schema or query work; the `file_conventions` inventory is documentation metadata, not a data pipeline.
- `deployment_only: false` — template/docs/YAML edits required (code-implementer path).

**No specialized audits needed** → proceed directly to code-implementer (T13) after this plan. Standard pipeline continues: CR → test+perf → devops → TDW → PM. Deploy (W5-D1) remains DEFERRED — separate user authorization, post-workflow.

---

# Wave 6 — thirteenth independent audit fixes (TSK-036…037, target v0.6.11)

**Author:** architecture-planner | **Date:** 2026-12-04 | **Baseline:** main @ `b449cbb` == `github/main`, tree clean, v0.6.10 (installed Qwen 0.6.10 / Claude 0.6.9 — read-only this wave)
**Inputs:** `.wf-orc/artifacts/diagnostics/diagnostic-fresh-audit-13-2026-12-04.md` (rating A/95.8; 0 CRITICAL / 0 HIGH / 0 MEDIUM / 2 LOW), `tasks/backlog.md` Wave 6 section (APPROVED, Q1=A PM round 2), `tasks/active/TSK-036…037`.
**Document relationship:** sections 1–12 (wave 1) and the Wave 5 section above are HISTORICAL records — byte-unchanged by this append. Wave-2/3/4 plans live in `.wf-orc/artifacts/implementation/` (working artifacts). This Wave 6 section is the live plan for TSK-036…037.
**User decision (binding):** Q1=A — bump 0.6.10→0.6.11 inside the wave, repo-only (TSK-037 LAST implementation task, one local commit, NO push). Deploy = W6-D1 (TSK-038 RESERVED), DEFERRED, separate authorization; TSK-038 file created at Phase 7 closure.

> **Anchor convention + token hygiene (binding):** line anchors are baseline-relative (HEAD `b449cbb`) — re-grep the quoted citation before editing; lines SHIFT as edits land. The verbatim L1 wrong manifest path is deliberately NOT reproduced in this plan (TSK-036 AC1 greps `docs/` for it — a verbatim quote here would self-match and fail acceptance). Old wording lives in `tasks/active/TSK-036` §A and audit §5 L1 (gitignored surfaces); the implementation report (also gitignored) MAY quote it. Keep it out of every docs/-placed wave edit and report. All TSK-036 agent edits are single-line, insert-only or extend-in-place; no section restructure, no result-flag/DoD wording changes.

## W6.1 Hard constraints (apply to every wave-6 task)

1. **Repo-only:** NO `git push`, NO `qwen extensions update`, NO Claude install. Installed copies untouched (Qwen 0.6.10, Claude 0.6.9). No `.env` changes. No deletions.
2. **DSL frozen:** 45 transition conditions / 10 counters / states / processes / flag_registry / header Condition Evaluation Map BYTE-UNCHANGED. `workflow.yaml` is NOT touched by TSK-036 at all; TSK-037 edits ONLY the `version:` field (:2).
3. **Historical surfaces byte-immutable:** `docs/reference/RELEASE-0.6.6…0.6.10.md`, `tasks/done/`, `docs/audits/`, `docs/reviews/`, prior audit artifacts under `.wf-orc/artifacts/diagnostics/`, `docs/architecture/adrs/` (ADR-001…009), wave-1…5 plan sections.
4. **Hand-authored vs generated:** `agents/*.md` and `docs/reference/*.md` are hand-authored → direct edit (generator embeds NEITHER — verified: `scripts/generate_all.py` reads only workflow.yaml + `templates/`). Generated surfaces (`GEMINI.md`, `AGENTS.md`, `commands/*`, README marker blocks) change ONLY via `python3 scripts/generate_all.py`; no template edit is planned this wave → zero generated diff expected; regen ×2 still mandatory.
5. **No version bump inside TSK-036**; the bump belongs exclusively to TSK-037 (8 surfaces, W6.5).
6. Smoke 20/20 + regen ×2 zero drift + `cmp GEMINI.md AGENTS.md` before EVERY commit; working artifacts → `.wf-orc/artifacts/`, nothing new in repo root; task files/backlog gitignored (no closure commit needed).

## W6.2 Design decisions (binding)

**D1 — Scope confirmed, NOT extended (PM pre-verified scope holds).** The mandated numbering-class sweep («never reused»/numbering/sequential over all 12 agents) confirms exactly 2 rule-citing agents without a scan procedure (AP ADR, CTE BUG) + PM itself (L2). BA already has the procedure — wording precedent, byte-unchanged. The extended pattern sweep (W6.3) surfaces adjacent gaps (auditors' PHASE findings, TDW runbooks, CLAUDE-doc required-fields row) — all dispositioned as follow-ups, NOT fixed this wave: TSK-036 AC6 binds the diff to exactly 4 files, the backlog is APPROVED at that scope, and wave-4 decision-5 («scope = confirmed defects, не раздувай») applies.

**D2 — No new ADR.** Wave 6 makes no architectural decision: no DSL/contract/structure change, no new component, no pattern selection. It brings documentation into line with the EXISTING convention (FILE_STRUCTURE rule 5, itself byte-unchanged). Rationale recorded here + in the implementation reports; ADR numbering stays at 009.

**D3 — Token economy + needle safety (verified against tests/test_smoke.py).** Each agent addition is ONE bullet/line extension. Smoke check 15 (`agent_contract`, :493–517) counts backticked tokens ONLY if bare identifiers (`_IDENTIFIER_RE.fullmatch`); every new backtick token in W6.4 is a path (contains `/` or `.`) → zero flag-contract impact; the REVERSE linter reads fenced-JSON keys only — no JSON block is touched. No smoke check reads File Naming Notes prose or the CLAUDE-doc table; check 5's colon-form scan of `docs/reference/*.md` is unaffected (no `research:diagnose` string introduced). `"forced": true` variants, DoD sections, Result Format blocks: untouched. Total growth: +3 lines across 3 live agent surfaces — negligible token impact.

**D4 — Follow-ups recorded (NOT scheduled this wave):** W6-FU1 (auditors' PHASE numbering guidance) and W6-FU2 (CLAUDE-doc required-fields row) — evidence and rationale in W6.3. PM to triage into a future docs wave; neither is a regression risk for wave 6.

## W6.3 Bug Fix Extension Protocol — sweep results (mandatory, completed 2026-12-04)

**L1 class (wrong manifest/path names), bounded census** — `manifest\.json` and `\.qwen-extension` greps over live surfaces (docs/reference/ incl. historical, docs/architecture/, agents/, commands/, templates/, skills/, tests/, README.md, workflow.yaml):

| Surface | Result | Disposition |
|---|---|---|
| `docs/reference/CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md:466` | §4.3 Manifest row, Qwen cell names a nonexistent `.qwen-extension/` directory + manifest file (verbatim wrong path in TSK-036 §A / audit §5 L1) — the ONLY wrong-name hit; acceptance-grep baseline = 1 | **Fix in TSK-036** (W6.4 edit 1) |
| `docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md:276` | «qwen-extension.json (обязательно — манифест)» — correct counter-evidence | unchanged |
| Installed layout (read-only check) | `~/.qwen/extensions/wf-orc/qwen-extension.json` EXISTS; no `.qwen-extension/` directory | confirms L1 |
| `.qwen-extension-install.json` mentions: AUDIT_CHECKLIST.md:216, RELEASE-0.6.9.md:78, RELEASE-0.6.10.md:71, README.md:188 | REAL, different installed-metadata file — correct as written | **out of scope, untouched** (historical surfaces immutable) |
| agents/ commands/ templates/ skills/ docs/architecture/ | 0 hits | clean |

**Numbering class (FILE_STRUCTURE:237 rule 5: ADRs, BUGs, PHASE findings, TSKs), census over ALL 12 agents** (`never reused|numbering|sequential` + extended `NNN|PHASE|next number|next available`):

| Agent | Surface state | Disposition |
|---|---|---|
| project-manager :219 | `TSK-<NNN>` pattern; NO rule citation, NO procedure | **L2 fix** (W6.4 edit 2) |
| architecture-planner :176 | ADR rule cited («sequential numbers, never reused»), NO scan procedure | **analogue fix** (edit 3) |
| comprehensive-test-engineer :191 | BUG rule cited («sequential, never reused»), NO scan procedure | **analogue fix** (edit 4) |
| business-analyst :294 | TZ procedure present («scan existing docs/requirements/ for next available number») | **wording precedent — byte-unchanged** |
| security-auditor :214, ui-ux-accessibility-specialist :157, data-engineering-architect :224 | `PHASE<1\|2>-<NNN>` filename patterns; NO rule citation, NO procedure | **W6-FU1 follow-up** (rationale below) |
| tech-docs-writer :142/:152 | `runbook-<NNN>` pattern | out of rule-5 class (runbooks NOT enumerated in rule 5) — observation only, no action |
| code-reviewer, code-implementer, devops-infrastructure-engineer, performance-analyst | no NNN registry patterns | clean |

**PM pre-verified scope: CONFIRMED.** Under the mandated grep, no agent beyond AP/CTE cites the numbering rule without a procedure. The auditors' PHASE gap is a DIFFERENT surface state (filename pattern only, no rule claim → no internal contradiction on the trusted surface) with lower risk: findings are per-run working artifacts (gitignored/disposable), PHASE1/PHASE2 prefixes split the namespace, and there is NO active→done→archive move lifecycle (L2's actual failure scenario). Fixing them now would breach TSK-036 AC6 (exactly 4 files) and the APPROVED backlog → **W6-FU1**: one line per auditor, same style as W6.4, future docs wave.

**Out-of-class observation → W6-FU2:** `CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md:467` («Обязательные поля» row) claims Qwen requires `name`, `version`, `description`; `QWEN-CODE-OFFICIAL-REQUIREMENTS.md:326–331` lists required = `name` + `version` only (`description` is not a manifest field there). Class = required-field claims, NOT manifest/path names → NOT fixed this wave (launch constraint: L1 class and other classes not extended). Evidence anchored here for PM triage.

## W6.4 TSK-036 — binding edits (4 files, ONE local commit)

**Edit 1 — L1, `docs/reference/CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md:466` (§4.3 «Плагины/Расширения», the `| **Manifest** |` row).** Replace the whole line with (binding; old line quoted verbatim in TSK-036 §A — do NOT reproduce it in any docs/-placed surface):

```
| **Manifest** | `.claude-plugin/plugin.json` | `qwen-extension.json` (автогенерация из `gemini-extension.json` при установке) |
```

3 columns preserved; Claude cell byte-identical; §4.3 not restructured; no other row touched (the :467 required-fields row is W6-FU2, out of scope).

**Edit 2 — L2, `agents/project-manager.md`, File Naming Notes (:216): insert ONE bullet immediately AFTER `- Task ID format: \`TSK-<NNN>\` prefix` (:219), inside the «Project management artifact paths» block:**

```
- TSK numbering: next number = max existing across `tasks/backlog.md` (ALL statuses/waves) + `tasks/active/` + `tasks/done/` + `tasks/archive/`, + 1; numbers never reused (FILE_STRUCTURE rule 5) — scanning only `tasks/active/` is insufficient (age-based archiving moves tasks out of it)
```

Insert-only; the Task ID format bullet and all other lines byte-unchanged. Consistent with FILE_STRUCTURE:237 rule 5 (rule text NOT edited) and PM's own wave-6 intake practice (TSK-036 «Numbering provenance»). Lowercase «never reused» is deliberate — AC2's grep is case-sensitive.

**Edit 3 — analogue, `agents/architecture-planner.md:176`: extend the existing ADR bullet IN PLACE (original text stays a byte-identical prefix):**

```
- ADRs: `docs/architecture/adrs/ADR-<NNN>_<slug>.md` (sequential numbers, never reused) — next number = max existing in `docs/architecture/adrs/` (+ ADR ids cited in `docs/architecture/*.md` / backlog), + 1
```

**Edit 4 — analogue, `agents/comprehensive-test-engineer.md:191`: extend the existing BUG bullet IN PLACE (same pattern):**

```
- Bug reports: `.wf-orc/artifacts/testing/bug-reports/BUG-<NNN>_<slug>.md` (sequential, never reused) — next number = max existing in `.wf-orc/artifacts/testing/bug-reports/` (+ BUG ids cited in test reports), + 1
```

**Do NOT touch:** `agents/business-analyst.md` (byte-unchanged precedent), any Result Format / DoD / forced-variant block, FILE_STRUCTURE.md, workflow.yaml, any version surface, any historical surface, `.qwen-extension-install.json` mentions.

**Acceptance (task file AC1–7 + these):**
- TSK-036 AC1 wrong-manifest-path grep over `docs/ agents/ commands/ templates/ README.md` → **0 hits** (baseline = 1, verified; this plan contains no verbatim match by design); table renders as valid markdown (3 columns).
- `grep -n "numbering\|sequential\|never reused" agents/project-manager.md` → ≥1 hit in File Naming Notes naming all four scan sources (backlog + active + done + archive) + the never-reused rule.
- AP + CTE bullets carry the scan procedure; `git diff --stat` shows exactly the 4 intended files (CLAUDE doc + PM + AP + CTE); BA byte-unchanged.
- Smoke 20/20 exit 0 BEFORE and AFTER edits; regen ×2 zero drift (`git status --porcelain` shows only the 4 intended files); `cmp GEMINI.md AGENTS.md` identical.
- Implementation report → `.wf-orc/artifacts/implementation/implementation-report-TSK-036.md` (include this sweep's dispositions; may quote the old path verbatim — gitignored).

## W6.5 TSK-037 — atomic bump 0.6.10 → 0.6.11 (LAST implementation task, ONE commit)

Baseline census RE-VERIFIED at `b449cbb` (2026-12-04): exactly 8 surfaces carry 0.6.10, at the exact lines below. Formats binding (quoted/unquoted/needle):

| # | Surface | Anchor | Current → Target |
|---|---|---|---|
| 1 | `workflow.yaml` | :2 | `version: "0.6.10"` → `version: "0.6.11"` (quoted; ONLY line touched in the file) |
| 2 | `gemini-extension.json` | :4 | `"version": "0.6.10"` → `"0.6.11"` |
| 3 | `.claude-plugin/plugin.json` | :5 | same |
| 4 | `.codex-plugin/plugin.json` | :4 | same |
| 5 | `.cursor-plugin/plugin.json` | :5 | same |
| 6 | `.hermes-plugin/plugin.yaml` | :2 | `version: 0.6.10` → `version: 0.6.11` (UNQUOTED) |
| 7 | `tests/qwen-compatibility-test.md` | :8 | `- **wf-orc version:** 0.6.10` → `0.6.11` (exact needle) |
| 8 | `tests/claude-compatibility-test.md` | :8 | same needle |

Expected diffstat: **8 files, +8/−8** (TSK-034 precedent). OUT of scope: README (illustrative 0.6.3→0.6.4 sed examples + historical RELEASE pointers), this plan's wave-5 records, `RELEASE-0.6.11.md` + README tree line (TDW docs stage), generated surfaces (carry no version — verify, don't hand-edit), historical surfaces, installed copies.

**Acceptance:** `grep -rn "0\.6\.10"` over the 8 files → 0 hits; smoke 20/20 (check 4 `check_versions` green); regen ×2 zero drift; GEMINI ≡ AGENTS; ONE atomic local commit, LAST implementation commit of wave 6; NO push/update/install; report → `.wf-orc/artifacts/implementation/implementation-report-TSK-037.md`; post-commit state recorded for devops/TDW: repo 0.6.11, installed Qwen 0.6.10 / Claude 0.6.9, local commits ahead of `github/main` — W6-D1 DEFERRED runbook at devops stage.

## W6.6 Ordering, commits, regeneration

1. **TSK-036** (4 hand-authored files) → commit `fix(docs): correct Qwen manifest name + explicit TSK/ADR/BUG numbering procedures (TSK-036, L1+L2 + analogues)`
2. **TSK-037** (8 version surfaces, after TSK-036 committed) → commit `chore(release): bump version to 0.6.11 (TSK-037, Q1=A)`

This Wave 6 plan append (AP input artifact, tracked surface) rides along in the **TSK-036 commit** — wave-5 precedent (plan append counted in the wave diffstat, 21 files). TSK-036 AC6's «exactly 4 files» counts the FIX files; the commit itself carries 4 fix files + this plan. No third commit; tree clean after each.

After EVERY task: `python3 scripts/generate_all.py` ×2 (second run zero diff), `cmp GEMINI.md AGENTS.md`, `python3 tests/test_smoke.py` → 20/20 exit 0, tree clean after commit. Expected regenerated diff: **NONE** for both tasks (no template edit; generator embeds neither agents/*.md nor docs/reference/*.md; version not embedded in generated output — TSK-029/034 precedent). GEMINI/AGENTS content unchanged across the whole wave. NO push at any point.

## W6.7 Wave-level acceptance criteria

- 2/2 audit findings + 2 confirmed analogues fixed; coverage ≡ backlog map (L1→036, L2→036 + AP/CTE); sweep dispositions (W6-FU1/FU2, runbooks observation) recorded in the implementation report.
- TSK-036 AC1 wrong-manifest-path grep → 0 hits; `.qwen-extension-install.json` mentions untouched (4 surfaces).
- Numbering procedures present in PM/AP/CTE File Naming Notes; BA + FILE_STRUCTURE rule 5 byte-unchanged.
- DSL: `git diff b449cbb..HEAD -- workflow.yaml` = ONLY the version line (+1/−1); 45 conditions / 10 counters / states / processes / flag_registry / header byte-unchanged.
- Historical surfaces: `git diff b449cbb..HEAD -- docs/reference/RELEASE-*.md tasks/done/ docs/audits/ docs/reviews/ docs/architecture/adrs/` EMPTY; wave-1…5 plan sections byte-unchanged (this append is the only plan diff).
- Smoke 20/20 (check count unchanged), regen ×2 zero drift, GEMINI ≡ AGENTS; versions 0.6.11 ×8.
- Exactly 2 local commits (TSK-036: 4 files; TSK-037: 8 files +8/−8), NO push; installed untouched; no `.env`; no deletions; tree clean.

## W6.8 Risk notes

1. **Needle fragility:** all agent edits are insert-only / extend-in-place OUTSIDE JSON blocks and forced variants; check 15's bare-identifier filter makes path backticks contract-neutral (W6.2 D3). Do NOT reflow existing bullets or «Why this matters» paragraphs.
2. **Self-match trap:** the L1 acceptance grep scans `docs/` — never quote the wrong manifest path verbatim in this plan, wave edits, or any docs/-placed report (W5 token-hygiene precedent). Implementation reports under `.wf-orc/artifacts/` are exempt (gitignored, outside the grep).
3. **Case-sensitive acceptance grep:** the PM bullet uses lowercase «never reused» — keep the binding wording verbatim.
4. **Table geometry:** the L1 replacement keeps 3 columns; the auto-generation note stays inside the Qwen cell — no new row, no §4.3 restructure.
5. **Scope-creep guards:** W6-FU1/FU2 and the runbook observation are FOLLOW-UPS — do not fix them inside TSK-036 (AC6 = exactly 4 files); do not «actualize» historical wave records; do not touch `.qwen-extension-install.json` mentions.
6. **SPOF posture unchanged:** generator + workflow.yaml validity remain the single points of failure, guarded by smoke checks 1–3/6; this wave adds no new failure mode (prose + version strings only).

## W6.9 Phase 1 audit decision

- `security_requirements_exist: false` — no auth, secrets, network, PII, input-handling or compliance surface; edits are documentation prose + version strings.
- `ui_needed: false` — no user interface; all surfaces are CLI/docs/config.
- `data_design_needed: false` — no ETL, data model, schema or query work.
- `deployment_only: false` — hand-authored file edits required (code-implementer path).

**No specialized audits needed** → proceed directly to code-implementer (T13) after this plan. Standard pipeline continues: CR → test+perf → devops → TDW → PM closure. Deploy (W6-D1 / TSK-038) remains DEFERRED — separate user authorization, post-workflow.

---

# Wave 7 — fourteenth independent audit fixes (TSK-039…040, target v0.6.12)

**Author:** architecture-planner | **Date:** 2026-12-05 | **Baseline:** main @ `c644ec8`, tree clean, v0.6.11; local main AHEAD of `github/main` (`b449cbb`) by 3 wave-6 commits — push FORBIDDEN this wave (installed Qwen 0.6.10 / Claude 0.6.9 — read-only).
**Inputs:** `.wf-orc/artifacts/diagnostics/diagnostic-fresh-audit-14-2026-12-04.md` (rating A/93.0; 0 CRITICAL / 0 HIGH / 1 MEDIUM / 3 LOW; wave-7 scope = L1+L3 only), `tasks/active/TSK-039…040` (PM round 2, Q1=A resolved), backlog order TSK-039 → TSK-040. M1 (installed lag) + L2 (unpushed ahead) are deploy/git-hygiene findings → W7-D1 / separate authorization, NOT implementation scope.
**Document relationship:** sections 1–12 (wave 1) and the Wave 5 / Wave 6 sections above are HISTORICAL records — byte-unchanged by this append. Wave-2/3/4 plans live in `.wf-orc/artifacts/implementation/` (working artifacts). This Wave 7 section is the live plan for TSK-039…040.
**User decision (binding):** Q1=A — bump 0.6.11→0.6.12 inside the wave, repo-only (TSK-040 LAST implementation task, one local commit, NO push). Options B (no bump) / C (bump+deploy) rejected. Deploy = W7-D1 (TSK-041 DEFERRED, created at PM Phase 7, supersedes TSK-038 which stays DEFERRED/superseded — never deleted); W6-D1 runbook → STALE at devops stage.

> **Anchor convention + token hygiene (binding):** line anchors are baseline-relative (HEAD `c644ec8`) — re-grep the quoted citation before editing; lines SHIFT as edits land. The invented Qwen plugin-manifest path (the TSK-039 AC1 grep needle) is deliberately NOT reproduced verbatim in this plan — verbatim wording lives in `tasks/active/TSK-039` §L1 and audit §5 L1 (gitignored surfaces). The constraint is broader than AC1 (which greps README.md only): the invented path must NOT appear verbatim on ANY new live surface. Implementation reports under `.wf-orc/artifacts/` (gitignored) MAY quote it. All TSK-039 edits are single-line / flag-only / docstring-only; no section restructure, no mechanism change.

## W7.1 Hard constraints (apply to every wave-7 task)

1. **Repo-only:** NO `git push`, NO deploy, NO `qwen extensions update`, NO Claude install. Installed copies untouched (Qwen 0.6.10, Claude 0.6.9 — read-only OK). NO `.env` changes. NO deletions in the real repo (AC3 scratch probes on `/tmp` COPIES are explicitly authorized — never the real repo).
2. **DSL frozen:** 45 transition conditions / 10 counters / states / processes / flag_registry / header Condition Evaluation Map BYTE-UNCHANGED. `workflow.yaml` is NOT touched by TSK-039 at all; TSK-040 edits ONLY the `version:` field (:2).
3. **Historical surfaces byte-immutable:** `docs/reference/RELEASE-0.6.6…0.6.11.md`, `tasks/done/`, `docs/audits/`, `docs/reviews/`, prior audit artifacts under `.wf-orc/artifacts/diagnostics/`, `docs/architecture/adrs/` (ADR-001…009), wave-1…6 plan sections. Includes `RELEASE-0.6.9.md:44` («optional-manifest path» wave-4 test record) — observation only, W7.3/D4.
4. **Hand-authored vs generated:** README:38 is OUTSIDE the GENERATED markers (which begin :254) → direct edit, NO template ripple. `scripts/generate_all.py` is hand-authored → direct edit. The generator embeds NEITHER README hand-authored prose NOR itself; no template edit is planned → zero generated diff expected; regen ×2 still mandatory before every commit.
5. **No version bump inside TSK-039**; the bump belongs exclusively to TSK-040 (8 surfaces, W7.5).
6. Smoke 20/20 + regen ×2 zero drift + `cmp GEMINI.md AGENTS.md` before EVERY commit; working artifacts → `.wf-orc/artifacts/`, nothing new in repo root; task files/backlog gitignored (no closure commit needed).
7. **Token hygiene:** the invented manifest path is NOT reproduced verbatim on any new live surface; the binding README replacement preserves the correct `qwen-extension.json` auto-generation claim.

## W7.2 Design decisions (binding)

**D1 — Required-manifest parity: ALL 5 (PM recommendation CONFIRMED — dominant option, no equal trade-off).** The L3 defect class = «primary platform manifest marked optional in `validate_versions()` while the repo contract requires it». Census of the class and its evidence (all verified at `c644ec8`, 2026-12-05):

| Evidence | Finding |
|---|---|
| Smoke `check_versions` (`tests/test_smoke.py:179–207`; `MANIFESTS` :74–80 «same set as generate_all.py») | missing ANY of the 5 → `errors.append("missing manifest: …")` → FAIL. The repo contract ALREADY requires all 5. |
| README platform table (:27–34) + Step 6 (:418–442) | all 5 listed as distribution manifests with required fields; bump procedure covers all 5 + workflow.yaml + 2 test templates. |
| `git ls-files` | all 5 tracked. `qwen-extension.json` NOT repo-tracked (install-time artifact — README:131 claim correct). |
| Consumers per manifest | `gemini-extension.json` = primary Qwen/Gemini manifest (Qwen CLI generates `qwen-extension.json` from it at install). `.claude-plugin/plugin.json` = `install_claude.sh:53–54` no-op guard (the existing `required=True` precedent). `.codex-plugin` / `.cursor-plugin` / `.hermes-plugin` = README table + smoke + Step 6 ONLY (no platform installer exists in repo — `scripts/` = generate_all.py, install_claude.sh, uninstall_claude.sh). |
| Optionality claims on live surfaces | NONE at file level. README:27 «Optional Fields» column = manifest FIELDS, not files. The only optionality claim is the defective docstring itself (:110–111). |
| Live tests depending on the optional/warning path | NONE. `tests/` = test_smoke.py + 2 manual checklists (0 «manifest» mentions in the .md checklists). Only `check_idempotency` (:113) runs the generator — on the intact root. The wave-4 «optional-manifest path» probe was a scratch test-report event (historical `RELEASE-0.6.9.md:44`, immutable), NOT a permanent test. |
| Generator scope | repo-local dev tool; runs only in this repo (PM pre-verified). No external consumer tolerates manifest absence. |

→ gemini-only would fix the reported instance but leave 3 same-class analogues (codex/cursor/hermes) — a Bug Fix Extension Protocol violation. No legitimate optionality reason exists (no documented workflow, installer, or test tolerates a missing manifest). This is NOT an equal trade-off → no user question required. **BINDING: set ALL 5 `required=True`** (one dict + docstring rewrite; full generator↔smoke parity).

**D2 — No new ADR; numbering stays 009.** The parity change aligns the generator with the EXISTING smoke/distribution contract — no new architecture, no DSL/contract/component/pattern change (W6.2 D2 precedent). ADRs are byte-frozen historical surfaces → no in-place extension either. Rationale recorded here + in the implementation reports. ADR census verified: ADR-001…009, max 009.

**D3 — Minimal mechanism-preserving diff.** Only the dict flags (4 lines: :114/:116/:117/:118) + docstring (:110–111, 2→3 lines) change. The required/optional MECHANISM (loop :122–135, raise :126, warning prints :127/:147) stays BYTE-IDENTICAL. With all-5 required, the two warning branches become unreachable — left in place (generic defensive mechanism; removal = scope creep + deletion-adjacent). Healthy-path stdout unchanged («Version check: all manifests at X»). Zero generated-byte impact: `validate_versions()` only reads versions for consistency; generated output comes from workflow.yaml + templates (version not embedded — TSK-029/034 precedent). Single call site :452.

**D4 — Observations / follow-ups NOT scheduled this wave (out of L1/L3 class or out of live scope):**
- (a) `TSK-039` §Description cites a NONEXISTENT `scripts/generate_manifests.py` (gitignored task surface; `scripts/` inventory verified = 3 files, 0 tracked `generate_manifests` hits). Real mechanism = Qwen CLI install-time generation from `gemini-extension.json`. PM to correct the task-file wording at closure; binding edits MUST NOT propagate this reference (the W7.4 README replacement does not mention it).
- (b) Unreachable warning branches after all-5 required (D3) — left byte-unchanged; do NOT «clean up».
- (c) `RELEASE-0.6.9.md:44` historical «optional-manifest path» test record — immutable; accurately describes wave-4 behavior at 0.6.9, not a live claim.
- (d) W6-FU1/FU2/FU3 + numbering-needles/L1-path smoke guards + W5-LINT/NEEDLE + W4-CI/FUZZ/TOKEN/E2E/FM + perf R-backlog — remain PM-triaged; `CLAUDE-doc:467` required-fields row = W6-FU2 (out of class). None expands TSK-039 (2 fix files) or TSK-040 (8 version files).

## W7.3 Bug Fix Extension Protocol — sweep results (mandatory, completed 2026-12-05)

**L1 class (invented platform-manifest paths/names), census over ALL tracked live surfaces** (README, GEMINI/AGENTS, templates/, commands/, skills/, agents/, docs/reference/, docs/architecture/, scripts/, tests/, workflow.yaml — repo-wide ripgrep, gitignore-aware):

| Needle / surface | Result | Disposition |
|---|---|---|
| AC1 needle (invented Qwen plugin-manifest path) | EXACTLY 1 hit: `README.md:38` (hand-authored Notes bullet, outside GENERATED markers :254+) | **Fix in TSK-039** (W7.4 edit 1) |
| `.qwen-extension/` directory fabrications | 2 hits: `implementation-plan.md:665/:667` — Wave 6 HISTORICAL sweep record (describes the wave-6 defect, not a live claim) | immutable, observation only |
| Fabricated-name needle census: `manifest\.json` (regex form), `.gemini-plugin`, `.claude/manifest`, `.cursor/manifest`, `.codex/manifest`, `.hermes/manifest`, and the wave-6 `.qwen-extension/` directory+manifest-file combination (verbatim path lives in TSK-036 §A / audit-13 §5 — gitignored, NOT reproduced here) | 0 hits | clean |
| `generate_manifests` | 0 tracked hits; `scripts/` = generate_all.py, install_claude.sh, uninstall_claude.sh | TSK-039 task-file reference fabricated (gitignored) → D4(a) |
| `CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md:466` (wave-6 fix) | VERIFIED correct: `qwen-extension.json` (автогенерация из `gemini-extension.json` при установке) | unchanged |
| README:33 table row / :131 auto-gen note / :188 install-metadata | all correct (`qwen-extension.json` not repo-tracked — verified; `.qwen-extension-install.json` = REAL installed-metadata file) | unchanged |
| `QWEN-CODE-OFFICIAL-REQUIREMENTS.md:276` + :326–331 | correct (`qwen-extension.json` обязательно — манифест; required fields = `name`+`version`) | unchanged |
| `CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md:467` required-fields row | W6-FU2 (required-field claims class, NOT manifest/path names) | unchanged, follow-up |
| agents/ commands/ templates/ skills/ GEMINI/AGENTS | 0 manifest-fabrication hits | clean |

**L3 class (optional primary manifests), census:** `validate_versions()` dict :113–119 — gemini/codex/cursor/hermes `False` (the reported instance + 3 analogues); claude `True` (precedent). Smoke `MANIFESTS` :74–80 = same 5, all required (missing → error). No other optional-manifest mechanism in `scripts/` (install_claude.sh guard = required precedent; uninstall_claude.sh = no manifest logic). → **ALL 5 `required=True`** (D1). One dict, one docstring. No other files in this sweep.

**PM pre-verified claims: ALL CONFIRMED** — exactly 1 occurrence of the invented path; smoke already requires all 5; no live test depends on the optional path; all 5 tracked; generator repo-local. Ripple L1: README is the sole live carrier (1 hit). No template ripple (README:38 hand-authored).

## W7.4 TSK-039 — binding edits (2 fix files, ONE local commit)

**Edit 1 — L1, `README.md:38`** (hand-authored Notes bullet). Replace the WHOLE line with (binding baseline; CI may refine wording — semantics binding: remove the invented path, keep the correct auto-generation claim):

```
- **Qwen Code** auto-generates `qwen-extension.json` from `gemini-extension.json` at install time via `qwen extensions install` — no separate Qwen manifest file is needed in the repo
```

Single line; siblings :33/:131/:188 + ALL GENERATED blocks byte-unchanged; no template edit, no ripple.

**Edit 2 — L3, `scripts/generate_all.py` dict flags:** :114 `"gemini-extension.json": ("json", False)` → `("json", True)`; :116 `.codex-plugin` → `("json", True)`; :117 `.cursor-plugin` → `("json", True)`; :118 `.hermes-plugin` → `("yaml", True)`. :115 `.claude-plugin` byte-unchanged (already True). Dict keys/order/formats unchanged.

**Edit 3 — docstring :110–111** (2 lines → 3; binding baseline, CI may refine wording within the semantic contract «all 5 required + smoke parity + install guard note»):

```
    All five platform manifests are REQUIRED (same set as smoke check_versions
    in tests/test_smoke.py) — a missing manifest is a loud error, not a warning.
    install_claude.sh additionally guards `.claude-plugin/plugin.json`.
```

:108 summary line + :112 closing `"""` byte-unchanged. Mechanism (:122–147) byte-unchanged (D3).

**Do NOT touch:** workflow.yaml (TSK-040 only), any version surface, templates/, generated surfaces, historical surfaces, `tests/` (no live test change needed — D1; AC3 scratch probes are CTE/CI verification, NOT permanent tests; if CTE adds a permanent guard, count claims must stay synced per AC4), `.qwen-extension-install.json` mentions, CLAUDE-doc:467 (W6-FU2), the warning branches (D3/D4b).

**Acceptance (task AC1–8 + these):**
- AC1: `grep -rn "<AC1 needle>" README.md` → 0 hits (exit 1); correct `qwen-extension.json` claim preserved; GENERATED blocks byte-unchanged.
- AC2: dict all 5 `True`; docstring consistent with the actual required set (semantic needles: «REQUIRED» / «all five» / smoke parity).
- AC3: scratch probes on a `/tmp` COPY (PROJECT_ROOT = `Path(__file__).parent.parent` :33 → copy-local): delete EACH newly-required manifest (gemini, codex, cursor, hermes) → `python3 scripts/generate_all.py` exits 1 with «Required manifest not found: <path>» (P6-class loud failure). Claude probe = regression (already required). NEVER the real repo.
- AC4: `python3 tests/test_smoke.py` → 20/20 PASS exit 0 (check count unchanged). AC5: generator ×2 zero drift (`git status --porcelain` empty) + `cmp GEMINI.md AGENTS.md` identical.
- AC6: both sweeps executed + recorded (W7.3 → implementation report, fold/defer decisions). AC7: ONE local fix commit referencing TSK-039 + L1/L3, project git-log style, NO push; historical surfaces + workflow.yaml byte-unchanged. AC8: report → `.wf-orc/artifacts/implementation/implementation-report-TSK-039.md`.
- Expected FIX diffstat: **2 files, +8/−7** (README +1/−1; generate_all.py +7/−6 = docstring −2/+3 + dict −4/+4). Docstring wording refinement may shift ±1 line — the file SET + semantic needles are authoritative (TSK-040 «SET is authoritative» precedent). This plan append rides along in the commit (W7.6), counted in the wave diffstat, NOT in the 2-fix-file acceptance.

## W7.5 TSK-040 — atomic bump 0.6.11 → 0.6.12 (LAST implementation task, ONE commit)

Baseline census RE-VERIFIED at `c644ec8` (2026-12-05): exactly 8 surfaces carry 0.6.11, at the exact lines below (≡ README Step 6 set). Re-grep at execution time — lines may shift after TSK-039; the SET is authoritative. Formats binding (quoted/unquoted/needle):

| # | Surface | Anchor | Current → Target |
|---|---|---|---|
| 1 | `workflow.yaml` | :2 | `version: "0.6.11"` → `version: "0.6.12"` (quoted; ONLY line touched in the file) |
| 2 | `gemini-extension.json` | :4 | `"version": "0.6.11"` → `"0.6.12"` |
| 3 | `.claude-plugin/plugin.json` | :5 | same |
| 4 | `.codex-plugin/plugin.json` | :4 | same |
| 5 | `.cursor-plugin/plugin.json` | :5 | same |
| 6 | `.hermes-plugin/plugin.yaml` | :2 | `version: 0.6.11` → `version: 0.6.12` (UNQUOTED) |
| 7 | `tests/qwen-compatibility-test.md` | :8 | `- **wf-orc version:** 0.6.11` → `0.6.12` (exact needle) |
| 8 | `tests/claude-compatibility-test.md` | :8 | same needle |

Expected diffstat: **8 files, +8/−8** (same-length version string; verify `git diff --numstat` before commit). OUT of scope: README illustrative sed examples (Step 6 shows 0.6.3/0.6.4 — NOT live claims), historical RELEASE pointers, this plan's wave records (append-only), `RELEASE-0.6.12.md` + README tree line (TDW docs stage), generated surfaces (carry no version — verify, don't hand-edit), installed copies.

**Acceptance (task AC1–6):** 0 stale `0.6.11` hits in the 8 files; smoke 20/20 (check 4 `check_versions` green); generator ×2 zero drift; GEMINI ≡ AGENTS; workflow.yaml diff = ONLY the version line (Δ0 DSL bytes); historical surfaces byte-unchanged; diffstat exactly 8 files +8/−8; ONE separate local bump commit referencing TSK-040 + Q1=A (precedent `bf1b0ca` «chore(release): bump version to 0.6.11 (TSK-037, Q1=A)»), NO push; report → `.wf-orc/artifacts/implementation/implementation-report-TSK-040.md`. Post-commit state for devops/TDW: repo 0.6.12, installed Qwen 0.6.10 / Claude 0.6.9, local commits ahead of `github/main` (3 wave-6 + wave-7) — W7-D1 DEFERRED runbook at devops stage.

## W7.6 Ordering, commits, regeneration

1. **TSK-039** (2 hand-authored fix files + this plan append) → commit `fix(generator): enforce all-5 required-manifest parity + correct README Qwen manifest note (TSK-039, L1+L3 + analogues)`
2. **TSK-040** (8 version surfaces, ONLY after TSK-039 committed) → commit `chore(release): bump version to 0.6.12 (TSK-040, Q1=A)`
3. **CR** (application review) → **test + perf** (parallel, BOTH complete before devops) → **devops** (T67 infra review): prepare `.wf-orc/artifacts/infrastructure/deploy-0-6-12-w7-d1.md` (Steps A–E, authorization matrix, rollback; W6-D1 precedent) + scratch lifecycle verification at 0.6.12; mark W6-D1 runbook (`deploy-0-6-11-w6-d1.md`) STALE (targets 0.6.11). NO deploy execution.
4. **TDW** (T70): `RELEASE-0.6.12.md` + README tree line (hand-authored section, outside GENERATED markers) → docs-stage commit (`c644ec8` precedent).
5. **PM Phase 7:** create TSK-041 (DEFERRED deploy 0.6.12, W7-D1) superseding TSK-038 (stays DEFERRED/superseded, never deleted; DEFERRED ≠ DONE — execution only on separate explicit authorization); bulk-close TSK-039/040; record D4 observations for triage.

This Wave 7 plan append (AP input artifact, tracked surface) rides along in the **TSK-039 commit** — wave-5/6 precedent (plan append counted in the wave diffstat; the «2 fix files» acceptance counts FIX files only). No third implementation commit; tree clean after each. After EVERY task: `python3 scripts/generate_all.py` ×2 (second run zero diff), `cmp GEMINI.md AGENTS.md`, `python3 tests/test_smoke.py` → 20/20 exit 0, tree clean after commit. Expected regenerated diff: **NONE** for both tasks (no template edit; generator embeds neither README hand-authored prose nor itself; version not embedded in generated output). GEMINI/AGENTS content unchanged across the whole wave. NO push at any point.

## W7.7 Wave-level acceptance criteria

- 2/2 in-scope audit findings (L1, L3) + 3 confirmed L3 analogues fixed; coverage ≡ backlog map (L1→039, L3→039 all-5 parity); sweep dispositions + D4 observations recorded in the implementation reports.
- AC1 needle grep over README.md → 0 hits; siblings (README:33/:131/:188) + CLAUDE-doc:466 + QWEN-doc:276 byte-unchanged; `.qwen-extension-install.json` mentions untouched.
- `validate_versions`: all 5 `required=True`; docstring consistent; mechanism byte-unchanged; scratch loud-failure probes 4/4 newly-required (+ claude regression) exit 1 with «Required manifest not found».
- DSL: `git diff c644ec8..HEAD -- workflow.yaml` = ONLY the version line (+1/−1); 45 conditions / 10 counters / states / processes / flag_registry / header byte-unchanged.
- Historical surfaces: `git diff c644ec8..HEAD -- docs/reference/RELEASE-*.md tasks/done/ docs/audits/ docs/reviews/ docs/architecture/adrs/` EMPTY; wave-1…6 plan sections byte-unchanged (this append is the only plan diff).
- Smoke 20/20 (check count unchanged), regen ×2 zero drift, GEMINI ≡ AGENTS; versions 0.6.12 ×8; bump diffstat exactly 8 files +8/−8.
- Exactly 2 implementation commits (TSK-039: 2 fix files + plan; TSK-040: 8 files +8/−8) + 1 TDW docs-stage commit; NO push; installed untouched; no `.env`; no deletions; tree clean.
- W7-D1 runbook prepared + W6-D1 marked STALE; TSK-041 DEFERRED created at Phase 7; deploy NOT executed.

## W7.8 Risk notes

1. **Self-match / token hygiene:** never quote the invented manifest path verbatim in this plan, wave edits, or any docs/-placed surface (AC1 greps README; the binding constraint is broader). Reports under `.wf-orc/artifacts/` are exempt (gitignored, outside the grep).
2. **Needle fragility:** README edit = single hand-authored line outside markers; generator edit = dict flags + docstring only. NO agent surface, JSON block, forced variant, or DoD section is touched this wave → smoke check 15 flag-contract neutral by construction.
3. **Scratch-probe safety:** AC3 probes run ONLY on `/tmp` copies (PROJECT_ROOT is `__file__`-relative :33 → copy-local); real repo manifests NEVER deleted; the «NO deletions» constraint stays intact.
4. **Unreachable warning branches (D3/D4b):** left byte-unchanged; do NOT «clean up» — removal = scope creep. Historical `RELEASE-0.6.9.md:44` optional-path record stays immutable.
5. **Scope-creep guards:** W6-FU*/W5/W4 backlogs, CLAUDE-doc:467, the `generate_manifests` task-file reference, M1/L2 deploy/git-hygiene = observations/follow-ups, NOT wave-7 edits (TSK-039 = 2 fix files; TSK-040 = 8 version files). Do NOT «actualize» historical wave records.
6. **SPOF posture:** generator + workflow.yaml validity remain the single points of failure, guarded by smoke checks 1–3/6. This wave STRENGTHENS the generator guard (loud failure on missing primary manifests; full generator↔smoke parity) — no new failure mode on the healthy path (stdout + generated bytes unchanged).
7. **Version-line isolation:** TSK-040 touches `workflow.yaml:2` ONLY; DSL byte-frozen otherwise; the +8/−8 diffstat gate catches accidental extra edits.

## W7.9 Phase 1 audit decision

- `security_requirements_exist: false` — no auth, secrets, network, PII, input-handling or compliance surface; edits are documentation prose + generator validation flags.
- `ui_needed: false` — no user interface; all surfaces are CLI/docs/config.
- `data_design_needed: false` — no ETL, data model, schema or query work.
- `deployment_only: false` — hand-authored code + docs edits required (code-implementer path).

**No specialized audits needed** → proceed directly to code-implementer (T13) after this plan. Standard pipeline continues: CR → test+perf → devops → TDW → PM closure. Deploy (W7-D1 / TSK-041) remains DEFERRED — separate user authorization, post-workflow.

---

# Wave 8 — fifteenth independent audit fixes (TSK-042…046, target v0.6.13)

**Author:** architecture-planner | **Date:** 2026-12-06 | **Baseline:** main @ `b51fb8b` == `github/main`, tree clean, v0.6.12; installed Qwen **0.6.12** ≡ repo (gitCommit `b51fb8b` = HEAD, no lag), Claude **0.6.9** (Step E never authorized — read-only, do NOT touch).
**Inputs:** `.wf-orc/artifacts/diagnostics/diagnostic-fresh-audit-2026-12-06.md` (299 lines, read fully; rating **A / 95.75**, 0 CRITICAL / 0 HIGH / **1 MEDIUM / 1 LOW**; wave-8 scope = **M1 + L1 only** = R1+R2+R3), `tasks/active/TSK-042…046` (PM round 2, Q1=A resolved, ALL read), backlog Wave 8 section (APPROVED), `/tmp/wf_audit/probe_mutations.sh` + `mut_results.txt` (8/8 routing CAUGHT, B1–B7 blind) + `check_consistency2.py` (reference scanner: 0 broken links, exemption rules). **R4 NOT authorized** (e2e dry-run simulator, live-registry test, token-budget regression) — carried follow-ups only.
**Document relationship:** sections 1–12 (wave 1) and the Wave 5 / Wave 6 / Wave 7 sections above are HISTORICAL records — byte-unchanged by this append. Wave-2/3/4 plans live in `.wf-orc/artifacts/implementation/`. This Wave 8 section is the live plan for TSK-042…046.
**User decision (binding):** Q1=A — bump 0.6.12→0.6.13 inside the wave, repo-only (TSK-046 LAST implementation task, one local commit, NO push). Options B (no bump) / C (bump+deploy) rejected. Deploy = W8-D1 (**TSK-047 RESERVED**, DEFERRED file created at PM Phase 7 with devops runbook incl. CI-first-run verification; TSK-038/041 precedent; DEFERRED ≠ DONE).
**ADRs:** ADR-010 (dynamic surface-consistency guards B1–B7), ADR-011 (minimal CI gate). Numbering census verified: max existing/cited = 009 → 010/011; ADR-001…009 byte-immutable.

> **Anchor convention (binding):** line anchors are baseline-relative (HEAD `b51fb8b`) — re-grep the quoted citation before editing; lines SHIFT as edits land. The SET of surfaces/needles is authoritative over exact line numbers (TSK-040 precedent). Large-file protocol: `tests/test_smoke.py` (2079 lines), `workflow.yaml` (1969), this plan (>1000) — grep first, read 200-line chunks, never skip.

## W8.1 Hard constraints (apply to every wave-8 task)

1. **Repo-only:** NO `git push`, NO deploy, NO `qwen extensions update`, NO Claude install; real `~/.claude` / `~/.qwen/extensions` read-only OK. NO `.env` changes. NO deletions in the real repo (scratch `/tmp` COPIES for probes explicitly authorized — never the real repo). NO `sudo` (shellcheck local install = user-manual follow-up).
2. **DSL byte-frozen:** 45 transition conditions / 10 counters / states / processes / flag_registry / header Condition Evaluation Map BYTE-UNCHANGED. `workflow.yaml` touched ONLY by TSK-045 (comment lines) and TSK-046 (`version:` line :2). Verify via diff — comment/version lines only.
3. **Historical surfaces byte-immutable:** `docs/reference/RELEASE-0.6.6…0.6.12.md`, `tasks/done/`, `docs/audits/`, `docs/reviews/`, prior `.wf-orc/artifacts/diagnostics/`, `docs/architecture/adrs/` (ADR-001…009), wave-1…7 plan sections, wave-1 `system-architecture.md` notes + `component-specifications.md` (do NOT actualize historical «8 checks»/«20 checks» records — W5 over-reach guard precedent).
4. **Hand-authored vs generated:** `agents/*.md`, `tests/test_smoke.py`, README prose, `.github/` = hand-authored → direct edit. Generated files ONLY via templates + `python3 scripts/generate_all.py` ×2 zero drift; `cmp GEMINI.md AGENTS.md` byte-identical. NO template edit planned → zero generated diff expected across the wave (version not embedded in generated output; agents hand-authored).
5. **New smoke checks DYNAMIC** (computed from file contents), `--root`-aware, non-mutating, **scratch-safe** (`git archive` copies lack gitignored files — guards reference tracked surfaces only). NO hardcoded pass-lists. REUSE existing helpers (`FRONTMATTER_RE`, `MANIFESTS`, `read_text`, `load_workflow`) — do NOT duplicate checks 3/4/8/16 logic.
6. **Claims sync bounded:** live check-count carriers = **README.md:626** («20 checks» + enumeration) + smoke module docstring (append history) + pytest collection parity ONLY. NO new numeric count claims on other surfaces (the system-architecture addendum describes guard CLASSES, not counts). Historical surfaces immutable; TDW re-verifies claims at docs stage.
7. **Per task:** smoke green + regen ×2 zero drift + `cmp GEMINI AGENTS` + tree clean before commit; ONE local commit in project git-log style; ≤25 turns; working artifacts → `.wf-orc/artifacts/` (nothing new in repo root); implementation report per task (orphan-check evidence).
8. **Mutation probes ONLY on scratch copies** (`/tmp`, `git archive HEAD | tar -x`, `--root`); routing M1–M8 must stay **8/8 CAUGHT** after every smoke change; each probe batch includes a **healthy-control scratch run (exit 0)** before mutation assertions (W8.10 risk 1).
9. **Bounded Bug Fix Extension sweeps** (W8.3) — in-class folds only; out-of-class → follow-ups, do NOT expand («не раздувай», wave-4 decision-5 precedent).

## W8.2 Design decisions (binding for implementers)

**D1 — Check granularity + numbering (ADR-010).** B3+B6 MERGE into one frontmatter-contract check (single parse pass; error messages name the violated invariant). TSK-042 appends checks **21–23** (21 frontmatter contract B3+B6, 22 manifest required-fields B4, 23 splitting B5) → count **23**. TSK-043 appends **24–26** (24 README live-version B1, 25 cross-link linter B2, 26 artifact-path contract B7) → count **26 FINAL**. `CHECKS` list append-only; existing 20 byte-unchanged in behavior; pytest `test_*` wrappers += 6 (collection == 26); docstring history paragraph per task (existing style). Within backlog ranges (23–24 / 26–27), lower bound chosen via the merge.

**D2 — B4 field-set source (mechanism + rationale, ADR-010).** Single documented contract constant `MANIFEST_REQUIRED_FIELDS` in `test_smoke.py`, source-cited: README.md:27-34 «Platform-Specific Manifest Fields» Required Fields column = the repo distribution contract; `docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md:326-331` (name+version) + `CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md:306-310` (name) = platform minimums (subset). TWO-way enforcement: (1) each of the 5 manifests carries every constant field with a NON-EMPTY value; (2) constant ≡ required-sets dynamically parsed from the README table (per manifest row: col 2 backtick path, col 3 backtick field names; Qwen «auto-generated» row skipped). **Loud FAIL if <5 manifest rows / expected columns absent** (never silent pass). Field sets (verified present on `b51fb8b` 2026-12-06): `gemini-extension.json` {name, version, description, contextFileName}; `.claude-plugin`/`.codex-plugin`/`.cursor-plugin`/`.hermes-plugin` {name, version, description}. Rationale: pure table-derivation lets a weakened table silently weaken the guard; pure constant drifts from the table; constant+cross-check catches BOTH. Official docs cited as rationale, NOT parsed (prose, fragile). Record this rationale in the TSK-042 implementation report (task AC7).

**D3 — B1 fence-aware live-version semantics (ADR-010).** Scan README prose OUTSIDE: (a) fenced blocks (```…``` DOTALL), (b) GENERATED marker sections (`<!-- BEGIN GENERATED:…-->…<!-- END GENERATED:…-->`), (c) markdown link targets, (d) backtick path tokens, (e) `RELEASE-X.Y.Z` filename tokens (historical pointers). Remaining semver mentions (generic `\b\d+\.\d+\.\d+\b`, NOT a hardcoded `0.6` prefix) must ≡ `workflow.yaml` version. Current live mentions = **0** → vacuous PASS (verified). **Probe adaptation BINDING:** the audit B1 probe mutated a FENCED tree occurrence (README:111 `RELEASE-0.6.12.md` inside the repo-tree fence) — the adapted regression probe MUST inject/alter an OUTSIDE-fence live mention (e.g. append «Current version: 0.6.11» prose) → FAIL check 24. Fence content + RELEASE pointers are intentionally historical/illustrative — do NOT «fix» them. Guarding RELEASE-pointer target existence is B2's job, not B1's.

**D4 — B2 link-linter scope + exemptions + allowlist (ADR-010).**
- **Scope (tracked live surfaces):** `README.md`, `GEMINI.md`, `AGENTS.md`, `agents/*.md`, `skills/**/*.md`, `commands/wf-orc/*.md`, `templates/**/*.md` + `*.tmpl`, `docs/reference/*.md` EXCLUDING `RELEASE-*.md`. **Out of scope:** `docs/architecture/` (historical wave records cite nonexistent paths by design — W7.3), `RELEASE-*.md` (historical), gitignored working surfaces.
- **Candidates:** markdown links `[..](target)` + backtick paths containing `/` with extension whitelist (md|py|sh|yaml|yml|json|tmpl) — reference rules from audit `check_consistency2.py` (0 broken on the clean repo).
- **Generic exemptions (documented in the check):** fences stripped; external URLs (http/https/mailto) + pure anchors skipped; anchor fragments stripped; placeholder metacharacters (`<`,`>`,`{`,`}`,`*`,`$`) skipped; absolute/`~/` paths skipped; **`WORKING_PREFIXES`** skipped — `.wf-orc/`, `tasks/`, `test/`, `docs/context/`, `docs/requirements/`, `docs/security/`, `docs/ui-ux/`, `docs/data/`, `docs/testing/`, `docs/performance/`, `docs/infrastructure/`, `docs/guides/` (project-workflow surfaces, gitignored/absent in the extension repo AND in scratch copies — resolving them would false-FAIL every scratch run). **Resolution:** file-relative OR repo-root (either exists → pass).
- **Allowlist (narrow, commented, keyed by (source file, exact target)):** (1) `docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md` → `extension/introduction.md` + `extension/getting-started-extensions.md` (external official Qwen docs; siblings `sub-agents.md`/`skills.md` have no `/` → naturally out of backtick scope); (2) `skills/git-workflow-patterns/SKILL.md` → `.github/PULL_REQUEST_TEMPLATE.md` (illustrative target-project path). **NO broad `.github/*` skip** — TSK-044 adds a real `.github/workflows/ci.yml`; a broken link to it MUST fail. Any additional legitimate exception found at implementation → narrow allowlist entry + rationale in the implementation report (no silent skips).

**D5 — B7 three-surface artifact-path contract (ADR-010).** Families (6, documented contract scope ≡ audit §2.3 verified set): `reviews/review-<TSK-ID>`, `implementation/implementation-report` (variant forms), `testing/test-report`, `diagnostics/diagnostic-` (task-scoped), `context/doc-review-state`, `workflow/workflow-complete` (variant forms). Mechanism: extract path tokens from `workflow.yaml file_conventions.agent_file_responsibilities[].creates/reads` (owner agent = the entry containing the path); family membership by filename-stem needles; require each family's **directory + stem** to agree across (1) YAML, (2) `docs/reference/FILE_STRUCTURE.md`, (3) the owner agent's file text (File Naming Notes / diagnostic-naming prose). Variant normalization: glob (`*`), `-<TSK-ID>`, `<TSK-ID-or-slug>-<date>` suffix forms collapse to the family stem; **directory part compared exactly** (B7 probe drifts `reviews` → `docs/reviews` → caught). Symmetric: a family present in one surface but absent/drifted in another → FAIL naming surface + path. Extraction MUST capture drifted directories (not only `.wf-orc`-prefixed tokens) so the probe's `docs/reviews` mutation is seen, not skipped. **DSL byte-frozen: fix the check, NEVER edit `file_conventions` values to satisfy it.** Checklist 4th surface (`tests/*.md`): **DEFERRED** (illustrative references only — qwen-compatibility-test.md:62-63; W4-FUZZ residual follow-up; recorded decision).

**D6 — TSK-045 scope (L1 + folded sweep analogues).** L1a: `agents/code-implementer.md` Input Data express entry block. L1b: `workflow.yaml:300-304` comment precision. FOLDED (W8.3a, PM-authorized «express-doc analogues on CR/CTE/PM»): `agents/comprehensive-test-engineer.md` Input express-absence note + Output express-variant note; `agents/code-reviewer.md` Output express-variant note. **Additive prose ONLY** — no flag/JSON-contract/routing changes (check 15 neutral); DSL frozen; notes align agent prose to the EXISTING express-correct DSL (T_EXPRESS_TEST artifacts YAML:847-851, T_EXPRESS_DONE YAML:864-877 — no architecture docs).

**D7 — CI gate design (ADR-011).** `.github/workflows/ci.yml` NEW; triggers `push`(main) + `pull_request`; `permissions: contents: read`; single `ubuntu-latest` job; steps: `actions/checkout` + `actions/setup-python` (CURRENT STABLE MAJORS verified at implementation via context7/web — no invented tags; python-version a supported 3.x), `pip install -r requirements.txt`, `python3 tests/test_smoke.py`, `bash -n` both scripts, `shellcheck` both scripts (runner-provided; verify preinstalled; if absent → explicit `apt-get install` step IN WORKFLOW, never local sudo). **Security binding:** no secrets, no `github.event.*` interpolation in `run:` blocks, no write permissions, official actions only. Minimal scope: no matrix/installer-fuzz/live-registry/token-budget (R4 NOT authorized). Shellcheck script findings: record + disposition; style fixes OUT of scope unless trivially safe AND AP-approved; NO blanket disables. Verification without push: `yaml.safe_load` + `actionlint` if available (do NOT install) + local dry-run of exact commands; shellcheck = CI-first-run item → devops runbook (TSK-047) «verify CI green on first authorized push».

**D8 — ADRs.** ADR-010 (surface guards, extends ADR-003/006/007) + ADR-011 (CI gate). Existing ADR-001…009 byte-immutable; new files are additions.

**D9 — system-architecture.md / component-specifications.md / data-flow.md.** APPEND a short Wave-8 addendum to `system-architecture.md` (regression-protection layer + CI component; **NO numeric count claims** — count stays single-carrier README:626). Historical v0.6.6 notes byte-unchanged. Addendum rides in the **TSK-044 commit** (the CI component materializes there). `component-specifications.md` (§5 wave-1 «8 checks» record) + `data-flow.md` NOT touched — historical records, no data-flow change, do NOT actualize historical counts.

## W8.3 Bug Fix Extension Protocol — sweep results (mandatory, completed 2026-12-06)

**(a) express-doc class** — express-path agents CR/CTE/PM (programmatic grep + read on `b51fb8b`; PM backlog decision-6 bound «express-doc analogues on CR/CTE/PM»):

| Agent | Evidence | Disposition |
|---|---|---|
| project-manager | express detection/criteria/result example :128-140, :212, :249-260 | documented — **no gap** |
| code-reviewer | Input Data lane-independent (code artifacts only); :185 T_EXPRESS_TEST scoping documented (wave-3 TSK-020). **Output Data** «Application PASS → CTE+PA (parallel): … system_architecture_document, adrs» — express variant (T_EXPRESS_TEST → **CTE ONLY**, artifacts = source_code/unit_tests/implementation_report/code_review_report ≡ YAML:847-851, architecture absent) NOT noted | **IN-CLASS → FOLD TSK-045:** additive Output Data express note |
| comprehensive-test-engineer | `grep EXPRESS\|express` → **0 hits**. Input Data lists `system_architecture_document`, `adrs` (absent in express). Output Data «On PASS → devops» (express T_EXPRESS_DONE → **PM**, YAML:864-877) | **IN-CLASS → FOLD TSK-045:** additive Input express-absence note + Output express-variant note |
| code-implementer | Input Data :77-92 — no express/backlog (L1a proper) | **FIX TSK-045** |

DSL cross-check: T_EXPRESS_TEST/T_EXPRESS_DONE artifacts are ALREADY express-correct (no architecture docs) → the folded notes align agent prose to the EXISTING frozen DSL; no DSL edit needed/allowed. **Out-of-class (NOT folded):** needle-phrase guards O1/O2/numbering/W5-NEEDLE; R4 e2e/token/live-registry; installer fuzz.

**(b) «N transitions INTO/OUTOF» count-phrasing class** — workflow.yaml comments/header + commands + templates + GEMINI/AGENTS + orchestrate (programmatic):

| Site | Claim | Recount (python, `b51fb8b`) | Disposition |
|---|---|---|---|
| workflow.yaml:300-302 | «15 transitions carry this field — the 9 transitions INTO code-implementer … plus its 6 outgoing» | state-field total **15** ✓; state-carrying incoming **9** ✓; outgoing **6** ✓; TOTAL incoming **10** (T01_EXPRESS stateless) — phrasing reads as the complete incoming set | **FIX TSK-045b** (comment-only): «9 **state-carrying**» + T01_EXPRESS intentionally-outside sentence; «15» stays true (re-count after edit) |
| other incoming/outgoing mentions (:96-97/:110-112/:128/:143-148/:166-172/:407-420) | qualitative scoping rules, NO counts | n/a | clean |
| commands/templates/GEMINI/AGENTS/orchestrate `\d+ transitions` | 0 per-agent INTO/OUTOF count hits | n/a | clean |

Total-count claims (45/12/14/10/11) = a DIFFERENT class, already guarded (checks 6/8/16) — out of (b) scope.

**Structural-guard duplication sweep (TSK-042/043 bounded):** check 3 = COMMAND frontmatter only (agents/skills NOT covered → B3 new); check 4 = versions only (required fields NOT covered → B4 new); check 8 = agents/skills COUNTS + README skills claim (name≡file / disallowedTools / splitting NOT covered → B3/B5/B6 new); check 16 = header mirror (unrelated). `MANIFESTS` + `FRONTMATTER_RE` + `read_text`/`load_workflow` REUSED. B7 vs check 8: counts ≠ paths, no overlap. **No duplication.**

## W8.4 TSK-042 — structural guards B3/B4/B5/B6 (wave 1, est. 16 turns, ONE commit)

**Files:** `tests/test_smoke.py` (+checks 21–23 + docstring history + 3 pytest wrappers), `README.md:626` (count + enumeration), **+ this plan append + ADR-010/011** (AP artifacts ride along, W7 precedent).
**Binding check specs:** D1 + D2 + task-file B3/B5/B6:
- **check 21** «agent/skill frontmatter contract (B3+B6)»: all `agents/*.md` + `skills/*/SKILL.md`; byte-0 frontmatter (`FRONTMATTER_RE`), valid YAML, `name` ≡ stem (agents) / dir (skills), non-empty `description`; agents: `maxTurns` numeric, `disallowedTools` ⊇ {Agent,agent,Task,task}; error messages name invariant + file. Dynamic glob — no pass-lists.
- **check 22** «manifest required-fields schema (B4)»: D2 mechanism (constant + README-table cross-check, non-empty values, loud parse failure).
- **check 23** «skill splitting ≤500 (B5)»: line count every `skills/*/SKILL.md` (current max 477 ci-cd-patterns); >500 → FAIL naming file + count.
**Claims sync (same commit):** README:626 «20 checks» → «23 checks» + enumeration += 3 classes (existing style); docstring append TSK-042 paragraph; `pytest --collect-only` == 23.
**Acceptance (task AC1–7 + these):** smoke 23/23 exit 0, tree clean; adapted B3/B4/B5/B6 scratch probes → **4/4 exit=1** FAIL naming check 21/22/23; routing M1–M8 **8/8 CAUGHT**; healthy-control scratch exit 0; alternate-target spot-verify per class (rename a DIFFERENT agent, drop disallowedTools on a DIFFERENT agent, pad a DIFFERENT skill, remove a field from a DIFFERENT manifest); table-weakening probe (remove a required field from a README table row, scratch) → check 22 cross-check FAIL (D2); regen ×2 zero drift; GEMINI≡AGENTS; **workflow.yaml UNTOUCHED**; historical empty diff; ONE commit `fix(smoke): … (TSK-042, M1/R1)`; report → `.wf-orc/artifacts/implementation/implementation-report-TSK-042.md` (incl. B4 rationale).
**Expected diffstat:** tests +~150-220/−0 (appended; existing code byte-unchanged), README +~4/−3 (count + enumeration); plan append + ADRs counted in wave diffstat, NOT fix-file acceptance.

## W8.5 TSK-043 — surface-consistency guards B1/B2/B7 (wave 2, est. 16, after 042, ONE commit)

**Files:** `tests/test_smoke.py` (+checks 24–26 + docstring + 3 wrappers), `README.md:626` (23→26 + enumeration). Sequential after 042 (shared files).
**Binding:** D3 (B1), D4 (B2), D5 (B7). Reuse 042 helpers/parsers; do NOT duplicate check 8 counts / check 16 mirror.
**Acceptance (task AC1–7 + these):** smoke 26/26 exit 0, tree clean; adapted probes — B1 outside-fence injection → FAIL check 24; B2 `](docs/reference/NONEXISTENT-` → FAIL check 25; B7 file_conventions review-path drift → FAIL check 26; B3–B6 stay CAUGHT; M1–M8 8/8; healthy-control exit 0. B7 spot-verify: drift in FILE_STRUCTURE.md OR an agent's File Naming Notes (not only YAML) also FAILS (genuinely 3-surface). B2: removing a real link target file (scratch) FAILS; the 2 known exceptions stay green without broad suppression; allowlist narrow + commented. Claims synced 26 (grep no stale live count); **DSL byte-frozen** (file_conventions NOT edited). ONE commit `fix(smoke): … (TSK-043, M1/R1)`; report → `implementation-report-TSK-043.md`.

## W8.6 TSK-044 + TSK-045 (wave 3, PARALLEL-safe, file-disjoint)

**TSK-044 (est. 10):** `.github/workflows/ci.yml` ONLY (+ `system-architecture.md` Wave-8 addendum, AP artifact D9). D7 binding. **Acceptance (task AC1–6):** valid YAML (`yaml.safe_load`), triggers push(main)+pull_request, 5 gate steps, verified action versions (no invented tags), `permissions: contents: read`, no event interpolation; local dry-run green (pip satisfied, smoke 26/26, `bash -n` exit 0); shellcheck runner-side documented (local absence recorded, no local install); smoke count UNCHANGED (26); additive-only (no scripts/tests/DSL/manifest edits); historical byte-unchanged; ONE commit `ci(gate): … (TSK-044, M1/R2)`; report incl. action-version sources + shellcheck availability evidence + warnings disposition. README tree `.github` entry + FILE_STRUCTURE note + RELEASE-0.6.13 = **TDW stage**, NOT this commit.
**TSK-045 (est. 8):** `agents/code-implementer.md` Input Data express block (artifacts ≡ T01_EXPRESS YAML:457-464: `product_backlog`, `user_stories`, `sprint_backlog`; «architecture documents absent by design»); `workflow.yaml:300-304` comment precision (comment lines ONLY; «15» recount stays true); **FOLDED (W8.3a):** `agents/comprehensive-test-engineer.md` Input express-absence note + Output express-variant (T_EXPRESS_DONE → PM); `agents/code-reviewer.md` Output express-variant note (T_EXPRESS_TEST → CTE only, reduced artifact set ≡ YAML). Additive prose; no flag/JSON-contract changes (check 15 neutral); smoke 26 unchanged; regen ×2 (agents hand-authored, zero generated diff); **DSL diff = comment lines ONLY** (proof in report); ONE commit `docs(agents): … (TSK-045, L1/R3 + analogues)`; report incl. both sweeps + fold/defer decisions.
**Parallel join:** both complete before wave 4; file sets disjoint (`.github/` + `system-architecture.md` vs `agents/` + `workflow.yaml` comments) — no shared file.

## W8.7 TSK-046 — atomic bump 0.6.12 → 0.6.13 (wave 4, LAST, est. 6, ONE commit)

8 surfaces (≡ README Step 6; re-grep at execution — SET authoritative; formats binding):

| # | Surface | Anchor | Current → Target |
|---|---|---|---|
| 1 | `workflow.yaml` | :2 | `version: "0.6.12"` → `"0.6.13"` (quoted; ONLY line touched) |
| 2 | `gemini-extension.json` | :4 | `"version": "0.6.12"` → `"0.6.13"` |
| 3 | `.claude-plugin/plugin.json` | :5 | same |
| 4 | `.codex-plugin/plugin.json` | :4 | same |
| 5 | `.cursor-plugin/plugin.json` | :5 | same |
| 6 | `.hermes-plugin/plugin.yaml` | :2 | `version: 0.6.12` → `0.6.13` (UNQUOTED) |
| 7 | `tests/qwen-compatibility-test.md` | :8 | `- **wf-orc version:** 0.6.12` → `0.6.13` |
| 8 | `tests/claude-compatibility-test.md` | :8 | same needle |

Expected diffstat **8 files +8/−8** (verify `git diff --numstat`). OUT: README illustrative sed examples (fenced), RELEASE pointers, plan wave records (append-only), `RELEASE-0.6.13.md` + README tree line (TDW), generated surfaces (no version embedded — verify, don't hand-edit), installed copies.
**Acceptance (task AC1–6):** 0 stale `0.6.12` in the 8 files; smoke check 4 green + full 26/26; pytest parity; DSL diff = version line ONLY; historical empty diff; regen ×2 zero drift; GEMINI≡AGENTS; ONE separate commit `chore(release): bump version to 0.6.13 (TSK-046, Q1=A)`; NO push; tree clean; report → `implementation-report-TSK-046.md`. Bump ONLY after 042…045 committed + smoke green.

## W8.8 Ordering, commits, regeneration

1. **TSK-042** (tests + README claims + this plan append + ADR-010/011) → commit.
2. **TSK-043** (tests + README claims, sequential) → commit.
3. **TSK-044 ∥ TSK-045** (disjoint files; order within wave immaterial, both before 046) → 2 commits.
4. **TSK-046** (8 version surfaces, LAST) → bump commit.
5. **CR** (application review) → **test + perf** (parallel, BOTH complete before devops) → **devops T67** (ci.yml infrastructure review + W8-D1 runbook `.wf-orc/artifacts/infrastructure/deploy-0-6-13-w8-d1.md`, Steps A–E + authorization matrix + rollback + **CI-first-run verification**; mark W7-D1 runbook STALE) → **TDW T70** (`RELEASE-0.6.13.md` + README tree `.github` entry + FILE_STRUCTURE new-surface note + claims re-verification) → **PM Phase 7** (create TSK-047 DEFERRED deploy W8-D1; bulk-close 042…046; triage follow-ups — mark W4-CI/W4-FM/W4-FUZZ-core ABSORBED).
After EVERY task: regen ×2 (second zero diff), `cmp GEMINI AGENTS`, smoke N/N exit 0, tree clean. Expected regenerated diff: **NONE** across the wave. NO push at any point. 5 implementation commits + 1 TDW docs commit.

## W8.9 Wave-level acceptance criteria

- 2/2 in-scope findings closed (M1 → 042+043+044; L1 → 045 + folded CR/CTE analogues); coverage ≡ backlog map. B1–B7 **7/7 adapted probes CAUGHT** on scratch; routing M1–M8 **8/8 CAUGHT** (no regression); healthy-control scratch exit 0.
- Smoke **26/26**; pytest collection 26; claims synced (README:626 + enumeration + docstring; grep no stale live «20/23 checks» count claim; historical untouched).
- DSL: `git diff b51fb8b..HEAD -- workflow.yaml` = comment lines (045) + version line (046) ONLY; 45 conditions / 10 counters / states / processes / flag_registry / header byte-unchanged (programmatic proof).
- CI: `ci.yml` valid YAML, 5 gate steps, verified action versions, read-only permissions, no event interpolation; local dry-run green; shellcheck runner-side documented.
- Historical surfaces empty diff; GEMINI≡AGENTS; regen ×2 zero drift; versions 0.6.13 ×8; bump diffstat exactly 8 files +8/−8.
- 5 implementation commits + 1 TDW docs commit; NO push; installed untouched (Qwen 0.6.12 / Claude 0.6.9); no `.env`; no deletions; no sudo; tree clean.
- W8-D1 runbook prepared (CI-first-run step); TSK-047 DEFERRED at Phase 7; deploy NOT executed.

## W8.10 Risk notes

1. **Scratch-safety (critical):** `git archive` copies lack gitignored surfaces → B2 `WORKING_PREFIXES`/placeholder exemptions + B1/B7 tracked-file-only reads prevent false FAILs. Each probe batch includes a healthy-control scratch run (exit 0) BEFORE mutation assertions — a guard that fails every scratch copy would make routing probes trivially «CAUGHT» and destroy the regression signal.
2. **B2 allowlist discipline:** narrow (source,target) keys; the `.github/PULL_REQUEST_TEMPLATE.md` illustrative exception must NOT mask real `.github/workflows/ci.yml` links; if the illustrative target ever becomes real, the entry is stale-but-harmless (target resolves) — CI verifies.
3. **B4 table-parse fragility:** loud FAIL on <5 rows / missing columns; TDW edits don't touch the manifest table; constant+cross-check catches table weakening.
4. **B7 normalization:** variant forms differ legitimately across surfaces — collapse suffix variants, compare directories exactly; do NOT «fix» DSL values to satisfy the check (frozen); if extraction proves ambiguous, record + follow-up rather than weaken.
5. **Runtime budget:** +6 checks are file reads / set ops (no extra generator runs beyond check 1) — ADR-006 <5s budget preserved; measure at implementation, perf stage re-verifies.
6. **Claims ripple:** single live count carrier (README:626) + docstring + pytest parity; system-architecture addendum carries NO count; TDW re-verifies; historical «8/20 checks» records NOT actualized.
7. **CI security posture:** read-only token, no secrets, no event interpolation, official pinned actions → standard minimal-risk gate; supply-chain/injection verification routed to CR + devops T67 (no Phase-1 security audit — W8.11); first real run deferred to authorized push (runbook step).
8. **Scope-creep guards:** R4 (e2e/live-registry/token-budget), needle guards, installer fuzz, shellcheck local env, B7 checklist surface = follow-ups NOT wave-8 edits.
9. **SPOF posture:** generator + workflow.yaml validity remain SPOFs (checks 1–3/6); wave STRENGTHENS the periphery (B6 disallowedTools — architecturally critical orchestration invariant — now enforced on ALL 12 agents). CI adds an external enforcement layer (new dependency: GitHub Actions availability — acceptable; gate additive, local smoke remains primary).
10. **Version-line isolation:** TSK-046 touches `workflow.yaml:2` ONLY; the +8/−8 diffstat gate catches accidental extra edits.

## W8.11 Phase 1 audit decision

- `security_requirements_exist: false` — no auth/secrets/network/PII/input-handling/compliance surface in the wave's code. The CI workflow is a new automation surface BUT minimal-risk by binding design (D7/ADR-011: read-only permissions, no secrets, no `github.event.*` interpolation, official actions pinned to verified majors, PyYAML-only CVE-justified pin). Supply-chain/injection verification is routed to code-reviewer (application) + devops T67 (infrastructure review of ci.yml, task-bound) + CTE probes — proportionate; a Phase-1 security-auditor threat model for a ~30-line secret-free read-only gate adds no marginal protection. Audit §3.3 verified repo security clean; the wave introduces no new trust boundary beyond standard CI.
- `ui_needed: false` — no user interface; CLI/docs/config/test surfaces only.
- `data_design_needed: false` — no ETL, data model, schema or query work.
- `deployment_only: false` — code implementation required (tests/CI/docs edits).

**No specialized audits needed** (`no_specialized_audits_needed: true`) → proceed directly to code-implementer (T13) after this plan. Standard pipeline: CR → test+perf → devops → TDW → PM closure. Deploy (W8-D1 / TSK-047) remains DEFERRED — separate user authorization, post-workflow.
