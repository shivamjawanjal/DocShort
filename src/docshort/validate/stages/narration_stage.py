"""NarrationStage - Stage 7: Narration consistency validation.

Checks:

- Narration word count mismatches scene duration (N-001)
- Narration missing for narration track (N-002)
- Subtitle text exceeds maximum length (N-003)

Narration is the spoken text that accompanies each scene.  This stage
ensures narration is present where expected, word count is reasonable
for the scene duration, and subtitle text does not exceed length limits.
"""

from __future__ import annotations

from typing import Any

from docshort.validate.models import (
    NormalizedProject,
    ValidationCategory,
    ValidationIssue,
    ValidationMode,
    ValidationRule,
    ValidationSeverity,
)
from docshort.validate.rules import RuleRegistry
from docshort.validate.stages._common import _should_run_stage
from docshort.validate.validator import (
    _add_issue,
    _get_json_path,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Approximate words per second for narration (English average).
_WORDS_PER_SECOND: float = 2.5

#: Tolerance for word count deviation from expected (25%).
_WORD_COUNT_TOLERANCE: float = 0.25

#: Maximum characters per subtitle line.
_MAX_SUBTITLE_LINE_LENGTH: int = 84


# ---------------------------------------------------------------------------
# NarrationStage
# ---------------------------------------------------------------------------


class NarrationStage:
    """Stage 7: Narration consistency validation.

    Checks:

    - Narration word count mismatches scene duration (N-001)
    - Narration missing for narration track (N-002)
    - Subtitle text exceeds maximum length (N-003)
    """

    name: str = "narration"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register narration validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="N-001",
                    title="Narration word count mismatches duration",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.NARRATION,
                    default_message=(
                        "Scene '{scene_id}' narration has {word_count} "
                        "words but scene duration is {duration}s "
                        "(expected ~{expected} words)."
                    ),
                    stage_name="narration",
                ),
                ValidationRule(
                    code="N-002",
                    title="Narration missing for narration track",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.NARRATION,
                    default_message=(
                        "Scene '{scene_id}' has a narration track but no narration text."
                    ),
                    stage_name="narration",
                ),
                ValidationRule(
                    code="N-003",
                    title="Subtitle text exceeds maximum length",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.NARRATION,
                    default_message=(
                        "Subtitle line in scene '{scene_id}' exceeds "
                        "{max_length} characters ({actual_length} chars)."
                    ),
                    stage_name="narration",
                ),
            ]
        )

    def validate(
        self,
        project: NormalizedProject,
        issues: list[ValidationIssue],
        mode: ValidationMode,
        registry: RuleRegistry,  # noqa: ARG002
    ) -> None:
        """Run narration-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw
        timeline: Any = data.get("timeline")
        if not isinstance(timeline, dict):
            return

        scenes: Any = timeline.get("scenes")
        if not isinstance(scenes, list):
            return

        for idx, scene in enumerate(scenes):
            if not isinstance(scene, dict):
                continue

            scene_id: str = scene.get("id", f"scene-{idx}")
            scene_path = _get_json_path("scenes", idx, "timeline")
            scene_duration = _extract_scene_duration(scene)

            # -- N-001: Word count vs duration --
            _check_word_count(scene, scene_id, scene_duration, scene_path, issues)

            # -- N-002: Narration present for narration tracks --
            _check_narration_present(scene, scene_id, scene_path, issues)

            # -- N-003: Subtitle length --
            _check_subtitle_length(scene, scene_id, scene_path, issues)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _extract_scene_duration(scene: dict[str, Any]) -> float | None:
    """Extract the numeric duration from a scene.

    Supports both ``scene.duration`` (number) and
    ``scene.duration.value`` (dict).

    Args:
        scene: The scene dict.

    Returns:
        The duration in seconds, or ``None`` if not set.

    """
    raw: Any = scene.get("duration")
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, dict):
        val: Any = raw.get("value")
        if isinstance(val, (int, float)):
            return float(val)
    return None


def _count_words(text: str) -> int:
    """Count words in a narration string.

    Splits on whitespace and ignores empty strings.

    Args:
        text: The narration text.

    Returns:
        The word count.

    """
    return len(text.split())


def _check_word_count(
    scene: dict[str, Any],
    scene_id: str,
    scene_duration: float | None,
    scene_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that narration word count matches scene duration (N-001).

    If the scene has a narration string and a duration, the expected
    word count is ``duration * WORDS_PER_SECOND``.  If the actual word
    count deviates by more than 25%, a warning is raised.

    Args:
        scene:          The scene dict.
        scene_id:       The scene identifier.
        scene_duration: The scene duration in seconds.
        scene_path:     JSON-path to the scene.
        issues:         The accumulated issues list.

    """
    if scene_duration is None or scene_duration <= 0:
        return

    narration: Any = scene.get("narration")
    if not isinstance(narration, str) or not narration.strip():
        return

    word_count = _count_words(narration)
    expected = int(scene_duration * _WORDS_PER_SECOND)

    if expected <= 0:
        return

    deviation = abs(word_count - expected) / expected
    if deviation > _WORD_COUNT_TOLERANCE:
        _add_issue(
            issues=issues,
            code="N-001",
            severity=ValidationSeverity.WARNING,
            category=ValidationCategory.NARRATION,
            message=(
                f"Scene '{scene_id}' narration has {word_count} "
                f"words but scene duration is {scene_duration}s "
                f"(expected ~{expected} words)."
            ),
            path=f"{scene_path}/narration",
            recommendation=(f"Adjust narration length to approximately {expected} words."),
        )


