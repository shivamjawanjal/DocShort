"""URI resolution chain with pluggable scheme-based resolvers.

Implements the scheme dispatch table defined in TASK-011A §18.  Each
URI scheme maps to exactly one resolver.  Built-in resolvers are
registered at ``AssetManager`` startup; plugins may register additional
resolvers for custom schemes.
"""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from docshort.assets.checksum import compute_sha256
from docshort.assets.exceptions import (
    AssetCorruptedError,
    AssetResolutionError,
    AssetSecurityError,
    AssetURIError,
)
from docshort.assets.types import ResolverProtocol
from docshort.assets.validator import validate_uri_scheme
from docshort.cache import Cache, compute_cache_key
from docshort.telemetry import track

if TYPE_CHECKING:
    from docshort.project.context import ProjectContext

logger = logging.getLogger("docshort.assets.resolver")

# ── Built-in Resolver Implementations ─────────────────────────────────────


class LocalResolver:
    """Resolves ``local://`` URIs to file paths within the project root.

    Resolution uses ``ProjectContext.resolve_path()`` which enforces
    path traversal prevention via ``is_path_safe()``.
    """

    def __init__(self, context: ProjectContext) -> None:  # noqa: D107
        self._context = context

    def validate(self, uri: str) -> bool:
        """Validate the URI is a well-formed ``local://`` URI."""
        scheme = validate_uri_scheme(uri)
        return scheme == "local"

    def resolve(self, uri: str) -> Path:
        """Resolve to an absolute path within the project root.

        Raises:
            AssetSecurityError: If the resolved path escapes the project root.
            AssetNotFoundError: If the file does not exist.

        """
        # Extract path after local://
        after_scheme = uri[len("local://") :]
        if not after_scheme:
            raise AssetResolutionError(
                "Empty path in local:// URI",
                uri=uri,
            )

        # Strip leading slash for relative path resolution
        relative = after_scheme.lstrip("/")
        resolved = self._context.resolve_path(relative)

        if not resolved.exists():
            from docshort.assets.exceptions import AssetNotFoundError

            raise AssetNotFoundError(
                f"Local file not found: {uri}",
                path=str(resolved),
            )

        return resolved


