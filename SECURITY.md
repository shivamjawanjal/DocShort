# Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| >= 0.1.0 (dev) | Pre-release — no security guarantees |
| >= 1.0.0 (future) | Actively maintained |

## Reporting a Vulnerability

DocShort AI is an offline-first tool. Most security concerns are limited to:

- **API keys** (Grok, stock photo services) — stored in config files, never committed.
- **Third-party dependencies** — managed via standard package managers.
- **Malicious AITL documents** — AITL is JSON; the renderer parses it safely with serde.

If you discover a security vulnerability, please **do not** open a public issue. Instead, email the maintainers directly.

### What to include

- Description of the vulnerability
- Steps to reproduce
- Affected versions
- Potential impact

We will acknowledge receipt within 48 hours and provide a timeline for resolution.

## Security Practices

- No secrets in the repository. API keys are loaded from config files or environment variables.
- Dependencies are declared with minimum-version ranges in `pyproject.toml` and the
  `renderer/Cargo.toml` workspace; the Rust binary build is reproducible via the tracked
  `renderer/Cargo.lock`. `dependabot.yml` keeps the Python ecosystem up to date.
- The Rust renderer uses safe Rust with no `unsafe` code in production — FFmpeg operations use subprocesses, not FFI.
- AITL documents are validated against a schema before any processing.
