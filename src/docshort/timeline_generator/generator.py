"""Timeline Generator — primary public API for timeline generation.

This module implements the ``TimelineGenerator`` class defined in
TASK-013 §11 and TASK-013B Milestone 8 (originally Milestone 11 in
revised numbering).

The ``TimelineGenerator`` is the **single public entry point** for
the Timeline Generator module.  It wraps all internal components
and exposes six public methods:

1. ``__init__()``           — initialise with dependencies.
2. ``generate()``          — full timeline generation.
3. ``validate_plan()``     — pre-generation planning validation.
4. ``estimate_duration()`` — lightweight duration estimation.
5. ``preview()``           — lightweight timeline preview.
6. ``generate_report()``   — detailed diagnostics from a result.

The generator is **stateless** after construction.  Each method call
is independent and idempotent for identical inputs.

Architecture:

    ``TimelineGenerator`` sits at the top of the Timeline Generator
    module.  It delegates:

    - Full generation → ``TimelineBuilder.build()``
    - Planning validation → ``validate_plan()``
    - Preview → lightweight computation (no TE objects)
    - Duration estimation → lightweight computation (no TE objects)
    - Report generation → ``GenerationReporter.create_report()``

    The generator never imports Timeline Engine internals.

Cache Integration:

    An optional ``Cache`` instance can be provided via the
    constructor.  When present, ``generate()`` checks the cache
    before executing the pipeline and stores successful results.

    - Cache keys are computed deterministically from the serialised
      ``ProjectPlan`` and ``StoryPlan`` (via ``dataclasses.asdict``
      and ``json.dumps(sort_keys=True)``).
    - Only successful results are cached.  Validation errors,
      planning errors, asset errors, and internal errors are never
      cached.
    - Cached results are deep-copied before returning to preserve
      object identity and prevent mutation of cached state.

    Cache key namespace: ``"timeline_generator"``.

Invariants:

    - Identical inputs produce identical outputs (determinism).
    - No planning input is mutated.
    - No partial timelines are returned on failure.
    - All exceptions are ``TimelineGeneratorError`` subtypes.

Public API:

    - ``TimelineGenerator.generate()``
    - ``TimelineGenerator.validate_plan()``
    - ``TimelineGenerator.estimate_duration()``
    - ``TimelineGenerator.preview()``
    - ``TimelineGenerator.generate_report()``
"""

from __future__ import annotations

import copy
import dataclasses
import json
import time
import uuid
from typing import TYPE_CHECKING, Any

from docshort.assets.types import AssetStatus
from docshort.cache import Cache
from docshort.timeline.models import RationalTime
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorAssetError,
    TimelineGeneratorConfigurationError,
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
    TimelineGeneratorValidationError,
)
from docshort.timeline_generator.generation_reporter import (
    GenerationReporter,
)
from docshort.timeline_generator.output_models import (
    GenerationReport,
    GenerationResult,
    PlanningIssue,
    PlanningValidationResult,
    ScenePreview,
    TimelinePreview,
)
from docshort.timeline_generator.planning_models import (
    AssetReference,
    NarrationPlan,
    ProjectPlan,
    ScenePlan,
    StoryPlan,
)
from docshort.timeline_generator.timeline_builder import (
    TimelineBuilder,
)
from docshort.timeline_generator.validation_adapter import (
    ValidationAdapter,
)
from docshort.timeline_generator.validator import validate_plan

if TYPE_CHECKING:
    from docshort.assets.manager import AssetManager
    from docshort.config.models import Config
    from docshort.timeline_generator.music_step import MusicSearchService

__all__: list[str] = [
    "TimelineGenerator",
]

# Stage name used in exception metadata.
_STAGE: str = "timeline_generator"


