"""Script Generator — AI-powered screenplay generation.

The Script Generator converts a user prompt into a structured screenplay
containing scenes with narration, visual descriptions, and timing
estimates.

Architecture:

    Script Generator is an upstream AI component in Layer 3
    (Intelligence).  It sits before the Scene Planner and Timeline
    Generator, producing the initial creative content from which all
    downstream modules work.

Module Layout::

    script_generator/
    ├── __init__.py           # Module exports, __all__
    ├── models.py             # Planning data models
    ├── validator.py          # Request validation
    ├── prompt_builder.py     # Deterministic prompt construction
    ├── response_parser.py    # LLM response parsing
    ├── provider.py           # ScriptGeneratorProvider protocol (orchestration)
    ├── llm_provider.py       # LLMProvider protocol (thin LLM wrapper)
    ├── script_generator.py   # ScriptGenerator orchestration class
    ├── providers/            # Concrete LLMProvider implementations
    │   ├── __init__.py
    │   ├── base.py
    │   ├── ollama_provider.py
    │   ├── openai_provider.py
    │   ├── gemini_provider.py
    │   └── claude_provider.py
    └── exceptions.py         # Exception hierarchy

Milestone 1 Public API:

    - ScriptGenerationRequest  — input request model
    - SceneScript              — single scene model
    - Script                   — complete script model
    - ScriptGenerationResult   — output result model
    - ScriptGeneratorProvider  — orchestration protocol
    - validate_script_generation_request() — validation entry point

    - ScriptGeneratorError           — base exception
    - ScriptGeneratorValidationError — validation failure
    - ScriptGeneratorProviderError   — provider failure
    - ScriptGeneratorInternalError   — unexpected internal failure

    - SUPPORTED_STYLES    — valid style values
    - SUPPORTED_AUDIENCES — valid audience values
    - SUPPORTED_TONES     — valid tone values

Milestone 2 Public API:

    - PromptBuilder — deterministic prompt construction

Milestone 3 Public API:

    - ResponseParser — LLM response parsing

Milestone 4 Public API:

    - LLMProvider — protocol for thin LLM wrappers
    - OllamaProvider, OpenAIProvider, GeminiProvider, ClaudeProvider

Milestone 5 Public API:

    - ScriptGenerator — orchestration class (combines all layers)
"""

from __future__ import annotations

from docshort.script_generator.exceptions import (
    ScriptGeneratorError,
    ScriptGeneratorInternalError,
    ScriptGeneratorProviderError,
    ScriptGeneratorValidationError,
)
from docshort.script_generator.llm_provider import (
    LLMProvider,
)
from docshort.script_generator.models import (
    SUPPORTED_AUDIENCES,
    SUPPORTED_STYLES,
    SUPPORTED_TONES,
    SceneScript,
    Script,
    ScriptGenerationRequest,
    ScriptGenerationResult,
)
from docshort.script_generator.prompt_builder import (
    PromptBuilder,
)
from docshort.script_generator.provider import (
    ScriptGeneratorProvider,
)
from docshort.script_generator.response_parser import (
    ResponseParser,
)
from docshort.script_generator.script_generator import (
    ScriptGenerator,
)
from docshort.script_generator.validator import (
    validate_script_generation_request,
)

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
