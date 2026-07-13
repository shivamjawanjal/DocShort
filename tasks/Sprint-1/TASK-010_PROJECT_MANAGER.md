# TASK-010: Project Manager Architecture Specification

## 1. Task Metadata

| Field | Value |
|---|---|
| **Task ID** | `TASK-010` |
| **Sprint** | Sprint-1 |
| **Priority** | High |
| **Status** | READY |
| **Owner** | Principal Software Architect |
| **Dependencies** | `TASK-007` (Configuration), `TASK-008` (Logging), `TASK-009` (CLI) |
| **Estimated Complexity** | Large |

---

## 2. Executive Summary

This task delivers the Project Manager for DocShort AI — the single source of truth for every local project workspace. The Project Manager governs the full project lifecycle (create, open, validate, save, upgrade, close), enforces structured directory layouts, validates `project.yaml` metadata against Pydantic models, provides safe path resolution within project boundaries, maintains checkpoint state for crash recovery, and supports atomic metadata writes to prevent corruption. Every subsystem (Assets, AI, Timeline, Renderer, Plugins, Workflow, Exporter) depends on this module for path resolution and state tracking.

---

## 3. Background

DocShort AI compiles documentary shorts through multiple discrete processing stages (scripting, narration, asset selection, timeline generation, rendering). Each stage produces intermediate artifacts that must be tracked, validated, and resolved by downstream stages. Without a central Project Manager, modules write files directly to unstructured local pathways, causing name collisions, unchecked cache growth, untracked checkpoints, and data loss on mid-pipeline crashes.

The Project Manager fills this gap by providing a standardized, corruption-resistant workspace directory that all pipeline stages use as their single source of truth for file paths, state metadata, and checkpoint recovery data.

---

## 4. Business Goal

Provide users, editors, and automation clients with a structured, recoverable workspace for every documentary project. Users should be able to interrupt and resume a generation run, inspect intermediate artifacts, and trust that project metadata survives process crashes without corruption.

---

## 5. Technical Goal

Establish a robust, schema-validated Project Manager enforcing:
- **Path safety:** All asset references resolve inside the project root — no traversal attacks.
- **Atomic writes:** Metadata saves use temp-file-then-rename to prevent partial writes.
- **Checksum verification:** Registered assets carry SHA-256 hashes for corruption detection.
- **Version upgrades:** A migration pipeline handles schema evolution across DocShort versions.
- **Checkpoint recovery:** Pipeline stages write state hashes to enable resume-from-crash.

---

## 6. Current State

The `src/docshort/project/` package contains only an empty `__init__.py`. No project lifecycle logic exists. Subsystems currently have no unified mechanism for path resolution, artifact tracking, or state persistence.

---

## 7. Problem Statement

Without a central Project Manager:
- Pipeline modules scatter output files across the filesystem with no structured layout.
- Mid-pipeline crashes lose all intermediate work — there is no checkpoint recovery.
- Concurrent module writes can produce partial or corrupted `project.yaml` files.
- There is no mechanism to detect missing or corrupted assets before rendering begins.
- Path traversal attacks could allow modules to read/write outside the intended workspace.

---

## 8. Scope

- **Structured Directory Layout:** Define the complete workspace directory tree with mandatory and lazily-created directories.
- **`project.yaml` Schema:** Implement Pydantic validation for project metadata including UUIDs, SemVer, timestamps, asset indexes, checkpoint state, and workflow status.
- **Project Lifecycle Operations:** `create`, `open`, `save` (atomic), `validate`, `upgrade`, `close`, `project_info`, `resolve_path`, `discover_project`.
- **Atomic Save:** Write to a `.tmp` sibling file, then `os.replace()` to guarantee crash-safe metadata persistence.
- **Path Traversal Prevention:** All `resolve_path()` calls validate the resolved absolute path is a child of the project root.
- **Corruption Detection:** Checksum (SHA-256) verification for registered assets and stage checkpoints.
- **Version Upgrade Pipeline:** Routed migration functions transforming `project.yaml` between schema versions.
- **Checkpoint Metadata:** Pipeline stages record completion state and config hashes for resume support.
- **Integration Hooks:** `pre_save`, `post_save`, `on_create`, `on_close` callback slots for plugin and workflow integration.

---

## 9. Out of Scope

- **Cloud Synchronization:** Remote sync adapters, S3/SSH backends (Sprint 2+).
- **Collaborative Locking:** IPC file locks for concurrent multi-process writes.
- **GUI Project Browser:** The Project Manager provides the data layer only; a browser UI is the CLI/GUI module's responsibility.
- **Asset Downloading:** Fetching remote media files into assets/ is the Asset Manager's responsibility.
- **Pipeline Execution:** Running pipeline stages is the Workflow Engine's responsibility.
- **Project Archiving:** Zipping or packaging a project for distribution.
- **Project Diffing:** Comparing two project directories for changes.

---

## 10. Repository Files to Read

