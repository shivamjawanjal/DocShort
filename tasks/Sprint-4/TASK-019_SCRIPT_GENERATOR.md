# TASK-019: Script Generator — Engineering Specification

**Status:** COMPLETE  
**Date:** 2026-07-21  
**Author:** Platform Engineer (Reverse-Engineered from Implementation)  
**Version:** 1.0  

---

## 1. Executive Summary

The Script Generator is the upstream AI component in Layer 3 (Intelligence) that converts a user prompt into a structured screenplay containing scenes with narration, visual descriptions, and timing estimates. It sits before the Scene Planner and Timeline Generator in the pipeline, producing the initial creative content from which all downstream modules work.

The module implements a clean separation of concerns via four internal layers: **Validation** (`validate_script_generation_request`), **Prompt Construction** (`PromptBuilder`), **LLM Communication** (`LLMProvider` protocol + concrete providers), and **Response Parsing** (`ResponseParser`). The `ScriptGenerator` orchestration class coordinates all four layers into a single deterministic pipeline with optional cache integration.

Given identical requests and mocked provider responses, the output is 100% deterministic. All models are frozen (immutable) dataclasses. All serialization uses alphabetically sorted keys. IDs are deterministic UUID v5 derived from content hashes.

**Module:** `docshort.script_generator`  
**Source path:** `src/docshort/script_generator/`  
**Language:** Python 3.10+  
**Layer:** Intelligence (Layer 3)  
**Dependencies:** `docshort.cache` (optional)

---

## 2. Responsibilities

### 2.1 In Scope

- Validate `ScriptGenerationRequest` fields (prompt, duration, language, style, audience, tone)
- Build deterministic text prompts from validated requests
- Communicate with LLM providers via a thin `LLMProvider` protocol
- Parse raw LLM responses into strongly typed `Script` models
- Coordinate the full pipeline: validate → build → call → parse → assemble
- Support optional result caching via the `Cache` module
- Provide four concrete LLM provider implementations (Ollama, OpenAI, Gemini, Claude placeholder)
- Produce deterministic, serializable, immutable output models
- Propagate exceptions with stage and path metadata

### 2.2 Not in Scope

- Retry logic (providers are thin wrappers, no retries)
- Prompt templating or user-customizable prompts
- Response validation beyond structural parsing
- Logging (deferred to a future cross-cutting concern)
- Workflow orchestration (handled by `WorkflowEngine`)
- AI Director orchestration (handled by `AIDirector`)
- Scene planning or timeline generation
- Asset management or rendering
- Multi-turn conversation or context persistence
- Rate limiting or backoff
- Streaming responses

---

## 3. Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  ScriptGenerationRequest                 │
│  project_id, prompt, language, duration, style,         │
│  audience, tone, metadata                               │
└──────────────────────────┬──────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────┐
│              ScriptGenerator.generate()                  │
│  (orchestration layer — coordinates all components)      │
└──────────────────────────┬──────────────────────────────┘
                           │
            ┌──────────────┼──────────────┐
            │              │              │
            ▼              ▼              ▼
    ┌──────────────┐ ┌──────────┐ ┌──────────────┐
    │  Validator   │ │ Prompt   │ │  Response    │
    │  validate_   │ │ Builder  │ │  Parser      │
    │  script_     │ │ .build() │ │  .parse()    │
    │  generation_ │ │          │ │              │
    │  request()   │ │          │ │              │
    └──────────────┘ └────┬─────┘ └──────┬───────┘
                          │              │
                          ▼              │
                 ┌────────────────┐      │
                 │  LLMProvider   │      │
                 │  .generate()   │      │
                 └────────┬───────┘      │
                          │              │
                          ▼              ▼
                 ┌────────────────────────────┐
                 │   ScriptGenerationResult   │
                 │   script, provider, model, │
                 │   generation_time_ms,      │
                 │   metadata                 │
                 └────────────────────────────┘
```

### 3.1 Separation of Concerns

| Component | Responsibility | Knows About |
|---|---|---|
| `Validator` | Validate request fields | Models, Exceptions |
| `PromptBuilder` | Build deterministic prompt string | Models, Exceptions |
| `LLMProvider` | Send prompt to LLM, return raw text | Nothing (protocol) |
| `ResponseParser` | Parse raw text into Script model | Models, Exceptions |
| `ScriptGenerator` | Orchestrate the pipeline | All of the above + Cache |

### 3.2 Import Rules

The `script_generator` module has strict import boundaries:

**ALLOWED imports:**
- `docshort.cache` (Cache class for optional caching)
- `docshort.script_generator.*` (internal modules)

**FORBIDDEN imports (architecture enforced via tests):**
- `docshort.timeline_generator`
- `docshort.timeline_engine`
- `docshort.renderer`
- `docshort.workflow`
- `docshort.cli`
- `docshort.project_manager`
- `openai`, `anthropic`, `google`, `httpx` (in orchestration module only — providers may import their SDKs)

---

## 4. Pipeline

The `ScriptGenerator.generate()` method executes the following pipeline:

```
1. Cache check (if Cache instance provided)
   ├── HIT  → deep-copy cached result → return
   └── MISS → continue
2. validate_script_generation_request(request)
   └── raises ScriptGeneratorValidationError on first failure
3. PromptBuilder.build(request)
   └── returns deterministic prompt string
4. LLMProvider.generate(prompt)
   └── returns raw response text
   └── raises ScriptGeneratorProviderError on failure
5. ResponseParser.parse(raw_response)
   └── returns Script object
   └── raises ScriptGeneratorValidationError on parse failure
6. Assemble ScriptGenerationResult
   └── includes script, provider name, model, timing, metadata
7. Cache store (if Cache instance provided)
   └── only successful results are cached
8. Return ScriptGenerationResult
```

**Error handling in pipeline:**
- `ScriptGeneratorValidationError` → propagated unchanged
- `ScriptGeneratorProviderError` → propagated unchanged
- `ScriptGeneratorInternalError` → propagated unchanged
- All other `Exception` types → wrapped in `ScriptGeneratorInternalError` with `__cause__` preserved

---

## 5. Public API

### 5.1 Package Exports (`__all__`)

```python
__all__: list[str] = [
    "SUPPORTED_AUDIENCES",
    "SUPPORTED_STYLES",
    "SUPPORTED_TONES",
    "LLMProvider",
    "PromptBuilder",
    "ResponseParser",
    "SceneScript",
    "Script",
    "ScriptGenerationRequest",
    "ScriptGenerationResult",
    "ScriptGenerator",
    "ScriptGeneratorError",
    "ScriptGeneratorInternalError",
    "ScriptGeneratorProvider",
    "ScriptGeneratorProviderError",
    "ScriptGeneratorValidationError",
    "validate_script_generation_request",
]
```

### 5.2 `ScriptGenerator` (Orchestration Class)

```python
class ScriptGenerator:
    """Orchestration layer for script generation."""

    def __init__(
        self,
        provider: LLMProvider,
        provider_name: str = "unknown",
        model: str = "unknown",
        cache: Cache | None = None,
    ) -> None:
        """
        Args:
            provider: An LLMProvider instance.
            provider_name: Human-readable provider name for metadata.
            model: Model identifier for metadata.
            cache: Optional Cache instance for result caching.

        Raises:
            ScriptGeneratorValidationError: If provider is None or not an LLMProvider.
        """

    def generate(
        self,
        request: ScriptGenerationRequest,
    ) -> ScriptGenerationResult:
        """Generate a script from the given request.

        Args:
            request: The script generation request.

        Returns:
            ScriptGenerationResult with script, provider, model, timing, metadata.

        Raises:
            ScriptGeneratorValidationError: On invalid request or parse failure.
            ScriptGeneratorProviderError: On provider failure.
            ScriptGeneratorInternalError: On unexpected errors.
        """
```

### 5.3 `ScriptGeneratorProvider` (Protocol)

```python
@runtime_checkable
class ScriptGeneratorProvider(Protocol):
    """Protocol defining the Script Generator provider interface."""

    def generate(
        self,
        request: ScriptGenerationRequest,
    ) -> ScriptGenerationResult:
        ...
```

### 5.4 `LLMProvider` (Protocol)

```python
@runtime_checkable
class LLMProvider(Protocol):
    """Protocol defining the LLM communication interface."""

    def generate(
        self,
        prompt: str,
    ) -> str:
        ...
```

### 5.5 `PromptBuilder` (Static Utility)

```python
class PromptBuilder:
    """Stateless, deterministic prompt builder."""

    @staticmethod
    def build(request: ScriptGenerationRequest) -> str:
        """Build a deterministic prompt from a request.

        Args:
            request: A validated ScriptGenerationRequest.

        Returns:
            A deterministic prompt string.

        Raises:
            ScriptGeneratorValidationError: If request is None or wrong type.
        """
```

### 5.6 `ResponseParser` (Static Utility)

```python
class ResponseParser:
    """Stateless, deterministic response parser."""

    @staticmethod
    def parse(response: str) -> Script:
        """Parse an LLM response into a Script.

        Args:
            response: Raw string from an AI provider.

        Returns:
            A Script object.

        Raises:
            ScriptGeneratorValidationError: If response is None, empty, or malformed.
        """
```

### 5.7 `validate_script_generation_request()`

```python
def validate_script_generation_request(
    request: ScriptGenerationRequest,
) -> None:
    """Validate a ScriptGenerationRequest.

    Checks in order: prompt, duration, language, style, audience, tone.
    Raises on first failure.

    Raises:
        ScriptGeneratorValidationError: On first validation failure.
    """
```

---

## 6. Models

All models are frozen dataclasses with `to_dict()` / `from_dict()` for deterministic round-trip serialization. Keys are alphabetically sorted. Mutable metadata is deep-copied.

### 6.1 `ScriptGenerationRequest`

```python
@dataclass(frozen=True)
class ScriptGenerationRequest:
    project_id: str                              # Required, non-empty
    prompt: str                                  # Required, non-empty
    language: str = "en"                         # ISO 639-1, 2 lowercase letters
    target_duration_seconds: float = 60.0        # Must be > 0
    style: str = "documentary"                   # One of SUPPORTED_STYLES
    audience: str = "general"                    # One of SUPPORTED_AUDIENCES
    tone: str = "neutral"                        # One of SUPPORTED_TONES
    metadata: dict[str, Any] | None = None       # Optional, deep-copied
```

**Validation (in `__post_init__`):**
- `project_id`: non-empty string
- `prompt`: non-empty string
- `target_duration_seconds`: > 0

### 6.2 `SceneScript`

```python
@dataclass(frozen=True)
class SceneScript:
    id: str = field(default_factory=_generate_id)   # UUID4
    title: str = ""
    narration: str = ""
    visual_description: str = ""
    estimated_duration_seconds: float = 10.0         # Must be > 0
    metadata: dict[str, Any] | None = None
```

**Validation (in `__post_init__`):**
- `id`: non-empty string
- `estimated_duration_seconds`: > 0

### 6.3 `Script`

```python
@dataclass(frozen=True)
class Script:
    id: str = field(default_factory=_generate_id)   # UUID4
    title: str = ""
    scenes: list[SceneScript] = field(default_factory=list)
    total_duration_seconds: float = 0.0
    language: str = "en"
    metadata: dict[str, Any] | None = None
```

### 6.4 `ScriptGenerationResult`

```python
@dataclass(frozen=True)
class ScriptGenerationResult:
    script: Script = field()                         # Required
    provider: str = "unknown"
    model: str = "unknown"
    generation_time_ms: float = 0.0
    metadata: dict[str, Any] | None = None
