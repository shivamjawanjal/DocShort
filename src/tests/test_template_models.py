"""Comprehensive tests for Template Manager models (TASK-016 Milestone 1).

Tests cover:

    - TemplateType enum
    - TemplateSource enum
    - TemplateStatus enum
    - TemplateVisibility enum
    - CompatibilityLevel enum
    - TemplateMetadata (construction, validation, serialization, round-trip)
    - Template (construction, validation, serialization, round-trip)
    - TemplateSummary (construction, validation, serialization, round-trip)
    - TemplateCollection (construction, validation, serialization, round-trip)
    - TemplateSearchQuery (construction)
    - TemplateSearchResult (construction)
    - TemplateValidationResult (construction)
    - TemplateValidationIssue (construction, validation)
    - TemplateState (construction, mutable fields)
    - Constants
    - Immutability verification
    - Deep-copy verification
    - Deterministic serialization
    - Architecture boundaries (forbidden imports)
    - Edge cases

Target: 60 tests.
"""

from __future__ import annotations

import ast
import pathlib
from typing import Any

import pytest

from docshort.templates import (
    BUILTIN_TEMPLATE_IDS,
    CompatibilityLevel,
    Template,
    TemplateCollection,
    TemplateMetadata,
    TemplateSearchQuery,
    TemplateSearchResult,
    TemplateSource,
    TemplateState,
    TemplateStatus,
    TemplateSummary,
    TemplateType,
    TemplateValidationIssue,
    TemplateValidationResult,
    TemplateVisibility,
)
from docshort.templates.models import (
    CONTENT_STRUCTURE_BY_TYPE,
    DEFAULT_TEMPLATE_DIRS,
    DEFAULT_USER_TEMPLATE_DIR,
    PRESETS_DIR_NAME,
    REQUIRED_METADATA_KEYS,
    TEMPLATE_FILE_EXTENSIONS,
    TEMPLATE_MAX_FILE_SIZE_BYTES,
    TEMPLATE_SCHEMA_VERSION,
    VALIDATION_RULE_PREFIX,
)

# ============================================================================
# Constants
# ============================================================================

TEMPLATES_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "templates"

FORBIDDEN_IMPORTS: tuple[str, ...] = (
    "docshort.script_generator",
    "docshort.ai_director",
    "docshort.renderer",
    "docshort.narration",
    "docshort.validate",
    "docshort.timeline_generator",
    "docshort.timeline_engine",
    "docshort.workflow",
    "docshort.planner",
    "docshort.cache",
    "docshort.project_manager",
    "docshort.cli",
    "docshort.plugins",
)


# ============================================================================
# Helpers
# ============================================================================


def _make_metadata(**overrides: Any) -> TemplateMetadata:
    """Create a valid TemplateMetadata with optional overrides."""
    defaults: dict[str, Any] = {
        "id": "test-template",
        "name": "Test Template",
        "version": "1.0.0",
        "template_type": TemplateType.PROJECT,
    }
    defaults.update(overrides)
    return TemplateMetadata(**defaults)


def _make_template(**overrides: Any) -> Template:
    """Create a valid Template with optional overrides."""
    meta_overrides: dict[str, Any] = {}
    content = overrides.pop("content", {"key": "value"})
    variables = overrides.pop("variables", None)
    examples = overrides.pop("examples", None)
    if "id" in overrides:
        meta_overrides["id"] = overrides.pop("id")
    if "name" in overrides:
        meta_overrides["name"] = overrides.pop("name")
    if "version" in overrides:
        meta_overrides["version"] = overrides.pop("version")
    if "template_type" in overrides:
        meta_overrides["template_type"] = overrides.pop("template_type")
    meta = _make_metadata(**meta_overrides)
    return Template(
        metadata=meta,
        content=content,
        variables=variables,
        examples=examples,
    )


# ============================================================================
# SECTION 1: Enums
# ============================================================================


