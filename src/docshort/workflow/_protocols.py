"""Protocol definitions for WorkflowEngine dependencies.

Defines the structural interface that the WorkflowEngine requires from
its AI Director dependency.  Concrete implementations satisfy this
protocol implicitly -- no explicit inheritance is required.

See Also:
    - ``AIDirector`` in ``docshort.ai_director.director``

"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable

    from docshort.ai_director.models import (
        DirectorRequest,
        DirectorResult,
        ProgressUpdate,
    )


class AIDirectorProtocol(Protocol):
    """Structural interface for the AI Director dependency.

    Every method, parameter, and return type mirrors the public API of
    ``AIDirector``.  Any object that satisfies this protocol can be
    injected into ``WorkflowEngine``.

    Required method:
        ``generate(request, progress_callback=None) -> DirectorResult``
    """

    def generate(
        self,
        request: DirectorRequest,
        progress_callback: Callable[[ProgressUpdate], None] | None = None,
    ) -> DirectorResult:
        """Execute the full AI Director pipeline.

        Args:
            request: The director request to execute.
            progress_callback: Optional callback for progress updates.

        Returns:
            A ``DirectorResult`` containing aggregated pipeline results.

        """
        ...