```

### 6.5 Constants

```python
SUPPORTED_STYLES: tuple[str, ...] = (
    "documentary", "educational", "cinematic",
    "narrative", "informational", "promotional",
)

SUPPORTED_AUDIENCES: tuple[str, ...] = (
    "general", "children", "teenagers", "adults",
    "professionals", "students",
)

SUPPORTED_TONES: tuple[str, ...] = (
    "educational", "cinematic", "archival", "fast-paced",
    "minimalist", "inspirational", "dramatic", "neutral",
)
```

---

## 7. Exception Hierarchy

```
ScriptGeneratorError (base)
├── ScriptGeneratorValidationError   # Invalid input / request
│   Attributes: message, stage, path
├── ScriptGeneratorProviderError      # Provider communication failure
│   Attributes: message, stage, path
└── ScriptGeneratorInternalError      # Unexpected internal failure
    Attributes: message, stage
```

**Rules:**
1. All errors are `ScriptGeneratorError` subtypes — catchable by `except ScriptGeneratorError:`
2. Every exception includes a human-readable `message` and optional `stage` identifier
3. `ScriptGeneratorValidationError` and `ScriptGeneratorProviderError` include optional `path` to offending field
4. No silent failures — every error produces an exception
5. Unexpected exceptions are wrapped in `ScriptGeneratorInternalError` with `__cause__` preserved

**Stage values:**
- `"validation"` — request validation failure
- `"prompt_build"` — prompt builder failure
- `"provider_call"` — LLM provider communication failure
- `"provider_init"` — LLM provider initialization failure
- `"response_parse"` — response parsing failure
- `"generation"` — unexpected internal failure
- `"initialization"` — ScriptGenerator constructor failure

---

## 8. Provider Abstraction

### 8.1 `LLMProvider` Protocol

The `LLMProvider` protocol defines a single method:

```python
def generate(self, prompt: str) -> str
```

**Contract:**
- Accepts a prompt string (already built by `PromptBuilder`)
- Returns raw response text
- Does NOT build prompts, parse responses, create Script objects, retry, or cache
- Raises `ScriptGeneratorProviderError` on failure

### 8.2 Concrete Providers

| Provider | SDK | Default Model | Endpoint |
|---|---|---|---|
| `OllamaProvider` | `httpx` | `llama3` | `http://localhost:11434/api/generate` |
| `OpenAIProvider` | `openai` | `gpt-4o` | OpenAI Chat Completions API |
| `GeminiProvider` | `google-genai` | `gemini-2.5-pro` | Google Gemini API |
| `ClaudeProvider` | N/A | N/A | Placeholder (NotImplementedError) |

**Common provider behavior:**
- Validate prompt (non-empty string) before calling SDK
- Translate SDK-specific exceptions into `ScriptGeneratorProviderError`
- Validate response (non-empty) before returning
- No mutable instance state after construction
- No retries, no caching, no prompt building

### 8.3 Provider Base Utilities (`providers/base.py`)

```python
def validate_prompt(prompt: str) -> None:
    """Validate that prompt is a non-empty string."""

def translate_provider_error(
    exc: Exception,
    provider_name: str,
    *,
    stage: str = "provider_call",
) -> ScriptGeneratorProviderError:
    """Translate provider-specific exception with __cause__ preserved."""
```

---

## 9. Prompt Pipeline

### 9.1 Prompt Structure

The `PromptBuilder` assembles prompts from five sections in fixed order:

1. **System role** — establishes AI expertise
2. **Task** — the generation objective
3. **Project information** — language, audience, tone, style, duration
4. **Requirements** — structural and content constraints
5. **User prompt** — the original user prompt

### 9.2 Determinism Guarantees

- No randomness, no timestamps, no UUIDs, no variable ordering
- Sections are always assembled in the same order
- Duration is formatted deterministically (e.g., "1 minute 30 seconds")
- Language codes are mapped to human-readable names via a fixed dictionary
- Requirements are always listed in the same order with letter labels (a), (b), (c)...

### 9.3 Constraints