class TestTemplateType:
    """TemplateType enum tests."""

    def test_has_seven_values(self) -> None:
        assert len(TemplateType) == 7

    def test_values_are_strings(self) -> None:
        for member in TemplateType:
            assert isinstance(member.value, str)

    def test_project_value(self) -> None:
        assert TemplateType.PROJECT.value == "project"

    def test_script_value(self) -> None:
        assert TemplateType.SCRIPT.value == "script"

    def test_scene_value(self) -> None:
        assert TemplateType.SCENE.value == "scene"

    def test_timeline_value(self) -> None:
        assert TemplateType.TIMELINE.value == "timeline"

    def test_narration_value(self) -> None:
        assert TemplateType.NARRATION.value == "narration"

    def test_renderer_value(self) -> None:
        assert TemplateType.RENDERER.value == "renderer"

    def test_export_value(self) -> None:
        assert TemplateType.EXPORT.value == "export"

    def test_string_subclass(self) -> None:
        assert issubclass(TemplateType, str)

    def test_construct_from_string(self) -> None:
        assert TemplateType("project") == TemplateType.PROJECT


class TestTemplateSource:
    """TemplateSource enum tests."""

    def test_has_five_values(self) -> None:
        assert len(TemplateSource) == 5

    def test_builtin_value(self) -> None:
        assert TemplateSource.BUILTIN.value == "builtin"

    def test_user_value(self) -> None:
        assert TemplateSource.USER.value == "user"

    def test_imported_value(self) -> None:
        assert TemplateSource.IMPORTED.value == "imported"

    def test_programmatic_value(self) -> None:
        assert TemplateSource.PROGRAMMATIC.value == "programmatic"

    def test_plugin_value(self) -> None:
        assert TemplateSource.PLUGIN.value == "plugin"


class TestTemplateStatus:
    """TemplateStatus enum tests."""

    def test_has_four_values(self) -> None:
        assert len(TemplateStatus) == 4

    def test_active_value(self) -> None:
        assert TemplateStatus.ACTIVE.value == "active"

    def test_deprecated_value(self) -> None:
        assert TemplateStatus.DEPRECATED.value == "deprecated"

    def test_draft_value(self) -> None:
        assert TemplateStatus.DRAFT.value == "draft"

    def test_archived_value(self) -> None:
        assert TemplateStatus.ARCHIVED.value == "archived"


class TestTemplateVisibility:
    """TemplateVisibility enum tests."""

    def test_has_three_values(self) -> None:
        assert len(TemplateVisibility) == 3

    def test_public_value(self) -> None:
        assert TemplateVisibility.PUBLIC.value == "public"

    def test_private_value(self) -> None:
        assert TemplateVisibility.PRIVATE.value == "private"

    def test_internal_value(self) -> None:
        assert TemplateVisibility.INTERNAL.value == "internal"


class TestCompatibilityLevel:
    """CompatibilityLevel enum tests."""

    def test_has_three_values(self) -> None:
        assert len(CompatibilityLevel) == 3

    def test_full_value(self) -> None:
        assert CompatibilityLevel.FULL.value == "full"

    def test_partial_value(self) -> None:
        assert CompatibilityLevel.PARTIAL.value == "partial"

    def test_breaking_value(self) -> None:
        assert CompatibilityLevel.BREAKING.value == "breaking"


# ============================================================================
# SECTION 2: Constants
# ============================================================================


class TestConstants:
    """Module-level constant tests."""

    def test_file_extensions(self) -> None:
        assert TEMPLATE_FILE_EXTENSIONS == (".yaml", ".yml", ".json")

    def test_schema_version(self) -> None:
        assert TEMPLATE_SCHEMA_VERSION == "1.0.0"

    def test_max_file_size(self) -> None:
        assert TEMPLATE_MAX_FILE_SIZE_BYTES == 10 * 1024 * 1024

    def test_presets_dir_name(self) -> None:
        assert PRESETS_DIR_NAME == "presets"

    def test_default_template_dirs(self) -> None:
        assert DEFAULT_TEMPLATE_DIRS == ("templates/",)

    def test_default_user_template_dir(self) -> None:
        assert DEFAULT_USER_TEMPLATE_DIR == "~/.docshort/templates/"

    def test_builtin_template_ids_count(self) -> None:
        assert len(BUILTIN_TEMPLATE_IDS) == 13

    def test_required_metadata_keys(self) -> None:
        assert "id" in REQUIRED_METADATA_KEYS
        assert "name" in REQUIRED_METADATA_KEYS
        assert "version" in REQUIRED_METADATA_KEYS
        assert "template_type" in REQUIRED_METADATA_KEYS

    def test_content_structure_by_type_keys(self) -> None:
        assert set(CONTENT_STRUCTURE_BY_TYPE.keys()) == {
            "project",
            "script",
            "scene",
            "timeline",
            "narration",
            "renderer",
            "export",
        }

    def test_validation_rule_prefix(self) -> None:
        assert VALIDATION_RULE_PREFIX == "TV"


