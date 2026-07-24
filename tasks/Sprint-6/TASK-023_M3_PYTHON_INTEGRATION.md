# TASK-023 Milestone 3: Python Integration Layer — Engineering Specification

**Status:** READY
**Date:** 2026-07-24
**Author:** Platform Engineer
**Version:** 1.0

---

## 1. Executive Summary

This milestone implements the production-quality Python integration layer for the DocShort Rust rendering engine. It introduces `RendererProcess` — a formal subprocess lifecycle manager with a state machine — `RendererManager` — a high-level orchestration class with health checks, process recovery, and thread-safe rendering — and a typed IPC protocol layer with structured message classes, deterministic serialization, and complete exception translation. The existing `RustRendererProvider` is refactored to use `RendererProcess` for subprocess management while preserving the `RendererProvider` protocol contract. The Python side owns all orchestration, lifecycle management, progress callbacks, cancellation, timeout handling, health checks, and exception translation. The Rust side (M2, frozen) owns rendering, timeline, image processing, motion, effects, subtitles, compositor, encoder, and exporter. Communication remains subprocess stdin/stdout JSON. There is no PyO3, no FFI, no ctypes, no shared libraries, no sockets, no HTTP, no gRPC. Every component is independently testable, deterministic, and free of global mutable state.

**Module:** `docshort.renderer`
**Source path:** `src/docshort/renderer/`
**Language:** Python 3.10+
**Layer:** Orchestration (Layer 2)
**Dependencies:** Configuration (Layer 1) only

---

## 2. Goals

- Introduce `RendererProcess` — a formal subprocess lifecycle manager with a defined state machine (UNINITIALIZED → STARTING → HEALTHY → RENDERING → COMPLETED → HEALTHY → SHUTTING_DOWN → TERMINATED).
- Introduce `RendererManager` — a high-level orchestration class that owns provider lifecycle, health monitoring, process recovery, and thread-safe render dispatch.
- Introduce a typed IPC protocol layer (`IpcRequest`, `IpcProgress`, `IpcSuccessResult`, `IpcErrorResult`) with deterministic JSON serialization and strict wire format validation.
- Refactor `RustRendererProvider` to delegate subprocess management to `RendererProcess` while preserving the `RendererProvider` protocol contract.
- Implement complete exception translation: every Rust `RenderError` variant maps to a specific Python exception with stage metadata.
- Implement structured progress callback handling with stage-aware parsing, batched updates, and thread-safe delivery.
- Implement cancellation via `threading.Event` with subprocess termination on cancel.
- Implement configurable timeouts with graceful degradation (SIGTERM → SIGKILL).
- Implement health check system with configurable intervals and automatic recovery.
- Implement process reuse: executable discovery is cached, provider is reusable across renders, and failed processes are automatically restarted.
- Achieve mypy --strict clean, ruff clean, 100% deterministic behavior.
- Achieve ≥ 150 unit tests and ≥ 30 integration tests.

---

## 3. Non-Goals

- Modifying the Rust binary (M2 is frozen; no production code changes except verified bug fixes).
- Persistent process mode (requires Rust binary changes to accept multiple stdin requests).
- GPU-accelerated rendering.
- Distributed rendering across multiple machines.
- Real-time preview mode.
- Plugin loading or WASM execution.
- Network asset fetching.
- Hardware-accelerated encoding.
- Multiple output formats (only MP4).
- Audio Engine FFI or FFmpeg Engine FFI (deferred to future milestones).
- Process pooling across multiple Rust binaries.
- Request queuing or priority scheduling.

---

## 4. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Python Platform                              │
│                                                                     │
│   RendererManager                                                   │
│   ├── health monitoring (periodic)                                  │
│   ├── process recovery (auto-restart on failure)                    │
│   └── thread-safe render dispatch                                   │
│       │                                                             │
│       ▼                                                             │
│   RustRendererProvider (implements RendererProvider protocol)        │
│       │                                                             │
│       ▼                                                             │
│   RendererProcess (subprocess lifecycle manager)                    │
│   ├── state machine: UNINITIALIZED → STARTING → HEALTHY → ...      │
│   ├── stdin/stdout JSON communication                               │
│   ├── progress line parsing                                         │
│   ├── cancellation via threading.Event                              │
│   └── timeout with graceful degradation                             │
│       │                                                             │
│       ▼                                                             │
│   IpcClient (typed IPC protocol layer)                              │
│   ├── IpcRequest → stdin JSON                                       │
│   ├── stdout JSON → IpcProgress / IpcSuccessResult / IpcErrorResult │
│   └── deterministic serialization (sorted keys, compact)            │
│                                                                     │
│   stdin JSON ──────── subprocess ──────── stdout JSON               │
│                          │                                          │
└──────────────────────────┼──────────────────────────────────────────┘
                           │
┌──────────────────────────┼──────────────────────────────────────────┐
│                     renderer-cli (M2, frozen)                        │
│                     (binary entry point)                             │
│                     --render | --validate | --inspect                │
│                     --version | --health | --benchmark               │
└─────────────────────────────────────────────────────────────────────┘
```

### 4.1 Layer Hierarchy

| Layer | Component | Responsibility |
|---|---|---|
| Orchestration | `RendererManager` | Provider lifecycle, health monitoring, process recovery, thread-safe dispatch |
| Provider | `RustRendererProvider` | RendererProvider protocol implementation, executable discovery, request building |
| Process | `RendererProcess` | Subprocess spawn, communicate, timeout, cancel, state machine |
| Protocol | `IpcClient` | Typed IPC messages, deterministic JSON, wire format validation |
| Models | `RendererRequest`, `RendererProgress`, `RendererResult` | Immutable data models (M1, unchanged) |
| Exceptions | `RendererError` hierarchy | Structured error types with stage metadata (M1, extended) |

### 4.2 Data Flow

```
1.  Caller invokes RendererManager.render(request, callback)
2.  RendererManager validates provider health
3.  RendererManager delegates to RustRendererProvider.render()
4.  RustRendererProvider validates request via validate_renderer_request()
5.  RustRendererProvider creates RendererProcess
6.  RendererProcess spawns subprocess (renderer --render)
7.  IpcClient serializes IpcRequest → deterministic JSON
8.  RendererProcess writes JSON to stdin, closes stdin
9.  Rust reads stdin, renders, writes progress + result to stdout
10. RendererProcess reads all stdout lines, returns raw text
11. IpcClient parses stdout lines via IpcStdoutParser
12. IpcStdoutParser forwards IpcProgress to progress_callback
13. IpcStdoutParser parses final line into IpcSuccessResult or IpcErrorResult
14. IpcClient translates IPC result to typed result
15. RustRendererProvider translates to RendererResult
16. RendererManager returns RendererResult to caller
```

---

## 5. Module Layout

```
src/docshort/renderer/
├── __init__.py                 # Module exports, __all__
├── models.py                   # RendererRequest, RendererProgress, RendererResult (M1, unchanged)
├── exceptions.py               # RendererError hierarchy (M1, extended with new variants)
├── provider.py                 # RendererProvider protocol (M1, unchanged)
├── validator.py                # validate_renderer_request() (M1, unchanged)
├── renderer.py                 # Renderer orchestration (M1, unchanged)
├── ipc/
│   ├── __init__.py             # IPC sub-package exports
│   ├── client.py               # IpcClient — typed IPC protocol layer
│   ├── messages.py             # IpcRequest, IpcProgress, IpcSuccessResult, IpcErrorResult
│   ├── serializer.py           # Deterministic JSON serialization
│   └── parser.py               # Parse stdout lines into typed messages
├── process/
│   ├── __init__.py             # Process sub-package exports
│   ├── renderer_process.py     # RendererProcess — subprocess lifecycle manager
│   ├── state.py                # ProcessState enum and transition rules
│   └── timeout.py              # TimeoutConfig, timeout enforcement
├── providers/
│   ├── __init__.py             # Updated package exports
│   ├── base.py                 # RustProviderConfig (M1, extended)
│   └── rust_provider.py        # RustRendererProvider (M1, refactored to use RendererProcess)
├── manager/
│   ├── __init__.py             # Manager sub-package exports
│   └── renderer_manager.py     # RendererManager — high-level orchestration
└── tests/
    ├── __init__.py
    ├── test_ipc_client.py
    ├── test_ipc_messages.py
    ├── test_ipc_serializer.py
    ├── test_ipc_parser.py
    ├── test_renderer_process.py
    ├── test_process_state.py
    ├── test_timeout.py
    ├── test_rust_provider_refactored.py
    ├── test_renderer_manager.py
    ├── test_exception_translation.py
    ├── test_health_checks.py
    ├── test_cancellation.py
    ├── test_integration.py
    └── fixtures/
        ├── sample_request.json
        ├── sample_progress.json
        ├── sample_success.json
        ├── sample_error.json
        └── sample_aitl.json
