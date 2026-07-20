"""Narration module -- TTS narration generation for DocShort.

The Narration module converts scripted scenes into audio narration
using text-to-speech providers.

Architecture:

    Narration is a downstream AI component in Layer 3 (Intelligence).
    It consumes the ``Script`` produced by the Script Generator and
    produces a ``NarrationAsset`` with timed segments.

Module Layout::

    narration/
    ├── __init__.py           # Module exports, __all__
    ├── exceptions.py         # Exception hierarchy
    ├── models.py             # Planning data models
    ├── validator.py          # Request validation
    ├── builder.py            # Deterministic text builder
    ├── narration_generator.py # Orchestration layer (M4)
    └── providers/            # TTS provider implementations
        ├── __init__.py       # Package (lazy imports)
        ├── base.py           # Provider constants, helpers
        └── kokoro_provider.py # Kokoro-82M provider

Milestone 1 Public API:

    - NarrationRequest           -- input request model
    - NarrationSegment           -- single segment model
    - NarrationAsset             -- complete narration asset model
    - NarrationGenerationResult  -- output result model
    - NarrationProvider          -- provider protocol (interface only)
    - validate_narration_request() -- validation entry point

    - NarrationError             -- base exception
    - NarrationValidationError   -- validation failure
    - NarrationProviderError     -- provider failure
    - NarrationInternalError     -- unexpected internal failure

Milestone 2 Public API:

    - NarrationBuilder           -- deterministic text builder

Milestone 3 Public API:

    - KokoroProvider             -- Kokoro-82M TTS provider
        Import directly from providers subpackage:
        ``from docshort.narration.providers.kokoro_provider import KokoroProvider``

Milestone 4 Public API:

    - NarrationGenerator         -- orchestration layer
        Coordinates ``validate_narration_request()``,
        ``NarrationBuilder.build()``, and ``NarrationProvider.generate()``
        into a single deterministic pipeline.

Future Milestones:

    - Piper TTS Provider
    - XTTS Provider
    - Edge TTS Provider
    - OpenAI TTS Provider
    - Gemini TTS Provider
    - SSML Builder
    - Cache Integration
"""

from __future__ import annotations

from docshort.narration.builder import (
    NarrationBuilder,
)
from docshort.narration.exceptions import (
    NarrationError,
    NarrationInternalError,
    NarrationProviderError,
    NarrationValidationError,
)
from docshort.narration.models import (
    DEFAULT_PITCH,
    DEFAULT_SAMPLE_RATE,
    DEFAULT_SPEED,
    DEFAULT_VOLUME,
    MAX_PITCH,
    MAX_SPEED,
    MAX_VOLUME,
    MIN_PITCH,
    MIN_SPEED,
    MIN_VOLUME,
    VALID_SAMPLE_RATES,
    NarrationAsset,
    NarrationGenerationResult,
    NarrationRequest,
    NarrationSegment,
)
from docshort.narration.narration_generator import (
    NarrationGenerator,
)
from docshort.narration.provider import (
    NarrationProvider,
)
from docshort.narration.validator import (
    validate_narration_request,
)

__all__: list[str] = [
    "DEFAULT_PITCH",
    "DEFAULT_SAMPLE_RATE",
    "DEFAULT_SPEED",
    "DEFAULT_VOLUME",
    "MAX_PITCH",
    "MAX_SPEED",
    "MAX_VOLUME",
    "MIN_PITCH",
    "MIN_SPEED",
    "MIN_VOLUME",
    "VALID_SAMPLE_RATES",
    "NarrationAsset",
    "NarrationBuilder",
    "NarrationError",
    "NarrationGenerationResult",
    "NarrationGenerator",
    "NarrationInternalError",
    "NarrationProvider",
    "NarrationProviderError",
    "NarrationRequest",
    "NarrationSegment",
    "NarrationValidationError",
    "validate_narration_request",
]