class TimelineGenerator:
    """Deterministic timeline assembly from planning data.

    The Timeline Generator transforms structured planning models
    into validated Timeline Engine objects.  It contains no AI
    reasoning, no rendering logic, and no persistence operations.

    The module is stateless.  Each method call is independent and
    idempotent for identical inputs.

    Cache Integration:

        When a ``Cache`` instance is provided:

        1. ``generate()`` computes a deterministic key from the
           serialised ``ProjectPlan`` and ``StoryPlan``.
        2. If the key exists in the cache, the stored result is
           deep-copied and returned immediately — the full
           generation pipeline is skipped.
        3. On successful generation, the result is stored in the
           cache under the same key.
        4. Failed generations (planning, validation, asset, internal)
           are never cached.

        Cache key inputs (deterministic serialisation):

            - ``project_plan`` fields: ``frame_rate``,
              ``resolution_width``, ``resolution_height``,
              ``default_transition``,
              ``default_transition_duration_seconds``,
              ``generation_options``, ``metadata``.
            - ``story_plan`` fields: ``scenes``, ``title``,
              ``target_duration_seconds``, ``metadata``.

        Cache key namespace: ``"timeline_generator"``.

    Usage::

        generator = TimelineGenerator(asset_manager=am, config=cfg)
        result = generator.generate(project_plan, story_plan)
        print(result.timeline)

        # With cache:
        cache = Cache(max_items=100)
        generator = TimelineGenerator(
            asset_manager=am, config=cfg, cache=cache,
        )
        result = generator.generate(project_plan, story_plan)  # miss
        result = generator.generate(project_plan, story_plan)  # hit

    """

    def __init__(
        self,
        asset_manager: AssetManager,
        config: Config,
        cache: Cache | None = None,
        music_search_service: MusicSearchService | None = None,
    ) -> None:
        """Initialise the Timeline Generator.

        Args:
            asset_manager: Asset Manager instance for asset reference
                validation.
            config: Platform configuration for default values.
            cache: Optional ``Cache`` instance for result caching.
                When ``None``, caching is disabled.
            music_search_service: Optional music search service
                (TASK-041).  When provided, ``generate()`` attaches
                background music to narrated scenes before assembly.
                When ``None``, generation is narration-only.

        Raises:
            TimelineGeneratorConfigurationError: If required
                dependencies are ``None``.

        """
        if asset_manager is None:
            raise TimelineGeneratorConfigurationError(
                message="asset_manager must not be None",
                stage=_STAGE,
            )
        if config is None:
            raise TimelineGeneratorConfigurationError(
                message="config must not be None",
                stage=_STAGE,
            )

        self._asset_manager = asset_manager
        self._config = config
        self._cache: Cache | None = cache
        self._music_search_service: MusicSearchService | None = music_search_service

    # ------------------------------------------------------------------
    # 1. generate() — full timeline generation
    # ------------------------------------------------------------------

    def generate(
        self,
        project_plan: ProjectPlan,
        story_plan: StoryPlan,
    ) -> GenerationResult:
        """Generate a complete Timeline from structured planning data.

        Assembles a fully validated Timeline Engine object from the
        provided planning data.  The generated Timeline satisfies all
        Timeline Engine validation rules and is suitable for
        persistence, editing, and rendering.

        The operation is deterministic: identical inputs always produce
        identical outputs.

        Cache behaviour:

            When a ``Cache`` is configured, this method checks for a
            cached result before executing the pipeline.  On a cache
            hit the result is deep-copied and returned without calling
            ``TimelineBuilder`` or any validation logic.  On success
            the result is stored in the cache.

        Music step (TASK-041):

            When a music search service was supplied to the
            constructor, narrated scenes that lack a resolved
            ``MusicPlan`` are searched for background music and the
            selected tracks are registered through the Asset Manager.
            Scenes without narration, scenes that already have a
            resolved music asset, and scenes where no suitable track
            is found are left narration-only.

        Args:
            project_plan: Project-wide planning information including
                frame rate, resolution, and generation options.
            story_plan: Complete story structure containing ordered
                scenes, each with shots, narration, subtitles,
                transitions, and timing targets.

        Returns:
            GenerationResult containing:
                - timeline: The generated Timeline Engine object.
                - report: GenerationReport with statistics.
                - validation_result: TimelineValidationResult from
                  post-generation validation.
                - generation_id: Unique ID for this run (UUID4).
                - duration_ms: Wall-clock generation time.

        Raises:
            TimelineGeneratorPlanningError: If planning data is
                invalid, incomplete, or structurally inconsistent.
            TimelineGeneratorValidationError: If the generated
                Timeline fails validation after assembly.
            TimelineGeneratorAssetError: If required asset references
                cannot be resolved against the Asset Manager.
            TimelineGeneratorInternalError: If an unexpected internal
                failure occurs during generation.

        """
        # -- Cache check ---------------------------------------------------
        cache_key: str | None = None
        if self._cache is not None:
            cache_key = self._compute_cache_key(project_plan, story_plan)
            cached_result = self._cache.get(cache_key)
            if cached_result is not None:
                result: GenerationResult = copy.deepcopy(cached_result)
                return result

        # -- Validate inputs (fail-fast) -----------------------------------
        _validate_generate_inputs(project_plan, story_plan)

        # -- Music step: attach background music to narrated scenes ---------
        if self._music_search_service is not None:
            story_plan = _attach_music(
                story_plan=story_plan,
                asset_manager=self._asset_manager,
                music_search=self._music_search_service,
            )

        # -- Validate asset references --------------------------------------
        _validate_asset_references(
            story_plan=story_plan,
            asset_manager=self._asset_manager,
        )

        # -- Build the timeline ---------------------------------------------
        start = time.perf_counter()

        timeline, report = TimelineBuilder.build(
            project_plan=project_plan,
            story_plan=story_plan,
        )

        elapsed_ms = (time.perf_counter() - start) * 1000.0

        # -- Validate the timeline ------------------------------------------
        adapter = ValidationAdapter()
        validation_result = adapter.validate(timeline)

        # -- Check validation result (PG-100) -------------------------------
        if not validation_result.valid:
            error_messages = [
                f"{issue.rule}: {issue.message}" for issue in validation_result.errors
            ]

            raise TimelineGeneratorValidationError(
                message=(
                    "Timeline Engine structural validation failed "
                    f"with {len(error_messages)} error(s)"
                ),
                stage=_STAGE,
                validation_errors=error_messages,
            )

        # -- Build result ---------------------------------------------------
        generation_id = str(uuid.uuid4())

        result = GenerationResult(
            timeline=timeline,
            report=report,
            validation_result=validation_result,
            generation_id=generation_id,
            duration_ms=elapsed_ms,
        )

        # -- Cache store (success only) -------------------------------------
        if cache_key is not None:
            self._cache.put(cache_key, result)  # type: ignore[union-attr]

        return result

    # ------------------------------------------------------------------
    # 2. validate_plan() — pre-generation planning validation
    # ------------------------------------------------------------------

    def validate_plan(
        self,
        project_plan: ProjectPlan,
        story_plan: StoryPlan,
    ) -> PlanningValidationResult:
        """Validate planning data before generation.

        Performs structural validation of the planning data without
        constructing a Timeline.  Detects missing fields, invalid
        references, timing inconsistencies, and structural errors
        early.

        Args:
            project_plan: Project-wide planning information to validate.
            story_plan: Story structure to validate.

        Returns:
            PlanningValidationResult containing valid flag, errors,
            warnings, and checked rules.

        This method never raises — all issues are returned in the
        result object.

        """
        if project_plan is None or story_plan is None:
            # Return an invalid result rather than raising, per spec.
            issues: list[PlanningIssue] = []
            if project_plan is None:
                issues.append(
                    PlanningIssue(
                        severity="error",
                        path="project_plan",
                        message="project_plan must not be None",
                        rule="PG-000",
                    )
                )
            if story_plan is None:
                issues.append(
                    PlanningIssue(
                        severity="error",
                        path="story_plan",
                        message="story_plan must not be None",
                        rule="PG-000",
                    )
                )
            return PlanningValidationResult(
                valid=False,
                errors=issues,
                warnings=[],
                checked_rules=["PG-000"],
            )

        # Delegate to the planning validation layer.
        return validate_plan(
            project_plan,
            story_plan,
            asset_manager=self._asset_manager,
        )

    # ------------------------------------------------------------------
    # 3. estimate_duration() — lightweight duration estimation
    # ------------------------------------------------------------------

    def estimate_duration(
        self,
        project_plan: ProjectPlan,
        story_plan: StoryPlan,
    ) -> RationalTime:
        """Estimate the total timeline duration without generating.

        Computes the expected total duration of the timeline that would
        be generated from the provided planning data.  This is a
        lightweight operation that does not construct Timeline Engine
        objects.

        Args:
            project_plan: Project-wide planning information (used for
                frame rate).
            story_plan: Story structure with scene timing targets.

        Returns:
            RationalTime representing the estimated total duration.

        Raises:
            TimelineGeneratorPlanningError: If planning data is
                invalid or contains timing information that cannot be
                estimated.

        """
        if project_plan is None or story_plan is None:
            raise TimelineGeneratorPlanningError(
                "project_plan and story_plan must not be None",
                stage=_STAGE,
                path="timeline_generator.estimate_duration",
            )

        if not story_plan.scenes:
            raise TimelineGeneratorPlanningError(
                "story_plan.scenes must contain at least one ScenePlan",
                stage=_STAGE,
                path="timeline_generator.estimate_duration",
            )

        rate = project_plan.frame_rate
        total_ticks = 0

        for scene_plan in story_plan.scenes:
            scene_ticks = _estimate_scene_ticks(scene_plan, rate)
            total_ticks += scene_ticks

        # Subtract transition overlap ticks.
        overlap_ticks = _estimate_transition_overlap_ticks(
            story_plan.scenes,
            rate,
        )
        total_ticks = max(0, total_ticks - overlap_ticks)

        return RationalTime(value=total_ticks, rate=rate)

    # ------------------------------------------------------------------
    # 4. preview() — lightweight timeline preview
    # ------------------------------------------------------------------

    def preview(
        self,
        project_plan: ProjectPlan,
        story_plan: StoryPlan,
    ) -> TimelinePreview:
        """Produce a lightweight preview of the generated timeline.

        Generates a summary representation of the timeline without
        constructing full Timeline Engine objects.  Useful for fast
        inspection, UI previews, and planning validation.

        Args:
            project_plan: Project-wide planning information.
            story_plan: Story structure to preview.

        Returns:
            TimelinePreview containing per-scene summaries, track
            counts, segment counts, estimated duration, and
            validation status.

        Raises:
            TimelineGeneratorPlanningError: If planning data is
                structurally invalid such that even a preview cannot
                be produced.

        """
        if project_plan is None or story_plan is None:
            raise TimelineGeneratorPlanningError(
                "project_plan and story_plan must not be None",
                stage=_STAGE,
                path="timeline_generator.preview",
            )

        if not story_plan.scenes:
            raise TimelineGeneratorPlanningError(
                "story_plan.scenes must contain at least one ScenePlan",
                stage=_STAGE,
                path="timeline_generator.preview",
            )

        rate = project_plan.frame_rate

        # -- Build per-scene previews --------------------------------------
        scene_previews: list[ScenePreview] = []
        total_ticks = 0
        all_track_kinds: set[str] = set()
        total_segment_count = 0

        for scene_plan in story_plan.scenes:
            sp = _build_scene_preview(scene_plan, rate)
            scene_previews.append(sp)
            total_ticks += sp.estimated_duration.value
            total_segment_count += sp.estimated_segment_count

            # Infer track kinds from scene content.
            _collect_track_kinds(scene_plan, all_track_kinds)

        # Subtract transition overlap ticks.
        overlap_ticks = _estimate_transition_overlap_ticks(
            story_plan.scenes,
            rate,
        )
        total_ticks = max(0, total_ticks - overlap_ticks)

        total_duration = RationalTime(value=total_ticks, rate=rate)

        # -- Validation status ---------------------------------------------
        validation = self.validate_plan(project_plan, story_plan)
        if not validation.valid:
            validation_status = "errors"
        elif validation.warnings:
            validation_status = "warnings"
        else:
            validation_status = "valid"

        return TimelinePreview(
            total_duration=total_duration,
            scene_count=len(scene_previews),
            scenes=scene_previews,
            estimated_track_kinds=frozenset(all_track_kinds),
            estimated_segment_count=total_segment_count,
            validation_status=validation_status,
            issues=[*validation.errors, *validation.warnings],
        )

    # ------------------------------------------------------------------
    # 5. generate_report() — detailed diagnostics from a result
    # ------------------------------------------------------------------

    def generate_report(
        self,
        project_plan: ProjectPlan,
        story_plan: StoryPlan,  # noqa: ARG002
        result: GenerationResult,
    ) -> GenerationReport:
        """Return detailed generation statistics and diagnostics.

        Produces a comprehensive report from a completed generation
        result.

        Args:
            project_plan: The original project planning data.
            story_plan: The original story planning data (reserved
                for future use).
            result: The GenerationResult from a prior ``generate()``
                call.

        Returns:
            GenerationReport with timing breakdown, component
            statistics, validation details, and warnings.

        Raises:
            TimelineGeneratorInternalError: If report generation
                fails.

        """
        if result is None:
            raise TimelineGeneratorInternalError(
                "result must not be None",
                stage=_STAGE,
            )

        try:
            return GenerationReporter.create_report(
                project_plan=project_plan,
                timeline=result.timeline,
                validation_result=result.validation_result,
            )
        except Exception as exc:
            raise TimelineGeneratorInternalError(
                f"Failed to generate report: {exc}",
                stage=_STAGE,
            ) from exc

    # ------------------------------------------------------------------
    # Cache support
    # ------------------------------------------------------------------

    def _compute_cache_key(
        self,
        project_plan: ProjectPlan,
        story_plan: StoryPlan,
    ) -> str:
        """Compute a deterministic cache key for generation inputs.

        The key is derived from the deterministic serialisation of the
        ``ProjectPlan`` and ``StoryPlan`` via ``dataclasses.asdict()``
        and ``json.dumps(sort_keys=True)``.

        Cache key namespace: ``"timeline_generator"``.

        Inputs that form the key:

            - ``project_plan.frame_rate``
            - ``project_plan.resolution_width``
            - ``project_plan.resolution_height``
            - ``project_plan.default_transition``
            - ``project_plan.default_transition_duration_seconds``
            - ``project_plan.generation_options``
            - ``project_plan.metadata``
            - ``story_plan.scenes`` (all scene data)
            - ``story_plan.title``
            - ``story_plan.target_duration_seconds``
            - ``story_plan.metadata``
            - ``music_search_active`` (whether a music search service
              is configured — keeps music and narration-only results
              in separate cache entries)

        Args:
            project_plan: Project-wide planning information.
            story_plan: Complete story structure.

        Returns:
            A 64-character hex string (SHA-256 digest).

        """
        serialised: list[dict[str, Any] | bool] = [
            dataclasses.asdict(project_plan),
            dataclasses.asdict(story_plan),
            self._music_search_service is not None,
        ]
        input_str: str = json.dumps(
            serialised,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )
        return self._cache.compute_key(  # type: ignore[union-attr]
            input_str,
            key_namespace="timeline_generator",
        )


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------