| File | Reason |
|---|---|
| `src/docshort/config/manager.py` | Understand `ConfigManager.load()` for integrating default settings into new projects |
| `src/docshort/config/models.py` | Inspect `ProjectConfig` for default settings that populate `project.yaml` |
| `src/docshort/config/schema.py` | Pattern for Pydantic validation and error re-raising |
| `src/docshort/config/exceptions.py` | Pattern for exception hierarchy design |
| `src/docshort/config/loader.py` | Pattern for file loading with safe path resolution |
| `tasks/Sprint-1/TASK-008_LOGGING_FRAMEWORK.md` | Understand logging integration points |
| `tasks/Sprint-1/TASK-009_CLI_FRAMEWORK.md` | Understand CLI `init` and `project` command structure that invokes Project Manager |
| `ARCHITECTURE.md` | System-level module boundaries and data flow |
| `SYSTEM_LIFECYCLE.md` | Startup/shutdown sequence and checkpoint flow |

---

## 11. Existing Code Analysis

The configuration module (`src/docshort/config/`) demonstrates the architectural patterns this module should follow:
- **Pydantic models** with field validation and frozen root config.
- **Custom exception hierarchy** inheriting from `ConfigError`.
- **Separate concerns** across files (`models.py`, `loader.py`, `schema.py`, `manager.py`, `exceptions.py`).
- **`importlib.resources`** for packaged default templates.
- **Logging** via `logging.getLogger(__name__)` with DEBUG/INFO/ERROR levels.

The existing `src/docshort/` package structure has no project management logic. Everything in this task is net-new.

---

## 12. Architecture References

| Reference | Relevance |
|---|---|
| `ARCHITECTURE.md` | Maps the Project Manager in the Foundation layer, its dependency on Configuration, and its consumers (Workflow Engine, CLI, Asset Manager) |
| `SYSTEM_LIFECYCLE.md` | Specifies startup validation order, checkpoint/resume flow, and stage completion recording |
| `MODULES.md§3` | Existing high-level Public API sketch for `ProjectManager` |
| `ADR-*.md` | Ensures consistency with architectural decisions |
| `CONVENTIONS.md` | Python naming, typing, and documentation conventions |

---

## 13. Functional Requirements

### 13.1 Directory Structure Specification

A DocShort project workspace directory must follow this layout:

```
<project_root>/
  ├── project.yaml                  # [MANDATORY] Metadata, asset index, checkpoint state
  ├── assets/                       # [MANDATORY] Downloaded and generated media files
  │   ├── stock/                    #   Stock footage and images
  │   ├── narration/                #   Generated voiceover audio files
  │   └── music/                    #   Background music tracks
  ├── timeline/                     # [MANDATORY] AITL timeline documents
  │   ├── seed.aitl.json            #   Initial AITL from script generation
  │   ├── final.aitl.json           #   Final AITL after all stages
  │   └── stage-*.aitl.json         #   Intermediate AITL per pipeline stage
  ├── checkpoints/                  # [MANDATORY] Stage completion state files
  ├── ai/                           # [LAZY] LLM prompt cache and transcripts
  ├── exports/                      # [LAZY] Rendered output video files
  ├── cache/                        # [LAZY] Transcoding and processing caches
  ├── sessions/                     # [LAZY] Active workflow lock / PID files
  └── logs/                         # [LAZY] Project-scoped log files
```

**Rules:**
- **MANDATORY** directories are created synchronously during `create_project()`.
- **LAZY** directories are created on first access by the module that needs them.
- All directories are created with `exist_ok=True` to handle edge cases.
- The `project.yaml` file is the first and only file written during creation.

**Architectural Decision — Self-Contained Project Model:**

The Project Manager uses a **self-contained project directory** model. A project is a directory at a user-specified path that contains everything needed to understand, resume, or ship the project. This is the opposite of a centralized model (`~/.docshort/projects/<id>/`) where all projects live in a single managed directory tree.

Rationale:
- **Cloud sync friendly:** Self-contained directories can be placed in Dropbox, OneDrive, Google Drive, or any synced folder. A centralized `~/.docshort/projects/` cannot.
- **Git friendly:** A project can be committed to a Git repository, shared, and cloned.
- **Portable:** A project can be moved, archived, or emailed as a single directory tree.
- **Simple mental model:** "This folder is the project" — no `~/.docshort/` magic needed.
- **Future-proof:** Multi-renderer, multi-timeline, and multi-export scenarios all map naturally to subdirectories within a self-contained tree.

The SYSTEM_LIFECYCLE.md startup sequence (§5) previously specified a centralized `~/.docshort/projects/<project_id>/` layout. That model is superseded by this specification. SYSTEM_LIFECYCLE.md §5 is updated to reference `ProjectManager.create_project()` and adopt the self-contained model (see SYSTEM_LIFECYCLE.md §5 revision).

### 13.2 Metadata Schema (`project.yaml`)

