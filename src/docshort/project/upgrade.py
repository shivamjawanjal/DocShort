"""Version migration pipeline for DocShort projects.

Manages schema evolution of ``project.yaml`` across DocShort versions.
Each migration step transforms project data from version N to N+1.
Steps are idempotent and registered in a central mapping.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from docshort.project.exceptions import UpgradeError

logger = logging.getLogger("docshort.project.upgrade")

_MigrationFunc = Callable[[dict[str, Any]], dict[str, Any]]

_MIGRATIONS: dict[tuple[str, str], _MigrationFunc] = {}


def register_migration(
    from_version: str, to_version: str, func: _MigrationFunc
) -> None:
    """Register a migration step from *from_version* to *to_version*.

    Args:
        from_version: Source schema version.
        to_version: Target schema version.
        func: Migration function transforming a metadata dict.

    Raises:
        ValueError: If a migration for this version pair is already registered.

    """
    key = (from_version, to_version)
    if key in _MIGRATIONS:
        raise ValueError(f"Migration from {from_version} to {to_version} already registered")
    _MIGRATIONS[key] = func
    logger.debug("Registered migration: %s -> %s", from_version, to_version)


def migration_step(
    from_version: str, to_version: str
) -> Callable[[_MigrationFunc], _MigrationFunc]:
    """Register a migration step via decorator.

    Usage::

        @migration_step("1.0.0", "1.1.0")
        def migrate_v1_to_v1_1(data: dict[str, Any]) -> dict[str, Any]:
            data["new_field"] = "default"
            return data

    """
    def decorator(func: _MigrationFunc) -> _MigrationFunc:
        register_migration(from_version, to_version, func)
        return func
    return decorator


def run_migrations(
    data: dict[str, Any],
    from_version: str,
    to_version: str,
) -> dict[str, Any]:
    """Run migration pipeline from *from_version* to *to_version*.

    Walks through each intermediate version step sequentially. Each step
    is idempotent — re-running the same step is safe.

    Args:
        data: The raw project metadata dict to migrate.
        from_version: Current schema version.
        to_version: Target schema version.

    Returns:
        The migrated metadata dict.

    Raises:
        UpgradeError: If any migration step fails.

    """
    if from_version == to_version:
        return data

    version_path = _compute_version_path(from_version, to_version)
    if not version_path:
        raise UpgradeError(
            from_version,
            to_version,
            f"No migration path from {from_version} to {to_version}",
        )

    current_data = dict(data)
    current_version = from_version

    for step_version in version_path:
        next_version = step_version
        key = (current_version, next_version)
        func = _MIGRATIONS.get(key)
        if func is None:
            raise UpgradeError(
                current_version,
                next_version,
                "No migration function registered for this step",
            )

        try:
            logger.info(
                "Running migration: %s -> %s",
                current_version,
                next_version,
            )
            current_data = func(current_data)
            current_data["version"] = next_version
            current_version = next_version
        except Exception as exc:
            raise UpgradeError(
                current_version,
                next_version,
                f"Migration failed: {exc}",
            ) from exc

    return current_data


def _compute_version_path(from_version: str, to_version: str) -> list[str]:
    """Compute the list of intermediate versions between *from_version* and *to_version*.

    Uses a simple numeric stepping strategy: ``1.0.0 -> 1.1.0 -> 1.2.0``, etc.
    This is a placeholder for a more sophisticated version resolution strategy
    once the actual version history grows.

    For MVP, only direct migration steps registered in _MIGRATIONS are used.
    The path is determined by finding a chain of known steps.

    """
    from packaging.version import parse as parse_version

    fv = parse_version(from_version)
    tv = parse_version(to_version)

    if fv >= tv:
        return []

    all_versions: set[str] = set()
    for (f, t) in _MIGRATIONS:
        all_versions.add(f)
        all_versions.add(t)

    sorted_versions = sorted(
        [v for v in all_versions if parse_version(v) >= fv and parse_version(v) <= tv],
        key=lambda v: parse_version(v),
    )

    if from_version not in sorted_versions:
        sorted_versions.insert(0, from_version)
    if to_version not in sorted_versions:
        sorted_versions.append(to_version)

    path: list[str] = []
    for i in range(len(sorted_versions) - 1):
        current = sorted_versions[i]
        nxt = sorted_versions[i + 1]
        if (current, nxt) in _MIGRATIONS or current == from_version:
            path.append(nxt)

    verified_path: list[str] = []
    cur = from_version
    for next_ver in path:
        if (cur, next_ver) in _MIGRATIONS:
            verified_path.append(next_ver)
            cur = next_ver
        else:
            return []

    if cur != to_version:
        return []

    return verified_path


def get_latest_schema_version() -> str:
    """Return the highest known schema version from registered migrations.

    Returns:
        The latest schema version string.

    """
    if not _MIGRATIONS:
        return "1.0.0"
    all_versions: set[str] = set()
    for (f, t) in _MIGRATIONS:
        all_versions.add(f)
        all_versions.add(t)
    from packaging.version import parse as parse_version
    return max(all_versions, key=lambda v: parse_version(v))