def _validate_generate_inputs(
    project_plan: ProjectPlan,
    story_plan: StoryPlan,
) -> None:
    """Validate inputs for generate(). Raises on None or wrong type."""
    if project_plan is None or not isinstance(project_plan, ProjectPlan):
        raise TimelineGeneratorPlanningError(
            "project_plan must be a non-None ProjectPlan instance",
            stage=_STAGE,
            path="timeline_generator.generate",
        )

    if story_plan is None or not isinstance(story_plan, StoryPlan):
        raise TimelineGeneratorPlanningError(
            "story_plan must be a non-None StoryPlan instance",
            stage=_STAGE,
            path="timeline_generator.generate",
        )

    if not story_plan.scenes:
        raise TimelineGeneratorPlanningError(
            "story_plan.scenes must contain at least one ScenePlan",
            stage=_STAGE,
            path="timeline_generator.generate",
        )


def _attach_music(
    *,
    story_plan: StoryPlan,
    asset_manager: AssetManager,
    music_search: MusicSearchService,
) -> StoryPlan:
    """Attach background music plans to narrated scenes (TASK-041)."""
    from docshort.timeline_generator.music_step import attach_music_plans

    return attach_music_plans(story_plan, asset_manager, music_search)


def _validate_asset_references(
    *,
    story_plan: StoryPlan,
    asset_manager: AssetManager,
) -> None:
    """Validate all asset references against the Asset Manager.

    Checks that every ``AssetReference`` in the planning data points
    to an asset that exists in the Asset Manager and is in the
    ``READY`` state.

    Raises:
        TimelineGeneratorAssetError: If an asset reference cannot be
            resolved.

    """
    # Collect all asset references from the planning data.
    refs = _collect_asset_references(story_plan)

    # Check each reference against the Asset Manager.
    for ref in refs:
        _check_asset_reference(ref, asset_manager)


