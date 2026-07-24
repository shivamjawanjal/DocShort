"""Template Manager -- generic, domain-agnostic template infrastructure.

The ``docshort.templates`` module provides the foundation for template
management in the DocShort platform.  It discovers, validates, loads,
registers, imports, exports, versions, and manages reusable templates
consumed throughout the pipeline.

Architecture::

    TemplateManager
    ├── TemplateRegistry      (instance-scoped storage)
    ├── TemplateValidator     (metadata + content validation)
    ├── TemplateDiscovery     (filesystem scanning)
    ├── TemplateLoader        (YAML/JSON parsing)
    ├── TemplateSearchEngine  (text search + filtering)
    ├── TemplateImportExport  (import/export — Milestone 3)
    ├── VersionChecker        (semver compatibility — Milestone 3)
    └── BuiltinTemplates      (built-in presets — Milestone 3)

    Template Manager is generic.  It never imports any domain-specific
    module (script_generator, ai_director, renderer, narration,
    validate, timeline, workflow, planner, cache, project_manager,
    cli, plugins).

Usage::

    from docshort.templates import TemplateManager, Template

    manager = TemplateManager()
    template = Template(
        metadata=TemplateMetadata(
            id="my-template",
            name="My Template",
            version="1.0.0",
        ),
        content={"key": "value"},
    )
    manager.register_template(template)
    result = manager.get_template("my-template")

Module Layout::

    templates/
    ├── __init__.py          # Module exports, __all__
    ├── models.py            # Enums, frozen dataclasses, constants
    ├── exceptions.py        # Exception hierarchy
    ├── validator.py         # TemplateValidator class + 17 rule codes
    ├── discovery.py         # TemplateDiscovery class
    ├── loader.py            # TemplateLoader class (YAML/JSON)
    ├── registry.py          # TemplateRegistry class
    ├── search_engine.py     # TemplateSearchEngine class
    ├── versioning.py        # VersionChecker class (semver)
    ├── import_export.py     # TemplateImportExport class
    ├── builtin.py           # BuiltinTemplates class
    ├── builtin/             # 13 built-in YAML template files
    └── template_manager.py  # TemplateManager orchestration class
"""

from docshort.templates.builtin import BuiltinTemplates
from docshort.templates.discovery import TemplateDiscovery
from docshort.templates.exceptions import (
    TemplateCompatibilityError,
    TemplateDuplicateError,
    TemplateError,
    TemplateExportError,
    TemplateImportError,
    TemplateIOError,
    TemplateNotFoundError,
    TemplateValidationError,
)
from docshort.templates.import_export import TemplateImportExport
from docshort.templates.loader import TemplateLoader
from docshort.templates.models import (
    BUILTIN_TEMPLATE_IDS,
    DEFAULT_TEMPLATE_DIRS,
    DEFAULT_USER_TEMPLATE_DIR,
    PRESETS_DIR_NAME,
    REQUIRED_METADATA_KEYS,
    TEMPLATE_FILE_EXTENSIONS,
    TEMPLATE_MAX_FILE_SIZE_BYTES,
    TEMPLATE_SCHEMA_VERSION,
    VALIDATION_RULE_PREFIX,
    CompatibilityLevel,
    ContentStructureByType,
    Template,
    TemplateCollection,
    TemplateMetadata,
    TemplateSearchQuery,
    TemplateSearchResult,
    TemplateSource,
    TemplateState,
    TemplateStatus,
    TemplateSummary,
    TemplateType,
    TemplateValidationIssue,
    TemplateValidationResult,
    TemplateVisibility,
)
from docshort.templates.registry import TemplateRegistry
from docshort.templates.search_engine import TemplateSearchEngine
from docshort.templates.template_manager import TemplateManager
from docshort.templates.validator import TemplateValidator
from docshort.templates.versioning import VersionChecker

__all__: list[str] = [
    "BUILTIN_TEMPLATE_IDS",
    "DEFAULT_TEMPLATE_DIRS",
    "DEFAULT_USER_TEMPLATE_DIR",
    "PRESETS_DIR_NAME",
    "REQUIRED_METADATA_KEYS",
    "TEMPLATE_FILE_EXTENSIONS",
    "TEMPLATE_MAX_FILE_SIZE_BYTES",
    "TEMPLATE_SCHEMA_VERSION",
    "VALIDATION_RULE_PREFIX",
    "BuiltinTemplates",
    "CompatibilityLevel",
    "ContentStructureByType",
    "Template",
    "TemplateCollection",
    "TemplateCompatibilityError",
    "TemplateDiscovery",
    "TemplateDuplicateError",
    "TemplateError",
    "TemplateExportError",
    "TemplateIOError",
    "TemplateImportError",
    "TemplateImportExport",
    "TemplateLoader",
    "TemplateManager",
    "TemplateMetadata",
    "TemplateNotFoundError",
    "TemplateRegistry",
    "TemplateSearchEngine",
    "TemplateSearchQuery",
    "TemplateSearchResult",
    "TemplateSource",
    "TemplateState",
    "TemplateStatus",
    "TemplateSummary",
    "TemplateType",
    "TemplateValidationError",
    "TemplateValidationIssue",
    "TemplateValidationResult",
    "TemplateValidator",
    "TemplateVisibility",
    "VersionChecker",
]
