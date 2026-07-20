"""Validation stage implementations for the AITL Validator.

Each stage is one domain of validation.  Stages are composed into a
``ValidationPipeline`` and executed in deterministic order.

Stages implemented in this file:

- **ProjectStage** (stage 1) — ``aitl_schema`` version, top-level field presence
- **StructureStage** (stage 2) — required keys, schema version, root layout,
  duplicate IDs, malformed collections

All other stages are added in subsequent milestones.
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
from docshort.validate.validator import (
    _add_issue,
    _check_required_field,
    _get_json_path,
)

# ---------------------------------------------------------------------------
# Mode-to-stage mapping utility
# ---------------------------------------------------------------------------

#: Stages enabled per validation mode.
#: ``True`` = stage runs in this mode.
_STAGE_MODE_MAP: dict[str, dict[str, bool]] = {
    "project": {"quick": True, "normal": True, "strict": True},
    "structure": {"quick": True, "normal": True, "strict": True},
    "workflow": {"quick": True, "normal": True, "strict": True},
    "script": {"quick": True, "normal": True, "strict": True},
    "scene": {"quick": False, "normal": True, "strict": True},
    "timeline": {"quick": False, "normal": True, "strict": True},
    "narration": {"quick": False, "normal": True, "strict": True},
    "asset": {"quick": False, "normal": True, "strict": True},
    "renderer": {"quick": False, "normal": True, "strict": True},
    "cross_reference": {"quick": False, "normal": False, "strict": True},
    "export": {"quick": False, "normal": False, "strict": True},
    "summary": {"quick": True, "normal": True, "strict": True},
}


def _should_run_stage(stage_name: str, mode: ValidationMode) -> bool:
    """Check whether a stage should run in the given mode.

    Args:
        stage_name: The stage name (e.g. ``"project"``).
        mode:       The validation mode.

    Returns:
        ``True`` if the stage should run.

    """
    mapping = _STAGE_MODE_MAP.get(stage_name, {})
    return mapping.get(mode.value, False)


# ---------------------------------------------------------------------------
# Stage base helpers
# ---------------------------------------------------------------------------

_UNKNOWN_VERSION_TEMPLATE = "Unknown aitl_schema version '{version}'. Expected 'Project.1'."


def _check_schema_version(
    project: NormalizedProject,
    issues: list[ValidationIssue],
) -> str:
    """Check the `aitl_schema` version field.

    If the field is missing or not ``"Project.1"``, a P-002 issue is added.

    Args:
        project: The normalized project.
        issues:  The accumulated issues list.

    Returns:
        The schema version string (or ``"unknown"`` if missing).

    """
    version: Any = project.get("aitl_schema")
    if not version:
        _add_issue(
            issues=issues,
            code="P-002",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.PROJECT,
            message="Missing aitl_schema version field.",
            path="aitl_schema",
        )
        return "unknown"
    version_str = str(version)
    if version_str != "Project.1":
        _add_issue(
            issues=issues,
            code="P-002",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.PROJECT,
            message=_UNKNOWN_VERSION_TEMPLATE.format(version=version_str),
            path="aitl_schema",
            recommendation="Set aitl_schema to 'Project.1'.",
        )
    return version_str


# ---------------------------------------------------------------------------
# ProjectStage
# ---------------------------------------------------------------------------

_PROJECT_REQUIRED_FIELDS: list[str] = ["aitl_schema", "timeline"]


class ProjectStage:
    """Stage 1: Project-level validation.

    Checks:
    - Required top-level fields exist (``aitl_schema``, ``timeline``)
    - ``aitl_schema`` version is ``"Project.1"``
    - Metadata structure (recommended fields)
    """

    name: str = "project"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register project validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="P-001",
                    title="Missing required top-level field",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.PROJECT,
                    default_message="Required top-level field '{field}' is missing.",
                    stage_name="project",
                ),
                ValidationRule(
                    code="P-002",
                    title="Unknown aitl_schema version",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.PROJECT,
                    default_message=(
                        "Unknown aitl_schema version '{version}'. Expected 'Project.1'."
                    ),
                    stage_name="project",
                ),
                ValidationRule(
                    code="P-003",
                    title="Metadata missing recommended fields",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.PROJECT,
                    default_message="Recommended field '{field}' missing from metadata.",
                    stage_name="project",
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
        """Run project-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw

        # -- P-001: Required top-level fields --
        for field in _PROJECT_REQUIRED_FIELDS:
            _check_required_field(
                node=data,
                field=field,
                issues=issues,
                path="",
                category=ValidationCategory.PROJECT,
                module="project",
            )

        # -- P-002: Schema version --
        _check_schema_version(project, issues)

        # -- P-003: Metadata recommended fields --
        metadata: Any = project.get("metadata")
        if isinstance(metadata, dict) and metadata:
            _check_metadata_fields(metadata, issues)
        elif metadata is None or not isinstance(metadata, dict):
            _add_issue(
                issues=issues,
                code="P-003",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.PROJECT,
                message="Metadata section is missing or not a dictionary.",
                path="metadata",
                recommendation="Add a 'metadata' section with recommended fields.",
            )


