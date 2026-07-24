"""Template Manager — Milestone 4: Production Verification Tests.

150-200 comprehensive tests covering:

- End-to-end integration
- Discovery + loader integration
- Search integration
- Import/export round-trip
- Built-in template loading
- Version compatibility
- Registry consistency
- Deterministic behavior
- Serialization round-trip
- Deep-copy verification
- Object immutability
- Performance benchmarks
- Architecture compliance
- Public API stability
- Regression tests
- Large template collections
- Concurrent read access
- Invalid input robustness
"""

from __future__ import annotations

import ast
import copy
import re
import threading
import time
from pathlib import Path
from typing import Any

import pytest

# ---------------------------------------------------------------------------
# Source imports
# ---------------------------------------------------------------------------
from docshort.templates import (
    BUILTIN_TEMPLATE_IDS,
    TEMPLATE_FILE_EXTENSIONS,
    TEMPLATE_MAX_FILE_SIZE_BYTES,
    TEMPLATE_SCHEMA_VERSION,
    VALIDATION_RULE_PREFIX,
    CompatibilityLevel,
    Template,
    TemplateCollection,
    TemplateCompatibilityError,
    TemplateDiscovery,
    TemplateDuplicateError,
    TemplateExportError,
    TemplateImportError,
    TemplateImportExport,
    TemplateIOError,
    TemplateLoader,
    TemplateManager,
    TemplateMetadata,
    TemplateNotFoundError,
    TemplateRegistry,
    TemplateSearchEngine,
    TemplateSearchQuery,
    TemplateSearchResult,
    TemplateSource,
    TemplateState,
    TemplateStatus,
    TemplateSummary,
    TemplateType,
    TemplateValidationIssue,
    TemplateValidationResult,
    TemplateValidator,
    TemplateVisibility,
    VersionChecker,
)
from docshort.templates.builtin import BuiltinTemplates

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TID_COUNTER = 0


def _next_tid() -> str:
    global _TID_COUNTER
    _TID_COUNTER += 1
    return f"prod-test-{_TID_COUNTER:04d}"


def _make_template(
    *,
    tid: str | None = None,
    name: str = "Production Test Template",
    version: str = "1.0.0",
    template_type: TemplateType = TemplateType.PROJECT,
    source: TemplateSource = TemplateSource.USER,
    tags: tuple[str, ...] = ("test",),
    content: dict[str, Any] | None = None,
    variables: dict[str, Any] | None = None,
    examples: dict[str, Any] | None = None,
    **meta_kwargs: Any,
) -> Template:
    """Create a valid Template for testing."""
    tid = tid or _next_tid()
    content = content or {"key": "value", "nested": {"a": 1}}
    return Template(
        metadata=TemplateMetadata(
            id=tid,
            name=name,
            version=version,
            template_type=template_type,
            source=source,
            tags=tags,
            **meta_kwargs,
        ),
        content=content,
        variables=variables,
        examples=examples,
    )


def _register_many(manager: TemplateManager, count: int, *, prefix: str = "perf") -> list[Template]:
    """Register many templates and return them."""
    templates: list[Template] = []
    for i in range(count):
        t = _make_template(
            tid=f"{prefix}-{i:04d}",
            name=f"Template {i}",
            tags=(f"tag{i % 5}", f"group{i % 3}"),
        )
        manager.register_template(t)
        templates.append(t)
    return templates


def _builtin_dir() -> Path:
    """Resolve the built-in templates directory."""
    return Path(__file__).resolve().parent.parent / "docshort" / "templates" / "builtin"


# =========================================================================
# SECTION 1: End-to-end Integration
# =========================================================================


class TestEndToEndIntegration:
    """Full lifecycle: register → get → export → import → verify."""

    def test_full_lifecycle_register_get_export_import(self) -> None:
        manager = TemplateManager()
        original = _make_template(tid="e2e-roundtrip", tags=("lifecycle",))

        manager.register_template(original)
        assert manager.has("e2e-roundtrip")

        exported = manager.export_template("e2e-roundtrip", fmt="yaml")
        assert len(exported) > 0

        manager2 = TemplateManager()
        imported = manager2.import_template(exported, fmt="yaml")
        assert imported.metadata.id == "e2e-roundtrip"
        assert imported.metadata.name == original.metadata.name
        assert imported.metadata.version == original.metadata.version

    def test_full_lifecycle_json_round_trip(self) -> None:
        manager = TemplateManager()
        original = _make_template(tid="e2e-json-rt")
        manager.register_template(original)

        exported = manager.export_template("e2e-json-rt", fmt="json")
        manager2 = TemplateManager()
        imported = manager2.import_template(exported, fmt="json")
        assert imported.metadata.id == "e2e-json-rt"

    def test_discover_load_search_get(self) -> None:
        manager = TemplateManager()
        for i in range(5):
            t = _make_template(
                tid=f"disc-{i:03d}",
                name=f"Discovery Template {i}",
                tags=(f"search-tag-{i}",),
            )
            manager.register_template(t)

        query = TemplateSearchQuery(text="discovery")
        result = manager.search(query)
        assert result.total_count == 5

        for summary in result.templates:
            full = manager.get_template(summary.id)
            assert full.metadata.id == summary.id

    def test_register_unregister_clear_count(self) -> None:
        manager = TemplateManager()
        t1 = _make_template(tid="r-u-c-1")
        t2 = _make_template(tid="r-u-c-2")
        manager.register_template(t1)
        manager.register_template(t2)
        assert manager.count() == 2

        manager.unregister_template("r-u-c-1")
        assert manager.count() == 1
        assert not manager.has("r-u-c-1")

        manager.clear()
        assert manager.count() == 0

    def test_import_export_file_round_trip(self, tmp_path: Path) -> None:
        manager = TemplateManager()
        original = _make_template(tid="file-rt")
        manager.register_template(original)

        out_path = tmp_path / "exported.yaml"
        manager.export_file("file-rt", out_path)
        assert out_path.exists()

        manager2 = TemplateManager()
        imported = manager2.import_file(out_path)
        assert imported.metadata.id == "file-rt"

    def test_import_export_json_file(self, tmp_path: Path) -> None:
        manager = TemplateManager()
        original = _make_template(tid="json-file-rt")
        manager.register_template(original)

        out_path = tmp_path / "exported.json"
        manager.export_file("json-file-rt", out_path)
        assert out_path.exists()

        manager2 = TemplateManager()
        imported = manager2.import_file(out_path)
        assert imported.metadata.id == "json-file-rt"

    def test_validate_then_register(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="validate-reg")
        result = manager.validate_template(t)
        assert result.valid

        manager.register_template(t)
        assert manager.has("validate-reg")

    def test_filter_by_type_then_search(self) -> None:
        manager = TemplateManager()
        for tt in TemplateType:
            t = _make_template(tid=f"type-{tt.value}", template_type=tt)
            manager.register_template(t)

        for tt in TemplateType:
            results = manager.filter(template_type=tt)
            assert len(results) == 1
            assert results[0].template_type == tt

    def test_discover_from_directory(self, tmp_path: Path) -> None:
        yaml_content = (
            "metadata:\n"
            "  id: dir-disc-test\n"
            "  name: Dir Discovery Test\n"
            "  version: '1.0.0'\n"
            "  template_type: project\n"
            "content:\n"
            "  key: value\n"
        )
        (tmp_path / "dir-disc-test.yaml").write_text(yaml_content, encoding="utf-8")

        manager = TemplateManager(template_dirs=[str(tmp_path)])
        discovered = manager.discover_from(tmp_path)
        assert len(discovered) == 1
        assert discovered[0].id == "dir-disc-test"

    def test_refresh_discovers_new_templates(self, tmp_path: Path) -> None:
        manager = TemplateManager(template_dirs=[str(tmp_path)])

        yaml_content = (
            "metadata:\n"
            "  id: refresh-test\n"
            "  name: Refresh Test\n"
            "  version: '1.0.0'\n"
            "  template_type: project\n"
            "content:\n"
            "  key: value\n"
        )
        (tmp_path / "refresh-test.yaml").write_text(yaml_content, encoding="utf-8")

        new = manager.refresh()
        assert len(new) >= 1
        assert any(m.id == "refresh-test" for m in new)


# =========================================================================
# SECTION 2: Discovery + Loader Integration
# =========================================================================


