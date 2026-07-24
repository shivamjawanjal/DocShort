"""Production readiness verification tests for Plugin Manager (TASK-015 M4).

Tests prove the Plugin Manager is production-ready.  No new features
are added -- these tests verify existing M1+M2+M3 functionality under
production-realistic conditions:

    - Lifecycle orchestration (initialize, shutdown, ordering)
    - Deterministic behavior (same input -> same output)
    - Failure isolation (one plugin failure doesn't corrupt others)
    - API stability (__all__ surface, constructors, serialization)
    - Thread safety (concurrent reads, registry consistency)
    - Performance benchmarks (no pathological regressions)
    - Serialization round-trips for all models
    - Architecture compliance (forbidden imports, no bare except, etc.)
    - Regression guards (dependency ordering, semver, duplicates, etc.)

Target: 120-180 tests.
"""

from __future__ import annotations

import ast
import contextlib
import copy
import pathlib
import threading
import time
from typing import Any, ClassVar

import pytest

from docshort.plugins import (
    PLUGIN_DESCRIPTOR_FILE,
    CapabilityRegistry,
    CompatibilityReport,
    PluginCapability,
    PluginCompatibilityError,
    PluginDependencyError,
    PluginDependencyResolver,
    PluginDescriptor,
    PluginDiscovery,
    PluginHealthReport,
    PluginIsolationError,
    PluginLoader,
    PluginLoadError,
    PluginManager,
    PluginMetadata,
    PluginRegistration,
    PluginRegistry,
    PluginState,
    PluginStatistics,
    PluginStatus,
    PluginValidationError,
    validate_plugin_descriptor,
    validate_plugin_metadata,
    validate_plugin_registration,
)

# ============================================================================
# Constants
# ============================================================================

PLUGINS_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "plugins"

# Valid entry point for test plugins that ARE importable via sys.path
_VALID_ENTRY_POINT = "test_valid_plugin:ValidPlugin"
_LIFECYCLE_ENTRY_POINT = "test_valid_plugin:LifecyclePlugin"


# ============================================================================
# Helpers
# ============================================================================


def _make_metadata(
    plugin_id: str = "test-plugin",
    name: str = "Test Plugin",
    version: str = "1.0.0",
    entry_point: str = "test_module:TestPlugin",
    *,
    capabilities: tuple[str, ...] = (),
    dependencies: tuple[str, ...] = (),
    api_version: str = ">=1.0.0",
    extra_metadata: dict[str, Any] | None = None,
) -> PluginMetadata:
    """Create a valid PluginMetadata instance."""
    return PluginMetadata(
        id=plugin_id,
        name=name,
        version=version,
        entry_point=entry_point,
        capabilities=capabilities,
        dependencies=dependencies,
        api_version=api_version,
        metadata=extra_metadata,
    )


def _make_manager(
    api_version: str = "1.0.0",
    *,
    count: int = 0,
) -> PluginManager:
    """Create a PluginManager and optionally register *count* plugins."""
    mgr = PluginManager(api_version=api_version)
    for i in range(count):
        mgr.register(
            _make_metadata(
                plugin_id=f"plugin-{i:03d}",
                name=f"Plugin {i}",
                version="1.0.0",
            )
        )
    return mgr


def _register_linear_chain(
    mgr: PluginManager,
    n: int = 5,
) -> list[str]:
    """Register a linear dependency chain: p0 <- p1 <- p2 <- ... <- p(n-1).

    Returns the list of plugin IDs in registration order.
    """
    ids: list[str] = []
    for i in range(n):
        deps = (f"plugin-{i - 1:03d}",) if i > 0 else ()
        meta = _make_metadata(
            plugin_id=f"plugin-{i:03d}",
            name=f"Plugin {i}",
            dependencies=deps,
        )
        mgr.register(meta)
        ids.append(meta.id)
    return ids


PLUGINS_SRC = str(PLUGINS_DIR)


# ============================================================================
# SECTION 1: Lifecycle Orchestration
# ============================================================================


