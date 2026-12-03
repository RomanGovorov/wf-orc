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

    mentions("skills/orchestrate/SKILL.md", "research-diagnose", "research:diagnose")
    mentions("README.md", "research-diagnose", "research:diagnose")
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
        slash = "/wf-orc:" + path.stem.replace("-", ":")
        if slash not in readme:
            errors.append(f"README.md does not enumerate {slash}")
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


def evaluate_condition(condition, flags, doc_iter):
    """Evaluate a condition string against PM result flags + simulated state."""

    def resolve(name):
        if name == "documentation_iteration":
            return doc_iter
        return bool(flags.get(name, False))

    return bool(_ConditionParser(_tokenize(condition), resolve).parse())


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
    ("diagnose presence across surfaces (M1/M3)", check_diagnose),
    ("workflow.yaml structure + header map coverage", check_workflow_structure),
    ("PM terminal truth table, 8 rows (M2)", check_pm_contract),
    ("cross-surface counts (agents/skills)", check_counts),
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


if __name__ == "__main__":
    sys.exit(main())
