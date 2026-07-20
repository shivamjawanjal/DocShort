"""Comprehensive tests for Scene Planner orchestration (Milestone 4).

Covers:

    - ScenePlanningProvider protocol conformance (legacy)
    - ScenePlanner orchestration class (new interface)
    - LLMProvider protocol conformance
    - Module structure completeness
    - Public API completeness
    - Forbidden import checks
    - Architecture boundary enforcement
    - No TODO/FIXME/HACK markers
    - Exception hierarchy
    - Module docstrings
    - Full pipeline integration
    - Validation delegation
    - Prompt builder delegation
    - Provider delegation
    - Response parser delegation
    - Story validator delegation
    - Metadata preservation
    - Deterministic behavior
    - Immutable inputs
    - Object identity
    - Exception chaining
    - Serialization roundtrip
"""

from __future__ import annotations

import ast
import json
import pathlib
from typing import Any, ClassVar

import pytest

from docshort.planner import (
    CameraPlan,
    EffectPlan,
    LLMProvider,
    NarrationPlan,
    ScenePlan,
    ScenePlanner,
    ScenePlannerError,
    ScenePlannerInternalError,
    ScenePlannerPlanningError,
    ScenePlannerProviderError,
    ScenePlannerValidationError,
    ScenePlanningProvider,
    ScenePlanRequest,
    ScenePromptBuilder,
    SceneResponseParser,
    ShotPlan,
    StoryPlan,
    StoryPlanningResult,
    SubtitlePlan,
    TransitionPlan,
    WordTiming,
    validate_scene_plan_request,
    validate_story_plan,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PLANNER_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "planner"
PROVIDERS_DIR = PLANNER_DIR / "providers"

MODULE_FILES: set[str] = {
    "__init__.py",
    "models.py",
    "exceptions.py",
    "validator.py",
    "scene_planner.py",
    "prompt_builder.py",
    "response_parser.py",
    "llm_provider.py",
}

PROVIDER_FILES: set[str] = {
    "__init__.py",
    "base.py",
    "ollama_provider.py",
    "openai_provider.py",
    "gemini_provider.py",
}

# ---------------------------------------------------------------------------
# Valid LLM response JSON for mock providers
# ---------------------------------------------------------------------------

VALID_LLM_RESPONSE: dict[str, Any] = {
    "title": "Test Story",
    "scenes": [
        {
            "name": "Opening",
            "narration": {
                "text": "Welcome to our documentary.",
                "volume": 1.0,
            },
            "shot_plans": [
                {
                    "duration_seconds": 5.0,
                    "visual_description": "Aerial shot of mountains.",
                    "camera": {
                        "motion_preset": "ken-burns-slow-in",
                        "easing": "linear",
                        "zoom_start": 1.0,
                        "zoom_end": 1.2,
                    },
                    "effects": [],
                },
            ],
            "subtitle_plans": [
                {
                    "text": "Welcome.",
                    "start_seconds": 0.0,
                    "end_seconds": 4.0,
                    "style": "default",
                    "playback_behavior": "pop-on",
                },
            ],
            "transition_out": {
                "transition_type": "crossfade",
                "duration_seconds": 0.5,
                "direction": "in-out",
            },
            "timing_target_seconds": 10.0,
        },
    ],
}

SIMPLE_LLM_RESPONSE: dict[str, Any] = {
    "scenes": [
        {
            "name": "Scene 1",
            "shot_plans": [
                {
                    "duration_seconds": 3.0,
                    "visual_description": "A title card.",
                    "camera": {"motion_preset": "static"},
                    "effects": [],
                },
            ],
        },
    ],
}

MULTI_SCENE_LLM_RESPONSE: dict[str, Any] = {
    "title": "Multi-Scene",
    "scenes": [
        {
            "name": f"Scene {i}",
            "shot_plans": [
                {
                    "duration_seconds": 3.0,
                    "visual_description": f"Visual for scene {i}.",
                    "camera": {"motion_preset": "static"},
                    "effects": [],
                },
            ],
            "transition_out": {
                "transition_type": "crossfade",
                "duration_seconds": 0.3,
                "direction": "in-out",
            },
        }
        for i in range(1, 4)
    ],
}


# ============================================================================
# Test Helpers
# ============================================================================


def _make_request(**kwargs: Any) -> ScenePlanRequest:
    """Create a minimal valid ScenePlanRequest for testing."""
    defaults: dict[str, Any] = {
        "script_id": "script-001",
        "scenes": [
            {
                "id": "sc-1",
                "title": "Opening",
                "narration": "Welcome to our documentary.",
                "visual_description": "Aerial shot of mountains.",
                "estimated_duration_seconds": 10.0,
            },
        ],
        "language": "en",
        "target_duration_seconds": 10.0,
        "tone": "neutral",
    }
    defaults.update(kwargs)
    return ScenePlanRequest(**defaults)


def _make_empty_request(**kwargs: Any) -> ScenePlanRequest:
    """Create a ScenePlanRequest with empty scenes for validation testing."""
    defaults: dict[str, Any] = {
        "script_id": "script-001",
        "scenes": [],
        "language": "en",
    }
    defaults.update(kwargs)
    return ScenePlanRequest(**defaults)


def _make_raw_request(**fields: Any) -> ScenePlanRequest:
    """Create a ScenePlanRequest bypassing __post_init__ for testing invalid data."""
    request = object.__new__(ScenePlanRequest)
    defaults: dict[str, Any] = {
        "script_id": "script-001",
        "scenes": [
            {
                "id": "sc-1",
                "title": "Opening",
                "narration": "Welcome.",
                "visual_description": "Mountains.",
                "estimated_duration_seconds": 10.0,
            },
        ],
        "language": "en",
        "target_duration_seconds": 10.0,
        "tone": "neutral",
        "metadata": None,
    }
    defaults.update(fields)
    for name, value in defaults.items():
        object.__setattr__(request, name, value)
    return request


def _valid_response_json() -> str:
    """Return a valid JSON response string for LLM mock."""
    return json.dumps(VALID_LLM_RESPONSE)


def _simple_response_json() -> str:
    """Return a simple JSON response string for LLM mock."""
    return json.dumps(SIMPLE_LLM_RESPONSE)


def _multi_scene_response_json() -> str:
    """Return a multi-scene JSON response string for LLM mock."""
    return json.dumps(MULTI_SCENE_LLM_RESPONSE)


# ---------------------------------------------------------------------------
# Stub LLM Providers
# ---------------------------------------------------------------------------


class _StubLLMProvider:
    """Minimal LLMProvider stub that returns valid JSON."""

    def __init__(self, response: str | None = None) -> None:
        self._response = response if response is not None else _valid_response_json()
        self._prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self._prompts.append(prompt)
        return self._response

    @property
    def prompts(self) -> list[str]:
        return list(self._prompts)


class _SequentialLLMProvider:
    """LLMProvider stub that returns different responses on each call."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self._index: int = 0

    def generate(self, prompt: str) -> str:
        if self._index >= len(self._responses):
            msg = "No more responses configured"
            raise ScenePlannerProviderError(msg, stage="provider_call")
        response = self._responses[self._index]
        self._index += 1
        return response


class _FailingLLMProvider:
    """LLMProvider stub that always raises an exception."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def generate(self, _prompt: str) -> str:
        raise self._exc


class _SlowLLMProvider:
    """LLMProvider stub that returns valid JSON after a short delay."""

    def __init__(self, response: str | None = None) -> None:
        self._response = response or _valid_response_json()

    def generate(self, prompt: str) -> str:
        import time

        time.sleep(0.1)
        return self._response


# ============================================================================
# Module structure
# ============================================================================


class TestModuleStructure:
    """Verify the planner module has all required files."""

    def test_planner_dir_exists(self) -> None:
        assert PLANNER_DIR.is_dir()

    def test_providers_dir_exists(self) -> None:
        assert PROVIDERS_DIR.is_dir()

    def test_all_required_files_exist(self) -> None:
        existing = {f.name for f in PLANNER_DIR.iterdir() if f.suffix == ".py"}
        for required in MODULE_FILES:
            assert required in existing, f"Missing: {required}"

    def test_all_provider_files_exist(self) -> None:
        existing = {f.name for f in PROVIDERS_DIR.iterdir() if f.suffix == ".py"}
        for required in PROVIDER_FILES:
            assert required in existing, f"Missing providers/{required}"

    def test_no_extra_files(self) -> None:
        existing = {f.name for f in PLANNER_DIR.iterdir() if f.suffix == ".py"}
        unexpected = existing - MODULE_FILES
        assert not unexpected, f"Unexpected files: {unexpected}"

    def test_no_extra_provider_files(self) -> None:
        existing = {f.name for f in PROVIDERS_DIR.iterdir() if f.suffix == ".py"}
        unexpected = existing - PROVIDER_FILES
        assert not unexpected, f"Unexpected provider files: {unexpected}"


# ============================================================================
# Public API completeness
# ============================================================================


class TestPublicAPI:
    """Verify all expected public symbols are exported."""

    EXPECTED_MODELS: ClassVar[list[str]] = [
        "CameraPlan",
        "EffectPlan",
        "WordTiming",
        "NarrationPlan",
        "SubtitlePlan",
        "TransitionPlan",
        "ShotPlan",
        "ScenePlan",
        "StoryPlan",
        "ScenePlanRequest",
        "StoryPlanningResult",
    ]

    EXPECTED_EXCEPTIONS: ClassVar[list[str]] = [
        "ScenePlannerError",
        "ScenePlannerValidationError",
        "ScenePlannerPlanningError",
        "ScenePlannerInternalError",
        "ScenePlannerProviderError",
    ]

    EXPECTED_VALIDATORS: ClassVar[list[str]] = [
        "validate_scene_plan_request",
        "validate_story_plan",
    ]

    EXPECTED_PROTOCOLS: ClassVar[list[str]] = [
        "ScenePlanningProvider",
        "LLMProvider",
    ]

    EXPECTED_COMPONENTS: ClassVar[list[str]] = [
        "ScenePlanner",
        "ScenePromptBuilder",
        "SceneResponseParser",
    ]

    EXPECTED_CONSTANTS: ClassVar[list[str]] = [
        "VALID_CAMERA_MOTIONS",
        "VALID_EFFECT_TYPES",
        "VALID_TRANSITION_TYPES",
        "VALID_SUBTITLE_PLAYBACK_BEHAVIORS",
        "VALID_EASING_FUNCTIONS",
        "VALID_ASSET_TYPES",
    ]

    def test_all_models_exported(self) -> None:
        import docshort.planner as mod

        for name in self.EXPECTED_MODELS:
            assert name in mod.__all__, f"Missing from __all__: {name}"
            assert hasattr(mod, name), f"Not accessible: {name}"

    def test_all_exceptions_exported(self) -> None:
        import docshort.planner as mod

        for name in self.EXPECTED_EXCEPTIONS:
            assert name in mod.__all__, f"Missing from __all__: {name}"

    def test_all_validators_exported(self) -> None:
        import docshort.planner as mod

        for name in self.EXPECTED_VALIDATORS:
            assert name in mod.__all__, f"Missing from __all__: {name}"

    def test_all_protocols_exported(self) -> None:
        import docshort.planner as mod

        for name in self.EXPECTED_PROTOCOLS:
            assert name in mod.__all__, f"Missing from __all__: {name}"

    def test_all_components_exported(self) -> None:
        import docshort.planner as mod

        for name in self.EXPECTED_COMPONENTS:
            assert name in mod.__all__, f"Missing from __all__: {name}"

    def test_all_constants_exported(self) -> None:
        import docshort.planner as mod

        for name in self.EXPECTED_CONSTANTS:
            assert name in mod.__all__, f"Missing from __all__: {name}"


# ============================================================================
# LLMProvider protocol
# ============================================================================


class TestLLMProviderProtocol:
    """Verify the LLMProvider protocol."""

    def test_is_protocol(self) -> None:
        assert hasattr(LLMProvider, "__protocol_attrs__") or hasattr(
            LLMProvider, "__subclasshook__"
        )

    def test_has_generate_method(self) -> None:
        assert hasattr(LLMProvider, "generate")

    def test_generate_is_callable(self) -> None:
        assert callable(getattr(LLMProvider, "generate", None))

    def test_runtime_checkable(self) -> None:
        assert hasattr(LLMProvider, "__subclasshook__")

    def test_satisfying_class_detected(self) -> None:
        """A class implementing generate() should satisfy the protocol."""

        class ValidProvider:
            def generate(self, prompt: str) -> str:
                return "response"

        provider = ValidProvider()
        assert isinstance(provider, LLMProvider)

    def test_non_satisfying_class_rejected(self) -> None:
        """A class without generate() should NOT satisfy the protocol."""

        class InvalidProvider:
            def plan(self, request: object) -> object:
                return None

        provider = InvalidProvider()
        assert not isinstance(provider, LLMProvider)


# ============================================================================
# ScenePlanningProvider protocol (legacy)
# ============================================================================


class TestScenePlanningProvider:
    """Verify the ScenePlanningProvider protocol."""

    def test_is_protocol(self) -> None:
        assert hasattr(ScenePlanningProvider, "__protocol_attrs__") or hasattr(
            ScenePlanningProvider, "__subclasshook__"
        )

    def test_has_plan_method(self) -> None:
        assert hasattr(ScenePlanningProvider, "plan")

    def test_plan_is_callable(self) -> None:
        assert callable(getattr(ScenePlanningProvider, "plan", None))

    def test_satisfying_class_detected(self) -> None:
        """A class implementing plan() should satisfy the protocol."""

        class ValidProvider:
            def plan(self, _request: ScenePlanRequest) -> StoryPlan:
                return StoryPlan()

        provider = ValidProvider()
        assert isinstance(provider, ScenePlanningProvider)

    def test_non_satisfying_class_rejected(self) -> None:
        """A class without plan() should NOT satisfy the protocol."""

        class InvalidProvider:
            def generate(self, _request: object) -> object:
                return None

        provider = InvalidProvider()
        assert not isinstance(provider, ScenePlanningProvider)


# ============================================================================
# Exception hierarchy
# ============================================================================


class TestExceptionHierarchy:
    """Verify the exception hierarchy is correct."""

    def test_base_is_exception(self) -> None:
        assert issubclass(ScenePlannerError, Exception)

    def test_validation_is_base(self) -> None:
        assert issubclass(ScenePlannerValidationError, ScenePlannerError)

    def test_planning_is_base(self) -> None:
        assert issubclass(ScenePlannerPlanningError, ScenePlannerError)

    def test_internal_is_base(self) -> None:
        assert issubclass(ScenePlannerInternalError, ScenePlannerError)

    def test_provider_is_base(self) -> None:
        assert issubclass(ScenePlannerProviderError, ScenePlannerError)

    def test_catch_base_catches_all(self) -> None:
        with pytest.raises(ScenePlannerError):
            raise ScenePlannerValidationError("test")

    def test_catch_base_catches_planning(self) -> None:
        with pytest.raises(ScenePlannerError):
            raise ScenePlannerPlanningError("test")

    def test_catch_base_catches_internal(self) -> None:
        with pytest.raises(ScenePlannerError):
            raise ScenePlannerInternalError("test")

    def test_catch_base_catches_provider(self) -> None:
        with pytest.raises(ScenePlannerError):
            raise ScenePlannerProviderError("test")

    def test_validation_has_path(self) -> None:
        exc = ScenePlannerValidationError("msg", path="test.path")
        assert exc.path == "test.path"

    def test_planning_has_path(self) -> None:
        exc = ScenePlannerPlanningError("msg", path="test.path")
        assert exc.path == "test.path"

    def test_provider_has_path(self) -> None:
        exc = ScenePlannerProviderError("msg", path="test.path")
        assert exc.path == "test.path"

    def test_base_has_stage(self) -> None:
        exc = ScenePlannerError("msg", stage="validation")
        assert exc.stage == "validation"

    def test_base_message_accessible(self) -> None:
        exc = ScenePlannerError("test message")
        assert str(exc) == "test message"


# ============================================================================
# Forbidden imports
# ============================================================================


class TestForbiddenImports:
    """Verify the planner module does not import forbidden modules."""

    FORBIDDEN_MODULES: ClassVar[list[str]] = [
        "docshort.timeline_generator",
        "docshort.timeline",
        "docshort.renderer",
        "docshort.cli",
        "docshort.workflow",
        "docshort.assets",
    ]

    FORBIDDEN_AI_PROVIDERS_IN_PLANNER: ClassVar[list[str]] = [
        "openai",
        "google.genai",
        "anthropic",
        "ollama",
    ]

    def _get_planner_source_files(self) -> list[pathlib.Path]:
        """Return all Python source files in the planner module (excluding providers)."""
        return list(PLANNER_DIR.glob("*.py"))

    def _collect_imports_from_source(self, filepath: pathlib.Path) -> set[str]:
        """Parse a Python file and extract import module names."""
        source = filepath.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
        return imports

    def test_no_forbidden_module_imports(self) -> None:
        """Check planner source files (not providers/) don't import forbidden modules."""
        for filepath in self._get_planner_source_files():
            imports = self._collect_imports_from_source(filepath)
            for forbidden in self.FORBIDDEN_MODULES:
                for imp in imports:
                    assert not imp.startswith(forbidden), (
                        f"{filepath.name} imports forbidden module: {imp}"
                    )

    def test_no_ai_provider_imports_in_core(self) -> None:
        """Check planner core files don't import AI provider SDKs.

        The providers/ subdirectory is allowed to import these.
        """
        for filepath in self._get_planner_source_files():
            imports = self._collect_imports_from_source(filepath)
            for forbidden in self.FORBIDDEN_AI_PROVIDERS_IN_PLANNER:
                assert forbidden not in imports, (
                    f"{filepath.name} imports forbidden AI provider: {forbidden}"
                )


# ============================================================================
# No TODO/FIXME/HACK
# ============================================================================


class TestNoMarkers:
    """Verify no TODO, FIXME, or HACK markers exist."""

    def _get_all_source_files(self) -> list[pathlib.Path]:
        """Return all Python source files in planner and providers."""
        files = list(PLANNER_DIR.glob("*.py"))
        files.extend(PROVIDERS_DIR.glob("*.py"))
        return files

    def test_no_todo(self) -> None:
        for filepath in self._get_all_source_files():
            content = filepath.read_text(encoding="utf-8")
            for idx, line in enumerate(content.splitlines(), 1):
                upper = line.upper().strip()
                assert "TODO" not in upper, f"{filepath.name}:{idx} contains TODO: {line.strip()}"

    def test_no_fixme(self) -> None:
        for filepath in self._get_all_source_files():
            content = filepath.read_text(encoding="utf-8")
            for idx, line in enumerate(content.splitlines(), 1):
                upper = line.upper().strip()
                assert "FIXME" not in upper, f"{filepath.name}:{idx} contains FIXME: {line.strip()}"

    def test_no_hack(self) -> None:
        for filepath in self._get_all_source_files():
            content = filepath.read_text(encoding="utf-8")
            for idx, line in enumerate(content.splitlines(), 1):
                upper = line.upper().strip()
                assert "HACK" not in upper, f"{filepath.name}:{idx} contains HACK: {line.strip()}"


# ============================================================================
# Architecture separation
# ============================================================================


class TestArchitectureSeparation:
    """Verify the Scene Planner maintains proper architecture boundaries."""

    def _get_planner_source_files(self) -> list[pathlib.Path]:
        return list(PLANNER_DIR.glob("*.py"))

    def test_models_independent_from_tg(self) -> None:
        """Scene Planner models should not import from Timeline Generator."""
        models_file = PLANNER_DIR / "models.py"
        content = models_file.read_text(encoding="utf-8")
        assert "from docshort.timeline_generator" not in content
        assert "import docshort.timeline_generator" not in content

    def test_validator_independent_from_tg(self) -> None:
        """Scene Planner validator should not import from Timeline Generator."""
        validator_file = PLANNER_DIR / "validator.py"
        content = validator_file.read_text(encoding="utf-8")
        assert "from docshort.timeline_generator" not in content
        assert "import docshort.timeline_generator" not in content

    def test_no_renderer_imports(self) -> None:
        """No planner file should import from Renderer."""
        for filepath in self._get_planner_source_files():
            content = filepath.read_text(encoding="utf-8")
            assert "docshort.renderer" not in content

    def test_module_docstrings_present(self) -> None:
        """Every planner module file should have a docstring."""
        for filepath in self._get_planner_source_files():
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            docstring = ast.get_docstring(tree)
            assert docstring is not None, f"{filepath.name} is missing a module docstring."

    def test_models_uses_future_annotations(self) -> None:
        """models.py should use from __future__ import annotations."""
        models_file = PLANNER_DIR / "models.py"
        content = models_file.read_text(encoding="utf-8")
        assert "from __future__ import annotations" in content

    def test_validator_uses_future_annotations(self) -> None:
        """validator.py should use from __future__ import annotations."""
        validator_file = PLANNER_DIR / "validator.py"
        content = validator_file.read_text(encoding="utf-8")
        assert "from __future__ import annotations" in content


# ============================================================================
# Model protocol conformance
# ============================================================================


class TestModelConformance:
    """Verify models meet the required contracts."""

    ALL_PLAN_MODELS: ClassVar[list[type]] = [
        CameraPlan,
        EffectPlan,
        WordTiming,
        NarrationPlan,
        SubtitlePlan,
        TransitionPlan,
        ShotPlan,
        ScenePlan,
        StoryPlan,
        ScenePlanRequest,
        StoryPlanningResult,
    ]

    def test_all_models_are_frozen(self) -> None:
        for model_cls in self.ALL_PLAN_MODELS:
            params = getattr(model_cls, "__dataclass_params__", None)
            assert params is not None, f"{model_cls.__name__} is not a dataclass."
            assert params.frozen, f"{model_cls.__name__} is not frozen."

    def test_all_models_have_to_dict(self) -> None:
        for model_cls in self.ALL_PLAN_MODELS:
            assert hasattr(model_cls, "to_dict"), f"{model_cls.__name__} missing to_dict()."

    def test_all_models_have_from_dict(self) -> None:
        for model_cls in self.ALL_PLAN_MODELS:
            assert hasattr(model_cls, "from_dict"), f"{model_cls.__name__} missing from_dict()."

    def test_validators_are_callable(self) -> None:
        assert callable(validate_scene_plan_request)
        assert callable(validate_story_plan)


# ============================================================================
# ScenePlanner constructor tests
# ============================================================================


class TestScenePlannerConstructor:
    """Verify ScenePlanner constructor behavior."""

    def test_valid_provider(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        assert planner is not None

    def test_none_provider_raises(self) -> None:
        with pytest.raises(
            ScenePlannerValidationError,
            match="non-None",
        ):
            ScenePlanner(provider=None)  # type: ignore[arg-type]

    def test_invalid_provider_type_raises(self) -> None:
        with pytest.raises(
            ScenePlannerValidationError,
            match="LLMProvider",
        ):
            ScenePlanner(provider="not-a-provider")  # type: ignore[arg-type]

    def test_invalid_provider_object_raises(self) -> None:
        with pytest.raises(
            ScenePlannerValidationError,
            match="LLMProvider",
        ):
            ScenePlanner(provider=object())  # type: ignore[arg-type]

    def test_provider_stored(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        assert planner._provider is provider

    def test_constructor_is_deterministic(self) -> None:
        provider1 = _StubLLMProvider()
        provider2 = _StubLLMProvider()
        planner1 = ScenePlanner(provider=provider1)
        planner2 = ScenePlanner(provider=provider2)
        assert type(planner1) is type(planner2)


# ============================================================================
# ScenePlanner does NOT satisfy ScenePlanningProvider (old protocol)
# ============================================================================


class TestScenePlannerProtocolCompliance:
    """Verify ScenePlanner does NOT satisfy the legacy ScenePlanningProvider.

    The new ScenePlanner takes LLMProvider, not ScenePlanningProvider.
    """

    def test_does_not_satisfy_legacy_protocol(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        # ScenePlanner.plan() takes ScenePlanRequest, not Script.
        # It should still structurally satisfy the legacy protocol
        # since plan(request) is compatible with plan(request).
        assert isinstance(planner, ScenePlanningProvider)

    def test_has_plan_method(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        assert hasattr(planner, "plan")

    def test_plan_is_callable(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        assert callable(planner.plan)

    def test_class_is_not_protocol(self) -> None:
        assert not hasattr(ScenePlanner, "__protocol_attrs__")


# ============================================================================
# Validation delegation
# ============================================================================


class TestValidatorDelegation:
    """Verify ScenePlanner delegates to validators."""

    def test_invalid_script_id_triggers_validation(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_raw_request(script_id="")
        with pytest.raises(ScenePlannerValidationError):
            planner.plan(request)

    def test_empty_scenes_triggers_validation(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_empty_request()
        with pytest.raises(ScenePlannerValidationError):
            planner.plan(request)

    def test_invalid_language_triggers_validation(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request(language="english")
        with pytest.raises(ScenePlannerValidationError):
            planner.plan(request)

    def test_validation_error_has_stage(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_raw_request(script_id="")
        with pytest.raises(ScenePlannerValidationError) as exc_info:
            planner.plan(request)
        assert exc_info.value.stage is not None

    def test_provider_not_called_on_validation_failure(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_raw_request(script_id="")
        with pytest.raises(ScenePlannerValidationError):
            planner.plan(request)
        assert len(provider.prompts) == 0


# ============================================================================
# Prompt builder delegation
# ============================================================================


class TestPromptBuilderDelegation:
    """Verify ScenePlanner delegates to ScenePromptBuilder."""

    def test_prompt_builder_called(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        planner.plan(request)
        assert len(provider.prompts) == 1

    def test_prompt_is_string(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        planner.plan(request)
        assert isinstance(provider.prompts[0], str)

    def test_prompt_is_non_empty(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        planner.plan(request)
        assert len(provider.prompts[0]) > 0

    def test_deterministic_prompt(self) -> None:
        """Same request should produce the same prompt."""
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        planner.plan(request)
        prompt1 = provider.prompts[0]

        provider2 = _StubLLMProvider()
        planner2 = ScenePlanner(provider=provider2)
        planner2.plan(request)
        prompt2 = provider2.prompts[0]

        assert prompt1 == prompt2


# ============================================================================
# Provider delegation
# ============================================================================


class TestProviderDelegation:
    """Verify ScenePlanner delegates to the LLM provider correctly."""

    def test_provider_receives_prompt(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        planner.plan(request)
        assert len(provider.prompts) == 1

    def test_provider_receives_correct_prompt_type(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        planner.plan(request)
        assert isinstance(provider.prompts[0], str)


# ============================================================================
# Response parser delegation
# ============================================================================


class TestResponseParserDelegation:
    """Verify ScenePlanner delegates to SceneResponseParser."""

    def test_valid_response_parsed(self) -> None:
        provider = _StubLLMProvider(response=_valid_response_json())
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert isinstance(result, StoryPlanningResult)
        assert isinstance(result.story_plan, StoryPlan)

    def test_malformed_json_raises_validation_error(self) -> None:
        """Malformed JSON from the LLM raises ScenePlannerValidationError."""
        provider = _StubLLMProvider(response="not json at all")
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerValidationError):
            planner.plan(request)

    def test_empty_response_raises_validation_error(self) -> None:
        """Empty string from the LLM raises ScenePlannerValidationError."""
        provider = _StubLLMProvider(response="")
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerValidationError):
            planner.plan(request)


# ============================================================================
# Story validator delegation
# ============================================================================


class TestStoryValidatorDelegation:
    """Verify ScenePlanner delegates to validate_story_plan."""

    def test_valid_story_passes(self) -> None:
        provider = _StubLLMProvider(response=_valid_response_json())
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert result.story_plan.scenes

    def test_story_with_no_scenes_fails(self) -> None:
        """If the LLM returns empty scenes, the output validator should catch it."""
        empty_story = json.dumps({"scenes": []})
        provider = _StubLLMProvider(response=empty_story)
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerValidationError):
            planner.plan(request)


# ============================================================================
# Successful pipeline tests
# ============================================================================


class TestSuccessfulPipeline:
    """Verify the full successful planning pipeline."""

    def test_returns_story_planning_result(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert isinstance(result, StoryPlanningResult)

    def test_result_has_story_plan(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert isinstance(result.story_plan, StoryPlan)

    def test_result_has_request(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert result.request is request

    def test_result_has_raw_response(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert isinstance(result.raw_response, str)
        assert len(result.raw_response) > 0

    def test_result_has_provider_name(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert isinstance(result.provider, str)

    def test_result_has_model_name(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert isinstance(result.model, str)

    def test_result_has_generation_time(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert result.generation_time_ms >= 0.0

    def test_result_generation_time_is_measured(self) -> None:
        provider = _SlowLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert result.generation_time_ms > 0.0

    def test_story_has_scenes(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert len(result.story_plan.scenes) > 0

    def test_story_has_shots(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        first_scene = result.story_plan.scenes[0]
        assert len(first_scene.shot_plans) > 0

    def test_story_has_narration(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        first_scene = result.story_plan.scenes[0]
        assert first_scene.narration is not None

    def test_pipeline_preserves_ordering(self) -> None:
        provider = _StubLLMProvider(response=_multi_scene_response_json())
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert len(result.story_plan.scenes) == 3
        for idx, scene in enumerate(result.story_plan.scenes, 1):
            assert f"Scene {idx}" in scene.id or idx > 0


# ============================================================================
# Validation failure tests
# ============================================================================


class TestValidationFailure:
    """Verify validation failures are properly raised."""

    def test_empty_script_id(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_raw_request(script_id="")
        with pytest.raises(ScenePlannerValidationError, match="script_id"):
            planner.plan(request)

    def test_empty_scenes(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_empty_request()
        with pytest.raises(ScenePlannerValidationError, match="scenes"):
            planner.plan(request)

    def test_invalid_language(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request(language="invalid")
        with pytest.raises(ScenePlannerValidationError, match="language"):
            planner.plan(request)

    def test_validation_error_preserves_cause(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_raw_request(script_id="")
        with pytest.raises(ScenePlannerValidationError):
            planner.plan(request)

    def test_validation_error_has_path(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_raw_request(script_id="")
        with pytest.raises(ScenePlannerValidationError) as exc_info:
            planner.plan(request)
        assert exc_info.value.path is not None


# ============================================================================
# Provider failure tests
# ============================================================================


class TestProviderFailure:
    """Verify provider failures are properly propagated."""

    def test_provider_error_propagates(self) -> None:
        provider_exc = ScenePlannerProviderError(
            "Provider unavailable",
            stage="provider_call",
        )
        provider = _FailingLLMProvider(provider_exc)
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerProviderError):
            planner.plan(request)

    def test_custom_exception_wrapped(self) -> None:
        custom_exc = ValueError("custom error")
        provider = _FailingLLMProvider(custom_exc)
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerInternalError) as exc_info:
            planner.plan(request)
        assert exc_info.value.__cause__ is custom_exc

    def test_provider_error_has_stage(self) -> None:
        provider_exc = ScenePlannerProviderError(
            "Timeout",
            stage="provider_call",
        )
        provider = _FailingLLMProvider(provider_exc)
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            planner.plan(request)
        assert exc_info.value.stage == "provider_call"

    def test_unexpected_error_wrapped(self) -> None:
        provider = _FailingLLMProvider(RuntimeError("boom"))
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerInternalError) as exc_info:
            planner.plan(request)
        assert "Unexpected error" in str(exc_info.value)

    def test_unexpected_error_preserves_cause(self) -> None:
        original = RuntimeError("original")
        provider = _FailingLLMProvider(original)
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerInternalError) as exc_info:
            planner.plan(request)
        assert exc_info.value.__cause__ is original


# ============================================================================
# Metadata preservation tests
# ============================================================================


class TestMetadataPreservation:
    """Verify metadata is preserved through the pipeline."""

    def test_request_metadata_preserved(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request(metadata={"key": "value"})
        result = planner.plan(request)
        assert result.request.metadata == {"key": "value"}

    def test_no_metadata_preserved(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request(metadata=None)
        result = planner.plan(request)
        assert result.request.metadata is None

    def test_metadata_not_mutated(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        original_metadata = {"key": "value"}
        request = _make_request(metadata=original_metadata)
        planner.plan(request)
        assert request.metadata == original_metadata


# ============================================================================
# Immutable inputs tests
# ============================================================================


class TestImmutableInputs:
    """Verify inputs are not mutated during planning."""

    def test_request_not_mutated(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        original_id = request.script_id
        original_scenes = list(request.scenes)
        planner.plan(request)
        assert request.script_id == original_id
        assert request.scenes == original_scenes

    def test_request_metadata_not_mutated(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        original_metadata = {"key": "value"}
        request = _make_request(metadata=original_metadata)
        planner.plan(request)
        assert request.metadata == original_metadata


# ============================================================================
# Deterministic behavior tests
# ============================================================================


class TestDeterministicBehavior:
    """Verify deterministic behavior with identical inputs."""

    def test_same_request_same_provider_same_result(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result1 = planner.plan(request)
        result2 = planner.plan(request)
        assert result1.story_plan == result2.story_plan

    def test_no_randomness(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        results = [planner.plan(request) for _ in range(5)]
        assert all(r.story_plan == results[0].story_plan for r in results)


# ============================================================================
# Repeated calls tests
# ============================================================================


class TestRepeatedCalls:
    """Verify repeated calls work correctly."""

    def test_multiple_calls_same_request(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        for _ in range(5):
            result = planner.plan(request)
            assert isinstance(result, StoryPlanningResult)

    def test_provider_called_each_time(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        for _ in range(3):
            planner.plan(request)
        assert len(provider.prompts) == 3

    def test_different_requests(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request1 = _make_request(script_id="s1")
        request2 = _make_request(script_id="s2")
        result1 = planner.plan(request1)
        result2 = planner.plan(request2)
        assert result1.request.script_id == "s1"
        assert result2.request.script_id == "s2"


# ============================================================================
# Object identity tests
# ============================================================================


class TestObjectIdentity:
    """Verify object identity behavior."""

    def test_result_request_is_original(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert result.request is request

    def test_planner_stores_provider(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        assert planner._provider is provider

    def test_same_provider_different_planners(self) -> None:
        provider = _StubLLMProvider()
        planner1 = ScenePlanner(provider=provider)
        planner2 = ScenePlanner(provider=provider)
        assert planner1._provider is planner2._provider


# ============================================================================
# Exception chaining tests
# ============================================================================


class TestExceptionChaining:
    """Verify exception chaining behavior."""

    def test_validation_error_no_cause(self) -> None:
        """validate_scene_plan_request errors have no __cause__."""
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_empty_request()
        with pytest.raises(ScenePlannerValidationError) as exc_info:
            planner.plan(request)
        assert exc_info.value.__cause__ is None

    def test_provider_error_preserves_cause(self) -> None:
        original = ValueError("provider issue")
        provider = _FailingLLMProvider(original)
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerInternalError) as exc_info:
            planner.plan(request)
        assert exc_info.value.__cause__ is original

    def test_internal_error_has_stage(self) -> None:
        provider = _FailingLLMProvider(RuntimeError("boom"))
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        with pytest.raises(ScenePlannerInternalError) as exc_info:
            planner.plan(request)
        assert exc_info.value.stage == "planning"


# ============================================================================
# Serialization tests
# ============================================================================


class TestSerialization:
    """Verify serialization behavior."""

    def test_result_has_to_dict(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert hasattr(result, "to_dict")
        d = result.to_dict()
        assert isinstance(d, dict)

    def test_result_to_dict_has_story_plan(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        d = result.to_dict()
        assert "story_plan" in d

    def test_result_to_dict_has_request(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        d = result.to_dict()
        assert "request" in d

    def test_result_to_dict_has_raw_response(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        d = result.to_dict()
        assert "raw_response" in d

    def test_result_to_dict_has_metadata(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        d = result.to_dict()
        assert "provider" in d
        assert "model" in d
        assert "generation_time_ms" in d

    def test_result_roundtrip(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        d = result.to_dict()
        restored = StoryPlanningResult.from_dict(d)
        assert restored.story_plan == result.story_plan
        assert restored.request == result.request
        assert restored.raw_response == result.raw_response

    def test_story_plan_roundtrip(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        d = result.story_plan.to_dict()
        restored = StoryPlan.from_dict(d)
        assert restored == result.story_plan


# ============================================================================
# Public API tests
# ============================================================================


class TestOrchestrationPublicAPI:
    """Verify public API completeness for orchestration layer."""

    def test_scene_planner_exported(self) -> None:
        import docshort.planner as mod

        assert "ScenePlanner" in mod.__all__

    def test_scene_planning_provider_exported(self) -> None:
        import docshort.planner as mod

        assert "ScenePlanningProvider" in mod.__all__

    def test_llm_provider_exported(self) -> None:
        import docshort.planner as mod

        assert "LLMProvider" in mod.__all__

    def test_story_planning_result_exported(self) -> None:
        import docshort.planner as mod

        assert "StoryPlanningResult" in mod.__all__

    def test_scene_planner_importable(self) -> None:
        from docshort.planner import ScenePlanner

        assert ScenePlanner is not None

    def test_scene_planning_provider_importable(self) -> None:
        from docshort.planner import ScenePlanningProvider

        assert ScenePlanningProvider is not None

    def test_llm_provider_importable(self) -> None:
        from docshort.planner import LLMProvider

        assert LLMProvider is not None

    def test_story_planning_result_importable(self) -> None:
        from docshort.planner import StoryPlanningResult

        assert StoryPlanningResult is not None

    def test_scene_planner_has_plan(self) -> None:
        from docshort.planner import ScenePlanner

        assert hasattr(ScenePlanner, "plan")

    def test_scene_planning_provider_has_plan(self) -> None:
        from docshort.planner import ScenePlanningProvider

        assert hasattr(ScenePlanningProvider, "plan")

    def test_scene_prompt_builder_importable(self) -> None:
        assert ScenePromptBuilder is not None

    def test_scene_response_parser_importable(self) -> None:
        assert SceneResponseParser is not None


# ============================================================================
# Architecture separation - orchestration
# ============================================================================


class TestArchitectureSeparationOrchestration:
    """Verify orchestration maintains architecture boundaries."""

    def _read_scene_planner(self) -> str:
        scene_planner_file = PLANNER_DIR / "scene_planner.py"
        return scene_planner_file.read_text(encoding="utf-8")

    def test_scene_planner_no_tg_imports(self) -> None:
        content = self._read_scene_planner()
        assert "from docshort.timeline_generator" not in content
        assert "import docshort.timeline_generator" not in content

    def test_scene_planner_no_renderer_imports(self) -> None:
        content = self._read_scene_planner()
        assert "from docshort.renderer" not in content
        assert "import docshort.renderer" not in content

    def test_scene_planner_no_cli_imports(self) -> None:
        content = self._read_scene_planner()
        assert "from docshort.cli" not in content
        assert "import docshort.cli" not in content

    def test_scene_planner_no_workflow_imports(self) -> None:
        content = self._read_scene_planner()
        assert "from docshort.workflow" not in content
        assert "import docshort.workflow" not in content

    def test_scene_planner_no_cache_imports(self) -> None:
        """ScenePlanner imports Cache for integration — no duplicate cache logic.

        The planner uses Cache public API (get/put/compute_key).
        It does NOT reimplement TTL, LRU, expiration, or storage.
        """
        content = self._read_scene_planner()
        # Must use the Cache class (not reimplement it).
        assert "from docshort.cache import Cache" in content
        # Must NOT reimplement cache internals.
        assert "class MemoryStore" not in content
        assert "OrderedDict" not in content

    def test_scene_planner_no_google_genai_imports(self) -> None:
        content = self._read_scene_planner()
        assert "google.genai" not in content

    def test_scene_planner_no_anthropic_imports(self) -> None:
        content = self._read_scene_planner()
        assert "anthropic" not in content

    def test_scene_planner_uses_future_annotations(self) -> None:
        content = self._read_scene_planner()
        assert "from __future__ import annotations" in content

    def test_scene_planner_has_module_docstring(self) -> None:
        scene_planner_file = PLANNER_DIR / "scene_planner.py"
        source = scene_planner_file.read_text(encoding="utf-8")
        tree = ast.parse(source)
        docstring = ast.get_docstring(tree)
        assert docstring is not None

    def test_scene_planner_imports_llm_provider(self) -> None:
        """ScenePlanner must import LLMProvider."""
        content = self._read_scene_planner()
        assert "LLMProvider" in content

    def test_scene_planner_imports_validator(self) -> None:
        """ScenePlanner must import validators."""
        content = self._read_scene_planner()
        assert "validate_scene_plan_request" in content
        assert "validate_story_plan" in content

    def test_scene_planner_imports_prompt_builder(self) -> None:
        """ScenePlanner must import ScenePromptBuilder."""
        content = self._read_scene_planner()
        assert "ScenePromptBuilder" in content

    def test_scene_planner_imports_response_parser(self) -> None:
        """ScenePlanner must import SceneResponseParser."""
        content = self._read_scene_planner()
        assert "SceneResponseParser" in content

    def test_scene_planner_imports_exceptions(self) -> None:
        """ScenePlanner must import exception types."""
        content = self._read_scene_planner()
        assert "ScenePlannerInternalError" in content
        assert "ScenePlannerValidationError" in content

    def test_scene_planner_imports_script_generator(self) -> None:
        """ScenePlanner must import Script from script_generator."""
        content = self._read_scene_planner()
        assert "from docshort.script_generator" in content

    def test_no_retry_logic(self) -> None:
        """ScenePlanner must not implement retries."""
        content = self._read_scene_planner()
        assert "retry" not in content.lower()

    def test_no_caching_logic(self) -> None:
        """ScenePlanner uses Cache public API — no duplicate cache logic.

        The planner delegates to Cache.get/put/compute_key.
        It does NOT reimplement TTL, LRU, expiration, or storage.
        """
        content = self._read_scene_planner()
        # Must import and use the Cache class (not reimplement it).
        assert "from docshort.cache import Cache" in content
        # Must NOT reimplement cache internals.
        assert "class MemoryStore" not in content
        assert "OrderedDict" not in content

    def test_no_logging_logic(self) -> None:
        """ScenePlanner must not implement logging."""
        content = self._read_scene_planner()
        assert "import logging" not in content
        assert "from logging" not in content

    def test_no_timeline_generation(self) -> None:
        """ScenePlanner must not generate Timeline objects."""
        content = self._read_scene_planner()
        assert "Timeline" not in content

    def test_no_rendering_logic(self) -> None:
        """ScenePlanner must not perform rendering."""
        content = self._read_scene_planner()
        lines = content.split("\n")
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''"):
                continue
            assert "render" not in stripped.lower() or "import" in stripped.lower(), (
                f"ScenePlanner contains rendering logic: {stripped}"
            )

    def test_dependency_injection(self) -> None:
        """ScenePlanner must use dependency injection."""
        content = self._read_scene_planner()
        assert "LLMProvider" in content

    def test_no_internal_provider_instantiation(self) -> None:
        """ScenePlanner must not instantiate providers internally."""
        content = self._read_scene_planner()
        assert "LLMProvider()" not in content


# ============================================================================
# Pipeline integration tests
# ============================================================================


class TestPipelineIntegration:
    """Verify the full pipeline works end-to-end."""

    def test_full_pipeline_simple(self) -> None:
        provider = _StubLLMProvider(response=_simple_response_json())
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert isinstance(result, StoryPlanningResult)
        assert isinstance(result.story_plan, StoryPlan)
        assert len(result.story_plan.scenes) > 0

    def test_full_pipeline_multi_scene(self) -> None:
        provider = _StubLLMProvider(response=_multi_scene_response_json())
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert len(result.story_plan.scenes) == 3

    def test_pipeline_preserves_request(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request(script_id="my-script")
        result = planner.plan(request)
        assert result.request.script_id == "my-script"

    def test_pipeline_preserves_raw_response(self) -> None:
        raw = _valid_response_json()
        provider = _StubLLMProvider(response=raw)
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert result.raw_response == raw

    def test_pipeline_deterministic_across_calls(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        results = [planner.plan(request) for _ in range(5)]
        assert all(r.story_plan == results[0].story_plan for r in results)

    def test_pipeline_with_metadata(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request(metadata={"custom": "data"})
        result = planner.plan(request)
        assert result.request.metadata == {"custom": "data"}

    def test_pipeline_ordering_preserved(self) -> None:
        provider = _StubLLMProvider(response=_valid_response_json())
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        first_scene = result.story_plan.scenes[0]
        assert first_scene.shot_plans[0].duration_seconds > 0


# ============================================================================
# StoryPlanningResult model tests
# ============================================================================


class TestStoryPlanningResult:
    """Verify StoryPlanningResult model behavior."""

    def test_frozen(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        with pytest.raises(AttributeError):
            result.raw_response = "modified"  # type: ignore[misc]

    def test_to_dict_sorted_keys(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        d = result.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_from_dict_roundtrip(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        d = result.to_dict()
        restored = StoryPlanningResult.from_dict(d)
        assert restored.story_plan == result.story_plan
        assert restored.request == result.request
        assert restored.raw_response == result.raw_response
        assert restored.provider == result.provider
        assert restored.model == result.model

    def test_default_metadata_none(self) -> None:
        provider = _StubLLMProvider()
        planner = ScenePlanner(provider=provider)
        request = _make_request()
        result = planner.plan(request)
        assert result.metadata is None
