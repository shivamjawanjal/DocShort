"""Comprehensive tests for Script Generator Milestone 1 — Planning models.

Tests cover:

    - Model creation (all 4 models)
    - Equality comparison
    - Hashing (frozen dataclasses)
    - Serialization (to_dict / from_dict round-trip)
    - Unicode handling
    - Metadata deep-copy safety
    - Immutability enforcement
    - Object identity (UUID4 generation)
    - Invalid construction (ValueError)
"""

from __future__ import annotations

import uuid

import pytest

from docshort.script_generator.models import (
    SUPPORTED_AUDIENCES,
    SUPPORTED_STYLES,
    SUPPORTED_TONES,
    SceneScript,
    Script,
    ScriptGenerationRequest,
    ScriptGenerationResult,
    _deep_copy_metadata,
    _generate_id,
)

# ===================================================================
# Helper: valid request fixture
# ===================================================================


def _make_request(**overrides: object) -> ScriptGenerationRequest:
    """Create a valid ``ScriptGenerationRequest`` with optional overrides."""
    defaults: dict[str, object] = {
        "project_id": "proj-001",
        "prompt": "Create a documentary about the history of computing.",
        "language": "en",
        "target_duration_seconds": 120.0,
        "style": "documentary",
        "audience": "general",
        "tone": "neutral",
    }
    defaults.update(overrides)
    return ScriptGenerationRequest(**defaults)  # type: ignore[arg-type]


def _make_scene(**overrides: object) -> SceneScript:
    """Create a valid ``SceneScript`` with optional overrides."""
    defaults: dict[str, object] = {
        "title": "Introduction",
        "narration": "The story of computing begins in the early 20th century.",
        "visual_description": "Black and white footage of early computers.",
        "estimated_duration_seconds": 15.0,
    }
    defaults.update(overrides)
    return SceneScript(**defaults)  # type: ignore[arg-type]


def _make_script(**overrides: object) -> Script:
    """Create a valid ``Script`` with optional overrides."""
    scenes = [
        _make_scene(title="Scene 1"),
        _make_scene(title="Scene 2"),
    ]
    defaults: dict[str, object] = {
        "title": "The History of Computing",
        "scenes": scenes,
        "total_duration_seconds": 30.0,
        "language": "en",
    }
    defaults.update(overrides)
    return Script(**defaults)  # type: ignore[arg-type]


def _make_result(**overrides: object) -> ScriptGenerationResult:
    """Create a valid ``ScriptGenerationResult`` with optional overrides."""
    script = _make_script()
    defaults: dict[str, object] = {
        "script": script,
        "provider": "test-provider",
        "model": "test-model",
        "generation_time_ms": 1234.5,
    }
    defaults.update(overrides)
    return ScriptGenerationResult(**defaults)  # type: ignore[arg-type]


# ===================================================================
# generate_id tests
# ===================================================================


class TestGenerateID:
    """UUID4 ID generation."""

    def test_returns_string(self) -> None:
        """ID must be a string."""
        oid = _generate_id()
        assert isinstance(oid, str)

    def test_uuid4_format(self) -> None:
        """ID must match UUID4 format."""
        oid = _generate_id()
        parsed = uuid.UUID(oid)
        assert parsed.version == 4

    def test_lowercase_hex(self) -> None:
        """ID must be lowercase hex."""
        oid = _generate_id()
        assert oid == oid.lower()

    def test_standard_format(self) -> None:
        """ID must be 36 characters with 4 hyphens."""
        oid = _generate_id()
        assert len(oid) == 36
        assert oid.count("-") == 4

    def test_uniqueness(self) -> None:
        """Multiple calls must produce unique IDs."""
        ids = {_generate_id() for _ in range(100)}
        assert len(ids) == 100


# ===================================================================
# ScriptGenerationRequest tests
# ===================================================================