```

---

## 6. Public API — RendererProcess

```python
class RendererProcess:
    """Subprocess lifecycle manager for the Rust renderer.

    Manages a single subprocess instance through its lifecycle:
    spawn → communicate → shutdown.

    ``RendererProcess`` owns the subprocess handle and enforces
    the lifecycle state machine.  It does NOT know about the
    ``RendererProvider`` protocol, request validation, result
    interpretation, or IPC message parsing.  It handles raw
    stdin/stdout I/O only.

    Each ``RendererProcess`` instance is single-use: after
    ``shutdown()`` or ``kill()``, a new instance must be created.

    Args:
        executable: Path to the Rust renderer executable.
        timeout: Subprocess timeout configuration.
        verbose: Enable verbose (DEBUG) logging in subprocess.
        trace: Enable trace (TRACE) logging in subprocess.

    Raises:
        RendererProviderError: If the subprocess cannot be started.

    Usage::

        process = RendererProcess(
            executable="/path/to/docshort-renderer",
            timeout=TimeoutConfig(render_seconds=300.0),
        )
        process.start()
        result = process.communicate(request_json, progress_callback)
        process.shutdown()

    """

    def __init__(
        self,
        executable: str,
        timeout: TimeoutConfig | None = None,
        verbose: bool = False,
        trace: bool = False,
    ) -> None: ...

    # -- Lifecycle --

    def start(self) -> None:
        """Start the subprocess.

        Transitions: UNINITIALIZED → STARTING → HEALTHY

        Raises:
            RendererProviderError: If the subprocess fails to start.
        """
        ...

    def communicate(
        self,
        request_json: str,
    ) -> str:
        """Write request to stdin and read full stdout.

        Transitions: HEALTHY → RENDERING → COMPLETED

        Writes ``request_json`` to the subprocess stdin, closes
        stdin, and reads all stdout lines.  Returns the complete
        stdout text (multiple JSON lines).

        This method does NOT parse stdout.  Parsing is handled
        by ``IpcClient`` (protocol layer).

        Args:
            request_json: Deterministic JSON string to write to stdin.

        Returns:
            The complete stdout text (multiple JSON lines).

        Raises:
            RendererProviderError: On timeout, I/O error, or
                non-zero exit code.
        """
        ...

    def shutdown(self) -> None:
        """Graceful shutdown (SIGTERM, wait, SIGKILL if needed).

        Transitions: any → SHUTTING_DOWN → TERMINATED
        """
        ...

    def kill(self) -> None:
        """Forceful termination (SIGKILL).

        Transitions: any → TERMINATED
        """
        ...

    # -- State --

    @property
    def state(self) -> ProcessState:
        """Current lifecycle state."""
        ...

    @property
    def pid(self) -> int | None:
        """Process ID, or None if not started."""
        ...

    @property
    def returncode(self) -> int | None:
        """Return code, or None if still running."""
        ...

    # -- Health --

    def is_alive(self) -> bool:
        """Whether the subprocess is still running."""
        ...
```

---

## 7. Public API — RustRendererProvider

```python
class RustRendererProvider:
    """Subprocess-based ``RendererProvider`` for the Rust renderer.

    Communicates with the Rust renderer executable via
    ``RendererProcess``.  Discovers and validates the executable.
    Translates subprocess results into ``RendererResult``.

    The provider is reusable across multiple render calls.
    The executable is discovered once and cached.

    Args:
        config: Configuration for the provider.  When ``None``,
            a default ``RustProviderConfig`` is used.

    Raises:
        RendererProviderError: If the executable cannot be found
            or validated.

    Usage::

        provider = RustRendererProvider()
        result = provider.render(request)

    """

    def __init__(
        self,
        config: RustProviderConfig | None = None,
    ) -> None: ...

    # -- RendererProvider protocol --

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        """Render a documentary from the given request.

        Creates a ``RendererProcess``, sends the request, and
        returns the result.

        Args:
            request: The rendering request.
            progress_callback: Optional callback for progress.

        Returns:
            A ``RendererResult``.

        Raises:
            RendererProviderError: On subprocess or IPC failure.
            RendererValidationError: On request validation failure.
        """
        ...

    # -- Validation --

    def validate(
        self,
        request: RendererRequest,
    ) -> RendererResult:
        """Validate an AITL document (dry run).

        Args:
            request: The rendering request.

        Returns:
            A ``RendererResult`` with validation metadata.

        Raises:
            RendererProviderError: On subprocess or IPC failure.
        """
        ...

    def inspect(
        self,
        request: RendererRequest,
    ) -> RendererResult:
        """Inspect an AITL document (metadata only).

        Args:
            request: The rendering request.

        Returns:
            A ``RendererResult`` with project metadata.

        Raises:
            RendererProviderError: On subprocess or IPC failure.
        """
        ...

    # -- Health --

    def health_check(self) -> bool:
        """Check if the Rust renderer is healthy.

        Returns:
            ``True`` if healthy.

        Raises:
            RendererProviderError: If the check fails.
        """
        ...

    def detect_version(self) -> str:
        """Detect the version of the Rust renderer.

        Returns:
            Version string (e.g. ``"0.30.0"``).

        Raises:
            RendererProviderError: If detection fails.
        """
        ...

    # -- Properties --

    @property
    def config(self) -> RustProviderConfig:
        """The provider configuration (deep copy)."""
        ...

    @property
    def resolved_executable(self) -> str | None:
        """The resolved executable path, or None."""
        ...

    @property
    def is_healthy(self) -> bool:
        """Whether the provider is in a healthy state."""
        ...