```yaml
project_id: "a1b2c3d4-...-e5f6"      # UUID4, generated on creation
name: "History of Computing"          # str, 1-128 chars, required
version: "1.0.0"                      # SemVer string, project schema version
created_at: "2026-07-12T10:30:00Z"    # ISO 8601 UTC timestamp
modified_at: "2026-07-12T10:35:00Z"   # ISO 8601 UTC timestamp
author: "unknown"                     # str, optional, default "unknown"
engine_version: "0.2.0"               # SemVer, DocShort engine version that created/upgraded this
plugin_versions: {}                   # dict[str, str], mapping plugin names to SemVer strings
defaults:                             # Snapshot of resolved config at creation time
  duration: 120
  tone: educational
  fps: 24
  resolution:
    width: 1920
    height: 1080
assets:                               # Asset index
  stock/pexels-123.mp4:
    size_bytes: 2048576
    sha256: "abc123..."
    source_uri: "pexels://video/123"
    imported_at: "2026-07-12T10:32:00Z"
workflow_state: "init"                # One of: init, scripting, asset_selection, timelining, rendering, completed, failed
checkpoints:                          # Pipeline stage completion metadata
  script_gen:
    completed_at: "2026-07-12T10:31:00Z"
    config_hash: "sha256:def456..."
    output_hash: "sha256:ghi789..."
    duration_ms: 45200
```

### 13.3 Field Validation Rules

| Field | Type | Required | Constraints |
|---|---|---|---|
| `project_id` | str (UUID4) | Yes | Regex `^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$` |
| `name` | str | Yes | Length 1-128, must not be empty/whitespace-only |
| `version` | str (SemVer) | Yes | Must match `^\d+\.\d+\.\d+$`, must be a known project schema version |
| `created_at` | str (ISO 8601) | Yes | Must be valid UTC datetime |
| `modified_at` | str (ISO 8601) | Yes | Must be >= `created_at` |
| `author` | str | No | Default `"unknown"`, max 256 chars |
| `engine_version` | str (SemVer) | Yes | Must be parsable SemVer; compatibility rules defined in §13.3.1 |
| `plugin_versions` | dict[str, str] | Yes | All values must be valid SemVer strings |
| `defaults` | dict | Yes | Must be a dict (contents validated by Configuration module) |
| `assets` | dict[str, dict] | Yes | Keys are relative paths; each value must have `sha256` key |
| `workflow_state` | str | Yes | One of the allowed state enum values |
| `checkpoints` | dict[str, dict] | Yes | Each value must have `completed_at` and `output_hash` if present |

#### 13.3.1 Engine Version Compatibility Rules

The `engine_version` field in `project.yaml` records the DocShort version that last created or upgraded the project. The current DocShort version is the engine version running on the user's machine. Compatibility between these two versions determines whether a project can be opened directly or requires upgrade.

**Key Distinction:**

| Concept | Represents | Example | Who Sets It |
|---|---|---|---|
| **Project Version** (`version` field) | Schema version of `project.yaml` itself | `"1.0.0"` | Project Manager on creation; bumped by upgrade |
| **Engine Version** (`engine_version` field) | DocShort engine version that wrote this file | `"0.2.0"` | DocShort engine; set/updated on create, upgrade, and save |

These are independent: a project at schema version `"1.0.0"` can have `engine_version: "0.2.0"` or `engine_version: "0.5.0"` depending on when it was last saved.

**Forward Compatibility (project opened by newer engine):**

| Engine Relationship | Compatible? | Action |
|---|---|---|
| `engine_version == current_version` | Yes | Open directly |
| `engine_version` major == `current_version` major, and `engine_version <= current_version` | Yes | Open directly |
| `engine_version` major < `current_version` major (both < 1.0.0) | Conditional | Open only if current minor >= engine minor |
| `engine_version` major < `current_version` major (both >= 1.0.0) | Yes | Open directly; upgrade on first save |
| `engine_version` major > `current_version` major | No | `UnsupportedVersionError` — project is from a newer engine |

**Algorithm:**

```python
from packaging.version import parse as parse_version

def _is_version_compatible(engine_version: str, current_version: str) -> bool:
    """Return True if a project can be opened by the current DocShort engine."""
    ev = parse_version(engine_version)
    cv = parse_version(current_version)

    # Same version — always compatible.
    if ev == cv:
        return True

    # Pre-1.0: major version must match exactly (breaking changes allowed at any time).
    if cv.major == 0:
        return ev.major == 0 and ev.minor <= cv.minor

    # Post-1.0: same major version required.
    if ev.major != cv.major:
        return False

    # Same major: project must not be newer than engine.
    return ev <= cv
```

**Backward Compatibility (project opened by older engine):**

Always unsupported. A project created by a newer version of DocShort **must not** be opened by an older version. The engine metadata in `project.yaml` is trusted to be accurate — no heuristic downgrade detection is attempted.

The `open_project()` function detects backward incompatibility by checking if `engine_version > current_version` and raises `UnsupportedVersionError` with a message explaining which version created the project and which version is running.

**Upgrade Behavior:**

| Trigger | Behavior |
|---|---|
| `engine_version` compatible but `version` (project schema) outdated | Project opens. The Project Manager records that a schema upgrade is pending. On first `save_project()`, the upgrade pipeline runs automatically. |
| `engine_version` incompatible (forward) | `open_project()` raises `UnsupportedVersionError`. User must upgrade DocShort. |
| `engine_version` incompatible (backward) | `open_project()` raises `UnsupportedVersionError`. User must re-create project or use a compatible DocShort version. |

**Migration Policy:**

- Schema migration functions are one-way — once upgraded, a project cannot be downgraded.
- Each migration step is idempotent (safe to re-apply if interrupted mid-migration).
- Migration steps are registered in a dict mapping `(from_version, to_version)` to migration functions.
- The `UpgradeError` exception (under `InvalidProjectError`) is raised if a migration step fails.
- The original `project.yaml` is backed up to `project.yaml.bak.<version>` before migration begins.

