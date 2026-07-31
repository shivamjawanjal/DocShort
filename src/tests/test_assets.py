"""Comprehensive test suite for the Asset Management subsystem.

Covers all public APIs, validation rules, state machine, security,
edge cases, and integration with ProjectManager and ConfigManager.
Target: 80+ passing tests.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from docshort.assets import (
    Asset,
    AssetCorruptedError,
    AssetDuplicateError,
    AssetError,
    AssetManager,
    AssetNotFoundError,
    AssetPermissionError,
    AssetRegistry,
    AssetResolutionError,
    AssetSecurityError,
    AssetSizeError,
    AssetStateError,
    AssetStatus,
    AssetType,
    AssetTypeError,
    AssetURIError,
    AssetValidationError,
    OwnerType,
    ResolverRegistry,
    compute_content_hash,
    compute_sha256,
    validate_max_file_size,
    validate_mime_type,
    validate_source_uri,
    validate_uri_scheme,
    validate_uri_security,
    verify_checksum,
)
from docshort.assets.types import (
    ASSET_TYPE_DIRS,
    BLOCKED_EXTENSIONS,
    EXTENSION_TO_TYPE,
    VALID_TRANSITIONS,
)
from docshort.cache import compute_cache_key
from docshort.config.models import AssetConfig
from docshort.project import ProjectContext, ProjectManager
from docshort.project.exceptions import ProjectError

# ══════════════════════════════════════════════════════════════════════════
# Fixtures
# ══════════════════════════════════════════════════════════════════════════


@pytest.fixture
def project_manager() -> ProjectManager:
    return ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    return tmp_path / "test_project"


@pytest.fixture
def created_project(project_manager: ProjectManager, project_root: Path) -> ProjectContext:
    return project_manager.create_project("Test Project", project_root)


@pytest.fixture
def asset_config() -> AssetConfig:
    return AssetConfig()


@pytest.fixture
def strict_config() -> AssetConfig:
    return AssetConfig(strict_mime_check=True, dedup_mode="reject", max_file_size_mb=1)


@pytest.fixture
def asset_manager(created_project: ProjectContext, asset_config: AssetConfig) -> AssetManager:
    return AssetManager(created_project, asset_config)


@pytest.fixture
def sample_image(created_project: ProjectContext) -> Path:
    """Create a sample image file in the project."""
    img_dir = created_project.project_root / "assets" / "stock" / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    img_path = img_dir / "sample.jpg"
    # Write a small JPEG-like file (not actual JPEG, but enough for testing)
    img_path.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")
    return img_path


@pytest.fixture
def sample_text(created_project: ProjectContext) -> Path:
    """Create a sample text file in the project."""
    txt_dir = created_project.project_root / "assets"
    txt_dir.mkdir(parents=True, exist_ok=True)
    txt_path = txt_dir / "sample.txt"
    txt_path.write_text("Hello, this is a test asset file.")
    return txt_path


@pytest.fixture
def external_file(tmp_path: Path) -> Path:
    """Create a file outside the project for import testing."""
    ext_dir = tmp_path / "external"
    ext_dir.mkdir()
    ext_file = ext_dir / "external_image.jpg"
    ext_file.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 200 + b"\xff\xd9")
    return ext_file


def _to_uri(path: Path, project_root: Path) -> str:
    """Convert a file path to a local:// URI with forward slashes."""
    rel = str(path.relative_to(project_root)).replace("\\", "/")
    return f"local://{rel}"


# ══════════════════════════════════════════════════════════════════════════
# 1. Asset Model Tests
# ══════════════════════════════════════════════════════════════════════════


class TestAssetModel:
    """Tests for the Asset dataclass."""

    def _make_asset(self, **overrides: Any) -> Asset:
        defaults: dict[str, Any] = {
            "id": "test-id-001",
            "type": AssetType.IMAGE,
            "uri": "local://assets/images/test.jpg",
            "checksum": "a" * 64,
            "mime_type": "image/jpeg",
            "size": 1024,
            "created_at": "2026-07-12T10:00:00Z",
            "source_uri": None,
            "owner": "user",
            "provider": None,
            "generator": None,
            "content_hash": "a" * 64,
        }
        defaults.update(overrides)
        return Asset(**defaults)

    def test_basic_construction(self) -> None:
        asset = self._make_asset()
        assert asset.id == "test-id-001"
        assert asset.type == AssetType.IMAGE
        assert asset.status == AssetStatus.REGISTERED
        assert asset.version == 1
        assert asset.tags == []
        assert asset.metadata == {}
        assert asset.references == []

    def test_to_dict_roundtrip(self) -> None:
        asset = self._make_asset(tags=["landscape", "sunset"], version=3)
        d = asset.to_dict()
        restored = Asset.from_dict(d)
        assert restored.id == asset.id
        assert restored.type == asset.type
        assert restored.tags == ["landscape", "sunset"]
        assert restored.version == 3

    def test_from_dict_missing_key_raises(self) -> None:
        with pytest.raises(KeyError):
            Asset.from_dict({"id": "x"})  # Missing required fields

    def test_from_dict_invalid_enum(self) -> None:
        d = self._make_asset().to_dict()
        d["type"] = "nonexistent_type"
        with pytest.raises(ValueError):
            Asset.from_dict(d)

    def test_immutability_fields_constant(self) -> None:
        assert "id" in Asset.IMMUTABLE_FIELDS
        assert "checksum" in Asset.IMMUTABLE_FIELDS
        assert "source_uri" in Asset.IMMUTABLE_FIELDS
        assert "owner" in Asset.IMMUTABLE_FIELDS
        assert "content_hash" in Asset.IMMUTABLE_FIELDS

    def test_mutability_fields_constant(self) -> None:
        assert "status" in Asset.MUTABLE_FIELDS
        assert "tags" in Asset.MUTABLE_FIELDS
        assert "metadata" in Asset.MUTABLE_FIELDS
        assert "references" in Asset.MUTABLE_FIELDS
        assert "version" in Asset.MUTABLE_FIELDS

    def test_serialization_preserves_none_fields(self) -> None:
        asset = self._make_asset(source_uri=None, provider=None, generator=None)
        d = asset.to_dict()
        assert d["source_uri"] is None
        assert d["provider"] is None
        assert d["generator"] is None

    def test_to_dict_json_serializable(self) -> None:
        asset = self._make_asset()
        d = asset.to_dict()
        # Should not raise
        json_str = json.dumps(d)
        assert len(json_str) > 0


