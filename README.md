# wf-orc

Multi-platform AI coding extension for development workflow orchestration.

Packages a complete orchestrator + 12 specialized agents + workflow definition into a single installable extension. Works across multiple AI coding platforms.

## Supported Platforms

| Platform | Status | Installation |
|----------|--------|--------------|
| **Qwen Code** | ✅ Full support | `qwen extensions install https://github.com/RomanGovorov/wf-orc` |
| **Gemini CLI** | ✅ Extension support | `gemini extensions install https://github.com/RomanGovorov/wf-orc` |
| **Cursor** | ✅ Rules support | Customize → Rules → Add Rule → Remote Rule (GitHub URL) |
| **Codex** | ✅ Skills support | `git clone https://github.com/RomanGovorov/wf-orc ~/.agents/wf-orc && ln -s ~/.agents/wf-orc/skills ~/.agents/skills/wf-orc` |
| **Hermes** | ✅ Plugin support | Via plugin manager (see Hermes documentation) |
| **Claude Code** | ✅ Native plugin | `git clone` + `bash scripts/install_claude.sh` (skills-directory plugin) |

**Support levels:**
- **Full support** — Commands, skills, and extension manifest (slash commands + skills)
- **Extension support** — Extension manifest and skills (Gemini CLI specific)
- **Skills support** — Skills only, no slash commands

### Platform-Specific Manifest Fields

Each platform has its own manifest format with specific fields:

| Platform | Manifest File | Required Fields | Optional Fields (non-exhaustive) |
|----------|---------------|-----------------|----------------------------------|
| Gemini CLI | `gemini-extension.json` | `name`, `version`, `description`, `contextFileName` | `author`, `license`, `homepage`, `repository`, `keywords` |
| Codex | `.codex-plugin/plugin.json` | `name`, `version`, `description` | `author`, `homepage`, `repository`, `license`, `keywords`, `skills`, `interface` |
| Cursor | `.cursor-plugin/plugin.json` | `name`, `version`, `description` | `author`, `displayName`, `skills`, `homepage`, `repository`, `license`, `keywords` |
| Hermes | `.hermes-plugin/plugin.yaml` | `name`, `version`, `description` | `author`, `license`, `homepage`, `repository`, `keywords`, `skills` |
| Qwen Code | auto-generated | — | — |
| Claude Code | `.claude-plugin/plugin.json` | `name`, `version`, `description` | `displayName`, `author`, `license`, `homepage`, `repository`, `keywords` |

**Notes:**
- **Cursor** supports `displayName` (UI display name) and `skills` (path to skills directory)
- **Qwen Code** auto-generates `qwen-extension.json` from `gemini-extension.json` at install time via `qwen extensions install` — no separate Qwen manifest file is needed in the repo
- **Gemini CLI** requires `contextFileName` pointing to the orchestrator context file
- **Claude Code** uses `scripts/install_claude.sh` to install as a skills-directory plugin (`~/.claude/skills/wf-orc/`). The script copies files and transforms the structure: `commands/wf-orc/*.md` → `commands/*.md` (flattened; subdirectories add no namespace in Claude Code) with `{{args}}` → `$ARGUMENTS`; `skills/`, `agents/`, `workflow.yaml` as-is. `GEMINI.md` is NOT copied — Claude Code does not load CLAUDE.md from plugin roots; orchestrator context is delivered by the self-contained commands and the `orchestrate` skill

## Features

- **12 specialized agents** covering the full development lifecycle
- **Workflow engine** with conditional transitions, parallel branches, and iteration limits
- **Forced progress** — workflow never deadlocks (max 3 iterations per fix cycle)
- **Phase-aware audits** — initial audits (Phase 1) before implementation, verification (Phase 2) after fixes
- **Interactive** — agents can ask the user questions during execution
- **14 skills** — orchestration + domain-specific patterns for agents

## Structure