# ============================================================================
# SECTION 3: TemplateMetadata
# ============================================================================


class TestTemplateMetadata:
    """TemplateMetadata frozen dataclass tests."""

    def test_construction_minimal(self) -> None:
        meta = _make_metadata()
        assert meta.id == "test-template"
        assert meta.name == "Test Template"
        assert meta.version == "1.0.0"

    def test_construction_all_fields(self) -> None:
        meta = TemplateMetadata(
            id="full-template",
            name="Full Template",
            version="2.0.0",
            template_type=TemplateType.SCRIPT,
            author="Test Author",
            description="A full template",
            schema_version=">=1.5.0",
            tags=("tag1", "tag2"),
            source=TemplateSource.BUILTIN,
            status=TemplateStatus.ACTIVE,
            visibility=TemplateVisibility.PUBLIC,
            compatibility=CompatibilityLevel.FULL,
            dependencies=("dep1",),
            target_version=">=2.0.0",
            license="MIT",
            homepage="https://example.com",
            created_at="2026-01-01T00:00:00Z",
            updated_at="2026-01-02T00:00:00Z",
        )
        assert meta.id == "full-template"
        assert meta.author == "Test Author"
        assert meta.tags == ("tag1", "tag2")

    def test_frozen(self) -> None:
        meta = _make_metadata()
        with pytest.raises(AttributeError):
            meta.id = "changed"  # type: ignore[misc]

    def test_empty_id_raises(self) -> None:
        with pytest.raises(ValueError, match="id must be non-empty"):
            TemplateMetadata(id="", name="Test", version="1.0.0")

    def test_empty_name_raises(self) -> None:
        with pytest.raises(ValueError, match="name must be non-empty"):
            TemplateMetadata(id="test", name="", version="1.0.0")

    def test_empty_version_raises(self) -> None:
        with pytest.raises(ValueError, match="version must be non-empty"):
            TemplateMetadata(id="test", name="Test", version="")

    def test_to_dict_sorted_keys(self) -> None:
        meta = _make_metadata()
        d = meta.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_from_dict_round_trip(self) -> None:
        meta = _make_metadata(author="Author", tags=("a", "b"))
        d = meta.to_dict()
        restored = TemplateMetadata.from_dict(d)
        assert restored.id == meta.id
        assert restored.name == meta.name
        assert restored.version == meta.version
        assert restored.author == meta.author
        assert restored.tags == meta.tags

    def test_to_dict_enum_values(self) -> None:
        meta = _make_metadata()
        d = meta.to_dict()
        assert d["template_type"] == "project"
        assert d["source"] == "user"
        assert d["status"] == "active"
        assert d["visibility"] == "public"
        assert d["compatibility"] == "full"

    def test_from_dict_defaults(self) -> None:
        d: dict[str, Any] = {
            "id": "minimal",
            "name": "Minimal",
            "version": "0.1.0",
            "template_type": "scene",
        }
        meta = TemplateMetadata.from_dict(d)
        assert meta.author == ""
        assert meta.tags == ()
        assert meta.source == TemplateSource.USER
        assert meta.status == TemplateStatus.ACTIVE

    def test_deep_copy_isolation(self) -> None:
        meta = _make_metadata(tags=("a",))
        d = meta.to_dict()
        d["tags"].append("mutated")  # type: ignore[union-attr]
        assert meta.tags == ("a",)

    def test_default_values(self) -> None:
        meta = _make_metadata()
        assert meta.author == ""
        assert meta.description == ""
        assert meta.schema_version == ">=1.0.0"
        assert meta.tags == ()
        assert meta.source == TemplateSource.USER
        assert meta.status == TemplateStatus.ACTIVE
        assert meta.visibility == TemplateVisibility.PUBLIC
        assert meta.compatibility == CompatibilityLevel.FULL
        assert meta.dependencies == ()
        assert meta.target_version == ""
        assert meta.license == ""
        assert meta.homepage == ""
        assert meta.created_at == ""
        assert meta.updated_at == ""
        assert meta.extra_metadata is None


