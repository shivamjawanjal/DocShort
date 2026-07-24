"""Comprehensive tests for VersionChecker (template versioning).

Tests cover:

    - Constructor tests
    - parse_version tests
    - is_compatible tests
    - check (schema range) tests
    - check_range tests
    - check_duplicate_versions tests
    - validate_schema_version tests

Target: 38 tests.
"""

from __future__ import annotations

import pytest
from packaging.version import Version

from docshort.templates.exceptions import TemplateCompatibilityError
from docshort.templates.versioning import VersionChecker

# ============================================================================
# Constructor tests
# ============================================================================


class TestConstructor:
    """VersionChecker construction."""

    def test_default_version(self) -> None:
        checker = VersionChecker()
        assert checker.manager_version == Version("1.0.0")

    def test_custom_version(self) -> None:
        checker = VersionChecker("2.3.4")
        assert checker.manager_version == Version("2.3.4")

    def test_invalid_version_raises(self) -> None:
        with pytest.raises(TemplateCompatibilityError):
            VersionChecker("not-a-version")

    def test_empty_version_raises(self) -> None:
        with pytest.raises(TemplateCompatibilityError):
            VersionChecker("")

    def test_partial_version_valid(self) -> None:
        """PEP 440 accepts '1.0' as valid (equivalent to '1.0.0')."""
        checker = VersionChecker("1.0")
        assert checker.manager_version == Version("1.0")


# ============================================================================
# parse_version tests
# ============================================================================


class TestParseVersion:
    """VersionChecker.parse_version static method."""

    def test_valid_1_0_0(self) -> None:
        result = VersionChecker.parse_version("1.0.0")
        assert result == Version("1.0.0")

    def test_valid_0_22_0(self) -> None:
        result = VersionChecker.parse_version("0.22.0")
        assert result == Version("0.22.0")

    def test_valid_2_1_3(self) -> None:
        result = VersionChecker.parse_version("2.1.3")
        assert result == Version("2.1.3")

    def test_invalid_not_a_version(self) -> None:
        with pytest.raises(TemplateCompatibilityError, match="Invalid version string"):
            VersionChecker.parse_version("not-a-version")

    def test_invalid_empty_string(self) -> None:
        with pytest.raises(TemplateCompatibilityError, match="Invalid version string"):
            VersionChecker.parse_version("")

    def test_partial_version_valid(self) -> None:
        """PEP 440 accepts '1.0' as valid (equivalent to '1.0.0')."""
        result = VersionChecker.parse_version("1.0")
        assert result == Version("1.0")

    def test_returns_version_object(self) -> None:
        result = VersionChecker.parse_version("3.0.0")
        assert isinstance(result, Version)


# ============================================================================
# is_compatible tests
# ============================================================================


class TestIsCompatible:
    """VersionChecker.is_compatible static method."""

    def test_equal_versions_returns_true(self) -> None:
        assert VersionChecker.is_compatible("1.0.0", "1.0.0") is True

    def test_different_versions_returns_false(self) -> None:
        assert VersionChecker.is_compatible("1.0.0", "2.0.0") is False

    def test_invalid_template_version_returns_false(self) -> None:
        assert VersionChecker.is_compatible("bad", "1.0.0") is False

    def test_invalid_manager_version_returns_false(self) -> None:
        assert VersionChecker.is_compatible("1.0.0", "bad") is False

    def test_both_invalid_returns_false(self) -> None:
        assert VersionChecker.is_compatible("bad", "also-bad") is False


# ============================================================================
# check (schema range) tests
# ============================================================================


