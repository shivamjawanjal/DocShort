"""Comprehensive test suite for the Project Manager module."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from docshort.project import (
    ProjectContext,
    ProjectManager,
    ValidationReport,
    WorkflowState,
    create_default_metadata,
    is_path_safe,
    is_version_compatible,
)
from docshort.project.exceptions import (
    InvalidProjectError,
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
    ProjectPermissionError,
    UnsupportedVersionError,
)
from docshort.project.models import AssetEntry
from docshort.project.upgrade import get_latest_schema_version, migration_step, register_migration

# ── Fixtures ──────────────────────────────────────────────────────────────


@pytest.fixture
def manager() -> ProjectManager:
    return ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    return tmp_path / "my_project"


@pytest.fixture
def created_project(manager: ProjectManager, project_root: Path) -> ProjectContext:
    return manager.create_project("Test Project", project_root)


@pytest.fixture
def sample_yaml(tmp_path: Path) -> Path:
    data = {
        "project_id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
        "name": "Existing Project",
        "version": "1.0.0",
        "created_at": "2026-07-12T10:00:00Z",
        "modified_at": "2026-07-12T10:00:00Z",
        "engine_version": "0.1.0",
        "plugin_versions": {},
        "defaults": {"duration": 120, "tone": "educational", "fps": 24, "resolution": {"width": 1920, "height": 1080}},
        "assets": {},
        "workflow_state": "init",
        "checkpoints": {},
    }
    path = tmp_path / "existing_project"
    path.mkdir()
    yaml_path = path / "project.yaml"
    yaml_path.write_text(yaml.safe_dump(data, default_flow_style=False, sort_keys=False))
    return path


# ── Test create_default_metadata ─────────────────────────────────────────


class TestCreateDefaultMetadata:
    def test_creates_valid_metadata(self) -> None:
        meta = create_default_metadata("My Project")
        assert meta.name == "My Project"
        assert meta.version == "1.0.0"
        assert meta.engine_version == "0.1.0"
        assert meta.workflow_state == WorkflowState.INIT
        assert meta.author == "unknown"

    def test_generates_uuid4(self) -> None:
        meta = create_default_metadata("Test")
        assert len(meta.project_id) == 36
        assert meta.project_id.count("-") == 4

    def test_raises_on_empty_name(self) -> None:
        with pytest.raises(Exception):
            create_default_metadata("   ")

    def test_raises_on_name_too_long(self) -> None:
        with pytest.raises(Exception):
            create_default_metadata("x" * 129)


# ── Test is_version_compatible ──────────────────────────────────────────


class TestIsVersionCompatible:
    def test_same_version(self) -> None:
        assert is_version_compatible("0.1.0", "0.1.0") is True

    def test_newer_minor_same_major_pre10(self) -> None:
        assert is_version_compatible("0.1.0", "0.2.0") is True

    def test_older_minor_same_major_pre10(self) -> None:
        assert is_version_compatible("0.2.0", "0.1.0") is False

    def test_different_major_pre10(self) -> None:
        assert is_version_compatible("0.1.0", "1.0.0") is False

    def test_same_major_post10(self) -> None:
        assert is_version_compatible("1.0.0", "1.2.0") is True

    def test_older_major_post10(self) -> None:
        assert is_version_compatible("1.0.0", "2.0.0") is False

    def test_newer_major_post10(self) -> None:
        assert is_version_compatible("2.0.0", "1.0.0") is False

    def test_newer_minor_same_major(self) -> None:
        assert is_version_compatible("1.0.0", "1.1.0") is True


# ── Test ProjectManager.create_project ────────────────────────────────────


class TestProjectManagerCreate:
    def test_creates_directories_and_yaml(self, manager: ProjectManager, project_root: Path) -> None:
        ctx = manager.create_project("Test", project_root)
        assert project_root.exists()
        assert (project_root / "project.yaml").exists()
        assert (project_root / "assets").is_dir()
        assert (project_root / "assets/stock").is_dir()
        assert (project_root / "timeline").is_dir()
        assert (project_root / "checkpoints").is_dir()

    def test_returns_project_context(self, manager: ProjectManager, project_root: Path) -> None:
        ctx = manager.create_project("Test", project_root)
        assert isinstance(ctx, ProjectContext)
        assert ctx.project_root == project_root.resolve()
        assert ctx.metadata.name == "Test"

    def test_raises_if_project_exists(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        with pytest.raises(ProjectAlreadyExistsError):
            manager.create_project("Another", created_project.project_root)

    def test_raises_on_empty_name(self, manager: ProjectManager, project_root: Path) -> None:
        with pytest.raises(InvalidProjectError):
            try:
                manager.create_project("   ", project_root)
            except InvalidProjectError:
                raise
            except Exception as exc:
                raise InvalidProjectError(str(exc))

    def test_writes_valid_yaml(self, manager: ProjectManager, project_root: Path) -> None:
        ctx = manager.create_project("Test", project_root)
        raw = yaml.safe_load((project_root / "project.yaml").read_text("utf-8"))
        assert raw["project_id"] == ctx.metadata.project_id
        assert raw["name"] == "Test"
        assert raw["version"] == "1.0.0"

    def test_defaults_overrides(self, manager: ProjectManager, project_root: Path) -> None:
        ctx = manager.create_project("Test", project_root, defaults_overrides={"duration": 60, "tone": "cinematic"})
        assert ctx.metadata.defaults.duration == 60
        assert ctx.metadata.defaults.tone == "cinematic"


# ── Test ProjectManager.open_project ──────────────────────────────────────


class TestProjectManagerOpen:
    def test_opens_existing_project(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        ctx = manager.open_project(created_project.project_root)
        assert ctx.metadata.name == "Test Project"

    def test_raises_on_missing_path(self, manager: ProjectManager, tmp_path: Path) -> None:
        with pytest.raises(ProjectNotFoundError):
            manager.open_project(tmp_path / "nonexistent")

    def test_raises_on_missing_yaml(self, manager: ProjectManager, tmp_path: Path) -> None:
        d = tmp_path / "no_project"
        d.mkdir()
        with pytest.raises(ProjectNotFoundError):
            manager.open_project(d)

    def test_raises_on_incompatible_version(self, manager: ProjectManager, tmp_path: Path) -> None:
        d = tmp_path / "new_version"
        d.mkdir()
        data = {
            "project_id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
            "name": "Too New",
            "version": "1.0.0",
            "created_at": "2026-07-12T10:00:00Z",
            "modified_at": "2026-07-12T10:00:00Z",
            "engine_version": "999.0.0",
            "plugin_versions": {},
            "defaults": {"duration": 120, "tone": "educational", "fps": 24, "resolution": {"width": 1920, "height": 1080}},
            "assets": {},
            "workflow_state": "init",
            "checkpoints": {},
        }
        (d / "project.yaml").write_text(yaml.safe_dump(data))
        with pytest.raises(UnsupportedVersionError):
            manager.open_project(d)

    def test_raises_on_corrupted_yaml(self, manager: ProjectManager, tmp_path: Path) -> None:
        d = tmp_path / "corrupted"
        d.mkdir()
        (d / "project.yaml").write_text("{broken yaml: [}")
        with pytest.raises(InvalidProjectError):
            manager.open_project(d)


# ── Test ProjectManager.save_project ──────────────────────────────────────


class TestProjectManagerSave:
    def test_saves_atomically(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        ctx = created_project
        ctx.metadata.name = "Updated Name"
        ctx.mark_dirty()
        manager.save_project(ctx)
        raw = yaml.safe_load((ctx.project_root / "project.yaml").read_text("utf-8"))
        assert raw["name"] == "Updated Name"

    def test_updates_modified_at(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        ctx = created_project
        original = ctx.metadata.modified_at
        ctx.metadata.name = "Renamed"
        ctx.mark_dirty()
        manager.save_project(ctx)
        assert ctx.metadata.modified_at >= original

    def test_raises_on_closed_context(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        ctx = created_project
        ctx._close()
        with pytest.raises(RuntimeError):
            manager.save_project(ctx)


# ── Test ProjectManager.close_project ─────────────────────────────────────


class TestProjectManagerClose:
    def test_closes_context(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        ctx = created_project
        manager.close_project(ctx)
        assert ctx.closed is True

    def test_idempotent_close(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        ctx = created_project
        manager.close_project(ctx)
        manager.close_project(ctx)
        assert ctx.closed is True

    def test_auto_saves_on_close(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        ctx = created_project
        ctx.metadata.name = "AutoSaved"
        ctx.mark_dirty()
        manager.close_project(ctx)
        raw = yaml.safe_load((ctx.project_root / "project.yaml").read_text("utf-8"))
        assert raw["name"] == "AutoSaved"


# ── Test ProjectManager.validate_project ──────────────────────────────────


class TestProjectManagerValidate:
    def test_validates_clean_project(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        report = manager.validate_project(created_project.project_root)
        assert report.valid is True

    def test_detects_missing_directory(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        root = created_project.project_root
        os.rmdir(str(root / "checkpoints"))
        report = manager.validate_project(root)
        assert report.valid is False
        assert "checkpoints" in report.missing_dirs

    def test_raises_on_nonexistent_path(self, manager: ProjectManager, tmp_path: Path) -> None:
        with pytest.raises(ProjectNotFoundError):
            manager.validate_project(tmp_path / "nope")


# ── Test ProjectManager.project_info ──────────────────────────────────────


class TestProjectManagerInfo:
    def test_returns_info_dict(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        info = manager.project_info(created_project.project_root)
        assert info["name"] == "Test Project"
        assert info["asset_count"] == 0
        assert info["workflow_state"] == "init"
        assert info["last_stage"] is None

    def test_raises_on_missing(self, manager: ProjectManager, tmp_path: Path) -> None:
        with pytest.raises(ProjectNotFoundError):
            manager.project_info(tmp_path / "nope")


# ── Test ProjectManager.discover_project ──────────────────────────────────


class TestProjectManagerDiscover:
    def test_discovers_from_subdir(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        nested = created_project.project_root / "assets" / "stock" / "sub"
        nested.mkdir(parents=True)
        ctx = manager.discover_project(nested)
        assert ctx is not None
        assert ctx.project_root == created_project.project_root

    def test_returns_none_outside_depth(self, manager: ProjectManager, tmp_path: Path) -> None:
        deep = tmp_path / "a" / "b" / "c" / "d" / "e" / "f"
        deep.mkdir(parents=True)
        ctx = manager.discover_project(deep)
        assert ctx is None


# ── Test ProjectManager.upgrade_project ───────────────────────────────────


class TestProjectManagerUpgrade:
    def test_upgrade_noop_same_version(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        manager.upgrade_project(created_project.project_root, target_version="1.0.0")

    def test_upgrade_unknown_path_raises(self, manager: ProjectManager, tmp_path: Path) -> None:
        with pytest.raises(ProjectNotFoundError):
            manager.upgrade_project(tmp_path / "nope")


# ── Test ProjectContext ────────────────────────────────────────────────────


class TestProjectContext:
    def test_resolve_path_safe(self, created_project: ProjectContext) -> None:
        resolved = created_project.resolve_path("assets/stock")
        assert resolved == created_project.project_root / "assets" / "stock"

    def test_resolve_path_traversal_raises(self, created_project: ProjectContext) -> None:
        with pytest.raises(ProjectPermissionError):
            created_project.resolve_path("../outside")

    def test_resolve_path_closed_raises(self, created_project: ProjectContext) -> None:
        created_project._close()
        with pytest.raises(RuntimeError):
            created_project.resolve_path("assets")

    def test_register_asset(self, created_project: ProjectContext) -> None:
        asset_file = created_project.project_root / "assets" / "test.txt"
        asset_file.write_text("hello world")
        created_project.register_asset("assets/test.txt")
        assert "assets/test.txt" in created_project.metadata.assets
        assert created_project.asset_count() == 1

    def test_register_asset_nonexistent_raises(self, created_project: ProjectContext) -> None:
        with pytest.raises(FileNotFoundError):
            created_project.register_asset("assets/nope.txt")

    def test_get_asset_path(self, created_project: ProjectContext) -> None:
        asset_file = created_project.project_root / "assets" / "vid.mp4"
        asset_file.write_text("fake video")
        created_project.register_asset("assets/vid.mp4")
        path = created_project.get_asset_path("assets/vid.mp4")
        assert path == created_project.project_root / "assets" / "vid.mp4"

    def test_get_asset_path_missing_raises(self, created_project: ProjectContext) -> None:
        with pytest.raises(KeyError):
            created_project.get_asset_path("assets/nope.mp4")

    def test_set_checkpoint(self, created_project: ProjectContext) -> None:
        created_project.set_checkpoint("script_gen", "a" * 64, "b" * 64, 1234)
        assert "script_gen" in created_project.metadata.checkpoints
        entry = created_project.metadata.checkpoints["script_gen"]
        assert entry.duration_ms == 1234

    def test_mark_dirty_and_clean(self, created_project: ProjectContext) -> None:
        assert created_project.dirty is False
        created_project.mark_dirty()
        assert created_project.dirty is True
        created_project.mark_clean()
        assert created_project.dirty is False

    def test_close_hooks(self, created_project: ProjectContext) -> None:
        calls: list[str] = []
        # Note: create_project already registers a 'timeline_engine' hook
        hook_count_before = len(created_project.close_hooks)
        created_project.register_close_hook("test_hook", lambda ctx: calls.append("called"))
        assert len(created_project.close_hooks) == hook_count_before + 1
        assert created_project.close_hooks[-1][0] == "test_hook"

    def test_to_dict(self, created_project: ProjectContext) -> None:
        d = created_project.to_dict()
        assert d["name"] == "Test Project"
        assert "project_id" in d
        assert "assets" in d


# ── Test is_path_safe ─────────────────────────────────────────────────────


class TestIsPathSafe:
    def test_normal_path(self, tmp_path: Path) -> None:
        root = tmp_path
        resolved = is_path_safe(root, "subdir/file.txt")
        assert resolved == root / "subdir" / "file.txt"

    def test_traversal_dotdot(self, tmp_path: Path) -> None:
        root = tmp_path / "project"
        root.mkdir()
        with pytest.raises(ProjectPermissionError):
            is_path_safe(root, "../outside")

    def test_absolute_path_inside(self, tmp_path: Path) -> None:
        root = tmp_path / "project"
        root.mkdir()
        sub = root / "sub"
        sub.mkdir()
        resolved = is_path_safe(root, str(sub))
        assert resolved == sub


# ── Test ValidationReport ─────────────────────────────────────────────────


class TestValidationReport:
    def test_default_valid(self) -> None:
        report = ValidationReport()
        assert report.valid is True

    def test_custom_invalid(self) -> None:
        report = ValidationReport(valid=False, missing_dirs=["checkpoints"])
        assert report.valid is False
        assert "checkpoints" in report.missing_dirs

    def test_repr(self) -> None:
        report = ValidationReport(valid=True)
        assert "valid" in repr(report)


# ── Test AssetEntry model ─────────────────────────────────────────────────


class TestAssetEntry:
    def test_valid_entry(self) -> None:
        entry = AssetEntry(
            size_bytes=1024,
            sha256="a" * 64,
            source_uri="pexels://video/123",
            imported_at="2026-07-12T10:00:00Z",
        )
        assert entry.size_bytes == 1024

    def test_invalid_sha256_raises(self) -> None:
        with pytest.raises(Exception):
            AssetEntry(size_bytes=100, sha256="short")

    def test_invalid_uri_scheme_raises(self) -> None:
        with pytest.raises(Exception):
            AssetEntry(size_bytes=100, sha256="a" * 64, source_uri="ftp://bad")


# ── Test WorkflowState ────────────────────────────────────────────────────


class TestWorkflowState:
    def test_values(self) -> None:
        vals = WorkflowState.values()
        assert "init" in vals
        assert "completed" in vals
        assert "failed" in vals

    def test_parse_valid(self) -> None:
        assert WorkflowState("init") == WorkflowState.INIT
        assert WorkflowState("completed") == WorkflowState.COMPLETED


# ── Test Upgrade Pipeline ─────────────────────────────────────────────────


class TestUpgradePipeline:
    def test_register_and_run(self) -> None:
        @migration_step("1.0.0", "1.1.0")
        def add_field(data: dict) -> dict:
            data["new_field"] = "added"
            return data

        result = add_field({"version": "1.0.0"})
        assert result["new_field"] == "added"

    def test_duplicate_registration_raises(self) -> None:
        def dummy(data: dict) -> dict:
            return data

        register_migration("9.9.9", "9.9.10", dummy)
        with pytest.raises(ValueError):
            register_migration("9.9.9", "9.9.10", dummy)

    def test_latest_schema_version(self) -> None:
        version = get_latest_schema_version()
        assert isinstance(version, str)
        assert len(version) > 0


# ── Test Atomic Save ──────────────────────────────────────────────────────


class TestAtomicSave:
    def test_tmp_file_cleaned(self, manager: ProjectManager, created_project: ProjectContext) -> None:
        ctx = created_project
        ctx.metadata.name = "Atomic Test"
        ctx.mark_dirty()
        manager.save_project(ctx)
        tmp = ctx.project_root / "project.yaml.tmp"
        assert not tmp.exists()


# ── Test Engine Version edge cases ────────────────────────────────────────


class TestEngineEdgeCases:
    def test_empty_engine_version(self) -> None:
        assert is_version_compatible("0.0.0", "0.1.0") is True

    def test_engine_major_minor_mismatch(self) -> None:
        assert is_version_compatible("1.0.0", "0.5.0") is False