# ============================================================================
# SECTION 4: Template
# ============================================================================


class TestTemplate:
    """Template frozen dataclass tests."""

    def test_construction(self) -> None:
        t = _make_template()
        assert t.metadata.id == "test-template"
        assert t.content == {"key": "value"}

    def test_frozen(self) -> None:
        t = _make_template()
        with pytest.raises(AttributeError):
            t.content = {}  # type: ignore[misc]

    def test_empty_content_raises(self) -> None:
        with pytest.raises(ValueError, match="non-empty dict"):
            Template(
                metadata=_make_metadata(),
                content={},
            )

    def test_id_shortcut(self) -> None:
        t = _make_template(id="my-id")
        assert t.id == "my-id"
        assert t.id == t.metadata.id

    def test_name_shortcut(self) -> None:
        t = _make_template(name="My Name")
        assert t.name == "My Name"

    def test_version_shortcut(self) -> None:
        t = _make_template(version="3.0.0")
        assert t.version == "3.0.0"

    def test_template_type_shortcut(self) -> None:
        t = _make_template(template_type=TemplateType.SCENE)
        assert t.template_type == TemplateType.SCENE

    def test_to_dict(self) -> None:
        t = _make_template()
        d = t.to_dict()
        assert "metadata" in d
        assert "content" in d
        assert d["metadata"]["id"] == "test-template"

    def test_from_dict_round_trip(self) -> None:
        t = _make_template()
        d = t.to_dict()
        restored = Template.from_dict(d)
        assert restored.metadata.id == t.metadata.id
        assert restored.content == t.content

    def test_with_variables(self) -> None:
        t = _make_template(variables={"topic": {"type": "string"}})
        assert t.variables == {"topic": {"type": "string"}}
        d = t.to_dict()
        assert "variables" in d

    def test_with_examples(self) -> None:
        t = _make_template(examples={"basic": {"topic": "Test"}})
        assert t.examples is not None
        d = t.to_dict()
        assert "examples" in d

    def test_deep_copy_isolation(self) -> None:
        t = _make_template()
        d = t.to_dict()
        d["content"]["mutated"] = True
        assert "mutated" not in t.content


# ============================================================================
# SECTION 5: TemplateSummary
# ============================================================================


class TestTemplateSummary:
    """TemplateSummary frozen dataclass tests."""

    def test_construction(self) -> None:
        s = TemplateSummary(id="s1", name="Summary 1", version="1.0.0")
        assert s.id == "s1"

    def test_frozen(self) -> None:
        s = TemplateSummary(id="s1", name="S", version="1.0.0")
        with pytest.raises(AttributeError):
            s.id = "changed"  # type: ignore[misc]

    def test_empty_id_raises(self) -> None:
        with pytest.raises(ValueError, match="id must be non-empty"):
            TemplateSummary(id="", name="S", version="1.0.0")

    def test_empty_name_raises(self) -> None:
        with pytest.raises(ValueError, match="name must be non-empty"):
            TemplateSummary(id="s1", name="", version="1.0.0")

    def test_to_dict(self) -> None:
        s = TemplateSummary(id="s1", name="S", version="1.0.0")
        d = s.to_dict()
        assert d["id"] == "s1"
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_from_dict_round_trip(self) -> None:
        s = TemplateSummary(
            id="s1",
            name="S",
            version="1.0.0",
            template_type=TemplateType.SCRIPT,
            tags=("a", "b"),
        )
        d = s.to_dict()
        restored = TemplateSummary.from_dict(d)
        assert restored.id == s.id
        assert restored.template_type == s.template_type
        assert restored.tags == s.tags