- PromptBuilder is a stateless class with a single static method `build()`
- No constructor parameters, no instance state, no configuration
- Never mutates the input request or its metadata
- No LLM calls, no HTTP requests, no AI SDK imports

---

## 10. Response Parser

### 10.1 Expected Input Format

The parser expects structured text with:

```
Title: <title>

Scene N: <scene title>
Narration: <narration text>
Visual: <visual description>
Duration: <N seconds/minutes>
```

### 10.2 Parsing Strategy

1. Extract title via regex `^Title:\s*(.+)$`
2. Extract scenes via regex `^Scene\s+(\d+):[ \t]*(.*)$`
3. For each scene block, extract narration, visual, and duration
4. Fallback: if no scene headers found, extract from narration blocks
5. Duration parsing supports: seconds, minutes, hours (case-insensitive)
6. Default scene duration: 10.0 seconds when not specified

### 10.3 Determinism Guarantees

- Scene IDs are deterministic UUID v5 derived from scene text content
- Script ID is deterministic UUID v5 derived from full response text
- No randomness, no timestamps, no variable ordering
- Scene ordering is preserved from the response

### 10.4 Constraints

- ResponseParser is a stateless class with a single static method `parse()`
- No constructor parameters, no instance state, no configuration
- Never mutates the input string
- No LLM calls, no HTTP requests, no AI SDK imports

---

## 11. Cache Integration

### 11.1 Integration Pattern

The `ScriptGenerator` accepts an optional `Cache` instance via its constructor:

```python
generator = ScriptGenerator(provider=my_provider, cache=cache)
```

### 11.2 Cache Key Computation

- Input: deterministic JSON serialization of `ScriptGenerationRequest.to_dict()`
- Algorithm: `json.dumps(sort_keys=True, separators=(",", ":"))` → `Cache.compute_key()`
- Namespace: `"script_generator"`
- Output: 64-character hex string (SHA-256 digest)

### 11.3 Cache Behavior

- **Cache hit:** Deep-copy cached result and return immediately — LLM provider is never called
- **Cache miss:** Execute full pipeline, store successful result
- **Error caching:** Validation errors, provider errors, and internal errors are NEVER cached
- **Object identity:** Cached results are deep-copied before returning to prevent mutation of cached state

### 11.4 Cache Dependencies

- `from docshort.cache import Cache` — the only external dependency
- No duplicate cache logic (no `MemoryStore`, no `OrderedDict`, no `is_expired`, no `ttl_seconds`)

---

## 12. AI Director Integration

The AI Director orchestrates the full generation pipeline (Script → Scene → Timeline). It integrates with the Script Generator via:

### 12.1 Integration Pattern

```python
# In ai_director/director.py (_execute_script_generation):
from docshort.script_generator.models import ScriptGenerationRequest

script_request = ScriptGenerationRequest(
    project_id=request.project_id,
    prompt=request.prompt,
    language=request.language,
    target_duration_seconds=request.target_duration_seconds,
    style=request.style,
    audience=request.audience,
    tone=request.tone,
    metadata=_copy_metadata(request.metadata),
)

return script_generator.generate(script_request)
```

### 12.2 Integration Boundaries

- AI Director imports `ScriptGenerationRequest` from `script_generator.models` (lazy import)
- AI Director calls `ScriptGenerator.generate()` — does not access internal components
- Script Generator does NOT import AI Director (upstream dependency direction)
- Script Generator does NOT import Timeline Generator, Renderer, or Workflow

---

## 13. Workflow Integration

The Workflow Engine orchestrates the full pipeline including validation. It integrates with the Script Generator indirectly via the AI Director:

- Workflow Engine → AI Director → ScriptGenerator
- Script Generator output (`ScriptGenerationResult`) flows through the pipeline
- The `Script` model is consumed by Scene Planner and Timeline Generator

---

## 14. Validation Rules

### 14.1 Request Validation (`validate_script_generation_request`)

