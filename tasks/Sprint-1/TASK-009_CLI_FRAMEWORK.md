# TASK-009: CLI Framework Specification

## 1. Task Metadata

| Field | Value |
|---|---|
| **Task ID** | `TASK-009` |
| **Sprint** | Sprint-1 |
| **Priority** | High |
| **Status** | READY |
| **Owner** | Principal Software Architect |
| **Dependencies** | `TASK-007`, `TASK-008` |
| **Estimated Complexity** | Large |

---

## 2. Executive Summary

This task defines the design and implementation contract for the DocShort CLI Framework. The CLI is the primary user-facing tool and automation harness for the DocShort documentary generator. It is designed using `Typer` and `Rich` to provide a developer experience comparable to `Git`, `Cargo`, or `uv`. It integrates configuration resolution (TASK-007) and logging telemetry (TASK-008), supporting colored interactive terminal sessions, a dry-run execution engine, a quiet telemetry filter, a centralized progress manager, and clean JSON outputs for CI/CD scripting pipelines.

---

## 2.1 CLI Philosophy

The design of the DocShort CLI is governed by the following core architectural tenets:
1. **Canonical Interface:** The CLI is the single source of truth and public interface for all production capabilities. Every feature (rendering, validation, cache cleaning) must be exposing through the CLI.
2. **Decoupled Executables:** Internal Python modules and pipelines must not expose standalone run scripts; they are invoked exclusively via CLI commands or unit tests.
3. **Composability & Scriptability:** Commands must be easily pipeable and parseable. Deterministic exit codes and clean stdout/stderr routing are mandatory.
4. **Coexistence of Modalities:** Human-friendly display (colored terminals, spinners) and machine-friendly telemetry (JSON Lines, stdout redirection) must coexist seamlessly without interfering with one another.

---

## 3. Background

DocShort compiles documentary videos through discrete ML and rendering stages. The CLI framework orchestrates this timeline by parsing subcommands, loading configuration overrides, displaying progress bars, and piping exit codes. By utilizing `Typer`, we build a type-safe parser directly from Python type annotations while minimizing startup overhead.

---

## 4. Business Goal

Provides video editors, content creators, and automation scripts with a fast, intuitive command-line interface to bootstrap projects, validate script files, execute renders, clear local asset caches, and check system health.

---

## 5. Technical Goal

Establish a type-safe, extensible CLI command dispatcher with command-specific sub-parsers, standard exit codes, non-interactive environment fallback handlers, plugin hook subcommands, and auto-completion scripts.

---

## 6. Current State

Currently, the CLI does not exist in the repository (it is a placeholder or lack of implementation). Command routing, exit code standardization, progress display, and plugin loading are not implemented.

---

## 7. Problem Statement

Without a structured CLI command manager, users cannot launch rendering stages, manage local caches, inspect merged configurations, or run automated diagnostics. Lack of structured error handling and TTY detection degrades scripting robustness and breaks developer experience in terminal environments.

---

## 8. Scope

- **Command Parser Architecture:** Setup `Typer` main app and sub-apps.
- **Initial Commands:**
  - `docshort init`: Create directory structures and base configuration.
  - `docshort doctor`: Validate environment, system executables (FFmpeg), and FFI bindings.
  - `docshort config`: Inspect and modify active config values.
  - `docshort project`: Show project stage states and active metadata.
  - `docshort validate`: Validate `.aitl` syntax and asset schemas.
  - `docshort render`: Run sequential or stage-by-stage video rendering.
  - `docshort export`: Packaging, formats, and container exports.
  - `docshort cache`: Clear, status, or prune cached assets.
  - `docshort plugins`: Register, deregister, and list plugins.
  - `docshort version`: Display version, platforms, and bindings statuses.
  - `docshort help`: Command-scoped help information.
- **Global Options:** Support `--config`, `--project-dir`, `--verbose`, `--json`, `--dry-run`, `-q` / `--quiet`, and `--non-interactive`.
- **UX Styling:** Colored panels, styled error output, tables, and progress bars using `ProgressManager`.
- **Graceful SIGINT Handling:** Catch Ctrl+C and exit with status code `130`.

---

## 9. Out of Scope

- **GUI Interface:** Launching local browser interfaces (post-Sprint-1).
- **Batch Processing Controller:** CSV-based batch execution engine.

---

## 10. Repository Files to Read

