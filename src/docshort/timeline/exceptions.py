"""Timeline Engine exception hierarchy.

All exceptions inherit from ``TimelineError``, which in turn inherits from
``Exception``, ensuring that all timeline errors are catchable by
``except TimelineError:``.

The hierarchy mirrors the pattern established by the Project Manager
(``src/docshort/project/exceptions.py``) and Asset Manager modules.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class TimelineError(Exception):
    """Base exception for all Timeline Engine errors.

    Inherits from ``Exception``. All timeline errors are subtypes of this
    class, making them catchable with ``except TimelineError:``.

    Attributes:
        message: Human-readable error description.
        path:    Optional JSON-path string identifying the offending object
                 (e.g. ``"scenes[0].tracks[1].segments[2]"``).

    """

    def __init__(self, message: str, path: str | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            path:    Optional JSON-path to the offending object.

        """
        self.path = path
        super().__init__(message)


# ---------------------------------------------------------------------------
# Validation errors
# ---------------------------------------------------------------------------


class TimelineValidationError(TimelineError):
    """Raised when a timeline, scene, track, or segment fails validation.

    This is the most common timeline exception. It covers field-type
    mismatches, missing required fields, temporal bound violations, and
    any other rule-based validation failure.

    Attributes:
        message:     Human-readable description of the validation failure.
        path:        Optional JSON-path to the offending field.
        rule_id:     Optional validation rule identifier (e.g. ``"TV-001"``).

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        rule_id: str | None = None,
    ) -> None:
        r"""Initialize the exception.

        Args:
            message:  Description of the validation failure.
            path:     Optional JSON-path to the offending field.
            rule_id:  Optional validation rule ID (e.g. ``\"TV-001\"``).

        """
        self.rule_id = rule_id
        super().__init__(message, path=path)


class TimelineOverlapError(TimelineValidationError):
    """Raised when two non-Gap segments overlap on the same track.

    Attributes:
        message:       Description of the overlapping segments.
        path:          JSON-path to the track containing the overlap.
        segment_a_id:  ID of the first overlapping segment.
        segment_b_id:  ID of the second overlapping segment.

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        segment_a_id: str | None = None,
        segment_b_id: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:       Description of the overlap.
            path:          Optional JSON-path to the track.
            segment_a_id:  Optional ID of the first segment.
            segment_b_id:  Optional ID of the second segment.

        """
        self.segment_a_id = segment_a_id
        self.segment_b_id = segment_b_id
        super().__init__(message, path=path, rule_id="TV-009")


class TimelineTrackError(TimelineValidationError):
    r"""Raised when a segment type is incompatible with the track kind.

    For example, placing a ``NarrationClip`` on a ``\"video\"`` track raises
    this error.

    Attributes:
        message:      Description of the compatibility violation.
        path:         JSON-path to the offending segment.
        track_kind:   The track's kind (e.g. ``\"video\"``).
        segment_type: The segment's class name (e.g. ``\"NarrationClip\"``).

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        track_kind: str | None = None,
        segment_type: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:       Description of the compatibility violation.
            path:          Optional JSON-path to the offending segment.
            track_kind:    The track's kind.
            segment_type:  The segment's type name.

        """
        self.track_kind = track_kind
        self.segment_type = segment_type
        super().__init__(message, path=path, rule_id="TV-008")


# ---------------------------------------------------------------------------
# Identity errors
# ---------------------------------------------------------------------------


class TimelineDuplicateError(TimelineError):
    r"""Raised when a duplicate object ID is detected within a collection.

    Attributes:
        message:     Description of the duplication.
        path:        JSON-path to the duplicate entry.
        object_id:   The duplicate ID value.
        object_type: Type of object (``\"scene\"``, ``\"track\"``, ``\"segment\"``).

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        object_id: str | None = None,
        object_type: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:     Description of the duplication.
            path:        Optional JSON-path to the entry.
            object_id:   The duplicate ID.
            object_type: The type of object that is duplicated.

        """
        self.object_id = object_id
        self.object_type = object_type
        super().__init__(message, path=path)


class TimelineNotFoundError(TimelineError):
    r"""Raised when a scene, track, or segment is not found by ID.

    Attributes:
        message:     Description of the missing object.
        path:        JSON-path indicating where the lookup occurred.
        object_id:   The ID that was searched for.
        object_type: Type of object (``\"scene"\"``, ``\"track"\"``, ``\"segment"\"``).

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        object_id: str | None = None,
        object_type: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:     Description of the missing object.
            path:        Optional JSON-path to the lookup location.
            object_id:   The ID that was searched for.
            object_type: The type of object that was not found.

        """
        self.object_id = object_id
        self.object_type = object_type
        super().__init__(message, path=path)


# ---------------------------------------------------------------------------
# Persistence / serialization errors
# ---------------------------------------------------------------------------


class TimelinePersistenceError(TimelineError):
    """Raised when a save or load operation fails.

    Covers file-not-found, read/write errors, and corrupted data detection
    during persistence.

    Attributes:
        message: Description of the persistence failure.
        path:    Filesystem path that caused the failure.

    """

    def __init__(self, message: str, path: str | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Description of the persistence failure.
            path:    Optional filesystem path.

        """
        super().__init__(message, path=path)


class TimelineSchemaError(TimelineError):
    """Raised when an AITL schema version mismatch is detected.

    Attributes:
        message:          Description of the schema incompatibility.
        path:             JSON-path to the schema field.
        found_version:    The schema version found in the data.
        expected_version: The schema version(s) that would be acceptable.

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        found_version: str | None = None,
        expected_version: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:           Description of the schema error.
            path:              Optional JSON-path to the schema field.
            found_version:     The schema version found.
            expected_version:  The schema version expected.

        """
        self.found_version = found_version
        self.expected_version = expected_version
        super().__init__(message, path=path)


# ---------------------------------------------------------------------------
# Resource / asset errors
# ---------------------------------------------------------------------------


class TimelineAssetError(TimelineError):
    """Raised when an asset reference validation fails.

    Attributes:
        message:  Description of the asset error.
        path:     JSON-path to the asset reference.
        asset_id: The asset ID that caused the failure.

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        asset_id: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:  Description of the asset error.
            path:     Optional JSON-path to the asset reference.
            asset_id: The asset ID that caused the error.

        """
        self.asset_id = asset_id
        super().__init__(message, path=path)


# ---------------------------------------------------------------------------
# Security errors
# ---------------------------------------------------------------------------


class TimelineSecurityError(TimelineError):
    """Raised on path traversal or unsafe operation.

    Attributes:
        message: Description of the security violation.
        path:    The path that triggered the violation.

    """

    def __init__(self, message: str, path: str | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Description of the security violation.
            path:    Optional path that triggered the violation.

        """
        super().__init__(message, path=path)


# ---------------------------------------------------------------------------
# State errors
# ---------------------------------------------------------------------------


class TimelineStateError(TimelineError):
    """Raised when an operation is invalid for the current engine state.

    Examples: calling ``insert_scene()`` when no timeline is loaded,
    or calling ``begin()`` while already in a transaction.

    Attributes:
        message: Description of the state violation.
        path:    Optional context path.

    """

    def __init__(self, message: str, path: str | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Description of the state violation.
            path:    Optional context path.

        """
        super().__init__(message, path=path)


# ---------------------------------------------------------------------------
# Configuration errors
# ---------------------------------------------------------------------------


class TimelineConfigError(TimelineError):
    """Raised when a configuration value is invalid for timeline operations.

    Attributes:
        message:    Description of the configuration error.
        path:       Optional context path.
        config_key: The configuration key that caused the error.

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        config_key: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:    Description of the configuration error.
            path:       Optional context path.
            config_key: Optional config key that caused the error.

        """
        self.config_key = config_key
        super().__init__(message, path=path)


# ---------------------------------------------------------------------------
# Transaction errors
# ---------------------------------------------------------------------------


class TimelineTransactionError(TimelineError):
    """Raised when a transaction operation fails or a rollback is triggered.

    Attributes:
        message:  Description of the transaction failure.
        path:     Optional context path.
        reason:   Optional detailed reason for the failure.

    """

    def __init__(
        self,
        message: str,
        path: str | None = None,
        reason: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the transaction failure.
            path:    Optional context path.
            reason:  Optional reason for the failure.

        """
        self.reason = reason
        super().__init__(message, path=path)


# ---------------------------------------------------------------------------
# Convenience aliases / shorthand exceptions (Milestone 1)
# ---------------------------------------------------------------------------


class RationalTimeError(TimelineValidationError):
    """Raised when ``RationalTime`` construction or arithmetic fails.

    Examples: negative ``value``, zero or negative ``rate``, rate mismatch
    between operands.

    Attributes:
        message: Description of the RationalTime error.

    """

    def __init__(self, message: str) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.

        """
        super().__init__(message, path="RationalTime", rule_id="TV-013")


class TimeRangeError(TimelineValidationError):
    """Raised when ``TimeRange`` construction or validation fails.

    Examples: rate mismatch between ``start_time`` and ``duration``,
    negative duration.

    Attributes:
        message: Description of the TimeRange error.

    """

    def __init__(self, message: str) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.

        """
        super().__init__(message, path="TimeRange", rule_id="TV-014")


class SceneError(TimelineValidationError):
    """Raised when ``Scene`` construction or mutation fails."""

    def __init__(self, message: str, path: str | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            path:    Optional JSON-path to the scene.

        """
        super().__init__(message, path=path)


class TrackError(TimelineValidationError):
    """Raised when ``Track`` construction or mutation fails."""

    def __init__(self, message: str, path: str | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            path:    Optional JSON-path to the track.

        """
        super().__init__(message, path=path)


class SegmentError(TimelineValidationError):
    """Raised when segment construction or mutation fails."""

    def __init__(self, message: str, path: str | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            path:    Optional JSON-path to the segment.

        """
        super().__init__(message, path=path)


class TransitionError(TimelineValidationError):
    """Raised when ``Transition`` construction or validation fails.

    Examples: invalid ``transition_type``, invalid ``direction``.
    """

    def __init__(self, message: str, path: str | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            path:    Optional JSON-path to the transition.

        """
        super().__init__(message, path=path, rule_id="TV-017")