```
wf-orc/
├── LICENSE                    # MIT License
├── README.md                  # This file
├── AGENTS.md                  # Orchestrator context for Codex/Cursor (byte-identical to GEMINI.md)
├── GEMINI.md                  # Orchestrator context for Gemini CLI, Qwen Code
├── workflow.yaml              # Single source of truth for transitions
├── gemini-extension.json      # Gemini CLI manifest
├── requirements.txt           # Python dependencies (PyYAML)
├── .gitignore                 # Git ignore rules
├── .claude-plugin/plugin.json # Claude Code plugin manifest
├── .cursor-plugin/plugin.json # Cursor manifest
├── .codex-plugin/plugin.json  # Codex manifest
├── .hermes-plugin/plugin.yaml # Hermes manifest
├── .github/workflows/ci.yml   # Minimal CI gate — smoke + bash -n + shellcheck (ADR-011)
├── commands/                  # Qwen Code commands
│   └── wf-orc/
│       ├── run.md             # /wf-orc:run
│       ├── research.md        # /wf-orc:research
│       ├── research-diagnose.md # /wf-orc:research-diagnose
│       └── full.md            # /wf-orc:full
├── skills/                    # Agent Skills (universal)
│   ├── orchestrate/           # Main workflow skill
│   ├── python-professional/   # Python patterns (SKILL.md + advanced.md + examples.md + examples-advanced.md)
│   ├── api-design-principles/ # API design patterns
│   ├── secure-coding-patterns/ # Security patterns
│   ├── database-patterns/     # Database patterns
│   ├── testing-patterns/      # Testing patterns
│   ├── performance-optimization/ # Performance patterns
│   ├── ci-cd-patterns/        # CI/CD patterns
│   ├── observability-patterns/ # Observability patterns
│   ├── git-workflow-patterns/ # Git patterns
│   ├── javascript-typescript-professional/ # JS/TS patterns
│   ├── java-professional/     # Java patterns
│   ├── kotlin-professional/   # Kotlin patterns
│   └── pm-task-tracker/       # External PM dashboard integration
├── agents/                    # Agent prompts (12 agents)
├── templates/                 # Template files for code generation
│   ├── fragments/             # Reusable content fragments (15 files)
│   ├── commands/              # Command templates (run.md.tmpl, etc.)
│   └── GEMINI.md.tmpl        # Context file template
├── scripts/                   # Utility scripts
│   ├── generate_all.py        # Generate all files from templates + workflow.yaml
│   ├── install_claude.sh      # Install wf-orc for Claude Code (copy + transform)
│   └── uninstall_claude.sh    # Uninstall from Claude Code
├── tests/                     # Compatibility test templates + automated smoke test
│   └── test_smoke.py          # Automated smoke test (python3 tests/test_smoke.py)
└── docs/                      # Only reference/ + architecture/ are tracked (rest gitignored)
    ├── reference/             # Developer reference docs (tracked in git)
    │   ├── AUDIT_CHECKLIST.md # Independence-rule audit protocol for fresh-audit waves
    │   ├── CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md
    │   ├── QWEN-CODE-OFFICIAL-REQUIREMENTS.md
    │   ├── FILE_STRUCTURE.md  # Standard directory structure for target projects
    │   ├── RELEASE-0.6.6.md   # Release notes — v0.6.6 audit fix wave
    │   ├── RELEASE-0.6.7.md   # Release notes — v0.6.7 fresh-audit fix wave
    │   ├── RELEASE-0.6.8.md   # Release notes — v0.6.8 audit-checklist fix wave
    │   ├── RELEASE-0.6.9.md   # Release notes — v0.6.9 fresh-audit fix wave
    │   ├── RELEASE-0.6.10.md  # Release notes — v0.6.10 fresh-audit fix wave
    │   ├── RELEASE-0.6.11.md  # Release notes — v0.6.11 fresh-audit fix wave
    │   ├── RELEASE-0.6.12.md  # Release notes — v0.6.12 fresh-audit fix wave
    │   ├── RELEASE-0.6.13.md  # Release notes — v0.6.13 fresh-audit fix wave
    │   ├── SKILL_SPLITTING_STANDARD.md
    │   └── SKILL_SPLITTING_RESULTS.json
    └── architecture/          # Architecture design records (tracked in git)
        ├── system-architecture.md
        ├── component-specifications.md
        ├── data-flow.md
        ├── implementation-plan.md
        ├── implementation-plan-wave2.md
        └── adrs/              # Architecture Decision Records
            ├── ADR-001_pm-terminal-contract.md
            ├── ADR-002_auto-generated-header-placement.md
            ├── ADR-003_smoke-test-design.md
            ├── ADR-004_catch-all-extension.md
            ├── ADR-005_transition-priority-scheme.md
            ├── ADR-006_flag-registry-and-header-mirror.md
            ├── ADR-007_smoke-routing-model-coverage.md
            ├── ADR-008_cr-application-forced-pass-protection.md
            ├── ADR-009_pm-set-based-scoping-stale-echo-catch-all.md
            ├── ADR-010_dynamic-surface-consistency-guards.md
            └── ADR-011_minimal-ci-gate.md
```

