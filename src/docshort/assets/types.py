"""Asset type definitions, status enums, MIME mappings, and resolver protocol.

Defines the complete type system for the Asset Management subsystem
including ``AssetType`` enum, ``AssetStatus`` lifecycle states,
extension-to-MIME mappings, and the ``ResolverProtocol`` for pluggable
URI resolvers.
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Protocol, runtime_checkable

# ── AssetType Enum ────────────────────────────────────────────────────────


class AssetType(str, Enum):  # noqa: UP042
    """Classification of project assets by media type.

    Uses ``str + Enum`` for YAML-safe serialization, matching the
    ``WorkflowState`` pattern in the Project Manager.
    """

    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    NARRATION = "narration"
    MUSIC = "music"
    SUBTITLE = "subtitle"
    THUMBNAIL = "thumbnail"
    EFFECT = "effect"
    FONT = "font"
    TEMPLATE = "template"
    GENERATED = "generated"
    OTHER = "other"


# ── AssetStatus Enum ──────────────────────────────────────────────────────


class AssetStatus(str, Enum):  # noqa: UP042
    """Lifecycle states for the asset state machine (§17.1).

    Follows the state machine defined in TASK-011A §17:
    REGISTERED -> DOWNLOADING -> PROCESSING -> READY -> IN_USE -> ARCHIVED -> DELETED
    """

    REGISTERED = "registered"
    DOWNLOADING = "downloading"
    PROCESSING = "processing"
    READY = "ready"
    IN_USE = "in_use"
    ARCHIVED = "archived"
    DELETED = "deleted"


# ── Valid State Transitions ───────────────────────────────────────────────

VALID_TRANSITIONS: dict[AssetStatus, set[AssetStatus]] = {
    AssetStatus.REGISTERED: {AssetStatus.DOWNLOADING, AssetStatus.READY},
    AssetStatus.DOWNLOADING: {AssetStatus.PROCESSING, AssetStatus.REGISTERED},
    AssetStatus.PROCESSING: {AssetStatus.READY, AssetStatus.REGISTERED},
    AssetStatus.READY: {AssetStatus.IN_USE, AssetStatus.ARCHIVED, AssetStatus.DELETED},
    AssetStatus.IN_USE: {AssetStatus.READY, AssetStatus.ARCHIVED},
    AssetStatus.ARCHIVED: {AssetStatus.READY, AssetStatus.DELETED},
    AssetStatus.DELETED: set(),  # Terminal state
}


# ── Owner Types ───────────────────────────────────────────────────────────


class OwnerType(str, Enum):  # noqa: UP042
    """Asset ownership categories for provenance tracking (§16.1)."""

    USER = "user"
    PROVIDER = "provider"
    GENERATOR = "generator"
    PLUGIN = "plugin"
    PACKAGE = "package"
    IMPORTER = "importer"


# ── MIME and Extension Mappings ───────────────────────────────────────────

# Extension -> AssetType mapping (lowercase, without dot)
EXTENSION_TO_TYPE: dict[str, AssetType] = {
    # Images
    "jpg": AssetType.IMAGE,
    "jpeg": AssetType.IMAGE,
    "png": AssetType.IMAGE,
    "webp": AssetType.IMAGE,
    # Video
    "mp4": AssetType.VIDEO,
    "mov": AssetType.VIDEO,
    "webm": AssetType.VIDEO,
    # Audio (generic)
    "wav": AssetType.AUDIO,
    "mp3": AssetType.AUDIO,
    "aac": AssetType.AUDIO,
    "flac": AssetType.AUDIO,
    "ogg": AssetType.AUDIO,
    # Subtitles
    "srt": AssetType.SUBTITLE,
    "ass": AssetType.SUBTITLE,
    "vtt": AssetType.SUBTITLE,
    # Fonts
    "ttf": AssetType.FONT,
    "otf": AssetType.FONT,
    "woff2": AssetType.FONT,
    # Effects / templates
    "json": AssetType.EFFECT,
    "yaml": AssetType.TEMPLATE,
}

# AssetType -> allowed MIME types
TYPE_TO_MIME: dict[AssetType, frozenset[str]] = {
    AssetType.IMAGE: frozenset({"image/jpeg", "image/png", "image/webp"}),
    AssetType.VIDEO: frozenset({"video/mp4", "video/quicktime", "video/webm"}),
    AssetType.AUDIO: frozenset(
        {
            "audio/wav",
            "audio/mpeg",
            "audio/aac",
            "audio/flac",
            "audio/ogg",
        }
    ),
    AssetType.NARRATION: frozenset({"audio/wav", "audio/mpeg"}),
    AssetType.MUSIC: frozenset({"audio/wav", "audio/mpeg", "audio/flac"}),
    AssetType.SUBTITLE: frozenset(
        {
            "application/x-subrip",
            "text/vtt",
            "text/x-ssa",
        }
    ),
    AssetType.THUMBNAIL: frozenset({"image/jpeg", "image/png"}),
    AssetType.EFFECT: frozenset({"application/json"}),
    AssetType.FONT: frozenset({"font/ttf", "font/otf", "font/woff2"}),
    AssetType.TEMPLATE: frozenset({"application/x-yaml", "application/json"}),
    AssetType.GENERATED: frozenset(),  # Any MIME accepted
    AssetType.OTHER: frozenset(),  # Any MIME accepted
}

# MIME -> AssetType mapping (reverse lookup, most specific first)
MIME_TO_TYPE: dict[str, AssetType] = {}
for _at, _mimes in TYPE_TO_MIME.items():
    for _mime in _mimes:
        if _mime not in MIME_TO_TYPE:
            MIME_TO_TYPE[_mime] = _at


# ── URI Scheme Constants ──────────────────────────────────────────────────

# Public schemes (exposed in AITL documents)
PUBLIC_URI_SCHEMES: frozenset[str] = frozenset(
    {
        "local://",
        "remote://",
        "provider://",
        "package://",
        "generated://",
        "plugin://",
    }
)

# Internal-only scheme (never exposed in AITL)
INTERNAL_URI_SCHEMES: frozenset[str] = frozenset({"cache://"})

# All known schemes (public + internal)
ALL_URI_SCHEMES: frozenset[str] = PUBLIC_URI_SCHEMES | INTERNAL_URI_SCHEMES

# All source_uri schemes allowed in AssetEntry provenance (no cache://)
ALLOWED_SOURCE_URI_SCHEMES: frozenset[str] = PUBLIC_URI_SCHEMES | frozenset(
    {
        "pexels://",
        "unsplash://",
    }
)

# ── Security Constants ────────────────────────────────────────────────────

# Executable file extensions that must be blocked
BLOCKED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".exe",
        ".bat",
        ".sh",
        ".com",
        ".cmd",
        ".ps1",
        ".jar",
    }
)

# Maximum file name length (bytes)
MAX_FILENAME_LENGTH: int = 255


# ── Directory Mapping ─────────────────────────────────────────────────────

# AssetType -> default subdirectory under assets/
ASSET_TYPE_DIRS: dict[AssetType, str] = {
    AssetType.IMAGE: "assets/images",
    AssetType.VIDEO: "assets/videos",
    AssetType.AUDIO: "assets/audio",
    AssetType.NARRATION: "assets/narration",
    AssetType.MUSIC: "assets/music",
    AssetType.SUBTITLE: "assets/subtitles",
    AssetType.THUMBNAIL: "assets/thumbnails",
    AssetType.EFFECT: "assets/effects",
    AssetType.FONT: "assets/fonts",
    AssetType.TEMPLATE: "assets/templates",
    AssetType.GENERATED: "assets/generated",
    AssetType.OTHER: "assets/other",
}


# ── ResolverProtocol ──────────────────────────────────────────────────────


@runtime_checkable
class ResolverProtocol(Protocol):
    """Protocol for pluggable URI resolvers.

    All built-in and plugin resolvers must implement this interface.
    Resolvers are deterministic: the same input URI must always produce
    the same resolved path (or raise the same error).
    """

    def validate(self, uri: str) -> bool:
        """Quick syntactic validation of a URI.

        Args:
            uri: The full URI string to validate.

        Returns:
            ``True`` if the URI is syntactically valid for this resolver.

        """
        ...

    def resolve(self, uri: str) -> Path:
        """Resolve a URI to a local file path.

        Args:
            uri: The full URI string to resolve.

        Returns:
            Absolute ``Path`` to the resolved file.

        Raises:
            AssetResolutionError: If the URI cannot be resolved.
            AssetSecurityError: If the resolved path violates security rules.

        """
        ...