**Unsupported Versions:**

- Any `engine_version` that fails `parse_version()` raises `InvalidProjectError` with a clear message.
- An empty or missing `engine_version` is treated as `"0.0.0"` and will always trigger upgrade (pre-1.0 behavior).
- A `version` (project schema) that is newer than the current code's highest known schema version raises `UnsupportedVersionError`.

### 13.4 Lifecycle Operations

1. **FR-1 (Create):** Initialize mandatory directory structure. Generate UUID4 `project_id`. Write initial `project.yaml` with defaults from `ConfigManager`. Return `ProjectContext`.
2. **FR-2 (Open/Load):** Assert `project.yaml` exists. Parse and validate via Pydantic models. Check `engine_version` compatibility with current DocShort version. Return loaded `ProjectContext`.
3. **FR-3 (Validate):** Verify all MANDATORY directories exist. Verify all assets in the index have matching `sha256` hashes. Report missing, modified, or extra files.
4. **FR-4 (Save):** Serialize `ProjectMetadata` to YAML. Write to `project.yaml.tmp`. Call `os.replace("project.yaml.tmp", "project.yaml")`. Update `modified_at`.
5. **FR-5 (Upgrade):** Detect version mismatch between `project.yaml` and current project schema version. Route through migration pipeline — each migration step transforms data from version N to N+1.
6. **FR-6 (Safe Resolve):** Accept a relative path. Resolve against project root. Assert resolved path `is_relative_to(project_root)`. Raise `ProjectPermissionError` on traversal attempts.
7. **FR-7 (Discover):** Given a directory, detect whether it contains a valid `project.yaml`. Return `ProjectContext` or `None`.
8. **FR-8 (Close):** Run `on_close` hooks. Auto-save if dirty. Release advisory lock. Invalidate the cached context. Idempotent.

---

## 14. Non-Functional Requirements

1. **NFR-1 (Atomicity):** Mid-write OS crashes during `save()` must leave `project.yaml` intact. The temp-then-replace pattern guarantees this.
2. **NFR-2 (Performance):** Path verification on 1,000 files must complete in < 50ms. Pydantic `project.yaml` parsing must complete in < 5ms.
3. **NFR-3 (Type Safety):** All public methods must have fully annotated Python signatures matching strict `mypy` assertions (`--strict`).
4. **NFR-4 (Observability):** Every lifecycle operation must produce at least one log entry at INFO level. Validation failures at ERROR level. Atomic writes at DEBUG level with byte counts and elapsed time.
5. **NFR-5 (Memory):** A loaded `ProjectContext` must consume < 512KB of RAM, excluding referenced asset data.
6. **NFR-6 (Portability):** All paths must use `pathlib.Path`. No string-path concatenation. No assumptions about path separators.

---

## 15. Public API Requirements

### 15.1 Functions

#### `create_project(name: str, path: Path, template: str = "default") -> ProjectContext`
- **Purpose:** Initialize a new DocShort project directory.
- **Parameters:**
  - `name` (str, 1-128 chars): Human-readable project name.
  - `path` (Path): Target root directory (must not exist or must be empty).
  - `template` (str, default `"default"`): Config template key to populate `defaults` section.
- **Returns:** Fully initialized `ProjectContext`.
- **Raises:**
  - `ProjectAlreadyExistsError`: If target path already contains a project.
  - `ProjectPermissionError`: If target path is not writable.
  - `InvalidProjectError`: If `name` fails validation.
- **Side Effects:** Creates directories and writes `project.yaml`.

#### `open_project(path: Path) -> ProjectContext`
- **Purpose:** Load an existing project workspace.
- **Parameters:**
  - `path` (Path): Project root directory.
- **Returns:** Loaded `ProjectContext`.
- **Raises:**
  - `ProjectNotFoundError`: If `project.yaml` does not exist.
  - `InvalidProjectError`: If `project.yaml` fails parsing or validation.
  - `UnsupportedVersionError`: If `engine_version` or project `version` is incompatible.
  - `ProjectCorruptedError`: If checksums detect tampering (if `strict=True`).

#### `save_project(context: ProjectContext) -> None`
- **Purpose:** Persist project metadata atomically.
- **Parameters:**
  - `context` (ProjectContext): Active project context.
- **Raises:**
  - `ProjectPermissionError`: If write fails.
  - `ProjectCorruptedError`: If context metadata is in an invalid state.
- **Notes:** Uses atomic temp-then-replace. Updates `modified_at` to current UTC time.

#### `validate_project(path: Path, strict: bool = False) -> ValidationReport`
- **Purpose:** Verify project structural integrity.
- **Parameters:**
  - `path` (Path): Project root.
  - `strict` (bool, default False): If True, verify asset checksums. If False, only check file existence.
- **Returns:** `ValidationReport` with fields:
  - `valid: bool`
  - `missing_dirs: list[str]`
  - `missing_files: list[str]`
  - `checksum_mismatches: list[str]`
  - `extra_files: list[str]`
  - `errors: list[str]`
- **Raises:** `ProjectNotFoundError` if path does not exist.

