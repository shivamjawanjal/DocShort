"""Asset Management subsystem for DocShort AI.

Provides the ``AssetManager`` class for the complete lifecycle of every
media asset used by the platform: registration, discovery, lookup,
import, export, validation, checksum verification, duplicate detection,
provenance tracking, URI resolution, and multi-provider search.

The architecture is local-first, follows SOLID principles, and maintains
strict separation of concerns: the Asset Manager manages assets; it does
not generate, render, or edit them.
"""

from docshort.assets.checksum import compute_content_hash, compute_sha256, verify_checksum
from docshort.assets.discovery import classify_file, discover_unregistered_files, prepare_asset_info
from docshort.assets.exceptions import (
    AssetCorruptedError,
    AssetDuplicateError,
    AssetError,
    AssetNotFoundError,
    AssetPermissionError,
    AssetResolutionError,
    AssetSecurityError,
    AssetSizeError,
    AssetStateError,
    AssetTypeError,
    AssetURIError,
    AssetValidationError,
)
from docshort.assets.manager import AssetManager, AssetValidationReport
from docshort.assets.models import Asset
from docshort.assets.registry import AssetRegistry
from docshort.assets.resolver import (
    LocalResolver,
    RemoteResolver,
    ResolverRegistry,
    create_default_registry,
)
from docshort.assets.search import (
    AssetProviderProtocol,
    AssetSearchError,
    AssetSearchResult,
    AssetSearchService,
    RankingConfig,
    RankingEngine,
    SearchQuery,
)
from docshort.assets.types import (
    ALL_URI_SCHEMES,
    ALLOWED_SOURCE_URI_SCHEMES,
    ASSET_TYPE_DIRS,
    BLOCKED_EXTENSIONS,
    EXTENSION_TO_TYPE,
    MIME_TO_TYPE,
    PUBLIC_URI_SCHEMES,
    TYPE_TO_MIME,
    VALID_TRANSITIONS,
    AssetStatus,
    AssetType,
    OwnerType,
)
from docshort.assets.validator import (
    infer_asset_type_from_extension,
    infer_mime_type,
    validate_asset_path,
    validate_max_file_size,
    validate_mime_type,
    validate_source_uri,
    validate_uri_format,
    validate_uri_scheme,
    validate_uri_security,
)

__all__ = [
    "ALLOWED_SOURCE_URI_SCHEMES",
    "ALL_URI_SCHEMES",
    "ASSET_TYPE_DIRS",
    "BLOCKED_EXTENSIONS",
    "EXTENSION_TO_TYPE",
    "MIME_TO_TYPE",
    "PUBLIC_URI_SCHEMES",
    "TYPE_TO_MIME",
    "VALID_TRANSITIONS",
    "Asset",
    "AssetCorruptedError",
    "AssetDuplicateError",
    "AssetError",
    "AssetManager",
    "AssetNotFoundError",
    "AssetPermissionError",
    "AssetProviderProtocol",
    "AssetRegistry",
    "AssetResolutionError",
    "AssetSearchError",
    "AssetSearchResult",
    "AssetSearchService",
    "AssetSecurityError",
    "AssetSizeError",
    "AssetStateError",
    "AssetStatus",
    "AssetType",
    "AssetTypeError",
    "AssetURIError",
    "AssetValidationError",
    "AssetValidationReport",
    "LocalResolver",
    "OwnerType",
    "RankingConfig",
    "RankingEngine",
    "RemoteResolver",
    "ResolverRegistry",
    "SearchQuery",
    "classify_file",
    "compute_content_hash",
    "compute_sha256",
    "create_default_registry",
    "discover_unregistered_files",
    "infer_asset_type_from_extension",
    "infer_mime_type",
    "prepare_asset_info",
    "validate_asset_path",
    "validate_max_file_size",
    "validate_mime_type",
    "validate_source_uri",
    "validate_uri_format",
    "validate_uri_scheme",
    "validate_uri_security",
    "verify_checksum",
]
