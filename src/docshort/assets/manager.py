"""Asset Manager — the authoritative service for the complete asset lifecycle.

Orchestrates registration, discovery, lookup, import, export, validation,
checksum verification, duplicate detection, provenance tracking, and URI
resolution for every media asset in a DocShort project.

The ``AssetManager`` is the single entry point for all asset operations.
It owns the ``assets/`` directory hierarchy, enforces the asset state
machine, validates URIs through a pluggable resolver chain, and maintains
the canonical ``asset_index.json`` registry.
"""

from __future__ import annotations

import logging
import os
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast

from docshort.assets.checksum import compute_sha256, verify_checksum
from docshort.assets.discovery import (
    discover_unregistered_files,
    prepare_asset_info,
)
from docshort.assets.exceptions import (
    AssetCorruptedError,
    AssetDuplicateError,
    AssetError,
    AssetNotFoundError,
    AssetPermissionError,
    AssetStateError,
    AssetURIError,
    AssetValidationError,
)
from docshort.assets.models import Asset
from docshort.assets.registry import AssetRegistry
from docshort.assets.resolver import create_default_registry
from docshort.assets.types import (
    ASSET_TYPE_DIRS,
    VALID_TRANSITIONS,
    AssetStatus,
    AssetType,
    OwnerType,
    ResolverProtocol,
)
from docshort.assets.validator import (
    infer_asset_type_from_extension,
    infer_mime_type,
    validate_max_file_size,
    validate_mime_type,
    validate_source_uri,
    validate_uri_scheme,
    validate_uri_security,
)
from docshort.config.models import AssetConfig
from docshort.project.context import ProjectContext

logger = logging.getLogger("docshort.assets.manager")


# ── Validation Report ─────────────────────────────────────────────────────


@dataclass
class AssetValidationReport:
    """Result of validating a single asset.

    Attributes:
        valid: ``True`` if the asset passed all validation checks.
        asset_id: The asset UUID being validated.
        file_exists: Whether the file exists on disk.
        checksum_valid: Whether the checksum matches.
        mime_valid: Whether the MIME type is supported.
        errors: List of error messages.
        warnings: List of warning messages.

    """

    valid: bool = True
    asset_id: str = ""
    file_exists: bool = True
    checksum_valid: bool = True
    mime_valid: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ── Asset Manager ─────────────────────────────────────────────────────────


