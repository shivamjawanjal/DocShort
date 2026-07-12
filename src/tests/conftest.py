"""Shared test fixtures for DocShort AI."""

import pytest


@pytest.fixture
def minimal_aitl() -> dict:
    """Returns a minimal valid AITL document."""
    return {
        "aitl_schema": "Project.1",
        "timeline": {
            "scenes": [],
        },
    }


@pytest.fixture
def three_scene_aitl() -> dict:
    """Returns a 3-scene AITL document."""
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