class TestScriptGenerationRequest:
    """ScriptGenerationRequest model tests."""

    # -- Creation --

    def test_create_with_defaults(self) -> None:
        """Request can be created with all defaults except required fields."""
        req = ScriptGenerationRequest(
            project_id="p1",
            prompt="Hello world",
        )
        assert req.project_id == "p1"
        assert req.prompt == "Hello world"
        assert req.language == "en"
        assert req.target_duration_seconds == 60.0
        assert req.style == "documentary"
        assert req.audience == "general"
        assert req.tone == "neutral"
        assert req.metadata is None

    def test_create_with_all_fields(self) -> None:
        """Request can be created with all fields specified."""
        meta = {"key": "value"}
        req = ScriptGenerationRequest(
            project_id="p2",
            prompt="Tell me a story",
            language="es",
            target_duration_seconds=300.0,
            style="cinematic",
            audience="adults",
            tone="dramatic",
            metadata=meta,
        )
        assert req.project_id == "p2"
        assert req.language == "es"
        assert req.target_duration_seconds == 300.0
        assert req.style == "cinematic"
        assert req.audience == "adults"
        assert req.tone == "dramatic"
        assert req.metadata == meta

    def test_empty_project_id_raises(self) -> None:
        """Empty project_id must raise ValueError."""
        with pytest.raises(ValueError, match="project_id"):
            ScriptGenerationRequest(project_id="", prompt="test")

    def test_empty_prompt_raises(self) -> None:
        """Empty prompt must raise ValueError."""
        with pytest.raises(ValueError, match="prompt"):
            ScriptGenerationRequest(project_id="p1", prompt="")

    def test_zero_duration_raises(self) -> None:
        """Zero duration must raise ValueError."""
        with pytest.raises(ValueError, match="target_duration_seconds"):
            ScriptGenerationRequest(
                project_id="p1",
                prompt="test",
                target_duration_seconds=0.0,
            )

    def test_negative_duration_raises(self) -> None:
        """Negative duration must raise ValueError."""
        with pytest.raises(ValueError, match="target_duration_seconds"):
            ScriptGenerationRequest(
                project_id="p1",
                prompt="test",
                target_duration_seconds=-10.0,
            )

    # -- Equality --

    def test_equality(self) -> None:
        """Two requests with identical fields must be equal."""
        r1 = _make_request()
        r2 = _make_request()
        assert r1 == r2

    def test_inequality_different_prompt(self) -> None:
        """Requests with different prompts must not be equal."""
        r1 = _make_request(prompt="A")
        r2 = _make_request(prompt="B")
        assert r1 != r2

    def test_inequality_different_type(self) -> None:
        """Request compared to non-Request must not be equal."""
        r1 = _make_request()
        result = r1.__eq__("not a request")
        assert result is NotImplemented or result is False

    # -- Hashing --

    def test_hashable(self) -> None:
        """Request must be usable in sets and dicts."""
        r1 = _make_request()
        r2 = _make_request()
        s = {r1, r2}
        assert len(s) == 1  # same content → same hash

    def test_hash_consistency(self) -> None:
        """Hash must be consistent across calls."""
        r1 = _make_request()
        h1 = hash(r1)
        h2 = hash(r1)
        assert h1 == h2

    # -- Immutability --

    def test_immutable_project_id(self) -> None:
        """Cannot assign to frozen field."""
        req = _make_request()
        with pytest.raises(AttributeError):
            req.project_id = "new"  # type: ignore[misc]

    def test_immutable_prompt(self) -> None:
        """Cannot assign to frozen field."""
        req = _make_request()
        with pytest.raises(AttributeError):
            req.prompt = "new"  # type: ignore[misc]

    def test_immutable_language(self) -> None:
        """Cannot assign to frozen field."""
        req = _make_request()
        with pytest.raises(AttributeError):
            req.language = "fr"  # type: ignore[misc]

    # -- Serialization round-trip --

    def test_to_dict_keys(self) -> None:
        """to_dict must contain all expected keys."""
        req = _make_request()
        d = req.to_dict()
        expected = {
            "audience",
            "language",
            "project_id",
            "prompt",
            "style",
            "target_duration_seconds",
            "tone",
        }
        assert expected.issubset(set(d.keys()))

    def test_to_dict_sorted(self) -> None:
        """to_dict keys must be alphabetically sorted."""
        req = _make_request()
        d = req.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_round_trip(self) -> None:
        """to_dict → from_dict must preserve all fields."""
        req = _make_request(metadata={"foo": "bar"})
        d = req.to_dict()
        req2 = ScriptGenerationRequest.from_dict(d)
        assert req.project_id == req2.project_id
        assert req.prompt == req2.prompt
        assert req.language == req2.language
        assert req.target_duration_seconds == req2.target_duration_seconds
        assert req.style == req2.style
        assert req.audience == req2.audience
        assert req.tone == req2.tone
        assert req.metadata == req2.metadata

    def test_deterministic_serialization(self) -> None:
        """Repeated serialization must produce identical output."""
        req = _make_request()
        d1 = req.to_dict()
        d2 = req.to_dict()
        assert d1 == d2

    def test_metadata_deep_copy_on_serialize(self) -> None:
        """to_dict must not share mutable references with the model."""
        meta = {"nested": {"key": "value"}}
        req = _make_request(metadata=meta)
        d = req.to_dict()
        d["metadata"]["nested"]["key"] = "mutated"
        assert req.metadata is not None
        assert req.metadata["nested"]["key"] == "value"

    def test_metadata_deep_copy_on_deserialize(self) -> None:
        """from_dict must not share mutable references with input."""
        d = _make_request(metadata={"nested": {"key": "value"}}).to_dict()
        req = ScriptGenerationRequest.from_dict(d)
        d["metadata"]["nested"]["key"] = "mutated"
        assert req.metadata is not None
        assert req.metadata["nested"]["key"] == "value"

    # -- Unicode --

    def test_unicode_prompt(self) -> None:
        """Request must handle unicode characters."""
        req = _make_request(prompt="日本語のドキュメンタリーを作成してください")
        d = req.to_dict()
        req2 = ScriptGenerationRequest.from_dict(d)
        assert req2.prompt == "日本語のドキュメンタリーを作成してください"

    def test_unicode_metadata(self) -> None:
        """Metadata must handle unicode values."""
        req = _make_request(metadata={"emoji": "\u2764\ufe0f"})
        d = req.to_dict()
        req2 = ScriptGenerationRequest.from_dict(d)
        assert req2.metadata is not None
        assert req2.metadata["emoji"] == "\u2764\ufe0f"