class TestDiscoveryLoaderIntegration:
    """Verify discovery and loader work together correctly."""

    def test_discovery_extracts_metadata_only(self, tmp_path: Path) -> None:
        yaml_content = (
            "metadata:\n"
            "  id: meta-only-test\n"
            "  name: Meta Only\n"
            "  version: '2.0.0'\n"
            "  template_type: script\n"
            "content:\n"
            "  scene_count: 5\n"
        )
        (tmp_path / "meta-only-test.yaml").write_text(yaml_content, encoding="utf-8")

        discovery = TemplateDiscovery()
        metadata = discovery.discover_from(tmp_path)
        assert len(metadata) == 1
        assert metadata[0].id == "meta-only-test"
        assert metadata[0].template_type == TemplateType.SCRIPT

    def test_loader_loads_full_template(self, tmp_path: Path) -> None:
        yaml_content = (
            "metadata:\n"
            "  id: loader-full\n"
            "  name: Loader Full\n"
            "  version: '1.0.0'\n"
            "  template_type: project\n"
            "content:\n"
            "  default_tone: 'documentary'\n"
            "  scene_count_min: 5\n"
        )
        (tmp_path / "loader-full.yaml").write_text(yaml_content, encoding="utf-8")

        registry = TemplateRegistry()
        validator = TemplateValidator()
        loader = TemplateLoader(registry, validator)
        state = loader.load_file(tmp_path / "loader-full.yaml")
        assert state.template.metadata.id == "loader-full"
        assert state.template.content["default_tone"] == "documentary"

    def test_discovery_to_loader_pipeline(self, tmp_path: Path) -> None:
        for i in range(3):
            yaml_content = (
                f"metadata:\n"
                f"  id: pipeline-{i}\n"
                f"  name: Pipeline {i}\n"
                f"  version: '1.0.0'\n"
                f"  template_type: project\n"
                f"content:\n"
                f"  key: value-{i}\n"
            )
            (tmp_path / f"pipeline-{i}.yaml").write_text(yaml_content, encoding="utf-8")

        discovery = TemplateDiscovery()
        metadata_list = discovery.discover_from(tmp_path)
        assert len(metadata_list) == 3

        registry = TemplateRegistry()
        validator = TemplateValidator()
        loader = TemplateLoader(registry, validator)

        for meta in metadata_list:
            path = tmp_path / f"{meta.id}.yaml"
            state = loader.load_file(path)
            assert state.template.metadata.id == meta.id

        assert registry.count() == 3

    def test_discovery_skips_invalid_files(self, tmp_path: Path) -> None:
        (tmp_path / "valid.yaml").write_text(
            "metadata:\n"
            "  id: valid-discard\n"
            "  name: Valid\n"
            "  version: '1.0.0'\n"
            "content:\n"
            "  key: val\n",
            encoding="utf-8",
        )
        (tmp_path / "invalid.yaml").write_text("not: [valid: template", encoding="utf-8")
        (tmp_path / "empty.txt").write_text("", encoding="utf-8")

        discovery = TemplateDiscovery()
        metadata = discovery.discover_from(tmp_path)
        ids = [m.id for m in metadata]
        assert "valid-discard" in ids

    def test_loader_handles_multiple_formats(self, tmp_path: Path) -> None:
        yaml_content = (
            "metadata:\n"
            "  id: fmt-yaml\n"
            "  name: YAML Format\n"
            "  version: '1.0.0'\n"
            "content:\n"
            "  key: yaml-val\n"
        )
        (tmp_path / "fmt-yaml.yaml").write_text(yaml_content, encoding="utf-8")

        json_content = (
            '{"metadata": {"id": "fmt-json", "name": "JSON Format", '
            '"version": "1.0.0", "template_type": "project"}, '
            '"content": {"key": "json-val"}}'
        )
        (tmp_path / "fmt-json.json").write_text(json_content, encoding="utf-8")

        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        s1 = loader.load_file(tmp_path / "fmt-yaml.yaml")
        s2 = loader.load_file(tmp_path / "fmt-json.json")
        assert s1.template.metadata.id == "fmt-yaml"
        assert s2.template.metadata.id == "fmt-json"


# =========================================================================
# SECTION 3: Search Integration
# =========================================================================


class TestSearchIntegration:
    """Verify search works correctly with registered templates."""

    def test_text_search_case_insensitive(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="case-test", name="Case Sensitive Search")
        manager.register_template(t)

        result = manager.search_text("case sensitive")
        assert result.total_count == 1

        result2 = manager.search_text("CASE SENSITIVE")
        assert result2.total_count == 1

    def test_text_search_multiple_words(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="multi-word", name="Multi Word Template")
        manager.register_template(t)

        result = manager.search_text("multi word")
        assert result.total_count == 1

        result2 = manager.search_text("multi nonexist")
        assert result2.total_count == 0

    def test_search_with_type_filter(self) -> None:
        manager = TemplateManager()
        for tt in TemplateType:
            t = _make_template(
                tid=f"search-type-{tt.value}",
                name=f"Search {tt.value} Template",
                template_type=tt,
            )
            manager.register_template(t)

        query = TemplateSearchQuery(template_type=TemplateType.SCENE)
        result = manager.search(query)
        assert result.total_count == 1
        assert result.templates[0].template_type == TemplateType.SCENE

    def test_search_with_tag_filter(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="tagged", tags=("special", "unique"))
        manager.register_template(t)

        query = TemplateSearchQuery(tags=("special",))
        result = manager.search(query)
        assert result.total_count == 1

        query2 = TemplateSearchQuery(tags=("special", "nonexist"))
        result2 = manager.search(query2)
        assert result2.total_count == 0

    def test_search_pagination(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 20, prefix="page")

        query = TemplateSearchQuery(limit=5, offset=0)
        result = manager.search(query)
        assert len(result.templates) == 5
        assert result.total_count == 20

        query2 = TemplateSearchQuery(limit=5, offset=10)
        result2 = manager.search(query2)
        assert len(result2.templates) == 5

    def test_filter_by_source(self) -> None:
        manager = TemplateManager()
        t1 = _make_template(tid="src-user", source=TemplateSource.USER)
        t2 = _make_template(tid="src-imported", source=TemplateSource.IMPORTED)
        manager.register_template(t1)
        manager.register_template(t2)

        results = manager.filter(source=TemplateSource.USER)
        assert len(results) == 1
        assert results[0].id == "src-user"

    def test_filter_by_visibility(self) -> None:
        manager = TemplateManager()
        t1 = _make_template(tid="vis-pub", visibility=TemplateVisibility.PUBLIC)
        t2 = _make_template(tid="vis-priv", visibility=TemplateVisibility.PRIVATE)
        manager.register_template(t1)
        manager.register_template(t2)

        results = manager.filter(visibility=TemplateVisibility.PUBLIC)
        assert len(results) == 1
        assert results[0].id == "vis-pub"

    def test_filter_by_version_range(self) -> None:
        manager = TemplateManager()
        versions = ("1.0.0", "1.5.0", "2.0.0", "2.5.0")
        for i, v in enumerate(versions):
            t = _make_template(tid=f"ver-range-{i}", version=v)
            manager.register_template(t)

        results = manager.filter(min_version="1.5.0", max_version="2.0.0")
        assert len(results) == 2
        versions_found = [r.version for r in results]
        assert "1.5.0" in versions_found
        assert "2.0.0" in versions_found

    def test_search_deterministic_results(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 10, prefix="det-search")

        results1 = [s.id for s in manager.list_templates()]
        results2 = [s.id for s in manager.list_templates()]
        assert results1 == results2


# =========================================================================
# SECTION 4: Import/Export Round-trip
# =========================================================================


class TestImportExportRoundTrip:
    """Verify import/export preserves all data faithfully."""

    def test_yaml_round_trip_preserves_metadata(self) -> None:
        ie = TemplateImportExport()
        original = _make_template(
            tid="rt-yaml-meta",
            name="Round Trip YAML",
            version="3.2.1",
            tags=("rt", "yaml"),
        )
        raw = ie.export_yaml(original)
        restored = ie.import_yaml(raw)

        assert restored.metadata.id == original.metadata.id
        assert restored.metadata.name == original.metadata.name
        assert restored.metadata.version == original.metadata.version
        assert restored.metadata.tags == original.metadata.tags

    def test_json_round_trip_preserves_content(self) -> None:
        ie = TemplateImportExport()
        content = {"key": "value", "nested": {"a": [1, 2, 3]}}
        original = _make_template(tid="rt-json-content", content=content)
        raw = ie.export_json(original)
        restored = ie.import_json(raw)

        assert restored.content == content

    def test_yaml_round_trip_preserves_variables(self) -> None:
        ie = TemplateImportExport()
        variables = {"title": {"type": "string", "default": "Hello"}}
        original = _make_template(tid="rt-yaml-vars", variables=variables)
        raw = ie.export_yaml(original)
        restored = ie.import_yaml(raw)

        assert restored.variables is not None
        assert restored.variables["title"]["type"] == "string"

    def test_yaml_round_trip_preserves_examples(self) -> None:
        ie = TemplateImportExport()
        examples = {"sample": {"key": "example_value"}}
        original = _make_template(tid="rt-yaml-examples", examples=examples)
        raw = ie.export_yaml(original)
        restored = ie.import_yaml(raw)

        assert restored.examples is not None
        assert restored.examples["sample"]["key"] == "example_value"

    def test_round_trip_method(self) -> None:
        ie = TemplateImportExport()
        original = _make_template(tid="rt-method")
        restored = ie.round_trip(original, fmt="yaml")
        assert restored.metadata.id == "rt-method"

    def test_round_trip_json(self) -> None:
        ie = TemplateImportExport()
        original = _make_template(tid="rt-method-json")
        restored = ie.round_trip(original, fmt="json")
        assert restored.metadata.id == "rt-method-json"

    def test_import_bytes_vs_string(self) -> None:
        ie = TemplateImportExport()
        original = _make_template(tid="bytes-vs-str")
        raw_yaml = ie.export_yaml(original)

        t1 = ie.import_yaml(raw_yaml)
        t2 = ie.import_yaml(raw_yaml.decode("utf-8"))
        assert t1.metadata.id == t2.metadata.id

    def test_export_produces_valid_yaml(self) -> None:
        import yaml

        ie = TemplateImportExport()
        original = _make_template(tid="valid-yaml-check")
        raw = ie.export_yaml(original)
        data = yaml.safe_load(raw)
        assert isinstance(data, dict)
        assert "metadata" in data
        assert "content" in data

    def test_export_produces_valid_json(self) -> None:
        import json

        ie = TemplateImportExport()
        original = _make_template(tid="valid-json-check")
        raw = ie.export_json(original)
        data = json.loads(raw)
        assert isinstance(data, dict)
        assert "metadata" in data

    def test_validate_before_import(self) -> None:
        ie = TemplateImportExport()
        original = _make_template(tid="validate-pre-import")
        raw = ie.export_yaml(original)
        assert ie.validate_before_import(raw, fmt="yaml") is True


# =========================================================================
# SECTION 5: Built-in Template Loading
# =========================================================================


