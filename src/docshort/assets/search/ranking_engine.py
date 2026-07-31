"""Deterministic ranking engine for asset search results.

Scores each ``AssetSearchResult`` against the original ``SearchQuery``
using configurable weights.  No randomness — same input always produces
the same scores and ordering.

Scoring dimensions (each normalised to 0.0 - 1.0):

    * keyword_relevance - how well the alt text / tags match the query.
    * resolution        - normalised pixel count (higher = better, up to
                          a ceiling).
    * aspect_ratio      - how closely the asset ratio matches the
                          preferred ratio.
    * orientation       - exact orientation match.
    * duration          - for videos, how close to the target duration.
    * popularity        - normalised popularity score (passed through).
    * quality           - quality tier (high/medium/low).
    * freshness         - how recently the asset was created.
    * license           - license preference.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from docshort.assets.search.models import AssetSearchResult, RankingConfig, SearchQuery

# Ceiling values for normalisation
_MAX_RESOLUTION: int = 3_000_000  # ~2K pixels total
_MAX_POPULARITY: float = 100.0
_DEFAULT_ASPECT_RATIO: float = 16.0 / 9.0


class RankingEngine:
    """Deterministic ranking engine for asset search results.

    The engine is stateless and reusable.  Each ``rank()`` call is
    independent.
    """

    def __init__(self, config: RankingConfig | None = None) -> None:
        """Initialise with an optional ranking configuration.

        Args:
            config: Ranking weights.  Defaults to ``RankingConfig()``.

        """
        self._config: RankingConfig = config or RankingConfig()

    @property
    def config(self) -> RankingConfig:
        """Return the current ranking configuration."""
        return self._config

    def reload_config(self, config: RankingConfig) -> None:
        """Update the ranking configuration at runtime."""
        self._config = config

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def rank(
        self,
        results: list[AssetSearchResult],
        query: SearchQuery,
        provider_priority_order: tuple[str, ...] | None = None,
    ) -> list[AssetSearchResult]:
        """Score and sort *results* deterministically.

        Higher-scoring results come first.  Results with equal scores
        are ordered by (*provider_priority_order* index, dedup key) to
        guarantee determinism.

        Args:
            results:                Normalised search results to rank.
            query:                  The original search query.
            provider_priority_order: Optional provider priority (first
                                     = highest priority) used as tiebreaker.

        Returns:
            A new list sorted by descending score, then provider priority,
            then dedup key.

        """
        # Build priority index: lower index = higher priority
        priority: dict[str, int] = {}
        if provider_priority_order:
            for i, name in enumerate(provider_priority_order):
                priority[name] = i
        default_priority = len(priority) if priority else 0

        scored: list[tuple[float, int, tuple[str, str, str], AssetSearchResult]] = [
            (
                self._score(r, query),
                priority.get(r.provider, default_priority),
                r.dedup_key(),
                r,
            )
            for r in results
        ]

        # Sort: descending score, then ascending priority, then dedup key
        scored.sort(key=lambda t: (-t[0], t[1], t[2]))
        return [item for _, _, _, item in scored]

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------

    def _score(
        self,
        result: AssetSearchResult,
        query: SearchQuery,
    ) -> float:
        """Compute a weighted score for a single result.

        Returns:
            A float in [0.0, 1.0] representing the combined score.

        """
        kw = self._score_keyword_relevance(result, query) * self._config.keyword_relevance
        rs = self._score_resolution(result) * self._config.resolution
        ar = self._score_aspect_ratio(result) * self._config.aspect_ratio
        ot = self._score_orientation(result, query) * self._config.orientation
        dr = self._score_duration(result, query) * self._config.duration
        pp = self._score_popularity(result) * self._config.popularity
        ql = self._score_quality(result) * self._config.quality
        fr = self._score_freshness(result) * self._config.freshness
        lc = self._score_license(result) * self._config.license

        return kw + rs + ar + ot + dr + pp + ql + fr + lc

    # ------------------------------------------------------------------
    # Dimension scorers (each returns 0.0 - 1.0)
    # ------------------------------------------------------------------

    @staticmethod
    def _score_keyword_relevance(
        result: AssetSearchResult,
        query: SearchQuery,
    ) -> float:
        """Score how well the asset's alt text and tags match the query.

        Uses simple token overlap — no NLP dependencies.
        """
        if not query.query:
            return 0.5  # neutral

        query_tokens = set(_tokenise(query.query))
        if not query_tokens:
            return 0.5

        alt_tokens = set(_tokenise(result.alt))
        tag_tokens = set(t.lower() for t in result.tags)

        all_tokens = alt_tokens | tag_tokens
        if not all_tokens:
            return 0.3

        overlap = query_tokens & all_tokens
        return len(overlap) / len(query_tokens)

    @staticmethod
    def _score_resolution(result: AssetSearchResult) -> float:
        """Score based on total pixel count, up to a ceiling."""
        pixels = result.resolution
        return min(pixels / _MAX_RESOLUTION, 1.0)

    @staticmethod
    def _score_aspect_ratio(result: AssetSearchResult) -> float:
        """Score how close the asset ratio is to the default 16:9.

        Returns 1.0 for an exact match, tapering off as the ratio
        diverges.
        """
        ratio = result.aspect_ratio
        if ratio == 0:
            return 0.0
        diff = abs(ratio - _DEFAULT_ASPECT_RATIO)
        # Drop by 0.2 per 0.5 units of diff
        return max(0.0, 1.0 - (diff / 0.5) * 0.2)

    @staticmethod
    def _score_orientation(
        result: AssetSearchResult,
        query: SearchQuery,
    ) -> float:
        """Score 1.0 if the orientation matches the query preference."""
        if not query.orientation or query.orientation == "all":
            return 0.5  # neutral
        return 1.0 if result.orientation_value == query.orientation else 0.0

    @staticmethod
    def _score_duration(
        result: AssetSearchResult,
        query: SearchQuery,
    ) -> float:
        """Score how close the asset duration is to the target (videos).

        For images or when no target is given, returns a neutral score.
        """
        if result.duration is None or query.target_duration is None:
            return 0.5  # neutral for images or unspecified
        if query.target_duration <= 0:
            return 0.5

        diff = abs(result.duration - query.target_duration)
        normalised = min(diff / query.target_duration, 1.0)
        return 1.0 - normalised

    @staticmethod
    def _score_popularity(result: AssetSearchResult) -> float:
        """Pass through the normalised popularity score."""
        return max(0.0, min(1.0, result.popularity))

    @staticmethod
    def _score_quality(result: AssetSearchResult) -> float:
        """Score based on quality tier."""
        quality_map = {"high": 1.0, "medium": 0.6, "low": 0.2}
        return quality_map.get(result.quality.lower(), 0.5)

    @staticmethod
    def _score_freshness(result: AssetSearchResult) -> float:
        """Score based on how recent the asset is (up to 3 years).

        Returns 1.0 for today, decaying linearly to 0.0 for assets
        older than 3 years.
        """
        if not result.created_at:
            return 0.5  # neutral

        try:
            created = datetime.fromisoformat(result.created_at)
        except (ValueError, TypeError):
            return 0.5

        if created.tzinfo is None:
            created = created.replace(tzinfo=UTC)

        now = datetime.now(UTC)
        age_days = (now - created).days

        # Three-year window
        freshness = max(0.0, 1.0 - age_days / 1095.0)
        return freshness

    @staticmethod
    def _score_license(result: AssetSearchResult) -> float:
        """Score based on license preference.

        Perpetually-licensed / public-domain assets score higher than
        restrictive ones.
        """
        license_lower = result.license.lower()
        preferred = {"pexels", "pixabay", "cc0", "public domain", "creative commons zero"}
        if license_lower in preferred:
            return 1.0
        if "creative commons" in license_lower or "cc" in license_lower:
            return 0.8
        if "royalty-free" in license_lower:
            return 0.6
        if license_lower:
            return 0.4
        return 0.5  # neutral when unknown


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_WORD_RE: re.Pattern[str] = re.compile(r"[a-zA-Z0-9]+")


def _tokenise(text: str) -> list[str]:
    """Split *text* into lowercase word tokens.

    Args:
        text: Input string.

    Returns:
        List of lowercase word tokens.

    """
    return [m.group().lower() for m in _WORD_RE.finditer(text)]