# ===================================================================
# SceneScript tests
# ===================================================================


class TestSceneScript:
    """SceneScript model tests."""

    # -- Creation --

    def test_create_with_defaults(self) -> None:
        """Scene can be created with defaults."""
        scene = SceneScript()
        assert scene.id  # auto-generated
        assert scene.title == ""
        assert scene.narration == ""
        assert scene.visual_description == ""
        assert scene.estimated_duration_seconds == 10.0
        assert scene.metadata is None

    def test_create_with_all_fields(self) -> None:
        """Scene can be created with all fields."""
        meta = {"key": "val"}
        scene = SceneScript(
            title="Act 1",
            narration="Once upon a time...",
            visual_description="A wide shot of a landscape.",
            estimated_duration_seconds=20.0,
            metadata=meta,
        )
        assert scene.title == "Act 1"
        assert scene.narration == "Once upon a time..."
        assert scene.visual_description == "A wide shot of a landscape."
        assert scene.estimated_duration_seconds == 20.0
        assert scene.metadata == meta

    def test_auto_generated_id(self) -> None:
        """ID must be auto-generated if not provided."""
        s1 = SceneScript()
        s2 = SceneScript()
        assert s1.id != s2.id

    def test_empty_id_raises(self) -> None:
        """Empty id must raise ValueError."""
        with pytest.raises(ValueError, match="id"):
            SceneScript(id="")

    def test_zero_duration_raises(self) -> None:
        """Zero duration must raise ValueError."""
        with pytest.raises(ValueError, match="estimated_duration_seconds"):
            SceneScript(estimated_duration_seconds=0.0)

    def test_negative_duration_raises(self) -> None:
        """Negative duration must raise ValueError."""
        with pytest.raises(ValueError, match="estimated_duration_seconds"):
            SceneScript(estimated_duration_seconds=-5.0)

    # -- Equality --

    def test_equality(self) -> None:
        """Two scenes with same fields (including same id) must be equal."""
        sid = "scene-001"
        s1 = SceneScript(id=sid, title="A")
        s2 = SceneScript(id=sid, title="A")
        assert s1 == s2

    def test_inequality_different_id(self) -> None:
        """Scenes with different IDs must not be equal."""
        s1 = SceneScript(id="s1", title="A")
        s2 = SceneScript(id="s2", title="A")
        assert s1 != s2

    # -- Hashing --

    def test_hashable(self) -> None:
        """Scene must be usable in sets."""
        sid = "scene-001"
        s1 = SceneScript(id=sid, title="A")
        s2 = SceneScript(id=sid, title="A")
        assert len({s1, s2}) == 1

    # -- Immutability --

    def test_immutable_title(self) -> None:
        """Cannot assign to frozen field."""
        scene = _make_scene()
        with pytest.raises(AttributeError):
            scene.title = "new"  # type: ignore[misc]

    # -- Serialization round-trip --

    def test_round_trip(self) -> None:
        """to_dict → from_dict must preserve all fields."""
        scene = _make_scene(metadata={"x": 1})
        d = scene.to_dict()
        scene2 = SceneScript.from_dict(d)
        assert scene.id == scene2.id
        assert scene.title == scene2.title
        assert scene.narration == scene2.narration
        assert scene.visual_description == scene2.visual_description
        assert scene.estimated_duration_seconds == scene2.estimated_duration_seconds
        assert scene.metadata == scene2.metadata

    def test_deterministic_serialization(self) -> None:
        """Repeated serialization must produce identical output."""
        scene = _make_scene()
        d1 = scene.to_dict()
        d2 = scene.to_dict()
        assert d1 == d2

    def test_to_dict_sorted(self) -> None:
        """to_dict keys must be alphabetically sorted."""
        scene = _make_scene()
        d = scene.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_metadata_deep_copy(self) -> None:
        """to_dict must deep-copy metadata."""
        meta = {"nested": [1, 2, 3]}
        scene = _make_scene(metadata=meta)
        d = scene.to_dict()
        d["metadata"]["nested"].append(4)
        assert scene.metadata is not None
        assert len(scene.metadata["nested"]) == 3

    # -- Unicode --

    def test_unicode_fields(self) -> None:
        """Scene must handle unicode in all text fields."""
        scene = SceneScript(
            title="\u00e9t\u00e9\u00e9",
            narration="\u00fc\u00f6\u00e4",
            visual_description="\u4e16\u754c",
        )
        d = scene.to_dict()
        scene2 = SceneScript.from_dict(d)
        assert scene2.title == "\u00e9t\u00e9\u00e9"
        assert scene2.narration == "\u00fc\u00f6\u00e4"
        assert scene2.visual_description == "\u4e16\u754c"