def _collect_asset_references(story_plan: StoryPlan) -> list[AssetReference]:
    """Collect all AssetReference objects from a StoryPlan."""
    refs: list[AssetReference] = []

    for scene_plan in story_plan.scenes:
        # Shots
        for shot in scene_plan.shot_plans:
            if shot.asset is not None:
                refs.append(shot.asset)

        # Narration
        if scene_plan.narration is not None:
            refs.append(scene_plan.narration.asset)

        # Music (TASK-041)
        if scene_plan.music is not None and scene_plan.music.asset is not None:
            refs.append(scene_plan.music.asset)

    return refs


def _check_asset_reference(
    ref: AssetReference,
    asset_manager: AssetManager,
) -> None:
    """Check a single asset reference against the Asset Manager.

    Raises:
        TimelineGeneratorAssetError: If the asset cannot be resolved.

    """
    # Access the registry through the manager's public interface.
    registry = asset_manager.registry

    # The registry provides a lookup-by-ID method.
    asset_entry = registry.get(ref.asset_id)

    if asset_entry is None:
        raise TimelineGeneratorAssetError(
            message=(f"Asset reference '{ref.asset_id}' does not exist in the Asset Manager"),
            stage=_STAGE,
            asset_id=ref.asset_id,
        )

    # Check that the asset is in a usable state. Accept both the
    # AssetStatus enum and legacy plain-string statuses ("READY").
    status = getattr(asset_entry, "status", None)
    if status is not None and status != AssetStatus.READY and str(status).upper() != "READY":
        raise TimelineGeneratorAssetError(
            message=(f"Asset '{ref.asset_id}' is not in READY state (current: {status})"),
            stage=_STAGE,
            asset_id=ref.asset_id,
        )