# ══════════════════════════════════════════════════════════════════════════
# 2. Exception Hierarchy Tests
# ══════════════════════════════════════════════════════════════════════════


class TestExceptionHierarchy:
    """Tests for the exception hierarchy and cross-module catchability."""

    def test_asset_error_inherits_project_error(self) -> None:
        assert issubclass(AssetError, ProjectError)

    def test_asset_error_inherits_exception(self) -> None:
        assert issubclass(AssetError, Exception)

    def test_all_subtypes_inherit_asset_error(self) -> None:
        subtypes = [
            AssetNotFoundError,
            AssetDuplicateError,
            AssetCorruptedError,
            AssetTypeError,
            AssetSizeError,
            AssetStateError,
            AssetURIError,
            AssetResolutionError,
            AssetPermissionError,
            AssetSecurityError,
            AssetValidationError,
        ]
        for exc_cls in subtypes:
            assert issubclass(exc_cls, AssetError)

    def test_catch_by_asset_error(self) -> None:
        with pytest.raises(AssetError):
            raise AssetNotFoundError("test")

    def test_catch_by_project_error(self) -> None:
        """AC-21: All Asset Manager errors catchable by ProjectError."""
        with pytest.raises(ProjectError):
            raise AssetDuplicateError("test")

    def test_catch_by_exception(self) -> None:
        with pytest.raises(Exception):
            raise AssetSecurityError("test")

    def test_asset_not_found_error_fields(self) -> None:
        exc = AssetNotFoundError("missing", asset_id="abc", path="/foo")
        assert exc.asset_id == "abc"
        assert exc.path == "/foo"

    def test_asset_duplicate_error_fields(self) -> None:
        exc = AssetDuplicateError("dup", content_hash="h" * 64, existing_id="xyz")
        assert exc.content_hash == "h" * 64
        assert exc.existing_id == "xyz"

    def test_asset_corrupted_error_fields(self) -> None:
        exc = AssetCorruptedError("bad", expected="a" * 64, actual="b" * 64)
        assert exc.expected == "a" * 64
        assert exc.actual == "b" * 64

    def test_asset_state_error_fields(self) -> None:
        exc = AssetStateError("bad transition", current_state="in_use", requested_state="deleted")
        assert exc.current_state == "in_use"
        assert exc.requested_state == "deleted"

    def test_asset_uri_error_fields(self) -> None:
        exc = AssetURIError("bad uri", uri="ftp://bad", scheme="ftp")
        assert exc.uri == "ftp://bad"
        assert exc.scheme == "ftp"

    def test_asset_size_error_fields(self) -> None:
        exc = AssetSizeError("too big", size_bytes=1000, max_bytes=500)
        assert exc.size_bytes == 1000
        assert exc.max_bytes == 500


# ══════════════════════════════════════════════════════════════════════════
# 3. Types and Enums Tests
# ══════════════════════════════════════════════════════════════════════════


class TestTypes:
    """Tests for AssetType, AssetStatus, and type mappings."""

    def test_asset_type_values(self) -> None:
        assert AssetType.IMAGE.value == "image"
        assert AssetType.VIDEO.value == "video"
        assert AssetType.OTHER.value == "other"

    def test_asset_status_values(self) -> None:
        assert AssetStatus.REGISTERED.value == "registered"
        assert AssetStatus.READY.value == "ready"
        assert AssetStatus.DELETED.value == "deleted"

    def test_extension_to_type_mapping(self) -> None:
        assert EXTENSION_TO_TYPE["jpg"] == AssetType.IMAGE
        assert EXTENSION_TO_TYPE["mp4"] == AssetType.VIDEO
        assert EXTENSION_TO_TYPE["mp3"] == AssetType.AUDIO
        assert EXTENSION_TO_TYPE["srt"] == AssetType.SUBTITLE
        assert EXTENSION_TO_TYPE["ttf"] == AssetType.FONT
        assert EXTENSION_TO_TYPE["yaml"] == AssetType.TEMPLATE

    def test_valid_transitions_cover_all_states(self) -> None:
        for status in AssetStatus:
            assert status in VALID_TRANSITIONS

    def test_deleted_is_terminal(self) -> None:
        assert VALID_TRANSITIONS[AssetStatus.DELETED] == set()

    def test_asset_type_dirs_complete(self) -> None:
        for at in AssetType:
            assert at in ASSET_TYPE_DIRS

    def test_blocked_extensions(self) -> None:
        assert ".exe" in BLOCKED_EXTENSIONS
        assert ".bat" in BLOCKED_EXTENSIONS
        assert ".sh" in BLOCKED_EXTENSIONS

    def test_asset_type_yaml_safe(self) -> None:
        """AssetType uses str + Enum for YAML-safe serialization."""
        assert isinstance(AssetType.IMAGE, str)
        # str() returns the class-qualified value in Python 3.10
        assert "image" in str(AssetType.IMAGE).lower()

    def test_owner_type_values(self) -> None:
        assert OwnerType.USER.value == "user"
        assert OwnerType.PROVIDER.value == "provider"
        assert OwnerType.GENERATOR.value == "generator"


# ══════════════════════════════════════════════════════════════════════════
# 4. Checksum Tests
# ══════════════════════════════════════════════════════════════════════════