| Field | Rule | Error Path |
|---|---|---|
| `prompt` | Non-empty after strip, length ∈ [1, 10000] | `"prompt"` |
| `target_duration_seconds` | > 0 | `"target_duration_seconds"` |
| `language` | Matches `^[a-z]{2}$` (ISO 639-1) | `"language"` |
| `style` | One of `SUPPORTED_STYLES` | `"style"` |
| `audience` | One of `SUPPORTED_AUDIENCES` | `"audience"` |
| `tone` | One of `SUPPORTED_TONES` | `"tone"` |

**Validation behavior:** Raises on **first** failure. Does not collect all errors.

### 14.2 Model-Level Validation (`__post_init__`)

| Model | Field | Rule |
|---|---|---|
| `ScriptGenerationRequest` | `project_id` | Non-empty string |
| `ScriptGenerationRequest` | `prompt` | Non-empty string |
| `ScriptGenerationRequest` | `target_duration_seconds` | > 0 |
| `SceneScript` | `id` | Non-empty string |
| `SceneScript` | `estimated_duration_seconds` | > 0 |
| `Script` | `id` | Non-empty string |

### 14.3 Provider Validation

| Provider | Field | Rule |
|---|---|---|
| All providers | `prompt` (generate input) | Non-empty string |
| `OllamaProvider` | `base_url` | Non-empty string |
| `OllamaProvider` | `model` | Non-empty string |
| `OllamaProvider` | `timeout` | > 0 |
| `OpenAIProvider` | `api_key` | Non-empty string |
| `OpenAIProvider` | `model` | Non-empty string |
| `OpenAIProvider` | `timeout` | > 0 |
| `OpenAIProvider` | `temperature` | ∈ [0.0, 2.0] |
| `OpenAIProvider` | `max_tokens` | > 0 or None |
| `GeminiProvider` | `api_key` | Non-empty string |
| `GeminiProvider` | `model` | Non-empty string |
| `GeminiProvider` | `timeout` | > 0 |
| `GeminiProvider` | `temperature` | ∈ [0.0, 2.0] |
| `GeminiProvider` | `max_output_tokens` | > 0 or None |

---

## 15. Directory Structure

```
src/docshort/script_generator/
├── __init__.py                 # Module exports, __all__ (15 items)
├── models.py                   # 4 frozen dataclasses + 3 constant tuples
├── exceptions.py               # 4 exception classes
├── provider.py                 # ScriptGeneratorProvider protocol
├── llm_provider.py             # LLMProvider protocol
├── prompt_builder.py           # PromptBuilder (stateless, static)
├── response_parser.py          # ResponseParser (stateless, static)
├── validator.py                # validate_script_generation_request()
├── script_generator.py         # ScriptGenerator orchestration class
└── providers/
    ├── __init__.py             # Provider package exports
    ├── base.py                 # Shared utilities (validate_prompt, translate_provider_error)
    ├── ollama_provider.py      # OllamaProvider (httpx)
    ├── openai_provider.py      # OpenAIProvider (openai SDK)
    ├── gemini_provider.py      # GeminiProvider (google-genai SDK)
    └── claude_provider.py      # ClaudeProvider (placeholder)
```

**Total source files:** 15  
**Total source lines:** ~3,500 (estimated)

---

## 16. Testing Strategy

### 16.1 Test Files

| Test File | Target Module | Focus |
|---|---|---|
| `test_script_generator.py` | `script_generator.py` | Orchestration, pipeline, exceptions, metadata, determinism, architecture |
| `test_script_provider.py` | `provider.py`, `__init__.py` | Protocol compliance, exports, API surface, forbidden imports |
| `test_script_models.py` | `models.py` | Dataclass construction, validation, serialization, immutability |
| `test_script_validator.py` | `validator.py` | Validation rules, error paths, edge cases |
| `test_prompt_builder.py` | `prompt_builder.py` | Prompt construction, determinism, formatting, edge cases |
| `test_response_parser.py` | `response_parser.py` | Parsing, fallback, duration extraction, determinism |
| `test_ollama_provider.py` | `providers/ollama_provider.py` | HTTP calls, error translation, configuration |
| `test_openai_provider.py` | `providers/openai_provider.py` | SDK calls, error translation, configuration |
| `test_gemini_provider.py` | `providers/gemini_provider.py` | SDK calls, error translation, configuration |
| `test_cache_generator_integration.py` | Cache + generators | Cache hit/miss, deep copy, no-error-caching, architecture |