# ------------------------------------------------------------------
# Preview / estimation helpers
# ------------------------------------------------------------------


def _estimate_scene_ticks(scene_plan: ScenePlan, rate: int) -> int:
    """Estimate the total ticks for a single scene.

    If the scene has a ``timing_target_seconds``, use that.
    Otherwise, sum up shot durations.
    """
    # Prefer explicit timing target.
    if scene_plan.timing_target_seconds is not None:
        return int(scene_plan.timing_target_seconds * rate)

    # Sum shot durations.
    total_seconds = 0.0
    for shot in scene_plan.shot_plans:
        total_seconds += shot.duration_seconds

    # Add narration duration if it exceeds visual duration.
    if scene_plan.narration is not None:
        narration_seconds = _estimate_narration_duration(scene_plan.narration)
        total_seconds = max(total_seconds, narration_seconds)

    return int(total_seconds * rate)


def _estimate_narration_duration(narration: NarrationPlan) -> float:
    """Estimate narration duration in seconds.

    Uses word timing data if available, otherwise uses a simple
    word-count heuristic (150 words per minute).
    """
    if narration.word_timings:
        # Use the last word timing end time.
        last = narration.word_timings[-1]
        return last.end_seconds

    # Heuristic: ~150 words per minute.
    word_count = len(narration.text.split())
    return (word_count / 150.0) * 60.0