class TestCheck:
    """VersionChecker.check instance method."""

    def test_gte_passes_exact(self) -> None:
        checker = VersionChecker("1.0.0")
        checker.check(">=1.0.0")

    def test_gte_passes_above(self) -> None:
        checker = VersionChecker("2.0.0")
        checker.check(">=1.0.0")

    def test_gte_fails_below(self) -> None:
        checker = VersionChecker("1.0.0")
        with pytest.raises(TemplateCompatibilityError):
            checker.check(">=2.0.0")

    def test_caret_passes_within(self) -> None:
        checker = VersionChecker("1.5.0")
        checker.check("^1.0.0")

    def test_caret_fails_above(self) -> None:
        checker = VersionChecker("2.0.0")
        with pytest.raises(TemplateCompatibilityError):
            checker.check("^1.0.0")

    def test_tilde_passes_within(self) -> None:
        checker = VersionChecker("1.2.5")
        checker.check("~1.2.0")

    def test_tilde_fails_above(self) -> None:
        checker = VersionChecker("1.3.0")
        with pytest.raises(TemplateCompatibilityError):
            checker.check("~1.2.0")

    def test_exact_passes_match(self) -> None:
        checker = VersionChecker("1.0.0")
        checker.check("1.0.0")

    def test_exact_fails_mismatch(self) -> None:
        checker = VersionChecker("1.0.1")
        with pytest.raises(TemplateCompatibilityError):
            checker.check("1.0.0")

    def test_invalid_specifier_raises(self) -> None:
        checker = VersionChecker("1.0.0")
        with pytest.raises(TemplateCompatibilityError, match="Invalid version range"):
            checker.check(">>>1.0.0")

    def test_incompatible_range_raises(self) -> None:
        checker = VersionChecker("0.9.0")
        with pytest.raises(TemplateCompatibilityError, match="not compatible"):
            checker.check(">=1.0.0")


# ============================================================================
# check_range tests
# ============================================================================


class TestCheckRange:
    """VersionChecker.check_range static method."""

    def test_within_range(self) -> None:
        assert VersionChecker.check_range("1.5.0", "1.0.0", "2.0.0") is True

    def test_exact_min_boundary(self) -> None:
        assert VersionChecker.check_range("1.0.0", "1.0.0", "2.0.0") is True

    def test_exact_max_boundary(self) -> None:
        assert VersionChecker.check_range("2.0.0", "1.0.0", "2.0.0") is True

    def test_below_range(self) -> None:
        assert VersionChecker.check_range("0.9.0", "1.0.0", "2.0.0") is False

    def test_above_range(self) -> None:
        assert VersionChecker.check_range("2.1.0", "1.0.0", "2.0.0") is False

    def test_invalid_version_returns_false(self) -> None:
        assert VersionChecker.check_range("bad", "1.0.0", "2.0.0") is False


# ============================================================================
# check_duplicate_versions tests
# ============================================================================


class TestCheckDuplicateVersions:
    """VersionChecker.check_duplicate_versions static method."""

    def test_unique_versions(self) -> None:
        result = VersionChecker.check_duplicate_versions(["1.0.0", "2.0.0", "3.0.0"])
        assert result == []

    def test_returns_duplicates(self) -> None:
        result = VersionChecker.check_duplicate_versions(["1.0.0", "1.0.0", "2.0.0"])
        assert result == ["1.0.0"]

    def test_empty_list(self) -> None:
        assert VersionChecker.check_duplicate_versions([]) == []

    def test_single_element(self) -> None:
        assert VersionChecker.check_duplicate_versions(["1.0.0"]) == []

    def test_multiple_duplicates(self) -> None:
        versions = ["1.0.0", "1.0.0", "2.0.0", "2.0.0", "3.0.0"]
        result = VersionChecker.check_duplicate_versions(versions)
        assert "1.0.0" in result
        assert "2.0.0" in result
        assert "3.0.0" not in result

    def test_triple_duplicate_appears_once(self) -> None:
        result = VersionChecker.check_duplicate_versions(["1.0.0", "1.0.0", "1.0.0"])
        assert result == ["1.0.0"]


# ============================================================================
# validate_schema_version tests
# ============================================================================


class TestValidateSchemaVersion:
    """VersionChecker.validate_schema_version static method."""

    def test_compatible_passes(self) -> None:
        VersionChecker.validate_schema_version(">=1.0.0", "1.5.0")

    def test_incompatible_raises(self) -> None:
        with pytest.raises(TemplateCompatibilityError):
            VersionChecker.validate_schema_version(">=2.0.0", "1.0.0")

    def test_range_specifier_passes(self) -> None:
        VersionChecker.validate_schema_version("^1.0.0", "1.3.0")

    def test_range_specifier_fails(self) -> None:
        with pytest.raises(TemplateCompatibilityError):
            VersionChecker.validate_schema_version("^1.0.0", "2.0.0")

    def test_exact_match_passes(self) -> None:
        VersionChecker.validate_schema_version("1.0.0", "1.0.0")

    def test_exact_match_fails(self) -> None:
        with pytest.raises(TemplateCompatibilityError):
            VersionChecker.validate_schema_version("1.0.0", "1.0.1")