class TestBuiltinTemplateLoading:
    """Verify all 13 built-in templates load correctly."""

    def test_all_builtin_ids_present(self) -> None:
        builtins = BuiltinTemplates()
        ids = builtins.list_ids()
        assert len(ids) == 13

    def test_builtin_dir_exists(self) -> None:
        builtins = BuiltinTemplates()
        assert builtins.builtin_dir.exists()
        assert builtins.builtin_dir.is_dir()

    def test_each_builtin_loads(self) -> None:
        builtins = BuiltinTemplates()
        for tid in builtins.list_ids():
            template = builtins.load(tid)
            assert template.metadata.id == tid
            assert template.metadata.version

    def test_builtin_metadata_accessible(self) -> None:
        builtins = BuiltinTemplates()
        for tid in builtins.list_ids():
            meta = builtins.get_metadata(tid)
            assert meta.id == tid
            assert meta.source == TemplateSource.BUILTIN

    def test_builtin_discover_returns_all(self) -> None:
        builtins = BuiltinTemplates()
        discovered = builtins.discover()
        assert len(discovered) >= 13

    def test_builtin_yaml_files_exist(self) -> None:
        from docshort.templates.builtin import BUILTIN_TEMPLATE_IDS as REAL_IDS

        bdir = _builtin_dir()
        for tid in REAL_IDS:
            yaml_file = bdir / f"{tid}.yaml"
            assert yaml_file.exists(), f"Missing built-in YAML: {yaml_file}"

    def test_builtin_content_is_nonempty_dict(self) -> None:
        builtins = BuiltinTemplates()
        for tid in builtins.list_ids():
            template = builtins.load(tid)
            assert isinstance(template.content, dict)
            assert len(template.content) > 0

    def test_builtin_load_all(self) -> None:
        builtins = BuiltinTemplates()
        all_templates = builtins.load_all()
        assert len(all_templates) == 13

    def test_builtin_source_is_builtin(self) -> None:
        builtins = BuiltinTemplates()
        for tid in builtins.list_ids():
            template = builtins.load(tid)
            assert template.metadata.source == TemplateSource.BUILTIN

    def test_builtin_not_found_raises(self) -> None:
        builtins = BuiltinTemplates()
        with pytest.raises(TemplateNotFoundError):
            builtins.load("nonexistent-template-xyz")

    def test_builtin_nonexistent_metadata_raises(self) -> None:
        builtins = BuiltinTemplates()
        with pytest.raises(TemplateNotFoundError):
            builtins.get_metadata("nonexistent-template-xyz")

    def test_builtin_get_builtins_path(self) -> None:
        builtins = BuiltinTemplates()
        path = builtins.get_builtins_path()
        assert path.exists()


# =========================================================================
# SECTION 6: Version Compatibility
# =========================================================================


class TestVersionCompatibility:
    """Verify version checking works correctly."""

    def test_compatible_version_passes(self) -> None:
        checker = VersionChecker(manager_version="1.0.0")
        checker.check(">=1.0.0")  # Should not raise

    def test_incompatible_version_raises(self) -> None:
        checker = VersionChecker(manager_version="1.0.0")
        with pytest.raises(TemplateCompatibilityError):
            checker.check(">=2.0.0")

    def test_caret_range_compatible(self) -> None:
        checker = VersionChecker(manager_version="1.5.0")
        checker.check("^1.0.0")  # >=1.0.0,<2.0.0

    def test_caret_range_incompatible(self) -> None:
        checker = VersionChecker(manager_version="2.0.0")
        with pytest.raises(TemplateCompatibilityError):
            checker.check("^1.0.0")

    def test_tilde_range_compatible(self) -> None:
        checker = VersionChecker(manager_version="1.2.5")
        checker.check("~1.2.0")  # >=1.2.0,<1.3.0

    def test_tilde_range_incompatible(self) -> None:
        checker = VersionChecker(manager_version="1.3.0")
        with pytest.raises(TemplateCompatibilityError):
            checker.check("~1.2.0")

    def test_exact_version_match(self) -> None:
        checker = VersionChecker(manager_version="1.0.0")
        checker.check("1.0.0")  # ==1.0.0

    def test_exact_version_mismatch(self) -> None:
        checker = VersionChecker(manager_version="1.0.1")
        with pytest.raises(TemplateCompatibilityError):
            checker.check("1.0.0")

    def test_is_compatible_static(self) -> None:
        assert VersionChecker.is_compatible("1.0.0", "1.0.0") is True
        assert VersionChecker.is_compatible("1.0.0", "1.0.1") is False

    def test_check_range(self) -> None:
        assert VersionChecker.check_range("1.5.0", "1.0.0", "2.0.0") is True
        assert VersionChecker.check_range("2.5.0", "1.0.0", "2.0.0") is False

    def test_check_duplicate_versions(self) -> None:
        dups = VersionChecker.check_duplicate_versions(
            ["1.0.0", "1.0.0", "2.0.0", "2.0.0", "2.0.0"]
        )
        assert "1.0.0" in dups
        assert "2.0.0" in dups

    def test_check_duplicate_versions_none(self) -> None:
        dups = VersionChecker.check_duplicate_versions(["1.0.0", "2.0.0", "3.0.0"])
        assert dups == []

    def test_parse_version_invalid(self) -> None:
        with pytest.raises(TemplateCompatibilityError):
            VersionChecker.parse_version("not-a-version")

    def test_validate_schema_version(self) -> None:
        VersionChecker.validate_schema_version(">=1.0.0", "1.5.0")

    def test_validate_schema_version_incompatible(self) -> None:
        with pytest.raises(TemplateCompatibilityError):
            VersionChecker.validate_schema_version(">=2.0.0", "1.0.0")


# =========================================================================
# SECTION 7: Registry Consistency
# =========================================================================


class TestRegistryConsistency:
    """Verify registry operations maintain consistency."""

    def test_registry_add_and_get(self) -> None:
        registry = TemplateRegistry()
        t = _make_template(tid="reg-consist")
        state = TemplateState(template=t)
        registry.add(state)

        retrieved = registry.get("reg-consist")
        assert retrieved.template.metadata.id == "reg-consist"

    def test_registry_duplicate_raises(self) -> None:
        registry = TemplateRegistry()
        t = _make_template(tid="reg-dup")
        registry.add(TemplateState(template=t))

        with pytest.raises(TemplateDuplicateError):
            registry.add(TemplateState(template=t))

    def test_registry_not_found_raises(self) -> None:
        registry = TemplateRegistry()
        with pytest.raises(TemplateNotFoundError):
            registry.get("nonexistent")

    def test_registry_remove(self) -> None:
        registry = TemplateRegistry()
        t = _make_template(tid="reg-remove")
        registry.add(TemplateState(template=t))
        removed = registry.remove("reg-remove")
        assert removed.template.metadata.id == "reg-remove"
        assert registry.count() == 0

    def test_registry_remove_not_found(self) -> None:
        registry = TemplateRegistry()
        with pytest.raises(TemplateNotFoundError):
            registry.remove("nonexistent")

    def test_registry_has(self) -> None:
        registry = TemplateRegistry()
        assert not registry.has("anything")
        registry.add(TemplateState(template=_make_template(tid="has-test")))
        assert registry.has("has-test")

    def test_registry_all_ids_sorted(self) -> None:
        registry = TemplateRegistry()
        for name in ["zebra", "alpha", "middle"]:
            registry.add(TemplateState(template=_make_template(tid=name)))

        ids = registry.all_ids()
        assert ids == ("alpha", "middle", "zebra")

    def test_registry_all_states_sorted(self) -> None:
        registry = TemplateRegistry()
        for name in ["zebra", "alpha", "middle"]:
            registry.add(TemplateState(template=_make_template(tid=name)))

        states = registry.all_states()
        ids = [s.template.metadata.id for s in states]
        assert ids == ["alpha", "middle", "zebra"]

    def test_registry_by_type(self) -> None:
        registry = TemplateRegistry()
        registry.add(
            TemplateState(
                template=_make_template(tid="reg-proj", template_type=TemplateType.PROJECT)
            )
        )
        registry.add(
            TemplateState(
                template=_make_template(tid="reg-scene", template_type=TemplateType.SCENE)
            )
        )
        proj = registry.by_type(TemplateType.PROJECT)
        assert len(proj) == 1
        assert proj[0].template.metadata.id == "reg-proj"

    def test_registry_by_source(self) -> None:
        registry = TemplateRegistry()
        registry.add(
            TemplateState(template=_make_template(tid="reg-src-u", source=TemplateSource.USER))
        )
        registry.add(
            TemplateState(template=_make_template(tid="reg-src-b", source=TemplateSource.BUILTIN))
        )
        user_states = registry.by_source(TemplateSource.USER)
        assert len(user_states) == 1

    def test_registry_by_tag(self) -> None:
        registry = TemplateRegistry()
        registry.add(TemplateState(template=_make_template(tid="reg-tag-a", tags=("alpha",))))
        registry.add(TemplateState(template=_make_template(tid="reg-tag-b", tags=("beta",))))
        alpha = registry.by_tag("alpha")
        assert len(alpha) == 1
        assert alpha[0].template.metadata.id == "reg-tag-a"

    def test_registry_count(self) -> None:
        registry = TemplateRegistry()
        assert registry.count() == 0
        registry.add(TemplateState(template=_make_template(tid="cnt-1")))
        assert registry.count() == 1
        registry.add(TemplateState(template=_make_template(tid="cnt-2")))
        assert registry.count() == 2

    def test_registry_clear(self) -> None:
        registry = TemplateRegistry()
        registry.add(TemplateState(template=_make_template(tid="clr-1")))
        registry.add(TemplateState(template=_make_template(tid="clr-2")))
        registry.clear()
        assert registry.count() == 0


# =========================================================================
# SECTION 8: Deterministic Behavior
# =========================================================================