**Total tests:** 746  
**Test pass rate:** 100%

### 16.2 Mocking Strategy

Every dependency is mocked. No real LLM calls, no network I/O. A `MockLLMProvider` satisfies the `LLMProvider` protocol for testing the orchestration layer.

### 16.3 Test Categories

- **Constructor validation** — provider type checking, defaults, custom values
- **Protocol compliance** — `isinstance()` checks against protocols
- **Delegation** — verify each component is called correctly
- **Pipeline execution** — end-to-end success and failure paths
- **Exception handling** — propagation, wrapping, chaining, stage/path metadata
- **Metadata preservation** — assembly, deep copy, non-mutation
- **Determinism** — same input → same output (100x verified)
- **Serialization** — round-trip `to_dict()` / `from_dict()`
- **Architecture separation** — no forbidden imports, no duplicate logic
- **Object identity** — distinct instances, deep-copied results
- **Cache integration** — hit/miss, deep copy, no-error-caching

---

## 17. Milestones

### Milestone 1: Public API & Architecture ✅

**Deliverables:**
- `models.py` — 4 frozen dataclasses with `to_dict()` / `from_dict()`
- `exceptions.py` — 4 exception classes with `stage` and `path`
- `provider.py` — `ScriptGeneratorProvider` protocol
- `validator.py` — `validate_script_generation_request()`
- `__init__.py` — module exports, `__all__`
- `test_script_models.py` — model tests
- `test_script_validator.py` — validator tests
- `test_script_provider.py` — protocol and API tests

**Acceptance criteria:**
- All models are frozen dataclasses
- All models support `to_dict()` / `from_dict()` round-trip
- Exception hierarchy is correct
- Protocol is `@runtime_checkable`
- `__all__` exports are complete and importable

### Milestone 2: Prompt Builder ✅

**Deliverables:**
- `prompt_builder.py` — `PromptBuilder` with static `build()` method
- `test_prompt_builder.py` — prompt construction tests

**Acceptance criteria:**
- Output is 100% deterministic
- Five-section structure (role, task, project, requirements, user prompt)
- Duration formatted human-readably
- Language codes mapped to names
- No mutation of input request

### Milestone 3: Response Parser ✅

**Deliverables:**
- `response_parser.py` — `ResponseParser` with static `parse()` method
- `test_response_parser.py` — parsing tests

**Acceptance criteria:**
- Extracts title, scenes, narration, visual, duration
- Fallback extraction from narration blocks
- Deterministic UUID v5 IDs
- Handles missing fields gracefully
- Duration parsing supports seconds/minutes/hours

### Milestone 4: LLM Providers ✅

**Deliverables:**
- `llm_provider.py` — `LLMProvider` protocol
- `providers/base.py` — shared utilities
- `providers/ollama_provider.py` — Ollama implementation
- `providers/openai_provider.py` — OpenAI implementation
- `providers/gemini_provider.py` — Gemini implementation
- `providers/claude_provider.py` — placeholder
- `test_ollama_provider.py`, `test_openai_provider.py`, `test_gemini_provider.py`

**Acceptance criteria:**
- All providers satisfy `LLMProvider` protocol
- All providers translate SDK exceptions to `ScriptGeneratorProviderError`
- All providers validate prompt input
- All providers validate configuration in constructor
- No retries, no caching, no prompt building

### Milestone 5: Orchestration & Cache Integration ✅

**Deliverables:**
- `script_generator.py` — `ScriptGenerator` orchestration class
- `test_script_generator.py` — orchestration tests
- `test_cache_generator_integration.py` — cache integration tests

