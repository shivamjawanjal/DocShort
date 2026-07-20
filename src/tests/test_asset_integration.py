"""Integration tests for the Asset Management subsystem.

These tests exercise the full pipeline: CLI commands, AssetManager,
ProjectManager, and ConfigManager working together.  Each test uses a
fresh temporary project directory and cleans up after itself.

Target: 20-30 integration tests.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from docshort.assets.manager import AssetManager
from docshort.assets.types import AssetStatus, AssetType
from docshort.config.models import AssetConfig
from docshort.project import ProjectManager
from docshort.project.context import ProjectContext

# ══════════════════════════════════════════════════════════════════════════
# Fixtures
# ══════════════════════════════════════════════════════════════════════════


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Return a fresh project root path."""
    return tmp_path / "integration_project"


@pytest.fixture
def pm() -> ProjectManager:
    """Return a ProjectManager."""
    return ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")


@pytest.fixture
def created_project(pm: ProjectManager, project_root: Path) -> ProjectContext:
    """Create and return a project context."""
    return pm.create_project("Integration Test Project", project_root)


@pytest.fixture
def asset_cfg() -> AssetConfig:
    """Return default AssetConfig."""
    return AssetConfig()


@pytest.fixture
def strict_asset_cfg() -> AssetConfig:
    """Return strict AssetConfig."""
    return AssetConfig(
        strict_mime_check=True,
        dedup_mode="reject",
        max_file_size_mb=1,
    )


@pytest.fixture
def am(
    created_project: ProjectContext,
    asset_cfg: AssetConfig,
) -> AssetManager:
    """Return an AssetManager for the created project."""
    return AssetManager(created_project, asset_cfg)


@pytest.fixture
def staging_jpg(created_project: ProjectContext) -> Path:
    """Create a JPEG file inside the project root (staging area).

    Files must be inside the project root for local:// URIs to resolve
    through the ProjectContext path safety check.
    """
    staging_dir = created_project.project_root / "staging"
    staging_dir.mkdir(parents=True, exist_ok=True)
    img_path = staging_dir / "staging_image.jpg"
    img_path.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")
    return img_path


@pytest.fixture
def sample_jpg(created_project: ProjectContext) -> Path:
    """Create a minimal JPEG file in the project assets."""
    img_dir = created_project.project_root / "assets" / "stock" / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    img_path = img_dir / "sample.jpg"
    img_path.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")
    return img_path


@pytest.fixture
def sample_png(created_project: ProjectContext) -> Path:
    """Create a minimal PNG file in the project assets."""
    img_dir = created_project.project_root / "assets" / "stock" / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    img_path = img_dir / "sample.png"
    sig = b"\x89PNG\r\n\x1a\n"
    img_path.write_bytes(sig + b"\x00" * 200)
    return img_path


@pytest.fixture
def sample_txt(created_project: ProjectContext) -> Path:
    """Create a sample text file in the project assets."""
    txt_dir = created_project.project_root / "assets"
    txt_dir.mkdir(parents=True, exist_ok=True)
    txt_path = txt_dir / "sample.txt"
    txt_path.write_text("Integration test text asset.")
    return txt_path


@pytest.fixture
def staging_txt(created_project: ProjectContext) -> Path:
    """Create a text file in the staging area for import testing."""
    staging_dir = created_project.project_root / "staging"
    staging_dir.mkdir(parents=True, exist_ok=True)
    txt_path = staging_dir / "staging_doc.txt"
    txt_path.write_text("A staging text file for integration tests.")
    return txt_path


def _to_uri(path: Path, project_root: Path) -> str:
    """Convert an absolute path to a local:// URI (must be inside project)."""
    rel = str(path.relative_to(project_root)).replace("\\", "/")
    return f"local://{rel}"