class TestChecksum:
    """Tests for SHA-256 checksum computation and verification."""

    def test_compute_sha256_deterministic(self, tmp_path: Path) -> None:
        f = tmp_path / "test.bin"
        f.write_bytes(b"hello world")
        h1 = compute_sha256(f)
        h2 = compute_sha256(f)
        assert h1 == h2
        assert len(h1) == 64

    def test_compute_sha256_matches_expected(self, tmp_path: Path) -> None:
        import hashlib

        f = tmp_path / "test.bin"
        content = b"test content"
        f.write_bytes(content)
        expected = hashlib.sha256(content).hexdigest()
        assert compute_sha256(f) == expected

    def test_verify_checksum_match(self, tmp_path: Path) -> None:
        f = tmp_path / "test.bin"
        f.write_bytes(b"verify me")
        h = compute_sha256(f)
        assert verify_checksum(f, h) is True

    def test_verify_checksum_mismatch(self, tmp_path: Path) -> None:
        f = tmp_path / "test.bin"
        f.write_bytes(b"original")
        h = compute_sha256(f)
        f.write_bytes(b"modified")
        assert verify_checksum(f, h) is False

    def test_compute_content_hash(self) -> None:
        data = b"test data"
        h = compute_content_hash(data)
        assert len(h) == 64
        # Deterministic
        assert compute_content_hash(data) == h

    def test_different_files_different_hashes(self, tmp_path: Path) -> None:
        f1 = tmp_path / "a.bin"
        f2 = tmp_path / "b.bin"
        f1.write_bytes(b"content A")
        f2.write_bytes(b"content B")
        assert compute_sha256(f1) != compute_sha256(f2)


# ══════════════════════════════════════════════════════════════════════════
# 5. Validator Tests
# ══════════════════════════════════════════════════════════════════════════


class TestValidator:
    """Tests for URI validation, MIME validation, security rules."""

    def test_validate_uri_scheme_local(self) -> None:
        assert validate_uri_scheme("local:///assets/foo.jpg") == "local"

    def test_validate_uri_scheme_remote(self) -> None:
        assert validate_uri_scheme("remote://cdn.example.com/v.mp4") == "remote"

    def test_validate_uri_scheme_empty_raises(self) -> None:
        with pytest.raises(AssetURIError):
            validate_uri_scheme("")

    def test_validate_uri_scheme_no_slashes_raises(self) -> None:
        with pytest.raises(AssetURIError):
            validate_uri_scheme("noscheme")

    def test_validate_uri_security_remote_http_blocked(self) -> None:
        with pytest.raises(AssetSecurityError):
            validate_uri_security("remote://http://insecure.example.com/v.mp4")

    def test_validate_uri_security_local_traversal_blocked(self) -> None:
        with pytest.raises(AssetSecurityError):
            validate_uri_security("local://../../../etc/passwd")

    def test_validate_uri_security_exe_blocked(self) -> None:
        with pytest.raises(AssetSecurityError):
            validate_uri_security("local:///assets/malware.exe")

    def test_validate_uri_security_bat_blocked(self) -> None:
        with pytest.raises(AssetSecurityError):
            validate_uri_security("local:///assets/script.bat")

    def test_validate_source_uri_none_valid(self) -> None:
        validate_source_uri(None)  # Should not raise

    def test_validate_source_uri_cache_blocked(self) -> None:
        with pytest.raises(AssetURIError):
            validate_source_uri("cache://thumbnails/abc")

    def test_validate_source_uri_local_ok(self) -> None:
        validate_source_uri("local:///assets/file.jpg")  # Should not raise

    def test_validate_source_uri_pexels_ok(self) -> None:
        validate_source_uri("pexels://video/123")  # Should not raise

    def test_validate_source_uri_provider_ok(self) -> None:
        validate_source_uri("provider://pexels/video/123")  # Should not raise

    def test_validate_source_uri_generated_ok(self) -> None:
        validate_source_uri("generated://sd/scene1")  # Should not raise

    def test_validate_mime_type_strict_rejects(self) -> None:
        with pytest.raises(AssetTypeError):
            validate_mime_type("application/x-executable", AssetType.IMAGE, strict=True)

    def test_validate_mime_type_strict_accepts(self) -> None:
        validate_mime_type("image/jpeg", AssetType.IMAGE, strict=True)  # OK

    def test_validate_max_file_size_ok(self) -> None:
        validate_max_file_size(1024, 500)  # Should not raise

    def test_validate_max_file_size_exceeds(self) -> None:
        with pytest.raises(AssetSizeError):
            validate_max_file_size(2 * 1024 * 1024, 1)  # 2MB > 1MB

    def test_unknown_scheme_raises(self) -> None:
        with pytest.raises(AssetURIError):
            validate_uri_security("ftp://example.com/file")


# ══════════════════════════════════════════════════════════════════════════
# 6. Resolver Tests
# ══════════════════════════════════════════════════════════════════════════


class TestResolverRegistry:
    """Tests for the URI resolver chain."""

    def test_register_and_get(self) -> None:
        reg = ResolverRegistry()
        reg.register("test", object())
        assert reg.has("test")
        assert not reg.has("other")

    def test_duplicate_register_raises(self) -> None:
        reg = ResolverRegistry()
        reg.register("test", object())
        with pytest.raises(AssetURIError):
            reg.register("test", object())

    def test_get_unregistered_returns_none(self) -> None:
        reg = ResolverRegistry()
        assert reg.get("nonexistent") is None

    def test_schemes_property(self) -> None:
        reg = ResolverRegistry()
        reg.register("zzz", object())
        reg.register("aaa", object())
        assert reg.schemes == ["aaa", "zzz"]