#### `upgrade_project(path: Path, target_version: str | None = None) -> None`
- **Purpose:** Migrate project metadata to target schema version.
- **Parameters:**
  - `path` (Path): Project root.
  - `target_version` (Optional[str]): Target SemVer. If None, upgrades to latest.
- **Raises:**
  - `UnsupportedVersionError`: If source version or target version is unknown.
  - `InvalidProjectError`: If migration fails.

#### `project_info(path: Path) -> dict`
- **Purpose:** Return human-readable project summary without loading full context.
- **Parameters:**
  - `path` (Path): Project root.
- **Returns:** Dict with `project_id`, `name`, `version`, `created_at`, `modified_at`, `workflow_state`, `asset_count`, `last_stage`.
- **Raises:** `ProjectNotFoundError`, `InvalidProjectError`.

#### `resolve_path(context: ProjectContext, relative_path: str | Path) -> Path`
- **Purpose:** Safely resolve a relative path within the project root.
- **Parameters:**
  - `context` (ProjectContext): Active project context.
  - `relative_path` (str | Path): Path relative to project root.
- **Returns:** Resolved absolute `Path` guaranteed to be inside project root.
- **Raises:** `ProjectPermissionError` if resolved path escapes project boundary.

#### `close_project(context: ProjectContext) -> None`
- **Purpose:** Gracefully close a project workspace and release all resources.
- **Parameters:**
  - `context` (ProjectContext): The active project context to close.
- **Raises:**
  - `InvalidProjectError`: If `save_project()` fails during the close sequence.
  - `ProjectLockError`: If the advisory lock cannot be released.
- **Responsibilities (in order):**
  1. **Save metadata:** Call `save_project()` if the context is dirty (metadata modified since last save). Unchanged contexts skip the save.
  2. **Fire `on_close` hooks:** Run all registered close hooks in sequence. Hook failures are logged as warnings but do not block closure.
  3. **Release advisory lock:** Release the shared or exclusive lock acquired by `open_project()`. If the lock release fails, log an error but do not prevent closure.
  4. **Invalidate context:** Set a closed flag on the `ProjectContext`. Subsequent method calls on the context raise `RuntimeError("Project context is closed")`.
  5. **Flush log handlers:** If the project initialized project-scoped log handlers, flush and remove them from the root logger.
- **Side Effects:** None beyond the close sequence.
- **Idempotent:** Calling `close_project()` on an already-closed context is a no-op (returns `None` without raising).

#### `discover_project(path: Path) -> ProjectContext | None`
- **Purpose:** Walk upward from `path` to find the nearest `project.yaml`.
- **Parameters:**
  - `path` (Path): Starting search directory.
- **Returns:** `ProjectContext` if found, `None` if no project is discovered within 5 parent levels.

### 15.2 Classes

#### `ProjectContext`
```python
class ProjectContext:
    project_root: Path
    metadata: ProjectMetadata

    def resolve_path(self, relative_path: str | Path) -> Path: ...
    def get_asset_path(self, asset_key: str) -> Path: ...
    def register_asset(self, relative_path: str, source_uri: str | None = None) -> None: ...
    def set_checkpoint(self, stage: str, config_hash: str, output_hash: str, duration_ms: int) -> None: ...
    def asset_count(self) -> int: ...
    def to_dict(self) -> dict: ...
```

#### `ValidationReport`
```python
class ValidationReport:
    valid: bool
    missing_dirs: list[str]
    missing_files: list[str]
    checksum_mismatches: list[str]
    extra_files: list[str]
    errors: list[str]
```

---

## 16. Internal Module Design

### Module: `docshort.project`

```
src/docshort/project/
  __init__.py
  exceptions.py     # ProjectError hierarchy
  models.py         # Pydantic models (ProjectMetadata, AssetEntry, CheckpointEntry)
  manager.py        # ProjectManager, create/open/save/close/discover
  validator.py      # Structural validation, checksum verification, traversal safety
  context.py        # ProjectContext (the runtime handle returned to callers)
  upgrade.py        # Version migration pipeline
```

### Module Responsibilities

| Module | Responsibility | Key Exports |
|---|---|---|
| `exceptions.py` | Exception hierarchy | `ProjectError`, `ProjectNotFoundError`, `InvalidProjectError`, `UnsupportedVersionError`, `ProjectCorruptedError`, `ProjectAlreadyExistsError`, `ProjectPermissionError` |
| `models.py` | Pydantic schemas | `ProjectMetadata`, `AssetEntry`, `CheckpointEntry`, `WorkflowState` (enum) |
| `manager.py` | Lifecycle orchestration | `ProjectManager` class with `create/open/save/close/discover` |
| `validator.py` | Integrity checks | `validate_structure()`, `verify_checksums()`, `is_path_safe()` |
| `context.py` | Runtime handle | `ProjectContext` class |
| `upgrade.py` | Schema migration | `run_migrations()`, individual `_migrate_v1_to_v2()` steps |

### Dependency Flow

```
CLI / WorkflowEngine
       │
       ▼
ProjectManager ──► ProjectContext
       │                  │
       ├──► validator.py  │
       ├──► models.py     │
       └──► upgrade.py    │
                          ▼
                    resolve_path()
                    register_asset()
                    set_checkpoint()
```

