"""Template Manager exception hierarchy.

All exceptions inherit from ``TemplateError`` so a single
``except TemplateError`` catches every Template Manager error.

Exception hierarchy::

    TemplateError (base)
    ├── TemplateNotFoundError          # Template ID not in registry
    ├── TemplateValidationError        # Invalid metadata, content, or schema
    ├── TemplateDuplicateError         # Template with same ID already registered
    ├── TemplateImportError            # Import parsing or format failure
    ├── TemplateExportError            # Export serialization failure
    ├── TemplateIOError                # Filesystem read/write failure
    └── TemplateCompatibilityError     # Schema version incompatibility
"""

from __future__ import annotations


class TemplateError(Exception):
    """Base exception for all Template Manager errors."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
    ) -> None:
        """Initialise with message and optional template ID."""
        self.template_id = template_id
        super().__init__(message)


class TemplateNotFoundError(TemplateError):
    """Template ID not found in registry."""


class TemplateValidationError(TemplateError):
    """Invalid template metadata, content, or schema."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        field: str | None = None,
        issues: tuple[object, ...] | None = None,
    ) -> None:
        """Initialise with message, optional field and issues."""
        self.field = field
        self.issues = issues or ()
        super().__init__(message, template_id=template_id)


class TemplateDuplicateError(TemplateError):
    """Template with same ID already registered."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        existing_source: str | None = None,
    ) -> None:
        """Initialise with message and optional existing source."""
        self.existing_source = existing_source
        super().__init__(message, template_id=template_id)


class TemplateImportError(TemplateError):
    """Import parsing or format failure."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        format: str | None = None,
    ) -> None:
        """Initialise with message and optional format."""
        self.format = format
        super().__init__(message, template_id=template_id)


class TemplateExportError(TemplateError):
    """Export serialization failure."""


class TemplateIOError(TemplateError):
    """Filesystem read/write failure."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        path: str | None = None,
    ) -> None:
        """Initialise with message and optional path."""
        self.path = path
        super().__init__(message, template_id=template_id)


class TemplateCompatibilityError(TemplateError):
    """Schema version incompatibility."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        required: str = "",
        actual: str = "",
    ) -> None:
        """Initialise with message and version mismatch details."""
        self.required = required
        self.actual = actual
        super().__init__(message, template_id=template_id)
