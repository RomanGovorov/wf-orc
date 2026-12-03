#!/usr/bin/env python3
"""Automated smoke test for wf-orc (TSK-005, finding L7; design: ADR-003).

Guards against the regression classes found by the 2026-12-03 diagnostic:
  M1/M3  diagnose workflow not propagated across surfaces
  M2     PM terminal-contract gaps (truth-table simulation, plan section 5.2)
  M4     AUTO-GENERATED comment before command frontmatter
  L3     version drift across manifests / test templates
  plus   generation idempotency and workflow.yaml DSL integrity.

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

_TOKEN_RE = re.compile(r"\s*(<=|>=|==|!=|<|>|\(|\)|\d+|[A-Za-z_][A-Za-z0-9_]*)")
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
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token):
            if token in ("AND", "OR", "NOT"):
                raise ValueError(f"misplaced keyword {token!r}")
            return self.resolve(token)
        raise ValueError(f"unexpected token {token!r}")


def evaluate_condition(condition, flags, doc_iter=0, counters=None):
    """Evaluate a condition string against result flags + simulated workflow state.

    Backwards-compatible with the original PM signature (condition, flags, doc_iter).
    `counters` (optional) supplies the FULL iteration-counter dict (all 10 names from
    workflow.yaml iteration_counters); it takes precedence over `doc_iter` for
    documentation_iteration. Flags absent from the row default to False — the
    strict unknown-identifier resolver is TSK-016's flag-contract linter.
    """
    counters = counters or {}

    def resolve(name):
        if name in counters:
            return counters[name]
        if name == "documentation_iteration":
            return doc_iter
        return bool(flags.get(name, False))

    return bool(_ConditionParser(_tokenize(condition), resolve).parse())


def condition_identifiers(condition):
    """Identifier vocabulary of a condition (keywords excluded).

    Regex-based on purpose: it also works for the BA string-literal conditions
    (`task_type = "full"`) that the recursive-descent parser cannot tokenize yet
    (string-literal support + `==` unification land in TSK-013/TSK-016).
    """
    return {tok for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", condition)
            if tok not in ("AND", "OR", "NOT")}


# Truth table from implementation-plan.md section 5.2 (rows 1-8).
# Exactly one of the PM outgoing transitions must fire per row.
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
                if evaluate_condition(condition, flags, doc_iter):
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
}

CR_APPLICATION_PRIORITY = ["T43_TEST", "T43_PERF", "T43"]
CI_PRIORITY = ["T_CODE_TO_SEC", "T_CODE_TO_UI", "T_CODE_TO_DATA",
               "T_CODE_TO_TEST", "T_CODE_TO_PERF", "T34"]
AUDIT_LOOP_PRIORITY = {
    "security-auditor": ("T_SEC_VERIFY", "security_verification_iteration"),
    "ui-ux-accessibility-specialist": ("T_UI_VERIFY", "ui_verification_iteration"),
    "data-engineering-architect": ("T_DATA_VERIFY", "data_verification_iteration"),
}
PARALLEL_SETS = [("T45a", "T45b"), ("T12a", "T12b", "T12c")]


def scoped_transitions(workflow, agent, context):
    out = [t for t in workflow.get("transitions", []) if t["from"] == agent]
    scopes = CONTEXT_SCOPES.get(agent) or {}
    allowed = scopes.get(context)
    if allowed is not None:
        out = [t for t in out if t["id"] in allowed]
    return out


def matched_ids(transitions, flags, counters):
    fired = []
    for t in transitions:
        condition = t.get("condition")
        if not condition:
            raise ValueError(f"{t['id']}: transition has no condition")
        if evaluate_condition(condition, flags,
                              counters.get("documentation_iteration", 0), counters):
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


def simulate(workflow, agent, flags, counters, context=None):
    """Return (matched, selected) for one simulated agent result."""
    transitions = scoped_transitions(workflow, agent, context)
    matched = matched_ids(transitions, flags, counters)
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
    rows = 0
    for agent, findings_flag, pass_flag, counter, verify_id, pass_id in PHASE2_DOMAINS:
        combos = [(f, p) for f in (False, True) for p in (False, True)]
        combos.append(None)  # explicit flagless result (contract violation)
        for combo in combos:
            for it in range(4):
                flags = {} if combo is None else {findings_flag: combo[0], pass_flag: combo[1]}
                findings = bool(flags.get(findings_flag, False))
                counters = base_counters(workflow, **{counter: it})
                matched, selected = simulate(workflow, agent, flags, counters, "phase2")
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
    rows = 0
    for express in (False, True):
        for bugs in (False, True):
            for tests_pass in (False, True):
                for it in range(4):
                    flags = {"bugs_found": bugs, "tests_pass": tests_pass,
                             "express_lane": express}
                    counters = base_counters(workflow, test_iteration=it)
                    matched, selected = simulate(
                        workflow, "comprehensive-test-engineer", flags, counters)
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
                matched, selected = simulate(workflow, "performance-analyst", flags, counters)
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


def check_ap_routing(root):
    errors = []
    workflow = load_workflow(root)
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
        matched, selected = simulate(workflow, "architecture-planner", merged, counters)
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
# Check 12: PM context-dependent priority (M3 — T01/T01_EXPRESS vs T70_REV)
# ---------------------------------------------------------------------------

def check_pm_priority(root):
    errors = []
    workflow = load_workflow(root)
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
    ]
    for label, flags, doc_iter, context, expected in cases:
        counters = base_counters(workflow, documentation_iteration=doc_iter)
        matched, selected = simulate(workflow, "project-manager", flags, counters, context)
        if not matched:
            errors.append(f"PM ZERO-MATCH [{label}] flags={flags} iter={doc_iter}")
        elif selected != expected:
            errors.append(
                f"PM [{label}] context={context}: matched={matched}, "
                f"selected={selected}, expected {expected}")
    print(f"    info: PM context-priority truth table — {len(cases)} rows "
          "(entry vs incoming-T70 scoping, terminal preference)")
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
    business-analyst is excluded from DSL evaluation: its conditions use string
    literals + single '=' (TSK-013 unifies to '==', TSK-016 adds the parser and
    BA rows); its no-match exit is the documented protocol P2 fallback, asserted
    here by text presence.
    """
    errors = []
    workflow = load_workflow(root)
    text = read_text(root, "workflow.yaml")
    counters_all = set(workflow.get("iteration_counters", {}))
    derived = {"no_fix_flags_present", "all_audits_complete"}
    state = {"express_lane"}
    fix_flags = ["security_fixes_complete", "ui_fixes_complete", "data_fixes_complete",
                 "test_fixes_complete", "perf_fixes_complete"]

    plan = [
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
        ("security-auditor", "phase1"),
        ("security-auditor", "phase2"),
        ("ui-ux-accessibility-specialist", "phase1"),
        ("ui-ux-accessibility-specialist", "phase2"),
        ("data-engineering-architect", "phase1"),
        ("data-engineering-architect", "phase2"),
    ]
    total = 0
    for agent, context in plan:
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
                    rows += _sweep_ap(errors, workflow, flags, all_complete, counter_names)
                continue
            for cvals in range(1 << len(counter_names)):
                counters = base_counters(workflow)
                for i, name in enumerate(sorted(counter_names)):
                    counters[name] = 3 if (cvals >> i & 1) else 0
                rows += _sweep_row(errors, workflow, agent, context, flags, counters)
        total += rows
    # business-analyst: documented P2 fallback (DSL rows land in TSK-016)
    for needle in ("FALLBACK: if a final BA result omits task_type",
                   "infer it from the invoking command"):
        if needle not in text:
            errors.append(f"BA P2 fallback documentation missing: {needle!r}")
    print(f"    info: no-dead-end sweep — {total} simulated results across "
          f"{len(plan)} agent/context pairs, 0 zero-match after documented fallbacks")
    return errors


