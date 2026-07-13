"""URI resolution chain with pluggable scheme-based resolvers.

Implements the scheme dispatch table defined in TASK-011A §18.  Each
URI scheme maps to exactly one resolver.  Built-in resolvers are
registered at ``AssetManager`` startup; plugins may register additional
resolvers for custom schemes.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from docshort.assets.exceptions import (
    AssetResolutionError,
    AssetSecurityError,
    AssetURIError,
)
from docshort.assets.types import ResolverProtocol
from docshort.assets.validator import validate_uri_scheme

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
        after_scheme = uri[len("local://"):]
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

    Currently validates the URI but actual download is deferred
    to the Cache module integration.  Only HTTPS URIs are accepted.
    """

    def validate(self, uri: str) -> bool:
        """Validate the URI is a well-formed ``remote://`` URI."""
        scheme = validate_uri_scheme(uri)
        return scheme == "remote"

    def resolve(self, uri: str) -> Path:
        """Resolve a remote URI.

        For MVP, this validates the URI and raises if the target is
        not locally cached. Full download support requires Cache module
        integration (FR-12).
        """
        after_scheme = uri[len("remote://"):]

        # Verify HTTPS
        if after_scheme.startswith("http://"):
            raise AssetSecurityError(
                "Remote URIs must use HTTPS",
                attempted_path=uri,
                detail="HTTP is not allowed",
            )

        # TODO(TASK-008): Integrate with Cache module for actual download
        raise AssetResolutionError(
            "Remote download not yet implemented — asset must be locally cached",
            uri=uri,
            reason="cache integration pending",
        )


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
    registry.register("remote", RemoteResolver())
    registry.register("provider", ProviderResolver())
    registry.register("package", PackageResolver())
    registry.register("generated", GeneratedResolver())
    registry.register("plugin", PluginResolver())
    registry.register("cache", CacheResolver())

    return registry
