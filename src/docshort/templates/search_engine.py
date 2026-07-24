"""Template Manager search and filtering engine.

``TemplateSearchEngine`` provides text search and structured filtering
over registered templates.  It operates on the ``TemplateRegistry``
and returns ``TemplateSummary`` results sorted deterministically.

Architecture rules:

    - No domain-specific imports.
    - No I/O.
    - No global mutable state.
    - No hidden caching.
"""

from __future__ import annotations

import time

from docshort.templates.models import (
    TemplateMetadata,
    TemplateSearchQuery,
    TemplateSearchResult,
    TemplateSource,
    TemplateState,
    TemplateSummary,
    TemplateType,
    TemplateVisibility,
)
from docshort.templates.registry import TemplateRegistry


class TemplateSearchEngine:
    """Text search and filtering engine for templates.

    ``TemplateSearchEngine`` provides case-insensitive text search
    across template metadata (name, description, tags, author) and
    structured filtering by type, source, tags, status, visibility,
    and version range.

    Usage::

        engine = TemplateSearchEngine(registry)
        result = engine.search_text("documentary")
        query = TemplateSearchQuery(text="project", template_type=TemplateType.PROJECT)
        result = engine.search(query)
    """

    def __init__(self, registry: TemplateRegistry) -> None:
        """Initialize with a reference to the registry.

        Args:
            registry: The template registry to search.

        """
        self._registry = registry

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(self, query: TemplateSearchQuery) -> TemplateSearchResult:
        """Execute a structured search query.

        Applies text search across name, description, tags, and author.
        Then applies filters (type, source, tags, status, visibility,
        version range).  Returns matching ``TemplateSummary`` objects
        sorted deterministically.

        Args:
            query: The structured search query.

        Returns:
            A ``TemplateSearchResult`` with matching templates.

        """
        start = time.perf_counter()

        # Start with all registered states
        all_states = self._registry.all_states()
        candidates = list(all_states)

        # Apply text search (AND across words)
        if query.text:
            candidates = [
                s for s in candidates if self._text_matches(s.template.metadata, query.text)
            ]

        # Apply filters in order: type → source → tags → status → visibility → version
        if query.template_type is not None:
            candidates = [
                s for s in candidates if s.template.metadata.template_type == query.template_type
            ]

        if query.source is not None:
            candidates = [s for s in candidates if s.template.metadata.source == query.source]

        if query.tags is not None:
            candidates = [
                s for s in candidates if self._tags_match(s.template.metadata, query.tags)
            ]

        if query.status is not None:
            candidates = [s for s in candidates if s.template.metadata.status == query.status]

        if query.visibility is not None:
            candidates = [
                s for s in candidates if s.template.metadata.visibility == query.visibility
            ]

        if query.min_version is not None or query.max_version is not None:
            candidates = [
                s
                for s in candidates
                if self._version_in_range(
                    s.template.metadata.version,
                    query.min_version,
                    query.max_version,
                )
            ]

        # Build summaries
        summaries = [self._state_to_summary(s) for s in candidates]
        total_count = len(summaries)

        # Apply pagination
        if query.offset > 0:
            summaries = summaries[query.offset :]
        if query.limit > 0:
            summaries = summaries[: query.limit]

        elapsed = (time.perf_counter() - start) * 1000

        return TemplateSearchResult(
            templates=tuple(summaries),
            total_count=total_count,
            query=query,
            execution_ms=elapsed,
        )

    def search_text(self, text: str) -> TemplateSearchResult:
        """Execute a free-text search across all metadata fields.

        Args:
            text: The search text.

        Returns:
            A ``TemplateSearchResult`` with matching templates.

        """
        query = TemplateSearchQuery(text=text)
        return self.search(query)

    def filter(
        self,
        template_type: TemplateType | None = None,
        source: TemplateSource | None = None,
        tags: tuple[str, ...] | None = None,
        min_version: str | None = None,
        max_version: str | None = None,
        visibility: TemplateVisibility | None = None,
    ) -> list[TemplateSummary]:
        """Filter templates by criteria.

        Args:
            template_type: Filter by template type.
            source: Filter by source (builtin, user, imported).
            tags: Filter by tags (all tags must match).
            min_version: Minimum version (inclusive, semver).
            max_version: Maximum version (inclusive, semver).
            visibility: Filter by visibility.

        Returns:
            List of matching ``TemplateSummary``, sorted
            deterministically.

        """
        query = TemplateSearchQuery(
            template_type=template_type,
            source=source,
            tags=tags,
            min_version=min_version,
            max_version=max_version,
            visibility=visibility,
        )
        result = self.search(query)
        return list(result.templates)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _text_matches(self, metadata: TemplateMetadata, text: str) -> bool:
        """Check if metadata matches a text query (case-insensitive).

        Multiple words are treated as AND — all words must match.
        Matching is substring-based.

        """
        words = text.lower().split()
        if not words:
            return True

        # Build searchable text from metadata
        searchable = " ".join(
            [
                metadata.name.lower(),
                metadata.description.lower(),
                metadata.author.lower(),
                " ".join(tag.lower() for tag in metadata.tags),
            ]
        )

        return all(word in searchable for word in words)

    def _tags_match(self, metadata: TemplateMetadata, required_tags: tuple[str, ...]) -> bool:
        """Check if metadata has all required tags."""
        meta_tags = set(metadata.tags)
        return all(tag in meta_tags for tag in required_tags)

    def _version_in_range(self, version: str, min_v: str | None, max_v: str | None) -> bool:
        """Check if version satisfies the range constraints (inclusive).

        Uses simple tuple comparison on parsed semver components.
        Non-semver versions are compared lexicographically.

        """
        ver_parts = self._parse_version(version)
        if min_v is not None:
            min_parts = self._parse_version(min_v)
            if ver_parts < min_parts:
                return False
        if max_v is not None:
            max_parts = self._parse_version(max_v)
            if ver_parts > max_parts:
                return False
        return True

    @staticmethod
    def _parse_version(version: str) -> tuple[int, ...]:
        """Parse a semver version string into a comparable tuple."""
        parts: list[int] = []
        for segment in version.split("."):
            try:
                parts.append(int(segment))
            except ValueError:
                parts.append(0)
        return tuple(parts)

    @staticmethod
    def _state_to_summary(state: TemplateState) -> TemplateSummary:
        """Convert a TemplateState to a TemplateSummary."""
        meta = state.template.metadata
        return TemplateSummary(
            id=meta.id,
            name=meta.name,
            version=meta.version,
            template_type=meta.template_type,
            author=meta.author,
            description=meta.description,
            tags=meta.tags,
            source=meta.source,
            status=meta.status,
            visibility=meta.visibility,
        )