---

## 17. Directory Structure

```
src/docshort/
  project/
    __init__.py
    exceptions.py
    models.py
    context.py
    manager.py
    validator.py
    upgrade.py
tests/
  test_project.py
```

---

## 18. Error Handling Strategy

The exception hierarchy inherits from `ConfigError` to maintain consistency with the Configuration module, but uses a `ProjectError` alias as the base for ergonomics.

```
ProjectError (aliases ConfigError)
  ├── ProjectNotFoundError         ── project.yaml missing
  ├── InvalidProjectError          ── project.yaml parse/validation failure
  ├── UnsupportedVersionError      ── engine_version or schema version incompatible
  ├── ProjectCorruptedError        ── checksum mismatch, tampered files
  ├── ProjectAlreadyExistsError    ── target path already has a project
  ├── ProjectPermissionError      ── path traversal, write permission denied
  └── ProjectLockError            ── lock acquisition timeout or conflict
```

**Error propagation rules:**
- All public API functions raise only `ProjectError` subtypes.
- Internal validation raises standard exceptions; `manager.py` wraps them in the appropriate `ProjectError` subtype.
- Validation errors include the field path and offending value in the message string.
- Permission errors include the attempted path and the allowed root in the message.

---

## 19. Logging Requirements

| Event | Level | Data |
|---|---|---|
| Project created | INFO | project_id, name, root path |
| Project opened | INFO | project_id, name, version, schema version |
| Project saved (atomic) | DEBUG | bytes written, elapsed ms |
| Project validated | INFO | valid/invalid, counts of issues |
| Project upgraded | INFO | from_version, to_version, migration count |
| Path traversal blocked | ERROR | attempted path, resolved path, project root |
| Checksum mismatch | ERROR | relative path, expected hash, actual hash |
| Missing mandatory directory | WARNING | directory name |
| Project not found | INFO | searched path |
| Unsupported version detected | ERROR | version found, supported range |
| Pre/post save hook called | DEBUG | hook name, duration ms |

---

## 20. Configuration Requirements

No new configuration keys are required. The Project Manager reads existing `Config.project` defaults to populate the `defaults` section of `project.yaml` during creation. Specifically:

| Config Key | Usage |
|---|---|
| `project.duration` | Stored in `defaults.duration` |
| `project.default_tone` | Stored in `defaults.tone` |
| `project.output_dir` | Ignored (output goes to `exports/` inside project root) |
| `render.fps` | Stored in `defaults.fps` |
| `render.resolution` | Stored in `defaults.resolution` |

---

## 21. Security Considerations

- **Path Traversal Prevention (Critical):** Every call to `resolve_path()` must:
  1. Call `Path.resolve(strict=False)` on the joined path.
  2. Call `resolved_path.relative_to(project_root)`.
  3. If this raises `ValueError`, the path escapes the project root → raise `ProjectPermissionError`.
- **Atomic Writes:** `save()` writes to `project.yaml.tmp`, then calls `os.replace()`. This prevents partial writes on crash. The `.tmp` file is cleaned up on next successful save or project open.
- **No Secrets in Metadata:** The `project.yaml` must never store API keys, tokens, or passwords. Sensitive configuration belongs in environment variables or the user-level config, not in project-local files.
- **YAML Safe Loading:** Always use `yaml.safe_load()`, never `yaml.load()`.
- **Asset URI Validation:** `source_uri` fields in the asset index must be restricted to known URI schemes (`local://`, `pexels://`, `unsplash://`, `package://`, `provider://`). Unknown schemes should be rejected.

### 21.1 Advisory Lock Specification

A `project.lock` file in the project root provides crash-safe mutual exclusion for concurrent process access. This is **advisory** — cooperating processes respect it; it is not a security boundary.

#### Lock File Location

`<project_root>/project.lock`

#### Lock Acquisition Strategy

| Operation | Lock Type | Behavior |
|---|---|---|
| `open_project()` | Shared (read) | Multiple readers allowed |
| `save_project()` | Exclusive (write) | Waits if shared locks held |
| `validate_project()` | Shared (read) | Multiple readers allowed |
| `validate_project(strict=True)` | Exclusive (write) | Waits if shared locks held |
| `upgrade_project()` | Exclusive (write) | Waits if shared locks held |
| `create_project()` | Exclusive (write) | Fails fast if project exists |
| `resolve_path()` | None | Pure path computation, no I/O |
| `project_info()` | None | Reads `project.yaml` only |

#### Platform-Specific Lock Mechanism

| Platform | Mechanism | Import |
|---|---|---|
| Linux / macOS | `fcntl.flock(fd, fcntl.LOCK_SH / fcntl.LOCK_EX)` | `fcntl` |
| Windows | `msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)` with fallback to `msvcrt.LK_LOCK` | `msvcrt` |

Fallback: If neither `fcntl` nor `msvcrt` is available (rare), use a PID-based lock file:
1. Write current PID to `project.lock` atomically.
2. On acquisition, read the file. If the PID is alive and different, fail.
3. On stale PID (process no longer exists), overwrite.

#### Timeout Strategy

