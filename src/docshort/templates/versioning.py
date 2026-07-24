"""Template version compatibility checking.

``VersionChecker`` validates semantic version ranges and checks
template compatibility against the manager's schema version.

Uses the ``packaging`` library for robust semver range parsing.

Architecture rules:

    - No domain-specific imports.
    - No I/O.
    - No global mutable state.
"""

from __future__ import annotations

import logging

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from docshort.templates.exceptions import (
    TemplateCompatibilityError,
)

logger = logging.getLogger(__name__)


class VersionChecker:
    """Semantic version compatibility checker.

    Validates template schema versions against a manager version
    and checks version ranges using PEP 440 compatible specifiers.

    Usage::

        checker = VersionChecker(manager_version="1.0.0")
        checker.check(">=1.0.0")          # OK
        checker.check("^2.0.0")           # raises TemplateCompatibilityError
    """

    def __init__(self, manager_version: str = "1.0.0") -> None:
        """Initialise with the manager's schema version.

        Args:
            manager_version: The manager's current schema version
                (semver format, e.g. ``"1.0.0"``).

        Raises:
            TemplateCompatibilityError: If ``manager_version`` is
                not valid PEP 440.

        """
        self._manager_version = self.parse_version(manager_version)

    @property
    def manager_version(self) -> Version:
        """The parsed manager version (read-only)."""
        return self._manager_version

    @staticmethod
    def parse_version(version_str: str) -> Version:
        """Parse a version string into a ``packaging.version.Version``.

        Args:
            version_str: A PEP 440 version string.

        Returns:
            The parsed ``Version`` object.

        Raises:
            TemplateCompatibilityError: If the version string is
                not valid PEP 440.

        """
        try:
            return Version(version_str)
        except InvalidVersion as exc:
            raise TemplateCompatibilityError(
                f"Invalid version string: {version_str!r}",
                required=version_str,
            ) from exc

    @staticmethod
    def is_compatible(
        template_version: str,
        manager_version: str,
    ) -> bool:
        """Check if a template version is compatible with the manager.

        Uses an exact equality check.

        Args:
            template_version: The template's version string.
            manager_version: The manager's version string.

        Returns:
            True if versions are equal.

        """
        try:
            tv = VersionChecker.parse_version(template_version)
            mv = VersionChecker.parse_version(manager_version)
            return tv == mv
        except TemplateCompatibilityError:
            return False

    def check(self, schema_range: str) -> None:
        """Check if the manager version satisfies a schema range.

        Supports PEP 440 specifier syntax and npm-style ranges:

        - ``">=1.0.0"``  — compatible with 1.0.0 and above
        - ``"^1.0.0"``   — compatible with 1.x.x (caret → ``>=1.0.0,<2.0.0``)
        - ``"~1.2.0"``   — compatible with 1.2.x (tilde → ``>=1.2.0,<1.3.0``)
        - ``"1.0.0"``    — exact match only (→ ``==1.0.0``)

        Args:
            schema_range: The schema version range to check.

        Raises:
            TemplateCompatibilityError: If the manager version
                does not satisfy the range.

        """
        pep440_range = self._convert_to_pep440(schema_range)
        try:
            spec = SpecifierSet(pep440_range)
        except InvalidSpecifier as exc:
            raise TemplateCompatibilityError(
                f"Invalid version range: {schema_range!r}",
                required=schema_range,
                actual=str(self._manager_version),
            ) from exc

        if self._manager_version not in spec:
            raise TemplateCompatibilityError(
                f"Manager version {self._manager_version} is not "
                f"compatible with required range {schema_range!r}",
                required=schema_range,
                actual=str(self._manager_version),
            )

    @staticmethod
    def _convert_to_pep440(schema_range: str) -> str:
        """Convert npm-style range specifiers to PEP 440.

        - ``^X.Y.Z`` → ``>=X.Y.Z,<(X+1).0.0``
        - ``~X.Y.Z`` → ``>=X.Y.Z,<(X).(Y+1).0``
        - ``X.Y.Z`` (bare version) → ``==X.Y.Z``

        PEP 440 specifiers (``>=``, ``<=``, ``==``, etc.) pass through
        unchanged.
        """
        import re

        stripped = schema_range.strip()

        # Already PEP 440 with operator prefix (but NOT bare ~)
        if stripped and stripped[0] in (">", "<", "=", "!"):
            return stripped

        # Caret: ^X.Y.Z → >=X.Y.Z,<(X+1).0.0
        caret_match = re.match(r"\^(\d+)\.(\d+)\.(\d+)", stripped)
        if caret_match:
            major = int(caret_match.group(1))
            return f">={stripped[1:]},<{major + 1}.0.0"

        # Tilde: ~X.Y.Z → >=X.Y.Z,<(X).(Y+1).0
        tilde_match = re.match(r"~(\d+)\.(\d+)\.(\d+)", stripped)
        if tilde_match:
            major = int(tilde_match.group(1))
            minor = int(tilde_match.group(2))
            return f">={stripped[1:]},<{major}.{minor + 1}.0"

        # Bare version: X.Y.Z → ==X.Y.Z
        bare_match = re.match(r"\d+\.\d+\.\d+", stripped)
        if bare_match:
            return f"=={stripped}"

        # Return as-is if no conversion applies
        return stripped

    @staticmethod
    def check_range(
        template_version: str,
        min_version: str,
        max_version: str,
    ) -> bool:
        """Check if a template version falls within a range.

        Args:
            template_version: The template version to check.
            min_version: Minimum version (inclusive).
            max_version: Maximum version (inclusive).

        Returns:
            True if the template version is within the range.

        """
        try:
            tv = VersionChecker.parse_version(template_version)
            min_v = VersionChecker.parse_version(min_version)
            max_v = VersionChecker.parse_version(max_version)
            return min_v <= tv <= max_v
        except TemplateCompatibilityError:
            return False

    @staticmethod
    def check_duplicate_versions(
        versions: list[str],
    ) -> list[str]:
        """Check for duplicate versions in a list.

        Args:
            versions: List of version strings.

        Returns:
            List of duplicate version strings (empty if none).

        """
        seen: dict[str, int] = {}
        duplicates: list[str] = []
        for v in versions:
            count = seen.get(v, 0)
            seen[v] = count + 1
            if count == 1:
                duplicates.append(v)
        return duplicates

    @staticmethod
    def validate_schema_version(
        schema_version: str,
        manager_version: str,
    ) -> None:
        """Validate that a schema version range is compatible.

        Convenience method that creates a ``VersionChecker`` and
        calls ``check()``.

        Args:
            schema_version: The schema version range to validate.
            manager_version: The manager's current version.

        Raises:
            TemplateCompatibilityError: If incompatible.

        """
        checker = VersionChecker(manager_version)
        checker.check(schema_version)
