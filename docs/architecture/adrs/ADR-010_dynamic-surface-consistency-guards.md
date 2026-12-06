# ADR-010 — Dynamic surface-consistency guards (B1–B7) extend the smoke gate

**Status:** Accepted (2026-12-06, wave 8 / TSK-042+043, audit-15 M1/R1)
**Author:** architecture-planner
**Extends:** ADR-003 (stdlib non-mutating smoke gate), ADR-006 (flag registry + runtime budget), ADR-007 (documented-model literals guarded by checks). Does not supersede them. ADR-001…009 byte-unchanged.

## Context

The fifteenth independent audit (`.wf-orc/artifacts/diagnostics/diagnostic-fresh-audit-2026-12-06.md` §5, M1) ran mutation probes on scratch copies (`/tmp/wf_audit/probe_mutations.sh`, `mut_results.txt`): **8/8 routing mutations CAUGHT**, but **7 peripheral classes NOT caught (exit=0)** — B1 README live-version drift, B2 broken cross-link, B3 agent frontmatter name mismatch, B4 manifest required-field removal, B5 SKILL.md >500 lines, B6 `disallowedTools` removal, B7 `file_conventions` path drift. The current state of all 7 classes is CLEAN — this is regression protection, not defect fixing. B6 is architecturally critical: removing `disallowedTools` would let an agent launch sub-agents, violating the core orchestration convention (orchestrator owns all transitions; agents never launch agents).

Structural causes in `tests/test_smoke.py`: check 3 validates COMMAND frontmatter only (not agents/skills); check 4 validates versions only (not other required manifest fields); no link linter, splitting guard, `disallowedTools` assert, or three-surface artifact-path comparison exists.

## Decision

Add **6 dynamic checks** (append-only to `CHECKS`; existing 20 byte-unchanged in behavior), all `--root`-aware, non-mutating, computed from file contents (no hardcoded pass-lists), reusing existing helpers (`FRONTMATTER_RE`, `MANIFESTS`, `read_text`, `load_workflow`):

- **Check 21 — agent/skill frontmatter contract (B3+B6 merged):** all `agents/*.md` + `skills/*/SKILL.md`; frontmatter at byte 0, valid YAML, `name` ≡ file stem (agents) / directory (skills), non-empty `description`; agents additionally `maxTurns` numeric and `disallowedTools` ⊇ {Agent, agent, Task, task}. Error messages name the violated invariant + file.
- **Check 22 — manifest required-fields schema (B4):** single documented contract constant `MANIFEST_REQUIRED_FIELDS`, source-cited, enforced TWO ways: (1) each of the 5 manifests carries every constant field with a non-empty value; (2) the constant ≡ the required-field sets dynamically parsed from the README «Platform-Specific Manifest Fields» table (README.md:27-34). Table parse fails loudly if <5 manifest rows / expected columns are absent.
- **Check 23 — skill splitting (B5):** every `skills/*/SKILL.md` ≤500 lines (SKILL_SPLITTING_STANDARD; current max 477).
- **Check 24 — README live-version scan (B1):** semver mentions in README prose OUTSIDE fenced blocks, GENERATED marker sections, markdown link targets, backtick path tokens, and `RELEASE-X.Y.Z` filename tokens must ≡ `workflow.yaml` version. Generic semver regex (not a hardcoded `0.6` prefix). Current live mentions = 0 → vacuous pass.
- **Check 25 — code-block-aware cross-link linter (B2):** markdown links + backtick paths containing `/` (extension whitelist) across tracked live surfaces resolve file-relative OR repo-root. Generic exemptions: fences, external URLs/anchors, placeholder metacharacters, and `WORKING_PREFIXES` (gitignored project-workflow surfaces absent from the extension repo and from scratch copies). A narrow, commented allowlist keyed by (source file, exact target) covers the 2 audit-verified legitimate exceptions.
- **Check 26 — artifact-path contract (B7):** the 6 working-artifact families (reviews/review-, implementation/implementation-report, testing/test-report, diagnostics/diagnostic-, context/doc-review-state, workflow/workflow-complete) must agree on directory + family stem across `workflow.yaml file_conventions.agent_file_responsibilities`, `docs/reference/FILE_STRUCTURE.md`, and the owner agent's file text. Path tokens extracted dynamically (capturing drifted directories, not only `.wf-orc`-prefixed ones); glob/`<TSK-ID>`/date suffix variants collapse to the family stem; directories compared exactly.

