"""Comprehensive tests for Plugin Discovery (TASK-015 Milestone 2).

Tests cover:

    - PluginDiscovery construction
    - discover() — single directory scanning
    - discover_all() — multi-directory scanning with deduplication
    - scan_directory() — low-level directory scanning
    - TOML parsing (valid and invalid)
    - Descriptor field extraction (capabilities, dependencies, tags)
    - Deterministic ordering
    - Edge cases (non-existent dirs, empty dirs, missing fields)
    - No plugin module imports during discovery
    - Architecture boundaries (forbidden imports)

Target: 80-100 tests.
"""

from __future__ import annotations

import pathlib
import textwrap

import pytest

from docshort.plugins.discovery import (
    PLUGIN_DESCRIPTOR_FILE,
    PluginDiscovery,
    _build_descriptor,
    _parse_descriptor_file,
    _parse_toml,
    _sort_descriptors,
)
from docshort.plugins.models import PluginDescriptor

# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture()
def tmp_plugin_dir(tmp_path: pathlib.Path) -> pathlib.Path:
    """Create a temporary directory with a valid plugin."""
    plugin_dir = tmp_path / "my_plugin"
    plugin_dir.mkdir()
    toml_file = plugin_dir / "plugin.toml"
    toml_file.write_text(
        textwrap.dedent("""\
            [plugin]
            id = "my-plugin"
            name = "My Plugin"
            version = "1.0.0"
            author = "Test Author"
            description = "A test plugin"
            api_version = ">=1.0.0"
            entry_point = "my_plugin:MyPluginClass"
            enabled = true
            min_python = "3.10"
            license = "MIT"
            homepage = "https://example.com"
            tags = ["test", "example"]

            [plugin.capabilities]
            types = ["llm_provider"]
        """),
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture()
def tmp_multi_plugin_dir(tmp_path: pathlib.Path) -> pathlib.Path:
    """Create a temporary directory with multiple plugins."""
    # Plugin A
    plugin_a = tmp_path / "plugin_a"
    plugin_a.mkdir()
    (plugin_a / "plugin.toml").write_text(
        textwrap.dedent("""\
            [plugin]
            id = "alpha-plugin"
            name = "Alpha Plugin"
            version = "1.0.0"
            entry_point = "plugin_a:AlphaPlugin"
        """),
        encoding="utf-8",
    )

    # Plugin B
    plugin_b = tmp_path / "plugin_b"
    plugin_b.mkdir()
    (plugin_b / "plugin.toml").write_text(
        textwrap.dedent("""\
            [plugin]
            id = "beta-plugin"
            name = "Beta Plugin"
            version = "2.0.0"
            entry_point = "plugin_b:BetaPlugin"
        """),
        encoding="utf-8",
    )

    # Plugin C (empty/minimal)
    plugin_c = tmp_path / "plugin_c"
    plugin_c.mkdir()
    (plugin_c / "plugin.toml").write_text(
        textwrap.dedent("""\
            [plugin]
            id = "gamma-plugin"
            name = "Gamma Plugin"
            version = "0.1.0"
            entry_point = "plugin_c:GammaPlugin"
        """),
        encoding="utf-8",
    )

    return tmp_path


@pytest.fixture()
def tmp_invalid_toml_dir(tmp_path: pathlib.Path) -> pathlib.Path:
    """Create a directory with invalid TOML files."""
    # Invalid TOML content
    plugin_dir = tmp_path / "bad_plugin"
    plugin_dir.mkdir()
    (plugin_dir / "plugin.toml").write_text(
        "this is not valid TOML {{{{",
        encoding="utf-8",
    )

    # Missing [plugin] section
    plugin_dir2 = tmp_path / "no_section"
    plugin_dir2.mkdir()
    (plugin_dir2 / "plugin.toml").write_text(
        'name = "No Section Plugin"\nversion = "1.0.0"\n',
        encoding="utf-8",
    )

    return tmp_path


# ============================================================================
# PluginDiscovery construction tests
# ============================================================================


class TestPluginDiscoveryConstruction:
    """Verify PluginDiscovery can be instantiated."""

    def test_creates_instance(self) -> None:
        """PluginDiscovery can be created."""
        discovery = PluginDiscovery()
        assert discovery is not None

    def test_multiple_instances_independent(self) -> None:
        """Multiple PluginDiscovery instances are independent."""
        d1 = PluginDiscovery()
        d2 = PluginDiscovery()
        assert d1 is not None
        assert d2 is not None
        assert d1 is not d2


# ============================================================================
# discover() tests
# ============================================================================


class TestPluginDiscoveryDiscover:
    """Verify discover() scans a single directory."""

    def test_discover_valid_plugin(self, tmp_plugin_dir: pathlib.Path) -> None:
        """Discover a valid plugin in a directory."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_plugin_dir)
        assert len(results) == 1
        assert results[0].plugin_id == "my-plugin"

    def test_discover_returns_descriptors(self, tmp_plugin_dir: pathlib.Path) -> None:
        """Discover returns PluginDescriptor instances."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_plugin_dir)
        assert all(isinstance(d, PluginDescriptor) for d in results)

    def test_discover_empty_directory(self, tmp_path: pathlib.Path) -> None:
        """Discover in an empty directory returns empty list."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_path)
        assert results == []

    def test_discover_nonexistent_directory(self, tmp_path: pathlib.Path) -> None:
        """Discover in a non-existent directory returns empty list."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_path / "nonexistent")
        assert results == []

    def test_discover_file_not_dir(self, tmp_path: pathlib.Path) -> None:
        """Discover on a file path (not directory) returns empty list."""
        some_file = tmp_path / "not_a_dir.txt"
        some_file.write_text("hello", encoding="utf-8")
        discovery = PluginDiscovery()
        results = discovery.discover(some_file)
        assert results == []

    def test_discover_deterministic_order(self, tmp_multi_plugin_dir: pathlib.Path) -> None:
        """Discover returns results in deterministic order."""
        discovery = PluginDiscovery()
        r1 = discovery.discover(tmp_multi_plugin_dir)
        r2 = discovery.discover(tmp_multi_plugin_dir)
        assert [d.plugin_id for d in r1] == [d.plugin_id for d in r2]

    def test_discover_sorted_by_id(self, tmp_multi_plugin_dir: pathlib.Path) -> None:
        """Discover results are sorted by plugin_id."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_multi_plugin_dir)
        ids = [d.plugin_id for d in results]
        assert ids == sorted(ids)

    def test_discover_skips_directories_without_toml(self, tmp_path: pathlib.Path) -> None:
        """Directories without plugin.toml are silently skipped."""
        (tmp_path / "no_toml_dir").mkdir()
        (tmp_path / "another_dir").mkdir()
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_path)
        assert results == []

    def test_discover_skips_files(self, tmp_path: pathlib.Path) -> None:
        """Regular files (not directories) are skipped."""
        (tmp_path / "readme.txt").write_text("hello", encoding="utf-8")
        (tmp_path / "plugin.toml").write_text(
            "[plugin]\nid='x'\nname='X'\nversion='1.0.0'\nentry_point='x:X'\n",
            encoding="utf-8",
        )
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_path)
        # Files are not directories, so the top-level plugin.toml is not a plugin directory
        assert results == []

    def test_discover_multiple_plugins_sorted(self, tmp_multi_plugin_dir: pathlib.Path) -> None:
        """Multiple plugins are sorted alphabetically by id."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_multi_plugin_dir)
        ids = [d.plugin_id for d in results]
        assert ids == ["alpha-plugin", "beta-plugin", "gamma-plugin"]

    def test_discover_invalid_toml_skipped(self, tmp_invalid_toml_dir: pathlib.Path) -> None:
        """Invalid TOML files are silently skipped."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_invalid_toml_dir)
        assert results == []


# ============================================================================
# discover_all() tests
# ============================================================================


class TestPluginDiscoveryDiscoverAll:
    """Verify discover_all() scans multiple directories."""

    def test_discover_all_multiple_dirs(self, tmp_path: pathlib.Path) -> None:
        """Discover across multiple directories."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()

        (dir1 / "plugin_a").mkdir()
        (dir1 / "plugin_a" / "plugin.toml").write_text(
            '[plugin]\nid = "a-plugin"\nname = "A"\nversion = "1.0.0"\nentry_point = "a:A"\n',
            encoding="utf-8",
        )
        (dir2 / "plugin_b").mkdir()
        (dir2 / "plugin_b" / "plugin.toml").write_text(
            '[plugin]\nid = "b-plugin"\nname = "B"\nversion = "1.0.0"\nentry_point = "b:B"\n',
            encoding="utf-8",
        )

        discovery = PluginDiscovery()
        results = discovery.discover_all([dir1, dir2])
        assert len(results) == 2
        ids = [d.plugin_id for d in results]
        assert ids == ["a-plugin", "b-plugin"]

    def test_discover_all_deduplicates(self, tmp_path: pathlib.Path) -> None:
        """Duplicate plugin IDs across directories are deduplicated (first wins)."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()

        toml_content = (
            '[plugin]\nid = "same-plugin"\nname = "Same"\n'
            'version = "1.0.0"\nentry_point = "same:Same"\n'
        )
        (dir1 / "same_plugin").mkdir()
        (dir1 / "same_plugin" / "plugin.toml").write_text(toml_content, encoding="utf-8")
        (dir2 / "same_plugin").mkdir()
        (dir2 / "same_plugin" / "plugin.toml").write_text(toml_content, encoding="utf-8")

        discovery = PluginDiscovery()
        results = discovery.discover_all([dir1, dir2])
        assert len(results) == 1

    def test_discover_all_empty_list(self, tmp_path: pathlib.Path) -> None:
        """Discover with empty paths list returns empty."""
        discovery = PluginDiscovery()
        results = discovery.discover_all([])
        assert results == []

    def test_discover_all_sorted(self, tmp_path: pathlib.Path) -> None:
        """Results are sorted by plugin_id."""
        dir1 = tmp_path / "dir1"
        dir1.mkdir()
        (dir1 / "plugin_z").mkdir()
        (dir1 / "plugin_z" / "plugin.toml").write_text(
            '[plugin]\nid = "z-plugin"\nname = "Z"\nversion = "1.0.0"\nentry_point = "z:Z"\n',
            encoding="utf-8",
        )
        (dir1 / "plugin_a").mkdir()
        (dir1 / "plugin_a" / "plugin.toml").write_text(
            '[plugin]\nid = "a-plugin"\nname = "A"\nversion = "1.0.0"\nentry_point = "a:A"\n',
            encoding="utf-8",
        )

        discovery = PluginDiscovery()
        results = discovery.discover_all([dir1])
        ids = [d.plugin_id for d in results]
        assert ids == ["a-plugin", "z-plugin"]


# ============================================================================
# scan_directory() tests
# ============================================================================


class TestPluginDiscoveryScanDirectory:
    """Verify scan_directory() at low level."""

    def test_scan_returns_list(self, tmp_plugin_dir: pathlib.Path) -> None:
        """scan_directory returns a list."""
        discovery = PluginDiscovery()
        results = discovery.scan_directory(tmp_plugin_dir)
        assert isinstance(results, list)

    def test_scan_empty_dir(self, tmp_path: pathlib.Path) -> None:
        """scan_directory on empty dir returns empty list."""
        discovery = PluginDiscovery()
        results = discovery.scan_directory(tmp_path)
        assert results == []

    def test_scan_nonexistent_dir(self, tmp_path: pathlib.Path) -> None:
        """scan_directory on nonexistent dir returns empty list."""
        discovery = PluginDiscovery()
        results = discovery.scan_directory(tmp_path / "nope")
        assert results == []


# ============================================================================
# TOML parsing tests
# ============================================================================


class TestTomlParsing:
    """Verify TOML parsing internals."""

    def test_parse_valid_toml(self) -> None:
        """_parse_toml parses valid TOML text."""
        content = '[plugin]\nid = "test"\nname = "Test"\nversion = "1.0.0"\n'
        result = _parse_toml(content)
        assert result["plugin"]["id"] == "test"

    def test_parse_invalid_toml(self) -> None:
        """_parse_toml raises on invalid TOML."""
        with pytest.raises(ValueError):
            _parse_toml("this is not {{{{ TOML")

    def test_parse_toml_missing_plugin_section(self) -> None:
        """_parse_toml returns dict without [plugin] key if missing."""
        result = _parse_toml('name = "test"\nversion = "1.0.0"\n')
        assert "plugin" not in result

    def test_parse_toml_empty(self) -> None:
        """_parse_toml parses empty string."""
        result = _parse_toml("")
        assert result == {}


# ============================================================================
# _parse_descriptor_file tests
# ============================================================================


class TestParseDescriptorFile:
    """Verify _parse_descriptor_file internal helper."""

    def test_valid_file(self, tmp_plugin_dir: pathlib.Path) -> None:
        """Parses a valid plugin.toml file."""
        toml_path = tmp_plugin_dir / "my_plugin" / "plugin.toml"
        result = _parse_descriptor_file(toml_path)
        assert result is not None
        assert result.plugin_id == "my-plugin"

    def test_nonexistent_file(self, tmp_path: pathlib.Path) -> None:
        """Returns None for non-existent file."""
        result = _parse_descriptor_file(tmp_path / "nope.toml")
        assert result is None

    def test_invalid_toml_file(self, tmp_path: pathlib.Path) -> None:
        """Returns None for invalid TOML content."""
        bad_file = tmp_path / "bad.toml"
        bad_file.write_text("{{{{ invalid TOML", encoding="utf-8")
        result = _parse_descriptor_file(bad_file)
        assert result is None

    def test_missing_plugin_section(self, tmp_path: pathlib.Path) -> None:
        """Returns None when [plugin] section is missing."""
        no_section = tmp_path / "no_section.toml"
        no_section.write_text('name = "test"\nversion = "1.0.0"\n', encoding="utf-8")
        result = _parse_descriptor_file(no_section)
        assert result is None


# ============================================================================
# _build_descriptor tests
# ============================================================================


class TestBuildDescriptor:
    """Verify _build_descriptor internal helper."""

    def test_minimal_section(self) -> None:
        """Builds descriptor from minimal section."""
        section = {
            "id": "test",
            "name": "Test",
            "version": "1.0.0",
            "entry_point": "test:Test",
        }
        desc = _build_descriptor(section)
        assert desc.plugin_id == "test"
        assert desc.name == "Test"
        assert desc.version == "1.0.0"
        assert desc.entry_point == "test:Test"
        assert desc.enabled is True
        assert desc.api_version == ">=1.0.0"

    def test_missing_fields_get_defaults(self) -> None:
        """Missing fields get empty string defaults."""
        section = {
            "id": "test",
            "name": "Test",
            "version": "1.0.0",
            "entry_point": "test:Test",
        }
        desc = _build_descriptor(section)
        assert desc.author == ""
        assert desc.description == ""
        assert desc.license == ""
        assert desc.homepage == ""
        assert desc.min_python == "3.10"

    def test_capabilities_types_list(self) -> None:
        """Capabilities from [plugin.capabilities] types list."""
        section = {
            "id": "test",
            "name": "Test",
            "version": "1.0.0",
            "entry_point": "test:Test",
            "capabilities": {"types": ["llm_provider", "tts_provider"]},
        }
        desc = _build_descriptor(section)
        assert desc.capabilities == ("llm_provider", "tts_provider")

    def test_capabilities_as_list(self) -> None:
        """Capabilities as a simple list (legacy format)."""
        section = {
            "id": "test",
            "name": "Test",
            "version": "1.0.0",
            "entry_point": "test:Test",
            "capabilities": ["llm_provider"],
        }
        desc = _build_descriptor(section)
        assert desc.capabilities == ("llm_provider",)

    def test_dependencies_as_string_list(self) -> None:
        """Dependencies as list of strings."""
        section = {
            "id": "test",
            "name": "Test",
            "version": "1.0.0",
            "entry_point": "test:Test",
            "dependencies": ["dep-a", "dep-b"],
        }
        desc = _build_descriptor(section)
        assert desc.dependencies == ("dep-a", "dep-b")

    def test_dependencies_as_table_list(self) -> None:
        """Dependencies as list of tables with 'id' key."""
        section = {
            "id": "test",
            "name": "Test",
            "version": "1.0.0",
            "entry_point": "test:Test",
            "dependencies": [{"id": "dep-a"}, {"id": "dep-b"}],
        }
        desc = _build_descriptor(section)
        assert desc.dependencies == ("dep-a", "dep-b")

    def test_dependencies_mixed_format(self) -> None:
        """Dependencies with mixed string and table format."""
        section = {
            "id": "test",
            "name": "Test",
            "version": "1.0.0",
            "entry_point": "test:Test",
            "dependencies": ["dep-a", {"id": "dep-b"}],
        }
        desc = _build_descriptor(section)
        assert desc.dependencies == ("dep-a", "dep-b")

    def test_tags(self) -> None:
        """Tags are parsed as tuple of strings."""
        section = {
            "id": "test",
            "name": "Test",
            "version": "1.0.0",
            "entry_point": "test:Test",
            "tags": ["llm", "provider"],
        }
        desc = _build_descriptor(section)
        assert desc.tags == ("llm", "provider")

    def test_non_string_fields_get_defaults(self) -> None:
        """Non-string field values get empty string defaults."""
        section = {
            "id": 123,  # Not a string
            "name": True,  # Not a string
            "version": None,  # None
            "entry_point": ["list"],  # List
        }
        desc = _build_descriptor(section)
        assert desc.plugin_id == ""
        assert desc.name == ""
        assert desc.version == ""
        assert desc.entry_point == ""


# ============================================================================
# _sort_descriptors tests
# ============================================================================


class TestSortDescriptors:
    """Verify deterministic sorting."""

    def test_sort_by_id(self) -> None:
        """Descriptors sorted by plugin_id."""
        d1 = PluginDescriptor(plugin_id="z-plugin", version="1.0.0", name="Z", entry_point="z:Z")
        d2 = PluginDescriptor(plugin_id="a-plugin", version="1.0.0", name="A", entry_point="a:A")
        result = _sort_descriptors([d1, d2])
        assert [d.plugin_id for d in result] == ["a-plugin", "z-plugin"]

    def test_sort_by_version_when_ids_equal(self) -> None:
        """Descriptors with same id sorted by version."""
        d1 = PluginDescriptor(plugin_id="p", version="2.0.0", name="P2", entry_point="p:P2")
        d2 = PluginDescriptor(plugin_id="p", version="1.0.0", name="P1", entry_point="p:P1")
        result = _sort_descriptors([d1, d2])
        assert [d.version for d in result] == ["1.0.0", "2.0.0"]

    def test_sort_empty_list(self) -> None:
        """Sorting empty list returns empty list."""
        assert _sort_descriptors([]) == []

    def test_sort_single(self) -> None:
        """Sorting single item returns same item."""
        d = PluginDescriptor(plugin_id="x", version="1.0.0", name="X", entry_point="x:X")
        result = _sort_descriptors([d])
        assert len(result) == 1


# ============================================================================
# Integration: full round-trip
# ============================================================================


class TestDiscoveryIntegration:
    """Integration tests for the full discovery flow."""

    def test_full_round_trip(self, tmp_multi_plugin_dir: pathlib.Path) -> None:
        """Discover multiple plugins and verify metadata."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_multi_plugin_dir)

        assert len(results) == 3

        # Check first plugin
        alpha = results[0]
        assert alpha.plugin_id == "alpha-plugin"
        assert alpha.name == "Alpha Plugin"
        assert alpha.version == "1.0.0"
        assert alpha.entry_point == "plugin_a:AlphaPlugin"

        # Check second plugin
        beta = results[1]
        assert beta.plugin_id == "beta-plugin"
        assert beta.name == "Beta Plugin"
        assert beta.version == "2.0.0"

        # Check third plugin
        gamma = results[2]
        assert gamma.plugin_id == "gamma-plugin"
        assert gamma.name == "Gamma Plugin"
        assert gamma.version == "0.1.0"

    def test_descriptor_to_metadata(self, tmp_plugin_dir: pathlib.Path) -> None:
        """Discovered descriptors can be converted to metadata."""
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_plugin_dir)
        assert len(results) == 1

        metadata = results[0].to_metadata()
        assert metadata.id == "my-plugin"
        assert metadata.name == "My Plugin"
        assert metadata.version == "1.0.0"
        assert metadata.entry_point == "my_plugin:MyPluginClass"
        assert metadata.author == "Test Author"
        assert metadata.description == "A test plugin"
        assert metadata.api_version == ">=1.0.0"
        assert metadata.enabled is True
        assert metadata.min_python == "3.10"
        assert metadata.license == "MIT"
        assert metadata.homepage == "https://example.com"
        assert metadata.tags == ("test", "example")
        assert metadata.capabilities == ("llm_provider",)

    def test_discovery_idempotent(self, tmp_multi_plugin_dir: pathlib.Path) -> None:
        """Calling discover() multiple times returns same results."""
        discovery = PluginDiscovery()
        r1 = discovery.discover(tmp_multi_plugin_dir)
        r2 = discovery.discover(tmp_multi_plugin_dir)
        r3 = discovery.discover(tmp_multi_plugin_dir)

        assert [d.plugin_id for d in r1] == [d.plugin_id for d in r2]
        assert [d.plugin_id for d in r2] == [d.plugin_id for d in r3]

    def test_discovery_with_complex_toml(self, tmp_path: pathlib.Path) -> None:
        """Discovery handles complex TOML with all fields."""
        plugin_dir = tmp_path / "complex_plugin"
        plugin_dir.mkdir()
        (plugin_dir / "plugin.toml").write_text(
            textwrap.dedent("""\
                [plugin]
                id = "complex-plugin"
                name = "Complex Plugin"
                version = "3.2.1"
                author = "Jane Doe <jane@example.com>"
                description = "A complex plugin with all fields"
                api_version = ">=2.0.0"
                entry_point = "complex.plugin:ComplexPlugin"
                enabled = false
                min_python = "3.11"
                license = "Apache-2.0"
                homepage = "https://github.com/example/complex"
                tags = ["complex", "full", "featured"]

                [plugin.capabilities]
                types = ["llm_provider", "tts_provider", "validator"]

                [[plugin.dependencies]]
                id = "base-plugin"
                version = ">=1.0.0"

                [[plugin.dependencies]]
                id = "helper-plugin"
                version = ">=0.5.0"
            """),
            encoding="utf-8",
        )
        discovery = PluginDiscovery()
        results = discovery.discover(tmp_path)
        assert len(results) == 1

        desc = results[0]
        assert desc.plugin_id == "complex-plugin"
        assert desc.name == "Complex Plugin"
        assert desc.version == "3.2.1"
        assert desc.author == "Jane Doe <jane@example.com>"
        assert desc.description == "A complex plugin with all fields"
        assert desc.api_version == ">=2.0.0"
        assert desc.entry_point == "complex.plugin:ComplexPlugin"
        assert desc.enabled is False
        assert desc.min_python == "3.11"
        assert desc.license == "Apache-2.0"
        assert desc.homepage == "https://github.com/example/complex"
        assert desc.tags == ("complex", "full", "featured")
        assert desc.capabilities == ("llm_provider", "tts_provider", "validator")
        assert desc.dependencies == ("base-plugin", "helper-plugin")