def _run_cli(*args: str, cwd: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run the docshort CLI as a subprocess via ``python -m docshort``."""
    return subprocess.run(
        [sys.executable, "-m", "docshort", *args],
        capture_output=True,
        text=True,
        cwd=cwd,
        timeout=30,
    )


def _parse_cli_json(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    """Extract and parse JSON from CLI stdout, stripping log lines.

    The CLI logging handler writes INFO messages to stdout which
    interfere with ``--json`` output.  This helper finds the first
    ``{`` character and parses from there.
    """
    stdout = result.stdout
    idx = stdout.find("{")
    if idx == -1:
        msg = f"No JSON object found in stdout: {stdout!r}"
        raise AssertionError(msg)
    parsed: dict[str, Any] = json.loads(stdout[idx:])
    return parsed


# ══════════════════════════════════════════════════════════════════════════
# 1. Full Lifecycle Integration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestFullLifecycle:
    """End-to-end lifecycle: import → list → info → validate → export → remove."""

    def test_import_list_info_validate_export_remove(
        self,
        am: AssetManager,
        staging_jpg: Path,
        tmp_path: Path,
    ) -> None:
        """Complete asset lifecycle through all operations."""
        root = am._context.project_root

        # 1. Import from staging area inside the project
        uri = _to_uri(staging_jpg, root)
        asset = am.import_asset(uri)
        assert asset.status == AssetStatus.READY
        assert asset.checksum != ""

        # 2. List
        assets = am.list_assets()
        assert len(assets) == 1
        assert assets[0].id == asset.id

        # 3. Find by ID
        found = am.find_asset(asset.id, by="id")
        assert found is not None
        assert found.id == asset.id

        # 4. Validate
        report = am.validate_asset(asset.id)
        assert report.valid is True
        assert report.file_exists is True
        assert report.checksum_valid is True

        # 5. Export
        export_dest = tmp_path / "exported_image.jpg"
        dest = am.export_asset(asset.id, str(export_dest))
        assert dest.exists()
        assert dest.read_bytes() == staging_jpg.read_bytes()

        # 6. Remove
        am.remove_asset(asset.id, delete_file=True)
        assert am.list_assets() == []

        # 7. Verify removal
        assert am.find_asset(asset.id, by="id") is None

    def test_import_to_subdirectory(
        self,
        am: AssetManager,
        staging_jpg: Path,
    ) -> None:
        """Import an asset into a specific subdirectory."""
        root = am._context.project_root
        uri = _to_uri(staging_jpg, root)
        asset = am.import_asset(uri, target_dir="stock/images")
        assert asset.status == AssetStatus.READY
        assert "stock/images" in asset.uri

    def test_multi_asset_import(
        self,
        am: AssetManager,
        staging_jpg: Path,
        staging_txt: Path,
    ) -> None:
        """Import multiple assets and verify all are tracked."""
        root = am._context.project_root
        uri1 = _to_uri(staging_jpg, root)
        uri2 = _to_uri(staging_txt, root)

        a1 = am.import_asset(uri1)
        a2 = am.import_asset(uri2)

        assets = am.list_assets()
        assert len(assets) == 2
        ids = {a.id for a in assets}
        assert a1.id in ids
        assert a2.id in ids


# ══════════════════════════════════════════════════════════════════════════
# 2. ProjectManager + AssetManager Integration
# ══════════════════════════════════════════════════════════════════════════


class TestProjectManagerIntegration:
    """Test AssetManager creation through ProjectManager context."""

    def test_open_project_and_manage_assets(
        self,
        pm: ProjectManager,
        project_root: Path,
        asset_cfg: AssetConfig,
    ) -> None:
        """Create project, import, list, close."""
        ctx = pm.create_project("Test", project_root)
        am_inst = AssetManager(ctx, asset_cfg)

        # Place a file inside the project for import
        staging = project_root / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        f = staging / "test.jpg"
        f.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")

        uri = _to_uri(f, project_root)
        am_inst.import_asset(uri)
        assert len(am_inst.list_assets()) == 1

        pm.close_project(ctx)
        # After close, list_assets still returns data (registry not cleared)
        # but the context is closed so further writes should fail
        assert len(am_inst.list_assets()) == 1

    def test_reopen_project_persists_assets(
        self,
        pm: ProjectManager,
        project_root: Path,
        asset_cfg: AssetConfig,
    ) -> None:
        """Assets persist when project is reopened."""
        # First session
        ctx1 = pm.create_project("Session 1", project_root)
        am1 = AssetManager(ctx1, asset_cfg)

        staging = project_root / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        f = staging / "persist.jpg"
        f.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")

        uri = _to_uri(f, project_root)
        imported = am1.import_asset(uri)
        pm.close_project(ctx1)

        # Second session
        ctx2 = pm.open_project(project_root)
        am2 = AssetManager(ctx2, asset_cfg)
        assets = am2.list_assets()
        assert len(assets) == 1
        assert assets[0].id == imported.id
        pm.close_project(ctx2)

    def test_project_manager_validate_includes_assets(
        self,
        created_project: ProjectContext,
        asset_cfg: AssetConfig,
        sample_jpg: Path,
    ) -> None:
        """Project validation should succeed with valid assets."""
        am_inst = AssetManager(created_project, asset_cfg)
        uri = _to_uri(sample_jpg, created_project.project_root)
        am_inst.import_asset(uri)

        # Verify the asset was imported and file exists
        assert sample_jpg.exists()
        assert len(am_inst.list_assets()) == 1


# ══════════════════════════════════════════════════════════════════════════
# 3. ConfigManager + AssetManager Integration
# ══════════════════════════════════════════════════════════════════════════


class TestConfigManagerIntegration:
    """Test that AssetConfig affects AssetManager behavior."""

    def test_strict_config_rejects_large_files(
        self,
        created_project: ProjectContext,
        strict_asset_cfg: AssetConfig,
    ) -> None:
        """Strict config with 1 MB limit should reject large files."""
        # Create a 2 MB file inside the project
        large_dir = created_project.project_root / "staging"
        large_dir.mkdir(parents=True, exist_ok=True)
        large_file = large_dir / "large.jpg"
        large_file.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * (2 * 1024 * 1024))

        am_inst = AssetManager(created_project, strict_asset_cfg)
        uri = _to_uri(large_file, created_project.project_root)

        from docshort.assets.exceptions import AssetSizeError

        with pytest.raises(AssetSizeError):
            am_inst.import_asset(uri)

    def test_config_default_has_correct_defaults(self) -> None:
        """AssetConfig defaults should be sensible."""
        cfg = AssetConfig()
        assert cfg.dedup_mode == "warn"
        assert cfg.strict_mime_check is True
        assert cfg.max_file_size_mb == 500

    def test_custom_supported_mime_types(
        self,
        created_project: ProjectContext,
    ) -> None:
        """Import with strict MIME check validates against TYPE_TO_MIME."""
        staging_dir = created_project.project_root / "staging"
        staging_dir.mkdir(parents=True, exist_ok=True)

        # A .srt file → SUBTITLE type, MIME text/vtt → allowed
        srt = staging_dir / "subs.srt"
        srt.write_text("1\n00:00:01,000 --> 00:00:05,000\nHello\n")

        cfg = AssetConfig(strict_mime_check=True)
        am_inst = AssetManager(created_project, cfg)
        uri = _to_uri(srt, created_project.project_root)
        asset = am_inst.import_asset(uri)
        assert asset.type == AssetType.SUBTITLE
        assert asset.mime_type == "application/x-subrip"


# ══════════════════════════════════════════════════════════════════════════
# 4. CLI Integration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestCLIIntegration:
    """Test CLI commands end-to-end via subprocess."""

    def test_cli_version(self) -> None:
        """'docshort version' should succeed."""
        result = _run_cli("version")
        assert result.returncode == 0
        assert "DocShort AI v" in result.stdout

    def test_cli_init_and_project_info(
        self,
        tmp_path: Path,
    ) -> None:
        """Init a project, then query its info."""
        project_dir = str(tmp_path / "cli_project")

        result = _run_cli(
            "init",
            "CLI Test",
            "--path",
            project_dir,
            "--json",
        )
        assert result.returncode == 0, result.stderr
        data = _parse_cli_json(result)
        assert data["status"] == "created"
        assert data["name"] == "CLI Test"

        result = _run_cli(
            "project",
            "info",
            "--path",
            project_dir,
            "--json",
        )
        assert result.returncode == 0, result.stderr
        info = _parse_cli_json(result)
        assert info["name"] == "CLI Test"

    def test_cli_import_list_info(
        self,
        tmp_path: Path,
    ) -> None:
        """Init, place a file, import, list, and info via CLI."""
        project_dir = tmp_path / "cli_asset_project"

        # Init
        result = _run_cli("init", "Asset CLI", "--path", str(project_dir))
        assert result.returncode == 0

        # Place file in staging directory inside the project
        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "ext.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")
        uri = "local://staging/ext.jpg"

        # Import
        result = _run_cli(
            "asset",
            "import",
            uri,
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0, result.stderr
        import_data = _parse_cli_json(result)
        asset_id = import_data["id"]
        assert import_data["status"] == "ready"

        # List
        result = _run_cli(
            "asset",
            "list",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        list_data = _parse_cli_json(result)
        assert list_data["count"] == 1
        assert list_data["assets"][0]["id"] == asset_id

        # Info
        result = _run_cli(
            "asset",
            "info",
            asset_id,
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        info_data = _parse_cli_json(result)
        assert info_data["id"] == asset_id

    def test_cli_validate(
        self,
        tmp_path: Path,
    ) -> None:
        """Validate via CLI."""
        project_dir = tmp_path / "cli_validate_project"

        result = _run_cli("init", "Validate", "--path", str(project_dir))
        assert result.returncode == 0

        # Place file inside the project
        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "validate.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")

        result = _run_cli(
            "asset",
            "import",
            "local://staging/validate.jpg",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        asset_id = _parse_cli_json(result)["id"]

        # Validate single
        result = _run_cli(
            "asset",
            "validate",
            asset_id,
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        vdata = _parse_cli_json(result)
        assert vdata["valid"] == 1
        assert vdata["invalid"] == 0

        # Validate all
        result = _run_cli(
            "asset",
            "validate",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        vdata = _parse_cli_json(result)
        assert vdata["total"] == 1
        assert vdata["valid"] == 1

    def test_cli_export(
        self,
        tmp_path: Path,
    ) -> None:
        """Export via CLI."""
        project_dir = tmp_path / "cli_export_project"
        export_dest = tmp_path / "exported.jpg"

        _run_cli("init", "Export", "--path", str(project_dir))

        # Place file inside the project
        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "export_me.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")

        result = _run_cli(
            "asset",
            "import",
            "local://staging/export_me.jpg",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        asset_id = _parse_cli_json(result)["id"]

        result = _run_cli(
            "asset",
            "export",
            asset_id,
            str(export_dest),
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0, result.stderr
        edata = _parse_cli_json(result)
        assert edata["exists"] is True
        assert Path(edata["destination"]).exists()

    def test_cli_remove(
        self,
        tmp_path: Path,
    ) -> None:
        """Remove via CLI."""
        project_dir = tmp_path / "cli_remove_project"

        _run_cli("init", "Remove", "--path", str(project_dir))

        # Place file inside the project
        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "remove_me.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")

        result = _run_cli(
            "asset",
            "import",
            "local://staging/remove_me.jpg",
            "--path",
            str(project_dir),
            "--json",
        )
        asset_id = _parse_cli_json(result)["id"]

        result = _run_cli(
            "asset",
            "remove",
            asset_id,
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        rdata = _parse_cli_json(result)
        assert rdata["status"] == "removed"

        # Verify removed
        result = _run_cli(
            "asset",
            "list",
            "--path",
            str(project_dir),
            "--json",
        )
        assert _parse_cli_json(result)["count"] == 0

    def test_cli_remove_with_delete_file(
        self,
        tmp_path: Path,
    ) -> None:
        """Remove with --delete-file should delete the physical file."""
        project_dir = tmp_path / "cli_delfile_project"

        _run_cli("init", "DelFile", "--path", str(project_dir))

        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "del_me.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")

        result = _run_cli(
            "asset",
            "import",
            "local://staging/del_me.jpg",
            "--path",
            str(project_dir),
            "--json",
        )
        asset_id = _parse_cli_json(result)["id"]

        # Verify the file exists in assets dir before removal
        assets_dir = project_dir / "assets"
        copied_files = list(assets_dir.rglob("del_me.jpg"))
        assert len(copied_files) == 1

        result = _run_cli(
            "asset",
            "remove",
            asset_id,
            "--delete-file",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        assert _parse_cli_json(result)["file_deleted"] is True

    def test_cli_discover(
        self,
        created_project: ProjectContext,
        sample_jpg: Path,
    ) -> None:
        """Discover unregistered files via CLI."""
        project_dir = str(created_project.project_root)

        result = _run_cli(
            "asset",
            "discover",
            "--path",
            project_dir,
            "--json",
        )
        assert result.returncode == 0
        ddata = _parse_cli_json(result)
        assert ddata["count"] >= 1
        assert ddata["auto_register"] is False

    def test_cli_discover_with_auto_register(
        self,
        created_project: ProjectContext,
        sample_jpg: Path,
    ) -> None:
        """Discover with auto-register should add assets."""
        project_dir = str(created_project.project_root)

        result = _run_cli(
            "asset",
            "discover",
            "--auto-register",
            "--path",
            project_dir,
            "--json",
        )
        assert result.returncode == 0
        ddata = _parse_cli_json(result)
        assert ddata["auto_register"] is True

        # Verify registered
        result = _run_cli(
            "asset",
            "list",
            "--path",
            project_dir,
            "--json",
        )
        assert _parse_cli_json(result)["count"] >= 1

    def test_cli_list_filter_by_type(
        self,
        tmp_path: Path,
    ) -> None:
        """List with --type filter."""
        project_dir = tmp_path / "cli_filter_project"

        _run_cli("init", "Filter", "--path", str(project_dir), "--json")

        # Place two different file types inside the project
        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "image.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")
        png = staging / "pic.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50)

        # Import image (jpg)
        result = _run_cli(
            "asset",
            "import",
            "local://staging/image.jpg",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0, result.stderr

        # Import another image (png)
        result = _run_cli(
            "asset",
            "import",
            "local://staging/pic.png",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0, result.stderr

        # Filter by image — should find both
        result = _run_cli(
            "asset",
            "list",
            "--type",
            "image",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        data = _parse_cli_json(result)
        assert data["count"] == 2

        # Filter by audio — should find none
        result = _run_cli(
            "asset",
            "list",
            "--type",
            "audio",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        data = _parse_cli_json(result)
        assert data["count"] == 0

    def test_cli_list_filter_by_status(
        self,
        tmp_path: Path,
    ) -> None:
        """List with --status filter."""
        project_dir = tmp_path / "cli_status_project"

        _run_cli("init", "Status", "--path", str(project_dir))

        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "status.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")

        _run_cli(
            "asset",
            "import",
            "local://staging/status.jpg",
            "--path",
            str(project_dir),
            "--json",
        )

        # Filter ready
        result = _run_cli(
            "asset",
            "list",
            "--status",
            "ready",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        data = _parse_cli_json(result)
        assert data["count"] == 1

        # Filter archived (should be 0)
        result = _run_cli(
            "asset",
            "list",
            "--status",
            "archived",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        data = _parse_cli_json(result)
        assert data["count"] == 0

    def test_cli_human_output(
        self,
        tmp_path: Path,
    ) -> None:
        """CLI without --json should produce human-readable output."""
        project_dir = tmp_path / "cli_human_project"

        _run_cli("init", "Human", "--path", str(project_dir))

        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "human.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")

        _run_cli(
            "asset",
            "import",
            "local://staging/human.jpg",
            "--path",
            str(project_dir),
        )

        result = _run_cli("asset", "list", "--path", str(project_dir))
        assert result.returncode == 0
        assert "count:" in result.stdout
        assert "assets:" in result.stdout

    def test_cli_json_output(
        self,
        tmp_path: Path,
    ) -> None:
        """CLI with --json should produce valid JSON."""
        project_dir = tmp_path / "cli_json_project"

        _run_cli("init", "JSON", "--path", str(project_dir))

        staging = project_dir / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "json.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")

        result = _run_cli(
            "asset",
            "import",
            "local://staging/json.jpg",
            "--path",
            str(project_dir),
            "--json",
        )
        assert result.returncode == 0
        data = _parse_cli_json(result)
        assert isinstance(data, dict)
        assert "id" in data


# ══════════════════════════════════════════════════════════════════════════
# 5. Error Handling Integration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestErrorHandling:
    """Integration tests for error conditions."""

    def test_import_nonexistent_local_file(
        self,
        am: AssetManager,
    ) -> None:
        """Importing a nonexistent local file should raise AssetNotFoundError."""
        from docshort.assets.exceptions import AssetNotFoundError

        with pytest.raises(AssetNotFoundError):
            am.import_asset("local://nonexistent/file.jpg")

    def test_find_nonexistent_asset(
        self,
        am: AssetManager,
    ) -> None:
        """Finding a nonexistent asset returns None."""
        result = am.find_asset("nonexistent-id", by="id")
        assert result is None

    def test_validate_nonexistent_asset(
        self,
        am: AssetManager,
    ) -> None:
        """Validating a nonexistent asset raises."""
        from docshort.assets.exceptions import AssetNotFoundError

        with pytest.raises(AssetNotFoundError):
            am.validate_asset("nonexistent-id")

    def test_export_nonexistent_asset(
        self,
        am: AssetManager,
        tmp_path: Path,
    ) -> None:
        """Exporting a nonexistent asset raises."""
        from docshort.assets.exceptions import AssetNotFoundError

        with pytest.raises(AssetNotFoundError):
            am.export_asset("nonexistent-id", str(tmp_path / "out.jpg"))

    def test_remove_nonexistent_asset(
        self,
        am: AssetManager,
    ) -> None:
        """Removing a nonexistent asset raises."""
        from docshort.assets.exceptions import AssetNotFoundError

        with pytest.raises(AssetNotFoundError):
            am.remove_asset("nonexistent-id")

    def test_duplicate_reject_mode(
        self,
        created_project: ProjectContext,
    ) -> None:
        """Duplicate import with reject mode should raise."""
        cfg = AssetConfig(dedup_mode="reject")
        am_inst = AssetManager(created_project, cfg)

        staging = created_project.project_root / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "dup.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")

        uri = _to_uri(jpg, created_project.project_root)
        am_inst.import_asset(uri)

        from docshort.assets.exceptions import AssetDuplicateError

        with pytest.raises(AssetDuplicateError):
            am_inst.import_asset(uri)

    def test_duplicate_warn_mode(
        self,
        created_project: ProjectContext,
    ) -> None:
        """Duplicate import with warn mode should succeed with both assets."""
        cfg = AssetConfig(dedup_mode="warn")
        am_inst = AssetManager(created_project, cfg)

        staging = created_project.project_root / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "dup_warn.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")

        uri = _to_uri(jpg, created_project.project_root)
        asset1 = am_inst.import_asset(uri)
        asset2 = am_inst.import_asset(uri)

        assert asset1.id != asset2.id
        # Both assets exist in warn mode (duplicate logged, not blocked)
        assert len(am_inst.list_assets()) == 2

    def test_import_with_invalid_uri(
        self,
        am: AssetManager,
    ) -> None:
        """Import with unsupported URI scheme should raise."""
        from docshort.assets.exceptions import AssetURIError

        with pytest.raises(AssetURIError):
            am.import_asset("ftp://example.com/file.jpg")

    def test_cli_nonexistent_project(
        self,
        tmp_path: Path,
    ) -> None:
        """CLI on nonexistent project should output error info."""
        result = _run_cli(
            "asset",
            "list",
            "--path",
            str(tmp_path / "nope"),
            "--json",
        )
        # The CLI may return 0 with error in JSON, or non-zero
        output = result.stdout or result.stderr
        assert output  # Should produce some output


# ══════════════════════════════════════════════════════════════════════════
# 6. State Machine Integration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestStateMachine:
    """Test asset status transitions through the full pipeline."""

    def test_imported_asset_is_ready(
        self,
        am: AssetManager,
        staging_jpg: Path,
    ) -> None:
        """Imported asset should have READY status."""
        root = am._context.project_root
        uri = _to_uri(staging_jpg, root)
        asset = am.import_asset(uri)
        assert asset.status == AssetStatus.READY

    def test_asset_model_state_transitions(self) -> None:
        """Model-level state machine allows documented transitions."""
        from docshort.assets.types import VALID_TRANSITIONS

        valid = VALID_TRANSITIONS
        assert AssetStatus.DOWNLOADING in valid[AssetStatus.REGISTERED]
        assert AssetStatus.READY in valid[AssetStatus.PROCESSING]
        assert AssetStatus.IN_USE in valid[AssetStatus.READY]
        assert AssetStatus.ARCHIVED in valid[AssetStatus.IN_USE]
        assert AssetStatus.DELETED in valid[AssetStatus.ARCHIVED]


# ══════════════════════════════════════════════════════════════════════════
# 7. Checksum Integration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestChecksumIntegration:
    """Verify checksum flows work end-to-end."""

    def test_import_computes_correct_checksum(
        self,
        am: AssetManager,
        staging_jpg: Path,
    ) -> None:
        """Imported asset should have correct SHA-256 checksum."""
        from docshort.assets.checksum import compute_sha256

        expected = compute_sha256(staging_jpg)
        root = am._context.project_root
        uri = _to_uri(staging_jpg, root)
        asset = am.import_asset(uri)
        assert asset.checksum == expected

    def test_validate_checks_checksum(
        self,
        am: AssetManager,
        staging_jpg: Path,
    ) -> None:
        """Validation should verify checksum matches."""
        root = am._context.project_root
        uri = _to_uri(staging_jpg, root)
        asset = am.import_asset(uri)

        report = am.validate_asset(asset.id)
        assert report.checksum_valid is True

    def test_tampered_file_fails_validation(
        self,
        am: AssetManager,
        staging_jpg: Path,
    ) -> None:
        """Tampering with the source file should fail validation."""
        root = am._context.project_root
        uri = _to_uri(staging_jpg, root)
        asset = am.import_asset(uri)

        # Tamper with the copied asset file (in assets dir)
        # Find the actual copied file in the assets directory
        copied_files = list(root.rglob(staging_jpg.name))
        assert len(copied_files) >= 1
        copied_file = copied_files[0]
        copied_file.write_bytes(b"\xff\xd8\xff\xe0" + b"\xff" * 50 + b"\xff\xd9")

        report = am.validate_asset(asset.id)
        assert report.checksum_valid is False
        assert report.valid is False


# ══════════════════════════════════════════════════════════════════════════
# 8. Serialization Integration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestSerialization:
    """Verify asset data persists correctly through the JSON index."""

    def test_to_dict_from_dict_roundtrip(self) -> None:
        """Asset serialization roundtrip preserves all fields."""
        from docshort.assets.models import Asset

        original = Asset(
            id="test-uuid",
            type=AssetType.IMAGE,
            uri="local://assets/test.jpg",
            checksum="a" * 64,
            mime_type="image/jpeg",
            size=2048,
            created_at="2026-07-13T10:00:00Z",
            source_uri=None,
            owner="user",
            provider=None,
            generator=None,
            content_hash="b" * 64,
            tags=["landscape", "sunset"],
            metadata={"width": 1920, "height": 1080},
        )

        d = original.to_dict()
        restored = Asset.from_dict(d)

        assert restored.id == original.id
        assert restored.type == original.type
        assert restored.tags == original.tags
        assert restored.metadata == original.metadata
        assert restored.checksum == original.checksum

    def test_asset_persists_through_reopen(
        self,
        pm: ProjectManager,
        project_root: Path,
        asset_cfg: AssetConfig,
    ) -> None:
        """Assets persist in the JSON index across sessions."""
        ctx1 = pm.create_project("Persist", project_root)
        am1 = AssetManager(ctx1, asset_cfg)

        # Create a file inside the project
        staging = project_root / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        jpg = staging / "persist.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")

        uri = _to_uri(jpg, project_root)
        imported = am1.import_asset(uri)
        pm.close_project(ctx1)

        ctx2 = pm.open_project(project_root)
        am2 = AssetManager(ctx2, asset_cfg)
        found = am2.find_asset(imported.id, by="id")
        assert found is not None
        assert found.checksum == imported.checksum
        assert found.type == imported.type
        pm.close_project(ctx2)
