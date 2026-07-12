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
- All dependencies are pinned to specific versions in `pyproject.toml` and `Cargo.toml`.
- The Rust renderer uses safe Rust except for documented FFI calls to C++ libraries.
- C++ code follows RAII patterns — no manual memory management outside of documented FFI boundaries.
- AITL documents are validated against a schema before any processing.