```

---

## 8. Public API — RendererManager

```python
class RendererManager:
    """High-level orchestration for the Rust rendering engine.

    Manages provider lifecycle, health monitoring, process recovery,
    and thread-safe render dispatch.  The manager is the primary
    entry point for rendering operations.

    ``RendererManager`` owns the ``RustRendererProvider`` and
    ensures it remains healthy.  On provider failure, the manager
    attempts automatic recovery (re-discovery, health check).

    The manager is thread-safe: multiple threads may call
    ``render()`` concurrently (serialized by the provider).

    Args:
        provider: Optional ``RustRendererProvider`` instance.
            When ``None``, a default provider is created.
        health_check_interval: Seconds between automatic health
            checks.  ``None`` disables automatic checks.

    Usage::

        manager = RendererManager()
        result = manager.render(request, progress_callback=callback)

    With config::

        config = RustProviderConfig(
            executable_path="/usr/local/bin/docshort-renderer",
            timeout_seconds=300.0,
        )
        manager = RendererManager(
            provider=RustRendererProvider(config=config),
        )

    """

    def __init__(
        self,
        provider: RustRendererProvider | None = None,
        health_check_interval: float | None = 30.0,
    ) -> None: ...

    # -- Primary API --

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        """Render a documentary.

        Validates the provider, delegates to the provider, and
        handles recovery on failure.

        Args:
            request: The rendering request.
            progress_callback: Optional progress callback.

        Returns:
            A ``RendererResult``.

        Raises:
            RendererValidationError: On request validation failure.
            RendererProviderError: On provider failure (after
                recovery attempts exhausted).
        """
        ...

    def validate(
        self,
        request: RendererRequest,
    ) -> RendererResult:
        """Validate an AITL document (dry run).

        Args:
            request: The rendering request.

        Returns:
            A ``RendererResult`` with validation metadata.

        Raises:
            RendererProviderError: On provider failure.
        """
        ...

    def inspect(
        self,
        request: RendererRequest,
    ) -> RendererResult:
        """Inspect an AITL document (metadata only).

        Args:
            request: The rendering request.

        Returns:
            A ``RendererResult`` with project metadata.

        Raises:
            RendererProviderError: On provider failure.
        """
        ...

    # -- Health --

    def health_check(self) -> bool:
        """Check if the renderer is healthy.

        Returns:
            ``True`` if healthy.
        """
        ...

    def start_health_monitor(self) -> None:
        """Start the background health check thread.

        The thread periodically calls ``health_check()`` and
        logs warnings on failure.
        """
        ...

    def stop_health_monitor(self) -> None:
        """Stop the background health check thread."""
        ...

    # -- Lifecycle --

    def shutdown(self) -> None:
        """Shut down the manager and release resources.

        Stops the health monitor and releases the provider.
        """
        ...

    # -- Properties --

    @property
    def provider(self) -> RustRendererProvider:
        """The underlying provider."""
        ...

    @property
    def is_healthy(self) -> bool:
        """Whether the manager is in a healthy state."""
        ...
```

---

## 9. IPC Protocol Specification

### 9.1 Wire Format Rules

- All JSON is serialized with sorted keys and compact separators `(",", ":")`.
- No trailing whitespace.
- Request JSON is written to stdin as a single line.
- Progress updates are written to stdout, one JSON object per line.
- The final result is the last JSON object on stdout.
- stderr is reserved for logging (Rust `tracing` output).
- All JSON is UTF-8 encoded.

### 9.2 Input Schema (IpcRequest)

```json
{
  "input_path": "/path/to/aitl.json",
  "output_path": "/path/to/output.mp4",
  "options": {
    "fps": 24,
    "resolution": { "width": 1920, "height": 1080 },
    "video_codec": "h264",
    "audio_codec": "aac",
    "quality": "high",
    "threads": 0
  }
}
```

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `input_path` | string | yes | — | Path to AITL JSON file |
| `output_path` | string | yes | — | Path for output MP4 |
| `options` | object | no | `{}` | Rendering options |
| `options.fps` | u32 | no | `24` | Frames per second |
| `options.resolution.width` | u32 | no | `1920` | Output width in pixels |
| `options.resolution.height` | u32 | no | `1080` | Output height in pixels |
| `options.video_codec` | string | no | `"h264"` | Video codec |
| `options.audio_codec` | string | no | `"aac"` | Audio codec |
| `options.quality` | string | no | `"high"` | Quality preset |
| `options.threads` | u32 | no | `0` | Thread count (0 = auto) |

### 9.3 Progress Schema (IpcProgress)

```json
{"stage": "render", "current": 150, "total": 300}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `stage` | string | yes | Pipeline stage name |
| `current` | u64 | yes | Current progress counter |
| `total` | u64 | yes | Total items in stage |

| Stage | Meaning |
|---|---|
| `parse` | AITL JSON parsing |
| `assets` | Asset resolution and loading |
| `schedule` | Frame schedule construction |
| `render` | Frame rendering (compositing) |
| `encode` | Video/audio encoding via FFmpeg |
| `mux` | Final muxing into MP4 |
| `verify` | Output verification |

### 9.4 Success Schema (IpcSuccessResult)

```json
{
  "success": true,
  "output_path": "/path/to/output.mp4",
  "duration_seconds": 12.5,
  "total_frames": 300,
  "metadata": {
    "render_time_ms": 8500,
    "frames_per_second": 35.3,
    "resolution": "1920x1080",
    "video_codec": "h264",
    "audio_codec": "aac"
  }
}
```

### 9.5 Error Schema (IpcErrorResult)

```json
{
  "success": false,
  "error": {
    "message": "Asset not found: image_001.png",
    "stage": "asset_load",
    "cause": "No such file or directory (os error 2)"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `success` | bool | yes | Always `false` for errors |
| `error.message` | string | yes | Human-readable error description |
| `error.stage` | string | yes | Pipeline stage where error occurred |
| `error.cause` | string | no | Underlying cause |

### 9.6 Exit Codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | General error (parse, asset, encode, IO) |
| `2` | Invalid input (validation failure) |
| `3` | FFmpeg not found |

---

## 10. Lifecycle State Machine

### 10.1 States

```
UNINITIALIZED
    │
    │  start()
    ▼
STARTING
    │
    │  subprocess spawned, PID assigned
    ▼
HEALTHY
    │
    │  communicate()
    ▼
RENDERING
    │
    │  render complete (success or error)
    ▼
COMPLETED
    │
    │  (implicit return to HEALTHY for reuse)
    ▼
HEALTHY
    │
    │  shutdown()
    ▼
SHUTTING_DOWN
    │
    │  process exited or SIGKILL
    ▼
