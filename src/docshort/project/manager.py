"""Project Manager — lifecycle orchestration for DocShort projects.

The ``ProjectManager`` class is the single entry point for all project
lifecycle operations: create, open, save, close, discover, validate,
upgrade, and info retrieval.

Every operation follows the specification in TASK-010 §15.
"""

from __future__ import annotations

import logging
import os
import shutil
import time
from pathlib import Path
from typing import Any

import yaml

from docshort.project.context import ProjectContext
from docshort.project.exceptions import (
    InvalidProjectError,
    ProjectAlreadyExistsError,
    ProjectCorruptedError,
    ProjectNotFoundError,
    ProjectPermissionError,
    UnsupportedVersionError,
)
from docshort.project.models import (
    ProjectMetadata,
    _now_utc_iso,
    create_default_metadata,
    is_version_compatible,
)
from docshort.project.upgrade import get_latest_schema_version, run_migrations
from docshort.project.validator import ValidationReport, validate_project
from docshort.timeline.engine import TimelineEngine
from docshort.timeline.exceptions import TimelineError

logger = logging.getLogger("docshort.project.manager")

_MANDATORY_DIRS = [
    "assets",
    "assets/stock",
    "assets/narration",
    "assets/music",
    "timeline",
    "checkpoints",
]
_LAZY_DIRS = ["ai", "exports", "cache", "sessions", "logs"]


