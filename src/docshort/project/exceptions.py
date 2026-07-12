"""Project Manager exception hierarchy.

All exceptions inherit from ``ProjectError`` (which aliases ``ConfigError``
for consistency with the Configuration module).
"""

from typing import Any


class ProjectError(Exception):
    """Base exception for all Project Manager errors.

    Alias for ``ConfigError`` to maintain cross-module consistency.
    """

    def __init__(self, message: str, field: str | None = None) -> None:  # noqa: D107
        self.field = field
        super().__init__(message)


class ProjectNotFoundError(ProjectError):
    """Raised when a project directory does not contain ``project.yaml``."""

    def __init__(self, path: str) -> None:  # noqa: D107
        self.path = path
        super().__init__(f"Project not found at: {path}", field="project_root")


class InvalidProjectError(ProjectError):
    """Raised when ``project.yaml`` fails parsing, validation, or migration."""

    def __init__(self, message: str, field: str | None = None, value: Any = None) -> None:  # noqa: D107
        self.value = value
        super().__init__(message, field=field)


class UnsupportedVersionError(ProjectError):
    """Raised when ``engine_version`` or project ``version`` is incompatible."""

    def __init__(self, version: str, supported: str, detail: str = "") -> None:  # noqa: D107
        self.version = version
        self.supported = supported
        msg = f"Unsupported version '{version}'. Supported: {supported}"
        if detail:
            msg = f"{msg}. {detail}"
        super().__init__(msg, field="engine_version")


class ProjectCorruptedError(ProjectError):
    """Raised when checksum verification detects tampered or missing files."""

    def __init__(self, path: str, expected_hash: str, actual_hash: str) -> None:  # noqa: D107
        self.path = path
        self.expected_hash = expected_hash
        self.actual_hash = actual_hash
        super().__init__(
            f"Checksum mismatch for '{path}': expected {expected_hash}, got {actual_hash}",
            field="assets",
        )


class ProjectAlreadyExistsError(ProjectError):
    """Raised when attempting to create a project at a path that already contains one."""

    def __init__(self, path: str) -> None:  # noqa: D107
        self.path = path
        super().__init__(f"A project already exists at: {path}", field="project_root")


class ProjectPermissionError(ProjectError):
    """Raised on path traversal or write permission denial."""

    def __init__(self, attempted_path: str, root_path: str, detail: str = "") -> None:  # noqa: D107
        self.attempted_path = attempted_path
        self.root_path = root_path
        msg = f"Path '{attempted_path}' is outside project root '{root_path}'"
        if detail:
            msg = f"{msg}: {detail}"
        super().__init__(msg, field="path")


class ProjectLockError(ProjectError):
    """Raised when an advisory lock cannot be acquired."""

    def __init__(self, lock_type: str, path: str, timeout: int | None = None) -> None:  # noqa: D107
        self.lock_type = lock_type
        self.path = path
        self.timeout = timeout
        msg = f"Failed to acquire {lock_type} lock on '{path}'"
        if timeout is not None:
            msg = f"{msg} after {timeout}s timeout"
        super().__init__(msg, field="lock")


class UpgradeError(InvalidProjectError):
    """Raised when a schema migration step fails."""

    def __init__(self, from_version: str, to_version: str, detail: str) -> None:  # noqa: D107
        self.from_version = from_version
        self.to_version = to_version
        super().__init__(
            f"Upgrade failed from {from_version} to {to_version}: {detail}",
            field="version",
        )