# Metadata recommended fields (subset of all possible fields).
_RECOMMENDED_METADATA: list[str] = [
    "title",
    "author",
    "description",
    "created_at",
    "export_readiness",
]


def _check_metadata_fields(
    metadata: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check metadata for recommended fields.

    Args:
        metadata: The metadata dictionary.
        issues:   The accumulated issues list.

    """
    for field in _RECOMMENDED_METADATA:
        if field not in metadata or metadata[field] is None:
            _add_issue(
                issues=issues,
                code="P-003",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.PROJECT,
                message=(f"Recommended field '{field}' missing from metadata."),
                path=f"metadata/{field}",
                recommendation=f"Add '{field}' to metadata section.",
            )


# ---------------------------------------------------------------------------
# StructureStage
# ---------------------------------------------------------------------------

# Required keys at the root level (beyond those checked in ProjectStage).
_STRUCTURE_REQUIRED_KEYS: list[str] = ["aitl_schema", "timeline"]

#: The only supported schema version.
_SUPPORTED_SCHEMA_VERSION: str = "Project.1"

#: Known deprecated fields that trigger S-006.
_DEPRECATED_FIELDS: list[str] = [
    "project_name",  # moved to metadata.title
    "version",  # replaced by aitl_schema
    "render",  # moved to renderer section
]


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
                recommendation=(f"Set aitl_schema to '{_SUPPORTED_SCHEMA_VERSION}'."),
            )

        # -- S-003: Root layout well-formed --
        _check_root_types(data, issues)

        # -- S-004: Duplicate IDs --
        _check_duplicate_ids(data, issues)

        # -- S-005: Malformed collections --
        _check_collections(data, issues)

        # -- S-006: Deprecated fields --
        for field in _DEPRECATED_FIELDS:
            if field in data:
                _add_issue(
                    issues=issues,
                    code="S-006",
                    severity=ValidationSeverity.INFO,
                    category=ValidationCategory.STRUCTURE,
                    message=f"Field '{field}' is deprecated.",
                    path=field,
                    recommendation=f"Remove '{field}' from root level.",
                )


# ---------------------------------------------------------------------------
# Structure helpers
# ---------------------------------------------------------------------------

# Expected types for top-level keys.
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
                    recommendation=(f"Change '{key}' to {expected.__name__} type."),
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
                    message=(f"Duplicate ID '{scene_id}' found in 'scenes'."),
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
                        recommendation=(f"Rename track ID '{track_id}' to a unique value."),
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
                            message=(f"Duplicate segment ID '{seg_id}' in track '{track_id}'."),
                            path=seg_path,
                            recommendation=(f"Rename segment ID '{seg_id}' to a unique value."),
                        )
                    seen_segment_ids.add(seg_id)


# Collections that should be lists.
_COLLECTION_FIELDS: list[tuple[str, str, str]] = [
    # (parent_key, field_name, json_path_prefix)
    ("timeline", "scenes", "timeline"),
    ("", "assets", "assets"),
]


def _check_collections(
    data: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that collection fields are valid lists (S-005).

    Args:
        data:   The normalized project data.
        issues: The accumulated issues list.

    """
    for parent_key, field, path_prefix in _COLLECTION_FIELDS:
        if parent_key:
            parent = data.get(parent_key)
            if not isinstance(parent, dict):
                continue
            collection = parent.get(field)
        else:
            collection = data.get(field)

        path = f"{path_prefix}/{field}"

        if collection is not None and not isinstance(collection, list):
            _add_issue(
                issues=issues,
                code="S-005",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.STRUCTURE,
                message=f"Collection '{field}' is not a valid list.",
                path=path,
                recommendation=f"Change '{field}' to a list.",
            )