# ===================================================================
# Script tests
# ===================================================================


class TestScript:
    """Script model tests."""

    # -- Creation --

    def test_create_with_defaults(self) -> None:
        """Script can be created with defaults."""
        script = Script()
        assert script.id  # auto-generated
        assert script.title == ""
        assert script.scenes == []
        assert script.total_duration_seconds == 0.0
        assert script.language == "en"
        assert script.metadata is None

    def test_create_with_all_fields(self) -> None:
        """Script can be created with all fields."""
        scenes = [_make_scene(), _make_scene()]
        meta = {"tag": "test"}
        script = Script(
            title="My Script",
            scenes=scenes,
            total_duration_seconds=120.0,
            language="fr",
            metadata=meta,
        )
        assert script.title == "My Script"
        assert len(script.scenes) == 2
        assert script.total_duration_seconds == 120.0
        assert script.language == "fr"
        assert script.metadata == meta

    def test_empty_id_raises(self) -> None:
        """Empty id must raise ValueError."""
        with pytest.raises(ValueError, match="id"):
            Script(id="")

    # -- Equality --

    def test_equality(self) -> None:
        """Two scripts with same fields must be equal."""
        sid = "script-001"
        scenes = [_make_scene()]
        s1 = Script(id=sid, title="A", scenes=scenes)
        s2 = Script(id=sid, title="A", scenes=scenes)
        assert s1 == s2

    def test_inequality_different_title(self) -> None:
        """Scripts with different titles must not be equal."""
        s1 = Script(id="s1", title="A")
        s2 = Script(id="s1", title="B")
        assert s1 != s2

    # -- Hashing --

    def test_not_hashable_with_scenes(self) -> None:
        """Script with scenes list is not hashable (lists are unhashable)."""
        scenes = [_make_scene()]
        script = Script(id="s1", title="A", scenes=scenes)
        with pytest.raises(TypeError, match="unhashable"):
            hash(script)

    # -- Immutability --

    def test_immutable_title(self) -> None:
        """Cannot assign to frozen field."""
        script = _make_script()
        with pytest.raises(AttributeError):
            script.title = "new"  # type: ignore[misc]

    def test_immutable_scenes(self) -> None:
        """Cannot reassign scenes list (frozen)."""
        script = _make_script()
        with pytest.raises(AttributeError):
            script.scenes = []  # type: ignore[misc]

    # -- Serialization round-trip --

    def test_round_trip(self) -> None:
        """to_dict → from_dict must preserve all fields."""
        script = _make_script(metadata={"key": "val"})
        d = script.to_dict()
        script2 = Script.from_dict(d)
        assert script.id == script2.id
        assert script.title == script2.title
        assert len(script2.scenes) == len(script.scenes)
        assert script.total_duration_seconds == script2.total_duration_seconds
        assert script.language == script2.language
        assert script.metadata == script2.metadata

    def test_round_trip_scene_details(self) -> None:
        """Round-trip must preserve scene details."""
        scenes = [_make_scene(title="First"), _make_scene(title="Second")]
        script = Script(title="Test", scenes=scenes, total_duration_seconds=30.0)
        d = script.to_dict()
        script2 = Script.from_dict(d)
        for orig, rt in zip(script.scenes, script2.scenes, strict=True):
            assert orig.id == rt.id
            assert orig.title == rt.title
            assert orig.narration == rt.narration

    def test_deterministic_serialization(self) -> None:
        """Repeated serialization must produce identical output."""
        script = _make_script()
        d1 = script.to_dict()
        d2 = script.to_dict()
        assert d1 == d2

    def test_to_dict_sorted(self) -> None:
        """to_dict keys must be alphabetically sorted."""
        script = _make_script()
        d = script.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_empty_scenes_round_trip(self) -> None:
        """Empty scenes list must round-trip correctly."""
        script = Script(title="Empty")
        d = script.to_dict()
        script2 = Script.from_dict(d)
        assert script2.scenes == []

    # -- Unicode --

    def test_unicode_title(self) -> None:
        """Script must handle unicode title."""
        script = Script(title="\u3053\u3093\u306b\u3061\u306f")
        d = script.to_dict()
        script2 = Script.from_dict(d)
        assert script2.title == "\u3053\u3093\u306b\u3061\u306f"