def _estimate_transition_overlap_ticks(
    scenes: list[ScenePlan],
    rate: int,
) -> int:
    """Estimate total transition overlap ticks across scenes.

    Each transition between two scenes reduces the total duration by
    the transition duration.

    """
    overlap_ticks = 0

    for i, scene in enumerate(scenes):
        if i == 0:
            # Transition into the first scene doesn't overlap.
            continue

        if scene.transition_in is not None:
            overlap_ticks += int(scene.transition_in.duration_seconds * rate)
        else:
            prev_out = scenes[i - 1].transition_out
            if prev_out is not None:
                overlap_ticks += int(prev_out.duration_seconds * rate)

    return overlap_ticks


def _build_scene_preview(scene_plan: ScenePlan, rate: int) -> ScenePreview:
    """Build a ScenePreview for a single scene plan."""
    estimated_ticks = _estimate_scene_ticks(scene_plan, rate)
    estimated_duration = RationalTime(value=estimated_ticks, rate=rate)

    # Count segments: 1 per shot + 1 for narration + 1 for music
    # + N for subtitles.
    shot_count = len(scene_plan.shot_plans)
    segment_count = shot_count

    if scene_plan.narration is not None:
        segment_count += 1

    if scene_plan.music is not None:
        segment_count += 1

    segment_count += len(scene_plan.subtitle_plans)

    # Count tracks.
    track_count = 0
    if shot_count > 0:
        track_count += 1  # video track
    if scene_plan.narration is not None:
        track_count += 1  # audio track
    if scene_plan.music is not None:
        track_count += 1  # music audio track
    if scene_plan.subtitle_plans:
        track_count += 1  # caption track

    # Detect transitions.
    has_transition = scene_plan.transition_in is not None or scene_plan.transition_out is not None

    return ScenePreview(
        scene_id=scene_plan.id,
        estimated_duration=estimated_duration,
        scene_name=scene_plan.name,
        shot_count=shot_count,
        estimated_track_count=track_count,
        estimated_segment_count=segment_count,
        has_narration=scene_plan.narration is not None,
        has_subtitles=bool(scene_plan.subtitle_plans),
        has_transition=has_transition,
    )


def _collect_track_kinds(
    scene_plan: ScenePlan,
    kinds: set[str],
) -> None:
    """Collect track kinds that would be created for a scene."""
    if scene_plan.shot_plans:
        kinds.add("video")
    if scene_plan.narration is not None:
        kinds.add("audio")
    if scene_plan.music is not None:
        kinds.add("audio")
    if scene_plan.subtitle_plans:
        kinds.add("caption")
