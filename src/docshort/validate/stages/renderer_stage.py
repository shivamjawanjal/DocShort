"""RendererStage - Stage 9: Renderer configuration validation.

Checks:

- Renderer section exists when expected (R-001)
- Codec/container is supported (R-002)
- Resolution is valid (positive, even dimensions) (R-003)
- Frame rate is valid and standard (R-004)
- Output path and format are valid (R-005)

The renderer section defines how the final video will be encoded.
Invalid configuration can cause render failures or quality issues.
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
from docshort.validate.validator import _add_issue

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Supported video codecs.
_SUPPORTED_VIDEO_CODECS: frozenset[str] = frozenset(
    {
        "h264",
        "h265",
        "hevc",
        "vp8",
        "vp9",
        "av1",
        "prores",
        "dnxhd",
    }
)

#: Supported audio codecs.
_SUPPORTED_AUDIO_CODECS: frozenset[str] = frozenset(
    {
        "aac",
        "mp3",
        "opus",
        "pcm_s16le",
        "pcm_s24le",
        "flac",
        "vorbis",
    }
)

#: Supported container formats.
_SUPPORTED_CONTAINERS: frozenset[str] = frozenset(
    {
        "mp4",
        "mkv",
        "webm",
        "mov",
        "avi",
        "mxf",
        "ts",
    }
)

#: Standard frame rates (frames per second).
_STANDARD_FRAME_RATES: frozenset[float] = frozenset(
    {
        23.976,
        24.0,
        25.0,
        29.97,
        30.0,
        50.0,
        59.94,
        60.0,
        120.0,
    }
)


# ---------------------------------------------------------------------------
# RendererStage
# ---------------------------------------------------------------------------


class RendererStage:
    """Stage 9: Renderer configuration validation.

    Checks:

    - Renderer section exists when expected (R-001)
    - Codec/container is supported (R-002)
    - Resolution is valid (R-003)
    - Frame rate is valid (R-004)
    - Output path and format are valid (R-005)
    """

    name: str = "renderer"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register renderer validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="R-001",
                    title="Invalid renderer configuration",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.RENDERER,
                    default_message=("Renderer section is missing or not a dictionary."),
                    stage_name="renderer",
                ),
                ValidationRule(
                    code="R-002",
                    title="Unsupported codec/container",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.RENDERER,
                    default_message=("Unsupported {kind} '{value}'. Supported: {supported}."),
                    stage_name="renderer",
                ),
                ValidationRule(
                    code="R-003",
                    title="Invalid resolution",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.RENDERER,
                    default_message=("Invalid resolution: width={width}, height={height}."),
                    stage_name="renderer",
                ),
                ValidationRule(
                    code="R-004",
                    title="Invalid frame rate",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.RENDERER,
                    default_message=("Frame rate {fps} is not a standard value."),
                    stage_name="renderer",
                ),
                ValidationRule(
                    code="R-005",
                    title="Output configuration invalid",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.RENDERER,
                    default_message=("Output {field} is invalid: {reason}."),
                    stage_name="renderer",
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
        """Run renderer-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw
        renderer: Any = data.get("render")

        # -- R-001: Renderer section exists and is a dict --
        if not isinstance(renderer, dict):
            _add_issue(
                issues=issues,
                code="R-001",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.RENDERER,
                message="Renderer section is missing or not a dictionary.",
                path="render",
                recommendation="Add a 'render' section with valid configuration.",
            )
            return

        # -- R-002: Codec/container validation --
        _check_codecs(renderer, issues)

        # -- R-003: Resolution validation --
        _check_resolution(renderer, issues)

        # -- R-004: Frame rate validation --
        _check_frame_rate(renderer, issues)

        # -- R-005: Output configuration --
        _check_output(renderer, issues)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _check_codecs(
    renderer: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that codecs and container are supported (R-002).

    Args:
        renderer: The renderer section dict.
        issues:   The accumulated issues list.

    """
    # Video codec
    video_codec: Any = renderer.get("video_codec")
    if (
        isinstance(video_codec, str)
        and video_codec
        and video_codec.lower() not in _SUPPORTED_VIDEO_CODECS
    ):
        _add_issue(
            issues=issues,
            code="R-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=(
                f"Unsupported video codec '{video_codec}'. "
                f"Supported: {', '.join(sorted(_SUPPORTED_VIDEO_CODECS))}."
            ),
            path="render/video_codec",
            recommendation="Use a supported video codec.",
        )

    # Audio codec
    audio_codec: Any = renderer.get("audio_codec")
    if (
        isinstance(audio_codec, str)
        and audio_codec
        and audio_codec.lower() not in _SUPPORTED_AUDIO_CODECS
    ):
        _add_issue(
            issues=issues,
            code="R-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=(
                f"Unsupported audio codec '{audio_codec}'. "
                f"Supported: {', '.join(sorted(_SUPPORTED_AUDIO_CODECS))}."
            ),
            path="render/audio_codec",
            recommendation="Use a supported audio codec.",
        )

    # Container format
    container: Any = renderer.get("container")
    if isinstance(container, str) and container and container.lower() not in _SUPPORTED_CONTAINERS:
        _add_issue(
            issues=issues,
            code="R-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=(
                f"Unsupported container format '{container}'. "
                f"Supported: {', '.join(sorted(_SUPPORTED_CONTAINERS))}."
            ),
            path="render/container",
            recommendation="Use a supported container format.",
        )


def _check_resolution(
    renderer: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that resolution is valid (R-003).

    Width and height must be positive integers and even numbers.

    Args:
        renderer: The renderer section dict.
        issues:   The accumulated issues list.

    """
    width: Any = renderer.get("width")
    height: Any = renderer.get("height")

    if width is None and height is None:
        return

    width_valid = isinstance(width, (int, float)) and width > 0
    height_valid = isinstance(height, (int, float)) and height > 0

    if not width_valid or not height_valid:
        _add_issue(
            issues=issues,
            code="R-003",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=(f"Invalid resolution: width={width}, height={height}."),
            path="render",
            recommendation="Set positive integer width and height.",
        )
        return

    w = int(width)
    h = int(height)

    if w % 2 != 0 or h % 2 != 0:
        _add_issue(
            issues=issues,
            code="R-003",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=(f"Resolution dimensions must be even: width={w}, height={h}."),
            path="render",
            recommendation="Use even numbers for width and height.",
        )


def _check_frame_rate(
    renderer: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that frame rate is a standard value (R-004).

    Args:
        renderer: The renderer section dict.
        issues:   The accumulated issues list.

    """
    fps: Any = renderer.get("fps")
    if fps is None:
        return

    if not isinstance(fps, (int, float)):
        _add_issue(
            issues=issues,
            code="R-004",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=f"Frame rate must be a number, got '{fps}'.",
            path="render/fps",
            recommendation="Set a numeric frame rate.",
        )
        return

    fps_val = float(fps)
    if fps_val <= 0:
        _add_issue(
            issues=issues,
            code="R-004",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=f"Frame rate must be positive, got {fps_val}.",
            path="render/fps",
            recommendation="Set a positive frame rate.",
        )
        return

    # Check if fps is close to a standard value (within 0.1 tolerance).
    is_standard = any(abs(fps_val - std) < 0.1 for std in _STANDARD_FRAME_RATES)
    if not is_standard:
        _add_issue(
            issues=issues,
            code="R-004",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=f"Frame rate {fps_val} is not a standard value.",
            path="render/fps",
            recommendation=(
                f"Use a standard frame rate: "
                f"{', '.join(str(s) for s in sorted(_STANDARD_FRAME_RATES))}."
            ),
        )


def _check_output(
    renderer: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check output path and format configuration (R-005).

    Args:
        renderer: The renderer section dict.
        issues:   The accumulated issues list.

    """
    output: Any = renderer.get("output")

    # If there is no output section, that's acceptable (uses defaults).
    if output is None:
        return

    if not isinstance(output, dict):
        _add_issue(
            issues=issues,
            code="R-005",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message="Output section must be a dictionary.",
            path="render/output",
            recommendation="Set 'output' to a dictionary with path/format.",
        )
        return

    # Check format if specified
    fmt: Any = output.get("format")
    if isinstance(fmt, str) and fmt and fmt.lower() not in _SUPPORTED_CONTAINERS:
        _add_issue(
            issues=issues,
            code="R-005",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=(
                f"Output format '{fmt}' is not supported. "
                f"Supported: {', '.join(sorted(_SUPPORTED_CONTAINERS))}."
            ),
            path="render/output/format",
            recommendation="Use a supported output format.",
        )

    # Check that path is a non-empty string if specified
    path_val: Any = output.get("path")
    if path_val is not None and not isinstance(path_val, str):
        _add_issue(
            issues=issues,
            code="R-005",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.RENDERER,
            message=(f"Output path must be a string, got {type(path_val).__name__}."),
            path="render/output/path",
            recommendation="Set 'path' to a valid file path string.",
        )