# ===================================================================
# ScriptGenerationResult tests
# ===================================================================


class TestScriptGenerationResult:
    """ScriptGenerationResult model tests."""

    # -- Creation --

    def test_create_with_defaults(self) -> None:
        """Result can be created with defaults."""
        script = _make_script()
        result = ScriptGenerationResult(script=script)
        assert result.script == script
        assert result.provider == "unknown"
        assert result.model == "unknown"
        assert result.generation_time_ms == 0.0
        assert result.metadata is None

    def test_create_with_all_fields(self) -> None:
        """Result can be created with all fields."""
        script = _make_script()
        meta = {"tokens": 1000}
        result = ScriptGenerationResult(
            script=script,
            provider="openai",
            model="gpt-4",
            generation_time_ms=2500.0,
            metadata=meta,
        )
        assert result.provider == "openai"
        assert result.model == "gpt-4"
        assert result.generation_time_ms == 2500.0
        assert result.metadata == meta

    # -- Equality --

    def test_equality(self) -> None:
        """Two results with same script must be equal."""
        script = _make_script()
        r1 = ScriptGenerationResult(
            script=script,
            provider="a",
            model="m",
            generation_time_ms=1.0,
        )
        r2 = ScriptGenerationResult(
            script=script,
            provider="a",
            model="m",
            generation_time_ms=1.0,
        )
        assert r1 == r2

    def test_inequality_different_provider(self) -> None:
        """Results with different providers must not be equal."""
        script = _make_script()
        r1 = ScriptGenerationResult(script=script, provider="a")
        r2 = ScriptGenerationResult(script=script, provider="b")
        assert r1 != r2

    # -- Hashing --

    def test_not_hashable(self) -> None:
        """Result containing Script with scenes is not hashable."""
        script = _make_script()
        result = ScriptGenerationResult(script=script)
        with pytest.raises(TypeError, match="unhashable"):
            hash(result)

    # -- Immutability --

    def test_immutable_provider(self) -> None:
        """Cannot assign to frozen field."""
        result = _make_result()
        with pytest.raises(AttributeError):
            result.provider = "new"  # type: ignore[misc]

    def test_immutable_script(self) -> None:
        """Cannot reassign script (frozen)."""
        result = _make_result()
        with pytest.raises(AttributeError):
            result.script = Script()  # type: ignore[misc]

    # -- Serialization round-trip --

    def test_round_trip(self) -> None:
        """to_dict → from_dict must preserve all fields."""
        result = _make_result(metadata={"x": 1})
        d = result.to_dict()
        result2 = ScriptGenerationResult.from_dict(d)
        assert result.script.id == result2.script.id
        assert result.provider == result2.provider
        assert result.model == result2.model
        assert result.generation_time_ms == result2.generation_time_ms
        assert result.metadata == result2.metadata

    def test_deterministic_serialization(self) -> None:
        """Repeated serialization must produce identical output."""
        result = _make_result()
        d1 = result.to_dict()
        d2 = result.to_dict()
        assert d1 == d2

    def test_to_dict_sorted(self) -> None:
        """to_dict keys must be alphabetically sorted."""
        result = _make_result()
        d = result.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_metadata_deep_copy_on_serialize(self) -> None:
        """to_dict must not share mutable references."""
        meta = {"nested": {"key": "val"}}
        result = _make_result(metadata=meta)
        d = result.to_dict()
        d["metadata"]["nested"]["key"] = "mutated"
        assert result.metadata is not None
        assert result.metadata["nested"]["key"] == "val"

    def test_metadata_deep_copy_on_deserialize(self) -> None:
        """from_dict must not share mutable references with input."""
        d = _make_result(metadata={"nested": {"key": "val"}}).to_dict()
        result = ScriptGenerationResult.from_dict(d)
        d["metadata"]["nested"]["key"] = "mutated"
        assert result.metadata is not None
        assert result.metadata["nested"]["key"] == "val"

    # -- Unicode --

    def test_unicode_provider(self) -> None:
        """Result must handle unicode provider name."""
        result = _make_result(provider="\u00e9cran")
        d = result.to_dict()
        result2 = ScriptGenerationResult.from_dict(d)
        assert result2.provider == "\u00e9cran"


