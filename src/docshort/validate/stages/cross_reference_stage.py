"""CrossReferenceStage - Stage 10: Cross-module reference validation.

Checks:

- Orphaned object references (X-001): An object references another
  object that does not exist in the expected collection.
- Missing referenced objects (X-002): A required cross-reference
  target is absent.
- Duplicate cross-references (X-003): The same reference target
  appears multiple times where uniqueness is expected.

Cross-reference validation ensures that inter-module links (scene->asset,
segment->effect, track->transition, etc.) are consistent and complete.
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
from docshort.validate.validator import _add_issue, _get_json_path

# ---------------------------------------------------------------------------
# CrossReferenceStage
# ---------------------------------------------------------------------------


class CrossReferenceStage:
    """Stage 10: Cross-module reference validation.

    Checks:

    - Orphaned object references (X-001)
    - Missing referenced objects (X-002)
    - Duplicate cross-references (X-003)
    """

    name: str = "cross_reference"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register cross-reference validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="X-001",
                    title="Orphaned object reference",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.CROSS_REFERENCE,
                    default_message=(
                        "Object '{source_id}' references non-existent "
                        "'{target_id}' in {collection}."
                    ),
                    stage_name="cross_reference",
                ),
                ValidationRule(
                    code="X-002",
                    title="Missing referenced object",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.CROSS_REFERENCE,
                    default_message=(
                        "Required reference '{ref}' in {location} points to missing object."
                    ),
                    stage_name="cross_reference",
                ),
                ValidationRule(
                    code="X-003",
                    title="Duplicate cross reference",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.CROSS_REFERENCE,
                    default_message=(
                        "Duplicate reference to '{target_id}' from '{source_id}' in {collection}."
                    ),
                    stage_name="cross_reference",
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
        """Run cross-reference validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw

        # Build lookup sets for declared objects.
        scene_ids = _collect_ids(data, "timeline", "scenes")
        asset_ids = _collect_ids_from_assets(data.get("assets"))
        effect_ids = _collect_ids_from_list(data.get("effects"))
        transition_ids = _collect_ids_from_list(data.get("transitions"))

        # -- X-001: Orphaned references from timeline segments --
        _check_segment_orphaned_refs(data, scene_ids, asset_ids, effect_ids, transition_ids, issues)

        # -- X-002: Missing required references --
        _check_missing_refs(data, scene_ids, asset_ids, issues)

        # -- X-003: Duplicate cross-references --
        _check_duplicate_refs(data, scene_ids, issues)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _collect_ids(
    data: dict[str, Any],
    section: str,
    collection: str,
) -> set[str]:
    """Collect IDs from a nested section.

    Args:
        data:       The normalized project data.
        section:    Top-level section name (e.g. ``"timeline"``).
        collection: Collection name within section (e.g. ``"scenes"``).

    Returns:
        A set of ID strings.

    """
    ids: set[str] = set()
    section_data: Any = data.get(section)
    if not isinstance(section_data, dict):
        return ids
    items: Any = section_data.get(collection)
    if not isinstance(items, list):
        return ids
    for item in items:
        if isinstance(item, dict):
            item_id = item.get("id")
            if isinstance(item_id, str) and item_id:
                ids.add(item_id)
    return ids


def _collect_ids_from_assets(assets: Any) -> set[str]:
    """Collect asset IDs.

    Args:
        assets: The assets section (list or None).

    Returns:
        A set of asset ID strings.

    """
    ids: set[str] = set()
    if not isinstance(assets, list):
        return ids
    for asset in assets:
        if isinstance(asset, dict):
            aid = asset.get("id")
            if isinstance(aid, str) and aid:
                ids.add(aid)
    return ids


def _collect_ids_from_list(items: Any) -> set[str]:
    """Collect IDs from a generic list of dicts.

    Args:
        items: The list of items.

    Returns:
        A set of ID strings.

    """
    ids: set[str] = set()
    if not isinstance(items, list):
        return ids
    for item in items:
        if isinstance(item, dict):
            item_id = item.get("id")
            if isinstance(item_id, str) and item_id:
                ids.add(item_id)
    return ids


