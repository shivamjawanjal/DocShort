"""Shared test fixtures for DocShort AI."""

import pathlib
import sys

# Ensure tests directory is on sys.path so importlib can find test plugin modules.
_TESTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

import pytest  # noqa: E402


@pytest.fixture
def minimal_aitl() -> dict:
    """Return a minimal valid AITL document."""
    return {
        "aitl_schema": "Project.1",
        "timeline": {
            "scenes": [],
        },
    }


@pytest.fixture
def three_scene_aitl() -> dict:
    """Return a 3-scene AITL document."""
    return {
        "aitl_schema": "Project.1",
        "metadata": {"topic": "Test", "duration": 30, "tone": "educational"},
        "timeline": {
            "scenes": [
                {
                    "id": "scene-001",
                    "narration": "Scene one text.",
                    "visual_hint": "Introduction image",
                },
                {
                    "id": "scene-002",
                    "narration": "Scene two text.",
                    "visual_hint": "Detail image",
                },
                {
                    "id": "scene-003",
                    "narration": "Scene three text.",
                    "visual_hint": "Conclusion image",
                },
            ],
        },
    }