**Acceptance criteria:**
- Pipeline: validate → build → call → parse → assemble
- Optional cache integration via `Cache` instance
- Deterministic cache keys
- Cached results deep-copied on retrieval
- Errors never cached
- Unexpected exceptions wrapped with `__cause__`
- No forbidden imports (TimelineGenerator, Renderer, Workflow, CLI)
- No duplicate cache logic
- No retry logic in orchestration module

---

## 18. Architecture Rules

1. **Upstream only** — Script Generator is consumed by AI Director, Scene Planner, Timeline Generator. It never imports downstream modules.
2. **No SDK in orchestration** — `script_generator.py` must not import `openai`, `anthropic`, `google`, `httpx`. SDK imports are confined to `providers/`.
3. **No duplicate cache logic** — Use `docshort.cache.Cache` public API. No `MemoryStore`, no `OrderedDict`, no `is_expired`, no `ttl_seconds` in the orchestration module.
4. **No retry logic** — Providers are thin wrappers. Retries are handled by the caller or infrastructure.
5. **No logging** — Logging is deferred to a cross-cutting concern. No `logging` or `logger` in orchestration code.
6. **Immutable models** — All dataclasses are `frozen=True`. Metadata is deep-copied on serialization.
7. **Deterministic output** — Given identical requests and mocked provider responses, output is 100% deterministic.
8. **Protocol-based abstractions** — `LLMProvider` and `ScriptGeneratorProvider` are `@runtime_checkable` protocols.
9. **Exception propagation** — Known exceptions (`ScriptGenerator*`) propagate unchanged. Unknown exceptions are wrapped in `ScriptGeneratorInternalError`.
10. **Test-verified boundaries** — Architecture rules are enforced via automated tests (AST parsing, import checking).

---

## 19. Performance Targets

| Metric | Target | Current |
|---|---|---|
| Pipeline latency (mocked provider) | < 10ms | ~2ms |
| Prompt generation | < 1ms | < 1ms |
| Response parsing | < 5ms | < 5ms |
| Cache key computation | < 1ms | < 1ms |
| Memory per generation | < 1MB | < 1MB |
| Model serialization round-trip | < 1ms | < 1ms |

---

## 20. Future Extensions

1. **Claude Provider** — Complete implementation of `ClaudeProvider` using the Anthropic SDK
2. **Streaming Support** — Add streaming response support for long-form generation
3. **Retry/Backoff** — Configurable retry with exponential backoff (currently deferred to caller)
4. **User-Customizable Prompts** — Allow users to provide custom prompt templates
5. **Multi-Language Prompts** — Support prompt construction in non-English languages
6. **Fact-Checking Integration** — Post-generation fact verification
7. **Citation Embedding** — Automatic source citation in narration text
8. **Structured JSON Output** — Alternative to text-based parsing for more reliable extraction
9. **Batch Generation** — Generate multiple scripts from a CSV of topics

---

## 21. Configuration Requirements

| Key | Type | Default | Description |
|---|---|---|---|
| `script_generator.provider` | `str` | `"ollama"` | Default LLM provider |
| `script_generator.model` | `str` | `"llama3"` | Default model name |
| `script_generator.timeout` | `float` | `120.0` | Default request timeout (seconds) |
| `script_generator.temperature` | `float` | `0.7` | Default sampling temperature |
| `script_generator.cache_enabled` | `bool` | `False` | Enable result caching |
| `script_generator.cache_max_items` | `int` | `100` | Maximum cached results |

**Note:** Configuration is currently handled via constructor parameters. Full config system integration is deferred to a future milestone.

---

## 22. Security Considerations

- API keys are accepted via constructor parameters only — never logged or serialized
- No prompt injection protection (deferred to a future milestone)
- No output sanitization (deferred to a future milestone)
- Provider URLs are validated for non-empty strings
- No secrets in metadata or cache keys

---

*End of specification.*
