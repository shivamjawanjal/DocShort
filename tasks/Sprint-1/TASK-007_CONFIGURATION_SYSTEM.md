# TASK-007: Configuration System Specification

## 1. Task Metadata

| Field | Value |
|---|---|
| **Task ID** | `TASK-007` |
| **Sprint** | Sprint-1 |
| **Priority** | High |
| **Status** | DONE |
| **Owner** | Principal Software Architect |
| **Dependencies** | *None* |
| **Estimated Complexity** | Medium |

---

## 2. Executive Summary

This task delivers the core Configuration System for DocShort AI. It manages the configuration lifecycle by loading defaults from a packaged YAML file, recursively merging user and project configuration overrides (YAML/JSON), parsing and coercing environment variable overrides, applying runtime/CLI configuration adjustments, and validating the consolidated options against Pydantic models. The system outputs a validated, thread-safe, immutable (frozen) root configuration instance.

---

## 3. Background

DocShort AI is a local-first documentary short generator. It requires a unified, robust, and extensible configuration system that enables users to control resolution, video/audio encoding parameters, AI model endpoints, and cache locations without changing application source code. The configuration system enforces product constraints (e.g. even height/width pixel limits, supported documentary tone keywords, and frame rate presets) at the boundary of application startup.

---

## 4. Business Goal

Provides creators and developers with intuitive configuration settings (such as target video duration, narrative tones, rendering frame rates, and API endpoints) to tune video generation quality and costs without requiring manual code modifications.

---

## 5. Technical Goal

Establish a type-safe, validated, layered, and thread-safe (frozen) configuration hierarchy. It intercepts invalid parameters immediately at application startup, providing actionable error reports, and manages variable overrides securely via environment variables and CLI overrides.

---

## 6. Current State

Before the implementation of this task, the application lacked a centralized configuration loader. Settings were either hardcoded, spread across informal files, or unvalidated. There was no capability to deep-merge layers or capture type errors before pipeline execution.

---

## 7. Problem Statement

Without a central validated configuration system, DocShort AI runs the risk of mid-pipeline runtime crashes (e.g. due to odd video dimensions, invalid frame rate presets, or missing API keys). A flexible mechanism is needed to load configurations from files and environment variables, merging them in a deterministic order of precedence, and casting/validating them against a strict typing schema.

---

## 8. Scope

- **Defaults Definition:** Packaged `defaults.yaml` containing base project settings.
- **YAML/JSON Loading:** Functions to parse YAML (`.yaml`, `.yml`) and JSON (`.json`) files.
- **Deep Dictionary Merging:** Recursive utility to merge dictionaries where values from higher priority sources override base maps, and lists are replaced entirely.
- **Environment Variable Overrides:** Parser looking for the `DOCSHORT__` prefix, mapping double underscores (`__`) to hierarchical structures (e.g., `DOCSHORT__AI__API_KEY` maps to `ai.api_key`).
- **Type Coercion:** Auto-conversion of environment strings to primitive types (`int`, `bool`, `list`).
- **Validation Models:** Immutable Pydantic models with field constraints (range checks, even dimensions, supported enums).
- **Global Config Manager:** A state manager (`ConfigManager`) coordinating the lifecycle and exposing the frozen configuration.
- **Custom Exceptions:** Domain-specific exceptions indicating missing files, parsing errors, type mismatches, or validation failures.

---

## 9. Out of Scope

- **File Monitoring / Hot Reloading:** Automatically reloading configurations while the pipeline is executing is not supported in Sprint-1.
- **Config Serialization Write-back:** Exporting modified runtime configurations back to files.
- **Plugin Custom Schemas:** Validation of dynamic plugin configurations (managed under TASK-013).

---

## 10. Repository Files to Read

