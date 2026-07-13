"""Pydantic models for project metadata.

Defines the complete schema for ``project.yaml`` with field-level
validation, UUID4 enforcement, SemVer parsing, ISO 8601 timestamps,
and asset/checkpoint indexing.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from packaging.version import parse as parse_version
from pydantic import BaseModel, Field, field_validator, model_validator

UUID4_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


class WorkflowState(str, Enum):  # noqa: UP042
    """Valid workflow state values for a project."""

    INIT = "init"
    SCRIPTING = "scripting"
    ASSET_SELECTION = "asset_selection"
    TIMELINING = "timelining"
    RENDERING = "rendering"
    COMPLETED = "completed"
    FAILED = "failed"

    @classmethod
    def values(cls) -> list[str]:  # noqa: D102
        return [s.value for s in cls]


class AssetEntry(BaseModel):
    """A single asset registered in the project asset index."""

    size_bytes: int = Field(ge=0, description="File size in bytes")
    sha256: str = Field(
        min_length=64, max_length=64, description="SHA-256 hex digest of the file"
    )
    source_uri: str | None = Field(
        default=None,
        description="URI of the original source (e.g. pexels://video/123)",
    )
    imported_at: str | None = Field(
        default=None, description="ISO 8601 UTC timestamp of import"
    )

    @field_validator("sha256")
    @classmethod
    def _sha256_must_be_hex(cls, v: str) -> str:
        if not re.match(r"^[0-9a-f]{64}$", v):
            raise ValueError(f"sha256 must be a 64-character hex string, got '{v}'")
        return v

    @field_validator("imported_at")
    @classmethod
    def _imported_at_must_be_iso8601(cls, v: str | None) -> str | None:
        if v is not None:
            _validate_iso8601(v, field="imported_at")
        return v

    @field_validator("source_uri")
    @classmethod
    def _source_uri_scheme_must_be_known(cls, v: str | None) -> str | None:
        if v is not None:
            allowed_schemes = {
                "local://", "remote://", "pexels://", "unsplash://",
                "package://", "provider://", "generated://", "plugin://",
            }
            if not any(v.startswith(scheme) for scheme in allowed_schemes):
                raise ValueError(
                    f"Unknown URI scheme in '{v}'. "
                    f"Allowed: {', '.join(sorted(allowed_schemes))}"
                )
        return v


class CheckpointEntry(BaseModel):
    """Completion metadata for a single pipeline stage."""

    completed_at: str = Field(description="ISO 8601 UTC timestamp of completion")
    config_hash: str = Field(
        min_length=64, max_length=64, description="SHA-256 hex digest of config snapshot"
    )
    output_hash: str = Field(
        min_length=64, max_length=64, description="SHA-256 hex digest of stage output"
    )
    duration_ms: int = Field(ge=0, description="Stage execution duration in milliseconds")

    @field_validator("completed_at")
    @classmethod
    def _completed_at_must_be_iso8601(cls, v: str) -> str:
        _validate_iso8601(v, field="completed_at")
        return v

    @field_validator("config_hash", "output_hash")
    @classmethod
    def _hash_must_be_hex(cls, v: str) -> str:
        if not re.match(r"^[0-9a-f]{64}$", v):
            raise ValueError(f"Hash must be a 64-character hex string, got '{v}'")
        return v


class _DefaultsSnapshot(BaseModel):
    """Snapshot of resolved configuration defaults at project creation time."""

    duration: int = Field(ge=15, le=3600, default=120)
    tone: str = Field(default="educational")
    fps: int = Field(default=24)
    resolution: dict[str, int] = Field(default_factory=lambda: {"width": 1920, "height": 1080})

    @field_validator("fps")
    @classmethod
    def _fps_must_be_valid(cls, v: int) -> int:
        allowed = {24, 25, 30, 48, 50, 60}
        if v not in allowed:
            raise ValueError(f"Invalid fps {v}. Allowed: {sorted(allowed)}")
        return v


class ProjectMetadata(BaseModel):
    """Complete project metadata schema for ``project.yaml``."""

    project_id: str = Field(
        description="UUID4 unique project identifier",
    )
    name: str = Field(
        min_length=1, max_length=128, description="Human-readable project name (1-128 chars)"
    )
    version: str = Field(
        pattern=r"^\d+\.\d+\.\d+$",
        description="Project schema version (SemVer)",
    )
    created_at: str = Field(description="ISO 8601 UTC creation timestamp")
    modified_at: str = Field(description="ISO 8601 UTC last-modified timestamp")
    author: str = Field(default="unknown", max_length=256, description="Project author")
    engine_version: str = Field(
        description="DocShort engine version that created/upgraded this project"
    )
    plugin_versions: dict[str, str] = Field(
        default_factory=dict, description="Mapping of plugin names to SemVer strings"
    )
    defaults: _DefaultsSnapshot = Field(
        default_factory=_DefaultsSnapshot,
        description="Snapshot of resolved config at creation time",
    )
    assets: dict[str, AssetEntry] = Field(
        default_factory=dict, description="Asset index mapping relative paths to asset entries"
    )
    workflow_state: WorkflowState = Field(
        default=WorkflowState.INIT, description="Current workflow state"
    )
    checkpoints: dict[str, CheckpointEntry] = Field(
        default_factory=dict, description="Pipeline stage completion metadata"
    )

    @field_validator("project_id")
    @classmethod
    def _project_id_must_be_uuid4(cls, v: str) -> str:
        if not UUID4_RE.match(v):
            raise ValueError(f"'{v}' is not a valid UUID4")
        return v

    @field_validator("name")
    @classmethod
    def _name_must_not_be_whitespace(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Name must not be empty or whitespace-only")
        return stripped

    @field_validator("created_at", "modified_at")
    @classmethod
    def _timestamp_must_be_iso8601(cls, v: str) -> str:
        _validate_iso8601(v, field="timestamp")
        return v

    @field_validator("engine_version")
    @classmethod
    def _engine_version_must_be_valid_semver(cls, v: str) -> str:
        if not SEMVER_RE.match(v):
            raise ValueError(f"'{v}' is not a valid SemVer string")
        return v

    @field_validator("plugin_versions")
    @classmethod
    def _plugin_versions_must_be_semver(cls, v: dict[str, str]) -> dict[str, str]:
        for plugin_name, version_str in v.items():
            if not SEMVER_RE.match(version_str):
                raise ValueError(
                    f"Plugin '{plugin_name}' has invalid SemVer '{version_str}'"
                )
        return v

    @model_validator(mode="after")
    def _modified_at_not_before_created_at(self) -> ProjectMetadata:
        if self.modified_at < self.created_at:
            raise ValueError("modified_at must be >= created_at")
        return self


def _validate_iso8601(value: str, field: str) -> None:
    """Validate that *value* is an ISO 8601 UTC datetime string."""
    if not value.endswith("Z") and "+" not in value and "T" in value:
        return
    try:
        if value.endswith("Z"):
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            datetime.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"'{value}' is not a valid ISO 8601 datetime for {field}") from exc


def _now_utc_iso() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: UP017


def _generate_uuid4() -> str:
    """Generate a UUID4 hex string."""
    import uuid

    return str(uuid.uuid4())


def create_default_metadata(
    name: str,
    engine_version: str = "0.1.0",
    project_schema_version: str = "1.0.0",
    defaults_overrides: dict[str, Any] | None = None,
) -> ProjectMetadata:
    """Build a ``ProjectMetadata`` instance with sensible defaults.

    Args:
        name: Human-readable project name (1-128 chars).
        engine_version: DocShort engine version that is creating this project.
        project_schema_version: Project schema version string.
        defaults_overrides: Optional overrides for the defaults snapshot.

    Returns:
        A fully populated ``ProjectMetadata`` instance.

    """
    now = _now_utc_iso()
    defaults_dict: dict[str, Any] = {}
    if defaults_overrides:
        defaults_dict.update(defaults_overrides)

    return ProjectMetadata(
        project_id=_generate_uuid4(),
        name=name,
        version=project_schema_version,
        created_at=now,
        modified_at=now,
        engine_version=engine_version,
        defaults=_DefaultsSnapshot(**defaults_dict),
    )


def is_version_compatible(engine_version: str, current_version: str) -> bool:
    """Return ``True`` if a project can be opened by the current DocShort engine.

    Implements the compatibility rules defined in TASK-010 §13.3.1.

    Args:
        engine_version: The ``engine_version`` from ``project.yaml``.
        current_version: The running DocShort engine version.

    Returns:
        ``True`` if the project is compatible with the current engine.

    """
    ev = parse_version(engine_version)
    cv = parse_version(current_version)

    if ev == cv:
        return True

    if cv.major == 0:
        return ev.major == 0 and ev.minor <= cv.minor

    if ev.major != cv.major:
        return False

    return ev <= cv
