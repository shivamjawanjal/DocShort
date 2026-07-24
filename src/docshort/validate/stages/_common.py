"""Shared utilities for validation stages.

This module contains the mode-to-stage mapping and common helpers used
by multiple stage implementations.
"""

from __future__ import annotations

from docshort.validate.models import ValidationMode

# ---------------------------------------------------------------------------
# Mode-to-stage mapping utility
# ---------------------------------------------------------------------------

#: Stages enabled per validation mode.
#: ``True`` = stage runs in this mode.
STAGE_MODE_MAP: dict[str, dict[str, bool]] = {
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
    mapping = STAGE_MODE_MAP.get(stage_name, {})
    return mapping.get(mode.value, False)
