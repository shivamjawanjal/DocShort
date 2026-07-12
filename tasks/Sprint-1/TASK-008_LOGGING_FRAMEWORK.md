# TASK-008: Production Logging Framework Specification

## 1. Task Metadata

| Field | Value |
|---|---|
| **Task ID** | `TASK-008` |
| **Sprint** | Sprint-1 |
| **Priority** | High |
| **Status** | DONE |
| **Owner** | Principal Software Architect |
| **Dependencies** | `TASK-007` |
| **Estimated Complexity** | Medium |

---

## 2. Executive Summary

This task delivers the production diagnostic logging framework for DocShort AI. It standardizes telemetry emission across all Python modules. The framework implements human-readable colored console logging, structured JSON lines file logging, a custom `SUCCESS` severity level, context propagation using `contextvars` for concurrent tasks, automatic performance timing context managers/decorators, and exception traceback serialization.

---

## 3. Background

DocShort AI is a multi-stage local video compiler. The CLI needs to display clean progress bars to the user while capturing detailed logs in a rotating JSON-lines log file to assist developers in tracking API payload costs, latency spikes, and low-level rendering errors. By integrating with `LoggingConfig` from TASK-007, the Logging Framework configures its severity thresholds, rotation bounds, and target file outputs at application start.

---

## 4. Business Goal

Provides creators and support engineers with clear, structured log traces (detailing project IDs, stage names, execution durations, and step completion statuses) to simplify debugging of download or model issues, while keeping the standard terminal output clean and friendly.

---

## 5. Technical Goal

Build a performant, thread-safe, and asyncio-compatible structured logging service. It must capture execution times automatically, serialise tracebacks in JSON format, isolate variables across parallel tasks, and encapsulate custom logging levels (e.g. `SUCCESS`) safely without risking configuration conflicts.

---

## 6. Current State

Currently, the codebase uses scattered standard python `logging.getLogger()` invocations or unformatted print statements. There is no structured JSON formatting, log rotation, context propagation, or performance profiling metrics captured.

---

## 7. Problem Statement

Without a central structured logging framework, diagnostics across multi-threaded and asynchronous tasks (like stock visual downloads and narration generation) become interleaved and unreadable. Lack of execution timers forces engineers to manually profile latency bottlenecks, and raw traceback prints degrade CLI presentation.

---

## 8. Scope

- **Custom Logging Severity Level:** Define `SUCCESS` at level `25` (between `INFO` and `WARNING`).
- **File Rotation Handler:** Integrated `RotatingFileHandler` with configurable byte limits and backup files.
- **Structured JSON Formatter:** Custon formatter translating log records into newline-delimited JSON (JSONL).
- **Console Colored Output:** Configurable colored logging using the `rich` library or ANSI formats.
- **Context Propagation:** A thread-safe, asyncio-compatible system using `contextvars` to bind variables (e.g., `project_id`, `stage_name`) to all down-thread log records automatically.
- **Timing Decorators & Context Managers:** Utilities (`@log_duration` and `log_timer`) to record block execution times.
- **Exception Serialization:** Formatter serialization translating tracebacks into structured JSON string properties.
- **Logging Integration with Config:** Hydrate logger settings using the `Config` instance loaded in `TASK-007`.

---

## 9. Out of Scope

- **Log Aggregator Shipping:** Sending logs to external platforms (ELK, Datadog) in Sprint-1.
- **Terminal log viewer TUI:** A visual interactive log tailing GUI.
- **Rust/C++ Log Redirection:** Redirecting C++ or Rust binary log stdout directly (handled via subprocess execution parsing).

---

## 10. Repository Files to Read