| Lock Type | Timeout | Behavior on Timeout |
|---|---|---|
| Shared | 0 (non-blocking) | Fails immediately with `ProjectLockError` |
| Exclusive (save) | 5 seconds | `ProjectLockError` if lock not acquired |
| Exclusive (upgrade) | 5 seconds | `ProjectLockError` if lock not acquired |
| Exclusive (strict validate) | 2 seconds | `ProjectLockError` if lock not acquired |

#### Stale Lock Detection

A lock is stale if the process that created it no longer exists. Detection algorithm:

1. Read `project.lock` content (contains PID and hostname).
2. Check if PID is alive (`os.kill(pid, 0)` on Unix; `OpenProcess` + `WaitForSingleObject` on Windows).
3. If PID is dead (or hostname differs from current host), the lock is stale.
4. Stale locks are automatically broken: the old `project.lock` is removed and a new lock is acquired.
5. Log a warning on stale lock detection: `"Stale lock from PID {pid} on {hostname} — broken and re-acquired"`.

#### Crash Recovery

If a process crashes while holding an exclusive lock:
- The OS automatically releases the file descriptor (all platforms).
- The next process to acquire the lock detects the stale lock (via PID check) and breaks it.
- Any in-progress `save_project()` that was interrupted by the crash is protected by the atomic `.tmp + os.replace()` pattern — the `.tmp` file may be orphaned but the original `project.yaml` is intact. Orphaned `.tmp` files are cleaned up on the next successful `save_project()` call.

#### Concurrent Process Behavior

| Scenario | Behavior |
|---|---|
| Two `open_project()` calls | Both acquire shared lock — succeeds |
| `open_project()` then `save_project()` | Reader holds shared lock; writer waits (5s timeout) |
| `save_project()` then `open_project()` | Writer holds exclusive; reader waits (0s timeout → fails fast) |
| `save_project()` concurrently with another `save_project()` | Second writer gets `ProjectLockError` after 5s |
| Process crashes while saving | OS releases exclusive lock; stale detection breaks it; `.tmp` cleaned on next save |
| Lock file deleted manually | Next operation creates a fresh lock file with current PID |

#### Exception

A new exception `ProjectLockError` is added to the hierarchy:

```
ProjectError
  ├── ...
  └── ProjectLockError    ── lock acquisition timeout or conflict
```

#### Logging

| Event | Level | Data |
|---|---|---|
| Shared lock acquired | DEBUG | PID, project_root |
| Exclusive lock acquired | DEBUG | PID, project_root |
| Lock acquisition timeout | ERROR | lock type, timeout, project_root |
| Stale lock detected and broken | WARNING | stale PID, stale hostname, project_root |

---

## 22. Performance Requirements

| Operation | Target | Measurement |
|---|---|---|
| Create project | < 20ms | From function call to return |
| Open project | < 10ms | Including Pydantic parse |
| Save project | < 15ms | Serialize + write + rename |
| Validate (100 assets) | < 10ms | Dir checks only |
| Validate (100 assets, checksums) | < 200ms | Dir checks + SHA-256 |
| Path resolve | < 0.1ms | resolve + relative_to |
| Memory per loaded context | < 512KB | Excluding referenced assets |

---

## 23. Testing Requirements

### Unit Tests

| Test Class | Covers |
|---|---|
| `TestProjectMetadata` | Pydantic model validation for all fields, edge cases, invalid inputs |
| `TestProjectManagerCreate` | Directory creation, `project.yaml` writing, duplicate prevention |
| `TestProjectManagerOpen` | Invalid paths, parsing errors, version compatibility |
| `TestProjectManagerSave` | Atomic write, modified_at update, permission errors |
| `TestProjectManagerUpgrade` | Migration routing, version step execution |
| `TestProjectManagerDiscover` | Upward search, max depth, multiple project detection |
| `TestValidator` | Structure validation, checksum verification, extra file detection |
| `TestContext` | Path resolution, asset registration, checkpoint management |
| `TestPathSafety` | Traversal attempts (`../`, symlinks, absolute paths) |

### Specific Test Scenarios

1. **Atomic Save:** Interrupt a simulated save mid-write (simulate crash before `os.replace`) → original `project.yaml` must be unchanged.
2. **Path Traversal Vectors:** Attempt paths with `../`, `..\\`, symlinks pointing outside root, absolute paths, `/proc/self/fd/` etc. → all must raise `ProjectPermissionError`.
3. **Checksum Corruption:** Modify a registered asset file → `verify_checksums()` must detect and report the mismatch.
4. **Version Upgrade:** Create a project at version `1.0.0`, run upgrade to latest → all fields must be migrated correctly, no data loss.
5. **Discover Project:** Create project at `/deep/nested/path`, call `discover_project` from `/deep/nested/path/subdir` → must find the project root.

### Mocks / Fixtures

- `tmp_path` fixture for project directories.
- Fake config manager returning known defaults.
- Pre-built `project.yaml` files for various schema versions (for migration testing).
- A set of known good/bad `project.yaml` strings for model parsing tests.

---

## 24. Documentation Requirements

| Document | Update |
|---|---|
| `MODULES.md` | Rewrite §3 (Project Manager) with full public API, module map, and data flow |
| `CHANGELOG.md` | Add entry for v0.3.0 with Project Manager delivery |
| `SESSION_LOG.md` | Add Session log entry |
| `src/docshort/project/*.py` | Module-level docstrings, public method docstrings |