class ProjectManager:
    """Orchestrates the full lifecycle of a DocShort project.

    All public methods raise only ``ProjectError`` subtypes.
    """

    def __init__(  # noqa: D107
        self,
        engine_version: str = "0.1.0",
        project_schema_version: str = "1.0.0",
    ) -> None:
        self._engine_version = engine_version
        self._current_schema_version = project_schema_version
        self._latest_schema_version = get_latest_schema_version()

    # ── Public API ───────────────────────────────────────────────────────

    def create_project(
        self,
        name: str,
        path: Path,
        _template: str = "default",
        defaults_overrides: dict[str, Any] | None = None,
    ) -> ProjectContext:
        """Initialize a new DocShort project directory.

        Args:
            name: Human-readable project name (1-128 chars).
            path: Target root directory (must not exist or be empty).
            template: Config template key (currently unused, reserved).
            defaults_overrides: Optional overrides for the defaults snapshot.

        Returns:
            A fully initialized ``ProjectContext``.

        Raises:
            ProjectAlreadyExistsError: If the target path already contains a project.
            ProjectPermissionError: If the target path is not writable.
            InvalidProjectError: If *name* fails validation.

        """
        logger.info("Creating project '%s' at '%s'", name, path)

        resolved = path.resolve(strict=False)

        if resolved.exists() and not resolved.is_dir():
            raise ProjectPermissionError(
                str(resolved),
                str(resolved.parent),
                detail="Path exists and is not a directory",
            )

        if resolved.exists():
            if _is_project_directory(resolved):
                raise ProjectAlreadyExistsError(str(resolved))
            if any(resolved.iterdir()):
                raise ProjectAlreadyExistsError(
                    f"Path '{resolved}' is not empty and does not contain a project"
                )

        try:
            resolved.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ProjectPermissionError(
                str(resolved),
                str(resolved.parent),
                detail=f"Cannot create directory: {exc}",
            ) from exc

        _test_writable(resolved)

        metadata = create_default_metadata(
            name=name,
            engine_version=self._engine_version,
            project_schema_version=self._current_schema_version,
            defaults_overrides=defaults_overrides,
        )

        for dir_rel in _MANDATORY_DIRS:
            (resolved / dir_rel).mkdir(parents=True, exist_ok=True)

        _write_project_yaml(resolved, metadata)

        logger.info(
            "Project created: id=%s name='%s' root='%s'",
            metadata.project_id,
            metadata.name,
            resolved,
        )

        ctx = ProjectContext(resolved, metadata)

        # Create and wire the TimelineEngine
        engine = TimelineEngine(ctx)
        engine.create_timeline()
        engine.save(ctx.timeline_path, validate_before_save=False)
        ctx.timeline_engine = engine

        # Register close hook to save and close the timeline
        ctx.register_close_hook("timeline_engine", _close_timeline_hook)

        return ctx

    def open_project(self, path: Path, strict: bool = False) -> ProjectContext:
        """Load an existing project workspace.

        Args:
            path: Project root directory.
            strict: If ``True``, perform checksum verification on open.

        Returns:
            A loaded ``ProjectContext``.

        Raises:
            ProjectNotFoundError: If ``project.yaml`` does not exist.
            InvalidProjectError: If ``project.yaml`` fails parsing or validation.
            UnsupportedVersionError: If ``engine_version`` or project ``version`` is incompatible.
            ProjectCorruptedError: If checksums detect tampering (if *strict* is ``True``).

        """
        resolved = path.resolve(strict=False)
        logger.info("Opening project at '%s'", resolved)

        project_yaml = resolved / "project.yaml"
        if not project_yaml.exists():
            raise ProjectNotFoundError(str(resolved))

        try:
            raw_text = project_yaml.read_text("utf-8")
            data: dict[str, Any] = yaml.safe_load(raw_text)
            if not isinstance(data, dict):
                raise InvalidProjectError("project.yaml root is not a mapping")
        except yaml.YAMLError as exc:
            raise InvalidProjectError(
                f"Failed to parse project.yaml: {exc}",
            ) from exc
        except OSError as exc:
            raise InvalidProjectError(
                f"Failed to read project.yaml: {exc}",
            ) from exc

        engine_version = data.get("engine_version", "0.0.0")
        if not is_version_compatible(engine_version, self._engine_version):
            raise UnsupportedVersionError(
                version=str(engine_version),
                supported=self._engine_version,
                detail="This project was created by a newer or incompatible DocShort version.",
            )

        project_version = data.get("version", "0.0.0")
        if project_version > self._latest_schema_version:
            raise UnsupportedVersionError(
                version=str(project_version),
                supported=self._latest_schema_version,
                detail="This project uses a newer schema version than the current engine supports.",
            )

        try:
            metadata = ProjectMetadata.model_validate(data)
        except Exception as exc:
            raise InvalidProjectError(
                f"project.yaml validation failed: {exc}",
            ) from exc

        context = ProjectContext(resolved, metadata)
        logger.info(
            "Project opened: id=%s name='%s' schema=%s engine=%s",
            metadata.project_id,
            metadata.name,
            metadata.version,
            metadata.engine_version,
        )

        if strict:
            report = validate_project(resolved, metadata, strict=True)
            if not report.valid:
                errors = _format_validation_errors(report)
                raise ProjectCorruptedError(
                    path=str(resolved),
                    expected_hash="(validation)",
                    actual_hash="; ".join(errors),
                )

        # Load the TimelineEngine if a timeline file exists
        tl_path = context.timeline_path
        engine = TimelineEngine(context)
        if tl_path.exists():
            try:
                engine.load(tl_path)
            except TimelineError as exc:
                logger.warning("Timeline load failed: %s — creating empty", exc)
                engine.create_timeline()
                engine.save(tl_path, validate_before_save=False)
        else:
            engine.create_timeline()
            engine.save(tl_path, validate_before_save=False)
        context.timeline_engine = engine

        # Register close hook to save and close the timeline
        context.register_close_hook("timeline_engine", _close_timeline_hook)

        return context

    def save_project(self, context: ProjectContext) -> None:
        """Persist project metadata atomically.

        Uses the temp-then-replace pattern to guarantee crash safety.
        Updates ``modified_at`` to the current UTC time.

        Args:
            context: Active project context.

        Raises:
            RuntimeError: If the context is closed.
            ProjectPermissionError: If write fails.
            ProjectCorruptedError: If context metadata is in an invalid state.

        """
        context._assert_not_closed()

        # Save the TimelineEngine if one is attached
        engine = context.timeline_engine
        if engine is not None:
            try:
                engine.save(context.timeline_path)
            except TimelineError as exc:
                logger.warning("Timeline save failed: %s", exc)

        resolved = context.project_root.resolve(strict=False)
        timestamp = _now_utc_iso()

        raw = context.to_dict()
        raw["modified_at"] = timestamp

        context._metadata.modified_at = timestamp

        _write_project_yaml_atomic(resolved, raw)

        context.mark_clean()
        logger.debug(
            "Project saved: id=%s bytes=%d",
            context.metadata.project_id,
            len(str(raw)),
        )

    def close_project(self, context: ProjectContext) -> None:
        """Gracefully close a project workspace and release all resources.

        Args:
            context: The active project context to close.

        Raises:
            InvalidProjectError: If ``save_project()`` fails during the close sequence.

        """
        if context.closed:
            logger.debug("close_project() called on already-closed context — no-op")
            return

        try:
            if context.dirty:
                logger.info("Auto-saving dirty context before close")
                self.save_project(context)
        except Exception as exc:
            raise InvalidProjectError(
                f"Failed to save project during close: {exc}",
            ) from exc

        for hook_name, hook in context.close_hooks:
            try:
                t0 = time.monotonic()
                hook(context)
                elapsed = (time.monotonic() - t0) * 1000
                logger.debug("Close hook '%s' completed in %.1f ms", hook_name, elapsed)
            except Exception:
                logger.warning("Close hook '%s' failed", hook_name, exc_info=True)

        context._close()
        logger.info("Project closed: id=%s", context.metadata.project_id)

    def validate_project(self, path: Path, strict: bool = False) -> ValidationReport:
        """Verify project structural integrity.

        Args:
            path: Project root.
            strict: If ``True``, verify asset checksums.

        Returns:
            A ``ValidationReport`` with findings.

        Raises:
            ProjectNotFoundError: If the path does not exist.

        """
        resolved = path.resolve(strict=False)
        if not resolved.exists():
            raise ProjectNotFoundError(str(resolved))

        project_yaml = resolved / "project.yaml"
        if project_yaml.exists():
            try:
                data: dict[str, Any] = yaml.safe_load(project_yaml.read_text("utf-8"))
                metadata = ProjectMetadata.model_validate(data)
            except Exception as exc:
                logger.warning("Could not load metadata for validation: %s", exc)
                metadata = None
        else:
            metadata = None

        report = validate_project(resolved, metadata, strict=strict)

        if report.valid:
            logger.info("Project validation passed at '%s'", resolved)
        else:
            issue_count = (
                len(report.missing_dirs)
                + len(report.missing_files)
                + len(report.checksum_mismatches)
            )
            logger.warning(
                "Project validation found %d issues at '%s'",
                issue_count,
                resolved,
            )

        return report

    def upgrade_project(
        self,
        path: Path,
        target_version: str | None = None,
        backup: bool = True,
    ) -> None:
        """Migrate project metadata to a target schema version.

        Args:
            path: Project root.
            target_version: Target SemVer. If ``None``, upgrades to the latest.
            backup: If ``True``, create a backup before migration.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            UnsupportedVersionError: If source or target version is unknown.
            InvalidProjectError: If migration fails.

        """
        resolved = path.resolve(strict=False)
        project_yaml = resolved / "project.yaml"

        if not project_yaml.exists():
            raise ProjectNotFoundError(str(resolved))

        data: dict[str, Any] = yaml.safe_load(project_yaml.read_text("utf-8"))
        current_version = data.get("version", "0.0.0")
        target = target_version or get_latest_schema_version()

        if current_version == target:
            logger.info("Project already at version %s", current_version)
            return

        if backup:
            backup_path = resolved / f"project.yaml.bak.{current_version}"
            shutil.copy2(str(project_yaml), str(backup_path))
            logger.info("Backed up project.yaml to %s", backup_path)

        migrated = run_migrations(data, current_version, target)

        _write_project_yaml_atomic(resolved, migrated)
        logger.info(
            "Project upgraded: %s -> %s at '%s'",
            current_version,
            target,
            resolved,
        )

    def project_info(self, path: Path) -> dict[str, Any]:
        """Return a human-readable project summary without loading the full context.

        Args:
            path: Project root.

        Returns:
            Dict with basic project metadata.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            InvalidProjectError: If ``project.yaml`` is invalid.

        """
        resolved = path.resolve(strict=False)
        project_yaml = resolved / "project.yaml"

        if not project_yaml.exists():
            raise ProjectNotFoundError(str(resolved))

        try:
            data: dict[str, Any] = yaml.safe_load(project_yaml.read_text("utf-8"))
            metadata = ProjectMetadata.model_validate(data)
        except Exception as exc:
            raise InvalidProjectError(str(exc)) from exc

        return {
            "project_id": metadata.project_id,
            "name": metadata.name,
            "version": metadata.version,
            "created_at": metadata.created_at,
            "modified_at": metadata.modified_at,
            "workflow_state": metadata.workflow_state.value,
            "asset_count": len(metadata.assets),
            "last_stage": list(metadata.checkpoints.keys())[-1] if metadata.checkpoints else None,
        }

    def resolve_path(self, context: ProjectContext, relative_path: str | Path) -> Path:
        """Safely resolve a relative path within the project root.

        Args:
            context: Active project context.
            relative_path: Path relative to the project root.

        Returns:
            Resolved absolute path guaranteed to be inside the project root.

        Raises:
            ProjectPermissionError: If the resolved path escapes the project boundary.
            RuntimeError: If the context is closed.

        """
        return context.resolve_path(relative_path)

    def discover_project(self, path: Path) -> ProjectContext | None:
        """Walk upward from *path* to find the nearest ``project.yaml``.

        Searches up to 5 parent levels.

        Args:
            path: Starting search directory.

        Returns:
            ``ProjectContext`` if found, ``None`` if no project is discovered.

        """
        resolved = path.resolve(strict=False)
        current = resolved if resolved.is_dir() else resolved.parent

        for _ in range(6):
            if (current / "project.yaml").exists():
                try:
                    return self.open_project(current)
                except Exception:
                    return None
            parent = current.parent
            if parent == current:
                break
            current = parent

        return None

    def get_engine_version(self) -> str:
        """Return the engine version used by this manager instance."""
        return self._engine_version

    def get_latest_schema_version(self) -> str:
        """Return the latest known project schema version."""
        return self._latest_schema_version