class AssetManager:
    """The authoritative service for the complete asset lifecycle.

    Receives a ``ProjectContext`` and ``AssetConfig`` on construction.
    All asset index mutations go through ``ProjectContext`` and the
    ``AssetRegistry``.  The manager is registered as a close hook on
    the context.

    Attributes:
        context: The active project context.
        config: The asset configuration.
        registry: The canonical asset index (``asset_index.json``).
        resolvers: The URI resolver registry.

    """

    def __init__(  # noqa: D107
        self,
        context: ProjectContext,
        config: AssetConfig,
    ) -> None:
        self._context = context
        self._config = config
        self._registry = AssetRegistry(context.project_root)
        self._resolvers = create_default_registry(context)

        # Load existing asset index
        self._registry.load()

        # Sync in-memory assets with context metadata
        self._sync_context_metadata()

        # Register close hook
        context.register_close_hook("asset_manager", self._close_hook)

        logger.info(
            "AssetManager initialized: %d asset(s) loaded",
            self._registry.count,
        )

    # ── Properties ─────────────────────────────────────────────────────

    @property
    def context(self) -> ProjectContext:
        """The active project context."""
        return self._context

    @property
    def config(self) -> AssetConfig:
        """The asset configuration."""
        return self._config

    @property
    def registry(self) -> AssetRegistry:
        """The canonical asset registry."""
        return self._registry

    # ── Public API: Registration (FR-1) ────────────────────────────────

    def register_asset(
        self,
        uri: str,
        *,
        source_uri: str | None = None,
        owner: str | None = None,
        provider: str | None = None,
        generator: str | None = None,
        asset_id: str | None = None,
    ) -> Asset:
        """Register an existing file on disk into the project asset index.

        Resolves the URI to a local path, computes SHA-256, infers MIME
        type, generates UUID4, creates an ``AssetEntry`` in
        ``ProjectContext``, and persists the full ``Asset`` record to
        the registry.

        Args:
            uri: URI resolvable to a local file path.
            source_uri: Original source URI for provenance tracking.
            owner: Ownership type (auto-determined if ``None``).
            provider: Provider name (e.g. ``"pexels"``).
            generator: AI generator ID (e.g. ``"stable-diffusion-v2"``).
            asset_id: Optional explicit asset id.  Used when the asset
                must be referenceable by a known id (e.g. narration
                wavs whose deterministic ids are baked into the
                timeline before registration).  Defaults to UUID4.

        Returns:
            The newly registered ``Asset``.

        Raises:
            AssetNotFoundError: If the resolved file does not exist.
            AssetSecurityError: If the URI or path violates security rules.
            AssetDuplicateError: If a content hash collision is detected.
            AssetTypeError: If the MIME type is unsupported (strict mode).
            AssetPermissionError: If the file is not readable.

        """
        # Resolve URI to a local path
        resolved_path = self.resolve_asset(uri)
        abs_path = resolved_path.resolve(strict=False)

        # Validate file exists
        if not abs_path.exists():
            raise AssetNotFoundError(
                f"File not found at resolved path: {abs_path}",
                path=str(abs_path),
            )

        # Validate file is readable
        if not os.access(str(abs_path), os.R_OK):
            raise AssetPermissionError(
                f"File is not readable: {abs_path}",
                path=str(abs_path),
                operation="read",
            )

        # Compute checksum and gather info
        checksum = compute_sha256(abs_path)
        size = abs_path.stat().st_size
        mime_type = infer_mime_type(abs_path)
        extension = abs_path.suffix.lstrip(".")
        asset_type = infer_asset_type_from_extension(extension)

        # Validate file size
        validate_max_file_size(size, self._config.max_file_size_mb)

        # Validate MIME type
        validate_mime_type(
            mime_type,
            asset_type,
            strict=self._config.strict_mime_check,
        )

        # Check for duplicate content hash
        if self._config.dedup_mode != "reference" and self._registry.has_hash(checksum):
            existing = self._registry.get_by_hash(checksum)
            existing_id = existing.id if existing else None
            if self._config.dedup_mode == "reject":
                raise AssetDuplicateError(
                    content_hash=checksum,
                    existing_id=existing_id,
                )
            # "warn" mode — log warning but continue
            logger.warning(
                "Duplicate content hash detected: %s matches existing asset %s",
                checksum[:16],
                existing_id,
            )

        # Validate source_uri provenance scheme
        validate_source_uri(source_uri)

        # Generate asset ID and compute relative path
        if asset_id is None:
            asset_id = str(uuid.uuid4())
        relative = str(abs_path.relative_to(self._context.project_root)).replace("\\", "/")

        # Determine owner
        resolved_scheme = validate_uri_scheme(uri)
        determined_owner = owner or _resolve_owner_type(
            resolved_scheme,
            provider,
            generator,
            source_uri,
        )

        # Build URI for the asset record
        asset_uri = f"local://{relative}"

        # Create Asset record
        from docshort.project.models import _now_utc_iso

        asset = Asset(
            id=asset_id,
            type=asset_type,
            uri=asset_uri,
            checksum=checksum,
            mime_type=mime_type,
            size=size,
            created_at=_now_utc_iso(),
            source_uri=source_uri,
            owner=determined_owner,
            provider=provider,
            generator=generator,
            content_hash=checksum,
            status=AssetStatus.READY,
        )

        # Register in ProjectContext (lightweight index)
        self._context.register_asset(relative, source_uri=source_uri)

        # Register in canonical registry (full record)
        self._registry.add(asset)

        logger.info(
            "Registered asset: id=%s type=%s uri=%s size=%d",
            asset_id,
            asset_type.value,
            asset_uri,
            size,
        )

        return asset

    # ── Public API: Removal (FR-6) ─────────────────────────────────────

    def remove_asset(
        self,
        asset_id: str,
        *,
        delete_file: bool = False,
    ) -> None:
        """Unregister an asset from the project index.

        Removes the asset from both the ``AssetRegistry`` and the
        ``ProjectContext`` metadata.  Optionally deletes the file from
        disk.

        Args:
            asset_id: Asset UUID.
            delete_file: If ``True``, delete the file from disk.

        Raises:
            AssetNotFoundError: If the asset ID is not in the index.
            AssetStateError: If the asset is ``IN_USE``.
            AssetPermissionError: If the file cannot be deleted.

        """
        asset = self._registry.get(asset_id)
        if asset is None:
            raise AssetNotFoundError(
                f"Asset '{asset_id}' not found",
                asset_id=asset_id,
            )

        # FR-6a: Reject deletion of IN_USE assets
        if asset.status == AssetStatus.IN_USE:
            raise AssetStateError(
                f"Cannot delete asset in use: {asset_id}",
                current_state=asset.status.value,
                requested_state="deleted",
            )

        # Extract relative path from URI
        relative = _uri_to_relative(asset.uri)

        # Delete file from disk if requested
        if delete_file:
            abs_path = self._context.project_root / relative
            if abs_path.exists():
                try:
                    abs_path.unlink()
                except OSError as exc:
                    raise AssetPermissionError(
                        f"Cannot delete file: {abs_path}",
                        path=str(abs_path),
                        operation="delete",
                    ) from exc
                logger.info("Deleted file: %s", abs_path)

        # Remove from context metadata
        self._context._metadata.assets.pop(relative, None)
        self._context.mark_dirty()

        # Remove from registry
        self._registry.remove(asset_id)

        logger.info(
            "Removed asset: id=%s delete_file=%s",
            asset_id,
            delete_file,
        )

    # ── Public API: Resolution (FR-9) ──────────────────────────────────

    def resolve_asset(self, uri: str) -> Path:
        """Resolve a URI to a local file path through the resolver chain.

        Applies security validation before dispatching to the
        scheme-specific resolver.

        Args:
            uri: Any supported URI scheme.

        Returns:
            Resolved absolute local file path.

        Raises:
            AssetURIError: If the URI scheme is unknown.
            AssetResolutionError: If resolution fails.
            AssetSecurityError: If the URI violates security rules.

        """
        # Validate URI format
        scheme = validate_uri_scheme(uri)

        # Apply security rules
        validate_uri_security(uri, self._context.project_root)

        # Dispatch to scheme-specific resolver
        resolver = self._resolvers.get(scheme)
        if not resolver:
            raise AssetURIError(
                f"No resolver registered for scheme '{scheme}'",
                uri=uri,
                scheme=scheme,
            )

        return resolver.resolve(uri)

    # ── Public API: Lookup (FR-3) ──────────────────────────────────────

    def find_asset(
        self,
        key: str,
        by: Literal["id", "path", "hash"] = "id",
    ) -> Asset | None:
        """Look up an asset by ID, relative path, or content hash.

        Args:
            key: Search key.
            by: Search dimension.

        Returns:
            The matching ``Asset`` or ``None``.

        """
        return self._registry.find(key, by=by)

    # ── Public API: Metadata Updates (FR-7) ────────────────────────────

    def update_metadata(
        self,
        asset_id: str,
        updates: dict[str, Any],
    ) -> Asset:
        """Update mutable fields of an asset record.

        Immutable fields (``id``, ``type``, ``uri``, ``checksum``,
        ``mime_type``, ``size``, ``created_at``, ``source_uri``,
        ``owner``, ``provider``, ``generator``, ``content_hash``) are
        rejected.

        Args:
            asset_id: Asset UUID.
            updates: Fields to update (must be subset of mutable fields).

        Returns:
            Updated ``Asset`` record.

        Raises:
            AssetNotFoundError: If the asset ID is not in the index.
            AssetValidationError: If an immutable field is attempted or
                an invalid value is provided.

        """
        asset = self._registry.get(asset_id)
        if asset is None:
            raise AssetNotFoundError(
                f"Asset '{asset_id}' not found",
                asset_id=asset_id,
            )

        # Validate no immutable fields are being modified
        for key in updates:
            if key in Asset.IMMUTABLE_FIELDS:
                raise AssetValidationError(
                    f"Cannot update immutable field '{key}'",
                    field_name=key,
                    value=updates[key],
                    detail="this field is immutable after registration",
                )
            if key not in Asset.MUTABLE_FIELDS:
                raise AssetValidationError(
                    f"Unknown field '{key}'",
                    field_name=key,
                    value=updates[key],
                )

        # Apply updates to mutable fields
        if "status" in updates:
            new_status = AssetStatus(updates["status"])
            _validate_state_transition(asset.status, new_status)
            asset.status = new_status

        if "tags" in updates:
            asset.tags = list(updates["tags"])

        if "metadata" in updates:
            asset.metadata.update(updates["metadata"])

        if "references" in updates:
            asset.references = list(updates["references"])

        # Increment version
        asset.version += 1

        # Persist
        self._registry.update(asset)
        self._context.mark_dirty()

        logger.debug(
            "Updated asset metadata: id=%s version=%d",
            asset_id,
            asset.version,
        )

        return asset

    # ── Public API: Validation (FR-8, FR-10) ──────────────────────────

    def validate_asset(self, asset_id: str) -> AssetValidationReport:
        """Validate a single asset's file existence and checksum.

        Args:
            asset_id: Asset UUID.

        Returns:
            ``AssetValidationReport`` with validation findings.

        Raises:
            AssetNotFoundError: If the asset ID is not in the index.

        """
        asset = self._registry.get(asset_id)
        if asset is None:
            raise AssetNotFoundError(
                f"Asset '{asset_id}' not found",
                asset_id=asset_id,
            )

        report = AssetValidationReport(valid=True, asset_id=asset_id)
        relative = _uri_to_relative(asset.uri)
        abs_path = self._context.project_root / relative

        # Check file existence
        if not abs_path.exists():
            report.file_exists = False
            report.valid = False
            report.errors.append(f"File not found: {relative}")
            return report

        # Verify checksum
        actual = compute_sha256(abs_path)
        if actual != asset.checksum:
            report.checksum_valid = False
            report.valid = False
            report.errors.append(
                f"Checksum mismatch: expected {asset.checksum[:16]}..., got {actual[:16]}..."
            )

        return report

    # ── Public API: Listing (FR-14) ────────────────────────────────────

    def list_assets(
        self,
        asset_type: AssetType | None = None,
        status: AssetStatus | None = None,
    ) -> list[Asset]:
        """List all registered assets, optionally filtered.

        Args:
            asset_type: Optional type filter.
            status: Optional status filter.

        Returns:
            List of matching ``Asset`` records.

        """
        assets = self._registry.list_all()

        if asset_type is not None:
            assets = [a for a in assets if a.type == asset_type]
        if status is not None:
            assets = [a for a in assets if a.status == status]

        return assets

    # ── Public API: Import (FR-4) ──────────────────────────────────────

    def import_asset(
        self,
        source_uri: str,
        target_dir: str | None = None,
    ) -> Asset:
        """Import an external file into the project's asset directory.

        Copies the resolved file from *source_uri* into the project's
        ``assets/`` directory (optionally into a subdirectory specified
        by *target_dir*), registers it, and returns the new ``Asset``.

        Args:
            source_uri: URI of the source file.
            target_dir: Optional subdirectory within ``assets/``
                (e.g. ``"stock/"``, ``"imported/"``).

        Returns:
            The newly imported and registered ``Asset``.

        Raises:
            AssetNotFoundError: If the source file does not exist.
            AssetSecurityError: If the source is inside the project root.
            AssetURIError: If the source scheme is unsupported.
            AssetDuplicateError: If a duplicate is detected.
            AssetSizeError: If the file exceeds the maximum size.

        """
        # Resolve source URI to a local path
        source_path = self.resolve_asset(source_uri)
        source_abs = source_path.resolve(strict=False)

        if not source_abs.exists():
            raise AssetNotFoundError(
                f"Source file not found: {source_uri}",
                path=str(source_abs),
            )

        # Validate source is outside the project (no self-import loops)
        project_root = self._context.project_root.resolve(strict=False)
        try:
            source_abs.relative_to(project_root)
            # Source is inside the project — this could be a re-import
            # Allow it but log a warning
            logger.warning(
                "Importing asset from within the project: %s",
                source_uri,
            )
        except ValueError:
            pass  # Source is outside project — normal import

        # Determine target directory
        file_info = prepare_asset_info(source_abs, source_abs.parent.parent)
        asset_type = cast(AssetType, file_info["asset_type"])

        if target_dir:
            # target_dir overrides the type-specific directory
            rel_target = f"assets/{target_dir}"
        else:
            rel_target = ASSET_TYPE_DIRS.get(asset_type, "assets/other")

        # Ensure target directory exists
        target_abs = self._context.project_root / rel_target
        target_abs.mkdir(parents=True, exist_ok=True)

        # Compute destination path
        dest_filename = source_abs.name
        dest_path = target_abs / dest_filename

        # Handle name collisions
        if dest_path.exists():
            stem = dest_filename.rsplit(".", 1)[0]
            suffix = dest_filename.rsplit(".", 1)[1] if "." in dest_filename else ""
            counter = 1
            while dest_path.exists():
                dest_path = target_abs / f"{stem}_{counter}.{suffix}"
                counter += 1

        # Copy the file
        try:
            shutil.copy2(str(source_abs), str(dest_path))
        except OSError as exc:
            raise AssetPermissionError(
                f"Cannot copy file to project: {dest_path}",
                path=str(dest_path),
                operation="copy",
            ) from exc

        # Compute relative path for registration
        relative_dest = str(dest_path.relative_to(project_root)).replace("\\", "/")

        # Register the imported file
        return self.register_asset(
            f"local://{relative_dest}",
            source_uri=source_uri,
            owner=OwnerType.IMPORTER.value,
        )

    # ── Public API: Export (FR-5) ──────────────────────────────────────

    def export_asset(
        self,
        asset_id: str,
        destination: str,
    ) -> Path:
        """Copy a project asset to an external destination.

        Args:
            asset_id: Asset UUID.
            destination: Absolute output path.

        Returns:
            Destination ``Path``.

        Raises:
            AssetNotFoundError: If the asset ID is not in the index.
            AssetPermissionError: If the destination is not writable.

        """
        asset = self._registry.get(asset_id)
        if asset is None:
            raise AssetNotFoundError(
                f"Asset '{asset_id}' not found",
                asset_id=asset_id,
            )

        relative = _uri_to_relative(asset.uri)
        source_path = self._context.project_root / relative

        if not source_path.exists():
            raise AssetNotFoundError(
                f"Asset file not found: {relative}",
                asset_id=asset_id,
                path=str(source_path),
            )

        dest = Path(destination).resolve(strict=False)

        # Ensure destination parent exists
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise AssetPermissionError(
                f"Cannot create destination directory: {dest.parent}",
                path=str(dest.parent),
                operation="create_directory",
            ) from exc

        # Copy the file
        try:
            shutil.copy2(str(source_path), str(dest))
        except OSError as exc:
            raise AssetPermissionError(
                f"Cannot export asset to: {dest}",
                path=str(dest),
                operation="copy",
            ) from exc

        logger.info("Exported asset '%s' to '%s'", asset_id, dest)

        # Optionally re-verify checksum
        if dest.exists() and not verify_checksum(dest, asset.checksum):
            logger.warning(
                "Exported file checksum mismatch at '%s'",
                dest,
            )

        return dest

    # ── Public API: Checksum Verification (FR-10) ─────────────────────

    def verify_asset_checksum(self, asset_id: str) -> bool:
        """Verify that the on-disk file matches the registered SHA-256.

        Args:
            asset_id: Asset UUID.

        Returns:
            ``True`` if the checksum matches.

        Raises:
            AssetNotFoundError: If the asset ID is not in the index
                or the file is missing.

        """
        asset = self._registry.get(asset_id)
        if asset is None:
            raise AssetNotFoundError(
                f"Asset '{asset_id}' not found",
                asset_id=asset_id,
            )

        relative = _uri_to_relative(asset.uri)
        abs_path = self._context.project_root / relative

        if not abs_path.exists():
            raise AssetNotFoundError(
                f"Asset file missing: {relative}",
                asset_id=asset_id,
                path=str(abs_path),
            )

        result = verify_checksum(abs_path, asset.checksum)
        if not result:
            raise AssetCorruptedError(
                f"Checksum verification failed for asset '{asset_id}'",
                expected=asset.checksum,
                actual=compute_sha256(abs_path),
                asset_id=asset_id,
            )

        return True

    # ── Public API: Directory Management (FR-18) ───────────────────────

    def ensure_directories(self, asset_type: AssetType) -> Path:
        """Ensure the subdirectory for the given asset type exists.

        Creates the directory (including parents) lazily on first call.

        Args:
            asset_type: The asset type whose subdirectory should exist.

        Returns:
            Resolved absolute path to the type-specific subdirectory.

        Raises:
            AssetPermissionError: If the directory cannot be created.

        """
        rel_dir = ASSET_TYPE_DIRS.get(asset_type, f"assets/{asset_type.value}")
        abs_dir = self._context.project_root / rel_dir

        try:
            abs_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise AssetPermissionError(
                f"Cannot create directory: {abs_dir}",
                path=str(abs_dir),
                operation="create_directory",
            ) from exc

        return abs_dir

    # ── Public API: Discovery (FR-2) ───────────────────────────────────

    def discover_assets(
        self,
        *,
        auto_register: bool = False,
    ) -> list[Asset]:
        """Scan the ``assets/`` directory for unregistered files.

        Args:
            auto_register: If ``True``, automatically register
                discovered files.

        Returns:
            List of newly discovered/registered ``Asset`` records.

        """
        registered_paths = {_uri_to_relative(a.uri) for a in self._registry.list_all()}

        unregistered = discover_unregistered_files(
            self._context.project_root,
            registered_paths,
        )

        discovered: list[Asset] = []

        for file_path in unregistered:
            if auto_register:
                try:
                    relative = str(file_path.relative_to(self._context.project_root)).replace(
                        "\\", "/"
                    )
                    asset = self.register_asset(f"local://{relative}")
                    discovered.append(asset)
                except AssetError as exc:
                    logger.warning(
                        "Auto-register failed for '%s': %s",
                        file_path,
                        exc,
                    )
            else:
                # Just report what's unregistered without registering
                info = prepare_asset_info(file_path, self._context.project_root)
                asset_id = str(uuid.uuid4())

                from docshort.project.models import _now_utc_iso

                asset = Asset(
                    id=asset_id,
                    type=info["asset_type"],  # type: ignore[arg-type]
                    uri=f"local://{info['relative_path']}",
                    checksum=info["checksum"],  # type: ignore[arg-type]
                    mime_type=info["mime_type"],  # type: ignore[arg-type]
                    size=info["size"],  # type: ignore[arg-type]
                    created_at=_now_utc_iso(),
                    source_uri=None,
                    owner=OwnerType.USER.value,
                    provider=None,
                    generator=None,
                    content_hash=info["checksum"],  # type: ignore[arg-type]
                    status=AssetStatus.REGISTERED,
                )
                discovered.append(asset)

        logger.info(
            "Discovered %d unregistered asset(s) (auto_register=%s)",
            len(discovered),
            auto_register,
        )

        return discovered

    # ── Public API: Plugin Registration (§25.9) ────────────────────────

    def register_resolver(self, scheme: str, resolver: ResolverProtocol) -> None:
        """Register a custom URI resolver for a scheme.

        Plugins can register resolvers for custom schemes (e.g.
        ``s3://``, ``gcs://``) via this method.

        Args:
            scheme: URI scheme name (without ``://``).
            resolver: Object implementing ``ResolverProtocol``.

        Raises:
            AssetURIError: If a resolver is already registered for
                this scheme.

        """
        self._resolvers.register(scheme, resolver)

    # ── Public API: Config Reload (§25.6) ──────────────────────────────

    def reload_config(self, config: AssetConfig) -> None:
        """Update the asset configuration at runtime.

        Called when ``ConfigManager.reload()`` provides new settings.

        Args:
            config: New ``AssetConfig`` instance.

        """
        self._config = config
        logger.info("Asset configuration reloaded")

    # ── Internal: Close Hook ───────────────────────────────────────────

    def _close_hook(self, _context: ProjectContext) -> None:
        """Clean up resources when the project context is closed."""
        logger.debug("AssetManager closing")

    # ── Internal: Context Sync ─────────────────────────────────────────

    def _sync_context_metadata(self) -> None:
        """Sync in-memory registry with ProjectContext metadata.

        Ensures that any assets in ``ProjectContext.metadata.assets``
        that are not in the registry are accounted for. This handles
        the case where ``asset_index.json`` is missing but
        ``project.yaml`` has the lightweight index.
        """
        context_assets = self._context._metadata.assets

        for relative_path, entry in context_assets.items():
            asset_uri = f"local://{relative_path}"
            existing = self._registry.get_by_path(asset_uri)
            if existing is None:
                # Asset exists in context but not in registry — create a
                # minimal record (degraded mode — §14.3)
                from docshort.project.models import _now_utc_iso

                extension = Path(relative_path).suffix.lstrip(".")
                asset_type = infer_asset_type_from_extension(extension)

                asset = Asset(
                    id=str(uuid.uuid4()),
                    type=asset_type,
                    uri=asset_uri,
                    checksum=entry.sha256,
                    mime_type=infer_mime_type(
                        self._context.project_root / relative_path,
                    ),
                    size=entry.size_bytes,
                    created_at=entry.imported_at or _now_utc_iso(),
                    source_uri=entry.source_uri,
                    owner=OwnerType.USER.value,
                    provider=None,
                    generator=None,
                    content_hash=entry.sha256,
                    status=AssetStatus.READY,
                )
                self._registry.add(asset)
                logger.debug(
                    "Recovered asset from project.yaml: %s",
                    relative_path,
                )


