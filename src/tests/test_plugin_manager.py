"""Comprehensive tests for Plugin Manager (TASK-015 Milestone 1).

Tests cover:

    - PluginManager construction
    - register() (success, validation, duplicate prevention)
    - unregister() (success, idempotent)
    - get() (success, not found)
    - list_plugins() (deterministic ordering)
    - statistics()
    - clear()
    - contains()
    - count()
    - registrations()
    - list_by_status()
    - validate_registration()
    - Deterministic ordering
    - Architecture boundaries (forbidden imports, AST analysis)
    - Public API (__all__)
    - Edge cases

Target: 55-65 tests.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

from docshort.plugins import (
    PluginManager,
    PluginManagerError,
    PluginMetadata,
    PluginRegistration,
    PluginRegistrationError,
    PluginState,
    PluginStateError,
    PluginStatistics,
    PluginStatus,
    PluginValidationError,
)

# ============================================================================
# Constants
# ============================================================================

PLUGINS_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "plugins"

FORBIDDEN_IMPORTS: tuple[str, ...] = (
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
)


# ============================================================================
# Helpers
# ============================================================================


def _valid_metadata(plugin_id: str = "test-plugin", **overrides: object) -> PluginMetadata:
    """Create a valid PluginMetadata with optional overrides."""
    defaults: dict[str, object] = {
        "id": plugin_id,
        "name": f"Plugin {plugin_id}",
        "version": "1.0.0",
        "entry_point": "test_module:TestPlugin",
    }
    defaults.update(overrides)
    return PluginMetadata(**defaults)  # type: ignore[arg-type]


def _make_manager(*plugin_ids: str) -> PluginManager:
    """Create a PluginManager with the given plugin IDs."""
    manager = PluginManager()
    for pid in plugin_ids:
        manager.register(_valid_metadata(plugin_id=pid))
    return manager


def _unsafe_metadata(**overrides: object) -> PluginMetadata:
    """Create a PluginMetadata bypassing __post_init__ validation.

    Used to test validation at the manager level with metadata that
    would fail dataclass-level checks.
    """
    defaults: dict[str, object] = {
        "id": "test-plugin",
        "name": "Test Plugin",
        "version": "1.0.0",
        "entry_point": "test_module:TestPlugin",
        "author": "",
        "description": "",
        "api_version": ">=1.0.0",
        "capabilities": (),
        "dependencies": (),
        "enabled": True,
        "min_python": "3.10",
        "license": "",
        "homepage": "",
        "tags": (),
        "metadata": None,
    }
    defaults.update(overrides)
    m = object.__new__(PluginMetadata)
    for key, val in defaults.items():
        object.__setattr__(m, key, val)
    return m


# ============================================================================
# Construction tests
# ============================================================================


class TestPluginManagerConstruction:
    """Tests for PluginManager construction."""

    def test_empty_manager(self) -> None:
        """New manager is empty."""
        m = PluginManager()
        assert m.count() == 0
        assert m.list_plugins() == []
        assert m.statistics().total_plugins == 0

    def test_no_shared_state(self) -> None:
        """Two managers are independent."""
        m1 = PluginManager()
        m2 = PluginManager()
        m1.register(_valid_metadata(plugin_id="a"))
        assert m1.count() == 1
        assert m2.count() == 0

    def test_no_class_level_state(self) -> None:
        """PluginManager has no class-level state."""
        assert not hasattr(PluginManager, "_registry")


# ============================================================================
# register() tests
# ============================================================================


class TestPluginManagerRegister:
    """Tests for PluginManager.register()."""

    def test_register_single(self) -> None:
        """Register a single plugin."""
        m = PluginManager()
        state = m.register(_valid_metadata(plugin_id="a"))
        assert state.metadata.id == "a"
        assert state.status == PluginStatus.DISCOVERED
        assert m.count() == 1

    def test_register_multiple(self) -> None:
        """Register multiple plugins."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="a"))
        m.register(_valid_metadata(plugin_id="b"))
        m.register(_valid_metadata(plugin_id="c"))
        assert m.count() == 3

    def test_register_duplicate_raises(self) -> None:
        """Registering a duplicate ID raises PluginRegistrationError."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="a"))
        with pytest.raises(PluginRegistrationError, match="already registered"):
            m.register(_valid_metadata(plugin_id="a"))

    def test_register_duplicate_includes_plugin_id(self) -> None:
        """Duplicate error includes the plugin_id."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="my-plugin"))
        with pytest.raises(PluginRegistrationError) as exc_info:
            m.register(_valid_metadata(plugin_id="my-plugin"))
        assert exc_info.value.plugin_id == "my-plugin"

    def test_register_returns_plugin_state(self) -> None:
        """register() returns a PluginState."""
        m = PluginManager()
        state = m.register(_valid_metadata(plugin_id="a"))
        assert isinstance(state, PluginState)
        assert state.metadata.id == "a"

    def test_register_invalid_metadata(self) -> None:
        """Invalid metadata raises PluginValidationError."""
        m = PluginManager()
        with pytest.raises(PluginValidationError):
            m.register(_unsafe_metadata(id="", name="", version="", entry_point=""))

    def test_register_invalid_id(self) -> None:
        """Invalid ID format raises PluginValidationError."""
        m = PluginManager()
        with pytest.raises(PluginValidationError):
            m.register(_valid_metadata(plugin_id="INVALID"))

    def test_register_invalid_version(self) -> None:
        """Invalid version format raises PluginValidationError."""
        m = PluginManager()
        with pytest.raises(PluginValidationError):
            m.register(_valid_metadata(version="1.0"))

    def test_register_preserves_metadata(self) -> None:
        """register() preserves all metadata fields."""
        m = PluginManager()
        meta = _valid_metadata(
            plugin_id="a",
            author="Author",
            description="Desc",
            capabilities=("llm",),
        )
        state = m.register(meta)
        assert state.metadata.author == "Author"
        assert state.metadata.description == "Desc"
        assert state.metadata.capabilities == ("llm",)


# ============================================================================
# unregister() tests
# ============================================================================


class TestPluginManagerUnregister:
    """Tests for PluginManager.unregister()."""

    def test_unregister_existing(self) -> None:
        """Unregister an existing plugin."""
        m = _make_manager("a", "b")
        m.unregister("a")
        assert m.count() == 1
        assert not m.contains("a")
        assert m.contains("b")

    def test_unregister_nonexistent_noop(self) -> None:
        """Unregistering a nonexistent plugin is a no-op."""
        m = _make_manager("a")
        m.unregister("nonexistent")
        assert m.count() == 1

    def test_unregister_empty_manager(self) -> None:
        """Unregistering from an empty manager is a no-op."""
        m = PluginManager()
        m.unregister("nonexistent")
        assert m.count() == 0

    def test_unregister_removes_from_list(self) -> None:
        """Unregistered plugin is removed from list_plugins()."""
        m = _make_manager("a", "b", "c")
        m.unregister("b")
        plugins = m.list_plugins()
        ids = [p.metadata.id for p in plugins]
        assert ids == ["a", "c"]


# ============================================================================
# get() tests
# ============================================================================


class TestPluginManagerGet:
    """Tests for PluginManager.get()."""

    def test_get_existing(self) -> None:
        """Get an existing plugin."""
        m = _make_manager("a")
        state = m.get("a")
        assert state.metadata.id == "a"

    def test_get_not_found(self) -> None:
        """Get a nonexistent plugin raises PluginStateError."""
        m = _make_manager("a")
        with pytest.raises(PluginStateError, match="not registered"):
            m.get("nonexistent")

    def test_get_not_found_includes_plugin_id(self) -> None:
        """Get error includes the plugin_id."""
        m = PluginManager()
        with pytest.raises(PluginStateError) as exc_info:
            m.get("missing")
        assert exc_info.value.plugin_id == "missing"

    def test_get_returns_same_object(self) -> None:
        """Multiple get() calls return the same object."""
        m = _make_manager("a")
        s1 = m.get("a")
        s2 = m.get("a")
        assert s1 is s2


# ============================================================================
# list_plugins() tests
# ============================================================================


