#!/usr/bin/env python3
"""Automated smoke test for wf-orc (TSK-005, finding L7; design: ADR-003).

Guards against the regression classes found by the 2026-12-03 diagnostic:
  M1/M3  diagnose workflow not propagated across surfaces
  M2     PM terminal-contract gaps (truth-table simulation, plan section 5.2)
  M4     AUTO-GENERATED comment before command frontmatter
  L3     version drift across manifests / test templates
  plus   generation idempotency and workflow.yaml DSL integrity.

TSK-012/013/014 (wave 2/3) added the routing truth tables (checks 9-14), the
flag_registry and the flat verbatim header mirror. TSK-016 (finding L2, ADR-006
D7b-e) adds: the flag-contract linter (forward + reverse coverage, check 15),
bidirectional header exact-text sync (check 16), the BA string-literal truth
table + parser differential sanity (check 17), and a STRICT unknown-identifier
resolver wired into every truth table / sweep (unknown flags raise, never
silently evaluate to False).

TSK-021 (finding M2, ADR-007) adds: routing-model coverage completeness
(check 18 — every transitions[] ID must be evaluated by at least one truth
table; CONTEXT_SCOPES partition-checked against the DSL in both directions)
and YAML-derived parallel sets (derive_parallel_sets replaces the dead
PARALLEL_SETS literal; the check-13 PARALLEL-SET SPLIT guard now uses the
derived code-reviewer co-fire set). T12a/b/c are type: conditional in the DSL
(not parallel_start) — the audit subset is derived via phase: initial_audit_collect.

TSK-025 (finding M1, fresh audit 2026-12-04, ADR-008) adds: the CR-application
forced-pass truth table (check 19 — conforming XOR → exactly one transition,
iter>=3 → forced forward T45a/T45b or T_EXPRESS_TEST, stale-counter reset-miss
and both-flags priority rows WITH counter evaluation, flagless fallback) and
the fully YAML-derived structural loop counter-guard linter (check 20 —
increment_on guards, loop boundedness, dispatch linkage, documentation needles;
zero transition-ID literals; covers ALL type:loop transitions of ALL agents).

TSK-026 (finding M2, fresh audit 2026-12-04, ADR-009) adds: PM SET-BASED context
scoping (CONTEXT_SCOPES["project-manager"] — entry/doc_review/express_final;
T01/T01_EXPRESS OUT of doc_review/express_final, so a stale backlog_approved echo
can no longer restart the pipeline — the workflow.yaml guarantee is enforced,
not narrowed), the express_final sweep pair, the documented PM no-match catch-all
(pm_catch_all → force T_PM_FORCE_TERMINATE), check-12 stale-echo/express_final/
entry-revision-only rows + YAML documentation needles, and the check-18 terminal
exemption (YAML type-derived; non-terminal overlap still fails). No new check —
extends 12/13/18; transition conditions and the 45-count unchanged.

TSK-042 (finding M1, fresh audit 2026-12-06, ADR-010) adds the structural
surface guards closing mutation blind spots B3/B4/B5/B6: the agent/skill
frontmatter contract (check 21 — B3+B6 merged: frontmatter at byte 0, name ≡
file stem / skill directory, non-empty description, agents maxTurns numeric
and disallowedTools ⊇ {Agent, agent, Task, task} on ALL 12 agents — the
orchestration invariant that agents never launch agents), the manifest
required-fields schema (check 22 — B4: documented contract constant
MANIFEST_REQUIRED_FIELDS enforced TWO ways: non-empty values in all 5
manifests + bidirectional cross-check against the README «Platform-Specific
Manifest Fields» table, loud parse failure), and the skill splitting guard
(check 23 — B5: every skills/*/SKILL.md ≤500 lines, SKILL_SPLITTING_STANDARD).
Checks 21–23; routing core (checks 1–20) unchanged in behavior.

TSK-043 (finding M1, fresh audit 2026-12-06, ADR-010) adds the surface-
consistency guards closing mutation blind spots B1/B2/B7: the README live-
version scan (check 24 — B1: semver in live prose OUTSIDE fences, GENERATED
sections, markdown link targets, backtick spans and RELEASE-X.Y.Z pointers
must equal workflow.yaml's version; current live mentions = 0 → vacuous pass),
the code-block-aware cross-link linter (check 25 — B2: markdown links +
backtick paths on tracked live surfaces resolve file-relative OR repo-root;
WORKING_PREFIXES + a narrow commented (source,target) allowlist exempt the
gitignored working surfaces and the 2 audit-verified legitimate exceptions),
and the artifact-path contract (check 26 — B7: the 6 working-artifact families
agree on directory + stem across workflow.yaml file_conventions,
docs/reference/FILE_STRUCTURE.md and the owner agent's File Naming Notes;
dynamic 3-surface extraction, symmetric, directories compared exactly; the
tests/*.md checklist 4th surface is DEFERRED). Checks 24–26; routing core
(checks 1–20) and structural guards (21–23) unchanged in behavior. Live count
26 (20 → 23 at TSK-042 → 26 at TSK-043).

Usage:
    python3 tests/test_smoke.py [--root PATH]

Exit code 0 = all checks pass, 1 = at least one failure (per-check PASS/FAIL
output). Dependencies: stdlib + PyYAML only (requirements.txt). No network.

All assertions are DYNAMIC (read current files) — no hardcoded versions or
absolute counts. Paths resolve relative to the repo root (this file's
parent.parent), so a scratch copy of the tree tests itself; --root overrides.

Write behavior: the only writes are the generator's own output rewrites
(check 1), which produce identical bytes when the tree is in sync — safe on a
dirty working tree (sha256 comparison, no reliance on `git diff`). Nothing is
written outside the repo root, and no temp files are created.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

DEFAULT_ROOT = Path(__file__).resolve().parent.parent

# Plugin manifests carrying a version field (same set as generate_all.py).
MANIFESTS = {
    "gemini-extension.json": "json",
    ".claude-plugin/plugin.json": "json",
    ".codex-plugin/plugin.json": "json",
    ".cursor-plugin/plugin.json": "json",
    ".hermes-plugin/plugin.yaml": "yaml",
}

FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---(?=\n|$)", re.DOTALL)
TEST_VERSION_RE = re.compile(r"wf-orc version:\*\*\s*([0-9.]+)")


def read_text(root, rel):
    return (root / rel).read_text(encoding="utf-8")


def load_workflow(root):
    return yaml.safe_load(read_text(root, "workflow.yaml"))


# ---------------------------------------------------------------------------
# Check 1: generation idempotency (non-mutating content-wise, sha256-based)
# ---------------------------------------------------------------------------

def check_idempotency(root):
    """Run the generator twice; generated files must keep identical bytes."""
    errors = []
    targets = [root / "AGENTS.md", root / "GEMINI.md", root / "README.md"]
    targets += sorted((root / "commands" / "wf-orc").glob("*.md"))
    missing = [str(p.relative_to(root)) for p in targets if not p.exists()]
    if missing:
        return [f"missing generated file(s): {', '.join(missing)}"]

    def hashes():
        return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in targets}

    before = hashes()
    for run in (1, 2):
        proc = subprocess.run(
            [sys.executable, str(root / "scripts" / "generate_all.py")],
            cwd=str(root), capture_output=True, text=True,
        )
        if proc.returncode != 0:
            errors.append(
                f"generator run {run} exited {proc.returncode}:\n"
                f"{proc.stdout}{proc.stderr}"
            )
            return errors
        after = hashes()
        drift = [str(p.relative_to(root)) for p in targets if before[p] != after[p]]
        if drift:
            errors.append(
                f"generator run {run} changed content of: {', '.join(drift)} "
                "(generated files are out of sync with templates/workflow.yaml)"
            )
        before = after
    return errors


# ---------------------------------------------------------------------------
# Check 2: GEMINI.md == AGENTS.md (byte-identical)
# ---------------------------------------------------------------------------

def check_context_sync(root):
    gemini = (root / "GEMINI.md").read_bytes()
    agents = (root / "AGENTS.md").read_bytes()
    if gemini != agents:
        return ["GEMINI.md and AGENTS.md are not byte-identical "
                "(regenerate with: python3 scripts/generate_all.py)"]
    return []


# ---------------------------------------------------------------------------
# Check 3: command frontmatter at byte 0 (M4 guard)
# ---------------------------------------------------------------------------

def check_frontmatter(root):
    errors = []
    commands = sorted((root / "commands" / "wf-orc").glob("*.md"))
    if not commands:
        return ["no command files found in commands/wf-orc/"]
    for path in commands:
        name = str(path.relative_to(root))
        text = path.read_text(encoding="utf-8")
        match = FRONTMATTER_RE.match(text)
        if not match:
            errors.append(
                f"{name}: frontmatter not at byte 0 — Qwen parseMarkdownCommand "
                "requires /^---\\n/ (M4 regression: comment/text before frontmatter)"
            )
            continue
        try:
            data = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            errors.append(f"{name}: frontmatter is not valid YAML: {exc}")
            continue
        if not isinstance(data, dict) or not str(data.get("description") or "").strip():
            errors.append(f"{name}: frontmatter has no non-empty 'description'")
    return errors


# ---------------------------------------------------------------------------
# Check 4: version agreement (L3 guard)
# ---------------------------------------------------------------------------

def check_versions(root):
    errors = []
    expected = str(load_workflow(root).get("version") or "")
    if not expected:
        errors.append("workflow.yaml has no version field")
    for rel, fmt in MANIFESTS.items():
        path = root / rel
        if not path.exists():
            errors.append(f"missing manifest: {rel}")
            continue
        text = path.read_text(encoding="utf-8")
        data = yaml.safe_load(text) if fmt == "yaml" else json.loads(text)
        version = str(data.get("version") or "")
        if version != expected:
            errors.append(f"{rel}: version {version!r} != workflow.yaml {expected!r}")
    found = 0
    for path in sorted((root / "tests").glob("*.md")):
        match = TEST_VERSION_RE.search(path.read_text(encoding="utf-8"))
        if match:
            found += 1
            if match.group(1) != expected:
                errors.append(
                    f"{path.relative_to(root)}: header version {match.group(1)!r} "
                    f"!= workflow.yaml {expected!r}"
                )
    if found == 0:
        errors.append("no tests/*.md version header found "
                      "(expected 'wf-orc version:** X.Y.Z' in test templates)")
    return errors


# ---------------------------------------------------------------------------
# Check 5: diagnose presence across surfaces (M1/M3 guard)
#          + canonical hyphen command name (H1 guard, TSK-011)
# ---------------------------------------------------------------------------

def check_diagnose(root):
    errors = []

    def mentions(rel, *needles):
        path = root / rel
        if not path.exists():
            errors.append(f"missing surface: {rel}")
            return
        text = path.read_text(encoding="utf-8")
        if not any(needle in text for needle in needles):
            errors.append(f"{rel}: no mention of {' / '.join(needles)}")

    mentions("skills/orchestrate/SKILL.md", "research-diagnose")
    mentions("README.md", "research-diagnose")
    mentions("AGENTS.md", "diagnose")
    mentions("GEMINI.md", "diagnose")
    for path in sorted((root / "tests").glob("*.md")):
        if "diagnose" not in path.read_text(encoding="utf-8"):
            errors.append(f"{path.relative_to(root)}: no diagnose test case")

    for rel in ("templates/commands/research-diagnose.md.tmpl",
                "commands/wf-orc/research-diagnose.md"):
        if not (root / rel).exists():
            errors.append(f"missing: {rel}")

    templates = sorted((root / "templates" / "commands").glob("*.md.tmpl"))
    commands = sorted((root / "commands" / "wf-orc").glob("*.md"))
    if len(templates) != len(commands):
        errors.append(
            f"command template count ({len(templates)}) != generated command count "
            f"({len(commands)})"
        )
    readme = read_text(root, "README.md")
    for path in commands:
        # H1: the registered command name is the file stem verbatim (hyphen),
        # e.g. research-diagnose.md → /wf-orc:research-diagnose — no colon mangling.
        slash = "/wf-orc:" + path.stem
        if slash not in readme:
            errors.append(f"README.md does not enumerate {slash}")

    # H1 negative guard: the colon form is NOT a registered command name on
    # either platform (canonical: /wf-orc:research-diagnose). It must not
    # appear in any LIVE surface. Historical/working surfaces (.wf-orc/,
    # tasks/, docs/audits/, docs/reviews/, docs/audit-*.md) are immutable
    # evidence and deliberately excluded from this scan.
    colon = "research:diagnose"
    live = [root / rel for rel in (
        "README.md", "AGENTS.md", "GEMINI.md",
        "skills/orchestrate/SKILL.md", "agents/code-reviewer.md",
        "scripts/install_claude.sh",
    )]
    live += sorted((root / "templates").rglob("*"))
    live += sorted((root / "commands" / "wf-orc").glob("*.md"))
    live += sorted((root / "tests").glob("*.md"))
    live += sorted((root / "docs" / "reference").glob("*.md"))
    for path in live:
        if not path.is_file():
            continue
        if colon in path.read_text(encoding="utf-8"):
            errors.append(
                f"{path.relative_to(root)}: colon form 'research:diagnose' found — "
                "canonical command name is '/wf-orc:research-diagnose' (H1)"
            )
    return errors


# ---------------------------------------------------------------------------
# Check 6: workflow.yaml structure + header map coverage
# ---------------------------------------------------------------------------

def check_workflow_structure(root):
    errors = []
    text = read_text(root, "workflow.yaml")
    workflow = yaml.safe_load(text)
    agents = {a["id"] for a in workflow.get("agents", [])}
    transitions = workflow.get("transitions", [])

    ids = [t["id"] for t in transitions]
    dupes = sorted({tid for tid in ids if ids.count(tid) > 1})
    if dupes:
        errors.append(f"duplicate transition IDs: {', '.join(dupes)}")
    for t in transitions:
        if t["from"] not in agents:
            errors.append(f"{t['id']}: unknown 'from' agent {t['from']!r}")
        if t["to"] not in agents and t["to"] != "_terminal":
            errors.append(f"{t['id']}: unknown 'to' agent {t['to']!r}")
    with_outgoing = {t["from"] for t in transitions}
    for agent in sorted(agents - with_outgoing):
        errors.append(f"agent {agent!r} has no outgoing transitions")
    for counter_id, counter in workflow.get("iteration_counters", {}).items():
        if counter.get("owner") not in agents:
            errors.append(f"counter {counter_id!r}: unknown owner {counter.get('owner')!r}")

    if "\nagents:" not in text:
        errors.append("cannot locate header Condition Evaluation Map "
                      "(no '\\nagents:' boundary in workflow.yaml)")
    else:
        header = text.split("\nagents:", 1)[0]
        for tid in ids:
            if not re.search(r"\b" + re.escape(tid) + r"\b", header):
                errors.append(f"transition {tid} missing from header Condition Evaluation Map")

    readme = read_text(root, "README.md")
    n_processes = len(workflow.get("processes", []))
    for claim in re.findall(r"(\d+)\s+processes", readme):
        if int(claim) != n_processes:
            errors.append(f"README.md claims {claim} processes, "
                          f"workflow.yaml defines {n_processes}")
    return errors


# ---------------------------------------------------------------------------
# Check 7: PM terminal contract — truth-table simulation (M2 guard)
# ---------------------------------------------------------------------------
# Mini evaluator for the workflow.yaml condition DSL subset used by PM
# transitions: AND / OR / NOT, comparisons (< > <= >= == !=), parentheses,
# identifiers (result flags, default False) and documentation_iteration
# (numeric, from simulated workflow state). No eval() of raw strings.

_TOKEN_RE = re.compile(
    r"\s*(<=|>=|==|!=|<|>|\(|\)|\d+|\"[^\"]*\"|[A-Za-z_][A-Za-z0-9_]*)")
_COMPARISONS = {
    "<": lambda a, b: a < b,
    ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b,
    ">=": lambda a, b: a >= b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}


def _tokenize(condition):
    tokens, pos = [], 0
    while pos < len(condition):
        match = _TOKEN_RE.match(condition, pos)
        if not match:
            if not condition[pos:].strip():
                break
            raise ValueError(f"cannot tokenize condition at: {condition[pos:]!r}")
        tokens.append(match.group(1))
        pos = match.end()
    return tokens


class _ConditionParser:
    """Recursive-descent parser: or -> and -> unary -> comparison -> atom."""

    def __init__(self, tokens, resolve):
        self.tokens = tokens
        self.pos = 0
        self.resolve = resolve

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self):
        token = self.peek()
        self.pos += 1
        return token

    def parse(self):
        value = self.parse_or()
        if self.peek() is not None:
            raise ValueError(f"unexpected token {self.peek()!r}")
        return value

    def parse_or(self):
        value = self.parse_and()
        while self.peek() == "OR":
            self.take()
            rhs = self.parse_and()
            value = bool(value) or bool(rhs)
        return value

    def parse_and(self):
        value = self.parse_unary()
        while self.peek() == "AND":
            self.take()
            rhs = self.parse_unary()
            value = bool(value) and bool(rhs)
        return value

    def parse_unary(self):
        if self.peek() == "NOT":
            self.take()
            return not self.parse_unary()
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_atom()
        op = self.peek()
        if op in _COMPARISONS:
            self.take()
            return _COMPARISONS[op](left, self.parse_atom())
        return left

    def parse_atom(self):
        token = self.take()
        if token is None:
            raise ValueError("unexpected end of condition")
        if token == "(":
            value = self.parse_or()
            if self.take() != ")":
                raise ValueError("missing closing parenthesis")
            return value
        if token.isdigit():
            return int(token)
        if token.startswith('"'):
            return token[1:-1]          # string literal (BA task_type, TSK-016)
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token):
            if token in ("AND", "OR", "NOT"):
                raise ValueError(f"misplaced keyword {token!r}")
            return self.resolve(token)
        raise ValueError(f"unexpected token {token!r}")


def evaluate_condition(condition, flags, doc_iter=0, counters=None, universe=None):
    """Evaluate a condition string against result flags + simulated workflow state.

    Backwards-compatible with the original PM signature (condition, flags, doc_iter).
    `counters` (optional) supplies the FULL iteration-counter dict (all 10 names from
    workflow.yaml iteration_counters); it takes precedence over `doc_iter` for
    documentation_iteration. Flags absent from the row default to False.

    `universe` (optional, TSK-016 strict resolver): the declared flag universe
    (iteration_counters + flag_registry + agent result contracts). When supplied,
    an identifier OUTSIDE the universe raises ValueError — a typo or unregistered
    flag becomes a loud failure, never a silent False. Within the universe,
    absent-from-row flags still default to False. Flag values are returned raw
    (not bool-coerced) so string-literal comparisons (BA `task_type == "full"`)
    work; boolean semantics are unchanged for bool-valued flags.
    """
    counters = counters or {}

    def resolve(name):
        if name in counters:
            return counters[name]
        if name == "documentation_iteration":
            return doc_iter
        if universe is not None and name not in universe:
            raise ValueError(
                f"unknown identifier {name!r} in condition {condition!r} — "
                "outside the declared flag universe (iteration_counters + "
                "flag_registry + agent contracts); typo or unregistered flag "
                "(TSK-016 strict resolver)")
        return flags.get(name, False)

    return bool(_ConditionParser(_tokenize(condition), resolve).parse())


def condition_identifiers(condition):
    """Identifier vocabulary of a condition (keywords + string literals excluded).

    String literals ("full", "research" in the BA conditions) are stripped before
    extraction — their contents are values, not flag identifiers (TSK-016).
    """
    stripped = re.sub(r"\"[^\"]*\"", " ", condition)
    return {tok for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", stripped)
            if tok not in ("AND", "OR", "NOT")}


# ---------------------------------------------------------------------------
# Agent result contracts + declared flag universe (TSK-016, ADR-006 D7b)
# ---------------------------------------------------------------------------
# Universal result-envelope keys — present in every agent result, never routing
# flags. PAYLOAD_FIELDS are documented non-routing payload fields of specific
# agents (PM task payloads; BA interview/artifact-path payloads; CR diagnostic
# payload) — excluded from reverse routing-coverage exactly like the envelope.
RESULT_ENVELOPE = {"status", "artifacts", "content", "needs_user_input",
                   "questions", "interview_round"}
PAYLOAD_FIELDS = {"tasks", "task_ids", "tasks_closed",            # project-manager
                  "paths", "partial_artifacts",                   # business-analyst
                  "root_cause", "recommendations"}                # code-reviewer (diagnose)

_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_JSON_BLOCK_RE = re.compile(r"```json\n(.*?)```", re.DOTALL)


def agent_contract(root, agent):
    """Result contract of agents/<agent>.md: (json_keys, backtick_ids, bad_blocks).

    json_keys  — top-level keys of every fenced ```json result example (the
                 machine-readable Result Format variants, incl. forced/blocked).
    backtick_ids — backticked bare-identifier tokens anywhere in the file
                 (flags documented in prose/tables, e.g. the CI Transition
                 Mapping table). bad_blocks — json blocks that fail to parse
                 (a contract that is not machine-readable is itself a finding).
    """
    text = read_text(root, f"agents/{agent}.md")
    keys, bad = set(), []
    for i, block in enumerate(_JSON_BLOCK_RE.findall(text), 1):
        try:
            data = json.loads(block)
        except ValueError as exc:
            bad.append(f"agents/{agent}.md json block #{i}: {exc}")
            continue
        if isinstance(data, dict):
            keys |= set(data)
    backticks = {tok for tok in re.findall(r"`([^`\n]+)`", text)
                 if _IDENTIFIER_RE.fullmatch(tok)}
    return keys, backticks, bad


def flag_universe(root, workflow):
    """Declared flag universe for the strict resolver (TSK-016).

    iteration_counters keys + flag_registry (derived / workflow_state /
    informational) + every agent's result-contract identifiers. The forward
    linter guarantees every condition identifier lives inside this universe;
    the strict resolver raises for anything outside it.
    """
    universe = set(workflow.get("iteration_counters", {}))
    registry = workflow.get("flag_registry") or {}
    for category in ("derived", "workflow_state", "informational"):
        universe |= set(registry.get(category) or {})
    for agent in sorted({t["from"] for t in workflow.get("transitions", [])}):
        keys, backticks, _bad = agent_contract(root, agent)
        universe |= keys | backticks
    return universe


# Truth table from implementation-plan.md section 5.2 (rows 1-8).
# Exactly one of the PM outgoing transitions must fire per row.
# CONTEXT-FREE by design (TSK-026, ADR-009): this is the DSL contract table —
# it evaluates ALL PM transitions without context scoping. The set-based
# scoped behavior (entry/doc_review/express_final) lives in check 12
# (check_pm_priority); the apply_priorities PM branch is retained as
# belt-and-suspenders (cross-context both-flags can no longer co-match).
PM_TRUTH_TABLE = [
    # (row, PM result flags, documentation_iteration, expected transition)
    (1, {"backlog_approved": True}, 0, "T01"),
    (2, {"backlog_approved": True, "express_lane": True}, 0, "T01_EXPRESS"),
    (3, {"documentation_needs_revision": True}, 1, "T70_REV"),
    (4, {"documentation_needs_revision": True}, 3, "T_PM_COMPLETE"),
    (5, {"workflow_complete": True}, 2, "T_PM_COMPLETE"),
    (6, {"workflow_complete": True, "express_lane": True}, 0, "T_PM_COMPLETE"),
    (7, {}, 0, "T_PM_FORCE_TERMINATE"),
    (8, {}, 3, "T_PM_COMPLETE"),
]


def check_pm_contract(root):
    errors = []
    workflow = load_workflow(root)
    universe = flag_universe(root, workflow)
    pm_transitions = [t for t in workflow.get("transitions", [])
                      if t["from"] == "project-manager"]
    if not pm_transitions:
        return ["no outgoing transitions found for project-manager"]
    for row, flags, doc_iter, expected in PM_TRUTH_TABLE:
        fired = []
        for t in pm_transitions:
            condition = t.get("condition")
            if not condition:
                errors.append(f"{t['id']}: PM transition has no condition")
                continue
            try:
                if evaluate_condition(condition, flags, doc_iter, universe=universe):
                    fired.append(t["id"])
            except ValueError as exc:
                errors.append(f"{t['id']}: cannot evaluate condition: {exc}")
        if len(fired) != 1:
            errors.append(
                f"truth-table row {row} (flags={flags}, doc_iter={doc_iter}): "
                f"expected exactly 1 transition to fire, got {fired or 'none'}"
            )
        elif fired[0] != expected:
            errors.append(
                f"truth-table row {row} (flags={flags}, doc_iter={doc_iter}): "
                f"fired {fired[0]}, expected {expected}"
            )
    return errors


# ---------------------------------------------------------------------------
# Shared routing simulator (TSK-012, M2/M3 — ADR-004 / ADR-005)
# ---------------------------------------------------------------------------
# Models the orchestrator rules documented in workflow.yaml:
#   context scoping FIRST → terminal > routing → loop > forward at iter<3 →
#   parallel sets never split. Priorities are decisive ONLY on contract-violating
#   multi-match; conforming results must fire exactly one transition (or the
#   documented parallel set T45a/T45b, T12a/b/c subset).

CONTEXT_SCOPES = {
    "code-reviewer": {
        "application": {"T43", "T43_TEST", "T43_PERF", "T45a", "T45b", "T_EXPRESS_TEST"},
        "infrastructure": {"T_DEVOPS_REVIEW_PASS", "T_DEVOPS_REVIEW_FAIL",
                           "T_DEVOPS_REVIEW_FORCE_PASS"},
    },
    "security-auditor": {"phase1": {"T23a"}, "phase2": {"T_SEC_VERIFY", "T_SEC_PASS"}},
    "ui-ux-accessibility-specialist": {
        "phase1": {"T23b"}, "phase2": {"T_UI_VERIFY", "T_UI_PASS"}},
    "data-engineering-architect": {
        "phase1": {"T23c"}, "phase2": {"T_DATA_VERIFY", "T_DATA_PASS"}},
    # TSK-026 (M2, ADR-009): PM set-based scoping by INCOMING transition —
    # mirrors the code-reviewer app/infra partition. T01/T01_EXPRESS are OUT of
    # doc_review/express_final (a stale backlog_approved echo cannot restart the
    # pipeline / re-fire an express round). Terminals are context-independent
    # (YAML type: terminal) and appear in every set — check 18 exempts them from
    # disjointness; non-terminal overlap still fails.
    "project-manager": {
        "entry": {"T01", "T01_EXPRESS", "T_PM_COMPLETE", "T_PM_FORCE_TERMINATE"},
        "doc_review": {"T70_REV", "T_PM_COMPLETE", "T_PM_FORCE_TERMINATE"},
        "express_final": {"T_PM_COMPLETE", "T_PM_FORCE_TERMINATE"},
    },
}

# Shared sweep plan — the agent/context pairs enumerated by check 13
# (check_no_dead_end_sweep) and reused by check 18 (coverage completeness).
# Extracted verbatim from check 13's former local `plan` (TSK-021, ADR-007):
# single source, behavior-identical relocation.
SWEEP_PLAN = [
    ("code-implementer", None),
    ("architecture-planner", None),
    ("code-reviewer", "application"),
    ("code-reviewer", "infrastructure"),
    ("comprehensive-test-engineer", None),
    ("performance-analyst", None),
    ("devops-infrastructure-engineer", None),
    ("tech-docs-writer", None),
    ("project-manager", "entry"),
    ("project-manager", "doc_review"),
    ("project-manager", "express_final"),
    ("security-auditor", "phase1"),
    ("security-auditor", "phase2"),
    ("ui-ux-accessibility-specialist", "phase1"),
    ("ui-ux-accessibility-specialist", "phase2"),
    ("data-engineering-architect", "phase1"),
    ("data-engineering-architect", "phase2"),
]

CR_APPLICATION_PRIORITY = ["T43_TEST", "T43_PERF", "T43"]
CI_PRIORITY = ["T_CODE_TO_SEC", "T_CODE_TO_UI", "T_CODE_TO_DATA",
               "T_CODE_TO_TEST", "T_CODE_TO_PERF", "T34"]
AUDIT_LOOP_PRIORITY = {
    "security-auditor": ("T_SEC_VERIFY", "security_verification_iteration"),
    "ui-ux-accessibility-specialist": ("T_UI_VERIFY", "ui_verification_iteration"),
    "data-engineering-architect": ("T_DATA_VERIFY", "data_verification_iteration"),
}


def derive_parallel_sets(workflow):
    """(cofire_sets, audit_subset) — YAML-derived, no literals (TSK-021, M2; ADR-007).

    cofire_sets: type: parallel_start transitions grouped by 'from', YAML order
                 (full-set co-firing — priority never splits them).
    audit_subset: architecture-planner transitions whose 'to' is a Phase-1 auditor
                 (from-agent of a phase: initial_audit_collect transition) —
                 flag-gated subset co-firing per header KEY RULE 4 / PER-AGENT note.
                 T12a/b/c are type: conditional in the DSL (V1 factual correction),
                 so pure parallel_start grouping cannot reproduce the audit set.
    """
    transitions = workflow.get("transitions", [])
    groups = {}
    for t in transitions:
        if t.get("type") == "parallel_start":
            groups.setdefault(t["from"], []).append(t["id"])
    cofire_sets = [tuple(ids) for ids in groups.values()]
    phase1_auditors = {t["from"] for t in transitions
                       if t.get("phase") == "initial_audit_collect"}
    audit_subset = tuple(t["id"] for t in transitions
                         if t["from"] == "architecture-planner"
                         and t["to"] in phase1_auditors)
    return cofire_sets, audit_subset


def scoped_transitions(workflow, agent, context):
    out = [t for t in workflow.get("transitions", []) if t["from"] == agent]
    scopes = CONTEXT_SCOPES.get(agent) or {}
    allowed = scopes.get(context)
    if allowed is not None:
        out = [t for t in out if t["id"] in allowed]
    return out


def matched_ids(transitions, flags, counters, universe=None):
    fired = []
    for t in transitions:
        condition = t.get("condition")
        if not condition:
            raise ValueError(f"{t['id']}: transition has no condition")
        if evaluate_condition(condition, flags,
                              counters.get("documentation_iteration", 0), counters,
                              universe):
            fired.append(t["id"])
    return fired


def apply_priorities(agent, matched, counters, context):
    """Resolve a contract-violating multi-match per the TRANSITION PRIORITY KEY RULE."""
    if not matched:
        return []
    if agent == "project-manager":
        terminal = [m for m in matched
                    if m in ("T_PM_COMPLETE", "T_PM_FORCE_TERMINATE")]
        if terminal:                      # 2. terminal beats routing
            return terminal
        backlog = [m for m in matched if m in ("T01", "T01_EXPRESS")]
        revision = [m for m in matched if m == "T70_REV"]
        if backlog and revision:          # 1. context scoping (PM phase)
            return revision if context == "doc_review" else backlog
        return matched
    if agent == "code-reviewer":
        for tid in CR_APPLICATION_PRIORITY:
            if tid in matched:
                return [tid]
        forward = [m for m in matched if m in ("T45a", "T45b", "T_EXPRESS_TEST")]
        return forward or matched         # 4. parallel set stays together
    if agent == "code-implementer":
        for tid in CI_PRIORITY:
            if tid in matched:
                return [tid]
        return matched
    if agent == "architecture-planner":
        audits = [m for m in matched if m in ("T12a", "T12b", "T12c")]
        return audits or matched          # audits-first; T12* subset fires together
    if agent in AUDIT_LOOP_PRIORITY:
        loop, counter = AUDIT_LOOP_PRIORITY[agent]
        if loop in matched and counters.get(counter, 0) < 3:
            return [loop]                 # 3. loop beats forward at iter<3
        return matched
    if agent == "comprehensive-test-engineer":
        if "T51_3" in matched and counters.get("test_iteration", 0) < 3:
            return ["T51_3"]
        return matched
    if agent == "performance-analyst":
        if "T52_3" in matched and counters.get("performance_iteration", 0) < 3:
            return ["T52_3"]
        return matched
    return matched


def simulate(workflow, agent, flags, counters, context=None, universe=None):
    """Return (matched, selected) for one simulated agent result."""
    transitions = scoped_transitions(workflow, agent, context)
    matched = matched_ids(transitions, flags, counters, universe)
    return matched, apply_priorities(agent, matched, counters, context)


def base_counters(workflow, **overrides):
    counters = {name: 0 for name in workflow.get("iteration_counters", {})}
    counters.update(overrides)
    return counters


def comment_block_before(text, transition_id):
    """Contiguous '#' comment block immediately preceding `- id: <transition_id>`."""
    lines = text.split("\n")
    marker = f"- id: {transition_id}"
    for i, line in enumerate(lines):
        if line.strip() == marker:
            block = []
            j = i - 1
            while j >= 0 and lines[j].lstrip().startswith("#"):
                block.append(lines[j])
                j -= 1
            return "\n".join(reversed(block))
    return ""


# ---------------------------------------------------------------------------
# Check 9: Phase-2 auditor truth table (M2 catch-all + M3 VERIFY>PASS priority)
# ---------------------------------------------------------------------------

PHASE2_DOMAINS = [
    ("security-auditor", "security_findings_not_resolved", "security_verification_pass",
     "security_verification_iteration", "T_SEC_VERIFY", "T_SEC_PASS"),
    ("ui-ux-accessibility-specialist", "ui_findings_not_resolved", "ui_verification_pass",
     "ui_verification_iteration", "T_UI_VERIFY", "T_UI_PASS"),
    ("data-engineering-architect", "data_findings_not_resolved", "data_verification_pass",
     "data_verification_iteration", "T_DATA_VERIFY", "T_DATA_PASS"),
]


def check_phase2_auditor_contract(root):
    errors = []
    workflow = load_workflow(root)
    universe = flag_universe(root, workflow)
    rows = 0
    for agent, findings_flag, pass_flag, counter, verify_id, pass_id in PHASE2_DOMAINS:
        combos = [(f, p) for f in (False, True) for p in (False, True)]
        combos.append(None)  # explicit flagless result (contract violation)
        for combo in combos:
            for it in range(4):
                flags = {} if combo is None else {findings_flag: combo[0], pass_flag: combo[1]}
                findings = bool(flags.get(findings_flag, False))
                counters = base_counters(workflow, **{counter: it})
                matched, selected = simulate(workflow, agent, flags, counters,
                                             "phase2", universe)
                rows += 1
                expected = verify_id if (findings and it < 3) else pass_id
                if not matched:
                    errors.append(
                        f"{agent} ZERO-MATCH (flags={flags}, {counter}={it}) — "
                        "M2 dead-end regression")
                elif selected != [expected]:
                    errors.append(
                        f"{agent} flags={flags} {counter}={it}: matched={matched}, "
                        f"selected={selected}, expected [{expected}]")
                elif len(matched) == 1 and combo is not None and combo[0] != combo[1]:
                    pass  # conforming XOR result fires exactly one — required
                elif len(matched) > 1 and not (findings and it < 3):
                    errors.append(
                        f"{agent} flags={flags} {counter}={it}: undocumented "
                        f"multi-match {matched}")
                if combo is not None and combo[0] != combo[1] and len(matched) != 1:
                    errors.append(
                        f"{agent} conforming XOR result flags={flags} {counter}={it} "
                        f"must fire exactly one transition, got {matched}")
    print(f"    info: Phase-2 auditor truth table — {rows} rows, "
          f"{len(PHASE2_DOMAINS)} agents × (4 flag combos + flagless) × iter 0..3")
    return errors


# ---------------------------------------------------------------------------
# Check 10: CTE / PA truth table (M3 loop>forward priority, standard + express)
# ---------------------------------------------------------------------------

def check_cte_pa_contract(root):
    errors = []
    workflow = load_workflow(root)
    universe = flag_universe(root, workflow)
    rows = 0
    for express in (False, True):
        for bugs in (False, True):
            for tests_pass in (False, True):
                for it in range(4):
                    flags = {"bugs_found": bugs, "tests_pass": tests_pass,
                             "express_lane": express}
                    counters = base_counters(workflow, test_iteration=it)
                    matched, selected = simulate(
                        workflow, "comprehensive-test-engineer", flags, counters,
                        universe=universe)
                    rows += 1
                    if bugs and it < 3:
                        expected = ["T51_3"]
                    else:
                        expected = ["T_EXPRESS_DONE" if express else "T51_6"]
                    if not matched:
                        errors.append(f"CTE ZERO-MATCH flags={flags} test_iteration={it}")
                    elif selected != expected:
                        errors.append(
                            f"CTE flags={flags} test_iteration={it}: matched={matched}, "
                            f"selected={selected}, expected {expected}")
                    if bugs != tests_pass and len(matched) != 1:
                        errors.append(
                            f"CTE conforming XOR flags={flags} test_iteration={it} "
                            f"must fire exactly one, got {matched}")
    for bottlenecks in (False, True):
        for perf_pass in (False, True):
            for it in range(4):
                flags = {"bottlenecks_found": bottlenecks, "performance_pass": perf_pass}
                counters = base_counters(workflow, performance_iteration=it)
                matched, selected = simulate(workflow, "performance-analyst", flags,
                                             counters, universe=universe)
                rows += 1
                expected = ["T52_3"] if (bottlenecks and it < 3) else ["T52_6"]
                if not matched:
                    errors.append(f"PA ZERO-MATCH flags={flags} performance_iteration={it}")
                elif selected != expected:
                    errors.append(
                        f"PA flags={flags} performance_iteration={it}: matched={matched}, "
                        f"selected={selected}, expected {expected}")
                if bottlenecks != perf_pass and len(matched) != 1:
                    errors.append(
                        f"PA conforming XOR flags={flags} performance_iteration={it} "
                        f"must fire exactly one, got {matched}")
    print(f"    info: CTE/PA truth table — {rows} rows "
          "(CTE standard+express × 4 flag combos × iter 0..3; PA × 4 × iter 0..3)")
    return errors


# ---------------------------------------------------------------------------
# Check 11: architecture-planner routing + CATCH-ALL coverage (M2, ADR-004)
# ---------------------------------------------------------------------------

def ap_catch_all(audits_pending, deployment_only):
    """Documented orchestrator CATCH-ALL rule for a flagless/blocked×2 AP result."""
    if audits_pending:
        return ("hold", None)             # collect remaining T23a/b/c, then aggregate
    if deployment_only:
        return ("force", "T_AGG_TO_DEVOPS")
    return ("force", "T13")


def pm_catch_all(counters):
    """Documented PM no-match CATCH-ALL (TSK-026, M2 — ADR-009).

    A PM result producing ZERO matches in its context set is a contract
    violation → force T_PM_FORCE_TERMINATE, log, preserve content, never
    restart (workflow.yaml BLOCKED-RESULT PROTOCOL CATCH-ALL enumeration).
    No-match implies documentation_iteration < 3: at iter>=3 T_PM_COMPLETE's
    forced-pass clause matches in EVERY PM context set (defensive branch).
    """
    if counters.get("documentation_iteration", 0) >= 3:
        return ["T_PM_COMPLETE"]
    return ["T_PM_FORCE_TERMINATE"]


def check_ap_routing(root):
    errors = []
    workflow = load_workflow(root)
    universe = flag_universe(root, workflow)
    text = read_text(root, "workflow.yaml")
    sec, ui, data = "security_requirements_exist", "ui_needed", "data_design_needed"
    none_needed = "no_specialized_audits_needed"
    # (label, AP result flags, derived all_audits_complete, audits_pending,
    #  deployment_only authority, expected DSL selection or catch-all tuple)
    cases = [
        ("no audits needed", {none_needed: True}, True, False, False, ["T13"]),
        ("security requested, pending", {sec: True}, False, True, False, ["T12a"]),
        ("all audits requested, pending", {sec: True, ui: True, data: True},
         False, True, False, ["T12a", "T12b", "T12c"]),
        ("all audits returned", {sec: True, ui: True, data: True},
         True, False, False, ["T13"]),
        ("deployment_only aggregated", {"deployment_only": True},
         True, False, True, ["T_AGG_TO_DEVOPS"]),
        ("VIOLATION none_needed + security pending", {none_needed: True, sec: True},
         False, True, False, ["T12a"]),
        ("VIOLATION none_needed + all audits pending",
         {none_needed: True, sec: True, ui: True, data: True},
         False, True, False, ["T12a", "T12b", "T12c"]),
        ("M2 deployment_only without all_audits_complete", {"deployment_only": True},
         False, True, True, ("hold", None)),
        ("M2 deployment_only, none requested, not aggregated", {"deployment_only": True},
         False, False, True, ("force", "T_AGG_TO_DEVOPS")),
        ("M2 flagless, audits pending", {}, False, True, False, ("hold", None)),
        ("M2 flagless, no derived completeness", {}, False, False, False, ("force", "T13")),
        # Derived all_audits_complete=true is MERGED into evaluation, so a flagless AP
        # echo still routes via the DSL (T13) — no catch-all needed on this path.
        ("flagless echo, audits aggregated (derived)", {}, True, False, False, ["T13"]),
        # deployment_only authority comes from the data agent's ORIGINAL Phase-1 result
        # (workflow state) and is merged even when the AP echo omits it (T13 note).
        ("flagless echo, deployment_only authority merged", {"deployment_only": True},
         True, False, True, ["T_AGG_TO_DEVOPS"]),
    ]
    for label, flags, all_complete, pending, dep_only, expected in cases:
        merged = dict(flags, all_audits_complete=all_complete)
        counters = base_counters(workflow)
        matched, selected = simulate(workflow, "architecture-planner", merged,
                                     counters, universe=universe)
        if isinstance(expected, list):
            if not matched:
                errors.append(f"AP ZERO-MATCH [{label}] flags={merged}")
            elif selected != expected:
                errors.append(
                    f"AP [{label}]: matched={matched}, selected={selected}, "
                    f"expected {expected}")
            elif len(matched) > 1 and not (
                    set(matched) <= {"T12a", "T12b", "T12c", "T13"}):
                errors.append(f"AP [{label}]: undocumented multi-match {matched}")
        else:
            if matched:
                errors.append(
                    f"AP [{label}]: expected a ZERO-MATCH catch-all case, "
                    f"but DSL fired {matched}")
            route = ap_catch_all(pending, dep_only)
            if route != expected:
                errors.append(
                    f"AP catch-all [{label}]: computed {route}, expected {expected}")
    # The CATCH-ALL enumeration must explicitly cover AP and the Phase-2 auditors.
    for needle in (
        "architecture-planner (flagless / blocked×2 / MAX_TURNS",
        "audits requested and NOT all returned",
        "force T_AGG_TO_DEVOPS",
        "otherwise → force T13",
        "Phase-2 auditors (security/ui-ux/data, incoming T_CODE_TO_SEC/UI/DATA)",
        "T_SEC_PASS / T_UI_PASS / T_DATA_PASS",
        "CATCH-ALL NOTE (M2, ADR-004)",
    ):
        if needle not in text:
            errors.append(f"workflow.yaml CATCH-ALL coverage missing: {needle!r}")
    print(f"    info: AP routing truth table — {len(cases)} rows "
          "(9 DSL-routed incl. 2 priority violations, 4 catch-all)")
    return errors


# ---------------------------------------------------------------------------
# Check 12: PM context scoping + priority (M3/M2 — TSK-026, ADR-009)
# ---------------------------------------------------------------------------

def check_pm_priority(root):
    """Set-based PM scoping (entry/doc_review/express_final) + priority winners.

    TSK-026 (M2, ADR-009): the original 8 priority rows are behavior-unchanged;
    new rows enforce the workflow.yaml:396 guarantee — a stale backlog-only echo
    in doc_review/express_final produces ZERO DSL matches (T01/T01_EXPRESS are
    OUT of those sets) and lands in the documented catch-all (pm_catch_all →
    force T_PM_FORCE_TERMINATE). Catch-all rows use the AP pattern (check 11):
    expected DSL zero-match + helper outcome. Text needles protect the YAML
    catch-all documentation surface.
    """
    errors = []
    workflow = load_workflow(root)
    universe = flag_universe(root, workflow)
    text = read_text(root, "workflow.yaml")
    # (label, flags, doc_iter, context, expected winner)
    cases = [
        ("entry: backlog + doc_revision", {"backlog_approved": True,
                                          "documentation_needs_revision": True},
         1, "entry", ["T01"]),
        ("doc-review: backlog + doc_revision", {"backlog_approved": True,
                                                "documentation_needs_revision": True},
         1, "doc_review", ["T70_REV"]),
        ("entry express: backlog + doc_revision",
         {"backlog_approved": True, "express_lane": True,
          "documentation_needs_revision": True}, 0, "entry", ["T01_EXPRESS"]),
        ("terminal beats routing", {"backlog_approved": True,
                                    "documentation_needs_revision": True,
                                    "workflow_complete": True},
         0, "entry", ["T_PM_COMPLETE"]),
        ("terminal beats doc loop", {"documentation_needs_revision": True,
                                     "workflow_complete": True},
         1, "doc_review", ["T_PM_COMPLETE"]),
        ("doc-review: revision only", {"documentation_needs_revision": True},
         1, "doc_review", ["T70_REV"]),
        ("entry: backlog only", {"backlog_approved": True}, 0, "entry", ["T01"]),
        ("flagless force-terminate", {}, 0, "entry", ["T_PM_FORCE_TERMINATE"]),
        # TSK-026 (ADR-009): express_final terminal-only set — DSL-routed rows.
        ("express-final: workflow_complete", {"workflow_complete": True},
         0, "express_final", ["T_PM_COMPLETE"]),
        ("express-final: flagless", {}, 0, "express_final", ["T_PM_FORCE_TERMINATE"]),
        ("express-final: express doc-revision violation (DSL express clause)",
         {"documentation_needs_revision": True, "express_lane": True},
         1, "express_final", ["T_PM_FORCE_TERMINATE"]),
        ("doc-review: backlog-only echo at iter>=3 (forced pass, no catch-all)",
         {"backlog_approved": True}, 3, "doc_review", ["T_PM_COMPLETE"]),
    ]
    # TSK-026 (M2, ADR-009) catch-all rows: expected ZERO DSL matches in the
    # context set + the documented pm_catch_all outcome (AP pattern, check 11).
    # (label, flags, doc_iter, context)
    catch_all_cases = [
        ("M2 doc-review: stale backlog-only echo", {"backlog_approved": True},
         0, "doc_review"),
        ("M2 doc-review: stale backlog-only echo, express state",
         {"backlog_approved": True, "express_lane": True}, 0, "doc_review"),
        ("M2 express-final: stale backlog-only echo", {"backlog_approved": True},
         0, "express_final"),
        ("ADR-009 #3 entry: revision-only (out of context)",
         {"documentation_needs_revision": True}, 0, "entry"),
        ("ADR-009 #4 express-final: revision-only, express_lane absent",
         {"documentation_needs_revision": True}, 0, "express_final"),
    ]
    for label, flags, doc_iter, context, expected in cases:
        counters = base_counters(workflow, documentation_iteration=doc_iter)
        matched, selected = simulate(workflow, "project-manager", flags, counters,
                                     context, universe)
        if not matched:
            errors.append(f"PM ZERO-MATCH [{label}] flags={flags} iter={doc_iter}")
        elif selected != expected:
            errors.append(
                f"PM [{label}] context={context}: matched={matched}, "
                f"selected={selected}, expected {expected}")
    for label, flags, doc_iter, context in catch_all_cases:
        counters = base_counters(workflow, documentation_iteration=doc_iter)
        matched, selected = simulate(workflow, "project-manager", flags, counters,
                                     context, universe)
        if matched:
            errors.append(
                f"PM [{label}] context={context}: expected a ZERO-MATCH catch-all "
                f"case (T01/T01_EXPRESS OUT of the set), but DSL fired {matched}")
        for tid in ("T01", "T01_EXPRESS"):
            if tid in matched or tid in selected:
                errors.append(
                    f"PM GUARANTEE VIOLATION [{label}]: {tid} fired on a stale "
                    "backlog_approved echo — must not restart the pipeline (M2)")
        outcome = pm_catch_all(counters)
        if outcome != ["T_PM_FORCE_TERMINATE"]:
            errors.append(
                f"PM catch-all [{label}]: computed {outcome}, "
                "expected ['T_PM_FORCE_TERMINATE']")
    # Documentation surface guard (ADR-009): the catch-all + guarantee text must
    # survive in workflow.yaml (mutation probe: removing the needles fails here).
    for needle in ("stale backlog-only echo",
                   "force T_PM_FORCE_TERMINATE",
                   "express_final",
                   "A stale backlog_approved echo must not restart the pipeline."):
        if needle not in text:
            errors.append(
                f"workflow.yaml PM scoping/catch-all documentation missing: {needle!r}")
    print(f"    info: PM context scoping + priority truth table — {len(cases)} DSL rows "
          f"+ {len(catch_all_cases)} catch-all rows "
          "(entry/doc_review/express_final sets; M2 stale-echo guarantee guard)")
    return errors


# ---------------------------------------------------------------------------
# Check 13: no-dead-end sweep — every agent/context, exhaustive flag combos
# ---------------------------------------------------------------------------

def check_no_dead_end_sweep(root):
    """Criterion 2: ZERO zero-match combinations for every agent/context.

    Enumerates each agent's routing-flag vocabulary (from its own scoped
    conditions) over all True/False combos × counter boundary values (0, 3),
    merges DERIVED flags (no_fix_flags_present, all_audits_complete) and applies
    the documented fallbacks (CR flagless→code_review_pass, Phase-1/AP catch-all).
    business-analyst is excluded from this boolean sweep: task_type is a STRING
    enum, not a bool flag — its dedicated truth table (full / research / missing
    → P2 fallback) lives in check_ba_contract (TSK-016). The P2 fallback note is
    still asserted here by text presence.
    """
    errors = []
    workflow = load_workflow(root)
    universe = flag_universe(root, workflow)
    text = read_text(root, "workflow.yaml")
    counters_all = set(workflow.get("iteration_counters", {}))
    derived = {"no_fix_flags_present", "all_audits_complete"}
    state = {"express_lane"}
    fix_flags = ["security_fixes_complete", "ui_fixes_complete", "data_fixes_complete",
                 "test_fixes_complete", "perf_fixes_complete"]

    # Derived co-fire sets (TSK-021, ADR-007): the code-reviewer parallel_start
    # group(s) replace the former hardcoded {"T45a","T45b"} split-guard literal.
    # Computed once; passed into _sweep_row. The AP audit subset is NOT split-guarded
    # (flag-gated subset semantics — a partial match is legitimate, V2/D2).
    cofire_sets, _audit_subset = derive_parallel_sets(workflow)
    cr_ids = {t["id"] for t in workflow.get("transitions", [])
              if t["from"] == "code-reviewer"}
    cr_cofire = [frozenset(s) for s in cofire_sets if set(s) <= cr_ids]
    total = 0
    for agent, context in SWEEP_PLAN:
        transitions = scoped_transitions(workflow, agent, context)
        if not transitions:
            errors.append(f"{agent}/{context}: no scoped transitions")
            continue
        vocab = set()
        counter_names = set()
        for t in transitions:
            ids = condition_identifiers(t["condition"])
            vocab |= ids - counters_all - derived
            counter_names |= ids & counters_all
        vocab = sorted(vocab - {"express_lane"})
        flags_universe = vocab + (["express_lane"] if "express_lane" in
                                  {i for t in transitions
                                   for i in condition_identifiers(t["condition"])} else [])
        rows = 0
        for bits in range(1 << len(flags_universe)):
            flags = {name: bool(bits >> i & 1) for i, name in enumerate(flags_universe)}
            if agent == "code-implementer":
                flags["no_fix_flags_present"] = not any(flags.get(f) for f in fix_flags)
            if agent == "architecture-planner":
                # derived audit state: enumerate both completeness values
                for all_complete in (False, True):
                    rows += _sweep_ap(errors, workflow, flags, all_complete,
                                      counter_names, universe)
                continue
            for cvals in range(1 << len(counter_names)):
                counters = base_counters(workflow)
                for i, name in enumerate(sorted(counter_names)):
                    counters[name] = 3 if (cvals >> i & 1) else 0
                rows += _sweep_row(errors, workflow, agent, context, flags,
                                   counters, universe, cr_cofire)
        total += rows
    # business-analyst: documented P2 fallback (DSL rows land in TSK-016)
    for needle in ("FALLBACK: if a final BA result omits task_type",
                   "infer it from the invoking command"):
        if needle not in text:
            errors.append(f"BA P2 fallback documentation missing: {needle!r}")
    print(f"    info: no-dead-end sweep — {total} simulated results across "
          f"{len(SWEEP_PLAN)} agent/context pairs, 0 zero-match after documented fallbacks")
    return errors


def _sweep_row(errors, workflow, agent, context, flags, counters, universe=None,
               cr_cofire=()):
    row = dict(flags)
    matched, selected = simulate(workflow, agent, row, counters, context, universe)
    if agent == "code-reviewer" and context == "application":
        # KEY RULE 4: parallel_start sets fire TOGETHER — priority never splits
        # them. The co-fire sets are YAML-derived (derive_parallel_sets, TSK-021);
        # on current YAML cr_cofire == [frozenset({"T45a","T45b"})]. The express
        # variant T_EXPRESS_TEST is disjoint from them (NOT express_lane vs
        # express_lane). A weakened T45a/T45b condition that still leaves its twin
        # firing breaks the pair — caught here (TSK-016).
        for pset in cr_cofire:
            pair = pset & set(matched)
            if pair and pair != pset:
                errors.append(
                    f"PARALLEL-SET SPLIT code-reviewer/application flags={row}: "
                    f"{'/'.join(sorted(pset))} must fire together, matched={matched}")
            if "T_EXPRESS_TEST" in matched and pair:
                errors.append(
                    f"EXPRESS/STANDARD OVERLAP code-reviewer/application flags={row}: "
                    f"T_EXPRESS_TEST fired alongside {sorted(pair)}, matched={matched}")
    if not matched:
        # Documented no-match exits (workflow.yaml CATCH-ALL / fallback notes).
        if agent == "code-reviewer" and context == "application" and not any(
                v for k, v in row.items() if k != "express_lane"):
            row["code_review_pass"] = True   # flagless → code_review_pass fallback
            matched, selected = simulate(workflow, agent, row, counters,
                                         context, universe)
        elif agent in ("security-auditor", "ui-ux-accessibility-specialist",
                       "data-engineering-architect") and context == "phase1":
            selected = ["T23a" if agent == "security-auditor" else
                        "T23b" if agent == "ui-ux-accessibility-specialist" else "T23c"]
        elif agent == "architecture-planner":
            selected = ["T13"]
        elif agent == "project-manager":
            # PM no-match CATCH-ALL (TSK-026, ADR-009 — workflow.yaml CATCH-ALL
            # enumeration): stale backlog-only echo in doc_review/express_final,
            # out-of-context revision-only at entry → force T_PM_FORCE_TERMINATE.
            selected = pm_catch_all(counters)
    if not selected:
        errors.append(
            f"ZERO-MATCH {agent}/{context} flags={row} "
            f"counters={ {k: v for k, v in counters.items() if v} }")
    return 1


def _sweep_ap(errors, workflow, flags, all_complete, counter_names, universe=None):
    merged = dict(flags, all_audits_complete=all_complete)
    counters = base_counters(workflow)
    matched, selected = simulate(workflow, "architecture-planner", merged, counters,
                                 universe=universe)
    if not matched:
        pending = any(merged.get(f) for f in
                      ("security_requirements_exist", "ui_needed", "data_design_needed")) \
            and not all_complete
        selected = [ap_catch_all(pending, bool(merged.get("deployment_only")))[1] or "hold"]
    if not selected:
        errors.append(f"ZERO-MATCH architecture-planner flags={merged}")
    return 1


# ---------------------------------------------------------------------------
# Check 14: priority notes + flag_registry integrity (ADR-005 / ADR-006 guards)
# ---------------------------------------------------------------------------

PRIORITY_PAIRS = [
    ("T_SEC_VERIFY", "T_SEC_PASS", "T_SEC_VERIFY > T_SEC_PASS"),
    ("T_UI_VERIFY", "T_UI_PASS", "T_UI_VERIFY > T_UI_PASS"),
    ("T_DATA_VERIFY", "T_DATA_PASS", "T_DATA_VERIFY > T_DATA_PASS"),
    ("T51_3", "T51_6", "T51_3 > T51_6"),
    ("T51_3", "T_EXPRESS_DONE", "T51_3 > T_EXPRESS_DONE"),
    ("T52_3", "T52_6", "T52_3 > T52_6"),
    ("T12a", "T13", "T12a/b/c > T13"),
    ("T12b", "T13", "T12a/b/c > T13"),
    ("T12c", "T13", "T12a/b/c > T13"),
    ("T01", "T70_REV", "T01/T01_EXPRESS > T70_REV"),
    ("T01", "T70_REV", "T70_REV > T01/T01_EXPRESS"),
    ("T01_EXPRESS", "T70_REV", "T01/T01_EXPRESS > T70_REV"),
    ("T01_EXPRESS", "T70_REV", "T70_REV > T01/T01_EXPRESS"),
    ("T70_REV", "T01", "T70_REV > T01/T01_EXPRESS"),
    ("T70_REV", "T01", "T01/T01_EXPRESS > T70_REV"),
]


def check_priority_notes_and_registry(root):
    errors = []
    workflow = load_workflow(root)
    text = read_text(root, "workflow.yaml")
    header = text.split("\nagents:", 1)[0]

    # Unified priority rule + flat verbatim header mirror must survive (mutation guard).
    for needle in ("TRANSITION PRIORITY (M3, ADR-005",
                   "CONTEXT SCOPING FIRST",
                   "TERMINAL beats routing",
                   "LOOP beats FORWARD at iter<3",
                   "parallel_start sets fire TOGETHER",
                   "PM T01/T01_EXPRESS vs T70_REV — CONTEXT-DEPENDENT",
                   "CATCH-ALL COVERAGE (M2, ADR-004)",
                   "CONDITION EVALUATION MAP (exact mirror of transitions[].condition"):
        if needle not in header:
            errors.append(f"header KEY RULE / map marker missing: {needle!r}")

    # Every decisive winner is documented next to BOTH affected transitions.
    for winner, loser, marker in PRIORITY_PAIRS:
        for tid in (winner, loser):
            block = comment_block_before(text, tid)
            if marker not in block:
                errors.append(
                    f"priority note {marker!r} missing from the comment block "
                    f"above {tid} (M3 documentation regression)")
        if marker not in header and "T01/T01_EXPRESS" not in marker:
            errors.append(f"priority winner {marker!r} missing from header KEY RULES")

    # flag_registry (ADR-006): machine-readable vocabulary, placed after the header.
    registry = workflow.get("flag_registry")
    if not isinstance(registry, dict):
        errors.append("workflow.yaml has no flag_registry section (ADR-006)")
        return errors
    if text.index("flag_registry:") < text.index("\nagents:"):
        errors.append("flag_registry must live AFTER the header region "
                      "(smoke '\\nagents:' split)")
    for category in ("derived", "workflow_state", "informational"):
        if not isinstance(registry.get(category), dict) or not registry[category]:
            errors.append(f"flag_registry.{category} missing or empty")
    conditions = [t["condition"] for t in workflow.get("transitions", [])]
    used = set()
    for condition in conditions:
        used |= condition_identifiers(condition)
    for name, entry in (registry.get("derived") or {}).items():
        if name not in used:
            errors.append(f"flag_registry.derived.{name} is not consumed by any condition")
        for field in ("computed_from", "rule"):
            if not str((entry or {}).get(field) or "").strip():
                errors.append(f"flag_registry.derived.{name} has no {field}")
    for name in ("no_fix_flags_present", "all_audits_complete"):
        if name not in (registry.get("derived") or {}):
            errors.append(f"flag_registry.derived missing {name}")
    express = (registry.get("workflow_state") or {}).get("express_lane") or {}
    if express.get("emitted_by") != "project-manager" or express.get("persists") is not True:
        errors.append("flag_registry.workflow_state.express_lane must record "
                      "emitted_by=project-manager and persists=true")
    merged_into = express.get("merged_into_evaluation_of") or []
    for agent in ("code-reviewer", "comprehensive-test-engineer"):
        if agent not in merged_into:
            errors.append(f"express_lane merge semantics missing {agent}")
    informational = registry.get("informational") or {}
    for name in ("verification_pass_only", "forced", "blocked", "research_complete",
                 "source", "deployment_complete", "diagnostic_complete"):
        if name not in informational:
            errors.append(f"flag_registry.informational missing {name}")
        if name in used:
            errors.append(f"informational flag {name} is consumed by a transition "
                          "condition — it must stay non-routing")
    for needle in ("`deployment_complete` (devops-infrastructure-engineer)",
                   "`diagnostic_complete` (code-reviewer)",
                   "Machine-readable registry: `flag_registry`"):
        if needle not in header:
            errors.append(f"INFORMATIONAL FLAGS header block missing: {needle!r}")
    print(f"    info: priority notes verified for {len(PRIORITY_PAIRS)} winner/loser "
          f"pairs; flag_registry {len(registry.get('derived', {}))} derived / "
          f"{len(registry.get('workflow_state', {}))} state / "
          f"{len(informational)} informational flags")
    return errors


# ---------------------------------------------------------------------------
# Check 15: flag-contract linter — forward + reverse coverage (TSK-016, L2, D7b)
# ---------------------------------------------------------------------------

def check_flag_contract(root):
    """FORWARD: every condition identifier must be a counter name, a registry
    derived/workflow_state flag, or present in the SOURCE agent's result contract
    (agents/<from>.md: fenced ```json top-level keys + backticked identifier tokens).
    REVERSE: every emitted routing flag (agent json keys minus the universal result
    envelope and documented payload fields) must be consumed by >=1 transition
    condition OR registered in flag_registry.informational (catches L5-class orphans).
    """
    errors = []
    workflow = load_workflow(root)
    text = read_text(root, "workflow.yaml")
    counters = set(workflow.get("iteration_counters", {}))
    registry = workflow.get("flag_registry") or {}
    derived = set(registry.get("derived") or {})
    state = set(registry.get("workflow_state") or {})
    informational = set(registry.get("informational") or {})
    transitions = workflow.get("transitions", [])

    line_of = {}
    for n, line in enumerate(text.split("\n"), 1):
        match = re.match(r"- id: (T\w+)\s*$", line)
        if match:
            line_of[match.group(1)] = n

    contracts = {}
    for agent in sorted({t["from"] for t in transitions}):
        keys, backticks, bad = agent_contract(root, agent)
        errors.extend(bad)
        contracts[agent] = (keys, backticks)

    # FORWARD — condition identifiers vs the source agent's declared vocabulary.
    consumed = set()
    for t in transitions:
        ids = condition_identifiers(t["condition"])
        consumed |= ids
        keys, backticks = contracts.get(t["from"], (set(), set()))
        allowed = counters | derived | state | keys | backticks
        for name in sorted(ids - allowed):
            errors.append(
                f"workflow.yaml:{line_of.get(t['id'], '?')}: {t['id']} condition "
                f"identifier {name!r} is not an iteration_counter, a flag_registry "
                f"derived/workflow_state flag, nor part of agents/{t['from']}.md's "
                "result contract (forward flag-contract orphan)")

    # REVERSE — emitted routing flags vs consuming conditions / informational registry.
    emitted_total = 0
    for agent, (keys, _backticks) in sorted(contracts.items()):
        emitted = keys - RESULT_ENVELOPE - PAYLOAD_FIELDS
        emitted_total += len(emitted)
        for name in sorted(emitted - consumed - informational):
            errors.append(
                f"agents/{agent}.md: emitted result key {name!r} is consumed by no "
                "transition condition and not registered in flag_registry.informational "
                "(reverse-coverage orphan — L5 class)")
    print(f"    info: flag-contract linter — {len(transitions)} conditions forward-checked "
          f"({len(consumed)} identifiers); {emitted_total} emitted routing flags "
          f"reverse-checked across {len(contracts)} agents")
    return errors


# ---------------------------------------------------------------------------
# Check 16: header mirror exact-text sync, BOTH directions (TSK-016, L2, D7c)
# ---------------------------------------------------------------------------

MIRROR_LINE_RE = re.compile(r"^# (T\w+) \| (\S+) → (\S+) \| (.*)$", re.M)


def check_header_mirror_sync(root):
    """The flat header CONDITION EVALUATION MAP must mirror transitions[] exactly:
    same ID set, same from/to, whitespace-normalized VERBATIM condition text —
    compared in both directions. Any YAML condition drift without a header update
    (or a stale/extra mirror line) FAILs here (the audit's uncaught mutation)."""
    errors = []
    text = read_text(root, "workflow.yaml")
    workflow = yaml.safe_load(text)
    if "\nagents:" not in text:
        return ["cannot locate header region (no '\\nagents:' boundary in workflow.yaml)"]
    header = text.split("\nagents:", 1)[0]
    mirror = {}
    for match in MIRROR_LINE_RE.finditer(header):
        tid, src, dst, cond = match.groups()
        if tid in mirror:
            errors.append(f"header mirror: duplicate line for {tid}")
        mirror[tid] = (src, dst, " ".join(cond.split()))
    yaml_map = {t["id"]: (t["from"], t["to"], " ".join(t["condition"].split()))
                for t in workflow.get("transitions", [])}
    for tid in sorted(set(yaml_map) - set(mirror)):
        errors.append(f"{tid}: YAML transition missing from header mirror "
                      "(CONDITION EVALUATION MAP)")
    for tid in sorted(set(mirror) - set(yaml_map)):
        errors.append(f"{tid}: header mirror line has no matching YAML transition")
    for tid in sorted(set(mirror) & set(yaml_map)):
        m_src, m_dst, m_cond = mirror[tid]
        y_src, y_dst, y_cond = yaml_map[tid]
        if m_src != y_src:
            errors.append(f"{tid}: mirror 'from' {m_src!r} != YAML {y_src!r}")
        if m_dst != y_dst:
            errors.append(f"{tid}: mirror 'to' {m_dst!r} != YAML {y_dst!r}")
        if m_cond != y_cond:
            errors.append(f"{tid}: header mirror condition-text drift — "
                          f"mirror: {m_cond!r} / YAML: {y_cond!r}")
    print(f"    info: header mirror sync — {len(mirror)} mirror lines vs "
          f"{len(yaml_map)} YAML transitions compared both directions "
          "(id + from + to + normalized condition text)")
    return errors


# ---------------------------------------------------------------------------
# Check 17: BA truth table + string-literal parser sanity (TSK-016, L2, D7d)
# ---------------------------------------------------------------------------

def check_ba_contract(root):
    """BA routes solely on the task_type STRING enum (TSK-013 unified to '=='):
    "full" → T_BA_EXIT only; "research" → T_BA_RESEARCH only; absent → zero DSL
    matches + the documented protocol-P2 fallback. Also guards the parser's
    NOT/AND/OR priorities (differential sanity) and the strict resolver."""
    errors = []
    workflow = load_workflow(root)
    universe = flag_universe(root, workflow)
    text = read_text(root, "workflow.yaml")
    ba_transitions = [t for t in workflow.get("transitions", [])
                      if t["from"] == "business-analyst"]
    if not ba_transitions:
        return ["no outgoing transitions found for business-analyst"]
    counters = base_counters(workflow)
    for flags, expected in (({"task_type": "full"}, ["T_BA_EXIT"]),
                            ({"task_type": "research"}, ["T_BA_RESEARCH"])):
        matched, selected = simulate(workflow, "business-analyst", flags, counters,
                                     universe=universe)
        if matched != expected or selected != expected:
            errors.append(f"BA flags={flags}: matched={matched}, selected={selected}, "
                          f"expected {expected}")
    # Missing task_type: no DSL row may fire; the P2 fallback must stay documented.
    matched, _selected = simulate(workflow, "business-analyst", {}, counters,
                                  universe=universe)
    if matched:
        errors.append(f"BA missing task_type must fire no DSL transition "
                      f"(P2 fallback handles it), got {matched}")
    for needle in ("FALLBACK: if a final BA result omits task_type",
                   "infer it from the invoking command"):
        if needle not in text:
            errors.append(f"BA P2 fallback documentation missing: {needle!r}")

    # Differential sanity: NOT > AND > OR priorities, parentheses, comparisons and
    # string literals must keep their documented semantics (synthetic identifiers,
    # lenient resolver — the strict universe is exercised by the real checks above).
    sanity = [
        ("a OR b AND c", {"a": False, "b": True, "c": False}, False),
        ("a OR b AND c", {"a": True, "b": False, "c": False}, True),
        ("NOT a AND b", {"a": True, "b": True}, False),
        ("NOT a AND b", {"a": False, "b": True}, True),
        ("NOT (a AND b)", {"a": True, "b": False}, True),
        ("a AND b OR c", {"a": True, "b": False, "c": True}, True),
        ("a AND b OR c", {"a": False, "b": False, "c": False}, False),
        ('task_type == "full"', {"task_type": "full"}, True),
        ('task_type == "full"', {"task_type": "research"}, False),
        ('task_type != "full"', {"task_type": "research"}, True),
    ]
    for condition, flags, expected in sanity:
        got = evaluate_condition(condition, flags)
        if got is not expected:
            errors.append(f"parser sanity {condition!r} flags={flags}: "
                          f"got {got}, expected {expected}")
    if evaluate_condition("n >= 3", {}, counters={"n": 3}) is not True:
        errors.append("parser sanity: counter comparison n >= 3 broken")
    if evaluate_condition("n < 3", {}, counters={"n": 3}) is not False:
        errors.append("parser sanity: counter comparison n < 3 broken")
    # Single '=' is NOT part of the DSL (TSK-013 unified everything to '==').
    try:
        evaluate_condition('task_type = "full"', {"task_type": "full"})
        errors.append("single '=' unexpectedly accepted — DSL requires '==' (L1)")
    except ValueError:
        pass
    # Strict resolver: an identifier outside the declared universe must RAISE.
    try:
        evaluate_condition("bogus_unknown_flag", {}, universe={"tests_pass"})
        errors.append("strict resolver did not raise for an unknown identifier")
    except ValueError:
        pass
    print("    info: BA truth table — 3 rows (full / research / missing→P2 fallback); "
          f"{len(sanity)} parser-sanity expressions + single-'=' rejection + "
          "strict-resolver raise verified")
    return errors


# ---------------------------------------------------------------------------
# Check 18: routing-model coverage completeness (TSK-021, M2, ADR-007)
# ---------------------------------------------------------------------------

def check_routing_model_coverage(root):
    """Every transitions[] ID must be evaluated by at least one smoke truth table.

    Closes the M2 blind spot: a NEW overlapping transition (e.g. T43_NEW) that
    escapes the hardcoded CONTEXT_SCOPES literals previously passed 17/17 because
    no table evaluated it. Three runtime-derived invariants (no second hardcoded
    list — reuses SWEEP_PLAN + scoped_transitions + the BA from-enumeration):
      1. Coverage: all IDs ∈ union of scoped_transitions over SWEEP_PLAN ∪ BA.
      2. Partition: each scoped agent's CONTEXT_SCOPES union == its full YAML ID
         set (catches escaped NEW IDs AND stale literal IDs); contexts disjoint
         on NON-TERMINAL IDs. TSK-026 (ADR-009) refinement: IDs whose YAML
         type == "terminal" are exempt from disjointness (derived lookup, no
         literals) — PM terminals are context-independent and legitimately
         appear in every PM set. Union/stale/escaped checks UNCHANGED; any
         non-terminal overlap still fails. Every non-None SWEEP_PLAN context
         must be partition-checked (a scoped agent missing from CONTEXT_SCOPES
         is a coverage gap, not a silent pass).
      3. Agent completeness: SWEEP_PLAN agents ∪ {BA} == all transitions[] from-agents.
    Derived parallel-set members must also be covered. Root-parameterized (ADR-003).
    """
    errors = []
    workflow = load_workflow(root)
    transitions = workflow.get("transitions", [])
    all_ids = {t["id"] for t in transitions}
    covered = set()
    for agent, context in SWEEP_PLAN:
        covered |= {t["id"] for t in scoped_transitions(workflow, agent, context)}
    covered |= {t["id"] for t in transitions if t["from"] == "business-analyst"}
    for tid in sorted(all_ids - covered):
        errors.append(f"{tid}: transition evaluated by NO smoke truth table "
                      "(routing-model coverage gap — M2 class)")
    # ADR-009: terminal-type IDs are context-independent — exempt from the
    # disjointness check ONLY (derived from the YAML type field, no literals).
    terminal_ids = {t["id"] for t in transitions if t.get("type") == "terminal"}
    for agent, context in SWEEP_PLAN:
        if context is not None and context not in (CONTEXT_SCOPES.get(agent) or {}):
            errors.append(f"{agent}/{context}: sweep context not partition-checked "
                          "(missing from CONTEXT_SCOPES — scoping regression)")
    for agent, scopes in CONTEXT_SCOPES.items():
        yaml_ids = {t["id"] for t in transitions if t["from"] == agent}
        union = set().union(*scopes.values())
        for tid in sorted(yaml_ids - union):
            errors.append(f"{agent}: {tid} missing from CONTEXT_SCOPES (escaped the scoped model)")
        for tid in sorted(union - yaml_ids):
            errors.append(f"{agent}: CONTEXT_SCOPES references removed transition {tid} (stale literal)")
        names = list(scopes)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                overlap = (scopes[names[i]] & scopes[names[j]]) - terminal_ids
                if overlap:
                    errors.append(f"{agent}: contexts {names[i]}/{names[j]} overlap "
                                  f"on non-terminal IDs {sorted(overlap)} — must be disjoint")
    plan_agents = {a for a, _ in SWEEP_PLAN} | {"business-analyst"}
    for agent in sorted({t["from"] for t in transitions} - plan_agents):
        errors.append(f"{agent}: outgoing transitions but no SWEEP_PLAN entry — sweep coverage gap")
    cofire, audit_subset = derive_parallel_sets(workflow)
    for pset in cofire + [audit_subset]:
        for tid in pset:
            if tid not in covered:
                errors.append(f"{tid}: derived parallel-set member not covered by any truth table")
    print(f"    info: routing-model coverage — {len(covered & all_ids)}/{len(all_ids)} "
          f"transition IDs evaluated; {len(CONTEXT_SCOPES)} scoped agents partition-checked; "
          f"derived parallel sets: cofire={cofire}, audit_subset={audit_subset}")
    return errors


# ---------------------------------------------------------------------------
# Check 19: CR-application forced-pass truth table (TSK-025, M1, ADR-008)
# ---------------------------------------------------------------------------

CR_APP_COUNTERS = ("code_review_iteration", "test_fix_review_iteration",
                   "perf_fix_review_iteration")


def check_cr_application_contract(root):
    """Conforming XOR → exactly one transition; iter>=3 → forced forward.

    Closes the M1 blind spot (fresh audit 2026-12-04): removing the T43 /
    T43_TEST counter-guards passed 18/18 because the sweep only asserted
    zero-match / parallel-split / express-overlap for code-reviewer/application.
    Pattern: checks 9/10 — strict resolver + flag universe; expectations come
    from the documented contract (workflow.yaml CONTRACT VIOLATION PRIORITY
    note, code-reviewer XOR contract, RST_APP_REVIEW_ON_T45 reset-miss note),
    NOT from re-evaluating the DSL. Row families:
      1. conforming combos × express × own counter 0..3 × other two {0,3}:
         pass dominates at ANY counters; loop rows own<3 & all<3 → exactly
         one ID; own>=3 → forced forward (NEVER a loop); stale other>=3
         (reset-miss) → loop+full-forward-set multi-match resolved to the
         loop by priority applied WITH counter evaluation;
      2. both-flags violations (pass+issues; test+perf+issues) with counter
         semantics: iter<3 → issues-first loop, iter>=3 → forced forward;
      3. flagless → documented code_review_pass fallback → forward set.
    Per-row invariants: no zero-match; express/standard never overlap; a
    forward selection is the FULL derived co-fire set (never split).
    """
    errors = []
    workflow = load_workflow(root)
    universe = flag_universe(root, workflow)
    cofire, _audit_subset = derive_parallel_sets(workflow)
    cr_ids = {t["id"] for t in workflow.get("transitions", [])
              if t["from"] == "code-reviewer"}
    cr_sets = [s for s in cofire if set(s) <= cr_ids]
    if len(cr_sets) != 1:
        return [f"expected exactly one derived code-reviewer co-fire set, got {cr_sets}"]
    forward_std = list(cr_sets[0])
    forward_exp = ["T_EXPRESS_TEST"]
    rows = 0
    kill_rows = []

    def forward(express):
        return forward_exp if express else forward_std

    def row(label, flags, counters, expected, matched_set, kill=False):
        nonlocal rows
        rows += 1
        if kill:
            kill_rows.append(label)
        matched, selected = simulate(workflow, "code-reviewer", dict(flags),
                                     counters, "application", universe)
        state = {k: v for k, v in counters.items() if v}
        if not matched:
            errors.append(f"CR-application ZERO-MATCH [{label}] flags={flags} "
                          f"counters={state}")
            return
        if set(matched) != matched_set:
            errors.append(f"CR-application [{label}]: matched={matched}, "
                          f"expected exactly {sorted(matched_set)} "
                          f"(flags={flags}, counters={state})")
        if selected != expected:
            errors.append(f"CR-application [{label}]: selected={selected}, "
                          f"expected {expected} (flags={flags}, counters={state})")
        if "T_EXPRESS_TEST" in matched and set(matched) & set(forward_std):
            errors.append(f"CR-application EXPRESS/STANDARD OVERLAP [{label}]: "
                          f"matched={matched}")

    # Family 1a — conforming pass: forward at ANY counter values, no loop match.
    for express in (False, True):
        for own in CR_APP_COUNTERS:
            others = [c for c in CR_APP_COUNTERS if c != own]
            for v in range(4):
                for o1 in (0, 3):
                    for o2 in (0, 3):
                        counters = base_counters(
                            workflow, **{own: v, others[0]: o1, others[1]: o2})
                        row(f"pass {own}={v} others={o1}/{o2} express={express}",
                            {"code_review_pass": True, "express_lane": express},
                            counters, forward(express), set(forward(express)))

    # Family 1b — conforming issue loops (issues / test-fix / perf-fix).
    loop_families = [
        ("issues_found", {"issues_found": True},
         "code_review_iteration", "T43"),
        ("test_fix_review", {"test_fix_review": True, "issues_found": True},
         "test_fix_review_iteration", "T43_TEST"),
        ("perf_fix_review", {"perf_fix_review": True, "issues_found": True},
         "perf_fix_review_iteration", "T43_PERF"),
    ]
    for name, flags, own, loop_id in loop_families:
        others = [c for c in CR_APP_COUNTERS if c != own]
        for express in (False, True):
            for v in range(4):
                for o1 in (0, 3):
                    for o2 in (0, 3):
                        counters = base_counters(
                            workflow, **{own: v, others[0]: o1, others[1]: o2})
                        row_flags = dict(flags, express_lane=express)
                        stale = o1 == 3 or o2 == 3
                        if v < 3:
                            expected = [loop_id]
                            matched_set = {loop_id} | (set(forward(express))
                                                       if stale else set())
                        else:
                            expected = forward(express)
                            matched_set = set(forward(express))
                        kill = v == 3 and not stale
                        label = (f"{'KILL ' if kill else ''}{name} {own}={v} "
                                 f"others={o1}/{o2} express={express}")
                        row(label, row_flags, counters, expected, matched_set,
                            kill=kill)

    # Family 2a — both-flags violation: code_review_pass + issues_found.
    for express in (False, True):
        for v in range(4):
            counters = base_counters(workflow, code_review_iteration=v)
            flags = {"code_review_pass": True, "issues_found": True,
                     "express_lane": express}
            if v < 3:
                row(f"violation pass+issues cri={v} express={express}", flags,
                    counters, ["T43"], {"T43"} | set(forward(express)))
            else:
                row(f"violation pass+issues cri={v} express={express}", flags,
                    counters, forward(express), set(forward(express)))

    # Family 2b — triple violation: test_fix_review + perf_fix_review + issues.
    # Priority T43_TEST > T43_PERF > T43 WITH counter evaluation.
    for express in (False, True):
        for v in range(4):
            for pfri in (0, 3):
                counters = base_counters(workflow, test_fix_review_iteration=v,
                                         perf_fix_review_iteration=pfri)
                flags = {"test_fix_review": True, "perf_fix_review": True,
                         "issues_found": True, "express_lane": express}
                label = f"violation test+perf+issues tfri={v} pfri={pfri} express={express}"
                if v < 3:
                    matched_set = {"T43_TEST"}
                    if pfri < 3:
                        matched_set |= {"T43_PERF"}
                    else:
                        matched_set |= set(forward(express))
                    row(label, flags, counters, ["T43_TEST"], matched_set)
                elif pfri < 3:
                    row(label, flags, counters, ["T43_PERF"],
                        {"T43_PERF"} | set(forward(express)))
                else:
                    row(label, flags, counters, forward(express),
                        set(forward(express)))

    # Family 3 — flagless: documented code_review_pass fallback → forward set.
    for express in (False, True):
        for cval in (0, 3):
            counters = base_counters(workflow, **{c: cval for c in CR_APP_COUNTERS})
            flags = {"express_lane": express}
            matched, selected = simulate(workflow, "code-reviewer", dict(flags),
                                         counters, "application", universe)
            if not matched:
                flags["code_review_pass"] = True   # documented flagless fallback
                matched, selected = simulate(workflow, "code-reviewer", flags,
                                             counters, "application", universe)
            rows += 1
            label = f"flagless fallback counters={cval} express={express}"
            if not matched:
                errors.append(f"CR-application ZERO-MATCH [{label}]")
            elif set(matched) != set(forward(express)) or selected != forward(express):
                errors.append(f"CR-application [{label}]: matched={matched}, "
                              f"selected={selected}, expected {forward(express)}")

    print(f"    info: CR-application truth table — {rows} rows "
          "(conforming XOR × express × counters, stale-counter reset-miss, "
          "both-flags violations, flagless fallback); "
          f"M4/M4b kill rows ({len(kill_rows)}): " + "; ".join(kill_rows))
    return errors


# ---------------------------------------------------------------------------
# Check 20: structural loop counter-guard linter (TSK-025, M1, ADR-008)
# ---------------------------------------------------------------------------

def check_loop_counter_guards(root):
    """Fully YAML-derived counter-guard linter — ZERO transition-ID literals.

    R1 (increment guard): every iteration_counters[].increment_on transition
        exists, is type: loop, and carries a `<counter> < <max>` clause in its
        condition (max from the counter spec — a max change without guard sync
        fails). Covers every guarded loop of every reviewing agent.
    R2 (loop boundedness): every type: loop transition — every counter
        identifier appearing in its condition must appear as that counter's
        `< max` guard clause. A loop outside increment_on that is NOT in the
        documented guard-free dispatch enumeration (derived from the NOTE,
        never hardcoded) must additionally carry its cycle partner's counter
        guard — a full clause removal deletes the identifier too, so the
        reference-only rule alone would pass vacuously (M4d probe).
    R3 (dispatch linkage): a type: loop transition named in no increment_on
        must target an agent that owns (is `from` of) an increment_on
        transition — the dispatch-into-guarded-loop rule. The documented
        dispatch exception is DERIVED here, never whitelisted by literals;
        an orphan loop with no counter linkage fails loudly.
    R4 (documentation sync): the NOTE + Counter Increment Rules needles that
        justify the dispatch exception must survive in workflow.yaml.
    Closes the M1 defect class for ALL loop transitions of ALL agents.
    """
    errors = []
    workflow = load_workflow(root)
    text = read_text(root, "workflow.yaml")
    counters = workflow.get("iteration_counters") or {}
    transitions = workflow.get("transitions") or []
    by_id = {t["id"]: t for t in transitions}
    inc_map = {}
    for name, spec in counters.items():
        triggers = spec.get("increment_on")
        triggers = triggers if isinstance(triggers, list) else [triggers]
        for tid in triggers:
            inc_map[tid] = (name, spec.get("max"))
    if not inc_map:
        return ["iteration_counters declares no increment_on triggers — "
                "cannot derive the counter-guard map"]

    def guard_re(name, mx):
        return re.compile(rf"\b{re.escape(name)}\s*<\s*{mx}\b")

    # R1 — increment_on guards (catches counter-guard removal + max-drift).
    for tid, (name, mx) in sorted(inc_map.items()):
        t = by_id.get(tid)
        if t is None:
            errors.append(f"R1: increment_on transition {tid!r} (counter "
                          f"{name}) does not exist in transitions[]")
            continue
        if t.get("type") != "loop":
            errors.append(f"R1: increment_on transition {tid} is type "
                          f"{t.get('type')!r}, expected 'loop'")
        if not guard_re(name, mx).search(t.get("condition", "")):
            errors.append(f"R1: {tid} condition lacks the '{name} < {mx}' "
                          "iteration guard (counter-guard removal / max-drift "
                          f"— M1 class): {t.get('condition')!r}")

    # R2 — boundedness of EVERY loop transition.
    loops = [t for t in transitions if t.get("type") == "loop"]
    # The guard-free dispatch enumeration is DERIVED from the documented NOTE
    # (the ID list immediately preceding the R4 needle) — zero literals.
    prose = re.sub(r"\n#\s*", " ", text)
    note = re.search(r"NOTE:\s*([A-Z0-9_,\s]+?)\s*are loop transitions WITHOUT "
                     r"their own iteration guards", prose)
    guard_free = set()
    if note:
        guard_free = {tok.strip() for tok in note.group(1).split(",") if tok.strip()}
    else:
        errors.append("R2: cannot derive the documented guard-free dispatch "
                      "enumeration from the NOTE (needle missing or malformed)")
    for t in loops:
        cond = t.get("condition", "")
        for cname in sorted(condition_identifiers(cond) & set(counters)):
            mx = counters[cname].get("max")
            if not guard_re(cname, mx).search(cond):
                errors.append(f"R2: loop {t['id']} references counter {cname} "
                              f"without its '{cname} < {mx}' boundedness guard "
                              f"(M1 class): {cond!r}")
        if t["id"] in inc_map or t["id"] in guard_free:
            continue
        # Outside increment_on AND not documented guard-free: the loop must
        # carry the counter guard of its cycle partner (an increment_on
        # transition going back to this loop's source agent).
        partners = [(by_id[tid], cname) for tid, (cname, _mx) in inc_map.items()
                    if tid in by_id and by_id[tid]["from"] == t.get("to")
                    and by_id[tid]["to"] == t.get("from")]
        if not partners:
            errors.append(f"R2: loop {t['id']} is outside increment_on, not in "
                          "the documented guard-free dispatch enumeration, and "
                          "has no cycle partner — undocumented unguarded loop")
        for partner, cname in partners:
            mx = counters[cname].get("max")
            if not guard_re(cname, mx).search(cond):
                errors.append(f"R2: loop {t['id']} lacks the '{cname} < {mx}' "
                              f"guard of its cycle partner {partner['id']} "
                              f"(counter-guard removal — M1 class): {cond!r}")

    # R3 — dispatch-into-guarded-loop linkage for loops outside increment_on.
    inc_froms = {by_id[tid]["from"] for tid in inc_map if tid in by_id}
    dispatch = 0
    for t in loops:
        if t["id"] in inc_map:
            continue
        if t.get("to") in inc_froms:
            dispatch += 1
        else:
            errors.append(f"R3: loop {t['id']} is named in no increment_on and "
                          f"its target {t.get('to')!r} owns no increment_on "
                          "transition — orphan loop (no dispatch-into-guarded-"
                          "loop linkage)")

    # R4 — the documented dispatch exception must stay documented. `prose`
    # (above) joins line-wrapped comment lines ("Entry/paired\n# transitions")
    # before the needle search.
    for needle in ("loop transitions WITHOUT their own iteration guards",
                   "Entry/paired transitions", "do NOT increment"):
        if needle not in prose:
            errors.append(f"R4: workflow.yaml dispatch-exception documentation "
                          f"missing: {needle!r}")

    print(f"    info: loop counter-guard linter — R1 {len(inc_map)} increment_on "
          f"guards, R2 {len(loops)} loop transitions boundedness-checked, "
          f"R3 {dispatch} dispatch loops linkage-verified, R4 3 documentation needles")
    return errors


# ---------------------------------------------------------------------------
# Check 8: cross-surface counts (agents/skills vs filesystem and README)
# ---------------------------------------------------------------------------

def check_counts(root):
    errors = []
    workflow = load_workflow(root)
    agent_ids = {a["id"] for a in workflow.get("agents", [])}
    agent_stems = {p.stem for p in (root / "agents").glob("*.md")}
    if len(agent_stems) != len(agent_ids):
        errors.append(f"agents/*.md count ({len(agent_stems)}) != "
                      f"workflow.yaml agents ({len(agent_ids)})")
    if agent_stems != agent_ids:
        errors.append(
            "agent files vs workflow.yaml mismatch: "
            f"files-only={sorted(agent_stems - agent_ids)}, "
            f"yaml-only={sorted(agent_ids - agent_stems)}"
        )
    n_skills = len(list((root / "skills").glob("*/SKILL.md")))
    readme = read_text(root, "README.md")
    claims = re.findall(r"(\d+)\s+skills", readme)
    if claims:
        for claim in claims:
            if int(claim) != n_skills:
                errors.append(f"README.md claims {claim} skills, "
                              f"filesystem has {n_skills} (skills/*/SKILL.md)")
    else:
        print(f"    info: {n_skills} skills on disk (no README count claim found)")
    return errors


# ---------------------------------------------------------------------------
# Check 21: agent/skill frontmatter contract (B3+B6 merged, TSK-042, ADR-010)
# ---------------------------------------------------------------------------

# Agent-launch block, both platforms (Qwen: Agent/agent; Claude: Task/task).
# Core orchestration convention: the orchestrator owns all transitions;
# agents never launch agents (B6 — architecturally critical invariant).
AGENT_LAUNCH_BLOCK = {"Agent", "agent", "Task", "task"}


def check_frontmatter_contract(root):
    """B3+B6: name/description/maxTurns/disallowedTools on ALL agents + skills.

    Dynamic glob — no hardcoded pass-lists. Complements check 3 (COMMAND
    frontmatter only) and check 8 (counts only); neither covers these
    invariants. Error messages name the violated invariant + file.
    """
    errors = []
    agents = sorted((root / "agents").glob("*.md"))
    skills = sorted((root / "skills").glob("*/SKILL.md"))
    if not agents:
        errors.append("no agent files found in agents/ (expected agents/*.md)")
    if not skills:
        errors.append("no skill files found in skills/ (expected skills/*/SKILL.md)")
    targets = [(path, path.stem, True) for path in agents]
    targets += [(path, path.parent.name, False) for path in skills]
    for path, expected_name, is_agent in targets:
        rel = str(path.relative_to(root))
        text = path.read_text(encoding="utf-8")
        match = FRONTMATTER_RE.match(text)
        if not match:
            errors.append(f"{rel}: frontmatter not at byte 0 (B3: /^---\\n/ required)")
            continue
        try:
            data = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            errors.append(f"{rel}: frontmatter is not valid YAML: {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{rel}: frontmatter is not a YAML mapping (B3)")
            continue
        name = data.get("name")
        if name != expected_name:
            errors.append(
                f"{rel}: name {name!r} != expected {expected_name!r} "
                "(B3: name must equal the file stem / skill directory name)"
            )
        if not str(data.get("description") or "").strip():
            errors.append(f"{rel}: frontmatter has no non-empty 'description' (B3)")
        if is_agent:
            max_turns = data.get("maxTurns")
            if isinstance(max_turns, bool) or not isinstance(max_turns, (int, float)):
                errors.append(f"{rel}: maxTurns {max_turns!r} is not numeric (B3)")
            tools = data.get("disallowedTools")
            if not isinstance(tools, list) or not AGENT_LAUNCH_BLOCK.issubset(tools):
                errors.append(
                    f"{rel}: disallowedTools must block agent launch on both platforms "
                    f"— requires {sorted(AGENT_LAUNCH_BLOCK)}, got {tools!r} "
                    "(B6: orchestrator owns all transitions; agents never launch agents)"
                )
    return errors


# ---------------------------------------------------------------------------
# Check 22: manifest required-fields schema (B4, TSK-042, ADR-010 D2)
# ---------------------------------------------------------------------------

# Documented distribution contract — source-cited, NOT a drift-prone duplicate:
#   * README.md «Platform-Specific Manifest Fields» table, Required Fields
#     column = the repo distribution contract; cross-checked dynamically
#     against this constant below (two-way: catches manifest drift AND table
#     drift / weakening).
#   * Upstream platform minimums (subset rationale, cited not parsed — prose
#     is fragile): docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md
#     (name + version) and CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md (name).
#     The repo contract is a superset: description everywhere, contextFileName
#     for Gemini.
# Version VALUE agreement stays check 4's job — this check asserts presence +
# non-emptiness only (no duplication).
MANIFEST_REQUIRED_FIELDS = {
    "gemini-extension.json": {"name", "version", "description", "contextFileName"},
    ".claude-plugin/plugin.json": {"name", "version", "description"},
    ".codex-plugin/plugin.json": {"name", "version", "description"},
    ".cursor-plugin/plugin.json": {"name", "version", "description"},
    ".hermes-plugin/plugin.yaml": {"name", "version", "description"},
}


def _readme_manifest_required(root):
    """Parse the README manifest table → ({manifest rel: required-field set}, error).

    Rows are matched by the backticked manifest path in column 2 against
    MANIFESTS (the Qwen «auto-generated» row is skipped naturally). Loud
    failure if <5 manifest rows / expected columns absent — never a silent
    pass (ADR-010 D2, W8.10 risk 3).
    """
    readme = read_text(root, "README.md")
    rows = {}
    for line in readme.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 2:
            continue
        manifest = cells[1].strip("`")
        if manifest not in MANIFESTS:
            continue  # header / separator / auto-generated (Qwen) rows
        if len(cells) < 3:
            return None, (f"README manifest table row for {manifest} "
                          "has no Required Fields column")
        fields = set(re.findall(r"`([^`]+)`", cells[2]))
        if not fields:
            return None, (f"README manifest table row for {manifest} "
                          "lists no backticked required fields")
        rows[manifest] = fields
    if len(rows) < len(MANIFESTS):
        missing = sorted(set(MANIFESTS) - set(rows))
        return None, (f"README «Platform-Specific Manifest Fields» table has "
                      f"{len(rows)}/{len(MANIFESTS)} manifest rows "
                      f"(missing: {', '.join(missing)})")
    return rows, None


def check_manifest_required_fields(root):
    """B4: every manifest carries its required fields (non-empty) + the
    contract constant ≡ the README table required-sets (bidirectional)."""
    errors = []
    if set(MANIFEST_REQUIRED_FIELDS) != set(MANIFESTS):
        errors.append("MANIFEST_REQUIRED_FIELDS keys != MANIFESTS keys "
                      "(internal contract drift)")
    table, parse_error = _readme_manifest_required(root)
    if parse_error:
        errors.append(f"B4 table cross-check: {parse_error}")
    else:
        for rel in sorted(MANIFESTS):
            expected = MANIFEST_REQUIRED_FIELDS.get(rel, set())
            got = table.get(rel, set())
            if got != expected:
                errors.append(
                    f"B4 table cross-check: README required fields for {rel} "
                    f"{sorted(got)} != contract {sorted(expected)} "
                    "(weakened/drifted table or constant — both must agree)"
                )
    for rel, fmt in MANIFESTS.items():
        path = root / rel
        if not path.exists():
            errors.append(f"missing manifest: {rel}")
            continue
        text = path.read_text(encoding="utf-8")
        try:
            data = yaml.safe_load(text) if fmt == "yaml" else json.loads(text)
        except (yaml.YAMLError, ValueError) as exc:
            errors.append(f"{rel}: manifest is not valid {fmt}: {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{rel}: manifest is not a mapping")
            continue
        for field in sorted(MANIFEST_REQUIRED_FIELDS.get(rel, set())):
            value = data.get(field)
            if value is None or not str(value).strip():
                errors.append(f"{rel}: required field {field!r} missing or empty (B4)")
    return errors


# ---------------------------------------------------------------------------
# Check 23: skill splitting guard (B5, TSK-042, ADR-010)
# ---------------------------------------------------------------------------

# Hard limit from docs/reference/SKILL_SPLITTING_STANDARD.md (Target Sizes
# table): SKILL.md core ≤500 lines; overflow moves to advanced.md/examples.md.
SKILL_LINE_LIMIT = 500


def check_skill_splitting(root):
    """B5: every skills/*/SKILL.md ≤500 lines (computed line count)."""
    errors = []
    skills = sorted((root / "skills").glob("*/SKILL.md"))
    if not skills:
        return ["no skill files found in skills/ (expected skills/*/SKILL.md)"]
    for path in skills:
        n_lines = len(path.read_text(encoding="utf-8").splitlines())
        if n_lines > SKILL_LINE_LIMIT:
            errors.append(
                f"{path.relative_to(root)}: {n_lines} lines > {SKILL_LINE_LIMIT} "
                "(B5: SKILL_SPLITTING_STANDARD — split overflow into "
                "advanced.md / examples.md)"
            )
    return errors


# ---------------------------------------------------------------------------
# Shared surface-scanning helpers (TSK-043, ADR-010 D3/D4)
# ---------------------------------------------------------------------------

def _strip_fences(text):
    """Remove fenced code blocks (```...```, DOTALL) — illustrative content."""
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def _strip_generated(text):
    """Remove GENERATED marker sections (template-driven, not live prose)."""
    return re.sub(r"<!-- BEGIN GENERATED:.*?<!-- END GENERATED:[^>]+-->",
                  "", text, flags=re.DOTALL)


# ---------------------------------------------------------------------------
# Check 24: README live-version scan (B1, TSK-043, ADR-010 D3)
# ---------------------------------------------------------------------------

# Generic semver — NOT a hardcoded 0.6 prefix (D3). Live-prose mentions must
# equal the workflow.yaml version; fenced / GENERATED / link-target / backtick
# / RELEASE-pointer content is intentionally historical or illustrative.
_SEMVER_RE = re.compile(r"\b\d+\.\d+\.\d+\b")


def check_readme_live_version(root):
    """B1: README semver mentions OUTSIDE fences, GENERATED sections, markdown
    link targets, backtick code spans and RELEASE-X.Y.Z filename tokens must
    equal workflow.yaml's version. Current live mentions = 0 → vacuous pass; an
    injected outside-fence mention (e.g. «Current version: 0.6.11») FAILS.
    Fence content + RELEASE pointers are NOT «fixed» — they are historical.
    Guarding RELEASE-pointer target existence is B2's job, not B1's.
    """
    errors = []
    version = str(load_workflow(root).get("version") or "")
    live = _strip_fences(read_text(root, "README.md"))
    live = _strip_generated(live)
    live = re.sub(r"\]\([^)]*\)", "]", live)          # drop markdown link targets
    live = re.sub(r"`[^`]*`", "", live)                # drop backtick code spans
    live = re.sub(r"RELEASE-\d+\.\d+\.\d+", "", live)  # drop RELEASE filename tokens
    bad = [m for m in _SEMVER_RE.findall(live) if m != version]
    if bad:
        errors.append(
            f"README live version drift: {bad} != workflow.yaml version {version!r} "
            "(B1: live-prose semver must match; fenced/GENERATED/link-target/"
            "backtick/RELEASE-pointer content excluded)"
        )
    return errors


# ---------------------------------------------------------------------------
# Check 25: code-block-aware cross-link linter (B2, TSK-043, ADR-010 D4)
# ---------------------------------------------------------------------------

# Gitignored project-workflow surfaces — absent by design from the extension
# repo AND from `git archive` scratch copies; resolving them would false-FAIL
# every scratch run. Documented exemption, NOT a silent broad skip.
WORKING_PREFIXES = (
    ".wf-orc/", "tasks/", "test/", "docs/context/", "docs/requirements/",
    "docs/security/", "docs/ui-ux/", "docs/data/", "docs/testing/",
    "docs/performance/", "docs/infrastructure/", "docs/guides/",
)

# Narrow, auditable allowlist keyed by (source file, EXACT target) — the 2
# audit-verified legitimate exceptions (fresh-audit-15 §2.4, double-verified).
# NO broad `.github/*` skip: TSK-044 adds a real `.github/workflows/ci.yml`; a
# broken link to it MUST still fail (only the exact illustrative target is
# exempt). Any new exception requires a narrow entry + rationale in the report.
LINK_ALLOWLIST = {
    # External official Qwen docs (cited as sources, not repo files). Siblings
    # sub-agents.md / skills.md have no '/' → naturally out of backtick scope.
    ("docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md", "extension/introduction.md"),
    ("docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md",
     "extension/getting-started-extensions.md"),
    # Illustrative target-project PR-template path (not a wf-orc repo file).
    ("skills/git-workflow-patterns/SKILL.md", ".github/PULL_REQUEST_TEMPLATE.md"),
}

_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_BT_PATH_RE = re.compile(
    r"`([A-Za-z0-9_.~/-]+/[A-Za-z0-9_./-]+\.(?:md|py|sh|yaml|yml|json|tmpl))`")
_PLACEHOLDER_CHARS = "<>{}*$"


def _live_link_surfaces(root):
    """Tracked live surfaces for B2 (D4 scope). Excludes docs/architecture/
    (historical wave records cite nonexistent paths by design), RELEASE-*.md
    (historical) and gitignored working surfaces."""
    surfaces = []
    for rel in ("README.md", "GEMINI.md", "AGENTS.md"):
        path = root / rel
        if path.exists():
            surfaces.append(path)
    surfaces += sorted((root / "agents").glob("*.md"))
    surfaces += sorted((root / "skills").rglob("*.md"))
    surfaces += sorted((root / "commands").rglob("*.md"))
    surfaces += sorted((root / "templates").rglob("*.md"))
    surfaces += sorted((root / "templates").rglob("*.tmpl"))
    for path in sorted((root / "docs" / "reference").glob("*.md")):
        if not path.name.startswith("RELEASE-"):
            surfaces.append(path)
    return surfaces


def check_cross_links(root):
    """B2: markdown links + backtick paths (with '/', extension whitelist) on
    live surfaces resolve file-relative OR repo-root. Fences stripped; external
    URLs/anchors, placeholder metacharacters, absolute/~/ paths and
    WORKING_PREFIXES exempt; narrow (source,target) allowlist for the 2
    audit-verified exceptions. A broken link outside the allowlist FAILS."""
    errors = []
    surfaces = _live_link_surfaces(root)
    if not surfaces:
        return ["no live surfaces found for cross-link linter (B2)"]
    for path in surfaces:
        rel = str(path.relative_to(root))
        text = _strip_fences(path.read_text(encoding="utf-8"))
        for match in _MD_LINK_RE.finditer(text):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = target.split("#")[0]
            if not target:
                continue
            if any(c in target for c in _PLACEHOLDER_CHARS):
                continue
            if target.startswith(("/", "~")):
                continue
            if target.startswith(WORKING_PREFIXES):
                continue
            if (path.parent / target).exists() or (root / target).exists():
                continue
            if (rel, target) in LINK_ALLOWLIST:
                continue
            errors.append(f"{rel}: broken markdown link target {target!r} (B2)")
        for match in _BT_PATH_RE.finditer(text):
            target = match.group(1)
            if target.startswith(("http", "~/", "/")):
                continue
            if any(c in target for c in _PLACEHOLDER_CHARS):
                continue
            if target.startswith(WORKING_PREFIXES):
                continue
            if (path.parent / target).exists() or (root / target).exists():
                continue
            if (rel, target) in LINK_ALLOWLIST:
                continue
            errors.append(f"{rel}: broken backtick path {target!r} (B2)")
    return errors


# ---------------------------------------------------------------------------
# Check 26: artifact-path contract (B7, TSK-043, ADR-010 D5)
# ---------------------------------------------------------------------------

# Documented contract scope (ADR-007 documented-model-literal precedent): the
# 6 working-artifact families verified by fresh-audit-15 §2.3. The family STEM
# is the constant; directories are extracted DYNAMICALLY from each surface and
# compared exactly (3-way symmetric). The 4th surface (tests/*.md checklists)
# is DEFERRED (illustrative references only — W4-FUZZ residual follow-up).
ARTIFACT_FAMILY_STEMS = {
    "review",                 # reviews/review-<TSK-ID>       (code-reviewer)
    "implementation-report",  # implementation/…              (code-implementer)
    "test-report",            # testing/test-report           (comprehensive-test-engineer)
    "diagnostic",             # diagnostics/diagnostic-…      (code-reviewer)
    "doc-review-state",       # context/doc-review-state      (project-manager)
    "workflow-complete",      # workflow/workflow-complete…   (project-manager)
}

# Full path token: >=1 directory segment + a filename ending in .md. Captures
# drifted directories (e.g. docs/reviews/…), NOT only .wf-orc-prefixed ones.
_ARTIFACT_PATH_RE = re.compile(r"(?:[A-Za-z0-9_.*<>-]+/)+[A-Za-z0-9_.*<>-]*\.md")


def _normalize_artifact_stem(filename):
    """Collapse variant forms to the family stem: strip .md, glob (*), and
    placeholder suffixes (-<TSK-ID>, <TSK-ID-or-slug>-<date>, …)."""
    name = filename[:-3] if filename.endswith(".md") else filename
    name = name.replace("*", "")
    name = re.sub(r"-?<[^>]*>", "", name)
    return name.rstrip("-")


def _extract_artifact_dirs(text):
    """Map family stem -> set of directories found in its path tokens."""
    found = {}
    for token in _ARTIFACT_PATH_RE.findall(text):
        directory, filename = token.rsplit("/", 1)
        stem = _normalize_artifact_stem(filename)
        if stem in ARTIFACT_FAMILY_STEMS:
            found.setdefault(stem, set()).add(directory)
    return found


def check_artifact_path_contract(root):
    """B7: each artifact family's directory must agree EXACTLY across
    workflow.yaml file_conventions (owner = the entry containing the path),
    docs/reference/FILE_STRUCTURE.md, and the owner agent's File Naming Notes.
    Symmetric: absent/drifted on ANY surface FAILS naming surface + path.
    DSL byte-frozen — this check NEVER edits file_conventions to pass."""
    errors = []
    workflow = load_workflow(root)
    conventions = workflow.get("file_conventions") or {}
    responsibilities = conventions.get("agent_file_responsibilities") or []
    yaml_dirs = {}
    owners = {}
    for entry in responsibilities:
        if not isinstance(entry, dict):
            continue
        agent = entry.get("agent")
        for key in ("creates", "reads"):
            for item in entry.get(key) or []:
                if not isinstance(item, str):
                    continue
                for stem, dirs in _extract_artifact_dirs(item).items():
                    yaml_dirs.setdefault(stem, set()).update(dirs)
                    owners.setdefault(stem, set()).add(agent)
    fs_dirs = _extract_artifact_dirs(
        _strip_fences(read_text(root, "docs/reference/FILE_STRUCTURE.md")))
    for stem in sorted(ARTIFACT_FAMILY_STEMS):
        y_dirs = yaml_dirs.get(stem, set())
        f_dirs = fs_dirs.get(stem, set())
        stem_owners = owners.get(stem, set())
        a_dirs = set()
        for owner in sorted(stem_owners):
            agent_path = root / "agents" / f"{owner}.md"
            if agent_path.exists():
                a_dirs |= _extract_artifact_dirs(
                    agent_path.read_text(encoding="utf-8")).get(stem, set())
        if not y_dirs:
            errors.append(
                f"B7 family {stem!r}: absent from workflow.yaml "
                "file_conventions.agent_file_responsibilities (no owner/path)")
            continue
        if not f_dirs:
            errors.append(
                f"B7 family {stem!r}: absent from docs/reference/FILE_STRUCTURE.md")
        if not a_dirs:
            errors.append(
                f"B7 family {stem!r}: absent from owner agent(s) "
                f"{sorted(stem_owners)} File Naming Notes")
        if not (y_dirs == f_dirs == a_dirs):
            errors.append(
                f"B7 family {stem!r} directory drift: "
                f"workflow.yaml={sorted(y_dirs)} "
                f"FILE_STRUCTURE.md={sorted(f_dirs)} "
                f"agents={sorted(a_dirs)} (must agree exactly)")
    return errors


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

CHECKS = [
    ("generation idempotency (sha256, non-mutating)", check_idempotency),
    ("GEMINI.md == AGENTS.md (byte-identical)", check_context_sync),
    ("command frontmatter at byte 0 (M4)", check_frontmatter),
    ("version agreement: workflow/manifests/tests (L3)", check_versions),
    ("diagnose presence + canonical hyphen name (M1/M3/H1)", check_diagnose),
    ("workflow.yaml structure + header map coverage", check_workflow_structure),
    ("PM terminal truth table, 8 rows (M2)", check_pm_contract),
    ("cross-surface counts (agents/skills)", check_counts),
    ("Phase-2 auditor truth table: catch-all + VERIFY>PASS (M2/M3)",
     check_phase2_auditor_contract),
    ("CTE/PA truth table: loop>forward, standard+express (M3)", check_cte_pa_contract),
    ("architecture-planner routing + CATCH-ALL coverage (M2)", check_ap_routing),
    ("PM context scoping + priority truth table (M3/M2)", check_pm_priority),
    ("no-dead-end sweep: all agents/contexts, exhaustive combos", check_no_dead_end_sweep),
    ("priority notes + flag_registry integrity (ADR-005/006)",
     check_priority_notes_and_registry),
    ("flag-contract linter: forward + reverse coverage (L2)", check_flag_contract),
    ("header mirror exact-text sync, both directions (L2)", check_header_mirror_sync),
    ("BA truth table + string-literal parser sanity (L2)", check_ba_contract),
    ("routing-model coverage completeness (M2)", check_routing_model_coverage),
    ("CR-application forced-pass truth table: XOR + iter>=3 forward (M1)",
     check_cr_application_contract),
    ("structural loop counter-guard linter: increment_on + boundedness + dispatch (M1)",
     check_loop_counter_guards),
    ("agent/skill frontmatter contract: name/description/maxTurns/disallowedTools (B3+B6)",
     check_frontmatter_contract),
    ("manifest required-fields schema + README table cross-check (B4)",
     check_manifest_required_fields),
    ("skill splitting: SKILL.md <= 500 lines (B5)", check_skill_splitting),
    ("README live-version scan: fence/GENERATED/link/backtick/RELEASE-aware (B1)",
     check_readme_live_version),
    ("cross-link linter: code-block-aware, allowlist + WORKING_PREFIXES (B2)",
     check_cross_links),
    ("artifact-path contract: file_conventions == FILE_STRUCTURE == agents (B7)",
     check_artifact_path_contract),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description="wf-orc automated smoke test")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT,
                        help="repo root to test (default: this file's parent.parent)")
    args = parser.parse_args(argv)
    root = args.root.resolve()

    failures = 0
    for number, (title, check) in enumerate(CHECKS, 1):
        try:
            errors = check(root)
        except Exception as exc:  # a crashing check is a failing check
            errors = [f"unexpected error: {exc}"]
        if errors:
            failures += 1
            print(f"FAIL check {number}: {title}")
            for error in errors:
                print(f"    - {error}")
        else:
            print(f"PASS check {number}: {title}")
    print(f"\n{len(CHECKS) - failures}/{len(CHECKS)} checks passed")
    return 1 if failures else 0


