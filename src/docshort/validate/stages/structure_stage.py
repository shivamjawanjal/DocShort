"""StructureStage - Stage 2: Root structure and layout validation.

Checks:

- Required keys present at root (S-001)
- Schema version is supported (S-002)
- Root layout is well-formed (S-003)
- Duplicate IDs across scenes/tracks/segments (S-004)
- Array fields are lists (S-005)
- Deprecated fields (S-006)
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

_STRUCTURE_REQUIRED_KEYS: list[str] = ["aitl_schema", "timeline"]

_SUPPORTED_SCHEMA_VERSION: str = "Project.1"

_DEPRECATED_FIELDS: list[str] = [
    "project_name",  # moved to metadata.title
    "version",  # replaced by aitl_schema
    "render",  # moved to renderer section
]

_EXPECTED_ROOT_TYPES: dict[str, type] = {
    "aitl_schema": str,
    "timeline": dict,
    "metadata": dict,
    "script": dict,
    "assets": list,
    "render": dict,
    "workflow": dict,
    "export": dict,
}

_COLLECTION_FIELDS: list[tuple[str, str, str]] = [
    # (parent_key, field_name, json_path_prefix)
    ("timeline", "scenes", "timeline"),
    ("", "assets", "assets"),
]


# ---------------------------------------------------------------------------
# StructureStage
# ---------------------------------------------------------------------------


class StructureStage:
    """Stage 2: Root structure and layout validation.

    Checks:

    - Required keys present at root (S-001)
    - Schema version is supported (S-002)
    - Root layout is well-formed (S-003)
    - Duplicate IDs across scenes/tracks/segments (S-004)
    - Array fields are lists (S-005)
    - Deprecated fields (S-006)
    """

    name: str = "structure"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register structure validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="S-001",
                    title="Missing required keys in root",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.STRUCTURE,
                    default_message="Required key '{key}' is missing from root.",
                    stage_name="structure",
                ),
                ValidationRule(
                    code="S-002",
                    title="Unknown schema version",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.STRUCTURE,
                    default_message="Unsupported schema version '{version}'.",
                    stage_name="structure",
                ),
                ValidationRule(
                    code="S-003",
                    title="Root layout malformed",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.STRUCTURE,
                    default_message=(
                        "Unexpected root key '{key}' type: expected {expected}, got {actual}."
                    ),
                    stage_name="structure",
                ),
                ValidationRule(
                    code="S-004",
                    title="Duplicate IDs found",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.STRUCTURE,
                    default_message="Duplicate ID '{id}' found in '{collection}'.",
                    stage_name="structure",
                ),
                ValidationRule(
                    code="S-005",
                    title="Malformed collection",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.STRUCTURE,
                    default_message="Collection '{field}' is not a valid list.",
                    stage_name="structure",
                ),
                ValidationRule(
                    code="S-006",
                    title="Deprecated field used",
                    severity=ValidationSeverity.INFO,
                    category=ValidationCategory.STRUCTURE,
                    default_message="Field '{field}' is deprecated.",
                    stage_name="structure",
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
        """Run structure-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw

        # -- S-001: Required keys --
        for key in _STRUCTURE_REQUIRED_KEYS:
            if key not in data or data[key] is None:
                _add_issue(
                    issues=issues,
                    code="S-001",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.STRUCTURE,
                    message=f"Required key '{key}' is missing from root.",
                    path=key,
                )

        # -- S-002: Schema version --
        version: Any = data.get("aitl_schema", "")
        if version and str(version) != _SUPPORTED_SCHEMA_VERSION:
            _add_issue(
                issues=issues,
                code="S-002",
                severity=ValidationSeverity.CRITICAL,
                category=ValidationCategory.STRUCTURE,
                message=f"Unsupported schema version '{version}'.",
                path="aitl_schema",
                recommendation=f"Set aitl_schema to '{_SUPPORTED_SCHEMA_VERSION}'.",
            )

        # -- S-003: Root layout well-formed --
        _check_root_types(data, issues)

        # -- S-004: Duplicate IDs --
        _check_duplicate_ids(data, issues)

        # -- S-005: Malformed collections --
        _check_collections(data, issues)

        # -- S-006: Deprecated fields --
        for fld in _DEPRECATED_FIELDS:
            if fld in data:
                _add_issue(
                    issues=issues,
                    code="S-006",
                    severity=ValidationSeverity.INFO,
                    category=ValidationCategory.STRUCTURE,
                    message=f"Field '{fld}' is deprecated.",
                    path=fld,
                    recommendation=f"Remove '{fld}' from root level.",
                )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _check_root_types(
    data: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check root-level keys have expected types (S-003).

    Args:
        data:   The normalized project data.
        issues: The accumulated issues list.

    """
    for key, expected in _EXPECTED_ROOT_TYPES.items():
        if key in data and data[key] is not None:
            actual = type(data[key])
            if actual != expected:
                _add_issue(
                    issues=issues,
                    code="S-003",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.STRUCTURE,
                    message=(
                        f"Unexpected type at root key '{key}': "
                        f"expected {expected.__name__}, got {actual.__name__}."
                    ),
                    path=key,
                    recommendation=f"Change '{key}' to {expected.__name__} type.",
                )


def _check_duplicate_ids(
    data: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check for duplicate IDs in scenes, tracks, and segments (S-004).

    Args:
        data:   The normalized project data.
        issues: The accumulated issues list.

    """
    timeline = data.get("timeline")
    if not isinstance(timeline, dict):
        return

    scenes = timeline.get("scenes")
    if not isinstance(scenes, list):
        return

    seen_scene_ids: set[str] = set()

    for scene_idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue

        scene_id = scene.get("id")
        if isinstance(scene_id, str):
            if scene_id in seen_scene_ids:
                _add_issue(
                    issues=issues,
                    code="S-004",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.STRUCTURE,
                    message=f"Duplicate ID '{scene_id}' found in 'scenes'.",
                    path=_get_json_path("scenes", scene_idx, "timeline"),
                    recommendation=f"Rename scene ID '{scene_id}' to a unique value.",
                )
            seen_scene_ids.add(scene_id)

        # Check tracks
        tracks = scene.get("tracks")
        if not isinstance(tracks, list):
            continue

        seen_track_ids: set[str] = set()
        for track_idx, track in enumerate(tracks):
            if not isinstance(track, dict):
                continue

            track_id = track.get("id")
            if isinstance(track_id, str):
                track_path = _get_json_path(
                    "tracks",
                    track_idx,
                    _get_json_path("scenes", scene_idx, "timeline"),
                )
                if track_id in seen_track_ids:
                    _add_issue(
                        issues=issues,
                        code="S-004",
                        severity=ValidationSeverity.WARNING,
                        category=ValidationCategory.STRUCTURE,
                        message=(
                            f"Duplicate ID '{track_id}' found in 'tracks' in scene '{scene_id}'."
                        ),
                        path=track_path,
                        recommendation=f"Rename track ID '{track_id}' to a unique value.",
                    )
                seen_track_ids.add(track_id)

            # Check segments
            segments = track.get("segments")
            if not isinstance(segments, list):
                continue

            seen_segment_ids: set[str] = set()
            for seg_idx, segment in enumerate(segments):
                if not isinstance(segment, dict):
                    continue

                seg_id = segment.get("id")
                if isinstance(seg_id, str):
                    seg_path = _get_json_path(
                        "segments",
                        seg_idx,
                        _get_json_path(
                            "tracks",
                            track_idx,
                            _get_json_path(
                                "scenes",
                                scene_idx,
                                "timeline",
                            ),
                        ),
                    )
                    if seg_id in seen_segment_ids:
                        _add_issue(
                            issues=issues,
                            code="S-004",
                            severity=ValidationSeverity.WARNING,
                            category=ValidationCategory.STRUCTURE,
                            message=f"Duplicate segment ID '{seg_id}' in track '{track_id}'.",
                            path=seg_path,
                            recommendation=f"Rename segment ID '{seg_id}' to a unique value.",
                        )
                    seen_segment_ids.add(seg_id)


def _check_collections(
    data: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that collection fields are valid lists (S-005).

    Args:
        data:   The normalized project data.
        issues: The accumulated issues list.

    """
    for parent_key, fld, path_prefix in _COLLECTION_FIELDS:
        if parent_key:
            parent = data.get(parent_key)
            if not isinstance(parent, dict):
                continue
            collection = parent.get(fld)
        else:
            collection = data.get(fld)

        path = f"{path_prefix}/{fld}"

        if collection is not None and not isinstance(collection, list):
            _add_issue(
                issues=issues,
                code="S-005",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.STRUCTURE,
                message=f"Collection '{fld}' is not a valid list.",
                path=path,
                recommendation=f"Change '{fld}' to a list.",
            )
