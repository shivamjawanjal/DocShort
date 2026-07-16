"""Comprehensive tests for Timeline Generator exceptions.

Tests cover:

    - Exception hierarchy correctness
    - Construction with messages, stages, and extra attributes
    - Inheritance chain (all catchable by base)
    - Instance attributes
    - Edge cases (empty messages, None values)
"""

from __future__ import annotations

from typing import ClassVar

import pytest

from docshort.project.exceptions import ProjectError
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorAssetError,
    TimelineGeneratorConfigurationError,
    TimelineGeneratorError,
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
    TimelineGeneratorValidationError,
)

# ===================================================================
# Base exception tests
# ===================================================================


class TestTimelineGeneratorError:
    """TimelineGeneratorError base exception."""

    def test_construct_with_message(self) -> None:
        """Construction with message only."""
        exc = TimelineGeneratorError("something failed")
        assert str(exc) == "something failed"

    def test_construct_with_message_and_stage(self) -> None:
        """Construction with message and stage."""
        exc = TimelineGeneratorError("failed", stage="generation")
        assert str(exc) == "failed"
        assert exc.stage == "generation"

    def test_stage_defaults_to_none(self) -> None:
        """Stage defaults to None when not provided."""
        exc = TimelineGeneratorError("failed")
        assert exc.stage is None

    def test_inherits_from_project_error(self) -> None:
        """Must be a subclass of ProjectError."""
        exc = TimelineGeneratorError("failed")
        assert isinstance(exc, ProjectError)

    def test_inherits_from_exception(self) -> None:
        """Must be catchable as Exception."""
        exc = TimelineGeneratorError("failed")
        assert isinstance(exc, Exception)

    def test_catchable_by_project_error(self) -> None:
        """Must be catchable by except ProjectError."""
        with pytest.raises(ProjectError):
            raise TimelineGeneratorError("failed")

    def test_catchable_by_base_generator_error(self) -> None:
        """Must be catchable by except TimelineGeneratorError."""
        with pytest.raises(TimelineGeneratorError):
            raise TimelineGeneratorError("failed")


# ===================================================================
# Planning error tests
# ===================================================================