Final live count: **26** (20 → 23 at TSK-042 → 26 at TSK-043). The live count claim stays single-carrier (README §Automated Smoke Test) + smoke docstring history + pytest collection parity.

## Options considered

- **B4 field-set source:** (a) pure README-table derivation — rejected: a weakened table would silently weaken the guard (no independent anchor); (b) pure hardcoded constant — rejected: drifts from the table (the task forbids a drift-prone duplicate); (c) **constant + bidirectional cross-check (CHOSEN)** — catches both manifest drift and table drift; official-requirements docs cited as upstream-minimum rationale, not parsed (prose, fragile). The README table is the repo distribution contract (a superset of platform minimums: it adds `description` everywhere and `contextFileName` for Gemini).
- **B3+B6 granularity:** separate checks vs **merged frontmatter-contract check (CHOSEN)** — one parse pass, same coverage; probes still distinguish via invariant-naming error messages. Permitted by TSK-042; keeps count at the lower bound (23/26).
- **B2 exception handling:** silent broad skip — rejected (unacceptable per task); context-aware resolution — viable but opaque; **explicit narrow allowlist (CHOSEN)** — auditable, keyed by (source, target), must NOT mask real repo paths (notably the new `.github/workflows/ci.yml` from TSK-044).
- **B1 scope:** naive «any version string» scan — rejected: would flag fenced sed examples, the fenced repo tree, and historical RELEASE pointers (all intentionally illustrative/historical); **fence/path/RELEASE-aware live-prose scan (CHOSEN)**. The audit's B1 probe mutated a FENCED occurrence — the regression probe is adapted to inject an OUTSIDE-fence live mention.
- **B7 mechanism:** hardcoded substring-presence pairs (audit's `check_consistency2.py` approach) — rejected as a hardcoded pass-list; **dynamic extraction + symmetric three-surface comparison (CHOSEN)**. Family-stem scope is a documented contract constant (ADR-007 documented-model-literal precedent), cross-checked against the DSL.
- **B7 fourth surface (tests/*.md checklists):** **DEFERRED** — checklists reference paths illustratively; marginal gain vs normalization complexity; W4-FUZZ residual follow-up.

## Consequences

- The peripheral regression classes B1–B7 become enforced; routing core unchanged (M1–M8 stay 8/8 CAUGHT). `disallowedTools` (B6) — the orchestration invariant — is now guarded on ALL 12 agents, not a probed subset.
- **Scratch-safety is binding:** `git archive` copies lack gitignored files; B2's `WORKING_PREFIXES`/placeholder exemptions and B1/B7's tracked-file-only reads prevent false FAILs on every scratch run. Each probe batch includes a healthy-control scratch run (exit 0) — a guard that fails every copy would destroy the regression signal.
- Runtime: +6 checks are file reads / set ops (no extra generator runs) — ADR-006 <5s budget preserved (measure at implementation; perf stage re-verifies).
- DSL byte-frozen: B7 must NEVER edit `file_conventions` values to satisfy the check — fix the check, not the contract.
- Claims ripple bounded: README count + enumeration + docstring + pytest parity; historical «8/20 checks» records NOT actualized; no new numeric count claims elsewhere.
- Residual (honest): needle-phrase guards (O1/O2/numbering/W5-NEEDLE), installer property/fuzz, R4 e2e simulator / live-registry / token-budget, and the B7 checklist surface remain follow-ups (NOT authorized this wave). The link linter's allowlist must be re-validated whenever a new live surface or illustrative path is added.