# pytest-compatible wrappers (bonus; pytest is NOT a dependency).
def test_generation_idempotency():
    assert not check_idempotency(DEFAULT_ROOT)


def test_context_sync():
    assert not check_context_sync(DEFAULT_ROOT)


def test_command_frontmatter():
    assert not check_frontmatter(DEFAULT_ROOT)


def test_version_agreement():
    assert not check_versions(DEFAULT_ROOT)


def test_diagnose_presence():
    assert not check_diagnose(DEFAULT_ROOT)


def test_workflow_structure():
    assert not check_workflow_structure(DEFAULT_ROOT)


def test_pm_terminal_contract():
    assert not check_pm_contract(DEFAULT_ROOT)


def test_cross_surface_counts():
    assert not check_counts(DEFAULT_ROOT)


def test_phase2_auditor_contract():
    assert not check_phase2_auditor_contract(DEFAULT_ROOT)


def test_cte_pa_contract():
    assert not check_cte_pa_contract(DEFAULT_ROOT)


def test_ap_routing_and_catch_all():
    assert not check_ap_routing(DEFAULT_ROOT)


def test_pm_context_priority():
    assert not check_pm_priority(DEFAULT_ROOT)


def test_no_dead_end_sweep():
    assert not check_no_dead_end_sweep(DEFAULT_ROOT)


