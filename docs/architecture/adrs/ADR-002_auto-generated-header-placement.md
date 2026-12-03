# ADR-002 — AUTO-GENERATED comment placed after command frontmatter

**Date:** 2026-12-03 | **Status:** Accepted | **Task:** TSK-001 (finding M4)

## Context

`scripts/generate_all.py` prepended the AUTO-GENERATED HTML comment to every generated file. Qwen Code's `parseMarkdownCommand` matches frontmatter with `/^---\n(?:([\s\S]*?)\n)?---(?:\n|$)([\s\S]*)$/` against content normalized only for BOM/CRLF — HTML comments are not stripped. With the comment first, all 4 wf-orc commands lost their `description` in the slash-command registry and the comment leaked into the prompt (commands still worked: prompt = full content). Verified against installed bundle sources (`chunk-J4AI3XCF.js`, `chunk-DBRQGEEI.js`).

## Options considered

1. **Strip the comment from command output entirely.** Rejected: loses the "do not hand-edit" signal that prevents drift — the exact failure class this audit fixes.
2. **Move the comment inside the frontmatter as a YAML comment.** Rejected: pollutes the parsed frontmatter block; parser edge cases (`---` boundaries) riskier than a body comment.
3. **Conditional placement: after the frontmatter block when present, prepended otherwise.** CHOSEN. One regex (`\A---\n.*?\n---(?=\n|$)`, DOTALL) in a new `insert_auto_generated_header()`; command files get frontmatter at byte 0 with the comment below; GEMINI.md/AGENTS.md (no frontmatter — context files loaded as raw text, comment-first proven working) keep the legacy layout byte-for-byte.

## Decision

Generator inserts the header after frontmatter for frontmatter-bearing content; prepend path unchanged for the rest. Templates are not modified for M4; all 4 commands regenerate with the new layout.

## Consequences

- Qwen command descriptions restored; Claude Code (same frontmatter-first convention, flattened copies via `install_claude.sh`) benefits without script changes.
- Expected diff: all 4 command files change (comment relocation) — mechanical, review by layout.
- GEMINI ≡ AGENTS invariant untouched; idempotency preserved (generator always reads templates, never its own output).
- Guarded permanently by smoke-test check 3 (`^---\n` + non-empty description + comment not before frontmatter).
