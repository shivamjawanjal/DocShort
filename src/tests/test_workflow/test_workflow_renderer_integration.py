"""Integration tests: WorkflowEngine + Renderer (TASK-034).

Tests verify that the WorkflowEngine correctly invokes the Renderer
during the FINALIZING stage when a director result and renderer are
both available.

Scenarios:
    1. Renderer invoked with correct AITL data
    2. Renderer failure propagation
    3. Renderer success attached to WorkflowResult
    4. No renderer → no-op (backward compat)
    5. No timeline → no-op
    6. Resume with renderer
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from docshort.workflow import (
    WorkflowEngine,
    WorkflowRequest,
    WorkflowResult,
    WorkflowStage,
    WorkflowStatus,
)

# ============================================================================
# Helpers
# ============================================================================


def _workflow_request(
    *,
    project_id: str = "test-project-001",
    prompt: str = "Test documentary",
    **kwargs: Any,
) -> WorkflowRequest:
    """Create a valid WorkflowRequest."""
    return WorkflowRequest(
        project_id=project_id,
        prompt=prompt,
        language="en",
        target_duration_seconds=60.0,
        style="documentary",
        audience="general",
        tone="neutral",
        **kwargs,
    )


def _mock_ai_director(result: Any = None) -> MagicMock:
    """Create a mock AIDirector."""
    mock = MagicMock()
    mock.generate.return_value = result
    return mock


def _mock_renderer(result: Any = None) -> MagicMock:
    """Create a mock Renderer (satisfies RendererProvider protocol)."""
    mock = MagicMock()
    mock.render.return_value = result
    return mock


def _make_director_result_with_timeline(
    timeline_dict: dict[str, Any] | None = None,
) -> MagicMock:
    """Create a mock DirectorResult containing a timeline."""
    if timeline_dict is None:
        timeline_dict = {
            "aitl_schema": "Timeline.1",
            "scenes": [],
        }

    # Mock the Timeline object with attributes that aitl_timeline_to_dict
    # accesses directly (scenes, metadata)
    mock_timeline = MagicMock()
    mock_timeline.scenes = []
    mock_timeline.metadata = None

    # Mock GenerationResult (timeline_result)
    mock_generation = MagicMock()
    mock_generation.timeline = mock_timeline

    # Mock DirectorResult
    mock_dr = MagicMock()
    mock_dr.timeline_result = mock_generation
    mock_dr.to_dict.return_value = {
        "generation_id": "gen-001",
        "status": "completed",
    }
    return mock_dr


def _make_renderer_result(
    *,
    success: bool = True,
    output_path: str = "",
) -> MagicMock:
    """Create a mock RendererResult."""
    mock = MagicMock()
    mock.success = success
    mock.output_path = output_path
    mock.duration_seconds = 1.0
    mock.total_frames = 30
    mock.metadata = {"input_path": "/tmp/test.aitl.json"}
    # Make it serializable via to_dict
    mock.to_dict.return_value = {
        "success": success,
        "output_path": output_path,
        "duration_seconds": 1.0,
        "total_frames": 30,
        "metadata": mock.metadata,
    }
    return mock


# ============================================================================
# Tests
# ============================================================================


class TestWorkflowRendererIntegration:
    """WorkflowEngine + Renderer integration tests."""

    def test_renderer_invoked_when_provided(self) -> None:
        """Renderer.render() is called when both result and renderer exist."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer_result = _make_renderer_result(output_path="exports/test.mp4")
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED
        renderer.render.assert_called_once()
        assert result.renderer_result is not None
        assert result.renderer_result.success is True

    def test_renderer_receives_correct_request(self) -> None:
        """RendererRequest has input_path set to a temp .aitl.json file."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer_result = _make_renderer_result(output_path="exports/test.mp4")
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        engine.execute(request)

        renderer.render.assert_called_once()
        call_args = renderer.render.call_args[0]
        render_request = call_args[0]
        assert render_request.input_path.endswith(".aitl.json")
        assert render_request.output_path.endswith(".mp4")

    def test_aitl_json_written_to_temp_file(self) -> None:
        """AITL JSON is written to a temporary file that the renderer reads.

        The mock renderer captures the file contents during the call so
        we can verify them before the file is cleaned up.
        """
        captured_input_path: list[str] = []
        captured_content: list[str] = []

        def _capturing_render(request: Any, *args: Any, **kwargs: Any) -> Any:
            captured_input_path.append(request.input_path)
            with open(request.input_path, encoding="utf-8") as f:
                captured_content.append(f.read())
            return _make_renderer_result(output_path="exports/test.mp4")

        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer = MagicMock()
        renderer.render.side_effect = _capturing_render
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        engine.execute(request)

        renderer.render.assert_called_once()
        assert len(captured_input_path) == 1
        assert captured_input_path[0].endswith(".aitl.json")

        # Verify the file is a temp file (in system temp dir)
        import tempfile as _tf

        assert captured_input_path[0].startswith(_tf.gettempdir())

        # Verify content is valid AITL JSON
        data = json.loads(captured_content[0])
        assert "aitl_schema" in data

        # Verify the file is cleaned up after render
        assert not os.path.exists(captured_input_path[0])

    def test_renderer_success_attached_to_result(self) -> None:
        """WorkflowResult.renderer_result matches the renderer output."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer_result = _make_renderer_result(
            success=True,
            output_path="exports/output.mp4",
        )
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        result = engine.execute(request)

        assert result.renderer_result is renderer_result
        assert result.renderer_result.output_path == "exports/output.mp4"

    def test_renderer_failure_propagates(self) -> None:
        """Renderer exception propagates as WorkflowExecutionError."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer = _mock_renderer()
        renderer.render.side_effect = RuntimeError("Renderer crashed")
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)

        from docshort.workflow import WorkflowExecutionError

        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(request)

        assert "finalizing" in str(exc_info.value).lower() or exc_info.value.stage == "finalizing"

    def test_no_renderer_is_noop(self) -> None:
        """Without a renderer, finalizing stage returns None."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director)
        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED
        assert result.renderer_result is None
        assert WorkflowStage.FINALIZING in result.stages_completed

    def test_no_timeline_result_is_noop(self) -> None:
        """Without a timeline result, finalizing skips rendering."""
        request = _workflow_request()
        dr = MagicMock()
        dr.timeline_result = None
        dr.to_dict.return_value = {"generation_id": "gen-001", "status": "completed"}
        renderer_result = _make_renderer_result()
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED
        renderer.render.assert_not_called()
        assert result.renderer_result is None

    def test_no_director_result_is_noop(self) -> None:
        """Without a director result, finalizing skips rendering."""
        request = _workflow_request()
        director = _mock_ai_director(result=None)
        renderer = _mock_renderer()

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED
        renderer.render.assert_not_called()
        assert result.renderer_result is None

    def test_renderer_invoked_during_resume(self) -> None:
        """Renderer is invoked when resuming at FINALIZING stage."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer_result = _make_renderer_result(output_path="exports/resume.mp4")
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)

        # Build a checkpoint at AI_DIRECTOR (pre-finalizing)
        from docshort.workflow import WorkflowCheckpoint, WorkflowStageSummary

        checkpoint = WorkflowCheckpoint(
            workflow_id="resume-test",
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=75.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=10.0,
                ),
            ),
            director_result=dr,
            data={"request": request.to_dict()},
        )

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.COMPLETED
        renderer.render.assert_called_once()
        assert result.renderer_result is renderer_result

    def test_renderer_result_in_to_dict(self) -> None:
        """Renderer result is serialized in WorkflowResult.to_dict()."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer_result = _make_renderer_result(
            success=True,
            output_path="exports/serialized.mp4",
        )
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        result = engine.execute(request)

        d = result.to_dict()
        assert "renderer_result" in d
        assert d["renderer_result"]["success"] is True
        assert d["renderer_result"]["output_path"] == "exports/serialized.mp4"

    def test_workflow_result_roundtrip_with_renderer(self) -> None:
        """WorkflowResult with renderer_result survives to_dict/from_dict."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer_result = _make_renderer_result(
            success=True,
            output_path="exports/roundtrip.mp4",
        )
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        result = engine.execute(request)

        restored = WorkflowResult.from_dict(result.to_dict())
        assert restored.status == result.status
        assert restored.renderer_result is not None
        assert restored.renderer_result["success"] is True
        assert restored.renderer_result["output_path"] == "exports/roundtrip.mp4"

    def test_renderer_directory_created(self) -> None:
        """The exports/ output directory is created when missing."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer_result = _make_renderer_result(output_path="exports/created_test.mp4")
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)

        # Remove exports dir if it exists
        import shutil

        exports_dir = Path.cwd() / "exports"
        if exports_dir.exists():
            shutil.rmtree(exports_dir)

        try:
            result = engine.execute(request)
            assert result.status == WorkflowStatus.COMPLETED
            # The directory should have been created
            renderer.render.assert_called_once()
            call_args = renderer.render.call_args[0]
            render_request = call_args[0]
            output_dir = Path(render_request.output_path).parent
            assert output_dir.exists()
        finally:
            if exports_dir.exists():
                shutil.rmtree(exports_dir)

    def test_renderer_engine_property(self) -> None:
        """WorkflowEngine.renderer property returns injected renderer."""
        renderer = _mock_renderer()
        engine = WorkflowEngine(
            ai_director=_mock_ai_director(),
            renderer=renderer,
        )
        assert engine.renderer is renderer

    def test_renderer_defaults_to_none(self) -> None:
        """WorkflowEngine.renderer defaults to None."""
        engine = WorkflowEngine(ai_director=_mock_ai_director())
        assert engine.renderer is None

    def test_progress_callback_reaches_finalizing(self) -> None:
        """Progress callback sees FINALIZING stage with renderer."""
        request = _workflow_request()
        dr = _make_director_result_with_timeline()
        renderer_result = _make_renderer_result(output_path="exports/progress.mp4")
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)

        from docshort.workflow import WorkflowProgress

        updates: list[WorkflowProgress] = []

        def on_progress(p: WorkflowProgress) -> None:
            updates.append(p)

        engine.execute(request, progress_callback=on_progress)

        stages_seen = [p.stage for p in updates]
        assert WorkflowStage.FINALIZING in stages_seen
        assert WorkflowStage.COMPLETE in stages_seen


class TestWorkflowResultRendererField:
    """Verify renderer_result field on WorkflowResult."""

    def test_renderer_result_default_none(self) -> None:
        """WorkflowResult.renderer_result defaults to None."""
        result = WorkflowResult(request=_workflow_request())
        assert result.renderer_result is None

    def test_renderer_result_can_be_set(self) -> None:
        """WorkflowResult.renderer_result can be explicitly set."""
        renderer_result = _make_renderer_result()
        result = WorkflowResult(
            request=_workflow_request(),
            renderer_result=renderer_result,
        )
        assert result.renderer_result is renderer_result

    def test_renderer_result_in_to_dict_when_set(self) -> None:
        """to_dict includes renderer_result when not None."""
        renderer_result = _make_renderer_result(success=True)
        result = WorkflowResult(
            request=_workflow_request(),
            renderer_result=renderer_result,
        )
        d = result.to_dict()
        assert "renderer_result" in d
        assert d["renderer_result"]["success"] is True

    def test_renderer_result_omitted_when_none(self) -> None:
        """to_dict omits renderer_result when None."""
        result = WorkflowResult(request=_workflow_request())
        d = result.to_dict()
        assert "renderer_result" not in d
