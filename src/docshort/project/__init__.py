"""DocShort Project Manager — workspace lifecycle and metadata management.

Provides the ``ProjectManager`` class for creating, opening, saving,
closing, validating, upgrading, and discovering DocShort project
workspaces, along with Pydantic-schema-validated metadata models and
cross-platform advisory locking.
"""

from docshort.project.context import ProjectContext
from docshort.project.exceptions import (
    InvalidProjectError,
    ProjectAlreadyExistsError,
    ProjectCorruptedError,
    ProjectError,
    ProjectLockError,
    ProjectNotFoundError,
    ProjectPermissionError,
    UnsupportedVersionError,
    UpgradeError,
)
from docshort.project.manager import ProjectManager
from docshort.project.models import (
    AssetEntry,
    CheckpointEntry,
    ProjectMetadata,
    WorkflowState,
    create_default_metadata,
    is_version_compatible,
)
from docshort.project.upgrade import get_latest_schema_version, migration_step, register_migration
from docshort.project.validator import ValidationReport, is_path_safe, validate_project

__all__ = [
    "AssetEntry",
    "CheckpointEntry",
    "InvalidProjectError",
    "ProjectAlreadyExistsError",
    "ProjectContext",
    "ProjectCorruptedError",
    "ProjectError",
    "ProjectLockError",
    "ProjectManager",
    "ProjectMetadata",
    "ProjectNotFoundError",
    "ProjectPermissionError",
    "UnsupportedVersionError",
    "UpgradeError",
    "ValidationReport",
    "WorkflowState",
    "create_default_metadata",
    "get_latest_schema_version",
    "is_path_safe",
    "is_version_compatible",
    "migration_step",
    "register_migration",
    "validate_project",
]