# ============================================================================
# SECTION 6: TemplateCollection
# ============================================================================


class TestTemplateCollection:
    """TemplateCollection frozen dataclass tests."""

    def test_construction(self) -> None:
        c = TemplateCollection(id="c1", name="Collection 1")
        assert c.id == "c1"
        assert c.template_ids == ()

    def test_frozen(self) -> None:
        c = TemplateCollection(id="c1", name="C")
        with pytest.raises(AttributeError):
            c.id = "changed"  # type: ignore[misc]

    def test_empty_id_raises(self) -> None:
        with pytest.raises(ValueError, match="id must be non-empty"):
            TemplateCollection(id="", name="C")

    def test_empty_name_raises(self) -> None:
        with pytest.raises(ValueError, match="name must be non-empty"):
            TemplateCollection(id="c1", name="")

    def test_to_dict(self) -> None:
        c = TemplateCollection(id="c1", name="C", template_ids=("t1", "t2"))
        d = c.to_dict()
        assert d["template_ids"] == ["t1", "t2"]

    def test_from_dict_round_trip(self) -> None:
        c = TemplateCollection(id="c1", name="C", template_ids=("t1",), tags=("tag1",))
        d = c.to_dict()
        restored = TemplateCollection.from_dict(d)
        assert restored.id == c.id
        assert restored.template_ids == c.template_ids


# ============================================================================
# SECTION 7: Query/Result models
# ============================================================================


class TestTemplateSearchQuery:
    """TemplateSearchQuery frozen dataclass tests."""

    def test_construction_defaults(self) -> None:
        q = TemplateSearchQuery()
        assert q.text == ""
        assert q.limit == 0
        assert q.offset == 0

    def test_frozen(self) -> None:
        q = TemplateSearchQuery()
        with pytest.raises(AttributeError):
            q.text = "changed"  # type: ignore[misc]


class TestTemplateSearchResult:
    """TemplateSearchResult frozen dataclass tests."""

    def test_construction_defaults(self) -> None:
        r = TemplateSearchResult()
        assert r.templates == ()
        assert r.total_count == 0

    def test_frozen(self) -> None:
        r = TemplateSearchResult()
        with pytest.raises(AttributeError):
            r.total_count = 5  # type: ignore[misc]


class TestTemplateValidationResult:
    """TemplateValidationResult frozen dataclass tests."""

    def test_construction_defaults(self) -> None:
        r = TemplateValidationResult()
        assert r.valid is True
        assert r.issues == ()

    def test_frozen(self) -> None:
        r = TemplateValidationResult()
        with pytest.raises(AttributeError):
            r.valid = False  # type: ignore[misc]


class TestTemplateValidationIssue:
    """TemplateValidationIssue frozen dataclass tests."""

    def test_construction(self) -> None:
        issue = TemplateValidationIssue(
            code="TV-001",
            message="Test issue",
        )
        assert issue.code == "TV-001"
        assert issue.severity == "error"

    def test_frozen(self) -> None:
        issue = TemplateValidationIssue(code="TV-001", message="Test")
        with pytest.raises(AttributeError):
            issue.code = "changed"  # type: ignore[misc]

    def test_empty_code_raises(self) -> None:
        with pytest.raises(ValueError, match="code must be non-empty"):
            TemplateValidationIssue(code="", message="Test")

    def test_empty_message_raises(self) -> None:
        with pytest.raises(ValueError, match="message must be non-empty"):
            TemplateValidationIssue(code="TV-001", message="")

    def test_invalid_severity_raises(self) -> None:
        with pytest.raises(ValueError, match="severity must be one of"):
            TemplateValidationIssue(code="TV-001", message="T", severity="invalid")

    def test_valid_severities(self) -> None:
        for sev in ("error", "warning", "info"):
            issue = TemplateValidationIssue(code="TV-001", message="T", severity=sev)
            assert issue.severity == sev


# ============================================================================
# SECTION 8: TemplateState
# ============================================================================