> **Note:** `qwen-extension.json` is auto-generated by Qwen Code at install time — not needed in repo.
> **Note:** Large skills are split into `SKILL.md` (core ≤500 lines) + `advanced.md` (deep dives) + `examples.md` (code examples). See `docs/reference/SKILL_SPLITTING_STANDARD.md`.

## Installation

### Qwen Code

```bash
qwen extensions install https://github.com/RomanGovorov/wf-orc
```

### Gemini CLI

```bash
gemini extensions install https://github.com/RomanGovorov/wf-orc
```

### Cursor

1. Open Cursor → Customize → Rules → Add Rule
2. Select "Remote Rule (GitHub)"
3. Enter: `https://github.com/RomanGovorov/wf-orc`

### Codex (OpenAI)

```bash
git clone https://github.com/RomanGovorov/wf-orc ~/.agents/wf-orc
ln -s ~/.agents/wf-orc/skills ~/.agents/skills/wf-orc
```

### Hermes

Install via Hermes plugin manager (see Hermes documentation).

### Claude Code

wf-orc installs as a native Claude Code skills-directory plugin (`wf-orc@skills-dir`).

```bash
git clone https://github.com/RomanGovorov/wf-orc.git
cd wf-orc
bash scripts/install_claude.sh
# Restart Claude Code or run /reload-plugins
```

The install script copies files into `~/.claude/skills/wf-orc/` and transforms the structure:

- `commands/wf-orc/*.md` → `commands/*.md` (flattened) + `{{args}}` → `$ARGUMENTS` — yields `/wf-orc:run`, `/wf-orc:research`, `/wf-orc:research-diagnose`, `/wf-orc:full`
- `skills/`, `agents/`, `workflow.yaml` — copied as-is
- `.claude-plugin/plugin.json` — plugin manifest (auto-discovered as `wf-orc@skills-dir`)
- `GEMINI.md` is NOT copied: Claude Code does not load a plugin-root `CLAUDE.md` into context. Orchestrator context reaches Claude sessions through the self-contained command files and the `orchestrate` skill (in Qwen Code, `GEMINI.md` is loaded via `contextFileName`)

**Update** after `git pull` — just re-run install:
```bash
python3 scripts/generate_all.py   # regenerate commands and context
bash scripts/install_claude.sh    # re-copy everything
```

> **Note:** Installed-copy metadata (e.g. Qwen `.qwen-extension-install.json` `gitCommit`) records the commit at install/update time — later docs-only commits (release notes, audits) do NOT require re-install/re-update. Verify the live surfaces are identical instead of expecting metadata == HEAD (see `docs/reference/AUDIT_CHECKLIST.md` §4.3).

**Uninstall:**
```bash
bash scripts/uninstall_claude.sh
```

**Usage:**

| Command | Description |
|---------|-------------|
| `/wf-orc:run <task>` | Standard workflow (bugfix, task with existing TZ) |
| `/wf-orc:research <task>` | Research requirements, estimate costs |
| `/wf-orc:research-diagnose <task>` | Investigate issues, find root cause |
| `/wf-orc:full <task>` | Full project from scratch |
| `orchestrate` skill | Auto-activates on trigger phrases (no slash command) |

**Manage plugin:**
```bash
claude plugin list                    # see wf-orc@skills-dir
claude plugin disable wf-orc@skills-dir
claude plugin enable wf-orc@skills-dir
```

