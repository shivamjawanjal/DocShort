# DocShort AI — Engineering Conventions

## Language Standards

| Language | Standard | Formatter | Linter |
|---|---|---|---|
| Python | 3.11+ | `ruff format` | `ruff check` |
| Rust | Edition 2024 | `rustfmt` | `clippy` |
| C++ | *(reserved — stub code only)* | `clang-format` | `clang-tidy` |
| CMake | 3.20+ | — | — |

## Python Conventions

- Type annotations required on all public functions.
- Use `asyncio` for I/O-bound operations. No threading.
- Use `dataclasses` or `pydantic` for data models.
- Module structure: a single class per module file, with pure functions in `_internal.py` or a `utils.py` companion.
- Import ordering: stdlib → third-party → local (separated by blank line).

## Rust Conventions

- All public items must have doc comments (`///`).
- Use `thiserror` for error types.
- Use `serde` for AITL deserialization.
- FFI functions must be `unsafe extern "C"` and documented with safety invariants.
- Use rayon for pixel-level parallelism; use `par_iter()` not `thread::spawn`.
- No panicking code in the rendering hot path. Use `Result` everywhere.
- FFmpeg operations use subprocess (`std::process::Command`), not FFI.

## C++ Conventions (Reserved — For Reference Stubs Only)

> C++ engine directories contain stub code only. No C++ compilation is required
> for standard development. See [ADR-004](../docs/adr/ADR-004-media-backend.md).

- RAII throughout. No raw `new`/`delete`.
- Use `std::vector` and `std::string`, not C arrays.
- C API functions receive/return opaque `void*` handles.
- No exceptions thrown across FFI boundary. Catch all exceptions internally.

## Naming

| Concept | Python | Rust | C++ |
|---|---|---|---|
| Files | `snake_case.py` | `snake_case.rs` | `snake_case.cpp` |
| Classes | `PascalCase` | `PascalCase` | `PascalCase` |
| Functions | `snake_case` | `snake_case` | `snake_case` |
| Constants | `UPPER_SNAKE` | `SCREAMING_SNAKE` | `kCamelCase` |
| Private | `_leading_underscore` | (no `pub`) | (unnamed namespace) |
| Tests | `test_<name>` | `#[test] fn <name>` | `TEST(Suite, Name)` |

## Testing

- Python: pytest with `pytest-asyncio`. Fixtures live in `conftest.py`.
- Rust: integration tests in `renderer/tests/`. Use golden-file comparison for render output.
- C++: *(reserved — no tests exist; see ADR-004)*

## Git

- Conventional commits. See [CONTRIBUTING.md](../CONTRIBUTING.md).
- Squash-merge PRs into `develop`.
- No force-pushing to `master` or `develop`.

## AITL

- Every stage validates its output AITL before writing.
- AITL documents are indented 2 spaces.
- Asset references use content-addressable keys.
