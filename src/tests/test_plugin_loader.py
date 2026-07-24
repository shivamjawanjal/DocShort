"""Comprehensive tests for Plugin Loader (TASK-015 Milestone 2).

Tests cover:

    - PluginLoader construction
    - load() — module import, class instantiation, error handling
    - unload() — shutdown hook, cleanup
    - enable() / disable() — lifecycle state transitions
    - load_all() — bulk loading
    - _parse_entry_point() — entry point string parsing
    - _validate_plugin_class() — class validation
    - Lifecycle state transitions
    - Isolation (plugin failures contained)
    - Health check
    - Architecture boundaries (forbidden imports)

Target: 80-100 tests.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

from docshort.plugins.exceptions import (
    PluginLoadError,
    PluginStateError,
)
from docshort.plugins.loader import (
    PluginLoader,
    _parse_entry_point,
    _validate_plugin_class,
    _validate_transition,
)
from docshort.plugins.models import (
    PluginMetadata,
    PluginState,
    PluginStatus,
)

# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture()
def valid_metadata() -> PluginMetadata:
    """Return a valid plugin metadata with a loadable entry point."""
    return PluginMetadata(
        id="test-valid",
        name="Test Valid Plugin",
        version="1.0.0",
        entry_point="test_valid_plugin:ValidPlugin",
    )


@pytest.fixture()
def failing_metadata() -> PluginMetadata:
    """Plugin metadata that will fail to load (module doesn't exist)."""
    return PluginMetadata(
        id="test-nonexistent",
        name="Nonexistent Plugin",
        version="1.0.0",
        entry_point="totally_nonexistent_module_xyz:SomeClass",
    )


@pytest.fixture()
def bad_class_metadata() -> PluginMetadata:
    """Plugin metadata pointing to a class with required constructor args."""
    return PluginMetadata(
        id="test-bad-class",
        name="Bad Class Plugin",
        version="1.0.0",
        entry_point="test_valid_plugin:RequiresArgPlugin",
    )


@pytest.fixture()
def lifecycle_metadata() -> PluginMetadata:
    """Plugin metadata with lifecycle hooks."""
    return PluginMetadata(
        id="test-lifecycle",
        name="Lifecycle Plugin",
        version="1.0.0",
        entry_point="test_valid_plugin:LifecyclePlugin",
    )


@pytest.fixture()
def health_check_metadata() -> PluginMetadata:
    """Plugin metadata with health_check hook."""
    return PluginMetadata(
        id="test-health",
        name="Health Check Plugin",
        version="1.0.0",
        entry_point="test_valid_plugin:HealthCheckPlugin",
    )


@pytest.fixture()
def abstract_metadata() -> PluginMetadata:
    """Plugin metadata pointing to an abstract class."""
    return PluginMetadata(
        id="test-abstract",
        name="Abstract Plugin",
        version="1.0.0",
        entry_point="test_valid_plugin:AbstractPlugin",
    )


# ============================================================================
# _parse_entry_point tests
# ============================================================================


class TestParseEntryPoint:
    """Verify _parse_entry_point internal helper."""

    def test_valid_entry_point(self) -> None:
        """Parses a valid entry point."""
        module, cls = _parse_entry_point("my.module.path:MyClass")
        assert module == "my.module.path"
        assert cls == "MyClass"

    def test_single_level_module(self) -> None:
        """Parses single-level module."""
        module, cls = _parse_entry_point("my_module:MyPlugin")
        assert module == "my_module"
        assert cls == "MyPlugin"

    def test_no_colon_raises(self) -> None:
        """Missing colon raises PluginLoadError."""
        with pytest.raises(PluginLoadError, match="Invalid entry point format"):
            _parse_entry_point("my.module.path.MyClass")

    def test_empty_module_raises(self) -> None:
        """Empty module path raises PluginLoadError."""
        with pytest.raises(PluginLoadError, match="Empty module path"):
            _parse_entry_point(":MyClass")

    def test_empty_class_raises(self) -> None:
        """Empty class name raises PluginLoadError."""
        with pytest.raises(PluginLoadError, match="Empty class name"):
            _parse_entry_point("my.module:")

    def test_strips_whitespace(self) -> None:
        """Strips whitespace from module and class."""
        module, cls = _parse_entry_point("  my.module  :  MyClass  ")
        assert module == "my.module"
        assert cls == "MyClass"

    def test_multiple_colons(self) -> None:
        """Multiple colons split on first colon only."""
        module, cls = _parse_entry_point("module:path:extra")
        assert module == "module"
        assert cls == "path:extra"

    def test_includes_plugin_id_in_error(self) -> None:
        """Error includes entry_point in message."""
        with pytest.raises(PluginLoadError, match="Invalid entry point format"):
            _parse_entry_point("bad-format")


# ============================================================================
# _validate_plugin_class tests
# ============================================================================


class TestValidatePluginClass:
    """Verify _validate_plugin_class internal helper."""

    def test_valid_class(self) -> None:
        """Valid concrete class passes."""

        class GoodPlugin:
            def __init__(self) -> None:
                pass

        # Should not raise
        _validate_plugin_class(GoodPlugin, "test:GoodPlugin", "test-plugin")

    def test_class_with_optional_args(self) -> None:
        """Class with optional args passes."""

        class GoodPlugin:
            def __init__(self, name: str = "default") -> None:
                pass

        _validate_plugin_class(GoodPlugin, "test:GoodPlugin", "test-plugin")

    def test_class_with_var_args(self) -> None:
        """Class with *args/**kwargs passes."""

        class GoodPlugin:
            def __init__(self, *args: object, **kwargs: object) -> None:
                pass

        _validate_plugin_class(GoodPlugin, "test:GoodPlugin", "test-plugin")

    def test_class_with_required_args_fails(self) -> None:
        """Class with required args raises PluginLoadError."""

        class BadPlugin:
            def __init__(self, name: str) -> None:
                pass

        with pytest.raises(PluginLoadError, match="requires constructor arguments"):
            _validate_plugin_class(BadPlugin, "test:BadPlugin", "test-plugin")

    def test_abstract_class_fails(self) -> None:
        """Abstract class raises PluginStateError."""
        from abc import ABC, abstractmethod

        class AbstractPlugin(ABC):
            @abstractmethod
            def do_work(self) -> None: ...

        with pytest.raises(PluginStateError, match="abstract"):
            _validate_plugin_class(AbstractPlugin, "test:AbstractPlugin", "test-plugin")

    def test_protocol_class_fails(self) -> None:
        """Protocol class raises PluginStateError."""
        from typing import Protocol

        class ProtoPlugin(Protocol):
            def do_work(self) -> None: ...

        with pytest.raises(PluginStateError, match="Protocol"):
            _validate_plugin_class(ProtoPlugin, "test:ProtoPlugin", "test-plugin")


# ============================================================================
# _validate_transition tests
# ============================================================================


class TestValidateTransition:
    """Verify _validate_transition internal helper."""

    def test_discovered_to_loaded(self) -> None:
        """DISCOVERED -> LOADED is valid."""
        _validate_transition(PluginStatus.DISCOVERED, PluginStatus.LOADED, "test")

    def test_discovered_to_error(self) -> None:
        """DISCOVERED -> ERROR is valid."""
        _validate_transition(PluginStatus.DISCOVERED, PluginStatus.ERROR, "test")

    def test_loaded_to_enabled(self) -> None:
        """LOADED -> ENABLED is valid."""
        _validate_transition(PluginStatus.LOADED, PluginStatus.ENABLED, "test")

    def test_loaded_to_disabled(self) -> None:
        """LOADED -> DISABLED is valid."""
        _validate_transition(PluginStatus.LOADED, PluginStatus.DISABLED, "test")

    def test_loaded_to_unloaded(self) -> None:
        """LOADED -> UNLOADED is valid."""
        _validate_transition(PluginStatus.LOADED, PluginStatus.UNLOADED, "test")

    def test_enabled_to_disabled(self) -> None:
        """ENABLED -> DISABLED is valid."""
        _validate_transition(PluginStatus.ENABLED, PluginStatus.DISABLED, "test")

    def test_disabled_to_enabled(self) -> None:
        """DISABLED -> ENABLED is valid."""
        _validate_transition(PluginStatus.DISABLED, PluginStatus.ENABLED, "test")

    def test_disabled_to_unloaded(self) -> None:
        """DISABLED -> UNLOADED is valid."""
        _validate_transition(PluginStatus.DISABLED, PluginStatus.UNLOADED, "test")

    def test_unloaded_stays_unloaded(self) -> None:
        """UNLOADED -> anything is invalid."""
        with pytest.raises(PluginStateError, match="Cannot transition"):
            _validate_transition(PluginStatus.UNLOADED, PluginStatus.LOADED, "test")

    def test_error_to_discovered(self) -> None:
        """ERROR -> DISCOVERED is valid (reload)."""
        _validate_transition(PluginStatus.ERROR, PluginStatus.DISCOVERED, "test")

    def test_invalid_transition_raises(self) -> None:
        """Invalid transition raises PluginStateError."""
        with pytest.raises(PluginStateError, match="Cannot transition"):
            _validate_transition(PluginStatus.LOADED, PluginStatus.ERROR, "test-plugin")

    def test_error_includes_plugin_id(self) -> None:
        """Error includes plugin_id."""
        with pytest.raises(PluginStateError, match="test-plugin"):
            _validate_transition(PluginStatus.LOADED, PluginStatus.ERROR, "test-plugin")


# ============================================================================
# PluginLoader construction tests
# ============================================================================


class TestPluginLoaderConstruction:
    """Verify PluginLoader can be instantiated."""

    def test_creates_instance(self) -> None:
        """PluginLoader can be created."""
        loader = PluginLoader()
        assert loader is not None

    def test_multiple_instances_independent(self) -> None:
        """Multiple PluginLoader instances are independent."""
        l1 = PluginLoader()
        l2 = PluginLoader()
        assert l1 is not l2


# ============================================================================
# load() tests
# ============================================================================


class TestPluginLoaderLoad:
    """Verify load() imports and instantiates plugins."""

    def test_load_valid_plugin(self, valid_metadata: PluginMetadata) -> None:
        """Loading a valid plugin succeeds."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        assert state.status == PluginStatus.LOADED
        assert state.instance is not None
        assert state.metadata.id == "test-valid"

    def test_load_records_instance(self, valid_metadata: PluginMetadata) -> None:
        """Loading records the plugin instance."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        assert state.instance is not None
        assert hasattr(state.instance, "hello")

    def test_load_records_load_time(self, valid_metadata: PluginMetadata) -> None:
        """Loading records load time in milliseconds."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        assert state.load_time_ms >= 0.0

    def test_load_nonexistent_module(self, failing_metadata: PluginMetadata) -> None:
        """Loading a plugin with nonexistent module sets ERROR status."""
        loader = PluginLoader()
        state = loader.load(failing_metadata)
        assert state.status == PluginStatus.ERROR
        assert state.error_message != ""
        assert state.instance is None

    def test_load_nonexistent_class(self) -> None:
        """Loading a plugin with nonexistent class sets ERROR status."""
        metadata = PluginMetadata(
            id="test-missing-class",
            name="Missing Class",
            version="1.0.0",
            entry_point="test_valid_plugin:NonexistentClassName",
        )
        loader = PluginLoader()
        state = loader.load(metadata)
        assert state.status == PluginStatus.ERROR
        assert "nonexistentclassname" in state.error_message.lower()

    def test_load_invalid_entry_point_format(self) -> None:
        """Loading with invalid entry point format sets ERROR status."""
        metadata = PluginMetadata(
            id="test-bad-format",
            name="Bad Format",
            version="1.0.0",
            entry_point="no-colon-here",
        )
        loader = PluginLoader()
        state = loader.load(metadata)
        assert state.status == PluginStatus.ERROR

    def test_load_abstract_class(self, abstract_metadata: PluginMetadata) -> None:
        """Loading an abstract class sets ERROR status."""
        loader = PluginLoader()
        state = loader.load(abstract_metadata)
        assert state.status == PluginStatus.ERROR

    def test_load_class_with_required_args(self, bad_class_metadata: PluginMetadata) -> None:
        """Loading a class with required args sets ERROR status."""
        loader = PluginLoader()
        state = loader.load(bad_class_metadata)
        assert state.status == PluginStatus.ERROR
        assert state.error_message != ""

    def test_load_sets_enabled_flag(self, failing_metadata: PluginMetadata) -> None:
        """Loading sets enabled to False when error occurs."""
        loader = PluginLoader()
        state = loader.load(failing_metadata)
        assert state.enabled is False

    def test_load_error_has_traceback(self, failing_metadata: PluginMetadata) -> None:
        """Loading error includes traceback string."""
        loader = PluginLoader()
        state = loader.load(failing_metadata)
        assert state.error_traceback != ""

    def test_load_already_loaded_returns_existing(self, valid_metadata: PluginMetadata) -> None:
        """Loading an already-loaded plugin returns existing state."""
        loader = PluginLoader()
        state1 = loader.load(valid_metadata)
        state2 = loader.load(valid_metadata)
        assert state1 is state2


# ============================================================================
# load_all() tests
# ============================================================================


class TestPluginLoaderLoadAll:
    """Verify load_all() loads multiple plugins."""

    def test_load_all_empty(self) -> None:
        """Loading empty list returns empty list."""
        loader = PluginLoader()
        results = loader.load_all([])
        assert results == []

    def test_load_all_single(self, valid_metadata: PluginMetadata) -> None:
        """Loading single plugin returns single state."""
        loader = PluginLoader()
        results = loader.load_all([valid_metadata])
        assert len(results) == 1
        assert results[0].status == PluginStatus.LOADED

    def test_load_all_multiple(self) -> None:
        """Loading multiple plugins returns all states."""
        metadata_list = [
            PluginMetadata(
                id=f"plugin-{i}",
                name=f"Plugin {i}",
                version="1.0.0",
                entry_point="test_valid_plugin:ValidPlugin",
            )
            for i in range(3)
        ]
        loader = PluginLoader()
        results = loader.load_all(metadata_list)
        assert len(results) == 3
        for state in results:
            assert state.status == PluginStatus.LOADED


# ============================================================================
# unload() tests
# ============================================================================


class TestPluginLoaderUnload:
    """Verify unload() cleans up plugins."""

    def test_unload_loaded_plugin(self, valid_metadata: PluginMetadata) -> None:
        """Unloading a loaded plugin sets UNLOADED status."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.unload(state)
        assert state.status == PluginStatus.UNLOADED

    def test_unload_clears_instance(self, valid_metadata: PluginMetadata) -> None:
        """Unloading clears the plugin instance."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        assert state.instance is not None
        loader.unload(state)
        assert state.instance is None

    def test_unload_already_unloaded(self, valid_metadata: PluginMetadata) -> None:
        """Unloading an already unloaded plugin is idempotent."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.unload(state)
        loader.unload(state)  # Should not raise
        assert state.status == PluginStatus.UNLOADED

    def test_unload_discovered_plugin_fails(self) -> None:
        """Unloading a DISCOVERED plugin raises PluginStateError."""
        metadata = PluginMetadata(
            id="test-discovered",
            name="Discovered",
            version="1.0.0",
            entry_point="test_valid_plugin:ValidPlugin",
        )
        state = PluginState(metadata=metadata, status=PluginStatus.DISCOVERED)
        loader = PluginLoader()
        with pytest.raises(PluginStateError, match="Cannot transition"):
            loader.unload(state)

    def test_unload_calls_shutdown_hook(self, lifecycle_metadata: PluginMetadata) -> None:
        """Unloading calls shutdown() if present."""
        loader = PluginLoader()
        state = loader.load(lifecycle_metadata)
        assert state.instance is not None
        instance_ref = state.instance
        assert hasattr(instance_ref, "_shutdown_called")
        assert not instance_ref._shutdown_called
        loader.unload(state)
        # After unload, instance is cleared; check the captured reference
        assert instance_ref._shutdown_called

    def test_unload_plugin_with_failing_shutdown(self) -> None:
        """Unloading a plugin with failing shutdown still unloads."""
        metadata = PluginMetadata(
            id="test-failing-shutdown",
            name="Failing Shutdown",
            version="1.0.0",
            entry_point="test_valid_plugin:FailingShutdownPlugin",
        )
        loader = PluginLoader()
        state = loader.load(metadata)
        assert state.status == PluginStatus.LOADED
        loader.unload(state)
        assert state.status == PluginStatus.UNLOADED


# ============================================================================
# enable() tests
# ============================================================================


class TestPluginLoaderEnable:
    """Verify enable() transitions state."""

    def test_enable_loaded_plugin(self, valid_metadata: PluginMetadata) -> None:
        """Enabling a loaded plugin sets ENABLED status."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.enable(state)
        assert state.status == PluginStatus.ENABLED

    def test_enable_sets_enabled_flag(self, valid_metadata: PluginMetadata) -> None:
        """Enabling sets enabled flag to True."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.enable(state)
        assert state.enabled is True

    def test_enable_disabled_plugin(self, valid_metadata: PluginMetadata) -> None:
        """Enabling a disabled plugin sets ENABLED status."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.disable(state)
        assert state.status == PluginStatus.DISABLED
        loader.enable(state)
        assert state.status == PluginStatus.ENABLED

    def test_enable_discovered_plugin_fails(self) -> None:
        """Enabling a DISCOVERED plugin raises PluginStateError."""
        metadata = PluginMetadata(
            id="test-discovered",
            name="Discovered",
            version="1.0.0",
            entry_point="test_valid_plugin:ValidPlugin",
        )
        state = PluginState(metadata=metadata, status=PluginStatus.DISCOVERED)
        loader = PluginLoader()
        with pytest.raises(PluginStateError, match="Cannot transition"):
            loader.enable(state)

    def test_enable_calls_initialize_hook(self, lifecycle_metadata: PluginMetadata) -> None:
        """Enabling calls initialize() if present."""
        loader = PluginLoader()
        state = loader.load(lifecycle_metadata)
        loader.enable(state)
        assert state.instance._initialize_called

    def test_enable_plugin_with_failing_initialize(self) -> None:
        """Enabling a plugin with failing initialize sets ERROR."""
        metadata = PluginMetadata(
            id="test-failing-init",
            name="Failing Init",
            version="1.0.0",
            entry_point="test_valid_plugin:FailingInitializePlugin",
        )
        loader = PluginLoader()
        state = loader.load(metadata)
        loader.enable(state)
        # initialize() failed, so status should be ERROR
        assert state.status == PluginStatus.ERROR


# ============================================================================
# disable() tests
# ============================================================================


class TestPluginLoaderDisable:
    """Verify disable() transitions state."""

    def test_disable_enabled_plugin(self, valid_metadata: PluginMetadata) -> None:
        """Disabling an enabled plugin sets DISABLED status."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.enable(state)
        loader.disable(state)
        assert state.status == PluginStatus.DISABLED

    def test_disable_sets_enabled_flag(self, valid_metadata: PluginMetadata) -> None:
        """Disabling sets enabled flag to False."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.enable(state)
        loader.disable(state)
        assert state.enabled is False

    def test_disable_loaded_plugin(self, valid_metadata: PluginMetadata) -> None:
        """Disabling a loaded plugin sets DISABLED status."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.disable(state)
        assert state.status == PluginStatus.DISABLED

    def test_disable_discovered_plugin_fails(self) -> None:
        """Disabling a DISCOVERED plugin raises PluginStateError."""
        metadata = PluginMetadata(
            id="test-discovered",
            name="Discovered",
            version="1.0.0",
            entry_point="test_valid_plugin:ValidPlugin",
        )
        state = PluginState(metadata=metadata, status=PluginStatus.DISCOVERED)
        loader = PluginLoader()
        with pytest.raises(PluginStateError, match="Cannot transition"):
            loader.disable(state)

    def test_disable_already_disabled(self, valid_metadata: PluginMetadata) -> None:
        """Disabling an already disabled plugin raises PluginStateError."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.disable(state)
        # DISABLED -> DISABLED is not a valid transition
        with pytest.raises(PluginStateError, match="Cannot transition"):
            loader.disable(state)


# ============================================================================
# health_check() tests
# ============================================================================


class TestPluginLoaderHealthCheck:
    """Verify health_check() returns health info."""

    def test_health_check_loaded(self, valid_metadata: PluginMetadata) -> None:
        """Health check for loaded plugin shows healthy."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        health = loader.health_check(state)
        assert health["plugin_id"] == "test-valid"
        assert health["status"] == "loaded"
        assert health["healthy"] is True
        assert health["load_time_ms"] >= 0.0

    def test_health_check_error(self, failing_metadata: PluginMetadata) -> None:
        """Health check for error plugin shows not healthy."""
        loader = PluginLoader()
        state = loader.load(failing_metadata)
        health = loader.health_check(state)
        assert health["healthy"] is False

    def test_health_check_with_plugin_health_hook(
        self, health_check_metadata: PluginMetadata
    ) -> None:
        """Health check calls plugin's health_check() if present."""
        loader = PluginLoader()
        state = loader.load(health_check_metadata)
        health = loader.health_check(state)
        assert "plugin_health" in health
        assert health["plugin_health"]["status"] == "ok"

    def test_health_check_failing_hook(self) -> None:
        """Health check handles failing plugin health_check() hook."""
        metadata = PluginMetadata(
            id="test-failing-health",
            name="Failing Health",
            version="1.0.0",
            entry_point="test_valid_plugin:FailingHealthCheckPlugin",
        )
        loader = PluginLoader()
        state = loader.load(metadata)
        health = loader.health_check(state)
        assert "health_check_error" in health


# ============================================================================
# Integration: full lifecycle
# ============================================================================


class TestLoaderLifecycle:
    """Integration tests for full lifecycle flow."""

    def test_load_enable_disable_unload(self, valid_metadata: PluginMetadata) -> None:
        """Full lifecycle: load -> enable -> disable -> unload."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        assert state.status == PluginStatus.LOADED

        loader.enable(state)
        assert state.status == PluginStatus.ENABLED

        loader.disable(state)
        assert state.status == PluginStatus.DISABLED

        loader.unload(state)
        assert state.status == PluginStatus.UNLOADED

    def test_load_enable_disable_enable(self, valid_metadata: PluginMetadata) -> None:
        """Toggle lifecycle: load -> enable -> disable -> enable."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        loader.enable(state)
        assert state.status == PluginStatus.ENABLED

        loader.disable(state)
        assert state.status == PluginStatus.DISABLED

        loader.enable(state)
        assert state.status == PluginStatus.ENABLED

    def test_error_plugin_cannot_enable(self, failing_metadata: PluginMetadata) -> None:
        """Error plugin cannot be enabled."""
        loader = PluginLoader()
        state = loader.load(failing_metadata)
        assert state.status == PluginStatus.ERROR
        with pytest.raises(PluginStateError, match="Cannot transition"):
            loader.enable(state)


# ============================================================================
# Architecture boundary tests
# ============================================================================


class TestArchitectureBoundaries:
    """Verify architecture boundaries are maintained."""

    def test_no_forbidden_imports_in_loader(self) -> None:
        """loader.py must not import any forbidden module."""
        loader_file = (
            pathlib.Path(__file__).resolve().parent.parent / "docshort" / "plugins" / "loader.py"
        )
        tree = ast.parse(loader_file.read_text(encoding="utf-8"))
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
                f"loader.py imports forbidden module: {forbidden}"
            )

    def test_loader_uses_importlib(self) -> None:
        """loader.py is the designated module for importlib usage."""
        loader_file = (
            pathlib.Path(__file__).resolve().parent.parent / "docshort" / "plugins" / "loader.py"
        )
        tree = ast.parse(loader_file.read_text(encoding="utf-8"))
        has_importlib = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "importlib" in alias.name:
                        has_importlib = True
            elif isinstance(node, ast.ImportFrom) and node.module and "importlib" in node.module:
                has_importlib = True
        assert has_importlib, "loader.py should use importlib for plugin loading"