def test_priority_notes_and_flag_registry():
    assert not check_priority_notes_and_registry(DEFAULT_ROOT)


def test_flag_contract_linter():
    assert not check_flag_contract(DEFAULT_ROOT)


def test_header_mirror_sync():
    assert not check_header_mirror_sync(DEFAULT_ROOT)


def test_ba_routing_contract():
    assert not check_ba_contract(DEFAULT_ROOT)


def test_routing_model_coverage():
    assert not check_routing_model_coverage(DEFAULT_ROOT)


def test_cr_application_forced_pass():
    assert not check_cr_application_contract(DEFAULT_ROOT)


def test_loop_counter_guards():
    assert not check_loop_counter_guards(DEFAULT_ROOT)


def test_frontmatter_contract():
    assert not check_frontmatter_contract(DEFAULT_ROOT)


def test_manifest_required_fields():
    assert not check_manifest_required_fields(DEFAULT_ROOT)


def test_skill_splitting():
    assert not check_skill_splitting(DEFAULT_ROOT)


def test_readme_live_version():
    assert not check_readme_live_version(DEFAULT_ROOT)


def test_cross_links():
    assert not check_cross_links(DEFAULT_ROOT)


def test_artifact_path_contract():
    assert not check_artifact_path_contract(DEFAULT_ROOT)


if __name__ == "__main__":
    sys.exit(main())