# ── Internal Helpers ──────────────────────────────────────────────────────


def _resolve_owner_type(
    scheme: str,
    provider: str | None,
    generator: str | None,
    source_uri: str | None,
) -> str:
    """Determine the owner type from the URI scheme and context.

    Implements the ownership resolution rules from §16.3.
    """
    if scheme == "local" and source_uri is None:
        return OwnerType.USER.value
    if scheme == "provider" and provider:
        return OwnerType.PROVIDER.value
    if scheme == "generated" and generator:
        return OwnerType.GENERATOR.value
    if scheme == "plugin":
        return OwnerType.PLUGIN.value
    if scheme == "package":
        return OwnerType.PACKAGE.value
    if source_uri is not None:
        return OwnerType.IMPORTER.value
    return OwnerType.USER.value


def _uri_to_relative(uri: str) -> str:
    """Extract the relative file path from a ``local://`` URI.

    Args:
        uri: Full URI (e.g. ``"local://assets/images/foo.jpg"``).

    Returns:
        Relative path (e.g. ``"assets/images/foo.jpg"``).

    """
    if uri.startswith("local://"):
        return uri[len("local://") :].lstrip("/")
    return uri


def _validate_state_transition(
    current: AssetStatus,
    requested: AssetStatus,
) -> None:
    """Validate an asset state transition.

    Raises:
        AssetStateError: If the transition is not allowed.

    """
    allowed = VALID_TRANSITIONS.get(current, set())
    if requested not in allowed:
        raise AssetStateError(
            f"Invalid state transition: {current.value} -> {requested.value}",
            current_state=current.value,
            requested_state=requested.value,
        )