| File | Reason |
|---|---|
| [models.py](file:///d:/DocShort.v1/src/docshort/config/models.py) | Defines the Pydantic classes and custom validation rules |
| [loader.py](file:///d:/DocShort.v1/src/docshort/config/loader.py) | Defines file loading and deep merging methods |
| [manager.py](file:///d:/DocShort.v1/src/docshort/config/manager.py) | Defines the ConfigManager coordinating the layers |
| [environment.py](file:///d:/DocShort.v1/src/docshort/config/environment.py) | Handles environment variable mapping and type coercion |
| [exceptions.py](file:///d:/DocShort.v1/src/docshort/config/exceptions.py) | Declares the configuration exception hierarchy |
| [schema.py](file:///d:/DocShort.v1/src/docshort/config/schema.py) | Converts validation errors and wraps Pydantic validation |
| [defaults.yaml](file:///d:/DocShort.v1/src/docshort/config/defaults.yaml) | Bundled base configurations |

---

## 11. Existing Code Analysis

The configuration code is located inside `src/docshort/config/`. It leverages Pydantic (v2) for models. The `Config` class is configured as `frozen=True` (under `model_config`) which enforces runtime immutability. Type metadata is read from Pydantic annotations to perform type coercion on string environment variables.

---

## 12. Architecture References

| Reference | Relevance |
|---|---|
| [ARCHITECTURE.md](file:///d:/DocShort.v1/ARCHITECTURE.md) | Maps the configuration module in the Python layer |
| [SYSTEM_LIFECYCLE.md](file:///d:/DocShort.v1/SYSTEM_LIFECYCLE.md) | Specifies config loading sequence and startup validation tables |

---

## 13. Functional Requirements

1. **FR-1 (Default Packaged Settings):** The system must load defaults from `defaults.yaml` packaged inside the module directory using `importlib.resources`.
2. **FR-2 (File Parsing):** Supports reading JSON and YAML formats. Suffixes `.yaml` and `.yml` must trigger YAML parsing; `.json` must trigger JSON parsing.
3. **FR-3 (Deep Merge Precedence):** The configuration must be resolved by merging layers in the following order of precedence (lowest to highest):
   1. Defaults (packaged `defaults.yaml`)
   2. User config file (optional, via `--config`)
   3. Project config file (optional, via local `docshort.yaml`)
   4. Environment variables (`DOCSHORT__*`)
   5. CLI overrides (from argument parser)
   6. Runtime overrides (programmatic, highest)
4. **FR-4 (Hierarchical Environment Variables):** Map environment variables starting with `DOCSHORT__` into nested structures using double underscores (`__`) as delimiters.
5. **FR-5 (Type Coercion):** Inspect configuration schemas to coerce environment strings:
   - Integers parsed from numerical strings.
   - Booleans parsed from `true`, `false`, `1`, `0`, `yes`, `no` (case-insensitive).
   - Lists parsed from JSON list strings or comma-separated lists.
6. **FR-6 (Pydantic Constraints Validation):** Enforce:
   - `project.duration`: Integer between 15 and 3600 seconds.
   - `project.default_tone`: Must be one of `educational`, `cinematic`, `archival`, `fast-paced`, or `minimalist`.
   - `render.fps`: Must be one of `24`, `25`, `30`, `48`, `50`, or `60`.
   - `render.resolution.width` & `height`: Positive integers, even numbers, up to `7680` and `4320` respectively.
   - `render.video_codec`: Must be one of `h264`, `h265`, `hevc`, or `av1`.
   - `render.audio_codec`: Must be one of `aac`, `mp3`, `opus`, or `flac`.
   - `render.quality`: Must be one of `draft`, `low`, `medium`, `high`, or `production`.
   - `logging.level`: Must be one of `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `FATAL`.
   - `cache.max_disk_size_mb`: Integer between 50 and 100,000.
7. **FR-7 (Immutability):** The output `Config` object must be frozen at runtime, raising errors on property modification attempts.

---

## 14. Non-Functional Requirements

1. **NFR-1 (Thread Safety):** Once initialized, configuration properties must be read-only and thread-safe.
2. **NFR-2 (Startup Latency):** Loading, merging, and validating configuration options must execute in less than 50 milliseconds.
3. **NFR-3 (Observability & Diagnostics):** Configuration validation failures must throw a `ConfigValidationError` specifying the invalid field path and source.

---

## 15. Public API Requirements

### 15.1 Functions

#### `load_config_file(path: str | Path) -> dict[str, Any]`
*   **Purpose:** Loads and parses a config file.
*   **Raises:**
    *   `ConfigFileNotFoundError`: If the file path does not exist.
    *   `ConfigParseError`: If parser fails or the root is not a dictionary mapping.

#### `merge_dicts(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]`
*   **Purpose:** Deep-merges dictionaries recursively.

#### `load_env_overrides() -> dict[str, Any]`
*   **Purpose:** Discovers, coerses, and nests `DOCSHORT__` env variables.

#### `validate_and_build(raw: dict[str, Any], source: str = "<unknown>") -> Config`
*   **Purpose:** Validates a raw dictionary and returns a typed, frozen `Config` instance.
*   **Raises:** `ConfigValidationError` on failures.

---

### 15.2 Classes

#### `ConfigManager`
Stateful manager coordinating configuration assembly.

*   **Properties:**
    *   `config -> Config`: Returns the currently active frozen configuration. Raises `RuntimeError` if not loaded.
*   **Methods:**
    *   `load(user_config_path: Optional[str | Path] = None, project_config_path: Optional[str | Path] = None, cli_overrides: Optional[dict[str, Any]] = None, runtime_overrides: Optional[dict[str, Any]] = None) -> Config`: Orchestrates the layered merging order, validates, and stores the configuration object.

---

## 16. Internal Module Design

```mermaid
classDiagram
    class ConfigManager {
        -_config: Config
        +config: Config
        +load(user_config_path, project_config_path, cli_overrides, runtime_overrides) Config
    }
    class Config {
        +project: ProjectConfig
        +ai: AIConfig
        +assets: AssetConfig
        +render: RenderConfig
        +logging: LoggingConfig
        +cache: CacheConfig
    }
    class ProjectConfig {
        +duration: int
        +default_tone: str
        +output_dir: str
    }
    class RenderConfig {
        +fps: int
        +resolution: Resolution
        +video_codec: str
        +audio_codec: str
        +quality: str
    }
    class Resolution {
        +width: int
        +height: int
    }
    ConfigManager --> Config
    Config --> ProjectConfig
    Config --> RenderConfig
    RenderConfig --> Resolution
```

---

## 17. Directory Structure

```
src/docshort/
  config/
    __init__.py
    defaults.py
    defaults.yaml
    environment.py
    exceptions.py
    loader.py
    manager.py
    models.py
    schema.py
tests/
  test_config.py
```

---

## 18. Error Handling Strategy

An explicit hierarchy of custom configuration exceptions is defined:
- `ConfigError` (Base)
  - `ConfigFileNotFoundError`: Raised when user or project config paths are missing.
  - `ConfigParseError`: Raised when file contents are not valid JSON/YAML.
  - `ConfigValidationError`: Raised when properties violate Pydantic types, constraints, or custom field validators.
  - `ConfigMergeError`: Raised when dictionary layers fail to merge.
  - `ConfigTypeError`: Raised on type assertion failures.

---

## 19. Logging Requirements

The loading lifecycle must write to logs at appropriate levels:
- `DEBUG`: Logs nested dictionaries returned from each layer (defaults, files, env, overrides) during execution.
- `INFO`: Logs successful configuration initialization, indicating custom config files loaded.
- `ERROR`: Logs detailed validation exception messages.

---

## 20. Configuration Requirements

The configuration system itself holds the default values mapped within [defaults.yaml](file:///d:/DocShort.v1/src/docshort/config/defaults.yaml).

---

## 21. Security Considerations

- **Secrets Sanitization:** The API Key configuration `ai.api_key` must be loaded securely via environment variables (`DOCSHORT__AI__API_KEY`) or CLI overrides, and must not be written out in clear text within runtime print logs.
- **Path Sanitization:** When loading user/project files, path resolutions must avoid absolute path traversal exploits outside permitted boundaries.

---

## 22. Performance Requirements

- **Startup Execution:** Total loading and validation sequence must complete in `< 50ms`.
- **Memory Footprint:** The configuration module must retain a memory overhead of `< 1MB` at runtime.

---

## 23. Testing Requirements

- **Model Unit Tests:** Verify valid/invalid constraints on `ProjectConfig`, `RenderConfig` (even resolution sizes, valid frame rate values), and tone settings.
- **File Loaders Tests:** Verify successful loading of YAML/JSON, and verify that `ConfigFileNotFoundError` and `ConfigParseError` are raised on missing/corrupt targets.
- **Deep Merge Tests:** Verify layered precedence order and dictionary merging logic.
- **Environment Overrides Tests:** Mock env maps and verify type coercion logic for `int`, `bool`, and `list` structures.
- **Validation Schema Tests:** Assert that validation failures safely propagate field paths.

---

## 24. Documentation Requirements

- **MODULES.md:** Map the public APIs of the config system.
- **CHANGELOG.md:** Note the version configuration definitions.
- **SESSION_LOG.md:** Log changes completed.

---

## 25. Acceptance Criteria

1. **AC-1:** Loading config with an empty override dictionary returns a Config object populated with values matching `defaults.yaml`.
2. **AC-2:** Passing a config file with invalid YAML format raises `ConfigParseError`.
3. **AC-3:** Passing an odd dimension for rendering width/height (e.g. 1921) raises a `ConfigValidationError` indicating the validation failure.
4. **AC-4:** Defining environment variable overrides (e.g., `DOCSHORT__AI__MAX_RETRIES=5`) successfully overrides defaults, coercing the string input to `5` (int).
5. **AC-5:** Setting an invalid logging level (e.g., `TRACE`) raises a `ConfigValidationError`.
6. **AC-6:** Attempting to alter properties on a resolved `Config` object (e.g. `cfg.project.duration = 50`) raises a `TypeError` due to the frozen config definition.

---

## 26. Deliverables

- `src/docshort/config/models.py`
- `src/docshort/config/loader.py`
- `src/docshort/config/manager.py`
- `src/docshort/config/environment.py`
- `src/docshort/config/exceptions.py`
- `src/docshort/config/schema.py`
- `src/docshort/config/defaults.yaml`
- `src/tests/test_config.py`

---

## 27. Definition of Done

- [x] All acceptance criteria met
- [x] All tests pass
- [x] Linting and type checking pass
- [x] Public API documented
- [x] CHANGELOG.md updated
- [x] MODULES.md updated
- [x] SESSION_LOG.md updated
- [x] Task spec status set to DONE

---

## 28. Self Review Checklist

- [x] All functional requirements implemented
- [x] All non-functional requirements addressed
- [x] Edge cases considered (empty inputs, boundary values, None)
- [x] Tests pass

---

## 29. Session Log Update Requirements

Before committing, add an entry to `docs/history/SESSION_LOG.md` using this format:

```markdown
### 2026-07-12: TASK-007 - Configuration System

- **Files created**: tasks/Sprint-1/TASK-007_CONFIGURATION_SYSTEM.md
- **Files modified**: None
- **Key decisions**: Created detailed engineering specification for the configuration system following the official template.
- **Status**: DONE
```

---

## 30. Suggested Commit Message

```
docs(config): create engineering specification for configuration system (TASK-007)

- Create Sprint-1/TASK-007_CONFIGURATION_SYSTEM.md from official template
- Detail architecture, models, merging precedence, and validation rules
```