## Usage

### Qwen Code Commands

| Command | Type | Entry Agent | Use Case |
|---------|------|-------------|----------|
| `/wf-orc:run` | Bugfix | `project-manager` | Fix existing issue, TZ already exists |
| `/wf-orc:research` | Research | `business-analyst` | Research requirements, estimate costs |
| `/wf-orc:research-diagnose` | Diagnostic | `code-reviewer` | Investigate issues, find root cause |
| `/wf-orc:full` | Full project | `business-analyst` | New project from scratch |

### Other Platforms

Use the `orchestrate` skill or describe your task naturally:
- "run orchestration", "fix bug", "fix error", "implement task" → Standard workflow
- "research", "estimate project", "study requirements" → Research workflow
- "diagnose", "investigate", "check why", "root cause", "debug" → Diagnostic workflow
- "create project from scratch", "develop from scratch", "new project" → Full workflow

See `skills/orchestrate/SKILL.md` for the full list of trigger phrases.

## Workflow

> **Note:** `GEMINI.md` and command files are auto-generated from templates + `workflow.yaml`. Run `python scripts/generate_all.py` after modifying workflow to regenerate all files.

```
User Request
  → project-manager
  → architecture-planner
  → [optional audits: security | ui-ux | data]
  → architecture-planner (aggregates)
  → code-implementer
  → code-reviewer
  → [test + performance] (parallel)
  → devops-infrastructure-engineer
  → tech-docs-writer
  → project-manager (done)
```

*This shows the standard workflow (`/wf-orc:run`). Other entry flows: `/wf-orc:research` (business-analyst → architecture-planner → stop), `/wf-orc:research-diagnose` (code-reviewer → diagnostic report → stop), `/wf-orc:full` (business-analyst → architecture-planner → project-manager → full workflow).*

<!-- BEGIN GENERATED:agents_table -->
## Agents

| Agent | Role |
|-------|------|
| `business-analyst` | Requirements gathering, TZ creation, project context |
| `project-manager` | Project management, backlog, prioritization |
| `architecture-planner` | Architecture, planning, documentation |
| `security-auditor` | Security audit, vulnerabilities |
| `ui-ux-accessibility-specialist` | UI specifications, accessibility, UX |
| `data-engineering-architect` | ETL, SQL, data pipelines |
| `code-implementer` | Code implementation, refactoring |
| `code-reviewer` | Independent code review, code quality |
| `comprehensive-test-engineer` | Testing, QA |
| `performance-analyst` | Profiling, load testing |
| `devops-infrastructure-engineer` | CI/CD, infrastructure, deployment |
| `tech-docs-writer` | Documentation, guides, ADRs |
<!-- END GENERATED:agents_table -->

<!-- BEGIN GENERATED:counters_table -->
## Iteration Counters

| Counter | Owner | Max |
|---------|-------|-----|
| `code_review_iteration` | code-reviewer | 3 |
| `test_fix_review_iteration` | code-reviewer | 3 |
| `perf_fix_review_iteration` | code-reviewer | 3 |
| `infrastructure_review_iteration` | code-reviewer | 3 |
| `security_verification_iteration` | security-auditor | 3 |
| `ui_verification_iteration` | ui-ux-accessibility-specialist | 3 |
| `data_verification_iteration` | data-engineering-architect | 3 |
| `test_iteration` | comprehensive-test-engineer | 3 |
| `performance_iteration` | performance-analyst | 3 |
| `documentation_iteration` | tech-docs-writer | 3 |
<!-- END GENERATED:counters_table -->

**Rule:** When counter ≥ max → force forward progress (document unresolved issues, continue workflow).

## How It Works

1. **Skills** (`skills/*/SKILL.md`) — Agent Skills standard, works on all platforms
2. **Commands** (`commands/wf-orc/*.md`) — slash commands (`{{args}}` for Qwen Code; `install_claude.sh` produces flattened `$ARGUMENTS` copies for Claude Code)
3. **Agents** (`agents/*.md`) — Agent prompts loaded by orchestrator
4. **Context** (`GEMINI.md`) — Orchestrator context for Gemini CLI / Codex / Cursor
5. **Workflow** (`workflow.yaml`) — Single source of truth for transitions and conditions