| File | Reason |
|---|---|
| [manager.py](file:///d:/DocShort.v1/src/docshort/config/manager.py) | Check ConfigManager load inputs |
| [__init__.py](file:///d:/DocShort.v1/src/docshort/logging/__init__.py) | Confirm logging setup signatures |

---

## 11. Existing Code Analysis

The CLI module must load config using `ConfigManager` from `docshort.config`, setup logging using `setup_logging` from `docshort.logging`, and propagate verbosity overrides to `LoggingConfig` level properties.

---

## 12. Architecture References

| Reference | Relevance |
|---|---|
| [ARCHITECTURE.md](file:///d:/DocShort.v1/ARCHITECTURE.md) | Maps CLI as the foundation interface layer |
| [MODULES.md](file:///d:/DocShort.v1/MODULES.md) | Section 1 CLI API parameters |

---

## 13. Functional Requirements

1. **FR-1 (Command Dispatching):** Must route command calls to matching sub-parser handler functions using `Typer` decorators.
2. **FR-2 (Global Overrides):** Inject options `--config`, `--project-dir`, `--verbose`, `--json`, `--dry-run`, `-q`/`--quiet`, and `--non-interactive` globally.
3. **FR-3 (Config Integration):** Initialize `ConfigManager` using the `--config` flag and apply CLI parameters as runtime overrides.
4. **FR-4 (Logging Hydration):** Pass verbosity level overrides (derived from `--verbose` flag) to the logger setup routine.
5. **FR-5 ( doctor Diagnostics):** Check if `ffmpeg` executable is in the PATH, if ML keys are populated, and verify Rust library FFI capacity limits.
6. **FR-6 (AITL Validation):** Subcommand `validate` runs semantic validation on `.aitl` templates, outputting error locations in tabular layouts.
7. **FR-7 (JSON Outputs):** When `--json` is enabled, all stdout must write pure JSON structures (suppressing ANSI coloring and panels). If a command returns structured data, output must format exactly as defined in the **Machine-Readable Mode** schema.
8. **FR-8 (Progress Bars):** Use the centralized `ProgressManager` for rendering spinners during rendering, fall back to plain log lines if `--non-interactive`, `--quiet`, or in a non-TTY terminal.
9. **FR-9 (Plugin Autodiscovery):** Dynamically load plugins and register them as CLI subcommands if they implement the standard subcommand entrypoint hooks.
10. **FR-10 (Dry-Run Engine):** If `--dry-run` is passed, run config validations, check local project skeleton files, locate asset manifests, analyze timeline segments, and map the render pipelines without writing any output files or calling external API endpoints.
11. **FR-11 (Quiet Mode filtering):** When `-q` or `--quiet` is enabled, suppress console progress bars, informative output, and panels. Retain only stderr logs at `ERROR` level and status codes.
12. **FR-12 (Centralized Progress Manager):** Implement `ProgressManager` as a singleton abstraction. CLI commands must communicate task advancements through `ProgressManager` rather than invoking `rich` directly, enabling future adaptations to GUI/Web progress interfaces.

---

## 13.1 Machine-Readable Mode (`--json`)

Every command capable of returning structured information must output JSON payloads to stdout.

### Success Payload Schema
```json
{
  "status": "success",
  "command": "doctor",
  "data": {
    "cpu": true,
    "gpu": true,
    "ffmpeg": true,
    "python": true
  }
}
```

### Error Payload Schema
```json
{
  "status": "error",
  "command": "render",
  "error": {
    "code": "file_not_found",
    "message": "Script file movie.ds not found at target directory.",
    "exit_code": 2
  }
}
```

### Validation Payload Schema
```json
{
  "status": "invalid",
  "command": "validate",
  "errors": [
    {
      "line": 15,
      "character": 4,
      "rule": "invalid_segment_type",
      "message": "Caption segment is not permitted on track kind 'video'."
    }
  ]
}
```

### Automation & Integration Value
JSON mode acts as the API contract enabling:
- **AI Agents:** Intercepting structured parser outputs without needing custom text scrapers.
- **CI/CD / GitHub Actions:** Executing checks and validating builds directly using shell parsing wrappers like `jq`.
- **GUI Interfaces:** Invoking the CLI behind the scenes in IPC threads and using stdout streams directly for state updates.

---

## 13.2 Dry-Run Verification Pipeline

Passing `--dry-run` instructs the engine to perform full compile-time assertions. The pipeline executes sequentially through:

```mermaid
flowchart TD
    Config[1. Validate Config] --> Project[2. Assert Project Skeleton]
    Project --> Assets[3. Parse Asset Descriptors]
    Assets --> Timeline[4. Check Timeline Alignment]
    Timeline --> Render[5. Compile Pipeline Map]
```

No output files are written, and external provider calls are mocked.

---

## 14. Non-Functional Requirements

1. **NFR-1 (Startup Performance):** Executing `docshort --help` or `docshort version` must complete parsing and print in less than 50 milliseconds to keep interactions responsive.
2. **NFR-2 (TTY Color Detection):** Do not output ANSI escape colors if `sys.stdout.isatty()` is `False` or if `--non-interactive` is passed, ensuring clean redirect piping to files.
3. **NFR-3 (Exit Code Compliance):** Adhere to standard exit codes:
   - `0`: Success
   - `1`: User/Parameter Error
   - `2`: Resource/Dependency Error
   - `3`: Compilation/Runtime Error
   - `4`: Internal Exception
   - `130`: SIGINT / Keyboard Interrupt

---

## 15. Public API Requirements

### 15.1 Subcommand Interface CLI Specs

```bash
# docshort init
docshort init [<path>] [--template <str>] [--force]

# docshort doctor
docshort doctor [--fix]

# docshort config
docshort config show
docshort config set <key> <value>

# docshort project
docshort project status
docshort project clean

# docshort validate
docshort validate <file_path>

# docshort render
docshort render <file_path> [--stage <str>] [--resume]

# docshort export
docshort export <output_path> [--format <str>] [--resolution <str>]

# docshort cache
docshort cache status
docshort cache clear [--force]

# docshort plugins
docshort plugins list
docshort plugins register <path>

# docshort version
docshort version

# docshort help
docshort help [<command>]

# docshort dev (Developer Namespace - hidden from normal help output)
docshort dev benchmark [<stage>]
docshort dev debug-ffi
```

---

### 15.2 Command Metadata Specification

Every command registered in the framework must define a structured metadata payload:

| Metadata Field | Type | Description |
|---|---|---|
| **Name** | `str` | Subcommand key (e.g. `render`). |
| **Description** | `str` | Short command usage line. |
| **Aliases** | `list[str]` | Alternative flags (e.g. `['run', 'r']`). |
| **Category** | `str` | Group namespace (e.g. `Core`, `System`). |
| **Stable** | `bool` | True if stable API, False if experimental. |
| **Requires GPU** | `bool` | Triggers hardware checks before run. |
| **Requires FFmpeg** | `bool` | Halts execution if ffmpeg is missing. |
| **Requires Internet** | `bool` | Skips assets lookup if offline. |
| **Required Project** | `bool` | True if project workspace must exist. |
| **Output Type** | `str` | Plain text, tabular, or file output. |

#### Architectural Value
- **GUI Generation:** Allows client wrappers to build setting menus and panels dynamically based on categories.
- **AI Command Discovery:** Serves as a direct schema that LLM agents can query to learn CLI capability.
- **Dynamic Help & Documentation:** Automates help generation pipelines.

---

### 15.3 Developer Namespace (`docshort dev`)

An internal namespace reserved for utility and testing scripts. Subcommands under `docshort dev` are hidden from standard help menus and user-facing documents.
- **Scope:** Benchmarks, FFI diagnostics, manual pipeline overrides, and experimental features.

---

### 15.4 Reserved Future Namespaces

To maintain command-line stability and prevent namespace collisions as features mature, the following keywords are reserved. No implementation is defined for Sprint-1:
- `docshort ai` (Model integrations)
- `docshort assets` (Asset downloads and queries)
- `docshort timeline` (Visual track editing)
- `docshort benchmark` (Performance assertions)
- `docshort telemetry` (Process reporting)
- `docshort diagnose` (Verification routines)
- `docshort profile` (CPU/GPU allocation metrics)
- `docshort repair` (Asset corruption fixing)
- `docshort upgrade` (Automatic schema updates)

---

## 16. Internal Module Design

```mermaid
classDiagram
    class CLIApp {
        +app: Typer
        +main()
    }
    class CommandRegistry {
        +register_subcommand(Typer)
        +discover_plugins()
    }
    class ProgressManager {
        +add_task(str)
        +update_task(id, advance)
        +adapt_to_gui()
    }
    class DiagnosticEngine {
        +check_ffmpeg() bool
        +check_ml_keys() bool
        +check_rust_ffi() bool
    }
    CLIApp --> CommandRegistry
    CLIApp --> DiagnosticEngine
    CLIApp --> ProgressManager
```

- **Purpose of `docshort.cli`:** Initialize the root Typer router, handle global configurations/logging, catch exceptions, and format stderr returns.
- **Key Modules:**
  - `commands/`: Sub-controllers for each command structure.
  - `utils/`: Central progress manager abstractions, spinners, and TTY checks.
  - `plugin_loader/`: Dyn-imports plugins from directories.

---

## 17. Directory Structure

```
src/docshort/
  cli/
    __init__.py
    main.py
    progress.py
    plugin_loader.py
    commands/
      __init__.py
      init_cmd.py
      doctor_cmd.py
      config_cmd.py
      project_cmd.py
      validate_cmd.py
      render_cmd.py
      export_cmd.py
      cache_cmd.py
      plugins_cmd.py
      version_cmd.py
      dev_cmd.py
tests/
  test_cli.py
```

---

## 18. Error Handling Strategy

1. Wrap the root `main()` execution entry point in a catch block for:
   - `KeyboardInterrupt`: Print `\nOperation cancelled` and exit with `130`.
   - `ConfigError`: Format exception parameters cleanly to stderr using a red panel, exiting with `1`.
   - `FileNotFoundError` / `PermissionError`: Exit with code `2`.
   - Any unhandled `Exception`: Render traceback if debug/verbose is set, write fallback logs, and exit with `4`.

---

## 19. Logging Requirements

- CLI startup parameters logged at `DEBUG` level.
- Command execution statuses and exit conditions logged at `INFO`/`SUCCESS`.
- Progress reporting states written to standard logging at `INFO` to populate file logs while Rich console takes care of UI prints.

---

## 20. Configuration Requirements

The CLI framework uses configuration layers resolved by `ConfigManager` to set verbosity levels, execution bounds, and target file dumps.

---

## 21. Security Considerations

- **API Keys Scrutiny:** `docshort doctor` prints masked representations of keys (e.g. `sk-...1234`) instead of printing secret tokens.
- **Safe Path Resolves:** Ensure all inputs targeting project paths or export files are resolved within safe directories, checking traversal signatures.

---

## 22. Performance Requirements

- **Lazy Import Optimization:** Heavy external libraries (like `torch`, `whisper`, `numpy`) must be lazy-imported inside subcommand executors, keeping the main CLI routing module lightweight to maintain the <50ms startup budget.

---

## 23. Testing Requirements

- **CliRunner Assertions:** Verify correct exit codes, stdout format matches (plain vs. JSON), command parser routing, and help screen layouts.
- **Plugin Loading Test:** Mock local plugins to test register subcommand dispatching.
- **Graceful interrupt test:** Simulate `KeyboardInterrupt` inside execution flows.

---

## 24. Documentation Requirements

- **MODULES.md:** Specify command options.
- **README.md:** Show CLI usage examples.
- **CHANGELOG.md:** Note CLI launch release.

---

## 25. Acceptance Criteria

1. **AC-1:** Executing `docshort --version` prints current version details and exits with `0`.
2. **AC-2:** Running `docshort doctor` successfully checks for `ffmpeg` and local dependencies.
3. **AC-3:** Passing `--json` format to commands outputs pure, parseable JSON lines to stdout.
4. **AC-4:** Pressing `Ctrl+C` during an active command exits with status code `130`.
5. **AC-5:** Running `docshort` with invalid commands or arguments prints help layout and exits with `1`.
6. **AC-6:** Autodiscovered local plugins are successfully mounted as command options.
7. **AC-7:** CLI startup execution runs in under 50ms.
8. **AC-8:** Running a command with `--dry-run` executes parsing and asserts pipeline layout without creating output files.
9. **AC-9:** Enabling `-q` or `--quiet` suppresses console spinner panels, printing only error exceptions and returning the correct exit code.

---

## 26. Deliverables

- `src/docshort/cli/__init__.py`
- `src/docshort/cli/main.py`
- `src/docshort/cli/progress.py`
- `src/docshort/cli/plugin_loader.py`
- `src/docshort/cli/commands/`
- `src/tests/test_cli.py`

---

## 27. Definition of Done

- [ ] All acceptance criteria met
- [ ] All tests pass
- [ ] Linting and type checking pass
- [ ] Public API documented
- [ ] CHANGELOG.md updated
- [ ] MODULES.md updated
- [ ] SESSION_LOG.md updated
- [ ] Task spec status set to DONE

---

## 28. Self Review Checklist

- [ ] All functional requirements implemented
- [ ] All non-functional requirements addressed
- [ ] Edge cases considered
- [ ] Tests pass

---

## 29. Session Log Update Requirements

Add session log details under new Session block in `docs/history/SESSION_LOG.md`.

---

## 30. Suggested Commit Message

```
docs(cli): create engineering specification for CLI framework (TASK-009)

- Create Sprint-1/TASK-009_CLI_FRAMEWORK.md from template
- Outline init, doctor, config, project, validate, render, cache, and plugin commands
- Define global options, lazy loading, exit codes, and shell completion
```
