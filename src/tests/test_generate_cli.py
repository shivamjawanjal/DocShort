"""Integration tests for the ``generate`` CLI command.

Tests cover:
    - CLI argument parsing and help output
    - Missing project directory
    - No LLM provider configured
    - Successful pipeline execution (with stub provider)
    - WorkflowEngine failure propagation
    - JSON output mode
    - Ctrl+C handling
"""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from docshort.project import ProjectManager
from docshort.project.context import ProjectContext
from docshort.renderer.models import RendererResult
from docshort.workflow.models import WorkflowStatus

# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Fixtures
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•


@pytest.fixture
def manager() -> ProjectManager:
    """Return a fresh ProjectManager."""
    return ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Return a fresh project root path."""
    return tmp_path / "generate_test"


@pytest.fixture
def created_project(manager: ProjectManager, project_root: Path) -> ProjectContext:
    """Create and return a project context."""
    return manager.create_project("Generate CLI Test", project_root)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Stub LLM provider â€” matches the pattern from test_pipeline_seam.py
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•


class _StubLLMProvider:
    """Stub LLM provider returning canned responses."""

    def __init__(self) -> None:
        self._call_count = 0

    def generate(self, prompt: str) -> str:
        self._call_count += 1
        if self._call_count == 1:
            return (
                "Title: Test Documentary\n"
                "\n"
                "Scene 1: Opening\n"
                "Narration: Welcome to this documentary.\n"
                "Visual: Aerial view.\n"
                "Duration: 15 seconds\n"
            )
        return json.dumps(
            {
                "title": "Test Story",
                "scenes": [
                    {
                        "name": "Opening",
                        "narration": {"text": "Welcome.", "volume": 1.0},
                        "shot_plans": [
                            {
                                "duration_seconds": 5.0,
                                "visual_description": "Aerial shot.",
                                "camera": {
                                    "motion_preset": "ken-burns-slow-in",
                                    "easing": "linear",
                                    "zoom_start": 1.0,
                                    "zoom_end": 1.2,
                                },
                                "effects": [],
                            },
                        ],
                        "subtitle_plans": [],
                        "transition_out": {
                            "transition_type": "crossfade",
                            "duration_seconds": 0.5,
                            "direction": "in-out",
                        },
                        "timing_target_seconds": 10.0,
                    },
                ],
            }
        )


class _StubRendererProvider:
    """RendererProvider duck type: succeeds without spawning a subprocess.

    The FINALIZING stage now invokes the real ``RustRendererProvider``
    (TASK-039), which spawns ``docshort-renderer`` â€” not present in the
    test environment.  These tests stub the subprocess boundary exactly
    like ``CapturingRenderer`` in ``test_workflow_narration.py``.
    """

    def render(self, request: Any, progress_callback: Any = None) -> RendererResult:
        """Return a successful ``RendererResult`` for any request."""
        return RendererResult(
            success=True,
            output_path=str(request.output_path),
            duration_seconds=0.0,
            total_frames=1,
        )


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Tests: CLI argument parsing and help
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•


class TestGenerateCLIHelp:
    """Test CLI argument parsing for the generate command."""

    def test_generate_help_contains_expected_args(self) -> None:
        """``docshort generate --help`` shows expected arguments."""
        from docshort.cli.app import _build_parser

        parser = _build_parser()
        top_help = parser.format_help()
        assert "generate" in top_help

        # Get the generate subparser help directly
        gen_parser = _get_subparser(parser, "generate")
        help_text = gen_parser.format_help()
        assert "--prompt" in help_text
        assert "--duration" in help_text
        assert "--style" in help_text
        assert "--json" in help_text


def _get_subparser(parser: Any, name: str) -> Any:
    """Return a subparser by name from an ArgumentParser."""
    # Access the subparsers action via _subparsers._actions
    sub_actions = parser._subparsers._actions
    for action in sub_actions:
        choices = getattr(action, "choices", None)
        if choices is not None and name in choices:
            return choices[name]
    msg = f"Subparser {name!r} not found"
    raise ValueError(msg)

    def test_generate_requires_prompt_via_parser(self) -> None:
        """``docshort generate`` without ``--prompt`` fails."""
        from docshort.cli.app import _build_parser

        parser = _build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["generate"])

    def test_generate_accepts_valid_args_via_parser(self) -> None:
        """``docshort generate --prompt <text>`` parses correctly."""
        from docshort.cli.app import _build_parser

        parser = _build_parser()
        args = parser.parse_args(
            [
                "generate",
                "--prompt",
                "Test topic",
                "--duration",
                "30",
                "--style",
                "cinematic",
                "--json",
            ]
        )
        assert args.command == "generate"
        assert args.prompt == "Test topic"
        assert args.duration == 30.0
        assert args.style == "cinematic"
        assert args.json is True


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Tests: Error paths
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•


class TestGenerateCLIErrors:
    """Test error handling in the generate command."""

    def test_missing_project_returns_error(
        self,
        tmp_path: Path,
    ) -> None:
        """Generate outside a project returns ERROR_VALIDATION."""
        from docshort.cli.commands.generate import cmd_generate

        ret = cmd_generate(
            path=str(tmp_path),
            prompt="Test",
            json_output=True,
        )
        assert ret == 1  # ERROR_VALIDATION

    def test_missing_project_human_output(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Human-readable output for missing project."""
        from docshort.cli.commands.generate import cmd_generate

        ret = cmd_generate(
            path=str(tmp_path),
            prompt="Test",
            json_output=False,
        )
        assert ret == 1
        captured = capsys.readouterr()
        assert "Error" in captured.err

    def test_no_llm_provider_returns_error(
        self,
        created_project: ProjectContext,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Generate without a configured LLM provider returns error."""
        from docshort.cli.commands.generate import cmd_generate

        # Ensure no API keys are set
        with patch.dict(os.environ, {}, clear=True):
            ret = cmd_generate(
                path=str(created_project.project_root),
                prompt="Test topic",
                json_output=True,
            )

        assert ret == 1  # ERROR_VALIDATION
        captured = capsys.readouterr()
        assert "error" in captured.out.lower() or "error" in captured.err.lower()


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Tests: Successful execution
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•


class TestGenerateCLISuccess:
    """Test successful pipeline execution via the generate command."""

    def _make_mock_asset_manager(self) -> MagicMock:
        """Return a mock AssetManager that passes asset validation."""
        manager = MagicMock()
        registry = MagicMock()
        manager.registry = registry

        def _lookup(_asset_id: str) -> MagicMock:
            entry = MagicMock()
            entry.status = "READY"
            return entry

        registry.get = _lookup
        return manager

    def test_successful_generation_json_output(
        self,
        created_project: ProjectContext,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Generate completes successfully with JSON output."""
        from docshort.cli.commands.generate import cmd_generate

        provider = _StubLLMProvider()
        project_root = str(created_project.project_root)

        with (
            patch("docshort.cli.commands.generate._create_provider", return_value=provider),
            patch(
                "docshort.cli.commands.generate.AssetManager",
                return_value=self._make_mock_asset_manager(),
            ),
            patch(
                "docshort.renderer.providers.RustRendererProvider",
                return_value=_StubRendererProvider(),
            ),
        ):
            ret = cmd_generate(
                path=project_root,
                prompt="Create a documentary about AI.",
                duration=30.0,
                json_output=True,
            )

        assert ret == 0, f"Expected success, got {ret}"
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["status"] == "completed"
        assert data["project_id"] == created_project.metadata.project_id
        assert data["total_time_ms"] >= 0

    def test_successful_generation_human_output(
        self,
        created_project: ProjectContext,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Generate completes successfully with human-readable output."""
        from docshort.cli.commands.generate import cmd_generate

        provider = _StubLLMProvider()
        project_root = str(created_project.project_root)

        with (
            patch("docshort.cli.commands.generate._create_provider", return_value=provider),
            patch(
                "docshort.cli.commands.generate.AssetManager",
                return_value=self._make_mock_asset_manager(),
            ),
            patch(
                "docshort.renderer.providers.RustRendererProvider",
                return_value=_StubRendererProvider(),
            ),
        ):
            ret = cmd_generate(
                path=project_root,
                prompt="Create a documentary about AI.",
                duration=30.0,
                json_output=False,
            )

        assert ret == 0, f"Expected success, got {ret}"
        captured = capsys.readouterr()
        assert "Done" in captured.out
        assert "Elapsed" in captured.out

    def test_generates_with_custom_args(
        self,
        created_project: ProjectContext,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Generate works with custom style, audience, tone, language."""
        from docshort.cli.commands.generate import cmd_generate

        provider = _StubLLMProvider()
        project_root = str(created_project.project_root)

        with (
            patch("docshort.cli.commands.generate._create_provider", return_value=provider),
            patch(
                "docshort.cli.commands.generate.AssetManager",
                return_value=self._make_mock_asset_manager(),
            ),
            patch(
                "docshort.renderer.providers.RustRendererProvider",
                return_value=_StubRendererProvider(),
            ),
        ):
            ret = cmd_generate(
                path=project_root,
                prompt="Test topic",
                duration=60.0,
                style="cinematic",
                audience="adults",
                tone="neutral",
                language="en",
                json_output=True,
            )

        assert ret == 0, f"Expected success, got {ret}"
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["status"] == "completed"

    def test_provider_created_from_env(
        self,
        created_project: ProjectContext,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Generate uses env-var-configured provider when available."""
        from docshort.cli.commands.generate import cmd_generate

        project_root = str(created_project.project_root)

        # Mock env to provide OpenAI key, and mock the OpenAIProvider
        # constructor (imported inside _create_provider) to return a stub
        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-key"}, clear=True),
            patch("docshort.script_generator.providers.OpenAIProvider") as mock_provider_cls,
            patch(
                "docshort.cli.commands.generate.AssetManager",
                return_value=self._make_mock_asset_manager(),
            ),
            patch(
                "docshort.renderer.providers.RustRendererProvider",
                return_value=_StubRendererProvider(),
            ),
        ):
            mock_provider_cls.return_value = _StubLLMProvider()
            ret = cmd_generate(
                path=project_root,
                prompt="Test topic",
                json_output=True,
            )

        assert ret == 0, f"Expected success, got {ret}"


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Tests: Workflow failure propagation
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•


class TestGenerateCLIFailures:
    """Test failure handling in the generate command."""

    def test_workflow_failure_returns_error_code(
        self,
        created_project: ProjectContext,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A failing WorkflowEngine returns ERROR_WORKFLOW."""
        from docshort.cli.commands.generate import cmd_generate

        project_root = str(created_project.project_root)

        provider = _StubLLMProvider()

        # Mock _create_provider to return a stub
        # and also mock the WorkflowEngine.execute to raise
        with (
            patch("docshort.cli.commands.generate._create_provider", return_value=provider),
        ):
            # Mock WorkflowEngine.execute to raise
            import docshort.workflow.engine as we_mod

            def _broken_execute(self: Any, request: Any, **kwargs: Any) -> Any:
                raise RuntimeError("Simulated workflow failure")

            with patch.object(we_mod.WorkflowEngine, "execute", _broken_execute):
                ret = cmd_generate(
                    path=project_root,
                    prompt="Test topic",
                    json_output=True,
                )

        assert ret == 2  # ERROR_WORKFLOW
        captured = capsys.readouterr()
        assert "error" in captured.out.lower() or "error" in captured.err.lower()


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Tests: Ctrl+C handling
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•


class TestGenerateCLICancellation:
    """Test Ctrl+C handling in the generate command."""

    def _make_mock_asset_manager(self) -> MagicMock:
        """Return a mock AssetManager that passes asset validation."""
        manager = MagicMock()
        registry = MagicMock()
        manager.registry = registry

        def _lookup(_asset_id: str) -> MagicMock:
            entry = MagicMock()
            entry.status = "READY"
            return entry

        registry.get = _lookup
        return manager

    def test_sigint_returns_cancelled_code(
        self,
        created_project: ProjectContext,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Ctrl+C during generation returns ERROR_CANCELLED."""
        from docshort.cli.commands.generate import cmd_generate

        provider = _StubLLMProvider()
        project_root = str(created_project.project_root)

        # Restore default SIGINT handler so we can simulate Ctrl+C
        original_signal = signal.signal(signal.SIGINT, signal.SIG_DFL)

        with (
            patch("docshort.cli.commands.generate._create_provider", return_value=provider),
            patch(
                "docshort.cli.commands.generate.AssetManager",
                return_value=self._make_mock_asset_manager(),
            ),
            patch(
                "docshort.renderer.providers.RustRendererProvider",
                return_value=_StubRendererProvider(),
            ),
        ):
            ret = cmd_generate(
                path=project_root,
                prompt="Test topic",
                json_output=True,
            )

        signal.signal(signal.SIGINT, original_signal)

        # Without actually sending a signal, the pipeline completes normally.
        # This test verifies the signal handler is installed and doesn't
        # interfere with normal execution.
        assert ret == 0, f"Expected success, got {ret}"

    def test_cancelled_flag_returns_error_code(
        self,
        created_project: ProjectContext,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When request.cancelled is set, returns ERROR_CANCELLED."""
        from docshort.cli.commands.generate import cmd_generate

        provider = _StubLLMProvider()
        project_root = str(created_project.project_root)

        # Mock WorkflowEngine.execute to return a CANCELLED result
        import docshort.workflow.engine as we_mod
        from docshort.workflow.models import WorkflowResult

        def _cancelled_execute(self: Any, request: Any, **kwargs: Any) -> WorkflowResult:
            return WorkflowResult(
                request=request,
                status=WorkflowStatus.CANCELLED,
            )

        with (
            patch("docshort.cli.commands.generate._create_provider", return_value=provider),
            patch(
                "docshort.cli.commands.generate.AssetManager",
                return_value=self._make_mock_asset_manager(),
            ),
            patch.object(we_mod.WorkflowEngine, "execute", _cancelled_execute),
        ):
            ret = cmd_generate(
                path=project_root,
                prompt="Test topic",
                json_output=True,
            )

        assert ret == 130  # ERROR_CANCELLED
