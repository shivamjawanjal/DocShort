"""Runtime representation of a registered project asset.

The ``Asset`` dataclass is the in-memory record for every asset managed
by the Asset Manager.  It is distinct from the lightweight
``ProjectMetadata.AssetEntry`` persisted in ``project.yaml`` — the full
``Asset`` record (including mutable fields, tags, metadata, references,
and provenance) is stored in the canonical ``asset_index.json``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from docshort.assets.types import AssetStatus, AssetType


@dataclass
class Asset:
    """Runtime representation of a registered project asset.

    Immutable fields are set at registration and never modified.
    Mutable fields are updated via ``AssetManager.update_metadata()``.
    """

    # ── Immutable fields (set at registration) ─────────────────────────
    id: str
    type: AssetType
    uri: str
    checksum: str
    mime_type: str
    size: int
    created_at: str
    source_uri: str | None
    owner: str
    provider: str | None
    generator: str | None
    content_hash: str

    # ── Mutable fields ────────────────────────────────────────────────
    status: AssetStatus = AssetStatus.REGISTERED
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    references: list[str] = field(default_factory=list)
    version: int = 1

    # ── Serialization ─────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-safe dictionary.

        Returns:
            Dictionary suitable for ``json.dumps()``.

        """
        return {
            # Immutable
            "id": self.id,
            "type": self.type.value,
            "uri": self.uri,
            "checksum": self.checksum,
            "mime_type": self.mime_type,
            "size": self.size,
            "created_at": self.created_at,
            "source_uri": self.source_uri,
            "owner": self.owner,
            "provider": self.provider,
            "generator": self.generator,
            "content_hash": self.content_hash,
            # Mutable
            "status": self.status.value,
            "tags": list(self.tags),
            "metadata": dict(self.metadata),
            "references": list(self.references),
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Asset:
        """Deserialize from a dictionary (e.g. loaded from ``asset_index.json``).

        Args:
            data: Dictionary with all Asset fields.

        Returns:
            A fully populated ``Asset`` instance.

        Raises:
            KeyError: If required fields are missing.
            ValueError: If enum values are invalid.

        """
        return cls(
            # Immutable
            id=str(data["id"]),
            type=AssetType(data["type"]),
            uri=str(data["uri"]),
            checksum=str(data["checksum"]),
            mime_type=str(data["mime_type"]),
            size=int(data["size"]),
            created_at=str(data["created_at"]),
            source_uri=data.get("source_uri"),
            owner=str(data.get("owner", "user")),
            provider=data.get("provider"),
            generator=data.get("generator"),
            content_hash=str(data["content_hash"]),
            # Mutable
            status=AssetStatus(data.get("status", "registered")),
            tags=list(data.get("tags", [])),
            metadata=dict(data.get("metadata", {})),
            references=list(data.get("references", [])),
            version=int(data.get("version", 1)),
        )

    # ── Immutable field names (for validation) ────────────────────────

    IMMUTABLE_FIELDS: frozenset[str] = frozenset(
        {
            "id",
            "type",
            "uri",
            "checksum",
            "mime_type",
            "size",
            "created_at",
            "source_uri",
            "owner",
            "provider",
            "generator",
            "content_hash",
        }
    )

    MUTABLE_FIELDS: frozenset[str] = frozenset(
        {
            "status",
            "tags",
            "metadata",
            "references",
            "version",
        }
    )