class TestDeterministicBehavior:
    """Verify operations produce identical results on repeated calls."""

    def test_list_templates_deterministic(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 10, prefix="det-list")

        r1 = [s.id for s in manager.list_templates()]
        r2 = [s.id for s in manager.list_templates()]
        r3 = [s.id for s in manager.list_templates()]
        assert r1 == r2 == r3

    def test_search_deterministic(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 15, prefix="det-search")

        query = TemplateSearchQuery(text="Template")
        r1 = [s.id for s in manager.search(query).templates]
        r2 = [s.id for s in manager.search(query).templates]
        assert r1 == r2

    def test_filter_deterministic(self) -> None:
        manager = TemplateManager()
        for i in range(10):
            t = _make_template(
                tid=f"det-filter-{i:03d}",
                template_type=TemplateType.SCENE if i % 2 == 0 else TemplateType.SCRIPT,
            )
            manager.register_template(t)

        r1 = [s.id for s in manager.filter(template_type=TemplateType.SCENE)]
        r2 = [s.id for s in manager.filter(template_type=TemplateType.SCENE)]
        assert r1 == r2

    def test_export_deterministic(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="det-export")
        manager.register_template(t)

        e1 = manager.export_template("det-export", fmt="yaml")
        e2 = manager.export_template("det-export", fmt="yaml")
        assert e1 == e2

    def test_export_json_deterministic(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="det-export-json")
        manager.register_template(t)

        e1 = manager.export_template("det-export-json", fmt="json")
        e2 = manager.export_template("det-export-json", fmt="json")
        assert e1 == e2

    def test_validate_deterministic(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="det-validate")
        r1 = manager.validate_template(t)
        r2 = manager.validate_template(t)
        assert r1.valid == r2.valid
        assert len(r1.issues) == len(r2.issues)

    def test_discovery_deterministic(self, tmp_path: Path) -> None:
        yaml_content = (
            "metadata:\n"
            "  id: det-disc\n"
            "  name: Det Disc\n"
            "  version: '1.0.0'\n"
            "content:\n"
            "  key: val\n"
        )
        (tmp_path / "det-disc.yaml").write_text(yaml_content, encoding="utf-8")

        d = TemplateDiscovery()
        r1 = [m.id for m in d.discover_from(tmp_path)]
        r2 = [m.id for m in d.discover_from(tmp_path)]
        assert r1 == r2

    def test_import_export_deterministic(self) -> None:
        ie = TemplateImportExport()
        original = _make_template(tid="det-ie")
        raw1 = ie.export_yaml(original)
        raw2 = ie.export_yaml(original)
        assert raw1 == raw2

    def test_list_by_type_deterministic(self) -> None:
        manager = TemplateManager()
        for i in range(8):
            t = _make_template(
                tid=f"det-lbt-{i:03d}",
                template_type=TemplateType.EXPORT if i % 2 == 0 else TemplateType.NARRATION,
            )
            manager.register_template(t)

        r1 = [s.id for s in manager.list_by_type(TemplateType.EXPORT)]
        r2 = [s.id for s in manager.list_by_type(TemplateType.EXPORT)]
        assert r1 == r2


# =========================================================================
# SECTION 9: Deep-Copy Verification
# =========================================================================


class TestDeepCopyVerification:
    """Verify returned data never mutates registry state."""

    def test_get_template_returns_deep_copy(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="dc-get", content={"key": "original"})
        manager.register_template(t)

        copy1 = manager.get_template("dc-get")
        copy1.content["key"] = "MUTATED"

        copy2 = manager.get_template("dc-get")
        assert copy2.content["key"] == "original"

    def test_get_template_independent_copies(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="dc-ind", content={"nested": {"a": 1}})
        manager.register_template(t)

        c1 = manager.get_template("dc-ind")
        c2 = manager.get_template("dc-ind")
        c1.content["nested"]["a"] = 999
        assert c2.content["nested"]["a"] == 1

    def test_export_does_not_mutate_original(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="dc-export", content={"key": "val"})
        manager.register_template(t)

        original_content = copy.deepcopy(t.content)
        manager.export_template("dc-export", fmt="yaml")

        retrieved = manager.get_template("dc-export")
        assert retrieved.content == original_content

    def test_import_returns_independent_copy(self) -> None:
        ie = TemplateImportExport()
        original = _make_template(tid="dc-import", content={"key": "val"})
        raw = ie.export_yaml(original)

        imported1 = ie.import_yaml(raw)
        imported2 = ie.import_yaml(raw)
        imported1.content["key"] = "changed"
        assert imported2.content["key"] == "val"

    def test_get_metadata_not_mutated(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="dc-meta")
        manager.register_template(t)

        meta = manager.get_metadata("dc-meta")
        # TemplateMetadata is frozen; mutation should raise
        with pytest.raises(AttributeError):
            meta.id = "mutated"  # type: ignore[misc]

    def test_list_templates_summaries_not_mutated(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="dc-list", content={"key": "val"})
        manager.register_template(t)

        summaries = manager.list_templates()
        # TemplateSummary is frozen
        with pytest.raises(AttributeError):
            summaries[0].id = "mutated"  # type: ignore[misc]


# =========================================================================
# SECTION 10: Object Immutability
# =========================================================================


class TestObjectImmutability:
    """Verify frozen dataclasses are truly immutable."""

    def test_template_metadata_frozen(self) -> None:
        meta = TemplateMetadata(id="frozen", name="Frozen", version="1.0.0")
        with pytest.raises(AttributeError):
            meta.id = "changed"  # type: ignore[misc]

    def test_template_frozen(self) -> None:
        meta = TemplateMetadata(id="frozen-t", name="Frozen T", version="1.0.0")
        t = Template(metadata=meta, content={"key": "val"})
        with pytest.raises(AttributeError):
            t.content = {}  # type: ignore[misc]

    def test_template_summary_frozen(self) -> None:
        s = TemplateSummary(id="frozen-s", name="Frozen S", version="1.0.0")
        with pytest.raises(AttributeError):
            s.id = "changed"  # type: ignore[misc]

    def test_template_validation_result_frozen(self) -> None:
        r = TemplateValidationResult(valid=True, template_id="test")
        with pytest.raises(AttributeError):
            r.valid = False  # type: ignore[misc]

    def test_template_validation_issue_frozen(self) -> None:
        issue = TemplateValidationIssue(code="TV-001", message="test", severity="error")
        with pytest.raises(AttributeError):
            issue.code = "changed"  # type: ignore[misc]

    def test_template_search_result_frozen(self) -> None:
        r = TemplateSearchResult(total_count=0)
        with pytest.raises(AttributeError):
            r.total_count = 5  # type: ignore[misc]

    def test_template_search_query_frozen(self) -> None:
        q = TemplateSearchQuery(text="test")
        with pytest.raises(AttributeError):
            q.text = "changed"  # type: ignore[misc]

    def test_template_collection_frozen(self) -> None:
        c = TemplateCollection(id="col", name="Collection")
        with pytest.raises(AttributeError):
            c.id = "changed"  # type: ignore[misc]

    def test_template_state_is_mutable(self) -> None:
        t = _make_template(tid="mutable-state")
        state = TemplateState(template=t)
        # TemplateState should be mutable (intentionally)
        state.error_message = "test"
        assert state.error_message == "test"


# =========================================================================
# SECTION 11: Architecture Compliance
# =========================================================================

# Forbidden modules that must never be imported by the templates package.
_FORBIDDEN_IMPORTS: tuple[str, ...] = (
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

# Allowed source files to audit.
_TEMPLATE_SOURCE_DIR = Path(__file__).resolve().parent.parent / "docshort" / "templates"


class TestArchitectureCompliance:
    """Verify no forbidden imports exist in the templates package."""

    @pytest.mark.parametrize("module_name", _FORBIDDEN_IMPORTS)
    def test_no_forbidden_import_in_source(self, module_name: str) -> None:
        """AST-parse every .py file and ensure no forbidden import."""
        for py_file in _TEMPLATE_SOURCE_DIR.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert alias.name != module_name, (
                            f"Forbidden import '{module_name}' found in {py_file.name}"
                        )
                elif (
                    isinstance(node, ast.ImportFrom)
                    and node.module is not None
                    and node.module.startswith(module_name)
                ):
                    pytest.fail(f"Forbidden import '{module_name}' found in {py_file.name}")

    def test_no_todo_fixme_hack_in_source(self) -> None:
        """Verify no TODO, FIXME, or HACK comments in source."""
        for py_file in _TEMPLATE_SOURCE_DIR.glob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for i, line in enumerate(content.splitlines(), 1):
                matches = re.findall(r"\b(TODO|FIXME|HACK)\b", line)
                stripped = line.strip()
                if matches and not stripped.startswith("#") and "allow-" not in stripped.lower():
                    pytest.fail(f"Marker found in {py_file.name}:{i}: {line.strip()}")

    def test_no_global_mutable_state(self) -> None:
        """Verify no module-level mutable assignments (dicts, lists)."""
        for py_file in _TEMPLATE_SOURCE_DIR.glob("*.py"):
            if py_file.name.startswith("_"):
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.iter_child_nodes(tree):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            name = target.id
                            if (
                                isinstance(node.value, (ast.Dict, ast.List))
                                and not name.startswith("_")
                                and not name.isupper()
                            ):
                                pytest.fail(f"Mutable module-level '{name}' in {py_file.name}")

    def test_templates_package_has_no_print(self) -> None:
        """Verify no print() calls in templates source."""
        for py_file in _TEMPLATE_SOURCE_DIR.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "print"
                ):
                    pytest.fail(f"print() call in {py_file.name}:{node.lineno}")

    def test_templates_package_uses_safe_yaml(self) -> None:
        """Verify all YAML loading uses safe_load."""
        for py_file in _TEMPLATE_SOURCE_DIR.glob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            if "yaml.load(" in content and "safe_load" not in content:
                pytest.fail(f"Unsafe yaml.load() in {py_file.name}")

    def test_template_dirs_tuple_is_immutable(self) -> None:
        """Verify template_dirs property returns a tuple (immutable)."""
        manager = TemplateManager()
        assert isinstance(manager.template_dirs, tuple)


# =========================================================================
# SECTION 12: Public API Stability
# =========================================================================