## Code Generation

All command files and context files are auto-generated from templates + `workflow.yaml`. This ensures consistency across all documentation.

### After modifying `workflow.yaml`:

```bash
python scripts/generate_all.py
```

### What gets generated:

| Output File | Template | Generated From |
|-------------|----------|----------------|
| `commands/wf-orc/run.md` | `templates/commands/run.md.tmpl` | workflow.yaml transitions + counters + condition map |
| `commands/wf-orc/full.md` | `templates/commands/full.md.tmpl` | static fragments only (no GENERATED directives) |
| `commands/wf-orc/research.md` | `templates/commands/research.md.tmpl` | static content |
| `commands/wf-orc/research-diagnose.md` | `templates/commands/research-diagnose.md.tmpl` | static content |
| `GEMINI.md` | `templates/GEMINI.md.tmpl` | workflow.yaml agents + counters |
| `AGENTS.md` | (copy of `GEMINI.md`) | byte-identical copy for platforms that don't resolve file pointers |

**Note:** BA-transitions (`T_BA_EXIT`, `T_BA_RESEARCH`) are excluded from the generated condition map — they apply only to `/wf-orc:full` and `/wf-orc:research` entry flows.

### Template directives:

- `{{INCLUDE:fragments/file.md}}` — inserts content from `templates/fragments/`
- `{{GENERATED:agents_table}}` — generates agents table from workflow.yaml
- `{{GENERATED:counters_table}}` — generates counters table from workflow.yaml
- `{{GENERATED:condition_evaluation_map}}` — generates transitions table from workflow.yaml
- `{{GENERATED:counter_ownership_table}}` — generates counter ownership from workflow.yaml

### Manual edits:

- Edit **templates** in `templates/` for structural changes
- Edit **`workflow.yaml`** for workflow logic changes (agents, transitions, counters)
- Run **`generate_all.py`** to regenerate all output files

### Structure:

```
templates/
├── fragments/                    # Reusable content fragments (15 files)
│   ├── artifact_forwarding.md
│   ├── artifact_validation.md
│   ├── code_implementer_mapping.md
│   ├── code_reviewer_context.md
│   ├── derived_conditions.md
│   ├── forced_progress.md
│   ├── glossary.md
│   ├── initialize_counters.md
│   ├── no_skipping.md
│   ├── orchestrator_verification_protocol.md
│   ├── parallel_execution.md
│   ├── phase1_aggregation.md
│   ├── phase_detection.md
│   ├── user_interaction.md
│   └── workflow_completion.md
├── commands/                     # Command templates
│   ├── run.md.tmpl
│   ├── full.md.tmpl
│   ├── research.md.tmpl
│   └── research-diagnose.md.tmpl
└── GEMINI.md.tmpl               # Context file template
```

**Requirements:**
- Python 3.7+
- PyYAML (`pip install pyyaml`)

**Note:** Output files are overwritten completely. Manual edits to generated files will be lost. Edit templates or `workflow.yaml` instead.

## How to Modify Workflow

Step-by-step guide for making changes to the workflow.

### Step 1: Edit workflow.yaml

Make your changes in `workflow.yaml` — this is the **single source of truth**:

- Add/remove agents → `agents:` section
- Add/remove transitions → `transitions:` section
- Add/remove counters → `iteration_counters:` section
- Modify conditions, artifacts, processes

### Step 2: Edit templates (if needed)

If you need to change the **structure** of generated files (not just data):

- `templates/commands/run.md.tmpl` — structure of /wf-orc:run command
- `templates/commands/full.md.tmpl` — structure of /wf-orc:full command
- `templates/commands/research.md.tmpl` — structure of /wf-orc:research command
- `templates/commands/research-diagnose.md.tmpl` — structure of /wf-orc:research-diagnose command
- `templates/GEMINI.md.tmpl` — structure of context file
- `templates/fragments/*.md` — reusable content sections

### Step 3: Regenerate files