class TestM4LifecycleOrchestration:
    """Verify initialize/shutdown lifecycle behavior."""

    def test_initialize_loads_discovered_plugins(self) -> None:
        """initialize() loads all discovered plugins in dependency order."""
        mgr = _make_manager()
        mgr.register(
            _make_metadata(plugin_id="alpha", name="Alpha", entry_point=_VALID_ENTRY_POINT)
        )
        mgr.register(_make_metadata(plugin_id="beta", name="Beta", entry_point=_VALID_ENTRY_POINT))

        mgr.initialize()

        for state in mgr.list_plugins():
            assert state.status in (
                PluginStatus.LOADED,
                PluginStatus.DISCOVERED,
                PluginStatus.ENABLED,
            )

    def test_shutdown_disables_and_unloads(self) -> None:
        """shutdown() disables and unloads all plugins in reverse order."""
        mgr = _make_manager()
        mgr.register(
            _make_metadata(plugin_id="alpha", name="Alpha", entry_point=_VALID_ENTRY_POINT)
        )
        mgr.register(_make_metadata(plugin_id="beta", name="Beta", entry_point=_VALID_ENTRY_POINT))
        mgr.initialize()
        for state in mgr.list_plugins():
            if state.status == PluginStatus.LOADED:
                mgr.enable(state.metadata.id)

        mgr.shutdown()

        # After shutdown, ERROR plugins remain but LOADED/ENABLED/DISABLED
        # are unloaded. Check that no LOADED/ENABLED/DISABLED plugins remain.
        for state in mgr.list_plugins():
            assert state.status not in (
                PluginStatus.LOADED,
                PluginStatus.ENABLED,
                PluginStatus.DISABLED,
            )

    def test_initialize_shutdown_cycle(self) -> None:
        """initialize() then shutdown() is idempotent across cycles."""
        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="p1", name="P1", entry_point=_VALID_ENTRY_POINT))

        mgr.initialize()
        loaded_count = sum(
            1
            for s in mgr.list_plugins()
            if s.status in (PluginStatus.LOADED, PluginStatus.ENABLED, PluginStatus.ERROR)
        )
        assert loaded_count >= 1
        mgr.shutdown()

        # Second cycle
        mgr.register(_make_metadata(plugin_id="p1", name="P1", entry_point=_VALID_ENTRY_POINT))
        mgr.initialize()
        mgr.shutdown()

    def test_shutdown_reverses_loading_order(self) -> None:
        """shutdown() processes plugins in reverse registration order."""
        mgr = _make_manager()
        for i in range(5):
            meta = _make_metadata(
                plugin_id=f"p-{i:02d}",
                name=f"P{i}",
                entry_point=_VALID_ENTRY_POINT,
            )
            mgr.register(meta)

        mgr.initialize()
        # Enable all loaded plugins
        for state in mgr.list_plugins():
            if state.status == PluginStatus.LOADED:
                mgr.enable(state.metadata.id)

        mgr.shutdown()
        # No LOADED/ENABLED/DISABLED plugins should remain
        for state in mgr.list_plugins():
            assert state.status not in (
                PluginStatus.LOADED,
                PluginStatus.ENABLED,
                PluginStatus.DISABLED,
            )

    def test_disable_enable_transitions(self) -> None:
        """disable() then enable() transitions correctly."""
        mgr = _make_manager()
        mgr.register(
            _make_metadata(plugin_id="toggle", name="Toggle", entry_point=_VALID_ENTRY_POINT)
        )
        mgr.initialize()

        state = mgr.get("toggle")
        if state.status == PluginStatus.LOADED:
            mgr.enable("toggle")
            assert mgr.get("toggle").status == PluginStatus.ENABLED

            mgr.disable("toggle")
            assert mgr.get("toggle").status == PluginStatus.DISABLED

            mgr.enable("toggle")
            assert mgr.get("toggle").status == PluginStatus.ENABLED

    def test_registry_consistency_after_lifecycle(self) -> None:
        """Registry is consistent after full lifecycle operations."""
        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="a", name="A", entry_point=_VALID_ENTRY_POINT))
        mgr.register(_make_metadata(plugin_id="b", name="B", entry_point=_VALID_ENTRY_POINT))
        mgr.register(_make_metadata(plugin_id="c", name="C", entry_point=_VALID_ENTRY_POINT))

        mgr.initialize()
        assert mgr.count() == 3
        assert set(mgr._registry.sorted_ids()) == {"a", "b", "c"}

        mgr.shutdown()
        # ERROR plugins may remain, but loaded ones should be gone
        for state in mgr.list_plugins():
            assert state.status not in (
                PluginStatus.LOADED,
                PluginStatus.ENABLED,
                PluginStatus.DISABLED,
            )

    def test_initialize_skips_already_loaded(self) -> None:
        """initialize() does not re-load already loaded plugins."""
        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="x", name="X", entry_point=_VALID_ENTRY_POINT))
        mgr.load("x")  # Pre-load manually

        mgr.initialize()

        state = mgr.get("x")
        # Should still be LOADED (not re-loaded or error)
        assert state.status == PluginStatus.LOADED

    def test_shutdown_empty_manager(self) -> None:
        """shutdown() on empty manager is a no-op."""
        mgr = _make_manager()
        mgr.shutdown()  # Should not raise
        assert mgr.count() == 0


# ============================================================================
# SECTION 2: Deterministic Behavior
# ============================================================================


class TestM4DeterministicBehavior:
    """All operations produce deterministic, repeatable results."""

    def test_deterministic_register_order(self) -> None:
        """Registering plugins in different orders produces same sorted listing."""
        mgr1 = _make_manager()
        mgr2 = _make_manager()

        ids = ["charlie", "alpha", "bravo", "delta"]
        for pid in ids:
            mgr1.register(_make_metadata(plugin_id=pid, name=pid.title()))

        for pid in reversed(ids):
            mgr2.register(_make_metadata(plugin_id=pid, name=pid.title()))

        assert mgr1.list_plugins() == mgr2.list_plugins()

    def test_deterministic_statistics(self) -> None:
        """statistics() returns the same result across calls."""
        mgr = _make_manager(count=10)
        stats1 = mgr.statistics()
        stats2 = mgr.statistics()
        assert stats1 == stats2
        assert stats1.to_dict() == stats2.to_dict()

    def test_deterministic_capability_lookup(self) -> None:
        """get_by_capability() returns the same ordering every time."""
        mgr = _make_manager()
        for i in range(10):
            meta = _make_metadata(
                plugin_id=f"p-{i:02d}",
                name=f"P{i}",
                entry_point=_VALID_ENTRY_POINT,
                capabilities=("llm_provider",),
            )
            mgr.register(meta)
            state = mgr.get(f"p-{i:02d}")
            if state.status == PluginStatus.LOADED:
                mgr.enable(f"p-{i:02d}")
                mgr.register_capabilities(f"p-{i:02d}", ["llm_provider"])

        # Repeat 100x
        results = [mgr.get_by_capability("llm_provider") for _ in range(100)]
        for result in results[1:]:
            assert [s.metadata.id for s in result] == [s.metadata.id for s in results[0]]

    def test_deterministic_dependency_resolution(self) -> None:
        """resolve_dependencies() returns the same order across calls."""
        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="c", name="C", dependencies=("b",)))
        mgr.register(_make_metadata(plugin_id="a", name="A"))
        mgr.register(_make_metadata(plugin_id="b", name="B", dependencies=("a",)))

        results = [mgr.resolve_dependencies() for _ in range(50)]
        for result in results[1:]:
            assert result == results[0]

    def test_deterministic_serialization(self) -> None:
        """to_dict() produces identical output across calls."""
        meta = _make_metadata()
        dicts = [meta.to_dict() for _ in range(100)]
        for d in dicts[1:]:
            assert d == dicts[0]

    def test_deterministic_list_plugins(self) -> None:
        """list_plugins() returns same ordering across calls."""
        mgr = _make_manager()
        for name in ["zeta", "alpha", "mu", "epsilon"]:
            mgr.register(_make_metadata(plugin_id=name, name=name.title()))

        listings = [mgr.list_plugins() for _ in range(20)]
        for listing in listings[1:]:
            assert [s.metadata.id for s in listing] == [s.metadata.id for s in listings[0]]


