"""Tests for Narration module text builder.

This test file covers NarrationBuilder.build() and all normalization
logic for transforming a NarrationRequest into provider-independent
narration text.

Sections:
    1.  Module structure
    2.  Public API
    3.  Construction & basic output
    4.  Determinism
    5.  Whitespace normalization
    6.  Unicode normalization
    7.  Punctuation normalization
    8.  Multi-scene ordering
    9.  Empty narration
    10. Long narration
    11. Invalid request handling
    12. Wrong types
    13. Script validation
    14. Object identity & immutability
    15. Architecture boundaries
    16. Forbidden imports
    17. Docstrings
    18. Export consistency
    19. No randomness
    20. Regression guards
"""

from __future__ import annotations

import ast
import pathlib
import re
import time
from typing import ClassVar

import pytest

from docshort.narration.builder import (
    _SCENE_SEPARATOR,
    NarrationBuilder,
)
from docshort.narration.exceptions import (
    NarrationError,
    NarrationValidationError,
)
from docshort.narration.models import (
    NarrationRequest,
)
from docshort.script_generator.models import (
    SceneScript,
    Script,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_script(
    narrations: list[str] | None = None,
    num_scenes: int = 3,
) -> Script:
    """Create a minimal Script with given narrations.

    If *narrations* is ``None``, generates numbered scenes.
    """
    if narrations is None:
        narrations = [f"Narration text for scene {i}." for i in range(1, num_scenes + 1)]
    scenes = [
        SceneScript(
            id=f"scene-{i:03d}",
            title=f"Scene {i}",
            narration=text,
            visual_description=f"Visual for scene {i}.",
            estimated_duration_seconds=10.0,
        )
        for i, text in enumerate(narrations, start=1)
    ]
    return Script(
        id="script-001",
        title="Test Script",
        scenes=scenes,
        total_duration_seconds=10.0 * len(scenes),
        language="en",
    )


def _make_request(
    script: Script | None = None,
    **kwargs: object,
) -> NarrationRequest:
    """Create a minimal valid NarrationRequest."""
    if script is None:
        script = _make_script()
    return NarrationRequest(script=script, **kwargs)


def _make_single_scene_request(narration: str) -> NarrationRequest:
    """Create a NarrationRequest with a single scene."""
    script = _make_script(narrations=[narration])
    return _make_request(script=script)


# ============================================================================
# Section 1: Module structure
# ============================================================================


class TestModuleStructure:
    """Verify builder module files exist."""

    def test_builder_file_exists(self) -> None:
        """builder.py exists."""
        assert pathlib.Path(
            "src/docshort/narration/builder.py",
        ).is_file()

    def test_builder_has_class(self) -> None:
        """builder.py contains NarrationBuilder class."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        assert "class NarrationBuilder" in source

    def test_builder_has_build_method(self) -> None:
        """builder.py contains build static method."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        assert "def build(" in source


# ============================================================================
# Section 2: Public API
# ============================================================================


class TestPublicAPI:
    """Verify NarrationBuilder is in __all__ and importable."""

    def test_builder_in_all(self) -> None:
        """NarrationBuilder is in __all__."""
        from docshort.narration import __all__ as exports

        assert "NarrationBuilder" in exports

    def test_builder_importable(self) -> None:
        """NarrationBuilder is importable from docshort.narration."""
        from docshort.narration import NarrationBuilder

        assert NarrationBuilder is not None

    def test_all_is_sorted(self) -> None:
        """__all__ list follows isort-style sorting."""
        from docshort.narration import __all__ as exports

        # Assert the exact expected isort-sorted order.
        # isort groups: ALL_CAPS constants → CamelCase → snake_case
        # within each group, sorted case-insensitively.
        expected = [
            "DEFAULT_PITCH",
            "DEFAULT_SAMPLE_RATE",
            "DEFAULT_SPEED",
            "DEFAULT_VOLUME",
            "MAX_PITCH",
            "MAX_SPEED",
            "MAX_VOLUME",
            "MIN_PITCH",
            "MIN_SPEED",
            "MIN_VOLUME",
            "VALID_SAMPLE_RATES",
            "NarrationAsset",
            "NarrationBuilder",
            "NarrationError",
            "NarrationGenerationResult",
            "NarrationGenerator",
            "NarrationInternalError",
            "NarrationProvider",
            "NarrationProviderError",
            "NarrationRequest",
            "NarrationSegment",
            "NarrationValidationError",
            "validate_narration_request",
        ]
        assert exports == expected

    def test_all_contains_expected_count(self) -> None:
        """__all__ has the expected number of exports."""
        from docshort.narration import __all__ as exports

        # 23 exports: 20 M1 + 1 VALID_SAMPLE_RATES + 1 NarrationBuilder (M2)
        # + 1 NarrationGenerator (M4)
        assert len(exports) == 23


# ============================================================================
# Section 3: Construction & basic output
# ============================================================================


class TestBasicOutput:
    """Verify NarrationBuilder produces correct basic output."""

    def test_single_scene(self) -> None:
        """Single scene narration text is returned as-is after normalization."""
        req = _make_single_scene_request("Hello world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_multiple_scenes_joined(self) -> None:
        """Multiple scenes are joined by double newline."""
        script = _make_script(narrations=["Scene one.", "Scene two.", "Scene three."])
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        assert result == "Scene one.\n\nScene two.\n\nScene three."

    def test_output_is_string(self) -> None:
        """Build always returns a string."""
        req = _make_request()
        result = NarrationBuilder.build(req)
        assert isinstance(result, str)

    def test_output_preserves_content(self) -> None:
        """Narration text is preserved without modification."""
        text = "The quick brown fox jumps over the lazy dog."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_scene_separator_is_double_newline(self) -> None:
        """Scene separator constant is exactly two newlines."""
        assert _SCENE_SEPARATOR == "\n\n"

    def test_two_scenes_format(self) -> None:
        """Two scenes produce exactly one blank line between them."""
        script = _make_script(narrations=["First.", "Second."])
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        parts = result.split("\n\n")
        assert len(parts) == 2
        assert parts[0] == "First."
        assert parts[1] == "Second."

    def test_three_scenes_format(self) -> None:
        """Three scenes produce exactly two blank line separators."""
        script = _make_script(narrations=["A", "B", "C"])
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        assert result == "A\n\nB\n\nC"


# ============================================================================
# Section 4: Determinism
# ============================================================================


class TestDeterminism:
    """Verify identical inputs always produce identical output."""

    def test_identical_input_same_output(self) -> None:
        """Two builds with identical input produce identical output."""
        req = _make_request()
        result1 = NarrationBuilder.build(req)
        result2 = NarrationBuilder.build(req)
        assert result1 == result2

    def test_100_repeated_calls(self) -> None:
        """100 identical calls produce the same result."""
        req = _make_request()
        baseline = NarrationBuilder.build(req)
        for _ in range(100):
            assert NarrationBuilder.build(req) == baseline

    def test_deterministic_with_complex_script(self) -> None:
        """Determinism holds for scripts with complex narrations."""
        script = _make_script(
            narrations=[
                "First scene with  spaces.",
                "Second... scene -- with dashes.",
                "Third scene\n\n with extra\n\n\n newlines.",
            ]
        )
        req = _make_request(script=script)
        result1 = NarrationBuilder.build(req)
        result2 = NarrationBuilder.build(req)
        assert result1 == result2


# ============================================================================
# Section 5: Whitespace normalization
# ============================================================================


class TestWhitespaceNormalization:
    """Verify whitespace normalization rules."""

    def test_leading_spaces_trimmed(self) -> None:
        """Leading spaces are trimmed."""
        req = _make_single_scene_request("  Hello world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_trailing_spaces_trimmed(self) -> None:
        """Trailing spaces are trimmed."""
        req = _make_single_scene_request("Hello world.  ")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_multiple_spaces_collapsed(self) -> None:
        """Multiple spaces are collapsed to one."""
        req = _make_single_scene_request("Hello   world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_tabs_collapsed(self) -> None:
        """Tabs are collapsed with spaces."""
        req = _make_single_scene_request("Hello\t\tworld.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_leading_tabs_trimmed(self) -> None:
        """Leading tabs are trimmed."""
        req = _make_single_scene_request("\tHello.")
        result = NarrationBuilder.build(req)
        assert result == "Hello."

    def test_trailing_tabs_trimmed(self) -> None:
        """Trailing tabs are trimmed."""
        req = _make_single_scene_request("Hello.\t\t")
        result = NarrationBuilder.build(req)
        assert result == "Hello."

    def test_multiple_newlines_collapsed(self) -> None:
        """Three or more newlines are collapsed to two."""
        req = _make_single_scene_request("Hello.\n\n\n\nWorld.")
        result = NarrationBuilder.build(req)
        assert result == "Hello.\n\nWorld."

    def test_two_newlines_preserved(self) -> None:
        """Exactly two newlines within a segment are preserved."""
        req = _make_single_scene_request("Hello.\n\nWorld.")
        result = NarrationBuilder.build(req)
        assert result == "Hello.\n\nWorld."

    def test_single_newline_preserved(self) -> None:
        """Single newlines are preserved."""
        req = _make_single_scene_request("Hello.\nWorld.")
        result = NarrationBuilder.build(req)
        assert result == "Hello.\nWorld."

    def test_leading_newlines_trimmed(self) -> None:
        """Leading newlines are trimmed."""
        req = _make_single_scene_request("\n\nHello.")
        result = NarrationBuilder.build(req)
        assert result == "Hello."

    def test_trailing_newlines_trimmed(self) -> None:
        """Trailing newlines are trimmed."""
        req = _make_single_scene_request("Hello.\n\n")
        result = NarrationBuilder.build(req)
        assert result == "Hello."

    def test_mixed_whitespace_collapsed(self) -> None:
        """Mixed spaces and tabs are collapsed."""
        req = _make_single_scene_request("Hello \t  \t world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."


# ============================================================================
# Section 6: Unicode normalization
# ============================================================================


class TestUnicodeNormalization:
    """Verify Unicode whitespace normalization."""

    def test_nbsp_to_space(self) -> None:
        """Non-breaking space is normalized to regular space."""
        req = _make_single_scene_request("Hello\u00a0world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_em_space_to_space(self) -> None:
        """EM SPACE is normalized to regular space."""
        req = _make_single_scene_request("Hello\u2003world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_thin_space_to_space(self) -> None:
        """THIN SPACE is normalized to regular space."""
        req = _make_single_scene_request("Hello\u2009world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_ideographic_space_to_space(self) -> None:
        """IDEOGRAPHIC SPACE is normalized to regular space."""
        req = _make_single_scene_request("Hello\u3000world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_zero_width_space_removed(self) -> None:
        """ZERO WIDTH SPACE is removed."""
        req = _make_single_scene_request("Hello\u200bworld.")
        result = NarrationBuilder.build(req)
        assert result == "Helloworld."

    def test_zero_width_joiner_removed(self) -> None:
        """ZERO WIDTH JOINER is removed."""
        req = _make_single_scene_request("Hello\u200dworld.")
        result = NarrationBuilder.build(req)
        assert result == "Helloworld."

    def test_line_separator_to_newline(self) -> None:
        """LINE SEPARATOR is normalized to newline."""
        req = _make_single_scene_request("Hello\u2028World.")
        result = NarrationBuilder.build(req)
        assert result == "Hello\nWorld."

    def test_paragraph_separator_to_newline(self) -> None:
        """PARAGRAPH SEPARATOR is normalized to newline."""
        req = _make_single_scene_request("Hello\u2029World.")
        result = NarrationBuilder.build(req)
        assert result == "Hello\nWorld."

    def test_bom_removed(self) -> None:
        """BYTE ORDER MARK is removed."""
        req = _make_single_scene_request("\ufeffHello.")
        result = NarrationBuilder.build(req)
        assert result == "Hello."

    def test_narrow_nbsp_to_space(self) -> None:
        """NARROW NO-BREAK SPACE is normalized to space."""
        req = _make_single_scene_request("Hello\u202fworld.")
        result = NarrationBuilder.build(req)
        assert result == "Hello world."

    def test_mixed_unicode_whitespace(self) -> None:
        """Multiple Unicode whitespace types are all normalized."""
        req = _make_single_scene_request("A\u00a0B\u2003C\u3000D")
        result = NarrationBuilder.build(req)
        assert result == "A B C D"

    def test_unicode_preserves_content(self) -> None:
        """Non-whitespace Unicode content is preserved."""
        req = _make_single_scene_request("Japanese: \u65e5\u672c\u8a9e")
        result = NarrationBuilder.build(req)
        assert "\u65e5\u672c\u8a9e" in result


# ============================================================================
# Section 7: Punctuation normalization
# ============================================================================


class TestPunctuationNormalization:
    """Verify punctuation normalization rules."""

    def test_three_dots_to_ellipsis(self) -> None:
        """Three periods are normalized to ellipsis character."""
        req = _make_single_scene_request("Wait... please.")
        result = NarrationBuilder.build(req)
        assert result == "Wait\u2026 please."

    def test_four_dots_to_ellipsis(self) -> None:
        """Four periods are normalized to single ellipsis."""
        req = _make_single_scene_request("Wait.... please.")
        result = NarrationBuilder.build(req)
        assert result == "Wait\u2026 please."

    def test_five_dots_to_ellipsis(self) -> None:
        """Five periods are normalized to single ellipsis."""
        req = _make_single_scene_request("Wait..... please.")
        result = NarrationBuilder.build(req)
        assert result == "Wait\u2026 please."

    def test_double_dash_to_em_dash(self) -> None:
        """Double dash is normalized to em dash."""
        req = _make_single_scene_request("Hello -- world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello \u2014 world."

    def test_double_dash_no_spaces(self) -> None:
        """Double dash without spaces is normalized to em dash."""
        req = _make_single_scene_request("Hello--world.")
        result = NarrationBuilder.build(req)
        assert result == "Hello\u2014world."

    def test_double_dash_at_start(self) -> None:
        """Double dash at start of text is normalized."""
        req = _make_single_scene_request("-- Hello.")
        result = NarrationBuilder.build(req)
        assert result == "\u2014 Hello."

    def test_double_dash_at_end(self) -> None:
        """Double dash at end of text is normalized."""
        req = _make_single_scene_request("Hello --")
        result = NarrationBuilder.build(req)
        assert result == "Hello \u2014"

    def test_single_dash_preserved(self) -> None:
        """Single dashes are not affected."""
        req = _make_single_scene_request("A-B")
        result = NarrationBuilder.build(req)
        assert result == "A-B"

    def test_three_dots_in_sentence(self) -> None:
        """Ellipsis within sentence is normalized correctly."""
        req = _make_single_scene_request(
            "The answer is... complicated.",
        )
        result = NarrationBuilder.build(req)
        assert result == "The answer is\u2026 complicated."

    def test_multiple_dashes(self) -> None:
        """Multiple double dashes are all normalized."""
        req = _make_single_scene_request("A -- B -- C")
        result = NarrationBuilder.build(req)
        assert result == "A \u2014 B \u2014 C"

    def test_double_dash_inside_word_normalized(self) -> None:
        """Double dash inside a word is normalized to em dash."""
        req = _make_single_scene_request("well--known")
        result = NarrationBuilder.build(req)
        assert result == "well\u2014known"


# ============================================================================
# Section 8: Multi-scene ordering
# ============================================================================


class TestMultiSceneOrdering:
    """Verify scene ordering is preserved exactly."""

    def test_scene_order_preserved(self) -> None:
        """Scenes appear in their original order."""
        narrations = ["Alpha.", "Beta.", "Gamma.", "Delta."]
        script = _make_script(narrations=narrations)
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        parts = result.split("\n\n")
        for i, narration in enumerate(narrations):
            assert parts[i] == narration

    def test_reversed_order_preserved(self) -> None:
        """Reversed scene order is preserved."""
        narrations = ["Third.", "Second.", "First."]
        script = _make_script(narrations=narrations)
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        parts = result.split("\n\n")
        assert parts == ["Third.", "Second.", "First."]

    def test_single_scene_no_separator(self) -> None:
        """Single scene has no separator."""
        req = _make_single_scene_request("Only scene.")
        result = NarrationBuilder.build(req)
        assert "\n\n" not in result

    def test_five_scenes(self) -> None:
        """Five scenes produce exactly four separators."""
        narrations = [f"Scene {i}." for i in range(1, 6)]
        script = _make_script(narrations=narrations)
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        assert result.count("\n\n") == 4
        parts = result.split("\n\n")
        assert len(parts) == 5

    def test_scene_order_matches_script(self) -> None:
        """Scene order matches script.scenes order."""
        narrations = ["Z-first.", "A-middle.", "M-last."]
        script = _make_script(narrations=narrations)
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        assert result.startswith("Z-first.")
        assert "A-middle." in result
        assert result.endswith("M-last.")


# ============================================================================
# Section 9: Empty narration
# ============================================================================


class TestEmptyNarration:
    """Verify handling of empty narration text."""

    def test_empty_narration_preserved(self) -> None:
        """Empty narration text is included in output."""
        req = _make_single_scene_request("")
        result = NarrationBuilder.build(req)
        assert result == ""

    def test_whitespace_only_narration_becomes_empty(self) -> None:
        """Whitespace-only narration normalizes to empty."""
        req = _make_single_scene_request("   \t\n  ")
        result = NarrationBuilder.build(req)
        assert result == ""

    def test_empty_among_non_empty(self) -> None:
        """Empty scene among non-empty scenes is included."""
        script = _make_script(narrations=["Before.", "", "After."])
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        assert result == "Before.\n\n\n\nAfter."

    def test_all_empty_scenes(self) -> None:
        """All empty scenes produce empty segments."""
        script = _make_script(narrations=["", "", ""])
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        # Three empty segments joined by double newlines
        assert result == "\n\n\n\n"


# ============================================================================
# Section 10: Long narration
# ============================================================================


class TestLongNarration:
    """Verify handling of long narration text."""

    def test_long_paragraph(self) -> None:
        """Long paragraph is preserved in full."""
        words = ["word"] * 500
        text = " ".join(words)
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_many_scenes(self) -> None:
        """Many scenes produce correct output."""
        narrations = [f"Scene number {i} narration." for i in range(50)]
        script = _make_script(narrations=narrations)
        req = _make_request(script=script)
        result = NarrationBuilder.build(req)
        parts = result.split("\n\n")
        assert len(parts) == 50

    def test_long_scene_with_newlines(self) -> None:
        """Long scene with internal newlines normalizes correctly."""
        text = "Paragraph one.\n\nParagraph two.\n\n\n\nParagraph three."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == "Paragraph one.\n\nParagraph two.\n\nParagraph three."


# ============================================================================
# Section 11: Invalid request handling
# ============================================================================


class TestInvalidRequest:
    """Verify NarrationValidationError for invalid inputs."""

    def test_none_request(self) -> None:
        """None request raises NarrationValidationError."""
        with pytest.raises(NarrationValidationError, match="None"):
            NarrationBuilder.build(None)

    def test_none_request_has_stage(self) -> None:
        """None request error has stage='builder'."""
        with pytest.raises(NarrationValidationError) as exc_info:
            NarrationBuilder.build(None)
        assert exc_info.value.stage == "builder"

    def test_none_request_has_path(self) -> None:
        """None request error has path='request'."""
        with pytest.raises(NarrationValidationError) as exc_info:
            NarrationBuilder.build(None)
        assert exc_info.value.path == "request"

    def test_none_request_is_narration_error(self) -> None:
        """None request error is a NarrationError."""
        with pytest.raises(NarrationError):
            NarrationBuilder.build(None)


# ============================================================================
# Section 12: Wrong types
# ============================================================================


class TestWrongTypes:
    """Verify error handling for wrong input types."""

    def test_string_request(self) -> None:
        """String input raises NarrationValidationError."""
        with pytest.raises(NarrationValidationError, match="NarrationRequest"):
            NarrationBuilder.build("not a request")

    def test_dict_request(self) -> None:
        """Dict input raises NarrationValidationError."""
        with pytest.raises(NarrationValidationError, match="NarrationRequest"):
            NarrationBuilder.build({"script": "not a script"})

    def test_int_request(self) -> None:
        """Integer input raises NarrationValidationError."""
        with pytest.raises(NarrationValidationError, match="NarrationRequest"):
            NarrationBuilder.build(42)

    def test_list_request(self) -> None:
        """List input raises NarrationValidationError."""
        with pytest.raises(NarrationValidationError, match="NarrationRequest"):
            NarrationBuilder.build(["not", "a", "request"])

    def test_wrong_type_has_correct_type_name(self) -> None:
        """Error message includes the actual type name."""
        with pytest.raises(NarrationValidationError, match="str"):
            NarrationBuilder.build("hello")

    def test_wrong_type_has_stage_and_path(self) -> None:
        """Wrong type error has correct stage and path."""
        with pytest.raises(NarrationValidationError) as exc_info:
            NarrationBuilder.build(42)
        assert exc_info.value.stage == "builder"
        assert exc_info.value.path == "request"


# ============================================================================
# Section 13: Script validation
# ============================================================================


class TestScriptValidation:
    """Verify error handling for invalid scripts."""

    def test_no_script(self) -> None:
        """Request with None script raises NarrationValidationError."""
        req = _make_request()
        # Override the script after construction to bypass __post_init__
        object.__setattr__(req, "script", None)
        with pytest.raises(NarrationValidationError, match="script"):
            NarrationBuilder.build(req)

    def test_script_without_scenes(self) -> None:
        """Script with no scenes raises NarrationValidationError."""
        script = Script(
            id="empty-script",
            title="Empty",
            scenes=[],
            total_duration_seconds=0.0,
            language="en",
        )
        req = _make_request(script=script)
        with pytest.raises(NarrationValidationError, match="scene"):
            NarrationBuilder.build(req)

    def test_script_without_scenes_has_correct_stage(self) -> None:
        """Script with no scenes error has stage='builder'."""
        script = Script(
            id="empty-script",
            title="Empty",
            scenes=[],
            total_duration_seconds=0.0,
            language="en",
        )
        req = _make_request(script=script)
        with pytest.raises(NarrationValidationError) as exc_info:
            NarrationBuilder.build(req)
        assert exc_info.value.stage == "builder"

    def test_scene_without_narration(self) -> None:
        """Scene missing narration attribute raises error."""
        req = _make_request()

        # Create a mock scene without narration attribute
        class FakeScene:
            id = "fake"
            title = "Fake"

        # Override scenes with fake scene
        object.__setattr__(req.script, "scenes", [FakeScene()])

        with pytest.raises(NarrationValidationError, match="narration"):
            NarrationBuilder.build(req)


# ============================================================================
# Section 14: Object identity & immutability
# ============================================================================


class TestObjectIdentity:
    """Verify object identity protection."""

    def test_request_not_mutated(self) -> None:
        """Request object is not mutated by build."""
        script = _make_script(narrations=["Hello.", "World."])
        req = _make_request(script=script)
        original_script_id = req.script.id
        original_scenes = list(req.script.scenes)
        NarrationBuilder.build(req)
        assert req.script.id == original_script_id
        assert req.script.scenes == original_scenes

    def test_metadata_not_mutated(self) -> None:
        """Request metadata is not mutated by build."""
        metadata = {"key": "value", "nested": {"inner": True}}
        script = _make_script(narrations=["Hello."])
        req = _make_request(script=script, metadata=metadata)
        original_metadata = dict(metadata)
        NarrationBuilder.build(req)
        assert req.metadata == original_metadata

    def test_repeated_calls_independent(self) -> None:
        """Multiple build calls produce independent strings."""
        req = _make_request()
        result1 = NarrationBuilder.build(req)
        result2 = NarrationBuilder.build(req)
        assert result1 == result2
        assert result1 is not result2

    def test_script_scenes_not_mutated(self) -> None:
        """Script scenes list is not mutated by build."""
        script = _make_script(narrations=["A", "B", "C"])
        req = _make_request(script=script)
        original_count = len(script.scenes)
        original_texts = [s.narration for s in script.scenes]
        NarrationBuilder.build(req)
        assert len(script.scenes) == original_count
        assert [s.narration for s in script.scenes] == original_texts


# ============================================================================
# Section 15: Architecture boundaries
# ============================================================================


class TestArchitectureBoundaries:
    """Verify builder module has correct imports only."""

    _FORBIDDEN_IMPORTS: ClassVar[list[str]] = [
        "kokoro",
        "edge_tts",
        "openai",
        "google",
        "anthropic",
        "httpx",
        "aiohttp",
        "requests",
        "asyncio",
        "threading",
        "hashlib",
        "timeline",
        "workflow",
        "renderer",
        "cache",
        "director",
    ]

    @staticmethod
    def _get_imports_from_file(filepath: str) -> list[str]:
        """Extract all import module names from a Python file using AST."""
        source = pathlib.Path(filepath).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        return imports

    def test_no_forbidden_imports(self) -> None:
        """builder.py does not import forbidden packages."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        for forbidden in self._FORBIDDEN_IMPORTS:
            assert forbidden not in imports, f"builder.py imports forbidden package '{forbidden}'"

    def test_only_imports_narration(self) -> None:
        """builder.py only imports from narration and stdlib."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        local_imports = [i for i in imports if i.startswith("docshort.")]
        for imp in local_imports:
            assert imp.startswith("docshort.narration."), (
                f"builder.py imports unexpected module '{imp}'"
            )

    def test_no_file_io(self) -> None:
        """builder.py does not import pathlib, os, or io for file ops."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        for forbidden in ("pathlib", "os", "io"):
            assert forbidden not in imports, f"builder.py imports forbidden '{forbidden}'"

    def test_no_network_calls(self) -> None:
        """builder.py does not import socket, urllib, or httpx."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        for forbidden in ("socket", "urllib", "httpx", "aiohttp"):
            assert forbidden not in imports, f"builder.py imports forbidden '{forbidden}'"

    def test_no_hashlib(self) -> None:
        """builder.py does not import hashlib."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        assert "hashlib" not in imports

    def test_no_asyncio(self) -> None:
        """builder.py does not import asyncio."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        assert "asyncio" not in imports

    def test_no_threading(self) -> None:
        """builder.py does not import threading."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        assert "threading" not in imports

    def test_no_timeline_imports(self) -> None:
        """builder.py does not import timeline module."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        assert "docshort.timeline" not in imports

    def test_no_workflow_imports(self) -> None:
        """builder.py does not import workflow module."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        assert "docshort.workflow" not in imports

    def test_no_renderer_imports(self) -> None:
        """builder.py does not import renderer."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        for forbidden in ("renderer", "docshort.renderer"):
            assert forbidden not in imports

    def test_no_cache_imports(self) -> None:
        """builder.py does not import cache module."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        assert "docshort.cache" not in imports

    def test_no_director_imports(self) -> None:
        """builder.py does not import director module."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/builder.py",
        )
        assert "docshort.director" not in imports
        assert "docshort.ai_director" not in imports


# ============================================================================
# Section 16: Forbidden imports
# ============================================================================


class TestForbiddenImports:
    """Verify builder has no forbidden provider/TTS imports."""

    def test_no_tts_imports(self) -> None:
        """builder.py does not import any TTS provider."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        for provider in ("kokoro", "edge_tts", "piper", "xtts"):
            assert provider not in source, f"builder.py references TTS provider '{provider}'"

    def test_no_ai_provider_imports(self) -> None:
        """builder.py does not import any AI provider."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        for provider in ("openai", "anthropic", "google", "ollama"):
            assert provider not in source, f"builder.py references AI provider '{provider}'"

    def test_no_subprocess(self) -> None:
        """builder.py does not import subprocess."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        assert "subprocess" not in source

    def test_no_file_open(self) -> None:
        """builder.py does not contain open() calls for file I/O."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        # Check for open() used as file I/O (not re.compile or similar)
        assert "open(" not in source

    def test_no_requests_import(self) -> None:
        """builder.py does not import requests."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        assert "import requests" not in source


# ============================================================================
# Section 17: Docstrings
# ============================================================================


class TestDocstrings:
    """Verify builder module has proper documentation."""

    def test_module_docstring(self) -> None:
        """builder.py has a module docstring."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        docstring = ast.get_docstring(tree)
        assert docstring is not None
        assert len(docstring) > 20

    def test_class_docstring(self) -> None:
        """NarrationBuilder has a class docstring."""
        assert NarrationBuilder.__doc__ is not None
        assert len(NarrationBuilder.__doc__) > 20

    def test_build_method_docstring(self) -> None:
        """build() has a method docstring."""
        assert NarrationBuilder.build.__doc__ is not None
        assert len(NarrationBuilder.build.__doc__) > 20


# ============================================================================
# Section 18: Export consistency
# ============================================================================


class TestExportConsistency:
    """Verify exports match between __init__.py and __all__."""

    def test_builder_importable_from_package(self) -> None:
        """NarrationBuilder is importable from docshort.narration."""
        from docshort.narration import NarrationBuilder

        assert NarrationBuilder is not None
        assert hasattr(NarrationBuilder, "build")

    def test_builder_matches_class(self) -> None:
        """Imported NarrationBuilder is the same class as in builder.py."""
        from docshort.narration import NarrationBuilder
        from docshort.narration.builder import (
            NarrationBuilder as DirectImport,
        )

        assert NarrationBuilder is DirectImport

    def test_all_names_are_strings(self) -> None:
        """All names in __all__ are strings."""
        from docshort.narration import __all__ as exports

        for name in exports:
            assert isinstance(name, str)


# ============================================================================
# Section 19: No randomness
# ============================================================================


class TestNoRandomness:
    """Verify builder produces no random output."""

    def test_no_uuid_in_output(self) -> None:
        """Output does not contain UUID patterns."""
        req = _make_request()
        result = NarrationBuilder.build(req)
        # UUID pattern: 8-4-4-4-12 hex
        uuid_pattern = re.compile(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        )
        assert uuid_pattern.search(result) is None

    def test_no_timestamp_in_output(self) -> None:
        """Output does not contain timestamp patterns."""
        req = _make_request()
        timestamp = str(time.time())
        result = NarrationBuilder.build(req)
        assert timestamp not in result

    def test_no_random_in_builder_source(self) -> None:
        """builder.py does not import random or uuid."""
        source = pathlib.Path(
            "src/docshort/narration/builder.py",
        ).read_text(encoding="utf-8")
        assert "import random" not in source
        assert "import uuid" not in source
        assert "random." not in source

    def test_output_deterministic_across_calls(self) -> None:
        """Multiple calls produce byte-identical output."""
        req = _make_request()
        results = [NarrationBuilder.build(req) for _ in range(50)]
        assert len(set(results)) == 1


# ============================================================================
# Section 20: Regression guards
# ============================================================================


class TestRegressionGuards:
    """Verify edge cases and regression protection."""

    def test_special_characters_preserved(self) -> None:
        """Special characters in narration are preserved."""
        text = "Price: $100 (50% off)! Email: user@example.com"
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_numbers_preserved(self) -> None:
        """Numbers in narration are preserved."""
        text = "In 1492, Columbus sailed the ocean blue."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_quotes_preserved(self) -> None:
        """Quotation marks are preserved."""
        text = 'She said, "Hello world."'
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_single_quotes_preserved(self) -> None:
        """Single quotes are preserved."""
        text = "It's a beautiful day."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_colon_preserved(self) -> None:
        """Colons are preserved."""
        text = "The three elements are: fire, water, earth."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_semicolon_preserved(self) -> None:
        """Semicolons are preserved."""
        text = "First part; second part."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_question_mark_preserved(self) -> None:
        """Question marks are preserved."""
        text = "Is this the end?"
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_exclamation_preserved(self) -> None:
        """Exclamation marks are preserved."""
        text = "What a time to be alive!"
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_slash_preserved(self) -> None:
        """Forward slashes are preserved."""
        text = "The cat/dog problem is well-known."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_backslash_not_in_output(self) -> None:
        """Backslashes in input are preserved as-is."""
        text = "Path: C:\\Users\\test"
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_comma_preserved(self) -> None:
        """Commas are preserved."""
        text = "One, two, three."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_parentheses_preserved(self) -> None:
        """Parentheses are preserved."""
        text = "The capital (Paris) is beautiful."
        req = _make_single_scene_request(text)
        result = NarrationBuilder.build(req)
        assert result == text

    def test_builder_is_class(self) -> None:
        """NarrationBuilder is a class, not a function."""
        assert isinstance(NarrationBuilder, type)

    def test_build_is_staticmethod(self) -> None:
        """build() is a static method."""
        import inspect

        assert isinstance(
            inspect.getattr_static(NarrationBuilder, "build"),
            staticmethod,
        )