---

## 25. Acceptance Criteria

1. **AC-1:** `create_project()` with valid name and path creates all MANDATORY directories and a valid `project.yaml` with UUID4 `project_id` and ISO 8601 UTC timestamps.
2. **AC-2:** `open_project()` on a non-existent directory raises `ProjectNotFoundError` with the path in the error message.
3. **AC-3:** `open_project()` on a directory with corrupted/invalid `project.yaml` raises `InvalidProjectError` with field path details.
4. **AC-4:** `open_project()` on a project with an incompatible `engine_version` raises `UnsupportedVersionError`.
5. **AC-5:** `resolve_path()` with a `../` traversal component raises `ProjectPermissionError` including the attempted and allowed paths.
6. **AC-6:** `validate_project()` on a project with a missing asset detects and reports the missing file.
7. **AC-7:** `validate_project(strict=True)` on a project with a modified asset detects and reports the checksum mismatch.
8. **AC-8:** `save_project()` survives a simulated mid-write crash — original `project.yaml` remains intact.
9. **AC-9:** `upgrade_project()` correctly migrates a `1.0.0` project to the latest schema version.
10. **AC-10:** `discover_project()` finds a project from a nested subdirectory up to 5 levels deep.

---

## 26. Deliverables

```
src/docshort/project/
  __init__.py         # Public exports
  exceptions.py       # ProjectError exception hierarchy
  models.py           # ProjectMetadata, AssetEntry, CheckpointEntry, WorkflowState
  context.py          # ProjectContext (runtime handle)
  manager.py          # ProjectManager (create, open, save, close, discover)
  validator.py        # validate_structure, verify_checksums, is_path_safe
  upgrade.py          # Migration pipeline, per-version upgrade steps
tests/
  test_project.py     # Full test suite
```

A packaged default `project.yaml` template is not required — the template is generated at runtime by `create_project()` using `ProjectMetadata` model defaults.

---

## 27. Definition of Done

- [ ] All 10 acceptance criteria met with passing tests
- [ ] All unit tests pass (target: 50+ test cases)
- [ ] `mypy --strict` passes on all project module files
- [ ] All public functions have complete docstrings
- [ ] Logging implemented at all required levels (DEBUG, INFO, ERROR)
- [ ] Atomic save pattern verified by test
- [ ] Path traversal vectors verified by test
- [ ] `MODULES.md` §3 updated
- [ ] `CHANGELOG.md` updated with v0.3.0 entry
- [ ] `SESSION_LOG.md` updated
- [ ] Task spec status set to DONE
- [ ] Task file moved from Sprint-1/ to Archive/

---

## 28. Self Review Checklist

Before requesting review, verify:

- [ ] All functional requirements (FR-1 through FR-8) implemented
- [ ] All non-functional requirements (NFR-1 through NFR-6) addressed
- [ ] All 10 acceptance criteria met
- [ ] Error handling covers all documented exception types
- [ ] Logging covers all required events
- [ ] Path traversal is impossible through any public API
- [ ] Atomic save protects against mid-write crashes
- [ ] No TODOs, placeholders, print() statements, or dead code
- [ ] All Python files pass `mypy --strict`
- [ ] All tests pass
- [ ] Documentation updated

---

## 29. Session Log Update Requirements

```
### 2026-07-12: TASK-010 - Project Manager Architecture Specification

- **Files created**: tasks/Sprint-1/TASK-010_PROJECT_MANAGER.md
- **Key decisions**:
  - Exception hierarchy inherits from ConfigError via ProjectError alias
  - Atomic save uses .tmp + os.replace() pattern
  - Directory structure: 4 mandatory + 4 lazy directories
  - Path traversal prevention via resolve() + relative_to() check
  - Schema upgrades use routed migration pipeline
  - ProjectContext is the single runtime handle returned to callers
  - 3 internal modules: manager, validator, upgrade (plus models, context, exceptions)
- **Status**: DONE
```

---

## 30. Suggested Commit Message

```
docs(project): create engineering specification for Project Manager (TASK-010)

- Design complete project.yaml schema with 12-field Pydantic model
- Define 8 lifecycle operations (create, open, save, validate, upgrade, close, resolve, discover)
- Specify 6-layer exception hierarchy
- Design atomic save with crash-safe .tmp + os.replace() pattern
- Document path traversal prevention strategy
- Define 10 acceptance criteria for implementation verification
- Specify 4 mandatory + 4 lazy project directories
- Design version upgrade migration pipeline
- Define logging requirements across 11 event types
- Document pre/post save hook slots for plugin integration
```

---

## Implementation Readiness Score: 9/10

**Assessment:** The specification is implementation-ready. All 30 template sections are complete with specific, verifiable requirements. The module has clear boundaries, a documented error model, measurable acceptance criteria, and a well-defined API surface.

**Remaining gaps to reach 10/10:**
1. The `upgrade.py` migration pipeline needs concrete migration step definitions (currently deferred until schema changes exist to migrate between).
2. The pre/post save hook interface design depends on the Plugin System (TASK-013) architecture, which is not yet specified.