# ── Internal helpers ─────────────────────────────────────────────────────


def _is_project_directory(path: Path) -> bool:
    return (path / "project.yaml").exists()


def _test_writable(path: Path) -> None:
    try:
        probe = path / ".write_test"
        probe.touch()
        probe.unlink()
    except OSError as exc:
        raise ProjectPermissionError(
            str(path),
            str(path),
            detail=f"Directory is not writable: {exc}",
        ) from exc


def _metadata_to_dict(metadata: ProjectMetadata) -> dict[str, Any]:
    """Convert ProjectMetadata to a YAML-serializable dictionary.

    Pydantic v2's ``model_dump(mode="python")`` handles Enum -> str
    conversion that ``yaml.safe_dump`` requires.
    """
    return metadata.model_dump(mode="json", exclude_none=True)


def _write_project_yaml(root: Path, metadata: ProjectMetadata) -> None:
    data = _metadata_to_dict(metadata)
    _write_project_yaml_raw(root, data)


def _write_project_yaml_atomic(root: Path, data: dict[str, Any]) -> None:
    tmp_path = root / "project.yaml.tmp"
    target_path = root / "project.yaml"

    try:
        tmp_path.write_text(
            yaml.safe_dump(data, default_flow_style=False, sort_keys=False),
            encoding="utf-8",
        )
        os.replace(str(tmp_path), str(target_path))
    except OSError as exc:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise ProjectPermissionError(
            str(target_path),
            str(root),
            detail=f"Atomic write failed: {exc}",
        ) from exc