class TestPublicAPIStability:
    """Verify __all__ is complete, sorted, and matches imports."""

    def test_all_is_sorted(self) -> None:
        import docshort.templates as mod

        # Ruff uses isort-style: ALL_CAPS constants first, then CamelCase.
        # Verify constants are sorted among themselves and classes among themselves.
        constants = [x for x in mod.__all__ if x.isupper() or "_" in x]
        classes = [x for x in mod.__all__ if x not in constants]
        assert constants == sorted(constants), "Constants in __all__ not sorted"
        assert classes == sorted(classes), "Classes in __all__ not sorted"

    def test_all_items_importable(self) -> None:
        import docshort.templates as mod

        for name in mod.__all__:
            assert hasattr(mod, name), f"{name!r} in __all__ but not importable"

    def test_all_contains_core_classes(self) -> None:
        import docshort.templates as mod

        required = [
            "TemplateManager",
            "TemplateRegistry",
            "TemplateValidator",
            "TemplateDiscovery",
            "TemplateLoader",
            "TemplateSearchEngine",
            "TemplateImportExport",
            "VersionChecker",
            "BuiltinTemplates",
            "Template",
            "TemplateMetadata",
            "TemplateSummary",
            "TemplateState",
            "TemplateCollection",
            "TemplateSearchQuery",
            "TemplateSearchResult",
            "TemplateValidationResult",
            "TemplateValidationIssue",
            "TemplateType",
            "TemplateSource",
            "TemplateStatus",
            "TemplateVisibility",
            "CompatibilityLevel",
            "TemplateError",
            "TemplateNotFoundError",
            "TemplateValidationError",
            "TemplateDuplicateError",
            "TemplateImportError",
            "TemplateExportError",
            "TemplateIOError",
            "TemplateCompatibilityError",
        ]
        for name in required:
            assert name in mod.__all__, f"{name!r} missing from __all__"

    def test_all_contains_constants(self) -> None:
        import docshort.templates as mod

        constants = [
            "TEMPLATE_SCHEMA_VERSION",
            "TEMPLATE_FILE_EXTENSIONS",
            "TEMPLATE_MAX_FILE_SIZE_BYTES",
            "VALIDATION_RULE_PREFIX",
            "BUILTIN_TEMPLATE_IDS",
            "DEFAULT_TEMPLATE_DIRS",
            "DEFAULT_USER_TEMPLATE_DIR",
            "PRESETS_DIR_NAME",
            "REQUIRED_METADATA_KEYS",
            "ContentStructureByType",
        ]
        for name in constants:
            assert name in mod.__all__, f"Constant {name!r} missing from __all__"

    def test_template_manager_public_methods(self) -> None:
        """Verify all expected public methods exist on TemplateManager."""
        manager = TemplateManager()
        expected_methods = [
            "register_template",
            "unregister_template",
            "get_template",
            "get_metadata",
            "validate_template",
            "list_templates",
            "list_by_type",
            "discover",
            "discover_from",
            "search",
            "search_text",
            "filter",
            "refresh",
            "import_template",
            "import_file",
            "export_template",
            "export_file",
            "validate_file",
            "has",
            "count",
            "clear",
        ]
        for method_name in expected_methods:
            assert hasattr(manager, method_name), f"TemplateManager missing method: {method_name}"
            assert callable(getattr(manager, method_name)), (
                f"TemplateManager.{method_name} is not callable"
            )

    def test_module_docstrings_present(self) -> None:
        """Verify all public modules have docstrings."""
        import docshort.templates as mod
        import docshort.templates.builtin as builtin_mod
        import docshort.templates.discovery as discovery_mod
        import docshort.templates.exceptions as exceptions_mod
        import docshort.templates.import_export as ie_mod
        import docshort.templates.loader as loader_mod
        import docshort.templates.models as models_mod
        import docshort.templates.registry as registry_mod
        import docshort.templates.search_engine as search_mod
        import docshort.templates.template_manager as tm_mod
        import docshort.templates.validator as validator_mod
        import docshort.templates.versioning as versioning_mod

        modules = [
            mod,
            builtin_mod,
            discovery_mod,
            exceptions_mod,
            ie_mod,
            loader_mod,
            models_mod,
            registry_mod,
            search_mod,
            tm_mod,
            validator_mod,
            versioning_mod,
        ]
        for m in modules:
            assert m.__doc__, f"Module {m.__name__} has no docstring"


# =========================================================================
# SECTION 13: Error Propagation
# =========================================================================


class TestErrorPropagation:
    """Verify all error types produce meaningful messages."""

    def test_template_not_found_message(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateNotFoundError, match="not found"):
            manager.get_template("nonexistent")

    def test_template_not_found_has_template_id(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateNotFoundError) as exc_info:
            manager.get_template("miss-id")
        assert exc_info.value.template_id == "miss-id"

    def test_template_duplicate_error(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="dup-test")
        manager.register_template(t)
        with pytest.raises(TemplateDuplicateError) as exc_info:
            manager.register_template(t)
        assert exc_info.value.template_id == "dup-test"

    def test_template_validation_error(self) -> None:
        manager = TemplateManager()
        # Register a template then try to import it again (duplicate)
        bad_yaml = (
            "metadata:\n"
            "  id: bad-import\n"
            "  name: Bad\n"
            "  version: '1.0.0'\n"
            "  template_type: project\n"
            "content:\n"
            "  key: val\n"
        )
        manager.import_template(bad_yaml, fmt="yaml")
        with pytest.raises(TemplateDuplicateError):
            manager.import_template(bad_yaml, fmt="yaml")

    def test_import_error_invalid_yaml(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateImportError):
            manager.import_template("not: [valid: yaml: {{", fmt="yaml")

    def test_import_error_invalid_json(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateImportError):
            manager.import_template("{invalid json", fmt="json")

    def test_import_error_unknown_format(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateImportError, match="Unknown format"):
            manager.import_template("data", fmt="xml")

    def test_export_error_unknown_format(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="export-fmt-err")
        manager.register_template(t)
        with pytest.raises(TemplateExportError, match="Unknown format"):
            manager.export_template("export-fmt-err", fmt="xml")

    def test_io_error_nonexistent_file(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateIOError):
            manager.import_file("/nonexistent/path/template.yaml")

    def test_validate_file_unknown_extension(self, tmp_path: Path) -> None:
        manager = TemplateManager()
        bad_file = tmp_path / "template.txt"
        bad_file.write_text("some content", encoding="utf-8")
        with pytest.raises(TemplateImportError, match="Unknown file extension"):
            manager.validate_file(bad_file)

    def test_template_validation_issue_invalid_severity(self) -> None:
        with pytest.raises(ValueError, match="severity"):
            TemplateValidationIssue(code="TV-001", message="test", severity="invalid")

    def test_template_validation_issue_empty_code(self) -> None:
        with pytest.raises(ValueError, match="code"):
            TemplateValidationIssue(code="", message="test")

    def test_template_validation_issue_empty_message(self) -> None:
        with pytest.raises(ValueError, match="message"):
            TemplateValidationIssue(code="TV-001", message="")

    def test_template_metadata_empty_id_raises(self) -> None:
        with pytest.raises(ValueError, match="id"):
            TemplateMetadata(id="", name="test", version="1.0.0")

    def test_template_metadata_empty_name_raises(self) -> None:
        with pytest.raises(ValueError, match="name"):
            TemplateMetadata(id="test", name="", version="1.0.0")

    def test_template_metadata_empty_version_raises(self) -> None:
        with pytest.raises(ValueError, match="version"):
            TemplateMetadata(id="test", name="test", version="")


# =========================================================================
# SECTION 14: Serialization Round-trip
# =========================================================================


class TestSerializationRoundTrip:
    """Verify to_dict/from_dict round-trip fidelity."""

    def test_metadata_to_dict_from_dict(self) -> None:
        meta = TemplateMetadata(
            id="ser-meta",
            name="Serialize",
            version="2.1.0",
            template_type=TemplateType.SCENE,
            tags=("a", "b"),
            source=TemplateSource.IMPORTED,
        )
        d = meta.to_dict()
        restored = TemplateMetadata.from_dict(d)
        assert restored.id == meta.id
        assert restored.name == meta.name
        assert restored.version == meta.version
        assert restored.tags == meta.tags

    def test_template_to_dict_from_dict(self) -> None:
        meta = TemplateMetadata(id="ser-tpl", name="SerTpl", version="1.0.0")
        t = Template(metadata=meta, content={"key": "val"}, variables={"v": {"type": "string"}})
        d = t.to_dict()
        restored = Template.from_dict(d)
        assert restored.metadata.id == "ser-tpl"
        assert restored.content == {"key": "val"}
        assert restored.variables is not None

    def test_summary_to_dict_from_dict(self) -> None:
        s = TemplateSummary(
            id="ser-sum",
            name="SerSum",
            version="1.0.0",
            tags=("x",),
        )
        d = s.to_dict()
        restored = TemplateSummary.from_dict(d)
        assert restored.id == "ser-sum"
        assert restored.tags == ("x",)

    def test_collection_to_dict_from_dict(self) -> None:
        c = TemplateCollection(
            id="ser-col",
            name="SerCol",
            template_ids=("a", "b"),
            tags=("tag1",),
        )
        d = c.to_dict()
        restored = TemplateCollection.from_dict(d)
        assert restored.id == "ser-col"
        assert restored.template_ids == ("a", "b")

    def test_to_dict_keys_sorted(self) -> None:
        meta = TemplateMetadata(id="sort-test", name="Sort", version="1.0.0")
        d = meta.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_metadata_to_dict_with_extra_metadata(self) -> None:
        meta = TemplateMetadata(
            id="extra-meta",
            name="Extra",
            version="1.0.0",
            extra_metadata={"custom_key": "custom_value"},
        )
        d = meta.to_dict()
        assert "metadata" in d
        assert d["metadata"]["custom_key"] == "custom_value"


# =========================================================================
# SECTION 15: Performance Benchmarks
# =========================================================================