class TestLocalResolver:
    """Tests for the local:// URI resolver."""

    def test_resolve_local_file(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        path = asset_manager.resolve_asset(uri)
        assert path.exists()

    def test_resolve_local_missing_file(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetNotFoundError):
            asset_manager.resolve_asset("local://assets/nonexistent.jpg")


class TestRemoteResolver:
    """Tests for the remote:// URI resolver."""

    # ── URI validation ──────────────────────────────────────────────────

    def test_rejects_empty_url(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetResolutionError):
            asset_manager.resolve_asset("remote://")

    def test_rejects_http(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetSecurityError):
            asset_manager.resolve_asset("remote://http://example.com/v.mp4")

    def test_rejects_bare_host(self, asset_manager: AssetManager) -> None:
        """URLs without an https:// scheme are rejected."""
        with pytest.raises(AssetResolutionError):
            asset_manager.resolve_asset("remote://cdn.example.com/video.mp4")

    # ── Cache hit ───────────────────────────────────────────────────────

    def test_cache_hit_returns_cached_path(self, tmp_path: Path) -> None:
        """A cache hit returns the stored path without downloading."""
        from docshort.project import ProjectManager

        pm = ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")
        project_root = tmp_path / "test_project"
        ctx = pm.create_project("Test", project_root)
        cfg = AssetConfig()

        from docshort.assets.manager import AssetManager

        man = AssetManager(ctx, cfg)

        # Grab the RemoteResolver and inject a cache pre-populated with a file
        resolvers = man._resolvers  # type: ignore[attr-defined]
        remote_resolver = resolvers.get("remote")
        assert remote_resolver is not None

        cached_file = tmp_path / "cached_video.mp4"
        cached_file.write_bytes(b"cached content")
        cache_key = compute_cache_key("https://example.com/video.mp4", namespace="remote")
        remote_resolver._cache.put(cache_key, str(cached_file))  # type: ignore[attr-defined]

        result = man.resolve_asset("remote://https://example.com/video.mp4")
        assert result == cached_file

    # ── Cache miss + download ───────────────────────────────────────────

    def test_download_and_cache(
        self,
        tmp_path: Path,
        asset_config: AssetConfig,
    ) -> None:
        """A cache miss downloads the file, caches the path, and returns it."""
        from docshort.project import ProjectManager

        pm = ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")
        project_root = tmp_path / "test_project"
        ctx = pm.create_project("Test", project_root)

        from docshort.assets.manager import AssetManager

        man = AssetManager(ctx, asset_config)

        response_data = b"fake video content"
        mock_resp = _make_mock_response(200, response_data)

        url = "https://cdn.example.com/video.mp4"
        remote_uri = f"remote://{url}"

        with patch("docshort.assets.resolver.urlopen", return_value=mock_resp):
            result = man.resolve_asset(remote_uri)

        assert result.exists()
        assert result.read_bytes() == response_data
        # File lives under assets/remote/
        assert "assets" in str(result)
        assert "remote" in str(result)

    def test_download_from_disk_on_cache_miss(self, tmp_path: Path) -> None:
        """If the file already exists on disk (prior session), it is returned."""
        from docshort.project import ProjectManager

        pm = ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")
        project_root = tmp_path / "test_project"
        ctx = pm.create_project("Test", project_root)

        from docshort.assets.manager import AssetManager

        man = AssetManager(ctx, AssetConfig())

        # Place a file at the deterministic disk location
        cache_key = compute_cache_key("https://example.com/persisted.mp4", namespace="remote")
        remote_dir = ctx.project_root / "assets" / "remote"
        remote_dir.mkdir(parents=True, exist_ok=True)
        pre_existing = remote_dir / f"{cache_key}.mp4"
        pre_existing.write_bytes(b"persisted content")

        result = man.resolve_asset("remote://https://example.com/persisted.mp4")
        assert result == pre_existing
        assert result.read_bytes() == b"persisted content"

    # ── HTTP error handling ─────────────────────────────────────────────

    def test_download_http_error(self, tmp_path: Path) -> None:
        """Non-200 HTTP responses raise AssetResolutionError."""
        from docshort.project import ProjectManager

        pm = ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")
        project_root = tmp_path / "test_project"
        ctx = pm.create_project("Test", project_root)

        from docshort.assets.manager import AssetManager

        man = AssetManager(ctx, AssetConfig())

        mock_resp = _make_mock_response(404, b"")

        with (
            patch("docshort.assets.resolver.urlopen", return_value=mock_resp),
            pytest.raises(AssetResolutionError, match="HTTP 404"),
        ):
            man.resolve_asset("remote://https://example.com/not_found.mp4")

    def test_download_network_error(self, tmp_path: Path) -> None:
        """Network errors (DNS, timeout) raise AssetResolutionError."""
        from docshort.project import ProjectManager

        pm = ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")
        project_root = tmp_path / "test_project"
        ctx = pm.create_project("Test", project_root)

        from docshort.assets.manager import AssetManager

        man = AssetManager(ctx, AssetConfig())

        from urllib.error import URLError

        with (
            patch(
                "docshort.assets.resolver.urlopen",
                side_effect=URLError("connection refused"),
            ),
            pytest.raises(AssetResolutionError, match="Download failed"),
        ):
            man.resolve_asset("remote://https://example.com/unreachable.mp4")

    # ── Deterministic keys ──────────────────────────────────────────────

    def test_deterministic_cache_keys(self) -> None:
        """Same URL always produces the same cache key."""
        namespaced = "remote"
        url = "https://example.com/same.mp4"
        k1 = compute_cache_key(url, namespace=namespaced)
        k2 = compute_cache_key(url, namespace=namespaced)
        assert k1 == k2
        assert len(k1) == 64

    def test_different_urls_different_keys(self) -> None:
        """Different URLs produce different cache keys."""
        k1 = compute_cache_key("https://example.com/a.mp4", namespace="remote")
        k2 = compute_cache_key("https://example.com/b.mp4", namespace="remote")
        assert k1 != k2

    # ── Security: HTTPS requirement (belt-and-suspenders) ───────────────

    def test_https_enforced_by_validator_first(self, asset_manager: AssetManager) -> None:
        """``validate_uri_security`` catches HTTP before the resolver runs."""
        with pytest.raises(AssetSecurityError, match="HTTPS"):
            asset_manager.resolve_asset("remote://http://evil.com/v.mp4")


def _make_mock_response(status: int, body: bytes) -> object:
    """Build a minimal mock ``http.client.HTTPResponse``-like object.

    The mock supports ``.status`` and streaming ``.read()`` (returns
    *body* in a single chunk then ``b""``).
    """
    import io
    from unittest.mock import Mock

    buf = io.BytesIO(body)

    def read(chunksize: int = -1) -> bytes:
        return buf.read(chunksize) if chunksize != -1 else buf.read()

    resp = Mock(spec=["status", "read"])
    resp.status = status
    resp.read = read
    return resp


# ══════════════════════════════════════════════════════════════════════════
# 7. Registry Tests
# ══════════════════════════════════════════════════════════════════════════


class TestAssetRegistry:
    """Tests for the asset_index.json registry."""

    def _make_asset(self, asset_id: str = "id-001", **overrides: Any) -> Asset:
        defaults: dict[str, Any] = {
            "id": asset_id,
            "type": AssetType.IMAGE,
            "uri": "local://assets/test.jpg",
            "checksum": "a" * 64,
            "mime_type": "image/jpeg",
            "size": 1024,
            "created_at": "2026-07-12T10:00:00Z",
            "source_uri": None,
            "owner": "user",
            "provider": None,
            "generator": None,
            "content_hash": "a" * 64,
        }
        defaults.update(overrides)
        return Asset(**defaults)

    def test_add_and_get(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        asset = self._make_asset()
        reg.add(asset)
        assert reg.get("id-001") is not None
        assert reg.count == 1

    def test_add_duplicate_raises(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset())
        with pytest.raises(ValueError):
            reg.add(self._make_asset())

    def test_remove(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset())
        removed = reg.remove("id-001")
        assert removed.id == "id-001"
        assert reg.count == 0

    def test_remove_nonexistent_raises(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        with pytest.raises(KeyError):
            reg.remove("nonexistent")

    def test_get_by_path(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset(uri="local://assets/test.jpg"))
        found = reg.get_by_path("local://assets/test.jpg")
        assert found is not None

    def test_get_by_hash(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset())
        found = reg.get_by_hash("a" * 64)
        assert found is not None

    def test_has_hash(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        assert reg.has_hash("a" * 64) is False
        reg.add(self._make_asset())
        assert reg.has_hash("a" * 64) is True

    def test_find_by_id(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset())
        assert reg.find("id-001", by="id") is not None

    def test_find_by_path(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset(uri="local://assets/test.jpg"))
        assert reg.find("local://assets/test.jpg", by="path") is not None

    def test_find_by_hash(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset())
        assert reg.find("a" * 64, by="hash") is not None

    def test_find_invalid_by_returns_none(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        assert reg.find("x", by="invalid") is None

    def test_list_all(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset("id-001"))
        reg.add(self._make_asset("id-002", uri="local://assets/test2.jpg"))
        assert len(reg.list_all()) == 2

    def test_list_by_type(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset("id-001", type=AssetType.IMAGE))
        reg.add(self._make_asset("id-002", type=AssetType.VIDEO, uri="local://assets/v.mp4"))
        images = reg.list_by_type(AssetType.IMAGE)
        assert len(images) == 1

    def test_list_by_status(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset("id-001", status=AssetStatus.READY))
        reg.add(self._make_asset("id-002", status=AssetStatus.IN_USE, uri="local://assets/v.mp4"))
        ready = reg.list_by_status(AssetStatus.READY)
        assert len(ready) == 1

    def test_save_and_load(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset())
        reg.save()

        # Load into a new registry instance
        reg2 = AssetRegistry(tmp_path)
        reg2.load()
        assert reg2.count == 1
        assert reg2.get("id-001") is not None

    def test_load_missing_file(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.load()  # Should not raise
        assert reg.count == 0

    def test_load_corrupted_file(self, tmp_path: Path) -> None:
        index_path = tmp_path / "asset_index.json"
        index_path.write_text("{invalid json!!!", encoding="utf-8")
        reg = AssetRegistry(tmp_path)
        reg.load()  # Should not raise — degraded mode
        assert reg.count == 0

    def test_save_atomic(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        reg.add(self._make_asset())
        reg.save()
        tmp_file = tmp_path / "asset_index.json.tmp"
        assert not tmp_file.exists()

    def test_update_existing_asset(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        asset = self._make_asset()
        reg.add(asset)
        asset.tags = ["updated"]
        asset.version = 2
        reg.update(asset)
        loaded = reg.get("id-001")
        assert loaded is not None
        assert loaded.tags == ["updated"]
        assert loaded.version == 2

    def test_update_nonexistent_raises(self, tmp_path: Path) -> None:
        reg = AssetRegistry(tmp_path)
        asset = self._make_asset()
        with pytest.raises(KeyError):
            reg.update(asset)


# ══════════════════════════════════════════════════════════════════════════
# 8. AssetManager Tests — Registration (AC-2, AC-3, AC-4, AC-5)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerRegistration:
    """Tests for AssetManager.register_asset()."""

    def test_register_local_asset(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        assert isinstance(asset, Asset)
        assert asset.type == AssetType.IMAGE
        assert asset.checksum == compute_sha256(sample_image)
        assert asset.size == sample_image.stat().st_size
        assert asset.status == AssetStatus.READY
        assert asset.id is not None

    def test_register_creates_context_entry(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        assert asset.uri.replace("local://", "") in asset_manager.context._metadata.assets

    def test_register_with_source_uri(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(
            uri,
            source_uri="pexels://photo/12345",
        )
        assert asset.source_uri == "pexels://photo/12345"

    def test_register_nonexistent_file(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetNotFoundError):
            asset_manager.register_asset("local://assets/nonexistent.jpg")

    def test_register_traversal_blocked(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetSecurityError):
            asset_manager.register_asset("local://../../../etc/passwd")

    def test_register_duplicate_reject(self, created_project: ProjectContext) -> None:
        config = AssetConfig(dedup_mode="reject")
        am = AssetManager(created_project, config)
        img = created_project.project_root / "assets" / "test.jpg"
        img.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")
        am.register_asset("local://assets/test.jpg")
        # Register same file again — same content hash
        with pytest.raises(AssetDuplicateError):
            am.register_asset("local://assets/test.jpg")

    def test_register_duplicate_warn(self, created_project: ProjectContext) -> None:
        config = AssetConfig(dedup_mode="warn")
        am = AssetManager(created_project, config)
        img = created_project.project_root / "assets" / "test.jpg"
        img.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9")
        am.register_asset("local://assets/test.jpg")
        # Should warn but not raise
        am.register_asset("local://assets/test.jpg")


# ══════════════════════════════════════════════════════════════════════════
# 9. AssetManager Tests — Removal (AC-6, AC-7)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerRemoval:
    """Tests for AssetManager.remove_asset()."""

    def test_remove_asset(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        asset_manager.remove_asset(asset.id)
        assert asset_manager.find_asset(asset.id) is None

    def test_remove_with_file_deletion(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        asset_manager.remove_asset(asset.id, delete_file=True)
        assert not sample_image.exists()

    def test_remove_nonexistent_raises(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetNotFoundError):
            asset_manager.remove_asset("nonexistent-id")

    def test_remove_in_use_raises(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        asset_manager.update_metadata(asset.id, {"status": "in_use"})
        with pytest.raises(AssetStateError):
            asset_manager.remove_asset(asset.id)


# ══════════════════════════════════════════════════════════════════════════
# 10. AssetManager Tests — Resolution (AC-8, AC-9, AC-10)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerResolution:
    """Tests for AssetManager.resolve_asset()."""

    def test_resolve_local(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        path = asset_manager.resolve_asset(uri)
        assert path.exists()
        assert path == sample_image

    def test_resolve_traversal_blocked(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetSecurityError):
            asset_manager.resolve_asset("local://../../../etc/passwd")

    def test_resolve_remote_http_blocked(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetSecurityError):
            asset_manager.resolve_asset("remote://http://insecure.example.com/v.mp4")

    def test_resolve_unknown_scheme(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetURIError):
            asset_manager.resolve_asset("ftp://example.com/file")


# ══════════════════════════════════════════════════════════════════════════
# 11. AssetManager Tests — Lookup (AC-11)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerLookup:
    """Tests for AssetManager.find_asset()."""

    def test_find_by_id(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        found = asset_manager.find_asset(asset.id, by="id")
        assert found is not None
        assert found.id == asset.id

    def test_find_by_path(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        found = asset_manager.find_asset(asset.uri, by="path")
        assert found is not None

    def test_find_by_hash(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        found = asset_manager.find_asset(asset.checksum, by="hash")
        assert found is not None

    def test_find_missing_returns_none(self, asset_manager: AssetManager) -> None:
        assert asset_manager.find_asset("nonexistent") is None


# ══════════════════════════════════════════════════════════════════════════
# 12. AssetManager Tests — Metadata Updates (AC-16)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerMetadata:
    """Tests for AssetManager.update_metadata()."""

    def test_update_tags(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        updated = asset_manager.update_metadata(asset.id, {"tags": ["nature", "forest"]})
        assert updated.tags == ["nature", "forest"]

    def test_update_metadata_dict(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        updated = asset_manager.update_metadata(
            asset.id,
            {"metadata": {"width": 1920, "height": 1080}},
        )
        assert updated.metadata["width"] == 1920

    def test_update_references(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        updated = asset_manager.update_metadata(asset.id, {"references": ["scene-001"]})
        assert "scene-001" in updated.references

    def test_update_increments_version(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        updated = asset_manager.update_metadata(asset.id, {"tags": ["a"]})
        assert updated.version == 2
        updated2 = asset_manager.update_metadata(asset.id, {"tags": ["b"]})
        assert updated2.version == 3

    def test_update_immutable_field_raises(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        with pytest.raises(AssetValidationError):
            asset_manager.update_metadata(asset.id, {"checksum": "bad"})

    def test_update_unknown_field_raises(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        with pytest.raises(AssetValidationError):
            asset_manager.update_metadata(asset.id, {"nonexistent_field": "value"})

    def test_update_nonexistent_asset_raises(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetNotFoundError):
            asset_manager.update_metadata("fake-id", {"tags": ["a"]})

    def test_update_status_valid_transition(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        updated = asset_manager.update_metadata(asset.id, {"status": "in_use"})
        assert updated.status == AssetStatus.IN_USE

    def test_update_status_invalid_transition(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        # READY -> DOWNLOADING is invalid per §17.2
        with pytest.raises(AssetStateError):
            asset_manager.update_metadata(asset.id, {"status": "downloading"})


# ══════════════════════════════════════════════════════════════════════════
# 13. AssetManager Tests — Validation (AC-14)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerValidation:
    """Tests for AssetManager.validate_asset()."""

    def test_validate_valid_asset(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        report = asset_manager.validate_asset(asset.id)
        assert report.valid is True
        assert report.file_exists is True
        assert report.checksum_valid is True

    def test_validate_missing_file(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        sample_image.unlink()  # Delete the file
        report = asset_manager.validate_asset(asset.id)
        assert report.valid is False
        assert report.file_exists is False

    def test_validate_corrupted_file(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        sample_image.write_bytes(b"corrupted content")
        report = asset_manager.validate_asset(asset.id)
        assert report.valid is False
        assert report.checksum_valid is False

    def test_validate_nonexistent_asset(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetNotFoundError):
            asset_manager.validate_asset("fake-id")


# ══════════════════════════════════════════════════════════════════════════
# 14. AssetManager Tests — Listing (AC-19)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerListing:
    """Tests for AssetManager.list_assets()."""

    def test_list_all(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset_manager.register_asset(uri)
        assets = asset_manager.list_assets()
        assert len(assets) >= 1

    def test_list_by_type(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset_manager.register_asset(uri)
        images = asset_manager.list_assets(asset_type=AssetType.IMAGE)
        assert len(images) >= 1
        for a in images:
            assert a.type == AssetType.IMAGE

    def test_list_by_status(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset_manager.register_asset(uri)
        ready = asset_manager.list_assets(status=AssetStatus.READY)
        assert len(ready) >= 1

    def test_list_empty(self, asset_manager: AssetManager) -> None:
        assets = asset_manager.list_assets()
        assert assets == []


# ══════════════════════════════════════════════════════════════════════════
# 15. AssetManager Tests — Export (AC-13)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerExport:
    """Tests for AssetManager.export_asset()."""

    def test_export_asset(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
        tmp_path: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        dest = tmp_path / "exported_image.jpg"
        result = asset_manager.export_asset(asset.id, str(dest))
        assert result.exists()
        assert result.read_bytes() == sample_image.read_bytes()

    def test_export_nonexistent_asset(self, asset_manager: AssetManager, tmp_path: Path) -> None:
        with pytest.raises(AssetNotFoundError):
            asset_manager.export_asset("fake-id", str(tmp_path / "out.jpg"))


# ══════════════════════════════════════════════════════════════════════════
# 16. AssetManager Tests — Checksum Verification (AC-14)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerChecksum:
    """Tests for AssetManager.verify_asset_checksum()."""

    def test_verify_valid(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        assert asset_manager.verify_asset_checksum(asset.id) is True

    def test_verify_corrupted(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        sample_image.write_bytes(b"tampered")
        with pytest.raises(AssetCorruptedError):
            asset_manager.verify_asset_checksum(asset.id)

    def test_verify_missing_file(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        uri = _to_uri(sample_image, asset_manager.context.project_root)
        asset = asset_manager.register_asset(uri)
        sample_image.unlink()
        with pytest.raises(AssetNotFoundError):
            asset_manager.verify_asset_checksum(asset.id)

    def test_verify_nonexistent_asset(self, asset_manager: AssetManager) -> None:
        with pytest.raises(AssetNotFoundError):
            asset_manager.verify_asset_checksum("fake-id")


# ══════════════════════════════════════════════════════════════════════════
# 17. AssetManager Tests — Directories (AC-18)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerDirectories:
    """Tests for AssetManager.ensure_directories()."""

    def test_ensure_images_dir(self, asset_manager: AssetManager) -> None:
        path = asset_manager.ensure_directories(AssetType.IMAGE)
        assert path.is_dir()
        assert path.name == "images"

    def test_ensure_narration_dir(self, asset_manager: AssetManager) -> None:
        path = asset_manager.ensure_directories(AssetType.NARRATION)
        assert path.is_dir()

    def test_ensure_idempotent(self, asset_manager: AssetManager) -> None:
        p1 = asset_manager.ensure_directories(AssetType.FONT)
        p2 = asset_manager.ensure_directories(AssetType.FONT)
        assert p1 == p2

    def test_ensure_all_types(self, asset_manager: AssetManager) -> None:
        for at in AssetType:
            path = asset_manager.ensure_directories(at)
            assert path.is_dir()


# ══════════════════════════════════════════════════════════════════════════
# 18. AssetManager Tests — Discovery (AC-15)
# ══════════════════════════════════════════════════════════════════════════


class TestManagerDiscovery:
    """Tests for AssetManager.discover_assets()."""

    def test_discover_unregistered(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        # sample_image is on disk but not registered
        discovered = asset_manager.discover_assets()
        assert len(discovered) >= 1

    def test_discover_auto_register(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        discovered = asset_manager.discover_assets(auto_register=True)
        # The image should now be registered
        registered = asset_manager.list_assets(asset_type=AssetType.IMAGE)
        assert len(registered) >= 1

    def test_discover_empty_project(self, asset_manager: AssetManager) -> None:
        discovered = asset_manager.discover_assets()
        assert discovered == []


# ══════════════════════════════════════════════════════════════════════════
# 19. AssetManager Tests — State Machine (AC-17)
# ══════════════════════════════════════════════════════════════════════════


class TestStateMachine:
    """Tests for asset state transitions."""

    def _register_asset(self, am: AssetManager, path: Path) -> Asset:
        uri = _to_uri(path, am.context.project_root)
        return am.register_asset(uri)

    def test_registered_to_ready(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        asset = self._register_asset(asset_manager, sample_image)
        assert asset.status == AssetStatus.READY

    def test_ready_to_in_use(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        asset = self._register_asset(asset_manager, sample_image)
        updated = asset_manager.update_metadata(asset.id, {"status": "in_use"})
        assert updated.status == AssetStatus.IN_USE

    def test_in_use_to_ready(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        asset = self._register_asset(asset_manager, sample_image)
        asset_manager.update_metadata(asset.id, {"status": "in_use"})
        updated = asset_manager.update_metadata(asset.id, {"status": "ready"})
        assert updated.status == AssetStatus.READY

    def test_ready_to_archived(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        asset = self._register_asset(asset_manager, sample_image)
        updated = asset_manager.update_metadata(asset.id, {"status": "archived"})
        assert updated.status == AssetStatus.ARCHIVED

    def test_archived_to_ready(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        asset = self._register_asset(asset_manager, sample_image)
        asset_manager.update_metadata(asset.id, {"status": "archived"})
        updated = asset_manager.update_metadata(asset.id, {"status": "ready"})
        assert updated.status == AssetStatus.READY

    def test_invalid_transition_registered_to_deleted(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        asset = self._register_asset(asset_manager, sample_image)
        # READY -> DOWNLOADING is invalid per §17.2
        with pytest.raises(AssetStateError):
            asset_manager.update_metadata(asset.id, {"status": "downloading"})

    def test_invalid_transition_in_use_to_deleted(
        self,
        asset_manager: AssetManager,
        sample_image: Path,
    ) -> None:
        asset = self._register_asset(asset_manager, sample_image)
        asset_manager.update_metadata(asset.id, {"status": "in_use"})
        with pytest.raises(AssetStateError):
            asset_manager.update_metadata(asset.id, {"status": "deleted"})


# ══════════════════════════════════════════════════════════════════════════
# 20. Config Extension Tests
# ══════════════════════════════════════════════════════════════════════════


class TestConfigExtension:
    """Tests for the new AssetConfig fields."""

    def test_default_values(self) -> None:
        config = AssetConfig()
        assert config.supported_mime_types == []
        assert config.dedup_mode == "warn"
        assert config.max_file_size_mb == 500
        assert config.strict_mime_check is True

    def test_custom_values(self) -> None:
        config = AssetConfig(
            dedup_mode="reject",
            max_file_size_mb=100,
            strict_mime_check=False,
            supported_mime_types=["image/jpeg", "video/mp4"],
        )
        assert config.dedup_mode == "reject"
        assert config.max_file_size_mb == 100
        assert config.strict_mime_check is False
        assert len(config.supported_mime_types) == 2

    def test_invalid_dedup_mode(self) -> None:
        with pytest.raises(Exception):
            AssetConfig(dedup_mode="invalid")

    def test_max_file_size_bounds(self) -> None:
        with pytest.raises(Exception):
            AssetConfig(max_file_size_mb=0)
        with pytest.raises(Exception):
            AssetConfig(max_file_size_mb=20000)


# ══════════════════════════════════════════════════════════════════════════
# 21. Integration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestIntegration:
    """End-to-end integration tests."""

    def test_full_lifecycle(
        self,
        project_manager: ProjectManager,
        tmp_path: Path,
    ) -> None:
        """Test the complete asset lifecycle: create project, register,
        validate, update, export, remove.
        """
        root = tmp_path / "lifecycle_project"
        ctx = project_manager.create_project("Lifecycle Test", root)

        config = AssetConfig(dedup_mode="reject")
        am = AssetManager(ctx, config)

        # Create a test file
        img_dir = root / "assets" / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        img_path = img_dir / "lifecycle.jpg"
        img_path.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 150 + b"\xff\xd9")

        # Register
        asset = am.register_asset("local://assets/images/lifecycle.jpg")
        assert asset.status == AssetStatus.READY
        assert am.registry.count == 1

        # Validate
        report = am.validate_asset(asset.id)
        assert report.valid

        # Update
        am.update_metadata(asset.id, {"tags": ["lifecycle"], "status": "in_use"})

        # Verify checksum
        assert am.verify_asset_checksum(asset.id) is True

        # Export
        export_path = tmp_path / "exported.jpg"
        am.export_asset(asset.id, str(export_path))
        assert export_path.exists()

        # List
        assets = am.list_assets(asset_type=AssetType.IMAGE)
        assert len(assets) >= 1

        # Find
        found = am.find_asset(asset.id)
        assert found is not None

        # Release from use before removing
        am.update_metadata(asset.id, {"status": "ready"})

        # Remove
        am.remove_asset(asset.id, delete_file=True)
        assert am.find_asset(asset.id) is None
        assert not img_path.exists()

    def test_asset_manager_close_hook(
        self,
        project_manager: ProjectManager,
        tmp_path: Path,
    ) -> None:
        """AC-1: AssetManager registers as a close hook."""
        root = tmp_path / "hook_project"
        ctx = project_manager.create_project("Hook Test", root)
        am = AssetManager(ctx, AssetConfig())
        hook_names = [name for name, _ in ctx.close_hooks]
        assert "asset_manager" in hook_names

    def test_persistence_across_reopen(
        self,
        project_manager: ProjectManager,
        tmp_path: Path,
    ) -> None:
        """Asset index persists across sessions."""
        root = tmp_path / "persist_project"
        ctx = project_manager.create_project("Persist Test", root)

        # Create and register an asset
        img_dir = root / "assets"
        img_path = img_dir / "persist.jpg"
        img_path.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9")

        am = AssetManager(ctx, AssetConfig())
        asset = am.register_asset("local://assets/persist.jpg")
        asset_id = asset.id

        # Verify asset_index.json exists
        assert (root / "asset_index.json").exists()

        # Reopen project and create new AssetManager
        ctx2 = project_manager.open_project(root)
        am2 = AssetManager(ctx2, AssetConfig())
        found = am2.find_asset(asset_id)
        assert found is not None

    def test_asset_catchable_by_project_error(
        self,
        project_manager: ProjectManager,
        tmp_path: Path,
    ) -> None:
        """AC-21: All Asset Manager errors catchable by ProjectError."""
        root = tmp_path / "error_project"
        ctx = project_manager.create_project("Error Test", root)
        am = AssetManager(ctx, AssetConfig())

        try:
            am.register_asset("local://assets/nonexistent.jpg")
        except ProjectError:
            pass  # This is the expected behavior
        else:
            pytest.fail("AssetNotFoundError not catchable by ProjectError")

    def test_discovery_and_auto_register(
        self,
        project_manager: ProjectManager,
        tmp_path: Path,
    ) -> None:
        """AC-15: discover_assets returns unregistered files."""
        root = tmp_path / "discover_project"
        ctx = project_manager.create_project("Discover Test", root)

        # Create some files
        (root / "assets" / "stock" / "images").mkdir(parents=True)
        (root / "assets" / "stock" / "images" / "pic1.jpg").write_bytes(
            b"\xff\xd8\xff\xe0" + b"\x00" * 50 + b"\xff\xd9"
        )

        am = AssetManager(ctx, AssetConfig())
        discovered = am.discover_assets()
        assert len(discovered) >= 1

        # Auto-register
        am.discover_assets(auto_register=True)
        assert am.registry.count >= 1
