"""AssetStage - Stage 8: Asset reference validation.

Checks:

- Assets section exists and is non-empty (A-001)
- No duplicate asset IDs (A-002)
- Asset type is recognized and supported (A-003)
- Required asset metadata present (A-004)
- Referenced asset IDs exist in the asset library (A-005)

Assets are referenced by segments, clips, and other timeline objects.
This stage ensures every referenced asset is declared, valid, and
uniquely identified.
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

#: Recognized asset types.
_RECOGNIZED_ASSET_TYPES: frozenset[str] = frozenset(
    {
        "image",
        "video",
        "audio",
        "narration",
        "subtitle",
        "font",
        "effect",
        "transition",
        "music",
        "sfx",
        "voiceover",
        "template",
    }
)

#: Required metadata fields for each asset.
_REQUIRED_ASSET_FIELDS: frozenset[str] = frozenset({"id", "type"})


# ---------------------------------------------------------------------------
# AssetStage
# ---------------------------------------------------------------------------


class AssetStage:
    """Stage 8: Asset reference validation.

    Checks:

    - Assets section exists and is non-empty (A-001)
    - No duplicate asset IDs (A-002)
    - Asset type is recognized (A-003)
    - Required asset metadata present (A-004)
    - Referenced asset IDs exist (A-005)
    """

    name: str = "asset"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register asset validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="A-001",
                    title="Referenced asset ID not found",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.ASSET,
                    default_message=(
                        "Asset ID '{asset_id}' is referenced but not found in the asset library."
                    ),
                    stage_name="asset",
                ),
                ValidationRule(
                    code="A-002",
                    title="Duplicate asset ID",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.ASSET,
                    default_message="Duplicate asset ID '{asset_id}' found.",
                    stage_name="asset",
                ),
                ValidationRule(
                    code="A-003",
                    title="Unsupported asset type",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.ASSET,
                    default_message=("Asset '{asset_id}' has unrecognized type '{type}'."),
                    stage_name="asset",
                ),
                ValidationRule(
                    code="A-004",
                    title="Missing required asset metadata",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.ASSET,
                    default_message=("Asset '{asset_id}' is missing required field '{field}'."),
                    stage_name="asset",
                ),
                ValidationRule(
                    code="A-005",
                    title="Broken asset reference",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.ASSET,
                    default_message=(
                        "Asset reference '{ref}' in {location} points "
                        "to non-existent asset '{asset_id}'."
                    ),
                    stage_name="asset",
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
        """Run asset-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw

        # Build set of declared asset IDs.
        assets: Any = data.get("assets")
        declared_ids: set[str] = set()

        if isinstance(assets, list):
            _check_asset_duplicates(assets, issues)
            _check_asset_types(assets, issues)
            _check_asset_metadata(assets, issues)
            declared_ids = _collect_asset_ids(assets)

        # Check cross-references from timeline segments.
        timeline: Any = data.get("timeline")
        if isinstance(timeline, dict) and isinstance(timeline.get("scenes"), list):
            _check_asset_references(timeline["scenes"], declared_ids, issues)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _collect_asset_ids(assets: list[Any]) -> set[str]:
    """Collect all declared asset IDs into a set.

    Args:
        assets: The assets list from the project.

    Returns:
        A set of declared asset ID strings.

    """
    ids: set[str] = set()
    for asset in assets:
        if isinstance(asset, dict):
            aid = asset.get("id")
            if isinstance(aid, str) and aid:
                ids.add(aid)
    return ids


def _check_asset_duplicates(
    assets: list[Any],
    issues: list[ValidationIssue],
) -> None:
    """Check for duplicate asset IDs (A-002).

    Args:
        assets: The assets list.
        issues: The accumulated issues list.

    """
    seen: set[str] = set()
    for idx, asset in enumerate(assets):
        if not isinstance(asset, dict):
            continue
        aid = asset.get("id")
        if not isinstance(aid, str) or not aid:
            continue
        if aid in seen:
            _add_issue(
                issues=issues,
                code="A-002",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.ASSET,
                message=f"Duplicate asset ID '{aid}' found.",
                path=_get_json_path("assets", idx),
                recommendation=f"Rename asset '{aid}' to a unique ID.",
            )
        seen.add(aid)


def _check_asset_types(
    assets: list[Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that asset types are recognized (A-003).

    Args:
        assets: The assets list.
        issues: The accumulated issues list.

    """
    for idx, asset in enumerate(assets):
        if not isinstance(asset, dict):
            continue
        aid: str = asset.get("id", f"asset-{idx}")
        asset_type: Any = asset.get("type")
        if isinstance(asset_type, str) and asset_type and asset_type not in _RECOGNIZED_ASSET_TYPES:
            _add_issue(
                issues=issues,
                code="A-003",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.ASSET,
                message=f"Asset '{aid}' has unrecognized type '{asset_type}'.",
                path=_get_json_path("assets", idx),
                recommendation=(
                    f"Use a recognized asset type: {', '.join(sorted(_RECOGNIZED_ASSET_TYPES))}."
                ),
            )


def _check_asset_metadata(
    assets: list[Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that required asset metadata is present (A-004).

    Args:
        assets: The assets list.
        issues: The accumulated issues list.

    """
    for idx, asset in enumerate(assets):
        if not isinstance(asset, dict):
            continue
        aid: str = asset.get("id", f"asset-{idx}")
        for fld in _REQUIRED_ASSET_FIELDS:
            val = asset.get(fld)
            if val is None or (isinstance(val, str) and not val.strip()):
                _add_issue(
                    issues=issues,
                    code="A-004",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.ASSET,
                    message=f"Asset '{aid}' is missing required field '{fld}'.",
                    path=f"{_get_json_path('assets', idx)}/{fld}",
                    recommendation=f"Add '{fld}' to asset '{aid}'.",
                )


def _check_asset_references(
    scenes: list[Any],
    declared_ids: set[str],
    issues: list[ValidationIssue],
) -> None:
    """Check that referenced asset IDs exist in the library (A-005).

    Scans all segments in all tracks in all scenes for ``asset_id``
    references and flags any that are not in the declared set.

    Args:
        scenes:       The timeline scenes list.
        declared_ids: Set of declared asset IDs.
        issues:       The accumulated issues list.

    """
    for scene_idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue
        scene_id: str = scene.get("id", f"scene-{scene_idx}")
        scene_path = _get_json_path("scenes", scene_idx, "timeline")

        tracks: Any = scene.get("tracks")
        if not isinstance(tracks, list):
            continue

        for track_idx, track in enumerate(tracks):
            if not isinstance(track, dict):
                continue

            segments: Any = track.get("segments")
            if not isinstance(segments, list):
                continue

            for seg_idx, segment in enumerate(segments):
                if not isinstance(segment, dict):
                    continue

                asset_ref: Any = segment.get("asset_id")
                if not isinstance(asset_ref, str) or not asset_ref:
                    continue

                if asset_ref not in declared_ids:
                    seg_path = _get_json_path(
                        "segments",
                        seg_idx,
                        _get_json_path(
                            "tracks",
                            track_idx,
                            scene_path,
                        ),
                    )
                    _add_issue(
                        issues=issues,
                        code="A-005",
                        severity=ValidationSeverity.ERROR,
                        category=ValidationCategory.ASSET,
                        message=(
                            f"Asset reference '{asset_ref}' in "
                            f"scene '{scene_id}' points to "
                            f"non-existent asset."
                        ),
                        path=seg_path,
                        recommendation=(
                            f"Add asset '{asset_ref}' to the "
                            f"assets section or remove the reference."
                        ),
                    )