TERMINATED
```

### 10.2 Failure Transitions

```
HEALTHY ──── subprocess crash ────► TERMINATED
RENDERING ── timeout ──────────────► SHUTTING_DOWN ──► TERMINATED
STARTING ─── spawn failure ────────► TERMINATED
HEALTHY ──── I/O error ────────────► TERMINATED
```

### 10.3 Recovery Rules

- On `TERMINATED` state, a new `RendererProcess` instance must be created.
- `RendererManager` handles recovery by creating a new `RendererProcess` on failure.
- Maximum recovery attempts: 2 (configurable). After exhaustion, propagate `RendererProviderError`.

### 10.4 State Transition Table

| Current State | Event | Next State | Action |
|---|---|---|---|
| UNINITIALIZED | `start()` | STARTING | Spawn subprocess |
| STARTING | PID assigned | HEALTHY | Log startup |
| HEALTHY | `communicate()` | RENDERING | Write stdin, read stdout |
| RENDERING | result received | COMPLETED | Parse result |
| COMPLETED | reset | HEALTHY | Ready for next render |
| any | `shutdown()` | SHUTTING_DOWN | Send SIGTERM |
| SHUTTING_DOWN | process exited | TERMINATED | Cleanup |
| SHUTTING_DOWN | timeout | TERMINATED | Send SIGKILL |
| any | `kill()` | TERMINATED | Send SIGKILL |
| STARTING | spawn error | TERMINATED | Log error |
| HEALTHY | process crash | TERMINATED | Log error |
| RENDERING | timeout | SHUTTING_DOWN | Log timeout |

---

## 11. Internal Modules — IPC Client

### 11.1 `ipc/client.py` — IpcClient

The `IpcClient` is the typed IPC protocol layer. It serializes `IpcRequest` to stdin, delegates raw I/O to `RendererProcess`, reads stdout via `IpcStdoutParser`, and returns typed results.

```python
class IpcClient:
    """Typed IPC protocol layer for Rust renderer communication.

    Serializes requests, delegates I/O to ``RendererProcess``,
    parses stdout via ``IpcStdoutParser``, and returns typed results.

    This class is stateless: it operates on a per-call basis.
    """

    def send_request(
        self,
        process: RendererProcess,
        request: IpcRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> IpcSuccessResult | IpcErrorResult:
        """Send a request and return the typed result.

        1. Serialize ``request`` to deterministic JSON.
        2. Call ``process.communicate(json)`` to get raw stdout.
        3. Parse stdout via ``IpcStdoutParser``.
        4. Return typed result.

        Args:
            process: An active ``RendererProcess``.
            request: The IPC request.
            progress_callback: Optional progress callback.

        Returns:
            ``IpcSuccessResult`` or ``IpcErrorResult``.

        Raises:
            RendererProviderError: On IPC failure.
        """
        ...
```

### 11.2 `ipc/messages.py` — Typed Messages

```python
@dataclass(frozen=True)
class IpcRequest:
    """IPC request message."""
    input_path: str
    output_path: str
    options: IpcRequestOptions | None = None

@dataclass(frozen=True)
class IpcRequestOptions:
    """Optional rendering options."""
    fps: int | None = None
    resolution_width: int | None = None
    resolution_height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    quality: str | None = None
    threads: int | None = None

@dataclass(frozen=True)
class IpcProgress:
    """IPC progress message."""
    stage: str
    current: int
    total: int

@dataclass(frozen=True)
class IpcSuccessResult:
    """IPC success result message."""
    success: bool
    output_path: str
    duration_seconds: float
    total_frames: int
    metadata: dict[str, Any] | None = None

@dataclass(frozen=True)
class IpcErrorResult:
    """IPC error result message."""
    success: bool
    message: str
    stage: str
    cause: str | None = None
```

### 11.3 `ipc/serializer.py` — Deterministic Serialization

```python
def serialize_request(request: IpcRequest) -> str:
    """Serialize an IpcRequest to deterministic JSON.

    Uses sorted keys, compact separators, and omits None fields.

    Args:
        request: The request to serialize.

    Returns:
        A JSON string.
    """
    ...

def serialize_to_deterministic_json(data: dict[str, Any]) -> str:
    """Serialize a dictionary to deterministic JSON.

    Keys are sorted alphabetically.  Compact separators.
    No trailing whitespace.
    """
    ...
```

### 11.4 `ipc/parser.py` — Stdout Parser

```python
class IpcStdoutParser:
    """Parse stdout lines from the Rust renderer.

    Used by ``IpcClient`` to parse the raw stdout text returned
    by ``RendererProcess.communicate()``.

    Progress lines are forwarded to the callback.
    The final line is parsed as the result.
    """

    def parse_lines(
        self,
        stdout: str,
        progress_callback: RendererProgressCallback | None = None,
    ) -> IpcSuccessResult | IpcErrorResult:
        """Parse all stdout lines.

        Args:
            stdout: Full stdout text from ``RendererProcess``.
            progress_callback: Optional progress callback.

        Returns:
            The parsed result (success or error).

        Raises:
            RendererProviderError: If no valid result found.
        """
        ...
```

---

## 12. Internal Modules — Exception Translation

### 12.1 Rust → Python Exception Mapping

Every Rust `RenderError` variant is serialized to JSON via the IPC layer and translated to a specific Python exception:

| Rust Error Variant | Rust `stage` | Python Exception | Python `stage` |
|---|---|---|---|
| `Validation` | any | `RendererValidationError` | from Rust error |
| `Asset` | any | `RendererProviderError` | from Rust error |
| `Timeline` | any | `RendererProviderError` | from Rust error |
| `Decode` | any | `RendererProviderError` | from Rust error |
| `Encode` | any | `RendererProviderError` | from Rust error |
| `Io` | any | `RendererProviderError` | from Rust error |
| `Ipc` | any | `RendererProviderError` | from Rust error |
| `Ffmpeg` | any | `RendererProviderError` | from Rust error |
| `Internal` | any | `RendererInternalError` | from Rust error |

### 12.2 IPC-Level Error Translation

| Error Condition | Python Exception | `stage` |
|---|---|---|
| Subprocess timeout | `RendererProviderError` | `"timeout"` |
| Subprocess not found | `RendererProviderError` | `"discovery"` |
| Non-zero exit code (error JSON) | mapped from Rust variant | from Rust error |
| Non-zero exit code (no JSON) | `RendererProviderError` | `"subprocess"` |
| Invalid JSON on stdout | `RendererProviderError` | `"response_parse"` |
| Empty stdout | `RendererProviderError` | `"response_parse"` |
| I/O error reading stdout | `RendererProviderError` | `"subprocess"` |
| OS error starting process | `RendererProviderError` | `"subprocess"` |

### 12.3 Translation Function

```python
def translate_error(
    error_data: dict[str, Any],
) -> RendererError:
    """Translate an IPC error response to a Python exception.

    Args:
        error_data: The parsed error JSON from the Rust renderer.

    Returns:
        A ``RendererError`` subclass instance.
    """
    ...
```

### 12.4 Extended Exception Hierarchy

```python
class RendererError(Exception):
    """Base exception."""
    stage: str | None
    path: str | None

class RendererValidationError(RendererError):
    """Validation failure."""

class RendererProviderError(RendererError):
    """Provider failure (subprocess, IPC, encoding, etc.)."""

class RendererInternalError(RendererError):
    """Unexpected internal error."""

class RendererTimeoutError(RendererProviderError):
    """Subprocess timeout (stage='timeout')."""

class RendererProcessError(RendererProviderError):
    """Process lifecycle error (stage='subprocess')."""

class RendererResponseError(RendererProviderError):
    """Invalid IPC response (stage='response_parse')."""
```

---

## 13. Internal Modules — Configuration Models

### 13.1 `RustProviderConfig` (Extended)

```python
@dataclass(frozen=True)
class RustProviderConfig:
    """Configuration for the Rust Renderer provider.

    Attributes:
        executable_path: Explicit path to the renderer.
        timeout_seconds: Default subprocess timeout.
        render_timeout_seconds: Timeout for render operations.
        search_paths: Additional directories to search.
        version_flag: CLI flag for version detection.
        health_flag: CLI flag for health check.
        render_flag: CLI flag for rendering mode.
        validate_flag: CLI flag for validation mode.
        inspect_flag: CLI flag for inspection mode.
        verbose: Enable verbose logging in subprocess.
        trace: Enable trace logging in subprocess.
        max_recovery_attempts: Maximum automatic recovery attempts.
    """
    executable_path: str | None = None
    timeout_seconds: float = 600.0
    render_timeout_seconds: float = 1800.0
    search_paths: tuple[Path, ...] = ()
    version_flag: str = "--version"
    health_flag: str = "--health"
    render_flag: str = "--render"
    validate_flag: str = "--validate"
    inspect_flag: str = "--inspect"
    verbose: bool = False
    trace: bool = False
    max_recovery_attempts: int = 2
```

### 13.2 `TimeoutConfig`

```python
@dataclass(frozen=True)
class TimeoutConfig:
    """Timeout configuration for subprocess operations.

    Attributes:
        render_seconds: Maximum seconds for a render operation.
        health_check_seconds: Maximum seconds for a health check.
        version_seconds: Maximum seconds for version detection.
        shutdown_grace_seconds: Seconds to wait for graceful
            shutdown before SIGKILL.
    """
    render_seconds: float = 1800.0
    health_check_seconds: float = 30.0
    version_seconds: float = 10.0
    shutdown_grace_seconds: float = 5.0
```

---

## 14. Internal Modules — Progress Callback System

### 14.1 Progress Parsing

Progress lines from stdout are parsed into `IpcProgress` instances and forwarded to the caller's callback:

```python
def parse_progress_line(line: str) -> IpcProgress | None:
    """Parse a single stdout line as a progress update.

    Returns:
        An ``IpcProgress`` if the line is a valid progress message,
        or ``None`` if it is not.
    """
    ...
```

### 14.2 Thread-Safe Delivery

- The progress callback is invoked from the thread reading stdout.
- Callers must ensure their callback is thread-safe if used from multiple threads.
- The `RendererManager` serializes render calls, so concurrent callbacks are sequential.

### 14.3 Stage Mapping

The Rust `Stage` enum values map directly to Python strings:

| Rust Stage | Python String |
|---|---|
| `Parse` | `"parse"` |
| `Assets` | `"assets"` |
| `Schedule` | `"schedule"` |
| `Render` | `"render"` |
| `Encode` | `"encode"` |
| `Mux` | `"mux"` |
| `Verify` | `"verify"` |

---

## 15. Internal Modules — Cancellation & Timeout

### 15.1 Cancellation

```python
class CancellationToken:
    """Thread-safe cancellation token.

    Usage::

        token = CancellationToken()
        # In render thread:
        if token.is_cancelled:
            raise RendererProviderError("Cancelled.", stage="cancellation")
        # From another thread:
        token.cancel()
    """

    def __init__(self) -> None:
        self._event: threading.Event = threading.Event()

    def cancel(self) -> None:
        """Request cancellation."""
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        """Whether cancellation has been requested."""
        return self._event.is_set()

    def reset(self) -> None:
        """Reset the cancellation state."""
        self._event.clear()
```

### 15.2 Timeout Enforcement

- `RendererProcess.communicate()` uses `subprocess.Popen` with a configurable timeout.
- On timeout: send SIGTERM to the process, wait `shutdown_grace_seconds`, then SIGKILL.
- Timeout raises `RendererTimeoutError` (subclass of `RendererProviderError`).
- Health check and version detection use their own timeout configs.

### 15.3 Graceful Degradation

```
1. Timeout detected
2. Send SIGTERM to subprocess
3. Wait shutdown_grace_seconds (default: 5s)
4. If still running, send SIGKILL
5. Wait for process to exit
6. Raise RendererTimeoutError with stage="timeout"
```

---

## 16. Internal Modules — Health Check System

### 16.1 Health Check Protocol

```python
def check_health(executable: str, timeout: float = 30.0) -> bool:
    """Execute ``<executable> --health`` and check the result.

    Returns:
        ``True`` if the health check passes.

    Raises:
        RendererProviderError: If the check fails.
    """
    ...
```

### 16.2 Automatic Health Monitoring

- `RendererManager` optionally starts a background thread that periodically calls `health_check()`.
- Default interval: 30 seconds.
- On health check failure: log a warning, attempt recovery.
- The health monitor thread is a daemon thread (does not prevent process exit).

### 16.3 Recovery Strategy

```
Health check fails
  → Log warning
  → Attempt re-executable discovery
  → If discovery fails → set provider unhealthy
  → Next render() call → attempt recovery
  → If recovery exhausted → raise RendererProviderError
```

---

## 17. Internal Modules — Process Pool & Reuse

### 17.1 Process Reuse Strategy

Since the Rust binary exits after each render, "reuse" means:

1. **Executable discovery caching:** The executable path is discovered once and cached. Subsequent renders skip discovery.
2. **Provider reuse:** The `RustRendererProvider` instance is reusable across renders. Configuration is preserved.
3. **Automatic restart:** If a subprocess crashes, a new `RendererProcess` is created on the next render.
4. **No persistent mode:** Each render spawns a new subprocess. Persistent mode requires Rust binary changes (future milestone).

### 17.2 RendererProcess Lifecycle per Render

```
RendererProcess.__init__()  → UNINITIALIZED
RendererProcess.start()     → STARTING → HEALTHY
RendererProcess.communicate() → RENDERING → COMPLETED
RendererProcess.shutdown()  → SHUTTING_DOWN → TERMINATED
```

### 17.3 RendererManager Recovery

```
Render fails with RendererProviderError
  → Check if error is recoverable (subprocess crash, I/O error)
  → If recoverable and attempts < max_recovery_attempts:
      → Log recovery attempt
      → Increment attempt counter
      → Retry render
  → If not recoverable or attempts exhausted:
      → Reset attempt counter
      → Raise RendererProviderError
```

---

## 18. Error Hierarchy

### 18.1 Complete Hierarchy

```
RendererError
├── RendererValidationError      (validation failures)
├── RendererProviderError        (provider failures)
│   ├── RendererTimeoutError     (subprocess timeout)
│   ├── RendererProcessError     (process lifecycle error)
│   └── RendererResponseError    (invalid IPC response)
└── RendererInternalError        (unexpected internal errors)
```

### 18.2 Error Construction

All exceptions carry:
- `message`: Human-readable error description.
- `stage`: Pipeline stage identifier (optional).
- `path`: Field path indicating the source (optional).

```python
error = RendererProviderError(
    "Rust renderer timed out after 1800s.",
    stage="timeout",
)
error.__cause__ = timeout_exception  # Preserve original cause
```

### 18.3 Stage Values

| Stage | Meaning |
|---|---|
| `"initialization"` | Provider initialization failure |
| `"discovery"` | Executable discovery failure |
| `"validation"` | Request validation failure |
| `"subprocess"` | Subprocess start/communication failure |
| `"timeout"` | Subprocess timeout |
| `"cancellation"` | Render cancelled by caller |
| `"response_parse"` | Invalid IPC response |
| `"render"` | Rust rendering error (from IPC) |
| `"asset_load"` | Rust asset loading error (from IPC) |
| `"timeline"` | Rust timeline error (from IPC) |
| `"decode"` | Rust decode error (from IPC) |
| `"encode"` | Rust encode error (from IPC) |
| `"io"` | Rust I/O error (from IPC) |
| `"ipc"` | Rust IPC error (from IPC) |
| `"ffmpeg"` | Rust FFmpeg error (from IPC) |
| `"internal"` | Rust internal error (from IPC) |

---

## 19. Performance Targets

| Metric | Target | Measurement |
|---|---|---|
| Provider initialization (first call) | < 500 ms | Time from `RendererManager()` to first `render()` |
| Provider initialization (cached) | < 10 ms | Time from `render()` call to subprocess spawn |
| Subprocess spawn | < 250 ms | Time from `Popen` to first stdout output |
| IPC overhead (Python side) | < 10 ms | Time to serialize request + parse result |
| JSON serialization | < 5 ms | Time to serialize IpcRequest |
| JSON deserialization | < 5 ms | Time to parse IpcSuccessResult |
| Progress callback delivery | < 1 ms | Time from stdout line to callback invocation |
| Health check | < 500 ms | Time to execute `--health` and parse result |
| Version detection | < 500 ms | Time to execute `--version` and parse result |
| Cancellation response | < 500 ms | Time from `cancel()` to subprocess termination |
| Recovery attempt | < 2 s | Time to detect failure and re-spawn subprocess |

---

## 20. Concurrency Model

### 20.1 Thread Safety

- `RendererManager.render()` is thread-safe: protected by a `threading.Lock`.
- `RendererProcess` is single-threaded: one process, one thread at a time.
- `CancellationToken` uses `threading.Event` (thread-safe by design).
- Progress callbacks are invoked from the I/O thread; callers must ensure callback thread safety.

### 20.2 Serialization

- Render calls are serialized by `RendererManager` (one at a time).
- Health check runs on a separate daemon thread.
- No shared mutable state between threads (except the cancellation token).

### 20.3 No Async

- All I/O is synchronous (`subprocess.Popen`, `threading.Thread`).
- No asyncio, no event loop, no coroutines.
- Future milestone: async support if needed.

---

## 21. Memory Management

### 21.1 Subprocess Memory

- The Rust subprocess manages its own memory (M2 target: < 2 GB for 1000-frame render).
- Python side does not hold frame buffers or image data.

### 21.2 Python Memory

- `IpcRequest`, `IpcProgress`, `IpcSuccessResult` are frozen dataclasses (minimal overhead).
- Progress callback receives lightweight `RendererProgress` instances.
- stdout is read line-by-line (not buffered entirely in memory for large outputs).
- No image processing in Python (all pixel work is in Rust).

### 21.3 Resource Cleanup

- `RendererProcess.shutdown()` closes stdin/stdout pipes.
- `RendererProcess.kill()` terminates the process and closes pipes.
- `RendererManager.shutdown()` releases the provider.
- No circular references or leaked file descriptors.

---

## 22. Logging

### 22.1 Python Logging

- Use `logging` module with logger named `docshort.renderer.*`.
- Log levels:
  - `ERROR`: Subprocess failures, unrecoverable errors.
  - `WARNING`: Health check failures, recovery attempts, timeouts.
  - `INFO`: Render start/completion, health check pass, version detection.
  - `DEBUG`: Subprocess command, IPC messages, progress updates.
- Logs go to stderr (via Python logging handlers).

### 22.2 Rust Logging

- Rust `tracing` output goes to stderr (not stdout).
- Python side does not parse stderr (reserved for Rust logging).
- `--verbose` flag enables DEBUG level in Rust.
- `--trace` flag enables TRACE level in Rust.

### 22.3 Structured Logging

```python
logger.info(
    "Render started",
    extra={
        "input_path": request.input_path,
        "output_path": request.output_path,
    },
)
```

---

## 23. Security

### 23.1 Input Validation

- All request fields are validated before subprocess invocation.
- File paths are checked for existence before passing to Rust.
- No shell expansion of paths.
- No command injection via request fields.

### 23.2 Path Safety

- Paths are passed as separate arguments (not shell-interpolated).
- `subprocess.Popen` uses `shell=False` (always).
- No `os.system()` or `subprocess.call(shell=True)`.

### 23.3 Resource Limits

- Configurable subprocess timeout (default: 600s for general, 1800s for render).
- Configurable maximum recovery attempts (default: 2).
- No unbounded memory allocation on the Python side.

---

## 24. Integration Points

### 24.1 Workflow Engine

The `RendererManager` is consumed by the Workflow Engine:

```python
from docshort.renderer.manager import RendererManager

manager = RendererManager()
result = manager.render(request, progress_callback=workflow.on_progress)
```

### 24.2 CLI

The CLI invokes rendering through `RendererManager`:

```python
from docshort.renderer.manager import RendererManager

manager = RendererManager()
result = manager.render(request)
```

### 24.3 Existing Renderer Orchestration

The existing `Renderer` class (M1) continues to work unchanged. It delegates to the `RendererProvider` protocol. The `RustRendererProvider` (refactored in M3) satisfies this protocol.

### 24.4 Test Doubles

The `RendererProvider` protocol enables test doubles:

```python
class MockRendererProvider:
    def render(self, request, progress_callback=None):
        return RendererResult(success=True, output_path="mock.mp4")
```

---

## 25. Testing Strategy

### 25.1 Unit Tests

Target: ≥ 150 unit tests.

**IPC Layer:**
- `test_ipc_messages.py`: IpcRequest, IpcProgress, IpcSuccessResult, IpcErrorResult construction, validation, round-trip.
- `test_ipc_serializer.py`: Deterministic JSON output, sorted keys, compact separators, None omission.
- `test_ipc_parser.py`: Progress line parsing, success result parsing, error result parsing, malformed input, empty stdout.
- `test_ipc_client.py`: Full IPC round-trip with mock subprocess.

**Process Layer:**
- `test_process_state.py`: State machine transitions, invalid transitions, state properties.
- `test_renderer_process.py`: Process spawn, communicate, shutdown, kill, timeout, cancellation.
- `test_timeout.py`: TimeoutConfig validation, timeout enforcement.

**Provider Layer:**
- `test_rust_provider_refactored.py`: Executable discovery, render delegation, health check, version detection, error handling.

**Manager Layer:**
- `test_renderer_manager.py`: Render dispatch, health monitoring, recovery, thread safety, shutdown.

**Exception Layer:**
- `test_exception_translation.py`: All Rust error variants mapped correctly, IPC errors mapped correctly.

**Health & Cancellation:**
- `test_health_checks.py`: Health check success/failure, automatic monitoring, recovery.
- `test_cancellation.py`: CancellationToken, subprocess termination on cancel.

### 25.2 Integration Tests

Target: ≥ 30 integration tests.

- Full render cycle: RendererManager → RustRendererProvider → RendererProcess → mock Rust binary.
- Progress callback delivery end-to-end.
- Cancellation during render.
- Timeout during render.
- Process crash and recovery.
- Health check during idle.
- Health check during render.
- Multiple sequential renders.
- Concurrent render calls (serialized).
- Error propagation from Rust to Python.

### 25.3 Test Fixtures

- `sample_request.json`: Valid IpcRequest JSON.
- `sample_progress.json`: Valid progress line.
- `sample_success.json`: Valid success result.
- `sample_error.json`: Valid error result.
- `sample_aitl.json`: Minimal valid AITL document.
- Mock Rust binary: Shell script that reads stdin and writes stdout.

### 25.4 Architecture Tests

- No `subprocess.call(shell=True)` in production code.
- No `os.system()` in production code.
- No global mutable state.
- All dataclasses are frozen.
- No `print()` in production code (only `logging`).
- No `TODO`, `FIXME`, or `HACK` in source.

---

## 26. Quality Gates

### 26.1 Type Checking

```bash
mypy --strict src/docshort/renderer/
```

Zero errors. All types explicit. No `Any` in public APIs (except `metadata` dicts).

### 26.2 Linting

```bash
ruff check src/docshort/renderer/
```

Zero warnings. All ruff rules enabled.

### 26.3 Formatting

```bash
ruff format --check src/docshort/renderer/
```

Zero changes. All code formatted with ruff.

### 26.4 Tests

```bash
python -m pytest src/docshort/renderer/tests/ -v --tb=short
```

All tests pass. ≥ 150 unit tests, ≥ 30 integration tests.

### 26.5 Coverage

```bash
python -m pytest src/docshort/renderer/tests/ --cov=docshort.renderer --cov-report=term-missing
```

Target: ≥ 95% line coverage for new code.

---

## 27. Milestones

### M3.1 — IPC Layer

**Scope:** `ipc/` sub-package.

- `IpcRequest`, `IpcProgress`, `IpcSuccessResult`, `IpcErrorResult` frozen dataclasses.
- `serialize_request()` deterministic JSON serialization.
- `IpcStdoutParser` stdout line parsing.
- `IpcClient` typed IPC communication.
- `RendererProcess` subprocess lifecycle manager with state machine.
- `ProcessState` enum with transitions.
- `TimeoutConfig` configuration.
- Unit tests for all IPC components.
- Integration tests with mock subprocess.

**Deliverables:** `ipc/` and `process/` sub-packages with ≥ 80 tests.

### M3.2 — RustRendererProvider Refactor

**Scope:** `providers/rust_provider.py`, `providers/base.py`.

**Known Bug Fix:** The existing `_build_command()` passes `--input` and `--output` as CLI arguments, but the Rust binary reads the request from stdin (not CLI args). The refactor must fix this: spawn `renderer --render` (flag only), then write request JSON to stdin via `RendererProcess.communicate()`.

- Refactor `RustRendererProvider` to use `RendererProcess` and `IpcClient`.
- Fix `_build_command()` to spawn with flag only (no `--input`/`--output`).
- Delegate stdin/stdout communication to `RendererProcess.communicate()`.
- Delegate JSON parsing to `IpcClient.send_request()`.
- Add `validate()` and `inspect()` methods (using `--validate` and `--inspect` flags).
- Add `is_healthy` property.
- Update `RustProviderConfig` with new fields.
- Preserve `RendererProvider` protocol contract.
- Exception translation from IPC errors to Python exceptions.
- Unit tests for refactored provider.
- Backward compatibility tests.

**Deliverables:** Updated `providers/` package with ≥ 30 tests.

### M3.3 — RendererManager

**Scope:** `manager/renderer_manager.py`.

- `RendererManager` class with render, validate, inspect.
- Health monitoring (background thread).
- Automatic recovery on failure.
- Thread-safe render dispatch.
- Shutdown and resource cleanup.
- Unit tests for manager.
- Thread safety tests.

**Deliverables:** `manager/` sub-package with ≥ 25 tests.

### M3.4 — End-to-End Integration

**Scope:** `tests/test_integration.py`, fixtures.

- Full render cycle integration tests.
- Progress callback end-to-end.
- Cancellation end-to-end.
- Timeout end-to-end.
- Error propagation end-to-end.
- Mock Rust binary for testing.
- Test fixtures (sample JSON files).
- ≥ 30 integration tests.

**Deliverables:** Integration test suite with ≥ 30 tests.

### M3.5 — Production Hardening

**Scope:** All M3 code.

- Architecture compliance tests (no forbidden patterns).
- mypy --strict clean.
- ruff clean.
- ruff format clean.
- ≥ 95% coverage for new code.
- Documentation (module docstrings, class docstrings, method docstrings).
- Update `__init__.py` exports and `__all__`.
- Update module-level docstring with M3 API.

**Deliverables:** All quality gates passing, documentation complete.

---

## 28. Acceptance Criteria

### Functional

1. **AC-1:** `RendererProcess` correctly manages subprocess lifecycle through all state machine transitions.
2. **AC-2:** `RendererProcess.communicate()` writes deterministic JSON to stdin (not CLI args) and reads stdout correctly.
3. **AC-3:** `RendererProcess.shutdown()` sends SIGTERM, waits, then SIGKILL if needed.
4. **AC-4:** `RendererProcess.kill()` immediately terminates the subprocess.
5. **AC-5:** `IpcClient` serializes `IpcRequest` to deterministic JSON.
6. **AC-6:** `IpcStdoutParser` correctly parses progress lines, success results, and error results.
7. **AC-7:** `IpcStdoutParser` forwards progress lines to the callback.
8. **AC-8:** `RustRendererProvider` spawns `renderer --render` (flag only) and writes request JSON to stdin (fixes existing bug where `--input`/`--output` were passed as CLI args).
9. **AC-9:** `RustRendererProvider.render()` produces a correct `RendererResult` from subprocess output.
10. **AC-10:** `RustRendererProvider.validate()` delegates to `--validate` and returns validation result.
11. **AC-11:** `RustRendererProvider.inspect()` delegates to `--inspect` and returns metadata.
12. **AC-12:** `RustRendererProvider.health_check()` correctly detects healthy/unhealthy state.
13. **AC-13:** `RendererManager.render()` serializes concurrent calls (thread-safe).
14. **AC-14:** `RendererManager` automatically recovers from subprocess failures.
15. **AC-15:** `RendererManager.health_check()` detects and reports health status.
16. **AC-16:** All Rust `RenderError` variants are translated to correct Python exceptions.
17. **AC-17:** Cancellation terminates the subprocess and raises `RendererProviderError`.
18. **AC-18:** Timeout terminates the subprocess and raises `RendererTimeoutError`.
19. **AC-19:** Progress callbacks are invoked for each progress line from stdout.

### Non-Functional

20. **AC-20:** Subprocess spawn < 250 ms (measured by integration test).
21. **AC-21:** IPC overhead (Python side) < 10 ms.
22. **AC-22:** JSON serialization < 5 ms.
23. **AC-23:** JSON deserialization < 5 ms.
24. **AC-24:** Cancellation response < 500 ms.
25. **AC-25:** Health check < 500 ms.

### Quality

26. **AC-26:** `mypy --strict` passes with zero errors.
27. **AC-27:** `ruff check` passes with zero warnings.
28. **AC-28:** `ruff format --check` passes with zero changes.
29. **AC-29:** ≥ 150 unit tests pass.
30. **AC-30:** ≥ 30 integration tests pass.
31. **AC-31:** ≥ 95% line coverage for new code.
32. **AC-32:** No `subprocess.call(shell=True)` in production code.
33. **AC-33:** No global mutable state.
34. **AC-34:** All public APIs documented with docstrings.
35. **AC-35:** All dataclasses are frozen.
36. **AC-36:** No `print()` in production code.
37. **AC-37:** No `TODO`, `FIXME`, or `HACK` in source.

---

## 29. Deliverables

### Source Files

| Package | Files |
|---|---|
| `ipc/` | `__init__.py`, `client.py`, `messages.py`, `serializer.py`, `parser.py` |
| `process/` | `__init__.py`, `renderer_process.py`, `state.py`, `timeout.py` |
| `providers/` | `__init__.py` (updated), `base.py` (updated), `rust_provider.py` (refactored) |
| `manager/` | `__init__.py`, `renderer_manager.py` |
| Root | `exceptions.py` (extended), `__init__.py` (updated) |

### Test Files

| Location | Count |
|---|---|
| `tests/test_ipc_messages.py` | ≥ 15 |
| `tests/test_ipc_serializer.py` | ≥ 10 |
| `tests/test_ipc_parser.py` | ≥ 15 |
| `tests/test_ipc_client.py` | ≥ 10 |
| `tests/test_process_state.py` | ≥ 12 |
| `tests/test_renderer_process.py` | ≥ 15 |
| `tests/test_timeout.py` | ≥ 8 |
| `tests/test_rust_provider_refactored.py` | ≥ 15 |
| `tests/test_renderer_manager.py` | ≥ 15 |
| `tests/test_exception_translation.py` | ≥ 20 |
| `tests/test_health_checks.py` | ≥ 10 |
| `tests/test_cancellation.py` | ≥ 8 |
| `tests/test_integration.py` | ≥ 30 |

### Configuration Files

| File | Description |
|---|---|
| `pyproject.toml` | mypy --strict config, ruff config |

### Documentation Files

| File | Description |
|---|---|
| `renderer/__init__.py` | Updated module docstring with M3 API |
| `ipc/README.md` | IPC protocol documentation |
| `process/README.md` | Process lifecycle documentation |
| `manager/README.md` | Manager orchestration documentation |

---

## 30. Definition of Done

- [ ] All 37 acceptance criteria met
- [ ] ≥ 150 unit tests pass
- [ ] ≥ 30 integration tests pass
- [ ] `mypy --strict` passes with zero errors
- [ ] `ruff check` passes with zero warnings
- [ ] `ruff format --check` passes with zero changes
- [ ] ≥ 95% line coverage for new code
- [ ] No `subprocess.call(shell=True)` in production code
- [ ] No global mutable state
- [ ] All dataclasses are frozen
- [ ] All public APIs documented with docstrings
- [ ] No `print()` in production code
- [ ] No `TODO`, `FIXME`, or `HACK` in source
- [ ] `__init__.py` exports updated
- [ ] Module docstring updated with M3 API

---

## 31. Self Review Checklist

Before requesting review, the implementer must verify:

- [ ] All 37 sections of this specification are implemented
- [ ] All functional requirements addressed
- [ ] All non-functional requirements addressed
- [ ] No TODOs, placeholders, or dead code in source files
- [ ] No `subprocess.call(shell=True)` anywhere
- [ ] No `os.system()` anywhere
- [ ] No global mutable state
- [ ] All dataclasses are frozen
- [ ] All error paths use `RendererError` hierarchy
- [ ] Exception translation covers all Rust error variants
- [ ] State machine transitions are complete and correct
- [ ] IPC protocol matches Rust binary output exactly
- [ ] Deterministic JSON serialization (sorted keys, compact)
- [ ] Thread safety verified for `RendererManager`
- [ ] Cancellation works correctly (subprocess terminated)
- [ ] Timeout works correctly (SIGTERM → SIGKILL)
- [ ] Health check works correctly
- [ ] Recovery works correctly
- [ ] All public APIs documented
- [ ] Tests cover happy path, error paths, and edge cases
- [ ] Documentation updated

---

## 32. Session Log Update Requirements

Before committing, add an entry to `docs/history/SESSION_LOG.md`:

```
### YYYY-MM-DD: TASK-023 M3 — Python Integration Layer

- **Files created**: (list all Python source and test files)
- **Files modified**: (list)
- **Key decisions**: (brief)
- **Status**: DONE
```

---

## 33. Suggested Commit Message

```
feat(renderer): implement Python integration layer (TASK-023 M3)

- Add ipc/ sub-package: typed IPC messages, deterministic serialization, stdout parser
- Add process/ sub-package: RendererProcess lifecycle manager, state machine, timeout
- Add manager/ sub-package: RendererManager orchestration, health monitoring, recovery
- Refactor RustRendererProvider to use RendererProcess
- Extend exception hierarchy with RendererTimeoutError, RendererProcessError, RendererResponseError
- Add complete Rust-to-Python exception translation
- Add ≥ 150 unit tests, ≥ 30 integration tests
- All quality gates pass: mypy --strict, ruff check, ruff format
```

---

## 34. Architecture Rules

### 34.1 Absolute Rules

1. **No mutable globals.** All state is passed via function parameters or struct fields.
2. **No hidden state.** Every function's behavior is determined by its inputs.
3. **No global mutable state.** No module-level mutable variables.
4. **Frozen dataclasses only.** All data models are immutable.
5. **No subprocess shell.** Always `shell=False`.
6. **No os.system.** Always `subprocess.Popen` or `subprocess.run`.
7. **No print().** Only `logging` for output.
8. **No TODO, FIXME, or HACK.** All code must be complete.
9. **No asyncio.** Synchronous code only.
10. **No external network calls.** All communication is subprocess-based.
11. **Deterministic output.** Same input → same output, always.
12. **Structured errors.** All errors use `RendererError` hierarchy with stage metadata.
13. **Protocol preserved.** `RustRendererProvider` must satisfy `RendererProvider` protocol.
14. **M2 frozen.** No Rust code changes (except verified bug fixes).

### 34.2 Forbidden Imports

The `renderer` module must NOT import:
- `docshort.ai_director`
- `docshort.script_generator`
- `docshort.workflow`
- `docshort.planner`
- `docshort.cache`
- `docshort.project_manager`
- `docshort.cli`
- `docshort.narration`
- `docshort.tts`
- `docshort.timeline_generator`
- Any external async libraries (asyncio, trio, anyio)
- Any FFI libraries (ctypes, cffi, pyo3)

### 34.3 Allowed Imports

- `docshort.config` (Configuration for paths)
- `docshort.renderer.*` (internal modules)
- `docshort.plugins` (Plugin Manager for future extensibility)
- Python standard library (subprocess, threading, json, logging, pathlib, dataclasses, typing)

---

## 35. Risks

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| Rust binary not found on user system | Medium | High | Executable discovery with clear error message; install instructions in README |
| Rust binary version mismatch | Low | Medium | Version detection in health check; compatibility check |
| Subprocess timeout too short for large renders | Medium | Medium | Configurable timeout; default 1800s; progress callbacks for long renders |
| Thread safety issues in RendererManager | Low | High | threading.Lock for render serialization; comprehensive concurrency tests |
| State machine bugs | Low | High | Extensive unit tests for all transitions; architecture tests |
| Exception translation misses a Rust error variant | Low | Medium | Test every variant; architecture test for exhaustiveness |
| Health check false positives | Low | Low | Configurable interval; recovery mechanism |
| Cancellation race condition | Low | Medium | threading.Event for token; subprocess termination with wait |
| stdout parsing fails on unexpected Rust output | Medium | Medium | Graceful fallback; log warning; return error |
| Performance regression from abstraction layers | Low | Low | Benchmark targets; profile with cProfile |

---

## 36. Recommended Next Step

Begin with **M3.1 — IPC Layer**. This milestone establishes the typed IPC protocol, deterministic serialization, stdout parsing, and the `RendererProcess` lifecycle manager with state machine. All subsequent milestones depend on these foundations.

After M3.1 is complete and all tests pass, proceed to M3.2 (RustRendererProvider refactor), then M3.3 (RendererManager), then M3.4 (End-to-End Integration), and finally M3.5 (Production Hardening).