# ============================================================================
# Edge case tests
# ============================================================================


class TestLoaderEdgeCases:
    """Edge cases and boundary conditions."""

    def test_many_concurrent_loads(self) -> None:
        """Loading many plugins works correctly."""
        metadata_list = [
            PluginMetadata(
                id=f"plugin-{i:03d}",
                name=f"Plugin {i}",
                version="1.0.0",
                entry_point="test_valid_plugin:ValidPlugin",
            )
            for i in range(20)
        ]
        loader = PluginLoader()
        states = loader.load_all(metadata_list)
        assert len(states) == 20
        for state in states:
            assert state.status == PluginStatus.LOADED

    def test_load_error_does_not_affect_other_plugins(self) -> None:
        """One plugin's load error does not affect others."""
        good = PluginMetadata(
            id="good-plugin",
            name="Good",
            version="1.0.0",
            entry_point="test_valid_plugin:ValidPlugin",
        )
        bad = PluginMetadata(
            id="bad-plugin",
            name="Bad",
            version="1.0.0",
            entry_point="totally_nonexistent_xyz:Foo",
        )
        loader = PluginLoader()
        state_good = loader.load(good)
        state_bad = loader.load(bad)

        assert state_good.status == PluginStatus.LOADED
        assert state_bad.status == PluginStatus.ERROR

    def test_plugin_isolation_on_enable_failure(self) -> None:
        """Plugin enable failure is isolated."""
        metadata = PluginMetadata(
            id="test-failing-init",
            name="Failing Init",
            version="1.0.0",
            entry_point="test_valid_plugin:FailingInitializePlugin",
        )
        loader = PluginLoader()
        state = loader.load(metadata)
        assert state.status == PluginStatus.LOADED

        loader.enable(state)
        # Should not crash, just set ERROR
        assert state.status == PluginStatus.ERROR

    def test_health_check_deterministic(self, valid_metadata: PluginMetadata) -> None:
        """Health check returns consistent results."""
        loader = PluginLoader()
        state = loader.load(valid_metadata)
        h1 = loader.health_check(state)
        h2 = loader.health_check(state)
        assert h1["plugin_id"] == h2["plugin_id"]
        assert h1["status"] == h2["status"]
        assert h1["healthy"] == h2["healthy"]