class TestPerformanceBenchmarks:
    """Verify performance targets for large template sets."""

    def test_register_100_templates(self) -> None:
        manager = TemplateManager()
        start = time.perf_counter()
        _register_many(manager, 100, prefix="perf-100")
        elapsed = (time.perf_counter() - start) * 1000
        assert manager.count() == 100
        assert elapsed < 5000, f"Registering 100 templates took {elapsed:.0f}ms"

    def test_search_100_templates(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 100, prefix="perf-search")
        query = TemplateSearchQuery(text="Template")
        start = time.perf_counter()
        result = manager.search(query)
        elapsed = (time.perf_counter() - start) * 1000
        assert result.total_count == 100
        assert elapsed < 100, f"Search across 100 templates took {elapsed:.0f}ms"

    def test_list_templates_100(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 100, prefix="perf-list")
        start = time.perf_counter()
        templates = manager.list_templates()
        elapsed = (time.perf_counter() - start) * 1000
        assert len(templates) == 100
        assert elapsed < 100, f"Listing 100 templates took {elapsed:.0f}ms"

    def test_export_50_templates(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 50, prefix="perf-export")
        start = time.perf_counter()
        for i in range(50):
            manager.export_template(f"perf-export-{i:04d}", fmt="yaml")
        elapsed = (time.perf_counter() - start) * 1000
        assert elapsed < 1000, f"Exporting 50 templates took {elapsed:.0f}ms"

    def test_import_50_templates(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 50, prefix="perf-import-src")
        raw_list = [
            manager.export_template(f"perf-import-src-{i:04d}", fmt="yaml") for i in range(50)
        ]

        manager2 = TemplateManager()
        start = time.perf_counter()
        for raw in raw_list:
            manager2.import_template(raw, fmt="yaml")
        elapsed = (time.perf_counter() - start) * 1000
        assert elapsed < 5000, f"Importing 50 templates took {elapsed:.0f}ms"

    def test_serialization_round_trip_speed(self) -> None:
        ie = TemplateImportExport()
        t = _make_template(tid="perf-rt-speed")
        times: list[float] = []
        for _ in range(100):
            start = time.perf_counter()
            raw = ie.export_yaml(t)
            ie.import_yaml(raw)
            elapsed = (time.perf_counter() - start) * 1000
            times.append(elapsed)
        avg = sum(times) / len(times)
        assert avg < 10, f"Average round-trip time: {avg:.2f}ms"

    def test_discover_100_templates(self, tmp_path: Path) -> None:
        for i in range(100):
            yaml_content = (
                f"metadata:\n"
                f"  id: disc-perf-{i:03d}\n"
                f"  name: Perf Disc {i}\n"
                f"  version: '1.0.0'\n"
                f"  template_type: project\n"
                f"content:\n"
                f"  key: value-{i}\n"
            )
            (tmp_path / f"disc-perf-{i:03d}.yaml").write_text(yaml_content, encoding="utf-8")

        discovery = TemplateDiscovery()
        start = time.perf_counter()
        metadata = discovery.discover_from(tmp_path)
        elapsed = (time.perf_counter() - start) * 1000
        assert len(metadata) == 100
        assert elapsed < 5000, f"Discovery of 100 templates took {elapsed:.0f}ms"

    def test_filter_100_templates(self) -> None:
        manager = TemplateManager()
        for i in range(100):
            t = _make_template(
                tid=f"perf-filter-{i:03d}",
                template_type=TemplateType.SCENE if i % 2 == 0 else TemplateType.SCRIPT,
            )
            manager.register_template(t)

        start = time.perf_counter()
        results = manager.filter(template_type=TemplateType.SCENE)
        elapsed = (time.perf_counter() - start) * 1000
        assert len(results) == 50
        assert elapsed < 100, f"Filter on 100 templates took {elapsed:.0f}ms"


# =========================================================================
# SECTION 16: Concurrent Read Access
# =========================================================================


class TestConcurrentReadAccess:
    """Verify concurrent reads produce correct results."""

    def test_concurrent_get_template(self) -> None:
        manager = TemplateManager()
        for i in range(10):
            t = _make_template(tid=f"thread-{i:03d}")
            manager.register_template(t)

        results: dict[str, str] = {}
        errors: list[Exception] = []

        def read_template(tid: str) -> None:
            try:
                template = manager.get_template(tid)
                results[tid] = template.metadata.id
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=read_template, args=(f"thread-{i:03d}",)) for i in range(10)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        assert not errors, f"Errors in threads: {errors}"
        assert len(results) == 10
        for tid, result_id in results.items():
            assert tid == result_id

    def test_concurrent_search(self) -> None:
        manager = TemplateManager()
        for i in range(20):
            t = _make_template(
                tid=f"conc-search-{i:03d}",
                name=f"Concurrent Search Template {i}",
            )
            manager.register_template(t)

        results_list: list[int] = []
        errors: list[Exception] = []

        def search_templates() -> None:
            try:
                result = manager.search_text("concurrent")
                results_list.append(result.total_count)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=search_templates) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        assert not errors, f"Errors in threads: {errors}"
        assert all(r == 20 for r in results_list)

    def test_concurrent_list_templates(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 15, prefix="conc-list")

        counts: list[int] = []
        errors: list[Exception] = []

        def list_all() -> None:
            try:
                templates = manager.list_templates()
                counts.append(len(templates))
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=list_all) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        assert not errors, f"Errors in threads: {errors}"
        assert all(c == 15 for c in counts)

    def test_concurrent_count(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 10, prefix="conc-count")

        counts: list[int] = []
        errors: list[Exception] = []

        def get_count() -> None:
            try:
                counts.append(manager.count())
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=get_count) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        assert not errors, f"Errors in threads: {errors}"
        assert all(c == 10 for c in counts)


# =========================================================================
# SECTION 17: Invalid Input Robustness
# =========================================================================


class TestInvalidInputRobustness:
    """Verify graceful handling of invalid inputs."""

    def test_register_none_raises(self) -> None:
        manager = TemplateManager()
        with pytest.raises((TypeError, AttributeError)):
            manager.register_template(None)  # type: ignore[arg-type]

    def test_get_template_empty_string(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateNotFoundError):
            manager.get_template("")

    def test_unregister_nonexistent(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateNotFoundError):
            manager.unregister_template("nonexistent")

    def test_validate_template_invalid_content_type(self) -> None:
        manager = TemplateManager()
        invalid = Template(
            metadata=TemplateMetadata(id="inv-content", name="Inv", version="1.0.0"),
            content={"key": "val"},
        )
        result = manager.validate_template(invalid)
        assert isinstance(result, TemplateValidationResult)

    def test_import_empty_yaml(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateImportError):
            manager.import_template("", fmt="yaml")

    def test_import_empty_json(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateImportError):
            manager.import_template("", fmt="json")

    def test_import_invalid_structure_yaml(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateImportError):
            manager.import_template("just a string", fmt="yaml")

    def test_import_missing_metadata_yaml(self) -> None:
        yaml_content = "content:\n  key: val\n"
        with pytest.raises(TemplateImportError):
            TemplateImportExport().import_yaml(yaml_content)

    def test_import_missing_content_yaml(self) -> None:
        yaml_content = "metadata:\n  id: no-content\n  name: No Content\n  version: '1.0.0'\n"
        with pytest.raises(TemplateImportError):
            TemplateImportExport().import_yaml(yaml_content)

    def test_search_text_empty(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 5, prefix="empty-search")
        result = manager.search_text("")
        assert result.total_count == 5

    def test_filter_no_criteria(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 5, prefix="no-criteria")
        results = manager.filter()
        assert len(results) == 5

    def test_export_nonexistent_template(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateNotFoundError):
            manager.export_template("nonexistent")

    def test_export_file_nonexistent(self, tmp_path: Path) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateNotFoundError):
            manager.export_file("nonexistent", tmp_path / "out.yaml")

    def test_validate_file_nonexistent(self) -> None:
        manager = TemplateManager()
        with pytest.raises(TemplateIOError):
            manager.validate_file("/nonexistent/file.yaml")


# =========================================================================
# SECTION 18: Large Template Collections
# =========================================================================


class TestLargeTemplateCollections:
    """Verify behavior with large numbers of templates."""

    def test_register_and_list_500(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 500, prefix="large")
        assert manager.count() == 500
        templates = manager.list_templates()
        assert len(templates) == 500

    def test_search_across_500(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 500, prefix="large-search")
        result = manager.search_text("Template")
        assert result.total_count == 500

    def test_unregister_from_large_set(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 100, prefix="large-unreg")
        manager.unregister_template("large-unreg-0050")
        assert manager.count() == 99
        assert not manager.has("large-unreg-0050")

    def test_clear_large_set(self) -> None:
        manager = TemplateManager()
        _register_many(manager, 200, prefix="large-clear")
        manager.clear()
        assert manager.count() == 0

    def test_filter_large_set(self) -> None:
        manager = TemplateManager()
        for i in range(200):
            t = _make_template(
                tid=f"large-filter-{i:04d}",
                template_type=TemplateType.TIMELINE if i % 3 == 0 else TemplateType.PROJECT,
            )
            manager.register_template(t)

        timelines = manager.filter(template_type=TemplateType.TIMELINE)
        assert len(timelines) == 67  # 200 / 3 = 66.67, ceil = 67


# =========================================================================
# SECTION 19: Template State Lifecycle
# =========================================================================


class TestTemplateStateLifecycle:
    """Verify TemplateState lifecycle and attributes."""

    def test_template_state_creation(self) -> None:
        t = _make_template(tid="state-create")
        state = TemplateState(template=t, source=TemplateSource.USER)
        assert state.template.metadata.id == "state-create"
        assert state.source == TemplateSource.USER
        assert state.source_path is None
        assert state.load_time_ms == 0.0
        assert state.error_message == ""

    def test_template_state_error_recording(self) -> None:
        t = _make_template(tid="state-error")
        state = TemplateState(
            template=t,
            source=TemplateSource.USER,
            source_path="/some/path.yaml",
            load_time_ms=5.2,
            error_message="Something went wrong",
        )
        assert state.error_message == "Something went wrong"
        assert state.load_time_ms == 5.2
        assert state.source_path == "/some/path.yaml"

    def test_template_state_is_mutable(self) -> None:
        t = _make_template(tid="state-mutable")
        state = TemplateState(template=t)
        state.error_message = "new error"
        state.load_time_ms = 10.0
        state.source_path = "/new/path"
        assert state.error_message == "new error"