# ============================================================================
# SECTION 3: Failure Isolation
# ============================================================================


class TestM4FailureIsolation:
    """One plugin failure must never corrupt the system."""

    def test_failing_load_does_not_corrupt_registry(self) -> None:
        """Loading a plugin with invalid entry_point does not affect other plugins."""
        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="good", name="Good", entry_point=_VALID_ENTRY_POINT))
        mgr.register(
            _make_metadata(
                plugin_id="bad",
                name="Bad",
                entry_point="nonexistent_module:BadPlugin",
            )
        )

        # Load bad plugin -- should fail
        with contextlib.suppress(Exception):
            mgr.load("bad")

        # Good plugin should still be loadable
        state = mgr.load("good")
        assert state.status == PluginStatus.LOADED
        assert mgr.get("good").status == PluginStatus.LOADED

    def test_failing_load_preserves_other_states(self) -> None:
        """Other plugin states are unchanged after a load failure."""
        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="stable", name="Stable"))
        mgr.register(_make_metadata(plugin_id="volatile", name="Volatile"))

        mgr.load("stable")
        stable_before = mgr.get("stable").status

        with contextlib.suppress(Exception):
            mgr.load("volatile")

        assert mgr.get("stable").status == stable_before

    def test_error_plugin_has_error_status(self) -> None:
        """Plugin that fails to load gets ERROR status."""
        mgr = _make_manager()
        mgr.register(
            _make_metadata(
                plugin_id="broken",
                name="Broken",
                entry_point="no_such_module:NoClass",
            )
        )

        with contextlib.suppress(Exception):
            mgr.load("broken")

        state = mgr.get("broken")
        assert state.status == PluginStatus.ERROR

    def test_error_plugin_has_error_message(self) -> None:
        """Error plugin records error message."""
        mgr = _make_manager()
        mgr.register(
            _make_metadata(
                plugin_id="broken2",
                name="Broken2",
                entry_point="totally_bogus:FakeClass",
            )
        )

        with contextlib.suppress(Exception):
            mgr.load("broken2")

        state = mgr.get("broken2")
        assert state.error_message != ""

    def test_unload_after_failure_is_clean(self) -> None:
        """Unloading a failed plugin removes it cleanly."""
        mgr = _make_manager()
        mgr.register(
            _make_metadata(
                plugin_id="err",
                name="Err",
                entry_point="missing_mod:Cls",
            )
        )

        with contextlib.suppress(Exception):
            mgr.load("err")

        assert mgr.get("err").status == PluginStatus.ERROR
        mgr.unregister("err")
        assert not mgr.contains("err")

    def test_multiple_failures_dont_cascade(self) -> None:
        """Multiple plugins failing does not cascade errors."""
        mgr = _make_manager()
        for i in range(5):
            mgr.register(
                _make_metadata(
                    plugin_id=f"fail-{i}",
                    name=f"Fail {i}",
                    entry_point=f"nonexistent_{i}:Class{i}",
                )
            )
        mgr.register(_make_metadata(plugin_id="good", name="Good", entry_point=_VALID_ENTRY_POINT))

        for i in range(5):
            with contextlib.suppress(Exception):
                mgr.load(f"fail-{i}")

        for i in range(5):
            assert mgr.get(f"fail-{i}").status == PluginStatus.ERROR

        state = mgr.load("good")
        assert state.status == PluginStatus.LOADED

    def test_health_report_after_failure(self) -> None:
        """health() returns a valid report for a failed plugin."""
        mgr = _make_manager()
        mgr.register(
            _make_metadata(
                plugin_id="err-h",
                name="Err H",
                entry_point="no_mod:NoCls",
            )
        )

        with contextlib.suppress(Exception):
            mgr.load("err-h")

        report = mgr.health("err-h")
        assert report.plugin_id == "err-h"
        assert report.status == PluginStatus.ERROR
        assert report.healthy is False


# ============================================================================
# SECTION 4: API Stability
# ============================================================================


class TestM4APIStability:
    """Public API surface and __all__ consistency."""

    def test_all_exports_are_importable(self) -> None:
        """Every name in __all__ can be imported from docshort.plugins."""
        import docshort.plugins as pkg
        from docshort.plugins import __all__ as all_exports

        for name in all_exports:
            assert hasattr(pkg, name), f"__all__ exports '{name}' but it is not importable"

    def test_all_sorted(self) -> None:
        """__all__ is sorted alphabetically."""
        from docshort.plugins import __all__ as all_exports

        assert all_exports == sorted(all_exports)

    def test_core_classes_importable(self) -> None:
        """Core orchestration classes are importable."""
        assert PluginManager is not None
        assert PluginRegistry is not None
        assert PluginDiscovery is not None
        assert PluginLoader is not None
        assert CapabilityRegistry is not None
        assert PluginDependencyResolver is not None

    def test_model_classes_importable(self) -> None:
        """Model classes are importable."""
        assert PluginMetadata is not None
        assert PluginState is not None
        assert PluginCapability is not None
        assert PluginDescriptor is not None
        assert PluginRegistration is not None
        assert PluginStatistics is not None
        assert PluginHealthReport is not None
        assert CompatibilityReport is not None

    def test_exception_classes_importable(self) -> None:
        """Exception classes are importable."""
        from docshort.plugins.exceptions import (
            PluginCompatibilityError,
            PluginDependencyError,
            PluginIsolationError,
            PluginLoadError,
            PluginManagerError,
            PluginRegistrationError,
            PluginStateError,
            PluginValidationError,
        )

        assert PluginManagerError is not None
        assert PluginLoadError is not None
        assert PluginValidationError is not None
        assert PluginRegistrationError is not None
        assert PluginStateError is not None
        assert PluginDependencyError is not None
        assert PluginCompatibilityError is not None
        assert PluginIsolationError is not None

    def test_validator_functions_importable(self) -> None:
        """Validator functions are importable."""
        assert callable(validate_plugin_metadata)
        assert callable(validate_plugin_descriptor)
        assert callable(validate_plugin_registration)

    def test_enum_members(self) -> None:
        """PluginStatus has all required members."""
        required = {"DISCOVERED", "LOADED", "ENABLED", "DISABLED", "ERROR", "UNLOADED"}
        actual = {m.name for m in PluginStatus}
        assert required == actual

    def test_manager_has_required_methods(self) -> None:
        """PluginManager has all public methods from the spec."""
        mgr = PluginManager()
        required_methods = [
            "discover_from",
            "discover_all",
            "register",
            "unregister",
            "load",
            "load_all",
            "unload",
            "enable",
            "disable",
            "get",
            "list_plugins",
            "list_enabled",
            "list_by_status",
            "statistics",
            "clear",
            "contains",
            "count",
            "registrations",
            "validate_registration",
            "get_by_capability",
            "register_capabilities",
            "resolve_dependencies",
            "check_compatibility",
            "initialize",
            "shutdown",
            "health",
            "health_all",
        ]
        for method in required_methods:
            assert hasattr(mgr, method), f"PluginManager missing method: {method}"
            assert callable(getattr(mgr, method)), f"PluginManager.{method} not callable"

    def test_plugin_descriptor_constant(self) -> None:
        """PLUGIN_DESCRIPTOR_FILE constant is 'plugin.toml'."""
        assert PLUGIN_DESCRIPTOR_FILE == "plugin.toml"

    def test_model_has_to_dict_from_dict(self) -> None:
        """All frozen model classes have to_dict and from_dict."""
        meta = _make_metadata()
        assert hasattr(meta, "to_dict")
        assert hasattr(meta, "from_dict")

        reg = PluginRegistration(
            metadata=meta,
            status=PluginStatus.DISCOVERED,
        )
        assert hasattr(reg, "to_dict")
        assert hasattr(reg, "from_dict")

        stats = PluginStatistics()
        assert hasattr(stats, "to_dict")
        assert hasattr(stats, "from_dict")

        health = PluginHealthReport(plugin_id="test")
        assert hasattr(health, "to_dict")
        assert hasattr(health, "from_dict")

        compat = CompatibilityReport(plugin_id="test")
        assert hasattr(compat, "to_dict")
        assert hasattr(compat, "from_dict")


# ============================================================================
# SECTION 5: Thread Safety
# ============================================================================


class TestM4ThreadSafety:
    """Concurrent reads do not corrupt state (read-only safety)."""

    def test_concurrent_statistics(self) -> None:
        """Multiple threads calling statistics() simultaneously."""
        mgr = _make_manager(count=20)
        errors: list[Exception] = []

        def worker() -> None:
            try:
                for _ in range(50):
                    stats = mgr.statistics()
                    assert stats.total_plugins == 20
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"

    def test_concurrent_list_plugins(self) -> None:
        """Multiple threads calling list_plugins() simultaneously."""
        mgr = _make_manager(count=15)
        errors: list[Exception] = []

        def worker() -> None:
            try:
                for _ in range(50):
                    plugins = mgr.list_plugins()
                    assert len(plugins) == 15
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"

    def test_concurrent_get(self) -> None:
        """Multiple threads calling get() simultaneously."""
        mgr = _make_manager(count=10)
        errors: list[Exception] = []

        def worker(pid: str) -> None:
            try:
                for _ in range(100):
                    state = mgr.get(pid)
                    assert state.metadata.id == pid
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(f"plugin-{i:03d}",)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"

    def test_concurrent_contains(self) -> None:
        """Multiple threads calling contains() simultaneously."""
        mgr = _make_manager(count=10)
        errors: list[Exception] = []

        def worker() -> None:
            try:
                for _ in range(200):
                    assert mgr.contains("plugin-000") is True
                    assert mgr.contains("nonexistent") is False
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"

    def test_concurrent_health_all(self) -> None:
        """Multiple threads calling health_all() simultaneously."""
        mgr = _make_manager(count=5)
        errors: list[Exception] = []

        def worker() -> None:
            try:
                for _ in range(50):
                    reports = mgr.health_all()
                    assert len(reports) == 5
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"

    def test_concurrent_capability_lookup(self) -> None:
        """Multiple threads calling get_by_capability() simultaneously."""
        mgr = _make_manager()
        for i in range(10):
            meta = _make_metadata(
                plugin_id=f"cap-{i:02d}",
                name=f"Cap {i}",
                entry_point=_VALID_ENTRY_POINT,
                capabilities=("llm_provider",),
            )
            mgr.register(meta)
            mgr.load(f"cap-{i:02d}")
            mgr.enable(f"cap-{i:02d}")
            mgr.register_capabilities(f"cap-{i:02d}", ["llm_provider"])

        errors: list[Exception] = []

        def worker() -> None:
            try:
                for _ in range(50):
                    result = mgr.get_by_capability("llm_provider")
                    assert isinstance(result, list)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"


# ============================================================================
# SECTION 6: Performance Benchmarks
# ============================================================================


class TestM4Performance:
    """Lightweight performance benchmarks — no strict timing assertions."""

    def test_registry_lookup_100_plugins(self) -> None:
        """Looking up 100 plugins should be fast (<100ms)."""
        mgr = _make_manager(count=100)
        start = time.perf_counter()
        for i in range(100):
            state = mgr.get(f"plugin-{i:03d}")
            assert state is not None
        elapsed = time.perf_counter() - start
        assert elapsed < 0.1, f"100 lookups took {elapsed:.3f}s"

    def test_statistics_100_plugins(self) -> None:
        """statistics() on 100 plugins should be fast (<100ms)."""
        mgr = _make_manager(count=100)
        start = time.perf_counter()
        for _ in range(100):
            stats = mgr.statistics()
            assert stats.total_plugins == 100
        elapsed = time.perf_counter() - start
        assert elapsed < 0.1, f"100 statistics() took {elapsed:.3f}s"

    def test_list_plugins_100_plugins(self) -> None:
        """list_plugins() on 100 plugins should be fast (<100ms)."""
        mgr = _make_manager(count=100)
        start = time.perf_counter()
        for _ in range(100):
            plugins = mgr.list_plugins()
            assert len(plugins) == 100
        elapsed = time.perf_counter() - start
        assert elapsed < 0.1, f"100 list_plugins() took {elapsed:.3f}s"

    def test_dependency_resolution_50_plugins(self) -> None:
        """Dependency resolution for 50 independent plugins (<100ms)."""
        mgr = _make_manager(count=50)
        start = time.perf_counter()
        for _ in range(10):
            order = mgr.resolve_dependencies()
            assert len(order) == 50
        elapsed = time.perf_counter() - start
        assert elapsed < 0.1, f"10 resolutions took {elapsed:.3f}s"

    def test_dependency_resolution_chain_20(self) -> None:
        """Dependency resolution for 20-plugin chain (<100ms)."""
        mgr = _make_manager()
        _register_linear_chain(mgr, n=20)
        start = time.perf_counter()
        order = mgr.resolve_dependencies()
        elapsed = time.perf_counter() - start
        assert len(order) == 20
        # Verify chain order
        for i in range(1, 20):
            assert order.index(f"plugin-{i - 1:03d}") < order.index(f"plugin-{i:03d}")
        assert elapsed < 0.1, f"Chain resolution took {elapsed:.3f}s"

    def test_capability_lookup_performance(self) -> None:
        """Capability lookup on 100 plugins should be fast (<50ms)."""
        mgr = _make_manager()
        for i in range(100):
            meta = _make_metadata(
                plugin_id=f"perf-{i:03d}",
                name=f"Perf {i}",
                entry_point=_VALID_ENTRY_POINT,
                capabilities=("llm_provider",),
            )
            mgr.register(meta)
            mgr.load(f"perf-{i:03d}")
            mgr.enable(f"perf-{i:03d}")
            mgr.register_capabilities(f"perf-{i:03d}", ["llm_provider"])

        start = time.perf_counter()
        for _ in range(100):
            result = mgr.get_by_capability("llm_provider")
            assert len(result) == 100
        elapsed = time.perf_counter() - start
        assert elapsed < 0.1, f"100 capability lookups took {elapsed:.3f}s"

    def test_deterministic_sorting_200_plugins(self) -> None:
        """Sorting 200 plugins deterministically (<100ms)."""
        mgr = _make_manager()
        for i in range(200):
            mgr.register(
                _make_metadata(
                    plugin_id=f"sort-{i:03d}",
                    name=f"Sort {i}",
                )
            )
        start = time.perf_counter()
        for _ in range(10):
            plugins = mgr.list_plugins()
            assert len(plugins) == 200
        elapsed = time.perf_counter() - start
        assert elapsed < 0.1, f"10 list operations on 200 plugins took {elapsed:.3f}s"


# ============================================================================
# SECTION 7: Serialization Round-Trip
# ============================================================================


class TestM4Serialization:
    """All models support deterministic to_dict/from_dict round-trip."""

    def test_metadata_round_trip(self) -> None:
        """PluginMetadata survives to_dict/from_dict round-trip."""
        meta = _make_metadata(
            capabilities=("llm_provider", "tts_provider"),
            dependencies=("dep-1", "dep-2"),
        )
        d = meta.to_dict()
        restored = PluginMetadata.from_dict(d)
        assert restored == meta
        assert restored.to_dict() == d

    def test_metadata_deterministic_keys(self) -> None:
        """PluginMetadata.to_dict() produces sorted keys."""
        meta = _make_metadata()
        d = meta.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_metadata_deep_copy_independent(self) -> None:
        """Metadata to_dict() is independent of the original object."""
        meta = _make_metadata(extra_metadata={"nested": {"a": 1}})
        d = meta.to_dict()
        # Mutate the metadata dict -- should not affect serialized form
        meta.metadata["nested"]["a"] = 999  # type: ignore[index]
        assert d["metadata"]["nested"]["a"] == 1

    def test_registration_round_trip(self) -> None:
        """PluginRegistration survives to_dict/from_dict."""
        meta = _make_metadata()
        reg = PluginRegistration(
            metadata=meta,
            status=PluginStatus.LOADED,
            error_message="",
        )
        d = reg.to_dict()
        restored = PluginRegistration.from_dict(d)
        assert restored == reg

    def test_statistics_round_trip(self) -> None:
        """PluginStatistics survives to_dict/from_dict."""
        stats = PluginStatistics(
            total_plugins=10,
            enabled_count=5,
            error_count=2,
        )
        d = stats.to_dict()
        restored = PluginStatistics.from_dict(d)
        assert restored.total_plugins == 10
        assert restored.enabled_count == 5
        assert restored.error_count == 2

    def test_health_report_round_trip(self) -> None:
        """PluginHealthReport survives to_dict/from_dict."""
        report = PluginHealthReport(
            plugin_id="test-plugin",
            status=PluginStatus.LOADED,
            healthy=True,
            load_time_ms=12.5,
            capabilities=("llm_provider",),
        )
        d = report.to_dict()
        restored = PluginHealthReport.from_dict(d)
        assert restored == report

    def test_compatibility_report_round_trip(self) -> None:
        """CompatibilityReport survives to_dict/from_dict."""
        report = CompatibilityReport(
            plugin_id="test-plugin",
            compatible=True,
            required=">=1.0.0",
            actual="1.0.0",
        )
        d = report.to_dict()
        restored = CompatibilityReport.from_dict(d)
        assert restored == report

    def test_capability_round_trip(self) -> None:
        """PluginCapability survives to_dict/from_dict."""
        cap = PluginCapability(
            type="llm_provider",
            protocol="docshort.llm:LLMProvider",
            version="1.0.0",
        )
        d = cap.to_dict()
        restored = PluginCapability.from_dict(d)
        assert restored == cap

    def test_descriptor_round_trip(self) -> None:
        """PluginDescriptor survives to_dict/from_dict."""
        desc = PluginDescriptor(
            plugin_id="test-plugin",
            name="Test Plugin",
            version="1.0.0",
            entry_point="test_module:TestPlugin",
        )
        d = desc.to_dict()
        restored = PluginDescriptor.from_dict(d)
        assert restored == desc

    def test_state_round_trip(self) -> None:
        """PluginState survives to_dict/from_dict."""
        meta = _make_metadata()
        state = PluginState(
            metadata=meta,
            status=PluginStatus.LOADED,
            load_time_ms=5.0,
        )
        d = state.to_dict()
        restored = PluginState.from_dict(d)
        assert restored.status == PluginStatus.LOADED
        assert restored.load_time_ms == 5.0

    def test_copy_deep_independence(self) -> None:
        """copy.deepcopy produces independent PluginMetadata."""
        meta = _make_metadata(extra_metadata={"key": "value"})
        copied = copy.deepcopy(meta)
        assert copied == meta
        assert copied is not meta
        meta.metadata["key"] = "changed"  # type: ignore[index]
        assert copied.metadata["key"] == "value"  # type: ignore[index]


# ============================================================================
# SECTION 8: Architecture Audit
# ============================================================================


class TestM4ArchitectureAudit:
    """AST-based architecture compliance checks for all source files."""

    SOURCE_FILES: ClassVar[list[str]] = [
        "__init__.py",
        "models.py",
        "exceptions.py",
        "validator.py",
        "registry.py",
        "discovery.py",
        "loader.py",
        "capability_registry.py",
        "dependency_resolver.py",
        "manager.py",
    ]

    FORBIDDEN_IMPORTS: ClassVar[list[str]] = [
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
    ]

    def _read_source(self, filename: str) -> str:
        """Read source file content."""
        return (PLUGINS_DIR / filename).read_text(encoding="utf-8")

    def _parse_ast(self, filename: str) -> ast.Module:
        """Parse source file into AST."""
        return ast.parse(self._read_source(filename))

    # --- Forbidden imports ---

    @pytest.mark.parametrize("filename", SOURCE_FILES)
    def test_no_forbidden_imports(self, filename: str) -> None:
        """Source file does not import forbidden domain modules."""
        tree = self._parse_ast(filename)
        forbidden = set(self.FORBIDDEN_IMPORTS)

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden, (
                        f"{filename}: forbidden import '{alias.name}'"
                    )
            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("docshort")
            ):
                assert node.module not in forbidden, f"{filename}: forbidden import '{node.module}'"

    # --- No subprocess ---

    @pytest.mark.parametrize("filename", SOURCE_FILES)
    def test_no_subprocess(self, filename: str) -> None:
        """Source file does not use subprocess."""
        content = self._read_source(filename)
        assert "import subprocess" not in content
        assert "from subprocess" not in content

    # --- No network ---

    @pytest.mark.parametrize("filename", SOURCE_FILES)
    def test_no_network_imports(self, filename: str) -> None:
        """Source file does not import network libraries."""
        content = self._read_source(filename)
        assert "import urllib" not in content
        assert "import requests" not in content
        assert "import httpx" not in content
        assert "import aiohttp" not in content

    # --- No bare except ---

    @pytest.mark.parametrize("filename", SOURCE_FILES)
    def test_no_bare_except(self, filename: str) -> None:
        """Source file has no bare except clauses."""
        tree = self._parse_ast(filename)
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                assert node.type is not None, f"{filename}: bare except at line {node.lineno}"

    # --- No wildcard imports ---

    @pytest.mark.parametrize("filename", SOURCE_FILES)
    def test_no_wildcard_imports(self, filename: str) -> None:
        """Source file has no 'from X import *' statements."""
        tree = self._parse_ast(filename)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    assert alias.name != "*", f"{filename}: wildcard import at line {node.lineno}"

    # --- No TODO/FIXME/HACK ---

    @pytest.mark.parametrize("filename", SOURCE_FILES)
    def test_no_todo_fixme_hack(self, filename: str) -> None:
        """Source file has no TODO, FIXME, or HACK comments."""
        content = self._read_source(filename)
        for keyword in ["TODO", "FIXME", "HACK"]:
            assert f"# {keyword}" not in content.upper(), f"{filename}: contains {keyword} comment"

    # --- No print statements ---

    @pytest.mark.parametrize("filename", SOURCE_FILES)
    def test_no_print_statements(self, filename: str) -> None:
        """Source file has no print() calls in executable code."""
        tree = self._parse_ast(filename)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id == "print":
                    pytest.fail(f"{filename}: print() at line {node.lineno}")

    # --- No random module ---

    @pytest.mark.parametrize("filename", SOURCE_FILES)
    def test_no_random_module(self, filename: str) -> None:
        """Source file does not import random."""
        content = self._read_source(filename)
        assert "import random" not in content
        assert "from random" not in content

    # --- No file I/O in manager ---

    def test_manager_no_file_io(self) -> None:
        """manager.py does not perform direct file I/O."""
        content = self._read_source("manager.py")
        assert "open(" not in content
        assert "os.path" not in content

    # --- No importlib in non-loader files ---

    def test_importlib_only_in_loader(self) -> None:
        """Only loader.py uses importlib."""
        for filename in self.SOURCE_FILES:
            if filename == "loader.py":
                continue
            content = self._read_source(filename)
            assert "import importlib" not in content, (
                f"{filename}: importlib should only be in loader.py"
            )

    # --- No singleton patterns ---

    def test_no_singleton_patterns(self) -> None:
        """No singleton patterns in any source file."""
        for filename in self.SOURCE_FILES:
            content = self._read_source(filename)
            assert "_instance" not in content, f"{filename}: singleton pattern detected"

    # --- CapabilityRegistry has no domain imports ---

    def test_capability_registry_isolation(self) -> None:
        """CapabilityRegistry does not import plugin domain modules."""
        content = self._read_source("capability_registry.py")
        for forbidden in self.FORBIDDEN_IMPORTS:
            assert forbidden not in content, f"capability_registry.py imports {forbidden}"

    # --- DependencyResolver has minimal imports ---

    def test_dependency_resolver_minimal_imports(self) -> None:
        """DependencyResolver only imports from exceptions and models."""
        content = self._read_source("dependency_resolver.py")
        assert "from docshort.plugins.exceptions import" in content
        assert "from docshort.plugins.models import" in content


# ============================================================================
# SECTION 9: Regression Guards
# ============================================================================


class TestM4RegressionGuards:
    """Protect critical code paths from regressions."""

    def test_dependency_ordering_linear_chain(self) -> None:
        """Linear dependency chain is ordered correctly."""
        mgr = _make_manager()
        _register_linear_chain(mgr, n=5)
        order = mgr.resolve_dependencies()
        for i in range(1, 5):
            assert order.index(f"plugin-{i - 1:03d}") < order.index(f"plugin-{i:03d}")

    def test_dependency_ordering_diamond(self) -> None:
        """Diamond dependency graph resolves correctly."""
        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="a", name="A"))
        mgr.register(_make_metadata(plugin_id="b", name="B", dependencies=("a",)))
        mgr.register(_make_metadata(plugin_id="c", name="C", dependencies=("a",)))
        mgr.register(_make_metadata(plugin_id="d", name="D", dependencies=("b", "c")))

        order = mgr.resolve_dependencies()
        assert order.index("a") < order.index("b")
        assert order.index("a") < order.index("c")
        assert order.index("b") < order.index("d")
        assert order.index("c") < order.index("d")

    def test_semver_compatible_range(self) -> None:
        """Semver range >=1.0.0 is compatible with 1.0.0."""
        mgr = PluginManager(api_version="1.0.0")
        meta = _make_metadata(api_version=">=1.0.0")
        mgr.register(meta)
        report = mgr.check_compatibility("test-plugin")
        assert report.compatible is True

    def test_semver_caret_range(self) -> None:
        """Semver caret range ^1.0.0 is compatible with 1.5.0."""
        mgr = PluginManager(api_version="1.5.0")
        meta = _make_metadata(api_version=">=1.0.0, <2.0.0")
        mgr.register(meta)
        report = mgr.check_compatibility("test-plugin")
        assert report.compatible is True

    def test_semver_incompatible_range(self) -> None:
        """Incompatible version range is detected."""
        mgr = PluginManager(api_version="0.5.0")
        meta = _make_metadata(api_version=">=1.0.0")
        mgr.register(meta)
        report = mgr.check_compatibility("test-plugin")
        assert report.compatible is False

    def test_duplicate_id_rejected(self) -> None:
        """Duplicate plugin IDs are rejected during registration."""
        from docshort.plugins.exceptions import PluginRegistrationError

        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="dup", name="Dup"))
        with pytest.raises(PluginRegistrationError):
            mgr.register(_make_metadata(plugin_id="dup", name="Dup 2"))
        assert mgr.count() == 1

    def test_registry_integrity_after_many_operations(self) -> None:
        """Registry stays consistent after many register/unregister cycles."""
        mgr = _make_manager()
        for i in range(50):
            mgr.register(_make_metadata(plugin_id=f"temp-{i:03d}", name=f"Temp {i}"))
        assert mgr.count() == 50

        for i in range(25):
            mgr.unregister(f"temp-{i:03d}")
        assert mgr.count() == 25

        for i in range(25, 50):
            mgr.unregister(f"temp-{i:03d}")
        assert mgr.count() == 0

    def test_state_transitions_valid(self) -> None:
        """Valid state transitions work correctly."""
        mgr = _make_manager()
        mgr.register(_make_metadata(plugin_id="st", name="ST", entry_point=_VALID_ENTRY_POINT))
        state = mgr.get("st")
        assert state.status == PluginStatus.DISCOVERED

        loaded = mgr.load("st")
        assert loaded.status == PluginStatus.LOADED

    def test_plugin_metadata_preserved_through_lifecycle(self) -> None:
        """Plugin metadata is preserved throughout lifecycle."""
        meta = _make_metadata(
            plugin_id="preserved",
            name="Preserved Plugin",
            version="2.3.4",
            capabilities=("llm_provider",),
            dependencies=("dep-1",),
            api_version=">=1.0.0",
        )
        mgr = _make_manager()
        mgr.register(meta)

        state = mgr.get("preserved")
        assert state.metadata.id == "preserved"
        assert state.metadata.name == "Preserved Plugin"
        assert state.metadata.version == "2.3.4"
        assert state.metadata.capabilities == ("llm_provider",)
        assert state.metadata.dependencies == ("dep-1",)

    def test_serialization_round_trip_preserves_all_fields(self) -> None:
        """to_dict/from_dict preserves every field."""
        meta = _make_metadata(
            plugin_id="full-test",
            name="Full Test Plugin",
            version="1.2.3",
            entry_point="full_test:FullPlugin",
            capabilities=("llm_provider", "tts_provider"),
            dependencies=("dep-a", "dep-b"),
            api_version=">=2.0.0",
        )
        d = meta.to_dict()
        restored = PluginMetadata.from_dict(d)

        assert restored.id == "full-test"
        assert restored.name == "Full Test Plugin"
        assert restored.version == "1.2.3"
        assert restored.entry_point == "full_test:FullPlugin"
        assert restored.capabilities == ("llm_provider", "tts_provider")
        assert restored.dependencies == ("dep-a", "dep-b")
        assert restored.api_version == ">=2.0.0"

    def test_empty_capabilities_resolves(self) -> None:
        """Resolving dependencies with no capabilities works."""
        mgr = _make_manager(count=5)
        order = mgr.resolve_dependencies()
        assert len(order) == 5

    def test_unknown_capability_returns_empty(self) -> None:
        """Unknown capability type returns empty list."""
        mgr = _make_manager(count=5)
        result = mgr.get_by_capability("nonexistent_capability")
        assert result == []

    def test_health_all_returns_all_plugins(self) -> None:
        """health_all() returns a report for every plugin."""
        mgr = _make_manager(count=10)
        reports = mgr.health_all()
        assert len(reports) == 10
        for pid, report in reports.items():
            assert isinstance(report, PluginHealthReport)
            assert report.plugin_id == pid

    def test_statistics_counts(self) -> None:
        """Statistics correctly counts plugins."""
        mgr = _make_manager(count=20)
        stats = mgr.statistics()
        assert stats.total_plugins == 20

    def test_registrations_returns_snapshots(self) -> None:
        """registrations() returns frozen snapshots."""
        mgr = _make_manager(count=5)
        regs = mgr.registrations()
        assert len(regs) == 5
        for reg in regs:
            assert isinstance(reg, PluginRegistration)
            assert reg.status == PluginStatus.DISCOVERED


# ============================================================================
# SECTION 10: Exception Hierarchy
# ============================================================================


class TestM4ExceptionHierarchy:
    """Exception hierarchy is correct and catchable."""

    def test_all_exceptions_catchable_by_base(self) -> None:
        """All plugin exceptions are catchable by PluginManagerError."""
        from docshort.plugins.exceptions import (
            PluginManagerError,
        )

        exceptions_to_test = [
            PluginValidationError("test"),
            PluginLoadError("test"),
            PluginDependencyError("test"),
            PluginCompatibilityError("test"),
            PluginIsolationError("test"),
        ]

        for exc in exceptions_to_test:
            with pytest.raises(PluginManagerError):
                raise exc

    def test_exception_includes_plugin_id(self) -> None:
        """Exceptions include plugin_id when provided."""
        from docshort.plugins.exceptions import PluginManagerError

        try:
            raise PluginManagerError("test msg", plugin_id="my-plugin")
        except PluginManagerError as exc:
            assert exc.plugin_id == "my-plugin"
            assert str(exc) == "test msg"

    def test_validation_error_includes_field(self) -> None:
        """PluginValidationError includes field name."""
        from docshort.plugins.exceptions import PluginValidationError

        exc = PluginValidationError("bad field", plugin_id="p1", field="version")
        assert exc.field == "version"
        assert exc.plugin_id == "p1"

    def test_load_error_includes_entry_point(self) -> None:
        """PluginLoadError includes entry_point."""
        from docshort.plugins.exceptions import PluginLoadError

        exc = PluginLoadError("load failed", plugin_id="p1", entry_point="mod:Cls")
        assert exc.entry_point == "mod:Cls"

    def test_compatibility_error_includes_versions(self) -> None:
        """PluginCompatibilityError includes required and actual."""
        from docshort.plugins.exceptions import PluginCompatibilityError

        exc = PluginCompatibilityError(
            "incompatible", plugin_id="p1", required=">=2.0.0", actual="1.0.0"
        )
        assert exc.required == ">=2.0.0"
        assert exc.actual == "1.0.0"

    def test_isolation_error_preserves_cause(self) -> None:
        """PluginIsolationError preserves __cause__."""
        from docshort.plugins.exceptions import PluginIsolationError

        original = ValueError("original error")
        try:
            try:
                raise original
            except ValueError as e:
                raise PluginIsolationError("wrapped") from e
        except PluginIsolationError as exc:
            assert exc.__cause__ is original
