"""Asset Management exception hierarchy.

All exceptions inherit from ``AssetError`` which itself inherits from
``ProjectError``, ensuring cross-module catchability with a single
``except ProjectError:`` clause.
"""

from __future__ import annotations

from typing import Any

from docshort.project.exceptions import ProjectError


class AssetError(ProjectError):
    """Base exception for all Asset Manager errors.

    Catchable by both ``except AssetError:`` and ``except ProjectError:``.
    """

    def __init__(self, message: str, *, field: str | None = None) -> None:  # noqa: D107
        super().__init__(message, field=field)


class AssetNotFoundError(AssetError):
    """Raised when an asset ID is not in the index or a file is not found."""

    def __init__(  # noqa: D107
        self,
        message: str = "Asset not found",
        *,
        asset_id: str | None = None,
        path: str | None = None,
    ) -> None:
        self.asset_id = asset_id
        self.path = path
        detail = message
        if asset_id:
            detail = f"{detail}: {asset_id}"
        if path:
            detail = f"{detail} ({path})"
        super().__init__(detail, field="asset_id")


class AssetDuplicateError(AssetError):
    """Raised when a content hash collision is detected during registration."""

    def __init__(  # noqa: D107
        self,
        message: str = "Duplicate asset detected",
        *,
        content_hash: str | None = None,
        existing_id: str | None = None,
    ) -> None:
        self.content_hash = content_hash
        self.existing_id = existing_id
        detail = message
        if existing_id:
            detail = f"{detail}: matches existing asset {existing_id}"
        super().__init__(detail, field="content_hash")


class AssetCorruptedError(AssetError):
    """Raised when SHA-256 checksum verification fails."""

    def __init__(  # noqa: D107
        self,
        message: str = "Asset checksum mismatch",
        *,
        expected: str | None = None,
        actual: str | None = None,
        asset_id: str | None = None,
    ) -> None:
        self.expected = expected
        self.actual = actual
        self.asset_id = asset_id
        detail = message
        if expected and actual:
            detail = f"{detail}: expected {expected[:16]}..., got {actual[:16]}..."
        super().__init__(detail, field="checksum")


class AssetTypeError(AssetError):
    """Raised when an unsupported MIME type or file extension is encountered."""

    def __init__(  # noqa: D107
        self,
        message: str = "Unsupported asset type",
        *,
        mime_type: str | None = None,
        extension: str | None = None,
    ) -> None:
        self.mime_type = mime_type
        self.extension = extension
        detail = message
        if mime_type:
            detail = f"{detail}: {mime_type}"
        if extension:
            detail = f"{detail} (ext: {extension})"
        super().__init__(detail, field="mime_type")


class AssetSizeError(AssetError):
    """Raised when a file exceeds the configured maximum size."""

    def __init__(  # noqa: D107
        self,
        message: str = "Asset exceeds maximum file size",
        *,
        size_bytes: int | None = None,
        max_bytes: int | None = None,
    ) -> None:
        self.size_bytes = size_bytes
        self.max_bytes = max_bytes
        detail = message
        if size_bytes is not None and max_bytes is not None:
            detail = (
                f"{detail}: {size_bytes} bytes exceeds maximum {max_bytes} bytes"
            )
        super().__init__(detail, field="size")


class AssetStateError(AssetError):
    """Raised when an invalid state transition is requested."""

    def __init__(  # noqa: D107
        self,
        message: str = "Invalid asset state transition",
        *,
        current_state: str | None = None,
        requested_state: str | None = None,
    ) -> None:
        self.current_state = current_state
        self.requested_state = requested_state
        detail = message
        if current_state and requested_state:
            detail = f"{detail}: {current_state} -> {requested_state}"
        super().__init__(detail, field="status")


class AssetURIError(AssetError):
    """Raised when a URI is invalid or uses an unsupported scheme."""

    def __init__(  # noqa: D107
        self,
        message: str = "Invalid or unsupported URI",
        *,
        uri: str | None = None,
        scheme: str | None = None,
    ) -> None:
        self.uri = uri
        self.scheme = scheme
        detail = message
        if uri:
            detail = f"{detail}: {uri}"
        if scheme:
            detail = f"{detail} (scheme: {scheme})"
        super().__init__(detail, field="uri")


class AssetResolutionError(AssetError):
    """Raised when a URI cannot be resolved to a local file path."""

    def __init__(  # noqa: D107
        self,
        message: str = "URI resolution failed",
        *,
        uri: str | None = None,
        reason: str | None = None,
    ) -> None:
        self.uri = uri
        self.reason = reason
        detail = message
        if uri:
            detail = f"{detail}: {uri}"
        if reason:
            detail = f"{detail} ({reason})"
        super().__init__(detail, field="resolution")


class AssetPermissionError(AssetError):
    """Raised when file read/write permission is denied."""

    def __init__(  # noqa: D107
        self,
        message: str = "Permission denied",
        *,
        path: str | None = None,
        operation: str | None = None,
    ) -> None:
        self.path = path
        self.operation = operation
        detail = message
        if path:
            detail = f"{detail}: {path}"
        if operation:
            detail = f"{detail} ({operation})"
        super().__init__(detail, field="permission")


class AssetSecurityError(AssetError):
    """Raised on path traversal, executable extension, or insecure URI."""

    def __init__(  # noqa: D107
        self,
        message: str = "Security violation",
        *,
        attempted_path: str | None = None,
        detail: str | None = None,
    ) -> None:
        self.attempted_path = attempted_path
        self.security_detail = detail
        msg = message
        if attempted_path:
            msg = f"{msg}: {attempted_path}"
        if detail:
            msg = f"{msg} ({detail})"
        super().__init__(msg, field="security")


class AssetValidationError(AssetError):
    """Raised on invalid metadata update or invalid field value."""

    def __init__(  # noqa: D107
        self,
        message: str = "Asset validation failed",
        *,
        field_name: str | None = None,
        value: Any = None,
        detail: str | None = None,
    ) -> None:
        self.field_name = field_name
        self.value = value
        self.validation_detail = detail
        msg = message
        if field_name:
            msg = f"{msg}: field '{field_name}'"
        if detail:
            msg = f"{msg} — {detail}"
        super().__init__(msg, field=field_name)
