"""Validation pipeline for the AITL Validator.

The ``ValidationPipeline`` composes multiple ``ValidationStage`` instances
and executes them in a fixed, deterministic order.  Each stage is
responsible for one domain of validation.

Architecture::

    ValidationPipeline
        ├── ProjectStage          (stage 1)
        ├── StructureStage        (stage 2)
        ├── WorkflowStage         (stage 3)   -- future
        ├── ScriptStage           (stage 4)   -- future
        ├── SceneStage            (stage 5)   -- future
        ├── TimelineStage         (stage 6)   -- future
        ├── NarrationStage        (stage 7)   -- future
        ├── AssetStage            (stage 8)   -- future
        ├── RendererStage         (stage 9)   -- future
        ├── CrossReferenceStage   (stage 10)  -- future
        ├── ExportStage           (stage 11)  -- future
        └── SummaryStage          (stage 12)  -- future
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from docshort.validate.models import (
    NormalizedProject,
    ValidationIssue,
    ValidationMode,
)
from docshort.validate.rules import RuleRegistry


@runtime_checkable
class ValidationStage(Protocol):
    """Interface for a single validation stage.

    Each stage is responsible for one domain of validation.  Stages are
    composed into a ``ValidationPipeline`` and executed in deterministic
    order.

    Implementations must set ``name`` as a class variable or instance
    attribute.
    """

    name: str
    """Unique stage name (e.g. ``"project"``, ``"timeline"``)."""

    def validate(
        self,
        project: NormalizedProject,
        issues: list[ValidationIssue],
        mode: ValidationMode,
        registry: RuleRegistry,
    ) -> None:
        """Run validation for this stage.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.  Append new issues here.
            mode:     Current validation mode.
            registry: Rule registry for rule lookups.

        """
        ...


class ValidationPipeline:
    """Ordered collection of ``ValidationStage`` instances.

    Stages execute in a fixed, deterministic order determined at
    pipeline construction time.  Callers may not reorder stages at
    runtime, but may construct custom pipelines with different subsets
    or orderings.
    """

    def __init__(
        self,
        stages: list[ValidationStage] | None = None,
    ) -> None:
        """Initialize the pipeline.

        Args:
            stages: Initial list of stages.  If ``None``, the pipeline
                    starts empty and stages must be added via
                    ``add_stage()``.

        """
        self._stages: list[ValidationStage] = []
        if stages is not None:
            self._stages = list(stages)

    def add_stage(
        self,
        stage: ValidationStage,
        position: str = "end",
    ) -> None:
        """Add a stage at a specific position.

        Args:
            stage:    The stage to add.
            position: One of ``"end"``, ``"start"``, or
                      ``"before:<name>"`` / ``"after:<name>"``.

        Raises:
            ValueError: If the position format is invalid or the
                        reference stage is not found.

        """
        if position == "end":
            self._stages.append(stage)
        elif position == "start":
            self._stages.insert(0, stage)
        elif position.startswith("before:"):
            ref_name = position[len("before:") :]
            idx = self._find_stage_index(ref_name)
            self._stages.insert(idx, stage)
        elif position.startswith("after:"):
            ref_name = position[len("after:") :]
            idx = self._find_stage_index(ref_name)
            self._stages.insert(idx + 1, stage)
        else:
            raise ValueError(
                f"Invalid position '{position}'. "
                f"Use 'end', 'start', 'before:<name>', or 'after:<name>'."
            )

    def _find_stage_index(self, name: str) -> int:
        """Find the index of a stage by name.

        Args:
            name: The stage name to find.

        Returns:
            The index of the stage.

        Raises:
            ValueError: If no stage with the given name is found.

        """
        for i, stage in enumerate(self._stages):
            if stage.name == name:
                return i
        raise ValueError(
            f"No stage named '{name}' found in pipeline. "
            f"Available stages: {[s.name for s in self._stages]}"
        )

    def run(
        self,
        project: NormalizedProject,
        mode: ValidationMode,
        registry: RuleRegistry,
    ) -> list[ValidationIssue]:
        """Run all stages in order, accumulating issues.

        Args:
            project:  Read-only normalized project view.
            mode:     Validation mode (determines which stages run).
            registry: Rule registry.

        Returns:
            All issues found, in discovery order.

        """
        issues: list[ValidationIssue] = []
        for stage in self._stages:
            stage.validate(project, issues, mode, registry)
        return issues

    @property
    def stages(self) -> tuple[ValidationStage, ...]:
        """Read-only view of stages in execution order.

        Returns:
            A tuple of stages in their current execution order.

        """
        return tuple(self._stages)

    def __repr__(self) -> str:
        """Return a debug-friendly representation."""
        names = [s.name for s in self._stages]
        return f"ValidationPipeline(stages={names})"
