"""Cross-platform advisory lock for DocShort projects.

Provides a ``ProjectLock`` class that implements the advisory locking
specification from TASK-010 §21.1:

- Shared (read) locks for ``open_project()`` and ``validate_project()``.
- Exclusive (write) locks for ``save_project()``, ``upgrade_project()``.
- Timeout-based acquisition with stale lock detection.
- Platform-specific backends: ``fcntl`` (Linux/macOS), ``msvcrt`` (Windows),
  PID-file fallback (other/unknown).
"""

from __future__ import annotations

import logging
import os
import socket
import time
from pathlib import Path
from typing import Any, cast

from docshort.project.exceptions import ProjectLockError

logger = logging.getLogger("docshort.project.lock")

LOCK_KIND_SHARED = "shared"
LOCK_KIND_EXCLUSIVE = "exclusive"

_LOCK_TIMEOUTS: dict[str, int] = {
    "shared": 0,
    "exclusive:save": 5,
    "exclusive:upgrade": 5,
    "exclusive:strict_validate": 2,
}


def _get_default_timeout(kind: str, operation: str = "") -> int:
    key = kind
    if operation:
        key = f"{kind}:{operation}"
    return _LOCK_TIMEOUTS.get(key, 5)


def _current_pid() -> int:
    return os.getpid()


def _hostname() -> str:
    return socket.gethostname()