# ===================================================================
# _deep_copy_metadata tests
# ===================================================================


class TestDeepCopyMetadata:
    """_deep_copy_metadata helper tests."""

    def test_none_returns_none(self) -> None:
        """None input must return None."""
        assert _deep_copy_metadata(None) is None

    def test_returns_independent_copy(self) -> None:
        """Must return a deep copy, not the same reference."""
        meta = {"a": {"b": [1, 2, 3]}}
        copied = _deep_copy_metadata(meta)
        assert copied is not meta
        assert copied == meta

    def test_mutation_isolation(self) -> None:
        """Mutating the copy must not affect the original."""
        meta = {"a": {"b": [1, 2, 3]}}
        copied = _deep_copy_metadata(meta)
        assert copied is not None
        copied["a"]["b"].append(4)
        assert meta["a"]["b"] == [1, 2, 3]


# ===================================================================
# Module-level constants tests
# ===================================================================


class TestModuleConstants:
    """Validate module-level constant values."""

    def test_supported_styles_non_empty(self) -> None:
        """SUPPORTED_STYLES must not be empty."""
        assert len(SUPPORTED_STYLES) > 0

    def test_supported_audiences_non_empty(self) -> None:
        """SUPPORTED_AUDIENCES must not be empty."""
        assert len(SUPPORTED_AUDIENCES) > 0

    def test_supported_tones_non_empty(self) -> None:
        """SUPPORTED_TONES must not be empty."""
        assert len(SUPPORTED_TONES) > 0

    def test_styles_are_strings(self) -> None:
        """All style values must be strings."""
        for style in SUPPORTED_STYLES:
            assert isinstance(style, str)

    def test_audiences_are_strings(self) -> None:
        """All audience values must be strings."""
        for aud in SUPPORTED_AUDIENCES:
            assert isinstance(aud, str)

    def test_tones_are_strings(self) -> None:
        """All tone values must be strings."""
        for tone in SUPPORTED_TONES:
            assert isinstance(tone, str)
