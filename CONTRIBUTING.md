# Contributing to DocShort AI

Thank you for your interest in contributing. This document covers the contribution workflow, conventions, and standards.

---

## Code of Conduct

This project adheres to a [Code of Conduct](CODE_OF_CONDUCT.md). By participating, you are expected to uphold it.

---

## Getting Started

1. Read the [README](README.md) and [ARCHITECTURE](ARCHITECTURE.md) for context.
2. Check [TASK_QUEUE.md](TASK_QUEUE.md) for open tasks.
3. Set up your development environment (see [engineering/DEV_SETUP.md](engineering/DEV_SETUP.md)).
4. Fork the repository and create a feature branch.

---

## Branch Strategy

| Branch | Purpose |
|---|---|
| `master` | Production-ready, released code |
| `develop` | Reserved integration branch (planned, not active) |
| `feature/<name>` | Individual feature work |
| `fix/<name>` | Bug fixes |
| `docs/<name>` | Documentation changes |
| `chore/<name>` | Tooling, CI, config changes |

Branches merge into `master` (the only long-lived branch). `develop` is reserved for a
future integration branch and is not active yet.

> **Release Freeze:** when the repository is under a release freeze
> (`docs/releases/RELEASE_FREEZE.md`), only critical bug fixes, documentation fixes,
> regression fixes, security fixes, and release-blocking packaging changes are accepted.

---

## Commit Messages

Use conventional commits:

```
<type>(<scope>): <description>

[optional body]
```

**Types:** `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `perf`, `style`

**Examples:**
- `feat(cli): add --prompt flag for script generation`
- `fix(renderer): correct frame offset in ken-burns interpolation`
- `docs(architecture): update module dependency diagram`

---

## Pull Request Process

1. Create a PR from your branch into `master`.
2. Fill out the [PR template](.github/PULL_REQUEST_TEMPLATE.md).
3. Ensure all CI checks pass (lint, typecheck, tests).
4. Request review from at least one maintainer.
5. Squash-merge on approval.

---

## Development Workflow

### Language-Specific

- **Python:** Use `ruff` for linting and formatting. Run `pre-commit` before committing.
- **Rust:** Run `cargo fmt` and `cargo clippy`. All warnings must be resolved.
- **C++:** *(reserved — stub code only; see ADR-004)* Follow the C++ style guide in [engineering/CONVENTIONS.md](engineering/CONVENTIONS.md) if working on reference stubs.

### Testing

- **Python:** `pytest` with `pytest-asyncio`. Tests live in `src/tests/`.
- **Rust:** `cargo test`. Integration tests use golden-file comparison. Architecture compliance tests enforce no `unsafe`/`unwrap()` in production code.
- **C++:** *(reserved — no tests exist; see ADR-004)*

### Pre-Commit

Install pre-commit hooks:

```bash
pip install pre-commit
pre-commit install
```

All hooks must pass before pushing.

---

## Code Review Standards

- Every PR must be reviewed by at least one maintainer.
- API changes require documentation updates.
- AITL schema changes require spec and schema document updates.
- Performance-sensitive changes should include benchmarks.

---

## Release Process

See [engineering/RELEASE_PROCESS.md](engineering/RELEASE_PROCESS.md).

---

## Questions

Open a [Discussion](https://github.com/shivamjawanjal/DocShort/discussions) or file an [Issue](https://github.com/shivamjawanjal/DocShort/issues).
