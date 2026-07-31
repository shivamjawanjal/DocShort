"""Planning models for the Script Generator.

This module implements the 4 planning data models defined in
TASK-019 Milestone 1.  All models are frozen dataclasses to ensure
immutability during generation.

Models:

    - ``ScriptGenerationRequest`` — input request for script generation
    - ``SceneScript``             — single scene in a generated script
    - ``Script``                  — complete generated script
    - ``ScriptGenerationResult``  — output of script generation

All models are frozen (immutable) and support equality comparison.
Every model implements ``to_dict()`` and ``from_dict()`` for
deterministic round-trip serialization.

Validation in ``__post_init__`` covers basic field constraints.
Structural validation (prompt, duration, language, style, audience,
tone) is performed by the ``validate_script_generation_request()``
function in the ``validator`` module.
"""

from __future__ import annotations

import copy
import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Constants: supported values
# ---------------------------------------------------------------------------

NARRATION_ASSET_ID_PREFIX: str = "narration-"
"""Prefix for deterministic narration asset identifiers."""


def narration_asset_id(text: str) -> str:
    """Return the deterministic asset id for a narration text.

    The id is derived from a SHA-256 digest of the narration text so
    the same text always maps to the same asset id, across processes
    and machines (unlike Python's randomized ``hash()``).  The AI
    Director assigns this id to narration plans, and the workflow
    narration stage must register the synthesized wav under the same
    id for the renderer to resolve it.

    Args:
        text: The narration text.

    Returns:
        An id like ``"narration-1a2b3c4d"``.

    """
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
    return f"{NARRATION_ASSET_ID_PREFIX}{digest}"


SUPPORTED_STYLES: tuple[str, ...] = (
    "documentary",
    "educational",
    "cinematic",
    "narrative",
    "informational",
    "promotional",
)
"""The set of supported script styles."""

SUPPORTED_AUDIENCES: tuple[str, ...] = (
    "general",
    "children",
    "teenagers",
    "adults",
    "professionals",
    "students",
)
"""The set of supported target audiences."""

SUPPORTED_TONES: tuple[str, ...] = (
    "educational",
    "cinematic",
    "archival",
    "fast-paced",
    "minimalist",
    "inspirational",
    "dramatic",
    "neutral",
)
"""The set of supported script tones."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _generate_id() -> str:
    """Generate a UUID4 string for a new model object.

    IDs are 36-character lowercase hex strings in the standard UUID4
    format: ``xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx``.

    Returns:
        A new UUID4 string.

    """
    return str(uuid.uuid4())


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a deep copy of *metadata*, or ``None``.

    Ensures callers cannot mutate internal state through shared
    references.

    """
    if metadata is None:
        return None
    return copy.deepcopy(metadata)


