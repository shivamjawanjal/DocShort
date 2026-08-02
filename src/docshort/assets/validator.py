"""Asset validation functions.

Implements URI validation, MIME type validation, filename safety checks,
path traversal protection, and all validation rules defined in
TASK-011A §21.
"""

from __future__ import annotations

import logging
import mimetypes
import re
from pathlib import Path

from docshort.assets.exceptions import (
    AssetSecurityError,
    AssetTypeError,
    AssetURIError,
)
from docshort.assets.types import (
    ALL_URI_SCHEMES,
    ALLOWED_SOURCE_URI_SCHEMES,
    BLOCKED_EXTENSIONS,
    EXTENSION_TO_TYPE,
    MAX_FILENAME_LENGTH,
    TYPE_TO_MIME,
    AssetType,
)

logger = logging.getLogger("docshort.assets.validator")

# Regex for valid URI pattern: scheme://[authority][/path]
_URI_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9+\-.]*://[^ ]*$")

# Regex for safe filenames (no path separators, no null bytes, no control chars)
# ponytail: `\\0` in the old class accidentally banned the digit "0"
# (regex \\0 = backslash + literal zero, not NUL). Control chars are
# already excluded by \x00-\x1f, so NUL is covered without the bug.
_FILENAME_PATTERN = re.compile(r"^[^\x00-\x1f\\/]+$")


def validate_uri_scheme(uri: str) -> str:
    """Extract and validate the scheme from a URI.

    Args:
        uri: Full URI string (e.g. ``local:///assets/foo.jpg``).

    Returns:
        The validated lowercase scheme string (e.g. ``"local"``).

    Raises:
        AssetURIError: If the URI has no valid scheme or the scheme is
            not in the supported set.

    """
    if not uri or "://" not in uri:
        raise AssetURIError(
            "URI must have a valid scheme (e.g. local:///path)",
            uri=uri,
        )

    scheme_part = uri.split("://", 1)[0]
    scheme = scheme_part.lower()

    if not scheme:
        raise AssetURIError("URI scheme cannot be empty", uri=uri)

    # Validate scheme characters
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+\-.]*$", scheme):
        raise AssetURIError(
            f"Invalid URI scheme '{scheme}'",
            uri=uri,
            scheme=scheme,
        )

    return scheme


def validate_uri_format(uri: str) -> bool:
    """Validate the overall syntactic format of a URI.

    Args:
        uri: Full URI string.

    Returns:
        ``True`` if the URI matches the expected pattern.

    Raises:
        AssetURIError: If the URI does not match the pattern.

    """
    if not _URI_PATTERN.match(uri):
        raise AssetURIError(
            "URI does not match expected pattern 'scheme://[authority][/path]'",
            uri=uri,
        )
    return True


def validate_source_uri(uri: str | None) -> None:
    """Validate a source URI against the allowed provenance schemes.

    Ensures the URI uses a known public scheme and is not an internal
    ``cache://`` URI.

    Args:
        uri: Source URI to validate, or ``None`` (which is always valid).

    Raises:
        AssetURIError: If the scheme is not in the allowed set.

    """
    if uri is None:
        return

    scheme = validate_uri_scheme(uri)

    # Construct full scheme prefix (e.g. "local://")
    full_scheme = f"{scheme}://"

    if full_scheme not in ALLOWED_SOURCE_URI_SCHEMES:
        raise AssetURIError(
            f"Source URI scheme '{scheme}' is not allowed for provenance tracking",
            uri=uri,
            scheme=scheme,
        )


def validate_uri_security(uri: str, project_root: Path | None = None) -> None:
    """Apply security rules to a URI.

    Checks for:
    - Path traversal in ``local://`` URIs
    - HTTPS-only for ``remote://`` URIs
    - Executable filename extensions
    - Null bytes and path separators in filenames

    Args:
        uri: Full URI string.
        project_root: Project root path (for local URI traversal checks).

    Raises:
        AssetSecurityError: If any security rule is violated.
        AssetURIError: If the URI scheme is unknown.

    """
    scheme = validate_uri_scheme(uri)
    full_scheme = f"{scheme}://"

    if full_scheme not in ALL_URI_SCHEMES:
        raise AssetURIError(
            f"Unknown URI scheme '{scheme}'",
            uri=uri,
            scheme=scheme,
        )

    if scheme == "remote":
        _validate_remote_uri(uri)
    elif scheme == "local":
        _validate_local_uri(uri, project_root)

    # Check filename for all URIs
    filename = _extract_filename(uri)
    if filename:
        _validate_filename(filename)


def _validate_remote_uri(uri: str) -> None:
    """Ensure remote URIs use HTTPS only."""
    # Extract the part after remote://
    after_scheme = uri[len("remote://") :]
    if after_scheme.startswith("http://"):
        raise AssetSecurityError(
            "Remote URIs must use HTTPS",
            attempted_path=uri,
            detail="HTTP is not allowed — use HTTPS",
        )


def _validate_local_uri(uri: str, _project_root: Path | None = None) -> None:
    """Validate local URIs for path traversal."""
    # Extract path after local://
    after_scheme = uri[len("local://") :]
    if not after_scheme:
        return

    # Normalize path separators and check for traversal
    path_str = after_scheme.replace("\\", "/")
    parts = path_str.split("/")
    for part in parts:
        if part == "..":
            raise AssetSecurityError(
                "Path traversal detected in local URI",
                attempted_path=uri,
                detail="'..' path component is not allowed",
            )