class TestPluginManagerListPlugins:
    """Tests for PluginManager.list_plugins()."""

    def test_empty(self) -> None:
        """Empty manager returns empty list."""
        m = PluginManager()
        assert m.list_plugins() == []

    def test_deterministic_ordering(self) -> None:
        """Results are sorted by plugin ID."""
        m = _make_manager("c", "a", "b")
        plugins = m.list_plugins()
        ids = [p.metadata.id for p in plugins]
        assert ids == ["a", "b", "c"]

    def test_deterministic_ordering_repeated(self) -> None:
        """Multiple calls produce the same order."""
        m = _make_manager("z", "m", "a")
        ids1 = [p.metadata.id for p in m.list_plugins()]
        ids2 = [p.metadata.id for p in m.list_plugins()]
        assert ids1 == ids2


# ============================================================================
# statistics() tests
# ============================================================================


class TestPluginManagerStatistics:
    """Tests for PluginManager.statistics()."""

    def test_empty(self) -> None:
        """Empty manager returns zero statistics."""
        m = PluginManager()
        s = m.statistics()
        assert s.total_plugins == 0

    def test_with_plugins(self) -> None:
        """Statistics reflect registered plugins."""
        m = _make_manager("a", "b")
        s = m.statistics()
        assert s.total_plugins == 2
        assert s.enabled_count == 2
        assert s.by_status == {"discovered": 2}

    def test_returns_frozen(self) -> None:
        """statistics() returns a frozen PluginStatistics."""
        m = _make_manager("a")
        s = m.statistics()
        assert isinstance(s, PluginStatistics)
        with pytest.raises(AttributeError):
            s.total_plugins = 5  # type: ignore[misc]


# ============================================================================
# clear() tests
# ============================================================================


class TestPluginManagerClear:
    """Tests for PluginManager.clear()."""

    def test_clear_nonempty(self) -> None:
        """Clear removes all plugins."""
        m = _make_manager("a", "b", "c")
        m.clear()
        assert m.count() == 0
        assert m.list_plugins() == []

    def test_clear_empty(self) -> None:
        """Clear on empty manager is a no-op."""
        m = PluginManager()
        m.clear()
        assert m.count() == 0

    def test_can_register_after_clear(self) -> None:
        """Can register new plugins after clear."""
        m = _make_manager("a")
        m.clear()
        m.register(_valid_metadata(plugin_id="b"))
        assert m.count() == 1
        assert m.contains("b")


# ============================================================================
# contains() tests
# ============================================================================


class TestPluginManagerContains:
    """Tests for PluginManager.contains()."""

    def test_contains_existing(self) -> None:
        """contains() returns True for existing plugin."""
        m = _make_manager("a")
        assert m.contains("a") is True

    def test_contains_nonexistent(self) -> None:
        """contains() returns False for nonexistent plugin."""
        m = _make_manager("a")
        assert m.contains("nonexistent") is False

    def test_contains_after_unregister(self) -> None:
        """contains() returns False after unregister."""
        m = _make_manager("a")
        m.unregister("a")
        assert m.contains("a") is False


# ============================================================================
# count() tests
# ============================================================================