def _has_narration_track(scene: dict[str, Any]) -> bool:
    """Check if a scene has a narration-type track.

    Args:
        scene: The scene dict.

    Returns:
        ``True`` if a narration track exists.

    """
    tracks: Any = scene.get("tracks")
    if not isinstance(tracks, list):
        return False

    return any(isinstance(track, dict) and track.get("kind") == "narration" for track in tracks)


def _check_narration_present(
    scene: dict[str, Any],
    scene_id: str,
    scene_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that scenes with narration tracks have narration text (N-002).

    If a scene contains a track with ``kind == "narration"``, the scene
    must have a ``narration`` key with a non-empty string.

    Args:
        scene:      The scene dict.
        scene_id:   The scene identifier.
        scene_path: JSON-path to the scene.
        issues:     The accumulated issues list.

    """
    if not _has_narration_track(scene):
        return

    narration: Any = scene.get("narration")
    if not isinstance(narration, str) or not narration.strip():
        _add_issue(
            issues=issues,
            code="N-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.NARRATION,
            message=(f"Scene '{scene_id}' has a narration track but no narration text."),
            path=f"{scene_path}/narration",
            recommendation="Add narration text for the narration track.",
        )


def _check_subtitle_length(
    scene: dict[str, Any],
    scene_id: str,
    scene_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that subtitle text does not exceed maximum line length (N-003).

    Subtitle text is read from ``scene.subtitles`` (a list of dicts
    with ``text`` keys) or from ``scene.narration`` if the scene has
    a subtitle track.

    Args:
        scene:      The scene dict.
        scene_id:   The scene identifier.
        scene_path: JSON-path to the scene.
        issues:     The accumulated issues list.

    """
    # Check explicit subtitles list.
    subtitles: Any = scene.get("subtitles")
    if isinstance(subtitles, list):
        for sub in subtitles:
            if not isinstance(sub, dict):
                continue
            text: Any = sub.get("text")
            if isinstance(text, str) and len(text) > _MAX_SUBTITLE_LINE_LENGTH:
                _add_issue(
                    issues=issues,
                    code="N-003",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.NARRATION,
                    message=(
                        f"Subtitle line in scene '{scene_id}' exceeds "
                        f"{_MAX_SUBTITLE_LINE_LENGTH} characters "
                        f"({len(text)} chars)."
                    ),
                    path=f"{scene_path}/subtitles",
                    recommendation=(
                        f"Shorten subtitle to {_MAX_SUBTITLE_LINE_LENGTH} characters or less."
                    ),
                )
                # Only report first violation per scene.
                break
