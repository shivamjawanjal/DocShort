"""Data models for the Asset Search Service.

Defines the normalized search result model that all providers return,
the search query model for input parameters, and the ranking
configuration with configurable weights.

All models are frozen dataclasses for deterministic behavior.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from docshort.assets.types import AssetType

# ---------------------------------------------------------------------------
# SearchQuery
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SearchQuery:
    """Input parameters for an asset search.

    Attributes:
        query:            Search keywords.
        media_type:       Desired media type (``"all"``, ``"photos"``,
                          or ``"videos"``).
        orientation:      Preferred orientation (``"landscape"``,
                          ``"portrait"``, ``"square"``).
        max_results:      Maximum number of results to return per provider.
        target_duration:  Target duration in seconds (for videos).
        filters:          Additional provider-specific filters as key-value
                          pairs.

    """

    query: str = ""
    media_type: str = "all"
    orientation: str = "landscape"
    max_results: int = 15
    target_duration: float | None = None
    filters: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# AssetSearchResult
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AssetSearchResult:
    """Normalised search result from any asset provider.

    Every provider normalises its native response into this shape so the
    ranking engine and downstream consumers see a uniform interface.

    Attributes:
        id:              Provider-specific asset identifier.
        provider:        Provider name (e.g. ``"pexels"``).
        type:            Asset type (image / video).
        url:             Direct download URL.
        width:           Width in pixels.
        height:          Height in pixels.
        duration:        Duration in seconds (``None`` for images).
        alt:             Description or alt text.
        author:          Creator name.
        checksum:        Content hash (SHA-256 hex) if available.
        popularity:      Normalised popularity score (0.0 - 1.0).
        quality:         Quality tier string (``"high"``, ``"medium"``,
                         ``"low"``).
        license:         License identifier string.
        created_at:      ISO-8601 timestamp of asset creation.
        tags:            Searchable tags.
        metadata:        Extra provider-specific metadata.

    """

    id: str = field()
    provider: str = field()
    type: AssetType = field()
    url: str = field()
    width: int = 0
    height: int = 0
    duration: float | None = None
    alt: str = ""
    author: str = ""
    checksum: str = ""
    popularity: float = 0.0
    quality: str = "medium"
    license: str = ""
    created_at: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    # ── Derived properties ─────────────────────────────────────────────

    @property
    def aspect_ratio(self) -> float:
        """Return width / height ratio, or 1.0 if height is zero."""
        if self.height == 0:
            return 1.0
        return self.width / self.height

    @property
    def orientation_value(self) -> str:
        """Return ``"landscape"``, ``"portrait"``, or ``"square"``."""
        if self.width > self.height:
            return "landscape"
        if self.height > self.width:
            return "portrait"
        return "square"

    @property
    def resolution(self) -> int:
        """Return total pixel count (width x height)."""
        return self.width * self.height

    # ── Dedup key ──────────────────────────────────────────────────────

    def dedup_key(self) -> tuple[str, str, str]:
        """Return a deterministic dedup key ``(id, provider, url)``.

        This tuple is used for duplicate detection across providers.
        """
        return (self.id, self.provider, self.url)


# ---------------------------------------------------------------------------
# RankingConfig
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RankingConfig:
    """Configurable weights for the deterministic ranking engine.

    Each weight controls how much a scoring dimension contributes to the
    final rank.  All weights are clamped to ``[0.0, 1.0]``.

    Attributes:
        keyword_relevance: Weight for keyword / alt-text relevance.
        resolution:        Weight for total pixel count.
        aspect_ratio:      Weight for aspect-ratio match.
        orientation:       Weight for orientation match.
        duration:          Weight for duration match (videos only).
        popularity:        Weight for normalised popularity score.
        quality:           Weight for quality tier.
        freshness:         Weight for asset age (recency).
        license:           Weight for license preference.

    """

    keyword_relevance: float = 0.30
    resolution: float = 0.10
    aspect_ratio: float = 0.10
    orientation: float = 0.10
    duration: float = 0.10
    popularity: float = 0.10
    quality: float = 0.10
    freshness: float = 0.05
    license: float = 0.05

    def __post_init__(self) -> None:
        """Clamp all weights to [0.0, 1.0]."""
        for field_name in (
            "keyword_relevance",
            "resolution",
            "aspect_ratio",
            "orientation",
            "duration",
            "popularity",
            "quality",
            "freshness",
            "license",
        ):
            raw = getattr(self, field_name)
            clamped = max(0.0, min(1.0, raw))
            object.__setattr__(self, field_name, clamped)

    @property
    def total_weight(self) -> float:
        """Return the sum of all weights (should normally be 1.0)."""
        return (
            self.keyword_relevance
            + self.resolution
            + self.aspect_ratio
            + self.orientation
            + self.duration
            + self.popularity
            + self.quality
            + self.freshness
            + self.license
        )