class TestPluginManagerCount:
    """Tests for PluginManager.count()."""

    def test_empty(self) -> None:
        """Empty manager has count 0."""
        m = PluginManager()
        assert m.count() == 0

    def test_after_register(self) -> None:
        """Count increases after register."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="a"))
        assert m.count() == 1
        m.register(_valid_metadata(plugin_id="b"))
        assert m.count() == 2

    def test_after_unregister(self) -> None:
        """Count decreases after unregister."""
        m = _make_manager("a", "b")
        m.unregister("a")
        assert m.count() == 1


# ============================================================================
# registrations() tests
# ============================================================================


class TestPluginManagerRegistrations:
    """Tests for PluginManager.registrations()."""

    def test_empty(self) -> None:
        """Empty manager returns empty list."""
        m = PluginManager()
        assert m.registrations() == []

    def test_returns_frozen_snapshots(self) -> None:
        """registrations() returns PluginRegistration objects."""
        m = _make_manager("a")
        regs = m.registrations()
        assert len(regs) == 1
        assert regs[0].metadata.id == "a"

    def test_deterministic_ordering(self) -> None:
        """Results are sorted by plugin ID."""
        m = _make_manager("c", "a", "b")
        regs = m.registrations()
        ids = [reg.metadata.id for reg in regs]
        assert ids == ["a", "b", "c"]


# ============================================================================
# list_by_status() tests
# ============================================================================


class TestPluginManagerListByStatus:
    """Tests for PluginManager.list_by_status()."""

    def test_empty(self) -> None:
        """Empty manager returns empty list."""
        m = PluginManager()
        assert m.list_by_status(PluginStatus.DISCOVERED) == []

    def test_filters_by_status(self) -> None:
        """Filters plugins by status."""
        m = _make_manager("a", "b", "c")
        m.get("a").status = PluginStatus.LOADED
        m.get("b").status = PluginStatus.DISCOVERED
        m.get("c").status = PluginStatus.LOADED
        discovered = m.list_by_status(PluginStatus.DISCOVERED)
        loaded = m.list_by_status(PluginStatus.LOADED)
        assert len(discovered) == 1
        assert discovered[0].metadata.id == "b"
        assert len(loaded) == 2
        loaded_ids = [p.metadata.id for p in loaded]
        assert loaded_ids == ["a", "c"]

    def test_sorted_results(self) -> None:
        """Results are sorted by plugin ID."""
        m = _make_manager("c", "a", "b")
        m.get("c").status = PluginStatus.LOADED
        m.get("a").status = PluginStatus.LOADED
        m.get("b").status = PluginStatus.LOADED
        loaded = m.list_by_status(PluginStatus.LOADED)
        ids = [p.metadata.id for p in loaded]
        assert ids == ["a", "b", "c"]


# ============================================================================
# validate_registration() tests
# ============================================================================


class TestPluginManagerValidateRegistration:
    """Tests for PluginManager.validate_registration()."""

    def test_valid_registration(self) -> None:
        """Valid registration passes validation."""
        m = _make_manager("a")
        reg = m.registrations()[0]
        m.validate_registration(reg)  # Should not raise

    def test_invalid_registration(self) -> None:
        """Invalid registration raises PluginValidationError."""
        m = PluginManager()
        bad_metadata = _unsafe_metadata(id="", name="", version="", entry_point="")
        reg = PluginRegistration(metadata=bad_metadata)
        with pytest.raises(PluginValidationError):
            m.validate_registration(reg)

    def test_error_message_with_wrong_status(self) -> None:
        """error_message with non-error status raises PluginValidationError."""
        from docshort.plugins.models import PluginRegistration

        m = PluginManager()
        meta = _valid_metadata(plugin_id="a")
        reg = PluginRegistration(
            metadata=meta,
            status=PluginStatus.LOADED,
            error_message="should not have error",
        )
        with pytest.raises(PluginValidationError, match="error_message"):
            m.validate_registration(reg)


# ============================================================================
# Exception hierarchy tests
# ============================================================================


class TestExceptionHierarchy:
    """Verify exception hierarchy is correct."""

    def test_plugin_manager_error_is_base(self) -> None:
        """PluginManagerError inherits from Exception."""
        assert issubclass(PluginManagerError, Exception)

    def test_validation_error_inherits(self) -> None:
        """PluginValidationError inherits from PluginManagerError."""
        assert issubclass(PluginValidationError, PluginManagerError)

    def test_registration_error_inherits(self) -> None:
        """PluginRegistrationError inherits from PluginManagerError."""
        assert issubclass(PluginRegistrationError, PluginManagerError)

    def test_load_error_inherits(self) -> None:
        """PluginLoadError inherits from PluginManagerError."""
        from docshort.plugins import PluginLoadError

        assert issubclass(PluginLoadError, PluginManagerError)

    def test_state_error_inherits(self) -> None:
        """PluginStateError inherits from PluginManagerError."""
        assert issubclass(PluginStateError, PluginManagerError)

    def test_catch_all_with_base(self) -> None:
        """All plugin errors are catchable with PluginManagerError."""
        from docshort.plugins import PluginLoadError

        errors = [
            PluginValidationError("v"),
            PluginRegistrationError("r"),
            PluginLoadError("l"),
            PluginStateError("s"),
        ]
        for err in errors:
            with pytest.raises(PluginManagerError):
                raise err

    def test_plugin_manager_error_attributes(self) -> None:
        """PluginManagerError has message and plugin_id attributes."""
        err = PluginManagerError("test message", plugin_id="my-plugin")
        assert str(err) == "test message"
        assert err.plugin_id == "my-plugin"

    def test_plugin_manager_error_no_plugin_id(self) -> None:
        """PluginManagerError works without plugin_id."""
        err = PluginManagerError("test message")
        assert err.plugin_id is None

    def test_validation_error_field_attribute(self) -> None:
        """PluginValidationError has field attribute."""
        err = PluginValidationError("bad field", field="name")
        assert err.field == "name"

    def test_load_error_entry_point_attribute(self) -> None:
        """PluginLoadError has entry_point attribute."""
        from docshort.plugins import PluginLoadError

        err = PluginLoadError("load failed", entry_point="mod:Cls")
        assert err.entry_point == "mod:Cls"

    def test_state_error_attributes(self) -> None:
        """PluginStateError has current_state and target_state."""
        err = PluginStateError(
            "bad transition",
            current_state="loaded",
            target_state="unloaded",
        )
        assert err.current_state == "loaded"
        assert err.target_state == "unloaded"


# ============================================================================
# Architecture boundary tests
# ============================================================================


class TestArchitectureBoundaries:
    """Verify architecture rules via AST analysis."""

    def _check_forbidden_imports(self, filename: str) -> None:
        """Check that a source file has no forbidden imports."""
        source_file = PLUGINS_DIR / filename
        tree = ast.parse(source_file.read_text())
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
        for forbidden in FORBIDDEN_IMPORTS:
            assert forbidden not in imported_modules, (
                f"{filename} imports forbidden module: {forbidden}"
            )

    def test_no_forbidden_imports_in_manager(self) -> None:
        """manager.py must not import any forbidden module."""
        self._check_forbidden_imports("manager.py")

    def test_no_forbidden_imports_in_registry(self) -> None:
        """registry.py must not import any forbidden module."""
        self._check_forbidden_imports("registry.py")

    def test_no_forbidden_imports_in_models(self) -> None:
        """models.py must not import any forbidden module."""
        self._check_forbidden_imports("models.py")

    def test_no_forbidden_imports_in_exceptions(self) -> None:
        """exceptions.py must not import any forbidden module."""
        self._check_forbidden_imports("exceptions.py")

    def test_no_forbidden_imports_in_validator(self) -> None:
        """validator.py must not import any forbidden module."""
        self._check_forbidden_imports("validator.py")

    def test_no_forbidden_imports_in_init(self) -> None:
        """__init__.py must not import any forbidden module."""
        self._check_forbidden_imports("__init__.py")

    def test_no_forbidden_imports_in_capability_registry(self) -> None:
        """capability_registry.py must not import any forbidden module."""
        self._check_forbidden_imports("capability_registry.py")

    def test_no_forbidden_imports_in_dependency_resolver(self) -> None:
        """dependency_resolver.py must not import any forbidden module."""
        self._check_forbidden_imports("dependency_resolver.py")

    def test_no_importlib_in_plugins(self) -> None:
        """No importlib usage in plugins source files except loader.py.

        ``loader.py`` is the designated module for importlib-based
        plugin loading.  All other plugins modules must NOT use importlib.
        """
        # loader.py is the designated module for importlib-based loading
        allowed_files = {"loader.py"}
        for source_file in PLUGINS_DIR.glob("*.py"):
            if source_file.name in allowed_files:
                continue
            tree = ast.parse(source_file.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert "importlib" not in alias.name, f"{source_file.name} uses importlib"
                elif (
                    isinstance(node, ast.ImportFrom) and node.module and "importlib" in node.module
                ):
                    pytest.fail(f"{source_file.name} uses importlib")

    def test_no_singleton_in_manager(self) -> None:
        """PluginManager has no class-level state (no singleton)."""
        source_file = PLUGINS_DIR / "manager.py"
        tree = ast.parse(source_file.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == "PluginManager":
                # Check for class-level assignments (excluding methods)
                for item in node.body:
                    if isinstance(item, ast.Assign):
                        for target in item.targets:
                            if isinstance(target, ast.Name):
                                assert target.id.startswith("_"), (
                                    f"PluginManager has non-private class attribute: {target.id}"
                                )


# ============================================================================
# Public API tests
# ============================================================================


class TestPublicAPI:
    """Verify public API (__all__) is complete and importable."""

    def test_all_sorted(self) -> None:
        """__all__ is alphabetically sorted."""
        from docshort.plugins import __all__ as all_exports

        assert list(all_exports) == sorted(all_exports)

    def test_all_contains_core_classes(self) -> None:
        """__all__ contains all core classes."""
        from docshort.plugins import __all__ as all_exports

        for name in [
            "PluginManager",
            "PluginRegistry",
        ]:
            assert name in all_exports

    def test_all_contains_models(self) -> None:
        """__all__ contains all model types."""
        from docshort.plugins import __all__ as all_exports

        for name in [
            "PluginCapability",
            "PluginCapabilityType",
            "PluginDescriptor",
            "PluginMetadata",
            "PluginRegistration",
            "PluginState",
            "PluginStatistics",
            "PluginStatus",
        ]:
            assert name in all_exports

    def test_all_contains_exceptions(self) -> None:
        """__all__ contains all exception types."""
        from docshort.plugins import __all__ as all_exports

        for name in [
            "PluginLoadError",
            "PluginManagerError",
            "PluginRegistrationError",
            "PluginStateError",
            "PluginValidationError",
            "PluginDependencyError",
            "PluginCompatibilityError",
            "PluginIsolationError",
        ]:
            assert name in all_exports

    def test_all_contains_validators(self) -> None:
        """__all__ contains all validation functions."""
        from docshort.plugins import __all__ as all_exports

        for name in [
            "validate_plugin_descriptor",
            "validate_plugin_metadata",
            "validate_plugin_registration",
        ]:
            assert name in all_exports

    def test_all_importable(self) -> None:
        """All items in __all__ are importable."""
        import docshort.plugins as pkg
        from docshort.plugins import __all__ as all_exports

        for name in all_exports:
            assert hasattr(pkg, name), f"Cannot import: {name}"

    def test_manager_api_methods(self) -> None:
        """PluginManager has all required public API methods."""
        m = PluginManager()
        required_methods = [
            "register",
            "unregister",
            "get",
            "list_plugins",
            "statistics",
            "clear",
            "contains",
            "count",
            "registrations",
            "list_by_status",
            "validate_registration",
            "get_by_capability",
            "register_capabilities",
            "resolve_dependencies",
            "check_compatibility",
            "initialize",
            "shutdown",
        ]
        for method_name in required_methods:
            assert hasattr(m, method_name), f"Missing method: {method_name}"
            assert callable(getattr(m, method_name)), f"Not callable: {method_name}"


# ============================================================================
# Edge cases
# ============================================================================


class TestEdgeCases:
    """Edge case tests for PluginManager."""

    def test_register_unregister_re_register(self) -> None:
        """Can re-register after unregister."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="a"))
        m.unregister("a")
        m.register(_valid_metadata(plugin_id="a"))
        assert m.count() == 1
        assert m.contains("a")

    def test_many_plugins(self) -> None:
        """Manager handles many plugins."""
        m = PluginManager()
        for i in range(100):
            m.register(_valid_metadata(plugin_id=f"plugin-{i:03d}"))
        assert m.count() == 100
        plugins = m.list_plugins()
        assert len(plugins) == 100
        ids = [p.metadata.id for p in plugins]
        assert ids == sorted(ids)

    def test_state_mutation_affects_manager(self) -> None:
        """Mutating a PluginState from get() affects the manager."""
        m = _make_manager("a")
        state = m.get("a")
        state.status = PluginStatus.LOADED
        state.instance = "object"
        assert m.get("a").status == PluginStatus.LOADED
        assert m.get("a").instance == "object"

    def test_deterministic_statistics(self) -> None:
        """Multiple statistics calls produce identical results."""
        m = _make_manager("c", "a", "b")
        s1 = m.statistics()
        s2 = m.statistics()
        assert s1.to_dict() == s2.to_dict()

    def test_plugin_ids_with_special_chars(self) -> None:
        """Manager handles plugin IDs with hyphens and underscores."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="my-plugin_v2"))
        m.register(_valid_metadata(plugin_id="another-plugin"))
        assert m.count() == 2
        assert m.contains("my-plugin_v2")
        assert m.contains("another-plugin")

    def test_validate_registration_from_manager(self) -> None:
        """validate_registration works with registrations from the manager."""
        m = _make_manager("a")
        regs = m.registrations()
        assert len(regs) == 1
        m.validate_registration(regs[0])  # Should not raise


# ============================================================================
# M3: Capability Lookup
# ============================================================================


class TestCapabilityLookup:
    """Tests for PluginManager.get_by_capability() and register_capabilities()."""

    def test_get_by_capability_empty(self) -> None:
        """get_by_capability returns empty for unknown type."""
        m = _make_manager("a")
        result = m.get_by_capability("llm_provider")
        assert result == []

    def test_get_by_capability_returns_enabled_only(self) -> None:
        """get_by_capability returns only ENABLED plugins."""
        m = PluginManager()
        meta = _valid_metadata(
            plugin_id="a",
            capabilities=("llm_provider",),
        )
        m.register(meta)
        # Without loading/enabling, should be empty
        result = m.get_by_capability("llm_provider")
        assert len(result) == 0

    def test_register_capabilities(self) -> None:
        """register_capabilities associates plugin with capability types."""
        m = _make_manager("a")
        m.register_capabilities("a", ["llm_provider", "tts_provider"])
        # Capability registered but plugin not enabled → empty
        result = m.get_by_capability("llm_provider")
        assert result == []


# ============================================================================
# M3: Dependency Resolution
# ============================================================================


class TestDependencyResolution:
    """Tests for PluginManager.resolve_dependencies()."""

    def test_resolve_empty(self) -> None:
        """resolve_dependencies returns empty for empty manager."""
        m = PluginManager()
        result = m.resolve_dependencies()
        assert result == []

    def test_resolve_no_deps(self) -> None:
        """resolve_dependencies returns all plugins with no deps."""
        m = _make_manager("a", "b", "c")
        result = m.resolve_dependencies()
        assert set(result) == {"a", "b", "c"}
        assert result == sorted(result)

    def test_resolve_with_deps(self) -> None:
        """resolve_dependencies respects dependency order."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="base"))
        m.register(
            _valid_metadata(
                plugin_id="app",
                dependencies=("base",),
            )
        )
        result = m.resolve_dependencies()
        assert result.index("base") < result.index("app")

    def test_resolve_circular(self) -> None:
        """resolve_dependencies raises on circular deps."""
        from docshort.plugins.exceptions import PluginDependencyError

        m = PluginManager()
        m.register(
            _valid_metadata(
                plugin_id="a",
                dependencies=("b",),
            )
        )
        m.register(
            _valid_metadata(
                plugin_id="b",
                dependencies=("a",),
            )
        )
        with pytest.raises(PluginDependencyError):
            m.resolve_dependencies()


