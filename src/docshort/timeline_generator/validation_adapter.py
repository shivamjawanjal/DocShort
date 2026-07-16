"""ValidationAdapter — delegates timeline validation to the Timeline Engine.

This module implements the ValidationAdapter component defined in
TASK-013 §18.8.  The adapter is the **only** bridge between the
Timeline Generator and the Timeline Engine's validation layer.

Design principles:

1. **No validation logic duplication.**  The adapter delegates
   entirely to ``validate_timeline()`` from the Timeline Engine.
2. **Exception translation.**  ``TimelineEngineError`` is caught and
   re-raised as ``TimelineGeneratorValidationError`` so that callers
   only see Generator-specific exceptions.
3. **Mode locking.**  The adapter always uses ``mode="structural"``
   (see TASK-013 §18.8 rationale).

Architecture rule: This module imports **only** from the Timeline
Engine's public API (``docshort.timeline``).  It must NEVER import
from private/internal TE modules (``docshort.timeline.engine``,
``docshort.timeline.validator._*``, ``docshort.timeline.models._*``).

Public API:

    - ``ValidationAdapter.validate(timeline)`` — validate a Timeline
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from docshort.timeline import (
    ValidationMode,
    ValidationReport,
    validate_timeline,
)
from docshort.timeline.exceptions import (
    TimelineError,
    TimelineValidationError,
)
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorValidationError,
)

if TYPE_CHECKING:
    from docshort.timeline import Timeline

__all__: list[str] = [
    "ValidationAdapter",
]


class ValidationAdapter:
    """Delegates timeline validation to the Timeline Engine.

    The adapter is the sole bridge between the Timeline Generator and
    the Timeline Engine's validation layer.  It does **not** implement
    any validation logic — it delegates entirely to
    ``validate_timeline()`` and translates exceptions.

    Usage::

        adapter = ValidationAdapter()
        report = adapter.validate(timeline)
        if not report.valid:
            for issue in report.issues:
                print(f"{issue.rule}: {issue.message}")

    """

    def validate(self, timeline: Timeline) -> ValidationReport:
        """Validate a timeline using the Timeline Engine.

        Delegates to ``validate_timeline()`` with ``mode="structural"``.

        Args:
            timeline: The Timeline object to validate.

        Returns:
            A ``ValidationReport`` from the Timeline Engine.

        Raises:
            TimelineGeneratorValidationError: If the Timeline Engine
                raises a ``TimelineEngineError`` during validation.

        """
        try:
            return validate_timeline(
                timeline,
                mode=ValidationMode.STRUCTURAL,
            )
        except TimelineValidationError as exc:
            raise TimelineGeneratorValidationError(
                message=str(exc),
                stage="timeline_validation",
            ) from exc
        except TimelineError as exc:
            raise TimelineGeneratorValidationError(
                message=str(exc),
                stage="timeline_validation",
            ) from exc
