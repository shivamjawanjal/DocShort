# Development Setup

## Prerequisites

| Tool | Version | Check |
|---|---|---|
| Python | 3.11+ | `python --version` |
| Rust | 1.75+ | `rustc --version` |
| CMake | 3.20+ | `cmake --version` |
| FFmpeg libraries | 6.0+ | `pkg-config --modversion libavcodec` (Linux) |
| C++ compiler | GCC 12+ / MSVC 2022+ / Clang 16+ | `g++ --version` |

## Setup

### 1. Clone

```bash
git clone https://github.com/shivamjawanjal/DocShort.git
cd DocShort
```

### 2. Python

```bash
python -m venv .venv
source .venv/bin/activate   # Linux/Mac
.venv\Scripts\Activate.ps1  # Windows

pip install -e ".[dev]"
pre-commit install
```

### 3. Rust Renderer

```bash
cd renderer
cargo build --release
cd ..
```

### 4. C++ Engines

```bash
cmake -B build -S .
cmake --build build
```

### 5. Verify

```bash
# Verify configuration system loads and validates
python -c "from docshort.config import ConfigManager; m = ConfigManager(); cfg = m.load(); print(f'Config OK: {cfg.project.duration}s, {cfg.render.fps}fps')"

# Validate AITL samples (once CLI is implemented)
# docushort validate --input examples/aitl/sample_minimal.aitl.json
```

## IDE Setup

### VS Code

Workspace file at `.vscode/docshort.code-workspace` (create if missing).

Recommended extensions:
- Python: `charliermarsh.ruff`, `ms-python.mypy`
- Rust: `rust-lang.rust-analyzer`
- C++: `ms-vscode.cpptools`, `xaver.clang-format`

### PyCharm / IntelliJ

- Enable Ruff plugin
- Set Rust plugin
- Enable CLion for C++

## Testing

```bash
# All tests
pytest src/tests/ -v
cargo test --manifest-path renderer/Cargo.toml
ctest --test-dir build

# Watch mode (Python)
pytest src/tests/ --looponfail
```