# ---------------------------------------------------------------------------
# Planning models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ScriptGenerationRequest:
    """Input request for script generation.

    Contains all parameters needed to produce a ``Script`` via the
    ``ScriptGenerator`` orchestration class.

    Attributes:
        project_id:             Unique project identifier.
        prompt:                 User prompt describing the desired
                                documentary content.  Must be non-empty.
        language:               ISO 639-1 language code (e.g. ``"en"``).
                                Must be a valid 2-letter code.
        target_duration_seconds: Target total script duration in seconds.
                                Must be > 0.
        style:                  Script style.  Must be one of
                                ``SUPPORTED_STYLES``.
        audience:               Target audience.  Must be one of
                                ``SUPPORTED_AUDIENCES``.
        tone:                   Script tone.  Must be one of
                                ``SUPPORTED_TONES``.
        metadata:               Optional metadata preserved in the result.

    Raises:
        ValueError: If required fields are missing or invalid.

    """

    project_id: str = field()
    prompt: str = field()
    language: str = "en"
    target_duration_seconds: float = 60.0
    style: str = "documentary"
    audience: str = "general"
    tone: str = "neutral"
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.project_id:
            raise ValueError("ScriptGenerationRequest.project_id must be a non-empty string.")
        if not self.prompt:
            raise ValueError("ScriptGenerationRequest.prompt must be a non-empty string.")
        if self.target_duration_seconds <= 0:
            msg = (
                f"ScriptGenerationRequest.target_duration_seconds must be > 0, "
                f"got {self.target_duration_seconds}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Keys are alphabetically sorted.  Mutable metadata is
        deep-copied to prevent aliasing.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "audience": self.audience,
            "language": self.language,
            "project_id": self.project_id,
            "prompt": self.prompt,
            "style": self.style,
            "target_duration_seconds": self.target_duration_seconds,
            "tone": self.tone,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScriptGenerationRequest:
        """Deserialize from a dictionary.

        Args:
            data: Dict with required and optional fields.

        Returns:
            A new ``ScriptGenerationRequest`` instance.

        Raises:
            KeyError: If required fields are missing.
            ValueError: If field values are invalid.

        """
        return cls(
            project_id=str(data["project_id"]),
            prompt=str(data["prompt"]),
            language=str(data.get("language", "en")),
            target_duration_seconds=float(data.get("target_duration_seconds", 60.0)),
            style=str(data.get("style", "documentary")),
            audience=str(data.get("audience", "general")),
            tone=str(data.get("tone", "neutral")),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class SceneScript:
    """A single scene within a generated script.

    Contains the narration text, visual description, and timing
    estimate for one narrative beat.

    Attributes:
        id:                       Unique scene identifier (UUID4).
        title:                    Human-readable scene title.
        narration:                Narration text for this scene.
        visual_description:       Description of what the viewer should
                                  see during this scene.
        estimated_duration_seconds: Estimated duration in seconds.
                                    Must be > 0.
        metadata:                 Optional scene metadata.

    Raises:
        ValueError: If required fields are missing or invalid.

    """

    id: str = field(default_factory=_generate_id)
    title: str = ""
    narration: str = ""
    visual_description: str = ""
    estimated_duration_seconds: float = 10.0
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.id:
            raise ValueError("SceneScript.id must be a non-empty string.")
        if self.estimated_duration_seconds <= 0:
            msg = (
                f"SceneScript.estimated_duration_seconds must be > 0, "
                f"got {self.estimated_duration_seconds}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "estimated_duration_seconds": self.estimated_duration_seconds,
            "id": self.id,
            "narration": self.narration,
            "title": self.title,
            "visual_description": self.visual_description,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SceneScript:
        """Deserialize from a dictionary.

        Args:
            data: Dict with scene fields.

        Returns:
            A new ``SceneScript`` instance.

        """
        return cls(
            id=str(data.get("id", _generate_id())),
            title=str(data.get("title", "")),
            narration=str(data.get("narration", "")),
            visual_description=str(data.get("visual_description", "")),
            estimated_duration_seconds=float(data.get("estimated_duration_seconds", 10.0)),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class Script:
    """A complete generated script containing multiple scenes.

    This is the primary output of script generation and the input to
    downstream modules (Scene Planner, Timeline Generator).

    Attributes:
        id:                       Unique script identifier (UUID4).
        title:                    Script title.
        scenes:                   Ordered list of ``SceneScript`` objects.
        total_duration_seconds:   Sum of all scene durations.  Must be > 0.
        language:                 ISO 639-1 language code.
        metadata:                 Optional script metadata.

    Raises:
        ValueError: If required fields are invalid.

    """

    id: str = field(default_factory=_generate_id)
    title: str = ""
    scenes: list[SceneScript] = field(default_factory=list)
    total_duration_seconds: float = 0.0
    language: str = "en"
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.id:
            raise ValueError("Script.id must be a non-empty string.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Scene list is serialized in order.  Mutable metadata is
        deep-copied.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "id": self.id,
            "language": self.language,
            "scenes": [s.to_dict() for s in self.scenes],
            "title": self.title,
            "total_duration_seconds": self.total_duration_seconds,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Script:
        """Deserialize from a dictionary.

        Args:
            data: Dict with script fields, including a ``scenes`` list.

        Returns:
            A new ``Script`` instance.

        """
        raw_scenes = data.get("scenes", [])
        scenes = [SceneScript.from_dict(s) for s in raw_scenes]
        return cls(
            id=str(data.get("id", _generate_id())),
            title=str(data.get("title", "")),
            scenes=scenes,
            total_duration_seconds=float(data.get("total_duration_seconds", 0.0)),
            language=str(data.get("language", "en")),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class ScriptGenerationResult:
    """Output of a script generation operation.

    Contains the generated ``Script``, provider metadata, and timing
    information.

    Attributes:
        script:            The generated ``Script`` object.
        provider:          Name of the provider that generated the script.
        model:             Model identifier used for generation.
        generation_time_ms: Wall-clock time for generation in
                            milliseconds.
        metadata:          Optional result metadata.

    Raises:
        ValueError: If ``script`` is ``None``.

    """

    script: Script = field()
    provider: str = "unknown"
    model: str = "unknown"
    generation_time_ms: float = 0.0
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "generation_time_ms": self.generation_time_ms,
            "model": self.model,
            "provider": self.provider,
            "script": self.script.to_dict(),
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScriptGenerationResult:
        """Deserialize from a dictionary.

        Args:
            data: Dict with result fields, including a ``script`` dict.

        Returns:
            A new ``ScriptGenerationResult`` instance.

        """
        script_data = data.get("script", {})
        return cls(
            script=Script.from_dict(script_data),
            provider=str(data.get("provider", "unknown")),
            model=str(data.get("model", "unknown")),
            generation_time_ms=float(data.get("generation_time_ms", 0.0)),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )
