"""Comprehensive tests for Plugin Dependency Resolver (TASK-015 Milestone 2).

Tests cover:

    - PluginDependencyResolver construction
    - resolve() -- basic topological sorting
    - resolve() -- circular dependency detection
    - resolve() -- missing dependency detection
    - resolve() -- deterministic output
    - detect_cycles() -- cycle identification
    - get_load_order() -- targeted subset resolution
    - Edge cases
    - Architecture boundaries (no forbidden imports)

Target: 50-65 tests.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

from docshort.plugins.dependency_resolver import PluginDependencyResolver
from docshort.plugins.exceptions import PluginDependencyError
from docshort.plugins.models import PluginMetadata

# ============================================================================
# Helpers
# ============================================================================


def _make_metadata(
    id: str,
    dependencies: tuple[str, ...] = (),
    **kwargs: object,
) -> PluginMetadata:
    """Create a PluginMetadata with minimal boilerplate.

    Required fields ``name``, ``version``, and ``entry_point`` are
    auto-generated from *id* unless overridden.
    """
    defaults: dict[str, object] = {
        "id": id,
        "name": f"Plugin {id}",
        "version": "1.0.0",
        "entry_point": f"{id.replace('-', '_')}:PluginClass",
        "dependencies": dependencies,
    }
    defaults.update(kwargs)
    return PluginMetadata(**defaults)  # type: ignore[arg-type]


# ============================================================================
# Construction tests
# ============================================================================


class TestDependencyResolverConstruction:
    """Tests for PluginDependencyResolver construction."""

    def test_new_resolver_is_independent(self) -> None:
        """Two resolver instances share no state."""
        r1 = PluginDependencyResolver()
        r2 = PluginDependencyResolver()
        meta = [_make_metadata("a")]
        r1.resolve(meta)
        result = r2.resolve(meta)
        assert result == ["a"]

    def test_multiple_resolvers_produce_same_result(self) -> None:
        """Multiple resolver instances produce identical results for same input."""
        plugins = [_make_metadata("a"), _make_metadata("b", dependencies=("a",))]
        results = [PluginDependencyResolver().resolve(plugins) for _ in range(5)]
        assert all(r == results[0] for r in results)


# ============================================================================
# resolve() -- basic tests
# ============================================================================


class TestDependencyResolverResolveBasic:
    """Tests for PluginDependencyResolver.resolve() -- basic sorting."""

    def test_empty_list(self) -> None:
        """Resolving an empty list returns an empty list."""
        resolver = PluginDependencyResolver()
        assert resolver.resolve([]) == []

    def test_single_plugin_no_dependencies(self) -> None:
        """A single plugin with no dependencies loads immediately."""
        resolver = PluginDependencyResolver()
        result = resolver.resolve([_make_metadata("a")])
        assert result == ["a"]

    def test_two_plugins_with_dependency(self) -> None:
        """Plugin B depends on A; A must load first."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        result = resolver.resolve([a, b])
        assert result == ["a", "b"]

    def test_two_plugins_reverse_input_order(self) -> None:
        """B given before A in input still resolves A first."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        result = resolver.resolve([b, a])
        assert result == ["a", "b"]

    def test_three_plugin_chain(self) -> None:
        """Chain A -> B -> C: A loads first, then B, then C."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("b",))
        result = resolver.resolve([a, b, c])
        assert result == ["a", "b", "c"]

    def test_three_plugin_chain_reverse_input(self) -> None:
        """Chain A -> B -> C given in reverse input order still correct."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("b",))
        result = resolver.resolve([c, b, a])
        assert result == ["a", "b", "c"]

    def test_diamond_dependency(self) -> None:
        """Diamond: D depends on B and C; B and C both depend on A."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("a",))
        d = _make_metadata("d", dependencies=("b", "c"))
        result = resolver.resolve([a, b, c, d])
        assert result[0] == "a"
        assert result.index("b") < result.index("d")
        assert result.index("c") < result.index("d")
        assert len(result) == 4

    def test_independent_plugins_sorted_alphabetically(self) -> None:
        """Plugins with no dependencies are sorted alphabetically."""
        resolver = PluginDependencyResolver()
        plugins = [_make_metadata("z"), _make_metadata("a"), _make_metadata("m")]
        result = resolver.resolve(plugins)
        assert result == ["a", "m", "z"]

    def test_multiple_roots(self) -> None:
        """Two independent roots with separate chains."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        x = _make_metadata("x")
        y = _make_metadata("y", dependencies=("x",))
        result = resolver.resolve([a, b, x, y])
        assert result.index("a") < result.index("b")
        assert result.index("x") < result.index("y")
        assert len(result) == 4

    def test_plugin_with_multiple_dependencies(self) -> None:
        """Plugin depending on two independent plugins loads after both."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b")
        c = _make_metadata("c", dependencies=("a", "b"))
        result = resolver.resolve([a, b, c])
        assert result.index("a") < result.index("c")
        assert result.index("b") < result.index("c")

    def test_result_returns_plugin_ids(self) -> None:
        """Result list contains strings, not PluginMetadata objects."""
        resolver = PluginDependencyResolver()
        result = resolver.resolve([_make_metadata("a")])
        assert isinstance(result[0], str)

    def test_result_length_matches_input(self) -> None:
        """Result length equals input length for valid input."""
        resolver = PluginDependencyResolver()
        plugins = [_make_metadata("a"), _make_metadata("b"), _make_metadata("c")]
        assert len(resolver.resolve(plugins)) == 3


# ============================================================================
# resolve() -- circular dependency tests
# ============================================================================


class TestDependencyResolverResolveCircular:
    """Tests for PluginDependencyResolver.resolve() -- circular deps."""

    def test_direct_cycle(self) -> None:
        """A -> B -> A raises PluginDependencyError."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("b",))
        b = _make_metadata("b", dependencies=("a",))
        with pytest.raises(PluginDependencyError, match="Circular"):
            resolver.resolve([a, b])

    def test_indirect_cycle(self) -> None:
        """A -> B -> C -> A raises PluginDependencyError."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("c",))
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("b",))
        with pytest.raises(PluginDependencyError, match="Circular"):
            resolver.resolve([a, b, c])

    def test_self_dependency(self) -> None:
        """A -> A (self-cycle) raises PluginDependencyError."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("a",))
        with pytest.raises(PluginDependencyError, match="Circular"):
            resolver.resolve([a])

    def test_cycle_error_includes_plugin_id(self) -> None:
        """Circular dependency error includes plugin_id attribute."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("b",))
        b = _make_metadata("b", dependencies=("a",))
        with pytest.raises(PluginDependencyError) as exc_info:
            resolver.resolve([a, b])
        assert exc_info.value.plugin_id is not None

    def test_four_node_cycle(self) -> None:
        """A -> B -> C -> D -> A raises PluginDependencyError."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("d",))
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("b",))
        d = _make_metadata("d", dependencies=("c",))
        with pytest.raises(PluginDependencyError, match="Circular"):
            resolver.resolve([a, b, c, d])


# ============================================================================
# resolve() -- missing dependency tests
# ============================================================================


class TestDependencyResolverResolveMissing:
    """Tests for PluginDependencyResolver.resolve() -- missing deps."""

    def test_missing_single_dependency(self) -> None:
        """Depending on a plugin not in the list raises PluginDependencyError."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("nonexistent",))
        with pytest.raises(PluginDependencyError, match="missing"):
            resolver.resolve([a])

    def test_missing_multiple_dependencies(self) -> None:
        """Depending on multiple missing plugins raises PluginDependencyError."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("x", "y"))
        with pytest.raises(PluginDependencyError, match="missing"):
            resolver.resolve([a])

    def test_partial_missing_dependencies(self) -> None:
        """Some deps exist, some don't; raises PluginDependencyError."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a", "nonexistent"))
        with pytest.raises(PluginDependencyError, match="missing"):
            resolver.resolve([a, b])

    def test_missing_error_includes_plugin_id(self) -> None:
        """Missing dep error includes the dependent plugin's ID."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("my-plugin", dependencies=("ghost",))
        with pytest.raises(PluginDependencyError) as exc_info:
            resolver.resolve([a])
        assert exc_info.value.plugin_id == "my-plugin"

    def test_missing_error_includes_dependency(self) -> None:
        """Missing dep error includes the missing dependency ID."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("missing-dep",))
        with pytest.raises(PluginDependencyError) as exc_info:
            resolver.resolve([a])
        assert exc_info.value.dependency == "missing-dep"


# ============================================================================
# resolve() -- deterministic tests
# ============================================================================


class TestDependencyResolverResolveDeterministic:
    """Tests for PluginDependencyResolver.resolve() -- determinism."""

    def test_same_input_same_output(self) -> None:
        """Same metadata list produces identical output."""
        resolver = PluginDependencyResolver()
        plugins = [_make_metadata("c"), _make_metadata("a"), _make_metadata("b")]
        r1 = resolver.resolve(plugins)
        r2 = resolver.resolve(plugins)
        assert r1 == r2

    def test_one_hundred_identical_runs(self) -> None:
        """100 calls with the same input produce identical output."""
        resolver = PluginDependencyResolver()
        plugins = [
            _make_metadata("z"),
            _make_metadata("m"),
            _make_metadata("a"),
            _make_metadata("b", dependencies=("a",)),
            _make_metadata("y", dependencies=("m",)),
        ]
        baseline = resolver.resolve(plugins)
        for _ in range(100):
            assert resolver.resolve(plugins) == baseline

    def test_alphabetical_tie_breaking(self) -> None:
        """When two plugins have equal in-degree, alphabetical order wins."""
        resolver = PluginDependencyResolver()
        plugins = [_make_metadata("c"), _make_metadata("a"), _make_metadata("b")]
        result = resolver.resolve(plugins)
        assert result == ["a", "b", "c"]

    def test_different_input_order_same_result(self) -> None:
        """Input ordering does not affect output ordering."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("b",))
        order1 = resolver.resolve([a, b, c])
        order2 = resolver.resolve([c, a, b])
        order3 = resolver.resolve([b, c, a])
        assert order1 == order2 == order3 == ["a", "b", "c"]

    def test_diamond_deterministic(self) -> None:
        """Diamond graph produces identical output regardless of input order."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("a",))
        d = _make_metadata("d", dependencies=("b", "c"))
        all_perms = [
            [a, b, c, d],
            [d, c, b, a],
            [c, d, a, b],
            [b, a, d, c],
        ]
        results = [resolver.resolve(p) for p in all_perms]
        assert all(r == results[0] for r in results)

    def test_large_set_deterministic(self) -> None:
        """20 plugins in random order produce same output every time."""
        resolver = PluginDependencyResolver()
        plugins = [_make_metadata(f"p{i}") for i in range(20)]
        reversed_input = list(reversed(plugins))
        r1 = resolver.resolve(plugins)
        r2 = resolver.resolve(reversed_input)
        assert r1 == r2
        assert r1 == sorted(r1)


# ============================================================================
# detect_cycles() tests
# ============================================================================


class TestDependencyResolverDetectCycles:
    """Tests for PluginDependencyResolver.detect_cycles()."""

    def test_empty_list(self) -> None:
        """Empty list returns no cycles."""
        resolver = PluginDependencyResolver()
        assert resolver.detect_cycles([]) == []

    def test_no_cycles(self) -> None:
        """A valid DAG returns no cycles."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("a",))
        assert resolver.detect_cycles([a, b, c]) == []

    def test_direct_cycle_detected(self) -> None:
        """A -> B -> A is detected as a cycle."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("b",))
        b = _make_metadata("b", dependencies=("a",))
        cycles = resolver.detect_cycles([a, b])
        assert len(cycles) >= 1
        cycle_ids = set(cycles[0])
        assert "a" in cycle_ids and "b" in cycle_ids

    def test_indirect_cycle_detected(self) -> None:
        """A -> B -> C -> A is detected as a cycle."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("c",))
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("b",))
        cycles = resolver.detect_cycles([a, b, c])
        assert len(cycles) >= 1
        cycle_ids = set(cycles[0])
        assert cycle_ids == {"a", "b", "c"}

    def test_multiple_independent_cycles(self) -> None:
        """Two separate cycles in the graph are both detected."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("b",))
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("d",))
        d = _make_metadata("d", dependencies=("c",))
        cycles = resolver.detect_cycles([a, b, c, d])
        assert len(cycles) == 2

    def test_self_cycle_detected(self) -> None:
        """Self-dependency A -> A is detected as a cycle."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("a",))
        cycles = resolver.detect_cycles([a])
        assert len(cycles) >= 1

    def test_no_false_positive_on_linear_chain(self) -> None:
        """Linear chain A -> B -> C has no cycles."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("b",))
        assert resolver.detect_cycles([a, b, c]) == []

    def test_cycle_with_extra_non_cyclic_plugins(self) -> None:
        """Cycle among some plugins does not flag non-cyclic ones."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("b",))
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c")
        d = _make_metadata("d", dependencies=("c",))
        cycles = resolver.detect_cycles([a, b, c, d])
        assert len(cycles) >= 1
        for cycle in cycles:
            assert set(cycle) <= {"a", "b"}


# ============================================================================
# get_load_order() tests
# ============================================================================


class TestDependencyResolverGetLoadOrder:
    """Tests for PluginDependencyResolver.get_load_order()."""

    def test_all_plugins_same_as_resolve(self) -> None:
        """target_ids=None resolves all, same as resolve()."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c")
        expected = resolver.resolve([a, b, c])
        result = resolver.get_load_order([a, b, c], target_ids=None)
        assert result == expected

    def test_specific_subset(self) -> None:
        """Only the targeted plugin and its deps are included."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c")
        result = resolver.get_load_order([a, b, c], target_ids=["b"])
        assert result == ["a", "b"]
        assert "c" not in result

    def test_subset_with_transitive_deps(self) -> None:
        """Transitive dependencies are included."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("b",))
        d = _make_metadata("d")
        result = resolver.get_load_order([a, b, c, d], target_ids=["c"])
        assert result == ["a", "b", "c"]
        assert "d" not in result

    def test_target_ids_none_defaults_to_all(self) -> None:
        """Omitting target_ids defaults to resolving all plugins."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        result = resolver.get_load_order([a, b])
        assert result == ["a", "b"]

    def test_empty_target_ids(self) -> None:
        """Empty target_ids list resolves to nothing."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b")
        result = resolver.get_load_order([a, b], target_ids=[])
        assert result == []

    def test_multiple_targets(self) -> None:
        """Multiple targets include all transitive deps of each."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b")
        c = _make_metadata("c", dependencies=("a",))
        d = _make_metadata("d", dependencies=("b",))
        result = resolver.get_load_order([a, b, c, d], target_ids=["c", "d"])
        assert len(result) == 4
        assert result.index("a") < result.index("c")
        assert result.index("b") < result.index("d")

    def test_target_with_shared_dependency(self) -> None:
        """Two targets sharing a dependency include it only once."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("a",))
        result = resolver.get_load_order([a, b, c], target_ids=["b", "c"])
        assert result.count("a") == 1
        assert len(result) == 3


# ============================================================================
# Edge case tests
# ============================================================================


class TestDependencyResolverEdgeCases:
    """Edge case tests for PluginDependencyResolver."""

    def test_many_plugins(self) -> None:
        """Resolver handles 50 plugins with chained dependencies."""
        resolver = PluginDependencyResolver()
        plugins = [_make_metadata("p-00")]
        for i in range(1, 50):
            plugins.append(_make_metadata(f"p-{i:02d}", dependencies=(f"p-{i - 1:02d}",)))
        result = resolver.resolve(plugins)
        assert len(result) == 50
        for i in range(49):
            assert result.index(f"p-{i:02d}") < result.index(f"p-{i + 1:02d}")

    def test_plugins_with_empty_dependency_strings(self) -> None:
        """Dependencies tuple containing empty strings treated as missing."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("",))
        with pytest.raises(PluginDependencyError, match="missing"):
            resolver.resolve([a])

    def test_plugins_declared_not_in_list(self) -> None:
        """A plugin that is a dependency target but not in the list."""
        resolver = PluginDependencyResolver()
        b = _make_metadata("b", dependencies=("a",))
        with pytest.raises(PluginDependencyError, match="missing"):
            resolver.resolve([b])

    def test_complex_dag(self) -> None:
        """Complex DAG with multiple paths resolves correctly."""
        resolver = PluginDependencyResolver()
        #       a       b
        #      / \     / \
        #     c   d   e   f
        #      \ /     \ /
        #       g       h
        #        \     /
        #          i
        a = _make_metadata("a")
        b = _make_metadata("b")
        c = _make_metadata("c", dependencies=("a",))
        d = _make_metadata("d", dependencies=("a",))
        e = _make_metadata("e", dependencies=("b",))
        f = _make_metadata("f", dependencies=("b",))
        g = _make_metadata("g", dependencies=("c", "d"))
        h = _make_metadata("h", dependencies=("e", "f"))
        i = _make_metadata("i", dependencies=("g", "h"))
        result = resolver.resolve([a, b, c, d, e, f, g, h, i])
        assert len(result) == 9
        assert result.index("a") < result.index("c")
        assert result.index("a") < result.index("d")
        assert result.index("b") < result.index("e")
        assert result.index("b") < result.index("f")
        assert result.index("c") < result.index("g")
        assert result.index("d") < result.index("g")
        assert result.index("e") < result.index("h")
        assert result.index("f") < result.index("h")
        assert result.index("g") < result.index("i")
        assert result.index("h") < result.index("i")

    def test_fan_out_dependency(self) -> None:
        """One root with 10 dependents all loaded after root."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a")
        dependents = [_make_metadata(f"d{i}", dependencies=("a",)) for i in range(10)]
        plugins = [a, *dependents]
        result = resolver.resolve(plugins)
        assert len(result) == 11
        assert result[0] == "a"
        for i in range(10):
            assert result.index(f"d{i}") > result.index("a")

    def test_hybrid_cycle_and_valid(self) -> None:
        """Cycle involving some plugins while others are valid raises error."""
        resolver = PluginDependencyResolver()
        a = _make_metadata("a", dependencies=("b",))
        b = _make_metadata("b", dependencies=("a",))
        c = _make_metadata("c", dependencies=("a",))
        with pytest.raises(PluginDependencyError, match="Circular"):
            resolver.resolve([a, b, c])


# ============================================================================
# Architecture boundary tests
# ============================================================================


class TestDependencyResolverArchitectureBoundaries:
    """Tests verifying architectural constraints of the resolver."""

    def test_no_domain_specific_imports(self) -> None:
        """Resolver module must not import domain-specific modules."""
        src = (
            pathlib.Path(__file__).resolve().parent.parent
            / "docshort"
            / "plugins"
            / "dependency_resolver.py"
        )
        tree = ast.parse(src.read_text())
        forbidden = {
            "docshort.plugins.registry",
            "docshort.plugins.manager",
            "docshort.plugins.loader",
            "docshort.plugins.isolation",
            "docshort.plugins.lifecycle",
            "docshort.plugins.health",
            "docshort.plugins.statistics",
            "docshort.plugins.discovery",
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden, f"Forbidden import: {alias.name}"
            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("docshort.plugins")
            ):
                assert node.module not in forbidden, f"Forbidden import: {node.module}"

    def test_no_importlib_usage(self) -> None:
        """Resolver module must not import importlib."""
        src = (
            pathlib.Path(__file__).resolve().parent.parent
            / "docshort"
            / "plugins"
            / "dependency_resolver.py"
        )
        tree = ast.parse(src.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "importlib" not in alias.name
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert "importlib" not in node.module

    def test_only_allowed_imports(self) -> None:
        """Resolver imports only collections, exceptions, and models."""
        src = (
            pathlib.Path(__file__).resolve().parent.parent
            / "docshort"
            / "plugins"
            / "dependency_resolver.py"
        )
        tree = ast.parse(src.read_text())
        allowed_third_party = {
            "docshort.plugins.exceptions",
            "docshort.plugins.models",
        }
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("docshort.plugins")
            ):
                assert node.module in allowed_third_party, f"Unexpected import: {node.module}"