class RemoteResolver:
    """Resolves ``remote://`` URIs via HTTP/HTTPS download.

    Downloads remote assets to the project's ``assets/remote/`` directory,
    caches the resolved path in-memory via the Cache module, and returns
    the local file path.  On subsequent resolutions the cached path is
    returned without a network round-trip.
    """

    def __init__(  # noqa: D107
        self,
        context: ProjectContext,
        cache: Cache | None = None,
    ) -> None:
        self._context = context
        self._cache: Cache = cache or Cache(
            max_items=100,
            default_ttl_seconds=86400,
            namespace="remote_assets",
        )
        self._remote_dir: Path | None = None

    def validate(self, uri: str) -> bool:
        """Validate the URI is a well-formed ``remote://`` URI."""
        scheme = validate_uri_scheme(uri)
        return scheme == "remote"

    def resolve(self, uri: str) -> Path:
        """Resolve a remote URI by downloading the asset.

        Resolution pipeline:
          1. Extract the actual URL from the ``remote://`` wrapper.
          2. Compute a deterministic cache key from the URL.
          3. Check the in-memory cache — return cached path on hit.
          4. Check the on-disk store — file may survive from a prior session.
          5. Download the asset on cache + disk miss.
          6. Return the resolved local path.

        Args:
            uri: A ``remote://`` URI wrapping an HTTPS URL.

        Returns:
            Absolute ``Path`` to the downloaded file on disk.

        Raises:
            AssetSecurityError: If the wrapped URL uses plain HTTP.
            AssetResolutionError: If the URL is empty or the download fails.

        """
        after_scheme = uri[len("remote://") :]

        if not after_scheme:
            raise AssetResolutionError(
                "Empty URL in remote:// URI",
                uri=uri,
                reason="no URL provided",
            )

        # Reject plain HTTP (belt-and-suspenders —
        # AssetManager.resolve_asset already calls validate_uri_security).
        if after_scheme.startswith("http://"):
            raise AssetSecurityError(
                "Remote URIs must use HTTPS",
                attempted_path=uri,
                detail="HTTP is not allowed",
            )

        # Ensure the wrapped value is a valid HTTPS URL (not bare host).
        if not after_scheme.startswith("https://"):
            raise AssetResolutionError(
                "Remote URI must wrap an HTTPS URL",
                uri=uri,
                reason=f"unexpected format: {after_scheme[:64]}",
            )

        # 1. Deterministic cache key from the raw URL
        cache_key = compute_cache_key(after_scheme, namespace="remote")

        # 2. In-memory cache hit
        cached = self._cache.get(cache_key)
        if cached is not None:
            p = Path(cached)
            if p.exists():
                return p
            # Stale entry — file was deleted since last access
            self._cache.remove(cache_key)

        # 3. On-disk hit (file survived a process restart)
        ext = _extract_url_extension(after_scheme)
        disk_path = self._remote_directory / f"{cache_key}{ext}"
        if disk_path.exists():
            self._cache.put(cache_key, str(disk_path))
            return disk_path

        # 4. Download on miss
        return self._download_and_cache(after_scheme, cache_key, ext)

    @track("assets.download_ms")
    def _download_and_cache(self, url: str, cache_key: str, ext: str) -> Path:
        """Download *url*, store in the remote directory, and cache the path.

        Uses a temporary file for the download, computes a SHA-256
        checksum, then moves the file to its final deterministic
        location.  The resolved path is stored in the in-memory cache
        so subsequent resolutions skip the network round-trip.
        """
        fd, tmp_str = tempfile.mkstemp(suffix=".download")
        try:
            with os.fdopen(fd, "wb") as buf:
                req = Request(url, headers={"User-Agent": "DocShort/1.0"})
                try:
                    resp = urlopen(req, timeout=30)
                except URLError as exc:
                    raise AssetResolutionError(
                        f"Download failed: {exc.reason}",
                        uri=url,
                        reason=str(exc.reason),
                    ) from exc

                if resp.status != 200:
                    raise AssetResolutionError(
                        f"Download failed with HTTP {resp.status}",
                        uri=url,
                        reason=f"HTTP {resp.status}",
                    )

                # Streaming read — safe for large media files
                while True:
                    chunk = resp.read(65_536)
                    if not chunk:
                        break
                    buf.write(chunk)

            tmp_path = Path(tmp_str)
            checksum = compute_sha256(tmp_path)

            dest = self._remote_directory / f"{cache_key}{ext}"

            if dest.exists():
                # Race: another process wrote the same file first.
                existing_cs = compute_sha256(dest)
                if existing_cs != checksum:
                    # ponytail: URL-hash collision across different content.
                    # Add a checksum suffix to disambiguate.
                    dest = self._remote_directory / f"{cache_key}_{checksum[:8]}{ext}"
                else:
                    tmp_path.unlink()
                    self._cache.put(cache_key, str(dest))
                    return dest

            shutil.move(str(tmp_path), str(dest))
            self._cache.put(cache_key, str(dest))
            return dest

        except (AssetResolutionError, AssetCorruptedError):
            # Re-raise known asset errors without cleanup interference.
            # The temp file may or may not exist depending on where the
            # error occurred.
            _try_unlink(tmp_str)
            raise

        except Exception:
            _try_unlink(tmp_str)
            raise

    # ── Internal helpers ───────────────────────────────────────────────

    @property
    def _remote_directory(self) -> Path:
        """Lazy-initialised path to ``assets/remote/`` under the project root."""
        if self._remote_dir is None:
            self._remote_dir = self._context.project_root / "assets" / "remote"
            self._remote_dir.mkdir(parents=True, exist_ok=True)
        return self._remote_dir


class ProviderResolver:
    """Resolves ``provider://`` URIs (e.g. pexels, unsplash).

    Provider-specific resolution requires provider implementations.
    """

    def validate(self, uri: str) -> bool:
        """Validate the URI is a well-formed ``provider://`` URI."""
        scheme = validate_uri_scheme(uri)
        return scheme == "provider"

    def resolve(self, uri: str) -> Path:
        """Resolve a provider URI.

        Provider resolution requires provider plugin implementations.
        """
        # TODO: Provider plugin integration
        raise AssetResolutionError(
            "Provider resolution not yet implemented",
            uri=uri,
            reason="provider plugin required",
        )


class PackageResolver:
    """Resolves ``package://`` URIs within DocShort package archives."""

    def validate(self, uri: str) -> bool:
        """Validate the URI is a well-formed ``package://`` URI."""
        scheme = validate_uri_scheme(uri)
        return scheme == "package"

    def resolve(self, uri: str) -> Path:
        """Resolve a package URI."""
        # TODO: Package archive integration
        raise AssetResolutionError(
            "Package resolution not yet implemented",
            uri=uri,
            reason="package module required",
        )


