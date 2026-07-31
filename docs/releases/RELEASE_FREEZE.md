# Release Freeze — DocShort v0.1.0

**Effective:** 2026-07-31 (TASK-044, immediately after TASK-043 release readiness audit)
**Status:** ACTIVE until v0.1.0 ships and the tag is verified
**Scope:** `master` branch, repository-wide

## Purpose

DocShort is under Release Freeze for v0.1.0-rc1. The repository state is a release
candidate: 9,445 Python tests + ~2,900 Rust tests pass, all lint/format/type gates are
clean, and the release readiness audit scored 8.5/10.

From this point forward, **the default answer to any change is NO**. Changes are merged
only when they fall into an allowed category AND are justified against this document.

## Allowed

| Category | Examples | Required justification |
|---|---|---|
| Critical bug fixes | A bug that breaks the golden E2E pipeline, corrupts output, or loses data | Failing test reproduced first; fix + regression test |
| Documentation fixes | README, CHANGELOG, release notes, freeze rules, typo fixes | None beyond the fix itself |
| Regression fixes | A change that reverts a behavior regression vs. the v0.1.0 baseline (`docs/releases/v0.1.0-rc1.md` §3) | Failing test reproduced first |
| Security fixes | Vulnerabilities in dependencies or pipeline trust boundaries | CVE/repro + fix + test |
| Release-blocking packaging fixes | CI workflow, artifact naming, version metadata for the release itself | Only if the release fails validation |

## Explicitly Rejected

- New features (any PRD feature, new command, new provider, new effect)
- Architecture changes (module boundaries, cross-language wire format, ADR reversals)
- Refactoring without release impact (renames, restructuring, "cleanup" with no bug)
- Public API redesign (signature changes, removed exports, model field changes)
- Dependency replacement or upgrades (unless a security fix)

## Process

1. Every change requires a linked issue/TASK stating the category and justification.
2. Changes must pass the full gate suite before merge:
   - `ruff check src/docshort`, `ruff format --check`
   - `mypy src/docshort` (strict)
   - `pytest src/tests --ignore=src/tests/test_narration_kokoro_provider.py`
   - `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets`, `cargo test --workspace`
   - `python scripts/benchmark_gate.py` (for changes touching timing/planning code)
3. Any change to `src/docshort/timeline/serializer.py`, `renderer/crates/renderer-core`,
   or the IPC contract requires running `src/tests/test_golden_e2e.py` and a Release
   Manager sign-off.
4. The CHANGELOG is updated for every merged change (under `[0.1.0-rc1]` → new
   `[0.1.0-rc2]` section if the release re-spins).

## Freeze Exit

The freeze lifts when the v0.1.0 tag is published and the release workflow completes
successfully on all three platforms. A Release Manager explicitly declares the freeze
over; no change is exempt without that declaration.