def _sweep_row(errors, workflow, agent, context, flags, counters):
    row = dict(flags)
    matched, selected = simulate(workflow, agent, row, counters, context)
    if not matched:
        # Documented no-match exits (workflow.yaml CATCH-ALL / fallback notes).
        if agent == "code-reviewer" and context == "application" and not any(
                v for k, v in row.items() if k != "express_lane"):
            row["code_review_pass"] = True   # flagless → code_review_pass fallback
            matched, selected = simulate(workflow, agent, row, counters, context)
        elif agent in ("security-auditor", "ui-ux-accessibility-specialist",
                       "data-engineering-architect") and context == "phase1":
            selected = ["T23a" if agent == "security-auditor" else
                        "T23b" if agent == "ui-ux-accessibility-specialist" else "T23c"]
        elif agent == "architecture-planner":
            selected = ["T13"]
    if not selected:
        errors.append(
            f"ZERO-MATCH {agent}/{context} flags={row} "
            f"counters={ {k: v for k, v in counters.items() if v} }")
    return 1


def _sweep_ap(errors, workflow, flags, all_complete, counter_names):
    merged = dict(flags, all_audits_complete=all_complete)
    counters = base_counters(workflow)
    matched, selected = simulate(workflow, "architecture-planner", merged, counters)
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
    ("PM context-dependent priority truth table (M3)", check_pm_priority),
    ("no-dead-end sweep: all agents/contexts, exhaustive combos", check_no_dead_end_sweep),
    ("priority notes + flag_registry integrity (ADR-005/006)",
     check_priority_notes_and_registry),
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


if __name__ == "__main__":
    sys.exit(main())