def _is_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class ProjectLock:
    """Advisory file lock for a DocShort project.

    Usage::

        lock = ProjectLock(project_root)
        lock.acquire("exclusive", operation="save")
        try:
            # ... critical section ...
        finally:
            lock.release()

    """

    def __init__(self, project_root: Path) -> None:  # noqa: D107
        self._lock_file = project_root / "project.lock"
        self._file_handle: int | None = None
        self._file_obj: Any = None
        self._kind: str | None = None
        self._backend: str = self._detect_backend()

    @property
    def lock_file(self) -> Path:
        """Path to the lock file."""
        return self._lock_file

    @property
    def is_acquired(self) -> bool:
        """``True`` if a lock is currently held."""
        return self._kind is not None

    @property
    def kind(self) -> str | None:
        """The kind of lock currently held (``None`` if not acquired)."""
        return self._kind

    def _detect_backend(self) -> str:
        try:
            import fcntl  # noqa: F401
            return "fcntl"
        except ImportError:
            pass
        try:
            import msvcrt  # noqa: F401
            return "msvcrt"
        except ImportError:
            pass
        return "pidfile"

    def acquire(
        self,
        kind: str,
        operation: str = "",
        timeout: int | None = None,
    ) -> None:
        """Acquire an advisory lock on the project.

        Args:
            kind: ``"shared"`` or ``"exclusive"``.
            operation: Optional sub-type (``"save"``, ``"upgrade"``, ``"strict_validate"``)
                for timeout selection.
            timeout: Override timeout in seconds. ``None`` uses the default
                from the specification.

        Raises:
            ProjectLockError: If the lock cannot be acquired within the timeout.

        """
        if self.is_acquired:
            logger.warning("Lock already acquired (%s), releasing first", self._kind)
            self.release()

        if timeout is None:
            timeout = _get_default_timeout(kind, operation)

        logger.debug(
            "Attempting to acquire %s lock on %s (timeout=%s)",
            kind,
            self._lock_file,
            timeout,
        )

        deadline = time.monotonic() + timeout if timeout > 0 else 0.0
        attempt = 0

        while True:
            attempt += 1
            try:
                self._try_acquire(kind, timeout)
                self._kind = kind
                logger.debug(
                    "%s lock acquired (PID=%d, backend=%s)",
                    kind.capitalize(),
                    _current_pid(),
                    self._backend,
                )
                return
            except ProjectLockError:
                if deadline > 0 and time.monotonic() < deadline:
                    time.sleep(0.1)
                    continue
                raise

    def _try_acquire(self, kind: str, timeout: int) -> None:
        if self._backend == "fcntl":
            self._acquire_fcntl(kind, timeout)
        elif self._backend == "msvcrt":
            self._acquire_msvcrt(kind, timeout)
        else:
            self._acquire_pidfile(kind, timeout)

    def _acquire_fcntl(self, kind: str, timeout: int) -> None:
        import fcntl as _fcntl
        from typing import cast
        fcntl: Any = cast(Any, _fcntl)

        if kind == LOCK_KIND_SHARED:
            lock_op = fcntl.LOCK_SH | fcntl.LOCK_NB
        else:
            lock_op = fcntl.LOCK_EX | fcntl.LOCK_NB

        self._lock_file.parent.mkdir(parents=True, exist_ok=True)
        f = self._lock_file.open("a")
        try:
            fcntl.flock(f.fileno(), lock_op)
            self._file_handle = f.fileno()
            self._file_obj = f
            self._write_pid(f)
        except BlockingIOError as exc:
            f.close()
            raise ProjectLockError(
                kind, str(self._lock_file), timeout if timeout > 0 else None
            ) from exc

    def _acquire_msvcrt(self, kind: str, timeout: int) -> None:
        import msvcrt as _msvcrt
        msvcrt: Any = cast(Any, _msvcrt)

        self._lock_file.parent.mkdir(parents=True, exist_ok=True)
        f = self._lock_file.open("a")
        try:
            fd = f.fileno()
            self._check_stale_msvcrt(fd)
            if kind == LOCK_KIND_EXCLUSIVE:
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise ProjectLockError(
                        kind, str(self._lock_file), timeout if timeout > 0 else None
                    ) from exc
            self._file_handle = fd
            self._file_obj = f
            self._write_pid(f)
        except ProjectLockError:
            f.close()
            raise

    def _acquire_pidfile(self, kind: str, timeout: int) -> None:
        self._lock_file.parent.mkdir(parents=True, exist_ok=True)

        if self._lock_file.exists():
            content = self._lock_file.read_text().strip()
            if content:
                parts = content.split("\n")
                try:
                    pid = int(parts[0].split("=")[1])
                except (IndexError, ValueError):
                    pid = 0
                if pid > 0 and _is_pid_alive(pid):
                    if kind == LOCK_KIND_EXCLUSIVE:
                        raise ProjectLockError(
                            kind, str(self._lock_file), timeout if timeout > 0 else None
                        )
                else:
                    logger.warning(
                        "Stale lock from PID %d — broken and re-acquired",
                        pid,
                    )
                    self._lock_file.unlink(missing_ok=True)

        self._lock_file.write_text(
            f"pid={_current_pid()}\nhostname={_hostname()}\nkind={kind}\n"
        )
        self._file_obj = None

    def _write_pid(self, f: Any) -> None:
        f.seek(0)
        f.truncate()
        f.write(f"pid={_current_pid()}\nhostname={_hostname()}\nkind={self._kind or 'unknown'}\n")
        f.flush()

    def _check_stale_msvcrt(self, fd: int) -> None:
        import msvcrt as _msvcrt2
        msvcrt: Any = cast(Any, _msvcrt2)

        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

    def release(self) -> None:
        """Release the advisory lock.

        Logs and swallows errors (release should not raise).

        """
        if not self.is_acquired:
            return

        kind = self._kind
        try:
            if self._backend == "fcntl" and self._file_obj is not None:
                import fcntl as _fcntl2
                fcntl: Any = cast(Any, _fcntl2)

                fcntl.flock(self._file_obj.fileno(), fcntl.LOCK_UN)
                self._file_obj.close()
            elif self._backend == "msvcrt" and self._file_obj is not None:
                import contextlib
                import msvcrt
                with contextlib.suppress(OSError):
                    msvcrt.locking(self._file_obj.fileno(), msvcrt.LK_UNLCK, 1)
                self._file_obj.close()
            elif self._backend == "pidfile":
                self._lock_file.unlink(missing_ok=True)

            kind_label = (kind or "unknown").capitalize()
            logger.debug("%s lock released (PID=%d)", kind_label, _current_pid())
        except Exception as exc:
            logger.error("Failed to release %s lock: %s", kind, exc)
        finally:
            self._kind = None
            self._file_handle = None
            self._file_obj = None

    def __enter__(self) -> ProjectLock:  # noqa: D105
        return self

    def __exit__(self, *args: Any) -> None:  # noqa: D105
        self.release()