class TestTemplateState:
    """TemplateState mutable dataclass tests."""

    def test_construction(self) -> None:
        t = _make_template()
        state = TemplateState(template=t)
        assert state.template is t
        assert state.source == TemplateSource.USER
        assert state.source_path is None
        assert state.load_time_ms == 0.0
        assert state.error_message == ""

    def test_mutable_fields(self) -> None:
        t = _make_template()
        state = TemplateState(template=t)
        state.source = TemplateSource.BUILTIN
        state.source_path = "/path/to/file.yaml"
        state.load_time_ms = 42.5
        state.error_message = "Error"
        state.error_traceback = "Traceback..."
        assert state.source == TemplateSource.BUILTIN
        assert state.source_path == "/path/to/file.yaml"
        assert state.load_time_ms == 42.5


# ============================================================================
# SECTION 9: Immutability & Deep-Copy
# ============================================================================


class TestImmutability:
    """Verify all frozen dataclasses are truly immutable."""

    @pytest.mark.parametrize(
        "model",
        [
            TemplateMetadata(id="t", name="T", version="1.0.0"),
            TemplateSummary(id="t", name="T", version="1.0.0"),
            TemplateCollection(id="c", name="C"),
            TemplateSearchQuery(),
            TemplateSearchResult(),
            TemplateValidationResult(),
            TemplateValidationIssue(code="TV-001", message="M"),
        ],
    )
    def test_frozen_dataclass_is_immutable(self, model: Any) -> None:
        for attr in vars(model):
            with pytest.raises(AttributeError):
                setattr(model, attr, None)  # type: ignore[misc]

    def test_template_is_immutable(self) -> None:
        t = _make_template()
        with pytest.raises(AttributeError):
            t.content = {}  # type: ignore[misc]

    def test_template_state_is_mutable(self) -> None:
        t = _make_template()
        state = TemplateState(template=t)
        state.source = TemplateSource.BUILTIN
        assert state.source == TemplateSource.BUILTIN


class TestDeepCopy:
    """Verify returned data is deep-copied."""

    def test_template_to_dict_deep_copy(self) -> None:
        t = _make_template()
        d1 = t.to_dict()
        d2 = t.to_dict()
        d1["content"]["x"] = "mutated"
        assert "x" not in d2["content"]

    def test_metadata_to_dict_deep_copy(self) -> None:
        meta = _make_metadata(tags=("a",))
        d1 = meta.to_dict()
        d2 = meta.to_dict()
        d1["tags"].append("mutated")  # type: ignore[union-attr]
        assert "mutated" not in d2["tags"]


# ============================================================================
# SECTION 10: Deterministic Serialization
# ============================================================================


class TestDeterministicSerialization:
    """Verify serialization produces deterministic output."""

    def test_metadata_deterministic(self) -> None:
        meta = _make_metadata(tags=("z", "a"), author="Author")
        d1 = meta.to_dict()
        d2 = meta.to_dict()
        assert d1 == d2
        assert list(d1.keys()) == sorted(d1.keys())

    def test_template_deterministic(self) -> None:
        t = _make_template()
        d1 = t.to_dict()
        d2 = t.to_dict()
        assert d1 == d2

    def test_summary_deterministic(self) -> None:
        s = TemplateSummary(id="s", name="S", version="1.0.0")
        d1 = s.to_dict()
        d2 = s.to_dict()
        assert d1 == d2


# ============================================================================
# SECTION 11: Architecture Boundaries
# ============================================================================


class TestArchitectureBoundaries:
    """Verify no forbidden imports in the templates module."""

    def test_no_forbidden_imports(self) -> None:
        """AST-parse every Python file in templates/ and check imports."""
        for py_file in TEMPLATES_DIR.rglob("*.py"):
            if py_file.name == "__pycache__":
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        for forbidden in FORBIDDEN_IMPORTS:
                            assert not alias.name.startswith(forbidden), (
                                f"{py_file.name}: imports forbidden module {alias.name!r}"
                            )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    for forbidden in FORBIDDEN_IMPORTS:
                        assert not node.module.startswith(forbidden), (
                            f"{py_file.name}: from-imports forbidden module {node.module!r}"
                        )