def _write_project_yaml_raw(root: Path, data: dict[str, Any]) -> None:
    target = root / "project.yaml"
    target.write_text(
        yaml.safe_dump(data, default_flow_style=False, sort_keys=False),
        encoding="utf-8",
    )


def _format_validation_errors(report: ValidationReport) -> list[str]:
    errors: list[str] = []
    if report.missing_dirs:
        errors.append(f"missing dirs: {', '.join(report.missing_dirs)}")
    if report.missing_files:
        errors.append(f"missing files: {', '.join(report.missing_files)}")
    if report.checksum_mismatches:
        count = len(report.checksum_mismatches)
        errors.append(f"{count} checksum mismatch(es)")
    return errors


def _cleanup_orphaned_tmp(root: Path) -> None:
    tmp = root / "project.yaml.tmp"
    tmp.unlink(missing_ok=True)


def _close_timeline_hook(context: ProjectContext) -> None:
    """Close hook: save and release the TimelineEngine resources."""
    engine = context.timeline_engine
    if engine is None:
        return
    try:
        engine.save(context.timeline_path)
    except TimelineError as exc:
        logger.warning("Timeline save during close failed: %s", exc)
    engine.close()
    context.timeline_engine = None
    logger.debug("TimelineEngine closed for project '%s'", context.metadata.name)
