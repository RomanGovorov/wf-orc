# ADR-011 — Minimal push/PR CI gate (GitHub Actions) as an additive enforcement layer

**Status:** Accepted (2026-12-06, wave 8 / TSK-044, audit-15 M1/R2)
**Author:** architecture-planner
**Extends:** ADR-003 (smoke gate), ADR-010 (surface guards). New automation component; does not supersede any ADR. ADR-001…009 byte-unchanged.

## Context

Audit-15 M1/R2 (and AUDIT_CHECKLIST §5.4): no CI gate exists — `ls .github/workflows` → absent (`.github/` does not exist at all, PM-verified). Smoke, `bash -n`, and shellcheck are enforced only manually; a future push could land a regression without any automated check. `shellcheck` is NOT installed locally (`command -v shellcheck` → empty, PM-verified; wave-6 noted the same), and user preference forbids automatic `sudo` installs. The carried follow-up W4-CI (= W2/CI-gate, since wave 1) is absorbed by TSK-044.

## Decision

Create **`.github/workflows/ci.yml`** (NEW tracked surface) — a minimal gate on **push to main + pull_request**, single `ubuntu-latest` job:

1. `actions/checkout` + `actions/setup-python` — pinned to CURRENT STABLE MAJORS verified at implementation time (context7/web per project convention; no invented tags).
2. `pip install -r requirements.txt` (PyYAML>=6.0.1, CVE-2020-14343-justified pin).
3. `python3 tests/test_smoke.py` (full final suite, 26 checks after TSK-042/043).
4. `bash -n scripts/install_claude.sh scripts/uninstall_claude.sh`.
5. `shellcheck scripts/install_claude.sh scripts/uninstall_claude.sh` — **runner-provided** (ubuntu-latest preinstalls it; verify at implementation; if absent, an explicit `apt-get install` step IN THE WORKFLOW, never on the user's machine).

**Security binding (proportionate, no Phase-1 security audit — see W8.11):** `permissions: contents: read` (least privilege); NO secrets usage; NO `github.event.*` interpolation in `run:` blocks (script-injection-safe); official GitHub actions only; dependency install limited to `requirements.txt`. A `pull_request` from a fork runs untrusted code, but with a read-only token and no secrets the posture is standard-acceptable for a public extension repo.

**Scope discipline:** minimal gate ONLY — no matrix builds, no install-lifecycle fuzz, no live-registry tests, no token-budget jobs (R4 NOT authorized). Shellcheck findings in the scripts are recorded + dispositioned; fixing script style is OUT of scope unless trivially safe AND AP-approved; NO blanket disables.

**Verification without push:** `yaml.safe_load` validity + `actionlint` if available locally (do NOT install) + step-by-step local dry-run of the exact commands (smoke, `bash -n`; shellcheck via runner only). The first real CI run happens on the next AUTHORIZED push — the devops deploy runbook (TSK-047, W8-D1) MUST include a «verify CI green on first push» step.

## Options considered

- **No CI (status quo):** rejected — leaves M1/R2 open; peripheral regressions land unguarded.
- **Full CI (matrix + installer fuzz + live-registry + token-budget):** rejected — R4 NOT authorized this wave; scope creep («не раздувай» precedent); those remain follow-ups.
- **Local shellcheck install:** rejected — requires `sudo` (user preference: manual only); CI uses the runner binary; local env install stays a carried follow-up.
- **SHA-pinned actions:** optional hardening; major-tag pinning of official GitHub actions is acceptable for this minimal gate. SHA pinning = follow-up, not required this wave.
- **`workflow_dispatch`/schedule triggers:** not added — minimal push/PR scope per R2.

## Consequences

- A new external enforcement layer (GitHub Actions) complements the local smoke gate; local smoke remains primary. New dependency: GitHub Actions availability — acceptable, the gate is additive and does not block local development.
- `.github/` becomes a tracked surface → README tree entry + `docs/reference/FILE_STRUCTURE.md` note land at the TDW docs stage (wave-6 precedent: tree line in docs commit, NOT the CI commit); `RELEASE-0.6.13.md` records the gate.
- The CI commit is additive-only: no `scripts/`, `tests/`, `workflow.yaml` DSL, or manifest changes; smoke count unchanged by TSK-044.
- Devops stage (T67) reviews `ci.yml` as infrastructure; the W8-D1 runbook gains the CI-first-run verification step. Deploy itself stays DEFERRED (separate authorization).
- Security verification is routed to code-reviewer (application) + devops T67 (infrastructure) + CTE probes — proportionate to a ~30-line secret-free read-only gate; a Phase-1 security-auditor threat model would add no marginal protection (W8.11).
- Residual (honest): CI is unverified against a real runner until the first authorized push (local dry-run + YAML validity are the pre-push evidence); shellcheck script findings, if any, are dispositioned but not necessarily fixed this wave.