```bash
python scripts/generate_all.py
```

This regenerates:
- `commands/wf-orc/run.md`
- `commands/wf-orc/full.md`
- `commands/wf-orc/research.md`
- `commands/wf-orc/research-diagnose.md`
- `GEMINI.md`

### Step 4: Regenerate README.md tables

`patch_readme()` in `generate_all.py` automatically updates the agents and counters
tables between `<!-- BEGIN GENERATED -->` / `<!-- END GENERATED -->` markers.
No manual editing needed — just run `python3 scripts/generate_all.py`.

### Step 5: Verify

Run project verification (see [Project Verification](#project-verification) below).

### Step 6: Bump version

Update version in `workflow.yaml`, all plugin manifests, and test templates
(smoke check 4 enforces agreement across all these surfaces):

```bash
# Update version in workflow.yaml (single source of truth — quoted value)
sed -i 's/^version: "0.6.3"/version: "0.6.4"/' workflow.yaml

# Update version in JSON manifests (example: 0.6.3 → 0.6.4)
sed -i 's/"version": "0.6.3"/"version": "0.6.4"/g' \
  gemini-extension.json \
  .claude-plugin/plugin.json \
  .codex-plugin/plugin.json \
  .cursor-plugin/plugin.json

# Update version in YAML manifest
sed -i 's/^version: 0.6.3/version: 0.6.4/' .hermes-plugin/plugin.yaml

# Update version in test templates
sed -i 's/wf-orc version:\*\* 0.6.3/wf-orc version:** 0.6.4/g' \
  tests/qwen-compatibility-test.md \
  tests/claude-compatibility-test.md
```

### Step 7: Commit

```bash
git add -A
git commit -m "feat: description of changes"
```

---

## Project Verification

Run these checks to verify project consistency. Launch agents in parallel for speed.

### Full Verification (recommended)

Run both agents in parallel:

```
Run tech-docs-writer and code-reviewer in parallel for a full verification from scratch
```

**Prompts:**

<details>
<summary>tech-docs-writer prompt</summary>

```
Perform a full documentation audit of the wf-orc project from scratch.

Context: wf-orc is a multi-agent workflow orchestrator for AI platforms (Qwen Code, Claude Code, Gemini CLI, Cursor, Codex, Hermes). It orchestrates 12 specialized agents.

IMPORTANT: Check file CONTENTS, not just structure. Read each file completely.

## What to check:

### 1. README.md
- All 12 agents in the table match agents/*.md
- Commands (/wf-orc:run, /wf-orc:research, /wf-orc:research-diagnose, /wf-orc:full) are described correctly
- Iteration counters table (should have 10 counters)
- Workflow diagram reflects actual transitions
- Structure tree shows all directories (including scripts/, templates/)
- "Platform-Specific Manifest Fields" section is correct

### 2. GEMINI.md
- Must be SYNCHRONIZED with workflow.yaml (agents, counters)
- Verify that generate_all.py script generates correct content
- No @ includes (should be replaced with inline content)
- Reference to workflow.yaml is present

### 3. workflow.yaml
- All 12 agents are defined
- All transitions are valid — no orphans, no dead ends
- Condition Evaluation Map matches actual conditions
- Iteration counters (10 items) — all defined
- Process definitions are correct
- code-implementer states are correct

### 4. Agents (agents/*.md)
- Each of the 12 agents has correct frontmatter
- Agent name matches workflow.yaml
- No cross-references to non-existent files

### 5. Commands (commands/wf-orc/*.md)
- run.md, research.md, research-diagnose.md, full.md
- Transitions match workflow.yaml
- Condition Evaluation Map is correct

### 6. Skills (skills/**/*.md)
- Each SKILL.md has valid frontmatter
- No duplication between skills

### 7. Plugin manifests
- gemini-extension.json
- .claude-plugin/plugin.json, .codex-plugin/plugin.json, .cursor-plugin/plugin.json, .hermes-plugin/plugin.yaml
- Versions are consistent
- Platform-specific fields are correct

### 8. Templates
- templates/fragments/*.md — all fragments exist
- templates/commands/*.tmpl — all templates exist
- templates/GEMINI.md.tmpl — template exists

### 9. Scripts
- scripts/generate_all.py — works correctly
- Run the script and verify all files are generated

### 10. Cross-references
- All links between files are valid
- No broken links

Create a detailed report with ALL found issues:
- Critical (broken links, wrong names, mismatches)
- Medium (outdated information, omissions)
- Low (stylistic, minor inaccuracies)
```

</details>

<details>
<summary>code-reviewer prompt</summary>

```
Perform a full code review of the wf-orc project from scratch.

Context: wf-orc is a multi-agent workflow orchestrator for AI platforms. The project consists of markdown documentation, YAML workflow, JSON plugin manifests, and Python scripts.

## What to check:

### 1. workflow.yaml (central file)
- YAML syntax validity
- All 12 agents are defined correctly
- All transitions are valid — no **unbounded** cycles (every loop is guarded by an iteration counter), no dead ends, no unreachable states
- Conditions are correct and consistent
- Iteration counters (10 items) — all defined
- Process definitions (11 processes) are correct
- code-implementer states (7 states) are correct
- Escalation paths are correct
- Parallel transitions (T45a, T45b) are correct

### 2. Plugin manifests (JSON/YAML)
- gemini-extension.json, .claude-plugin/plugin.json, .codex-plugin/plugin.json, .cursor-plugin/plugin.json, .hermes-plugin/plugin.yaml
- JSON validity
- Version consistency
- Description consistency
- Platform-specific fields are correct

### 3. Agents (agents/*.md)
- Each of the 12 agents has correct frontmatter
- Result JSON schemas are valid
- No contradictions in instructions
- Tools lists are correct

### 4. Commands (commands/wf-orc/*.md)
- run.md, research.md, research-diagnose.md, full.md
- Transitions match workflow.yaml
- Condition Evaluation Map is correct

### 5. Skills (skills/**/*.md)
- Each SKILL.md has valid frontmatter
- Domain skills have paths for auto-trigger
- No duplication between skills

### 6. Templates
- templates/fragments/*.md — all fragments
- templates/commands/*.tmpl — all templates
- templates/GEMINI.md.tmpl

### 7. Scripts
- scripts/generate_all.py
- Code is correct
- Handles all cases
- Generates correct files

### 8. Architecture
- No information duplication between files
- Single source of truth (workflow.yaml) is enforced
- Version consistency across all manifests

### 9. Security
- No hardcoded secrets
- API keys are passed correctly (in headers, not in URL)
- No potential injection vulnerabilities

Create a detailed report with categorization:
- Critical (broken logic, invalid YAML/JSON)
- High (architectural issues, security risks)
- Medium (mismatches, duplication)
- Low (improvements, refactoring)
```

</details>

### Quick Consistency Check

For a fast check of just the generated files consistency:

```
Verify that GEMINI.md and commands/wf-orc/*.md are synchronized with workflow.yaml. Run python scripts/generate_all.py and compare the result with current files.
```

### Automated Smoke Test

Run the automated smoke test — 26 checks (generation idempotency, GEMINI/AGENTS sync,
command frontmatter, version agreement, diagnose presence + hyphen command-name guard,
workflow structure, PM terminal contract, cross-surface counts, PM context scoping +
priority, auditor/CTE-PA truth tables, AP routing, no-dead-end sweep, priority notes +
flag registry, flag-contract linter, header-mirror sync, BA truth table, routing-model
coverage completeness, CR-application forced-pass truth table, structural loop
counter-guard linter, agent/skill frontmatter contract, manifest required-fields
schema + README table cross-check, skill splitting guard, README live-version scan,
code-block-aware cross-link linter, artifact-path contract):

```bash
python3 tests/test_smoke.py
```

Exit code 0 = all checks pass; per-check PASS/FAIL output otherwise. Requires only
stdlib + PyYAML (`requirements.txt`); safe on a dirty working tree.

### After Making Changes

After fixing issues found during verification:

1. Run `python scripts/generate_all.py` to regenerate files
2. Re-run verification to confirm fixes
3. Bump version if needed
4. Commit changes

## License

MIT