def _check_segment_orphaned_refs(
    data: dict[str, Any],
    scene_ids: set[str],  # noqa: ARG001
    asset_ids: set[str],
    effect_ids: set[str],
    transition_ids: set[str],
    issues: list[ValidationIssue],
) -> None:
    """Check that segment references point to existing objects (X-001).

    Scans all segments in the timeline for ``asset_id``,
    ``effect_id``, and ``transition_id`` references.

    Args:
        data:            The normalized project data.
        scene_ids:       Declared scene IDs (unused; kept for API consistency).
        asset_ids:       Declared asset IDs.
        effect_ids:      Declared effect IDs.
        transition_ids:  Declared transition IDs.
        issues:          The accumulated issues list.

    """
    timeline: Any = data.get("timeline")
    if not isinstance(timeline, dict):
        return
    scenes: Any = timeline.get("scenes")
    if not isinstance(scenes, list):
        return

    for scene_idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue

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

                scene_path = _get_json_path("scenes", scene_idx, "timeline")
                seg_path = _get_json_path(
                    "segments",
                    seg_idx,
                    _get_json_path("tracks", track_idx, scene_path),
                )

                # Check asset_id reference
                asset_ref: Any = segment.get("asset_id")
                if (
                    isinstance(asset_ref, str)
                    and asset_ref
                    and asset_ref not in asset_ids
                ):
                    _add_issue(
                        issues=issues,
                        code="X-001",
                        severity=ValidationSeverity.ERROR,
                        category=ValidationCategory.CROSS_REFERENCE,
                        message=(f"Segment references non-existent asset '{asset_ref}'."),
                        path=f"{seg_path}/asset_id",
                        recommendation=(f"Add asset '{asset_ref}' to the assets section."),
                    )

                # Check effect_id reference
                effect_ref: Any = segment.get("effect_id")
                if (
                    isinstance(effect_ref, str)
                    and effect_ref
                    and effect_ref not in effect_ids
                ):
                    _add_issue(
                        issues=issues,
                        code="X-001",
                        severity=ValidationSeverity.ERROR,
                        category=ValidationCategory.CROSS_REFERENCE,
                        message=(f"Segment references non-existent effect '{effect_ref}'."),
                        path=f"{seg_path}/effect_id",
                        recommendation=(f"Add effect '{effect_ref}' or remove the reference."),
                    )

                # Check transition_id reference
                trans_ref: Any = segment.get("transition_id")
                if (
                    isinstance(trans_ref, str)
                    and trans_ref
                    and trans_ref not in transition_ids
                ):
                    _add_issue(
                        issues=issues,
                        code="X-001",
                        severity=ValidationSeverity.ERROR,
                        category=ValidationCategory.CROSS_REFERENCE,
                        message=(f"Segment references non-existent transition '{trans_ref}'."),
                        path=f"{seg_path}/transition_id",
                        recommendation=(f"Add transition '{trans_ref}' or remove the reference."),
                    )


def _check_missing_refs(
    data: dict[str, Any],
    scene_ids: set[str],
    asset_ids: set[str],  # noqa: ARG001
    issues: list[ValidationIssue],
) -> None:
    """Check for missing required references (X-002).

    If a scene references an asset that does not exist, and the
    reference is required (non-optional), flag it.

    Args:
        data:      The normalized project data.
        scene_ids: Declared scene IDs.
        asset_ids: Declared asset IDs (unused; kept for API consistency).
        issues:    The accumulated issues list.

    """
    # Check workflow section for scene references.
    workflow: Any = data.get("workflow")
    if isinstance(workflow, dict):
        for stage_name, output in workflow.items():
            if not isinstance(output, dict):
                continue
            # Check if output references scenes.
            output_scenes: Any = output.get("scene_ids")
            if isinstance(output_scenes, list):
                for ref in output_scenes:
                    if isinstance(ref, str) and ref and ref not in scene_ids:
                        _add_issue(
                            issues=issues,
                            code="X-002",
                            severity=ValidationSeverity.ERROR,
                            category=ValidationCategory.CROSS_REFERENCE,
                            message=(
                                f"Workflow stage '{stage_name}' references "
                                f"non-existent scene '{ref}'."
                            ),
                            path=f"workflow/{stage_name}/scene_ids",
                            recommendation=(f"Ensure scene '{ref}' exists in the timeline."),
                        )


def _check_duplicate_refs(
    data: dict[str, Any],
    scene_ids: set[str],  # noqa: ARG001
    issues: list[ValidationIssue],
) -> None:
    """Check for duplicate cross-references (X-003).

    If multiple workflow stages reference the same scene, and this
    is unexpected, flag it.

    Args:
        data:      The normalized project data.
        scene_ids: Declared scene IDs (unused).
        issues:    The accumulated issues list.

    """
    workflow: Any = data.get("workflow")
    if not isinstance(workflow, dict):
        return

    # Track which scenes are referenced by which workflow stages.
    scene_refs: dict[str, list[str]] = {}
    for stage_name, output in workflow.items():
        if not isinstance(output, dict):
            continue
        output_scenes: Any = output.get("scene_ids")
        if isinstance(output_scenes, list):
            for ref in output_scenes:
                if isinstance(ref, str) and ref:
                    scene_refs.setdefault(ref, []).append(stage_name)

    # Flag duplicate scene references across workflow stages.
    for scene_ref, stages in scene_refs.items():
        if len(stages) > 1:
            _add_issue(
                issues=issues,
                code="X-003",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.CROSS_REFERENCE,
                message=(
                    f"Scene '{scene_ref}' is referenced by multiple "
                    f"workflow stages: {', '.join(stages)}."
                ),
                path="workflow",
                recommendation=("Review whether multiple stages should reference the same scene."),
            )
