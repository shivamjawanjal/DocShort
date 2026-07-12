# Release Process

## Versioning

DocShort follows [Semantic Versioning 2.0](https://semver.org/):

- **MAJOR** — Breaking changes to AITL schema or CLI interface
- **MINOR** — New features, non-breaking additions
- **PATCH** — Bug fixes, performance improvements

Pre-release versions use `-alpha.N`, `-beta.N`, `-rc.N`.

## Release Cadence

| Phase | Cadence |
|---|---|
| MVP (v0.x) | As-needed sprint releases |
| v1.0 | Target: feature-complete, stable AITL, 30fps render |
| v1.x | Monthly minor releases |
| Patches | As-needed hotfixes |

## Release Checklist

1. **Freeze** `develop` branch. No new features.
2. **Create** release branch: `release/v<version>` from `develop`.
3. **Update** CHANGELOG.md with all changes since last release.
4. **Bump** version in:
   - `pyproject.toml`
   - `renderer/Cargo.toml`
   - `CURRENT_STATE.md`
5. **Run** full test suite (Python + Rust + C++).
6. **Run** golden-file render tests. Compare checksums.
7. **Tag** commit: `git tag -a v<version> -m "v<version>"`
8. **Merge** release branch into `master`.
9. **Build** release artifacts:
   - Python wheel: `pip wheel .`
   - Rust binary: `cargo build --release`
   - C++ shared libraries: `cmake --build build --config Release`
10. **Push** tag and artifacts to GitHub.
11. **Create** GitHub Release with auto-generated notes.