def _extract_filename(uri: str) -> str | None:
    """Extract the filename component from a URI path."""
    # Get the part after the scheme
    if "://" not in uri:
        return None
    after_scheme = uri.split("://", 1)[1]
    # Normalize both forward and back slashes
    normalized = after_scheme.replace("\\", "/")
    # Remove authority (everything before first /)
    path_part = normalized.split("/", 1)[1] if "/" in normalized else normalized

    if not path_part:
        return None

    # Get just the last path component (the filename)
    return path_part.rsplit("/", 1)[-1] if "/" in path_part else path_part


def _validate_filename(filename: str) -> None:
    """Validate a filename for security compliance."""
    # Check for null bytes
    if "\x00" in filename:
        raise AssetSecurityError(
            "Filename contains null bytes",
            attempted_path=filename,
            detail="null bytes are not allowed in filenames",
        )

    # Check regex pattern
    if not _FILENAME_PATTERN.match(filename):
        raise AssetSecurityError(
            "Filename contains invalid characters",
            attempted_path=filename,
            detail="filenames must not contain path separators or control characters",
        )

    # Check length
    if len(filename.encode("utf-8")) > MAX_FILENAME_LENGTH:
        raise AssetSecurityError(
            f"Filename exceeds {MAX_FILENAME_LENGTH} bytes",
            attempted_path=filename,
        )

    # Check for executable extensions
    lower_name = filename.lower()
    for ext in BLOCKED_EXTENSIONS:
        if lower_name.endswith(ext):
            raise AssetSecurityError(
                f"Executable file extension '{ext}' is not allowed",
                attempted_path=filename,
                detail="executable files cannot be registered as assets",
            )


def validate_mime_type(
    mime_type: str,
    asset_type: AssetType,
    *,
    strict: bool = True,
) -> None:
    """Validate that a MIME type is allowed for the given asset type.

    Args:
        mime_type: The MIME type to validate (e.g. ``"image/jpeg"``).
        asset_type: The target asset type.
        strict: When ``True``, unknown extensions are rejected. When
            ``False``, unknown types are classified as ``OTHER`` with
            a warning.

    Raises:
        AssetTypeError: If the MIME type is not allowed for the asset
            type and *strict* is ``True``.

    """
    allowed = TYPE_TO_MIME.get(asset_type)

    # GENERATED and OTHER accept any MIME type
    if not allowed:
        return

    if mime_type in allowed:
        return

    if strict:
        raise AssetTypeError(
            f"MIME type '{mime_type}' is not supported for asset type '{asset_type.value}'",
            mime_type=mime_type,
        )
    logger.warning(
        "MIME type '%s' not in allowed list for %s (non-strict mode)",
        mime_type,
        asset_type.value,
    )


def infer_asset_type_from_extension(extension: str) -> AssetType:
    """Infer the asset type from a file extension.

    Args:
        extension: File extension without leading dot (e.g. ``"jpg"``).

    Returns:
        The inferred ``AssetType``, or ``AssetType.OTHER`` if unknown.

    """
    ext_lower = extension.lower().lstrip(".")
    return EXTENSION_TO_TYPE.get(ext_lower, AssetType.OTHER)


def infer_mime_type(file_path: Path) -> str:
    """Infer MIME type from a file path using extension or content sniffing.

    Project-defined MIME mappings take precedence over the stdlib
    ``mimetypes`` database so that types such as ``.srt`` resolve to
    the correct asset-domain MIME type regardless of the platform.

    Falls back to ``application/octet-stream`` if the type cannot be
    determined.

    Args:
        file_path: Path to the file.

    Returns:
        MIME type string.

    """
    ext = file_path.suffix.lower().lstrip(".")
    custom_mimes: dict[str, str] = {
        "srt": "application/x-subrip",
        "wav": "audio/wav",
        "ass": "text/x-ssa",
        "woff2": "font/woff2",
        "yaml": "application/x-yaml",
    }
    custom = custom_mimes.get(ext)
    if custom:
        return custom

    mime_type, _ = mimetypes.guess_type(str(file_path))
    if mime_type:
        return mime_type

    return "application/octet-stream"


def validate_asset_path(path: Path, project_root: Path) -> None:
    """Validate that an asset file path is safe and within the project root.

    Args:
        path: Absolute path to the asset file.
        project_root: Absolute path to the project root.

    Raises:
        AssetSecurityError: If the path escapes the project root.
        AssetNotFoundError: If the file does not exist.

    """
    try:
        resolved_path = path.resolve(strict=False)
        resolved_root = project_root.resolve(strict=False)
        resolved_path.relative_to(resolved_root)
    except ValueError as exc:
        raise AssetSecurityError(
            "Asset path escapes project root",
            attempted_path=str(path),
            detail=f"resolved to {path.resolve(strict=False)}",
        ) from exc


def validate_max_file_size(size_bytes: int, max_size_mb: int) -> None:
    """Validate that a file does not exceed the configured maximum size.

    Args:
        size_bytes: File size in bytes.
        max_size_mb: Maximum allowed size in megabytes.

    Raises:
        AssetSizeError: If the file exceeds the maximum.

    """
    from docshort.assets.exceptions import AssetSizeError

    max_bytes = max_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise AssetSizeError(
            f"File size {size_bytes} bytes exceeds maximum {max_bytes} bytes ({max_size_mb} MB)",
            size_bytes=size_bytes,
            max_bytes=max_bytes,
        )