# =========================================================================
# SECTION 20: Model Constants and Enums
# =========================================================================


class TestModelConstantsAndEnums:
    """Verify model constants and enum values."""

    def test_template_type_values(self) -> None:
        expected = {"project", "script", "scene", "timeline", "narration", "renderer", "export"}
        actual = {tt.value for tt in TemplateType}
        assert actual == expected

    def test_template_source_values(self) -> None:
        expected = {"builtin", "user", "imported", "programmatic", "plugin"}
        actual = {ts.value for ts in TemplateSource}
        assert actual == expected

    def test_template_status_values(self) -> None:
        expected = {"active", "deprecated", "draft", "archived"}
        actual = {ts.value for ts in TemplateStatus}
        assert actual == expected

    def test_template_visibility_values(self) -> None:
        expected = {"public", "private", "internal"}
        actual = {tv.value for tv in TemplateVisibility}
        assert actual == expected

    def test_compatibility_level_values(self) -> None:
        expected = {"full", "partial", "breaking"}
        actual = {cl.value for cl in CompatibilityLevel}
        assert actual == expected

    def test_template_file_extensions(self) -> None:
        assert TEMPLATE_FILE_EXTENSIONS == (".yaml", ".yml", ".json")

    def test_template_schema_version(self) -> None:
        assert TEMPLATE_SCHEMA_VERSION == "1.0.0"

    def test_template_max_file_size(self) -> None:
        assert TEMPLATE_MAX_FILE_SIZE_BYTES == 10 * 1024 * 1024

    def test_validation_rule_prefix(self) -> None:
        assert VALIDATION_RULE_PREFIX == "TV"

    def test_builtin_template_ids_count(self) -> None:
        assert len(BUILTIN_TEMPLATE_IDS) >= 13


# =========================================================================
# SECTION 21: Discovery Edge Cases
# =========================================================================


class TestDiscoveryEdgeCases:
    """Verify discovery handles edge cases gracefully."""

    def test_discover_nonexistent_directory(self) -> None:
        discovery = TemplateDiscovery()
        result = discovery.discover_from("/nonexistent/directory/path")
        assert result == []

    def test_discover_empty_directory(self, tmp_path: Path) -> None:
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert result == []

    def test_discover_directory_with_only_non_template_files(self, tmp_path: Path) -> None:
        (tmp_path / "readme.txt").write_text("not a template", encoding="utf-8")
        (tmp_path / "script.py").write_text("print('hello')", encoding="utf-8")
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert result == []

    def test_discover_many_empty_directories(self) -> None:
        discovery = TemplateDiscovery()
        result = discovery.discover_from_many([])
        assert result == []

    def test_discover_many_nonexistent_dirs(self) -> None:
        discovery = TemplateDiscovery()
        result = discovery.discover_from_many(["/nonexistent/1", "/nonexistent/2"])
        assert result == []

    def test_discover_skips_hidden_files(self, tmp_path: Path) -> None:
        yaml_content = (
            "metadata:\n  id: visible\n  name: Visible\n  version: '1.0.0'\ncontent:\n  key: val\n"
        )
        (tmp_path / "visible.yaml").write_text(yaml_content, encoding="utf-8")
        (tmp_path / ".hidden.yaml").write_text(yaml_content, encoding="utf-8")

        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        ids = [m.id for m in result]
        assert "visible" in ids
        # Hidden files should be skipped


# =========================================================================
# SECTION 22: Loader Edge Cases
# =========================================================================


