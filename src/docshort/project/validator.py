"""Structural and integrity validation for DocShort projects.

Provides functions for:
- Path safety checks (traversal prevention)
- Directory structure validation
- Asset checksum verification
- Complete validation reporting
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from docshort.project.exceptions import ProjectPermissionError

logger = logging.getLogger("docshort.project.validator")

MANDATORY_DIRS = [
    "assets",
    "assets/stock",
    "assets/narration",
    "assets/music",
    "timeline",
    "checkpoints",
]
LAZY_DIRS = ["ai", "exports", "cache", "sessions", "logs"]


class ValidationReport:
    """Result of a project validation run.

    Attributes:
        valid: Overall validity (``True`` if no errors or warnings found).
        missing_dirs: List of mandatory directory names that are missing.
        missing_files: List of registered asset files that are missing.
        checksum_mismatches: List of ``(relative_path, expected, actual)`` tuples.
        extra_files: List of unexpected files found in the project root.
        errors: List of error messages.

    """

    def __init__(  # noqa: D107
        self,
        valid: bool = True,
        missing_dirs: list[str] | None = None,
        missing_files: list[str] | None = None,
        checksum_mismatches: list[tuple[str, str, str]] | None = None,
        extra_files: list[str] | None = None,
        errors: list[str] | None = None,
    ) -> None:
        self.valid = valid
        self.missing_dirs = missing_dirs or []
        self.missing_files = missing_files or []
        self.checksum_mismatches = checksum_mismatches or []
        self.extra_files = extra_files or []
        self.errors = errors or []

    def __repr__(self) -> str:  # noqa: D105
        status = "valid" if self.valid else "invalid"
        parts = [f"ValidationReport({status}"]
        if self.missing_dirs:
            parts.append(f" missing_dirs={self.missing_dirs}")
        if self.missing_files:
            parts.append(f" missing_files={self.missing_files}")
        if self.checksum_mismatches:
            parts.append(f" checksum_mismatches={len(self.checksum_mismatches)}")
        if self.errors:
            parts.append(f" errors={self.errors}")
        parts.append(")")
        return "".join(parts)


def is_path_safe(project_root: Path, relative_path: str | Path) -> Path:
    """Validate and resolve a path relative to *project_root*.

    Args:
        project_root: The absolute project root path.
        relative_path: Path relative to the project root.

    Returns:
        Resolved absolute ``Path`` guaranteed to be inside the project root.

    Raises:
        ProjectPermissionError: If the resolved path escapes the project boundary.

    """
    root = project_root.resolve(strict=False)
    candidate = root / relative_path
    resolved = candidate.resolve(strict=False)

    try:
        resolved.relative_to(root)
    except ValueError as exc:
        logger.error(
            "Path traversal blocked: attempted '%s', resolved '%s', root '%s'",
            relative_path,
            resolved,
            root,
        )
        raise ProjectPermissionError(
            attempted_path=str(resolved),
            root_path=str(root),
            detail="resolved path is outside project root",
        ) from exc

    return resolved


def validate_structure(project_root: Path, metadata: Any = None) -> ValidationReport:
    """Validate the project directory structure.

    Checks that all MANDATORY directories exist. Optionally validates
    registered assets if *metadata* is provided.

    Args:
        project_root: Absolute path to the project root.
        metadata: Optional ``ProjectMetadata`` instance for asset validation.

    Returns:
        A ``ValidationReport`` with findings.

    """
    report = ValidationReport()

    for dir_rel in MANDATORY_DIRS:
        dir_path = project_root / dir_rel
        if not dir_path.is_dir():
            report.missing_dirs.append(dir_rel)
            logger.warning("Missing mandatory directory: %s", dir_rel)

    if metadata is not None and hasattr(metadata, "assets"):
        for asset_key in metadata.assets:
            asset_path = project_root / asset_key
            if not asset_path.exists():
                report.missing_files.append(asset_key)
                logger.warning("Missing registered asset: %s", asset_key)

    if report.missing_dirs or report.missing_files:
        report.valid = False

    return report


def verify_checksums(
    project_root: Path,
    metadata: Any,
    report: ValidationReport | None = None,
) -> ValidationReport:
    """Verify SHA-256 checksums of all registered assets.

    Args:
        project_root: Absolute path to the project root.
        metadata: ``ProjectMetadata`` instance (must have an ``assets`` dict).
        report: Optional existing ``ValidationReport`` to augment.

    Returns:
        A ``ValidationReport`` with checksum findings.

    """
    if report is None:
        report = ValidationReport()

    if not hasattr(metadata, "assets"):
        return report

    for asset_key, asset_entry in metadata.assets.items():
        asset_path = project_root / asset_key
        if not asset_path.is_file():
            report.missing_files.append(asset_key)
            report.valid = False
            continue

        expected_hash = asset_entry.sha256
        actual_hash = _compute_sha256(asset_path)

        if actual_hash != expected_hash:
            report.checksum_mismatches.append((asset_key, expected_hash, actual_hash))
            report.valid = False
            logger.error(
                "Checksum mismatch for '%s': expected %s, got %s",
                asset_key,
                expected_hash,
                actual_hash,
            )

    return report


def validate_project(project_root: Path, metadata: Any, strict: bool = False) -> ValidationReport:
    """Complete project validation: structure + optional checksums.

    Args:
        project_root: Absolute path to the project root.
        metadata: ``ProjectMetadata`` instance.
        strict: If ``True``, verify asset checksums. If ``False``, only check file existence.

    Returns:
        A ``ValidationReport`` with all findings.

    """
    report = validate_structure(project_root, metadata)
    if strict:
        report = verify_checksums(project_root, metadata, report)
    return report


def _compute_sha256(path: Path) -> str:
    """Compute the SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()