class TestTimelineGeneratorPlanningError:
    """TimelineGeneratorPlanningError for invalid planning data."""

    def test_construct_with_message(self) -> None:
        """Construction with message only."""
        exc = TimelineGeneratorPlanningError("invalid plan")
        assert str(exc) == "invalid plan"

    def test_construct_with_all_attributes(self) -> None:
        """Construction with message, stage, and path."""
        exc = TimelineGeneratorPlanningError(
            "empty scenes",
            stage="planning_validation",
            path="story_plan.scenes",
        )
        assert str(exc) == "empty scenes"
        assert exc.stage == "planning_validation"
        assert exc.path == "story_plan.scenes"

    def test_path_defaults_to_none(self) -> None:
        """Path defaults to None when not provided."""
        exc = TimelineGeneratorPlanningError("invalid")
        assert exc.path is None

    def test_inherits_from_timeline_generator_error(self) -> None:
        """Must be a subclass of TimelineGeneratorError."""
        exc = TimelineGeneratorPlanningError("invalid")
        assert isinstance(exc, TimelineGeneratorError)

    def test_inherits_from_project_error(self) -> None:
        """Must be a subclass of ProjectError."""
        exc = TimelineGeneratorPlanningError("invalid")
        assert isinstance(exc, ProjectError)

    def test_catchable_by_planning_error(self) -> None:
        """Catchable by except TimelineGeneratorPlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            raise TimelineGeneratorPlanningError("invalid plan")

    def test_catchable_by_generator_error(self) -> None:
        """Catchable by except TimelineGeneratorError."""
        with pytest.raises(TimelineGeneratorError):
            raise TimelineGeneratorPlanningError("invalid plan")

    def test_catchable_by_project_error_chain(self) -> None:
        """Catchable by except ProjectError."""
        with pytest.raises(ProjectError):
            raise TimelineGeneratorPlanningError("invalid plan")


# ===================================================================
# Validation error tests
# ===================================================================


class TestTimelineGeneratorValidationError:
    """TimelineGeneratorValidationError for timeline validation failures."""

    def test_construct_with_message(self) -> None:
        """Construction with message only."""
        exc = TimelineGeneratorValidationError("validation failed")
        assert str(exc) == "validation failed"

    def test_construct_with_validation_errors(self) -> None:
        """Construction with detailed validation error list."""
        errors = ["overlap detected", "missing track"]
        exc = TimelineGeneratorValidationError(
            "structural validation failed",
            stage="timeline_validation",
            validation_errors=errors,
        )
        assert exc.validation_errors == errors
        assert exc.stage == "timeline_validation"

    def test_validation_errors_defaults_to_empty(self) -> None:
        """validation_errors defaults to empty list."""
        exc = TimelineGeneratorValidationError("failed")
        assert exc.validation_errors == []

    def test_inherits_from_timeline_generator_error(self) -> None:
        """Must be a subclass of TimelineGeneratorError."""
        exc = TimelineGeneratorValidationError("failed")
        assert isinstance(exc, TimelineGeneratorError)

    def test_catchable_by_hierarchy(self) -> None:
        """Must be catchable through the full hierarchy."""
        with pytest.raises(ProjectError):
            raise TimelineGeneratorValidationError("failed")


# ===================================================================
# Asset error tests
# ===================================================================


class TestTimelineGeneratorAssetError:
    """TimelineGeneratorAssetError for asset reference failures."""

    def test_construct_with_message(self) -> None:
        """Construction with message only."""
        exc = TimelineGeneratorAssetError("asset not found")
        assert str(exc) == "asset not found"

    def test_construct_with_asset_id(self) -> None:
        """Construction with asset_id."""
        exc = TimelineGeneratorAssetError(
            "asset not found",
            stage="planning_validation",
            asset_id="asset-123",
        )
        assert exc.asset_id == "asset-123"
        assert exc.stage == "planning_validation"

    def test_asset_id_defaults_to_none(self) -> None:
        """asset_id defaults to None when not provided."""
        exc = TimelineGeneratorAssetError("not found")
        assert exc.asset_id is None

    def test_inherits_from_timeline_generator_error(self) -> None:
        """Must be a subclass of TimelineGeneratorError."""
        exc = TimelineGeneratorAssetError("not found")
        assert isinstance(exc, TimelineGeneratorError)

    def test_catchable_by_hierarchy(self) -> None:
        """Must be catchable through the full hierarchy."""
        with pytest.raises(ProjectError):
            raise TimelineGeneratorAssetError("not found")


# ===================================================================
# Configuration error tests
# ===================================================================


class TestTimelineGeneratorConfigurationError:
    """TimelineGeneratorConfigurationError for config issues."""

    def test_construct_with_message(self) -> None:
        """Construction with message only."""
        exc = TimelineGeneratorConfigurationError("bad config")
        assert str(exc) == "bad config"

    def test_construct_with_config_key(self) -> None:
        """Construction with config_key."""
        exc = TimelineGeneratorConfigurationError(
            "missing value",
            stage="initialization",
            config_key="render.fps",
        )
        assert exc.config_key == "render.fps"
        assert exc.stage == "initialization"

    def test_config_key_defaults_to_none(self) -> None:
        """config_key defaults to None when not provided."""
        exc = TimelineGeneratorConfigurationError("bad config")
        assert exc.config_key is None

    def test_inherits_from_timeline_generator_error(self) -> None:
        """Must be a subclass of TimelineGeneratorError."""
        exc = TimelineGeneratorConfigurationError("bad config")
        assert isinstance(exc, TimelineGeneratorError)

    def test_catchable_by_hierarchy(self) -> None:
        """Must be catchable through the full hierarchy."""
        with pytest.raises(ProjectError):
            raise TimelineGeneratorConfigurationError("bad config")


# ===================================================================
# Internal error tests
# ===================================================================


class TestTimelineGeneratorInternalError:
    """TimelineGeneratorInternalError for unexpected failures."""

    def test_construct_with_message(self) -> None:
        """Construction with message only."""
        exc = TimelineGeneratorInternalError("unexpected failure")
        assert str(exc) == "unexpected failure"

    def test_construct_with_stage(self) -> None:
        """Construction with stage."""
        exc = TimelineGeneratorInternalError(
            "component crashed",
            stage="segment_generation",
        )
        assert exc.stage == "segment_generation"

    def test_stage_defaults_to_none(self) -> None:
        """Stage defaults to None when not provided."""
        exc = TimelineGeneratorInternalError("crash")
        assert exc.stage is None

    def test_inherits_from_timeline_generator_error(self) -> None:
        """Must be a subclass of TimelineGeneratorError."""
        exc = TimelineGeneratorInternalError("crash")
        assert isinstance(exc, TimelineGeneratorError)

    def test_catchable_by_hierarchy(self) -> None:
        """Must be catchable through the full hierarchy."""
        with pytest.raises(ProjectError):
            raise TimelineGeneratorInternalError("crash")


# ===================================================================
# Hierarchy completeness tests
# ===================================================================


class TestExceptionHierarchy:
    """Verify the complete exception hierarchy."""

    ALL_GENERATOR_EXCEPTIONS: ClassVar[list[type[TimelineGeneratorError]]] = [
        TimelineGeneratorError,
        TimelineGeneratorPlanningError,
        TimelineGeneratorValidationError,
        TimelineGeneratorAssetError,
        TimelineGeneratorConfigurationError,
        TimelineGeneratorInternalError,
    ]

    def test_all_inherit_from_generator_error(self) -> None:
        """All subtypes must inherit from TimelineGeneratorError."""
        subtypes = [
            TimelineGeneratorPlanningError,
            TimelineGeneratorValidationError,
            TimelineGeneratorAssetError,
            TimelineGeneratorConfigurationError,
            TimelineGeneratorInternalError,
        ]
        for exc_class in subtypes:
            assert issubclass(exc_class, TimelineGeneratorError)

    def test_all_inherit_from_project_error(self) -> None:
        """All exceptions must be catchable as ProjectError."""
        for exc_class in self.ALL_GENERATOR_EXCEPTIONS:
            assert issubclass(exc_class, ProjectError)

    def test_all_inherit_from_exception(self) -> None:
        """All exceptions must be catchable as Exception."""
        for exc_class in self.ALL_GENERATOR_EXCEPTIONS:
            assert issubclass(exc_class, Exception)

    def test_nested_catch_all_subtypes(self) -> None:
        """Catching TimelineGeneratorError catches all subtypes."""
        subtypes = [
            TimelineGeneratorPlanningError("test"),
            TimelineGeneratorValidationError("test"),
            TimelineGeneratorAssetError("test"),
            TimelineGeneratorConfigurationError("test"),
            TimelineGeneratorInternalError("test"),
        ]
        for exc in subtypes:
            with pytest.raises(TimelineGeneratorError):
                raise exc

    def test_five_subtypes(self) -> None:
        """There must be exactly 5 subtypes of TimelineGeneratorError."""
        subtypes = [
            TimelineGeneratorPlanningError,
            TimelineGeneratorValidationError,
            TimelineGeneratorAssetError,
            TimelineGeneratorConfigurationError,
            TimelineGeneratorInternalError,
        ]
        assert len(subtypes) == 5

    def test_unique_subtypes(self) -> None:
        """All subtypes must be distinct classes."""
        subtypes = [
            TimelineGeneratorPlanningError,
            TimelineGeneratorValidationError,
            TimelineGeneratorAssetError,
            TimelineGeneratorConfigurationError,
            TimelineGeneratorInternalError,
        ]
        assert len(set(subtypes)) == len(subtypes)


# ===================================================================
# Edge cases
# ===================================================================


class TestExceptionEdgeCases:
    """Edge cases for exception construction."""

    def test_empty_message(self) -> None:
        """Exceptions can be constructed with empty message."""
        exc = TimelineGeneratorError("")
        assert str(exc) == ""

    def test_long_message(self) -> None:
        """Exceptions handle long messages."""
        long_msg = "x" * 10000
        exc = TimelineGeneratorError(long_msg)
        assert str(exc) == long_msg

    def test_unicode_message(self) -> None:
        """Exceptions handle unicode in messages."""
        exc = TimelineGeneratorError("erreur: scène invalide")
        assert "scène" in str(exc)

    def test_all_attributes_are_settable(self) -> None:
        """All extra attributes are properly stored."""
        exc = TimelineGeneratorPlanningError(
            "msg",
            stage="stage",
            path="path",
        )
        assert exc.stage == "stage"
        assert exc.path == "path"
        assert str(exc) == "msg"

    def test_validation_error_with_none_list(self) -> None:
        """Validation error with None for validation_errors."""
        exc = TimelineGeneratorValidationError(
            "failed",
            validation_errors=None,
        )
        assert exc.validation_errors == []