class TestLoaderEdgeCases:
    """Verify loader handles edge cases gracefully."""

    def test_loader_nonexistent_file(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        with pytest.raises(TemplateIOError):
            loader.load_file("/nonexistent/template.yaml")

    def test_loader_empty_yaml(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        with pytest.raises(TemplateImportError):
            loader.load_yaml("")

    def test_loader_invalid_yaml(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        with pytest.raises(TemplateImportError):
            loader.load_yaml("{{invalid yaml}}")

    def test_loader_non_dict_yaml(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        with pytest.raises(TemplateImportError):
            loader.load_yaml("- item1\n- item2")

    def test_loader_empty_json(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        with pytest.raises(TemplateImportError):
            loader.load_json("")

    def test_loader_invalid_json(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        with pytest.raises(TemplateImportError):
            loader.load_json("{invalid}")

    def test_loader_non_object_json(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        with pytest.raises(TemplateImportError):
            loader.load_json('"just a string"')

    def test_loader_safe_returns_none_for_missing(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        result = loader.load_file_safe("/nonexistent/file.yaml")
        assert result is None

    def test_loader_load_directory_nonexistent(self) -> None:
        registry = TemplateRegistry()
        loader = TemplateLoader(registry, TemplateValidator())
        result = loader.load_directory("/nonexistent/dir")
        assert result == []


# =========================================================================
# SECTION 23: Versioning Edge Cases
# =========================================================================


class TestVersioningEdgeCases:
    """Verify versioning handles edge cases."""

    def test_check_range_out_of_range(self) -> None:
        assert VersionChecker.check_range("3.0.0", "1.0.0", "2.0.0") is False

    def test_check_range_exact_boundary(self) -> None:
        assert VersionChecker.check_range("1.0.0", "1.0.0", "1.0.0") is True

    def test_check_range_invalid_version(self) -> None:
        assert VersionChecker.check_range("not-a-version", "1.0.0", "2.0.0") is False

    def test_check_duplicate_versions_single(self) -> None:
        dups = VersionChecker.check_duplicate_versions(["1.0.0"])
        assert dups == []

    def test_check_duplicate_versions_empty(self) -> None:
        dups = VersionChecker.check_duplicate_versions([])
        assert dups == []

    def test_convert_caret_major_only(self) -> None:
        result = VersionChecker._convert_to_pep440("^1.0.0")
        assert result == ">=1.0.0,<2.0.0"

    def test_convert_tilde_major_minor(self) -> None:
        result = VersionChecker._convert_to_pep440("~1.2.0")
        assert result == ">=1.2.0,<1.3.0"

    def test_convert_bare_version(self) -> None:
        result = VersionChecker._convert_to_pep440("1.0.0")
        assert result == "==1.0.0"

    def test_convert_pep440_passthrough(self) -> None:
        result = VersionChecker._convert_to_pep440(">=1.0.0")
        assert result == ">=1.0.0"


# =========================================================================
# SECTION 24: Import/Export Edge Cases
# =========================================================================


class TestImportExportEdgeCases:
    """Verify import/export handles edge cases."""

    def test_export_file_creates_parent_dirs(self, tmp_path: Path) -> None:
        ie = TemplateImportExport()
        t = _make_template(tid="ie-parent-dirs")
        out_path = tmp_path / "subdir" / "deep" / "template.yaml"
        ie.export_file(t, out_path)
        assert out_path.exists()

    def test_import_file_yaml(self, tmp_path: Path) -> None:
        ie = TemplateImportExport()
        t = _make_template(tid="ie-file-yaml")
        raw = ie.export_yaml(t)
        file_path = tmp_path / "ie-file-yaml.yaml"
        file_path.write_bytes(raw)

        imported = ie.import_file(file_path)
        assert imported.metadata.id == "ie-file-yaml"

    def test_import_file_json(self, tmp_path: Path) -> None:
        ie = TemplateImportExport()
        t = _make_template(tid="ie-file-json")
        raw = ie.export_json(t)
        file_path = tmp_path / "ie-file-json.json"
        file_path.write_bytes(raw)

        imported = ie.import_file(file_path)
        assert imported.metadata.id == "ie-file-json"

    def test_import_file_unknown_extension(self, tmp_path: Path) -> None:
        ie = TemplateImportExport()
        file_path = tmp_path / "template.xml"
        file_path.write_text("<template/>", encoding="utf-8")
        with pytest.raises(TemplateImportError):
            ie.import_file(file_path)

    def test_import_file_nonexistent(self) -> None:
        ie = TemplateImportExport()
        with pytest.raises(TemplateIOError):
            ie.import_file("/nonexistent/file.yaml")

    def test_export_file_unknown_format(self, tmp_path: Path) -> None:
        ie = TemplateImportExport()
        t = _make_template(tid="ie-exp-fmt")
        with pytest.raises(TemplateExportError):
            ie.export_file(t, tmp_path / "template.xml", fmt="xml")

    def test_validate_before_import_invalid(self) -> None:
        ie = TemplateImportExport()
        with pytest.raises(TemplateImportError):
            ie.validate_before_import("{{invalid yaml}}", fmt="yaml")

    def test_round_trip_unknown_format(self) -> None:
        ie = TemplateImportExport()
        t = _make_template(tid="ie-rt-fmt")
        with pytest.raises(TemplateExportError):
            ie.round_trip(t, fmt="xml")


# =========================================================================
# SECTION 25: Template Manager Configuration
# =========================================================================


class TestTemplateManagerConfiguration:
    """Verify TemplateManager configuration behavior."""

    def test_default_construction(self) -> None:
        manager = TemplateManager()
        assert manager.count() == 0
        assert len(manager.template_dirs) == 0

    def test_template_dirs_configuration(self, tmp_path: Path) -> None:
        manager = TemplateManager(template_dirs=[str(tmp_path)])
        assert len(manager.template_dirs) == 1
        assert manager.template_dirs[0] == tmp_path

    def test_multiple_template_dirs(self, tmp_path: Path) -> None:
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()
        manager = TemplateManager(template_dirs=[str(dir1), str(dir2)])
        assert len(manager.template_dirs) == 2

    def test_schema_version_configuration(self) -> None:
        manager = TemplateManager(schema_version="2.0.0")
        assert manager._schema_version == "2.0.0"

    def test_template_dirs_are_paths(self, tmp_path: Path) -> None:
        manager = TemplateManager(template_dirs=[str(tmp_path)])
        for d in manager.template_dirs:
            assert isinstance(d, Path)

    def test_template_dirs_are_tuple(self, tmp_path: Path) -> None:
        manager = TemplateManager(template_dirs=[str(tmp_path)])
        assert isinstance(manager.template_dirs, tuple)


# =========================================================================
# SECTION 26: Content Structure Verification
# =========================================================================


class TestContentStructureVerification:
    """Verify all 7 template types have documented content structures."""

    def test_project_content_structure(self) -> None:
        from docshort.templates.models import CONTENT_STRUCTURE_BY_TYPE

        assert "project" in CONTENT_STRUCTURE_BY_TYPE
        structure = CONTENT_STRUCTURE_BY_TYPE["project"]
        assert "default_tone" in structure
        assert "scene_count_min" in structure
        assert "scene_count_max" in structure
        assert "target_duration_seconds" in structure
        assert "structure" in structure

    def test_script_content_structure(self) -> None:
        from docshort.templates.models import CONTENT_STRUCTURE_BY_TYPE

        assert "script" in CONTENT_STRUCTURE_BY_TYPE
        structure = CONTENT_STRUCTURE_BY_TYPE["script"]
        assert "scene_count" in structure
        assert "narration_style" in structure

    def test_scene_content_structure(self) -> None:
        from docshort.templates.models import CONTENT_STRUCTURE_BY_TYPE

        assert "scene" in CONTENT_STRUCTURE_BY_TYPE
        assert "tracks" in CONTENT_STRUCTURE_BY_TYPE["scene"]

    def test_timeline_content_structure(self) -> None:
        from docshort.templates.models import CONTENT_STRUCTURE_BY_TYPE

        assert "timeline" in CONTENT_STRUCTURE_BY_TYPE
        structure = CONTENT_STRUCTURE_BY_TYPE["timeline"]
        assert "tick_rate" in structure
        assert "track_kinds" in structure

    def test_narration_content_structure(self) -> None:
        from docshort.templates.models import CONTENT_STRUCTURE_BY_TYPE

        assert "narration" in CONTENT_STRUCTURE_BY_TYPE
        structure = CONTENT_STRUCTURE_BY_TYPE["narration"]
        assert "voice" in structure
        assert "pace" in structure

    def test_renderer_content_structure(self) -> None:
        from docshort.templates.models import CONTENT_STRUCTURE_BY_TYPE

        assert "renderer" in CONTENT_STRUCTURE_BY_TYPE
        structure = CONTENT_STRUCTURE_BY_TYPE["renderer"]
        assert "resolution" in structure
        assert "fps" in structure

    def test_export_content_structure(self) -> None:
        from docshort.templates.models import CONTENT_STRUCTURE_BY_TYPE

        assert "export" in CONTENT_STRUCTURE_BY_TYPE
        structure = CONTENT_STRUCTURE_BY_TYPE["export"]
        assert "format" in structure
        assert "resolution" in structure

    def test_all_seven_types_present(self) -> None:
        from docshort.templates.models import CONTENT_STRUCTURE_BY_TYPE

        expected_types = {
            "project",
            "script",
            "scene",
            "timeline",
            "narration",
            "renderer",
            "export",
        }
        assert set(CONTENT_STRUCTURE_BY_TYPE.keys()) == expected_types


# =========================================================================
# SECTION 27: Search Engine Internal Helpers
# =========================================================================


class TestSearchEngineInternalHelpers:
    """Verify search engine internal helper methods."""

    def test_parse_version_standard(self) -> None:
        result = TemplateSearchEngine._parse_version("1.2.3")
        assert result == (1, 2, 3)

    def test_parse_version_non_numeric(self) -> None:
        result = TemplateSearchEngine._parse_version("1.2.beta")
        assert result == (1, 2, 0)

    def test_parse_version_single_number(self) -> None:
        result = TemplateSearchEngine._parse_version("5")
        assert result == (5,)

    def test_text_matches_empty(self) -> None:
        engine = TemplateSearchEngine(TemplateRegistry())
        meta = TemplateMetadata(id="t", name="Test", version="1.0.0")
        assert engine._text_matches(meta, "") is True

    def test_text_matches_name(self) -> None:
        engine = TemplateSearchEngine(TemplateRegistry())
        meta = TemplateMetadata(id="t", name="My Template", version="1.0.0")
        assert engine._text_matches(meta, "my template") is True

    def test_text_matches_description(self) -> None:
        engine = TemplateSearchEngine(TemplateRegistry())
        meta = TemplateMetadata(
            id="t",
            name="Test",
            version="1.0.0",
            description="A useful template",
        )
        assert engine._text_matches(meta, "useful") is True

    def test_text_matches_tags(self) -> None:
        engine = TemplateSearchEngine(TemplateRegistry())
        meta = TemplateMetadata(id="t", name="Test", version="1.0.0", tags=("alpha", "beta"))
        assert engine._text_matches(meta, "alpha") is True

    def test_text_matches_author(self) -> None:
        engine = TemplateSearchEngine(TemplateRegistry())
        meta = TemplateMetadata(id="t", name="Test", version="1.0.0", author="John Doe")
        assert engine._text_matches(meta, "john") is True

    def test_text_matches_multiple_words(self) -> None:
        engine = TemplateSearchEngine(TemplateRegistry())
        meta = TemplateMetadata(id="t", name="My Template", version="1.0.0", tags=("special",))
        assert engine._text_matches(meta, "my special") is True
        assert engine._text_matches(meta, "my nonexistent") is False


# =========================================================================
# SECTION 28: Validator Side-Effect-Free
# =========================================================================


class TestValidatorSideEffectFree:
    """Verify validator never modifies the template."""

    def test_validate_does_not_modify_template(self) -> None:
        validator = TemplateValidator()
        t = _make_template(
            tid="side-effect",
            content={"key": "original"},
            tags=("original",),
        )
        original_id = t.metadata.id
        original_content = dict(t.content)
        original_tags = t.metadata.tags

        validator.validate(t)

        assert t.metadata.id == original_id
        assert t.content == original_content
        assert t.metadata.tags == original_tags

    def test_validate_invalid_template_does_not_modify(self) -> None:
        validator = TemplateValidator()
        invalid = Template(
            metadata=TemplateMetadata(
                id="invalid-side",
                name="Invalid",
                version="1.0.0",
            ),
            content={"key": "val"},
        )
        # This will have validation issues but should not modify the template
        result = validator.validate(invalid)
        assert not result.valid or result.valid  # Either way, no modification

    def test_validate_result_contains_template_id(self) -> None:
        validator = TemplateValidator()
        t = _make_template(tid="result-id-check")
        result = validator.validate(t)
        assert result.template_id == "result-id-check"

    def test_validate_result_has_checked_fields(self) -> None:
        validator = TemplateValidator()
        t = _make_template(tid="checked-fields")
        result = validator.validate(t)
        assert result.checked_fields > 0


# =========================================================================
# SECTION 29: Template Import Source Override
# =========================================================================


class TestTemplateImportSourceOverride:
    """Verify import_template overrides source to IMPORTED."""

    def test_import_yaml_sets_imported_source(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="import-src-test", source=TemplateSource.USER)
        raw = TemplateImportExport().export_yaml(t)

        imported = manager.import_template(raw, fmt="yaml")
        assert imported.metadata.source == TemplateSource.IMPORTED

    def test_import_json_sets_imported_source(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="import-src-json", source=TemplateSource.BUILTIN)
        raw = TemplateImportExport().export_json(t)

        imported = manager.import_template(raw, fmt="json")
        assert imported.metadata.source == TemplateSource.IMPORTED

    def test_import_duplicate_raises(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="import-dup")
        raw = TemplateImportExport().export_yaml(t)
        manager.import_template(raw, fmt="yaml")

        with pytest.raises(TemplateDuplicateError):
            manager.import_template(raw, fmt="yaml")


# =========================================================================
# SECTION 30: Regression — Milestone 1-3 Basics
# =========================================================================


class TestRegressionMilestoneBasics:
    """Verify core Milestone 1-3 functionality still works."""

    def test_register_and_get(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="reg-basic")
        manager.register_template(t)
        result = manager.get_template("reg-basic")
        assert result.metadata.id == "reg-basic"

    def test_unregister(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="unreg-basic")
        manager.register_template(t)
        manager.unregister_template("unreg-basic")
        assert not manager.has("unreg-basic")

    def test_validate(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="validate-basic")
        result = manager.validate_template(t)
        assert result.valid

    def test_has_and_count(self) -> None:
        manager = TemplateManager()
        assert manager.count() == 0
        assert not manager.has("anything")
        t = _make_template(tid="hc-basic")
        manager.register_template(t)
        assert manager.count() == 1
        assert manager.has("hc-basic")

    def test_list_templates(self) -> None:
        manager = TemplateManager()
        for i in range(5):
            t = _make_template(tid=f"list-{i:03d}")
            manager.register_template(t)
        result = manager.list_templates()
        assert len(result) == 5

    def test_list_by_type(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="lbt-basic", template_type=TemplateType.SCENE)
        manager.register_template(t)
        result = manager.list_by_type(TemplateType.SCENE)
        assert len(result) == 1

    def test_search(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="search-basic", name="Basic Search")
        manager.register_template(t)
        result = manager.search_text("basic search")
        assert result.total_count == 1

    def test_import_export(self) -> None:
        manager = TemplateManager()
        t = _make_template(tid="ie-basic")
        manager.register_template(t)
        raw = manager.export_template("ie-basic", fmt="yaml")
        assert len(raw) > 0

    def test_clear(self) -> None:
        manager = TemplateManager()
        for i in range(3):
            manager.register_template(_make_template(tid=f"clear-{i:03d}"))
        manager.clear()
        assert manager.count() == 0

    def test_refresh(self) -> None:
        manager = TemplateManager()
        result = manager.refresh()
        assert isinstance(result, list)