| File | Reason |
|---|---|
| [manager.py](file:///d:/DocShort.v1/src/docshort/config/manager.py) | Understand how `LoggingConfig` is hydrated |
| [models.py](file:///d:/DocShort.v1/src/docshort/config/models.py) | Inspect logging configuration parameter validation |

---

## 11. Existing Code Analysis

The configuration model `LoggingConfig` contains:
- `level` (DEBUG, INFO, WARNING, ERROR, FATAL)
- `file` (path)
- `json_lines` (bool)

The logging framework must consume this structure to initialize its handlers.

---

## 12. Architecture References

| Reference | Relevance |
|---|---|
| [ARCHITECTURE.md](file:///d:/DocShort.v1/ARCHITECTURE.md) | Outlines layer boundaries and logging dependency |
| [SYSTEM_LIFECYCLE.md](file:///d:/DocShort.v1/SYSTEM_LIFECYCLE.md) | Maps logging initialization in the startup sequence |

---

## 13. Functional Requirements

1. **FR-1 (Logging Handlers):** Configures both a StreamHandler (console output) and a RotatingFileHandler (file output).
2. **FR-2 (Custom SUCCESS Level):** Add a `SUCCESS` level at value `25`. Implement a `success(self, msg, *args, **kwargs)` method on all logger instances.
3. **FR-3 (JSON Formatting):** If `json_lines=True` is enabled in config, file logs must write single-line JSON strings with:
   - `ts`: ISO 8601 UTC timestamp format.
   - `level`: Logger severity string.
   - `module`: Python module origin.
   - `msg`: The formatted log text.
   - `context`: Flat key-value dictionary representing active context.
   - `exception`: Traceback details if `exc_info` is present.
4. **FR-4 (Context Propagation):** Expose `set_context(**kwargs)` and `clear_context(token)` built on `contextvars.ContextVar`. The logger filter must automatically merge this active context dictionary into all emitted log records.
5. **FR-5 (Performance Timing):** Define `log_timer(label, level="INFO")` as a context manager and `@log_duration(label=None, level="INFO")` as a decorator. They must compute block durations and log output with key `duration_ms` in the JSON/console logs.
6. **FR-6 (Log Rotation):** Limit log file sizes to `10,000,000` bytes (10MB) per file, and retain a maximum of 5 historical backups.
7. **FR-7 (Subprocess Tailing):** Implement a utility `log_subprocess_stream(stream, logger_func)` that lines-tails subprocess output streams and pipes them safely.

---

## 14. Non-Functional Requirements

1. **NFR-1 (Fail-Safe Execution):** The logging framework must be resilient. If the target log file becomes unwriteable (e.g. disk full), write errors to stderr and continue console logging without raising runtime exceptions that halt execution.
2. **NFR-2 (Latency Budget):** Invoking a log output statement at non-matching severity levels must execute in less than 0.1ms; matched levels must complete in less than 1ms.
3. **NFR-3 (Type Safety):** Expose clean python type annotations and pass mypy strict checks.

---

## 15. Public API Requirements

### 15.1 Logging Setup and Management

#### `setup_logging(config: Config) -> None`
*   **Purpose:** Initializes handlers, formatter, and severity filters based on configuration.

#### `get_logger(name: str) -> DocShortLogger`
*   **Purpose:** Retrieves a scoped custom logger wrapper.

---

### 15.2 Context Propagation API

#### `set_context(**kwargs: Any) -> Token`
*   **Purpose:** Binds key-value variables to the local task context.
*   **Returns:** A contextvars `Token` to restore previous context state.

#### `clear_context(token: Token) -> None`
*   **Purpose:** Clears the context variables associated with the token.

---

### 15.3 Performance Timing API

#### `log_timer(label: str, level: str = "INFO") -> ContextManager`
*   **Purpose:** Context manager measuring the duration of its code block.

#### `@log_duration(label: Optional[str] = None, level: str = "INFO")`
*   **Purpose:** Function decorator emitting function execution latency.

---

### 15.4 Logger API

#### `DocShortLogger` Methods
*   `debug(msg: str, *args: Any, **kwargs: Any) -> None`
*   `info(msg: str, *args: Any, **kwargs: Any) -> None`
*   `success(msg: str, *args: Any, **kwargs: Any) -> None`
*   `warning(msg: str, *args: Any, **kwargs: Any) -> None`
*   `error(msg: str, *args: Any, **kwargs: Any) -> None`
*   `fatal(msg: str, *args: Any, **kwargs: Any) -> None`
*   `progress(stage: str, current: int, total: int) -> None`: Emits progress variables.

---

## 16. Internal Module Design

```mermaid
classDiagram
    class LogManager {
        +setup_logging(Config)
        +get_logger(str) DocShortLogger
    }
    class DocShortLogger {
        +logger: Logger
        +info(str)
        +success(str)
        +log_timer(str)
    }
    class JSONFormatter {
        +format(LogRecord) str
    }
    class ContextFilter {
        +filter(LogRecord) bool
    }
    LogManager --> DocShortLogger
    DocShortLogger --> JSONFormatter
    DocShortLogger --> ContextFilter
```

---

## 17. Directory Structure

```
src/docshort/
  logging/
    __init__.py
    context.py
    formatter.py
    manager.py
    timer.py
tests/
  test_logging.py
```

---

## 18. Error Handling Strategy

All handlers are wrapped to prevent logging exceptions from causing application crashes. If formatting or file-write operations fail:
1. Write a diagnostic line to `sys.stderr`.
2. Fall back to printing the log payload as plain text to `sys.stdout`.
3. Do not raise exceptions to the caller.

---

## 19. Logging Requirements

The logging framework logs its own bootstrap parameters at start:
- Handlers registered (Console, File)
- Configuration file paths
- Initial severity levels

---

## 20. Configuration Requirements

The framework utilizes `logging` section parameters from configuration loaded via TASK-007.

---

## 21. Security Considerations

- **Secrets Scrubbing:** Formatter logic must automatically inspect metadata and scrub patterns resembling API keys, bearer tokens, or user passwords in the log payload dictionary before printing/saving.

---

## 22. Performance Requirements

- **Overhead Budget:** Log emission calls must utilize minimal allocations to limit garbage collection spikes. Memory footprint must remain stable.

---

## 23. Testing Requirements

- **Format Assertions:** Parse output JSON lines to verify structure.
- **Context Isolation:** Test `set_context` across concurrent threads and asyncio tasks to ensure variables do not bleed.
- **Timer Precision:** Validate duration metrics against clock calculations.
- **File Rotation Verify:** Write large volumes of logs to verify rotating functionality.

---

## 24. Documentation Requirements

- **MODULES.md:** Document logger signatures.
- **CHANGELOG.md:** Note version logging additions.
- **SESSION_LOG.md:** Add Session log details.

---

## 25. Acceptance Criteria

1. **AC-1:** Calling `setup_logging` initializes console handlers and file logging at the specified severity.
2. **AC-2:** Invoking `logger.success("Completed stage")` emits a log record at level `25` (`SUCCESS`).
3. **AC-3:** If `json_lines` is enabled, files are written in valid JSONL format containing matching metadata fields.
4. **AC-4:** Variables defined in `set_context` are automatically merged into all child log statements in that context.
5. **AC-5:** Using `log_timer` logs block durations with key `duration_ms`.
6. **AC-6:** Throwing exceptions with `logger.error(..., exc_info=True)` serializes traceback details as JSON strings.
7. **AC-7:** Writing > 10MB of logs successfully rotates target files.

---

## 26. Deliverables

- `src/docshort/logging/__init__.py`
- `src/docshort/logging/context.py`
- `src/docshort/logging/formatter.py`
- `src/docshort/logging/manager.py`
- `src/docshort/logging/timer.py`
- `src/tests/test_logging.py`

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
- [x] Edge cases considered
- [x] Tests pass

---

## 29. Session Log Update Requirements

Add log entry to `docs/history/SESSION_LOG.md` under a new session.

---

## 30. Suggested Commit Message

```
docs(logging): create engineering specification for logging framework (TASK-008)

- Create Sprint-1/TASK-008_LOGGING_FRAMEWORK.md from official template
- Define JSON formatting, SUCCESS level, duration timer, and context propagation
```
