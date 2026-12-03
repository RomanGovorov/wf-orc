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