# ============================================================================
# M3: Version Compatibility
# ============================================================================


class TestVersionCompatibility:
    """Tests for PluginManager.check_compatibility()."""

    def test_compatible_default(self) -> None:
        """Default plugin api_version (>=1.0.0) is compatible with 1.0.0."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="a"))
        report = m.check_compatibility("a")
        assert report.compatible is True

    def test_incompatible_version(self) -> None:
        """Plugin requiring >=2.0.0 is incompatible with 1.0.0."""
        m = PluginManager()
        m.register(
            _valid_metadata(
                plugin_id="a",
                api_version=">=2.0.0",
            )
        )
        report = m.check_compatibility("a")
        assert report.compatible is False
        assert report.required == ">=2.0.0"
        assert report.actual == "1.0.0"

    def test_compatible_caret_range(self) -> None:
        """Plugin with ^1.0.0 is compatible with 1.5.0."""
        m = PluginManager(api_version="1.5.0")
        m.register(
            _valid_metadata(
                plugin_id="a",
                api_version=">=1.0.0,<2.0.0",
            )
        )
        report = m.check_compatibility("a")
        assert report.compatible is True

    def test_compatibility_report_fields(self) -> None:
        """CompatibilityReport has all required fields."""
        m = PluginManager()
        m.register(_valid_metadata(plugin_id="a"))
        report = m.check_compatibility("a")
        assert report.plugin_id == "a"
        assert isinstance(report.compatible, bool)
        assert isinstance(report.required, str)
        assert isinstance(report.actual, str)
        assert isinstance(report.reason, str)
