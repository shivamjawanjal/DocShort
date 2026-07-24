"""Template Manager instance-scoped registry.

``TemplateRegistry`` stores ``TemplateState`` instances in an
in-memory dict keyed by template ID.  It is instance-scoped — no
singletons, no global registry.

Architecture rules:

    - No domain-specific imports.
    - No I/O.
    - No global mutable state.
"""

from __future__ import annotations

from docshort.templates.exceptions import (
    TemplateDuplicateError,
    TemplateNotFoundError,
)
from docshort.templates.models import (
    TemplateSource,
    TemplateState,
    TemplateType,
)


class TemplateRegistry:
    """Instance-scoped storage for registered templates.

    Usage::

        registry = TemplateRegistry()
        registry.add(state)
        state = registry.get("my-template")
    """

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._templates: dict[str, TemplateState] = {}

    def add(self, state: TemplateState) -> None:
        """Register a template state.

        Args:
            state: The template state to register.

        Raises:
            TemplateDuplicateError: If a template with the same ID
                is already registered.

        """
        template_id = state.template.metadata.id
        if template_id in self._templates:
            raise TemplateDuplicateError(
                f"Template {template_id!r} is already registered.",
                template_id=template_id,
            )
        self._templates[template_id] = state

    def remove(self, template_id: str) -> TemplateState:
        """Remove and return a template state.

        Args:
            template_id: The unique template identifier.

        Returns:
            The removed ``TemplateState``.

        Raises:
            TemplateNotFoundError: If ``template_id`` is not found.

        """
        if template_id not in self._templates:
            raise TemplateNotFoundError(
                f"Template {template_id!r} not found in registry.",
                template_id=template_id,
            )
        return self._templates.pop(template_id)

    def get(self, template_id: str) -> TemplateState:
        """Get a template state by ID.

        Args:
            template_id: The unique template identifier.

        Returns:
            The ``TemplateState`` for the given ID.

        Raises:
            TemplateNotFoundError: If ``template_id`` is not found.

        """
        if template_id not in self._templates:
            raise TemplateNotFoundError(
                f"Template {template_id!r} not found in registry.",
                template_id=template_id,
            )
        return self._templates[template_id]

    def has(self, template_id: str) -> bool:
        """Check if a template is registered."""
        return template_id in self._templates

    def all_ids(self) -> tuple[str, ...]:
        """Get all registered template IDs (sorted deterministically)."""
        return tuple(sorted(self._templates.keys()))

    def all_states(self) -> tuple[TemplateState, ...]:
        """Get all template states (sorted by ID, then version)."""
        states = list(self._templates.values())
        states.sort(key=lambda s: (s.template.metadata.id, s.template.metadata.version))
        return tuple(states)

    def count(self) -> int:
        """Return the number of registered templates."""
        return len(self._templates)

    def clear(self) -> None:
        """Remove all templates."""
        self._templates.clear()

    def by_type(self, template_type: TemplateType) -> tuple[TemplateState, ...]:
        """Get all states for a given template type.

        Args:
            template_type: The type to filter by.

        Returns:
            Tuple of matching states, sorted by (id, version).

        """
        result = [
            s
            for s in self._templates.values()
            if s.template.metadata.template_type == template_type
        ]
        result.sort(key=lambda s: (s.template.metadata.id, s.template.metadata.version))
        return tuple(result)

    def by_source(self, source: TemplateSource) -> tuple[TemplateState, ...]:
        """Get all states for a given source.

        Args:
            source: The source to filter by.

        Returns:
            Tuple of matching states, sorted by (id, version).

        """
        result = [s for s in self._templates.values() if s.template.metadata.source == source]
        result.sort(key=lambda s: (s.template.metadata.id, s.template.metadata.version))
        return tuple(result)

    def by_tag(self, tag: str) -> tuple[TemplateState, ...]:
        """Get all states that have a specific tag.

        Args:
            tag: The tag to match.

        Returns:
            Tuple of matching states, sorted by (id, version).

        """
        result = [s for s in self._templates.values() if tag in s.template.metadata.tags]
        result.sort(key=lambda s: (s.template.metadata.id, s.template.metadata.version))
        return tuple(result)