class GeneratedResolver:
    """Resolves ``generated://`` URIs for AI-generated assets."""

    def validate(self, uri: str) -> bool:
        """Validate the URI is a well-formed ``generated://`` URI."""
        scheme = validate_uri_scheme(uri)
        return scheme == "generated"

    def resolve(self, uri: str) -> Path:
        """Resolve a generated URI.

        Generated assets must be registered after the generation
        pipeline produces the file.
        """
        raise AssetResolutionError(
            "Generated asset not yet available — register after generation",
            uri=uri,
            reason="generation pipeline not run",
        )


class PluginResolver:
    """Resolves ``plugin://`` URIs via registered plugin resolvers."""

    def validate(self, uri: str) -> bool:
        """Validate the URI is a well-formed ``plugin://`` URI."""
        scheme = validate_uri_scheme(uri)
        return scheme == "plugin"

    def resolve(self, uri: str) -> Path:
        """Resolve a plugin URI."""
        raise AssetResolutionError(
            "Plugin resolution requires a registered plugin resolver",
            uri=uri,
            reason="no plugin resolver registered",
        )


class CacheResolver:
    """Resolves ``cache://`` URIs (internal-only)."""

    def validate(self, uri: str) -> bool:
        """Validate the URI is a well-formed ``cache://`` URI."""
        scheme = validate_uri_scheme(uri)
        return scheme == "cache"

    def resolve(self, uri: str) -> Path:
        """Resolve a cache URI to a local cached copy."""
        # TODO(TASK-008): Cache module integration
        raise AssetResolutionError(
            "Cache resolution not yet implemented",
            uri=uri,
            reason="cache module required",
        )


# ── Module-level helpers ──────────────────────────────────────────────────


def _extract_url_extension(url: str) -> str:
    """Extract the lowercase file extension from a URL path.

    Returns an empty string if the URL has no discernible extension
    (e.g. a pathless URL or one ending in a slash).

    Args:
        url: A full HTTPS URL (e.g. ``https://cdn.example.com/video.mp4?auth=1``).

    Returns:
        The extension including the dot (e.g. ``.mp4``), or ``""``.

    """
    parsed = urlparse(url)
    path = parsed.path
    if not path or "." not in path:
        return ""
    _, _, ext = path.rpartition(".")
    if not ext or "/" in ext:
        return ""
    # Strip any query / fragment remnants
    clean = ext.split("?")[0].split("#")[0].lower()
    return f".{clean}" if clean else ""


def _try_unlink(path_str: str) -> None:
    """Remove *path_str* if it exists, swallowing ``OSError``."""
    with contextlib.suppress(OSError):
        os.unlink(path_str)


# ── Resolver Registry ─────────────────────────────────────────────────────


class ResolverRegistry:
    """Scheme-based dispatch table for URI resolvers.

    Each URI scheme maps to exactly one resolver.  Plugins can register
    additional resolvers for custom schemes via ``register()``.
    """

    def __init__(self) -> None:  # noqa: D107
        self._resolvers: dict[str, ResolverProtocol] = {}

    def register(self, scheme: str, resolver: ResolverProtocol) -> None:
        """Register a resolver for a URI scheme.

        Args:
            scheme: URI scheme without ``://`` (e.g. ``"local"``).
            resolver: Object implementing ``ResolverProtocol``.

        Raises:
            AssetURIError: If a resolver is already registered for this scheme.

        """
        if scheme in self._resolvers:
            raise AssetURIError(
                f"A resolver is already registered for scheme '{scheme}'",
                scheme=scheme,
            )
        self._resolvers[scheme] = resolver
        logger.debug("Registered resolver for scheme '%s'", scheme)

    def get(self, scheme: str) -> ResolverProtocol | None:
        """Get the resolver for a URI scheme.

        Args:
            scheme: URI scheme without ``://``.

        Returns:
            The registered resolver, or ``None`` if no resolver is
            registered for this scheme.

        """
        return self._resolvers.get(scheme)

    def has(self, scheme: str) -> bool:
        """Check if a resolver is registered for a scheme."""
        return scheme in self._resolvers

    @property
    def schemes(self) -> list[str]:
        """Return all registered scheme names."""
        return sorted(self._resolvers.keys())


def create_default_registry(context: ProjectContext) -> ResolverRegistry:
    """Create a ``ResolverRegistry`` with all built-in resolvers.

    Args:
        context: Active project context (needed by ``LocalResolver``).

    Returns:
        A fully populated ``ResolverRegistry``.

    """
    registry = ResolverRegistry()

    registry.register("local", LocalResolver(context))
    registry.register("remote", RemoteResolver(context))
    registry.register("provider", ProviderResolver())
    registry.register("package", PackageResolver())
    registry.register("generated", GeneratedResolver())
    registry.register("plugin", PluginResolver())
    registry.register("cache", CacheResolver())

    return registry