# ============================================================================
# Constants tests
# ============================================================================


class TestConstants:
    """Verify module constants."""

    def test_plugin_descriptor_filename(self) -> None:
        """PLUGIN_DESCRIPTOR_FILE is 'plugin.toml'."""
        assert PLUGIN_DESCRIPTOR_FILE == "plugin.toml"


# ============================================================================
# Architecture boundary tests
# ============================================================================


class TestArchitectureBoundaries:
    """Verify architecture boundaries are maintained."""

    def test_no_forbidden_imports_in_discovery(self) -> None:
        """discovery.py must not import any forbidden module."""
        import ast

        discovery_file = (
            pathlib.Path(__file__).resolve().parent.parent / "docshort" / "plugins" / "discovery.py"
        )
        tree = ast.parse(discovery_file.read_text(encoding="utf-8"))
        forbidden_imports = {
            "docshort.script_generator",
            "docshort.ai_director",
            "docshort.renderer",
            "docshort.narration",
            "docshort.validate",
            "docshort.timeline_generator",
            "docshort.workflow",
            "docshort.planner",
            "docshort.cache",
            "docshort.project_manager",
            "docshort.cli",
        }
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
        for forbidden in forbidden_imports:
            assert forbidden not in imported_modules, (
                f"discovery.py imports forbidden module: {forbidden}"
            )

    def test_no_direct_imports_in_discovery(self) -> None:
        """discovery.py does not import plugin modules."""
        import ast

        discovery_file = (
            pathlib.Path(__file__).resolve().parent.parent / "docshort" / "plugins" / "discovery.py"
        )
        tree = ast.parse(discovery_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                # Should not import from any domain-specific module
                assert not node.module.startswith("docshort.script_generator")
                assert not node.module.startswith("docshort.ai_director")
                assert not node.module.startswith("docshort.renderer")
