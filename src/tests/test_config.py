"""Comprehensive tests for the configuration system."""

import json
import os
import tempfile
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError as PydanticValidationError

from docshort.config import (
    AIConfig,
    AssetConfig,
    CacheConfig,
    Config,
    ConfigError,
    ConfigFileNotFoundError,
    ConfigManager,
    ConfigMergeError,
    ConfigParseError,
    ConfigValidationError,
    LoggingConfig,
    ProjectConfig,
    RenderConfig,
    load_config_file,
    load_env_overrides,
    merge_dicts,
    validate_and_build,
    validate_partial,
)


# ============================================================
# Model unit tests
# ============================================================


class TestProjectConfig:
    def test_defaults(self) -> None:
        cfg = ProjectConfig()
        assert cfg.duration == 120
        assert cfg.default_tone == "educational"
        assert cfg.output_dir == "./output"

    def test_valid_tone(self) -> None:
        for tone in ("educational", "cinematic", "archival", "fast-paced", "minimalist"):
            cfg = ProjectConfig(default_tone=tone)
            assert cfg.default_tone == tone

    def test_invalid_tone(self) -> None:
        with pytest.raises(Exception):
            ProjectConfig(default_tone="illegal-tone")

    def test_duration_bounds(self) -> None:
        with pytest.raises(Exception):
            ProjectConfig(duration=5)
        with pytest.raises(Exception):
            ProjectConfig(duration=4000)

    def test_duration_edge(self) -> None:
        assert ProjectConfig(duration=15).duration == 15
        assert ProjectConfig(duration=3600).duration == 3600


class TestRenderConfig:
    def test_defaults(self) -> None:
        cfg = RenderConfig()
        assert cfg.fps == 24
        assert cfg.resolution.width == 1920
        assert cfg.resolution.height == 1080

    def test_valid_fps_values(self) -> None:
        for fps in (24, 25, 30, 48, 50, 60):
            assert RenderConfig(fps=fps).fps == fps

    def test_invalid_fps(self) -> None:
        with pytest.raises(Exception):
            RenderConfig(fps=29)

    def test_resolution_must_be_even(self) -> None:
        with pytest.raises(Exception):
            RenderConfig(resolution={"width": 1921, "height": 1080})
        with pytest.raises(Exception):
            RenderConfig(resolution={"width": 1920, "height": 1081})

    def test_codec_validation(self) -> None:
        with pytest.raises(Exception):
            RenderConfig(video_codec="vp9")
        with pytest.raises(Exception):
            RenderConfig(audio_codec="wma")

    def test_quality_validation(self) -> None:
        for q in ("draft", "low", "medium", "high", "production"):
            assert RenderConfig(quality=q).quality == q
        with pytest.raises(Exception):
            RenderConfig(quality="ultra")


class TestAIConfig:
    def test_defaults(self) -> None:
        cfg = AIConfig()
        assert cfg.model == "grok-1"
        assert cfg.max_retries == 3
        assert cfg.timeout_seconds == 60

    def test_retries_bounds(self) -> None:
        with pytest.raises(Exception):
            AIConfig(max_retries=-1)
        with pytest.raises(Exception):
            AIConfig(max_retries=11)

    def test_timeout_bounds(self) -> None:
        with pytest.raises(Exception):
            AIConfig(timeout_seconds=1)
        with pytest.raises(Exception):
            AIConfig(timeout_seconds=301)


class TestAssetConfig:
    def test_defaults(self) -> None:
        cfg = AssetConfig()
        assert "pexels" in cfg.stock_sources
        assert cfg.fallback_to_sd is True

    def test_resolution(self) -> None:
        cfg = AssetConfig(max_resolution={"width": 640, "height": 480})
        assert cfg.max_resolution.width == 640
        assert cfg.max_resolution.height == 480


class TestLoggingConfig:
    def test_defaults(self) -> None:
        cfg = LoggingConfig()
        assert cfg.level == "INFO"

    def test_level_case_insensitive(self) -> None:
        assert LoggingConfig(level="debug").level == "DEBUG"
        assert LoggingConfig(level="Debug").level == "DEBUG"

    def test_invalid_level(self) -> None:
        with pytest.raises(Exception):
            LoggingConfig(level="TRACE")


class TestCacheConfig:
    def test_defaults(self) -> None:
        cfg = CacheConfig()
        assert cfg.max_disk_size_mb == 1024

    def test_bounds(self) -> None:
        with pytest.raises(Exception):
            CacheConfig(max_disk_size_mb=10)
        with pytest.raises(Exception):
            CacheConfig(max_disk_size_mb=200_000)

    def test_in_memory_bounds(self) -> None:
        with pytest.raises(Exception):
            CacheConfig(in_memory_max_items=0)
        with pytest.raises(Exception):
            CacheConfig(in_memory_max_items=100_000)


# ============================================================
# Config (root) model tests
# ============================================================


class TestRootConfig:
    def test_defaults(self) -> None:
        cfg = Config()
        assert cfg.project.duration == 120
        assert cfg.render.fps == 24

    def test_frozen(self) -> None:
        cfg = Config()
        with pytest.raises(PydanticValidationError):
            cfg.project = ProjectConfig()  # type: ignore[misc]

    def test_build_from_dict(self) -> None:
        raw = {
            "project": {"duration": 60, "default_tone": "cinematic"},
            "render": {"fps": 30, "resolution": {"width": 1280, "height": 720}},
        }
        cfg = Config.model_validate(raw)
        assert cfg.project.duration == 60
        assert cfg.render.fps == 30
        assert cfg.render.resolution.width == 1280

    def test_nested_validation_bubbles(self) -> None:
        raw = {"render": {"fps": 29}}
        with pytest.raises(Exception):
            validate_and_build(raw)


# ============================================================
# Loader tests
# ============================================================


class TestLoader:
    def test_load_yaml(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            yaml.dump({"project": {"duration": 30}}, f)
            path = f.name
        try:
            result = load_config_file(path)
            assert result["project"]["duration"] == 30
        finally:
            Path(path).unlink(missing_ok=True)

    def test_load_json(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump({"project": {"duration": 45}}, f)
            path = f.name
        try:
            result = load_config_file(path)
            assert result["project"]["duration"] == 45
        finally:
            Path(path).unlink(missing_ok=True)

    def test_file_not_found(self) -> None:
        with pytest.raises(ConfigFileNotFoundError):
            load_config_file("/nonexistent/path/config.yaml")

    def test_unsupported_extension(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".toml", delete=False, encoding="utf-8"
        ) as f:
            f.write("[project]\nduration = 30")
            path = f.name
        try:
            with pytest.raises(ConfigParseError):
                load_config_file(path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_invalid_yaml(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write(": invalid yaml ::")
            path = f.name
        try:
            with pytest.raises(ConfigParseError):
                load_config_file(path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_invalid_json(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            f.write("not json at all")
            path = f.name
        try:
            with pytest.raises(ConfigParseError):
                load_config_file(path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_non_mapping_root(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write("[1, 2, 3]")
            path = f.name
        try:
            with pytest.raises(ConfigParseError, match="mapping"):
                load_config_file(path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_directory_path(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            with pytest.raises(ConfigParseError, match="not a file"):
                load_config_file(d)


# ============================================================
# Merge tests
# ============================================================


class TestMerge:
    def test_scalar_override(self) -> None:
        base = {"project": {"duration": 120}}
        override = {"project": {"duration": 60}}
        merged = merge_dicts(base, override)
        assert merged["project"]["duration"] == 60

    def test_nested_merge(self) -> None:
        base = {"project": {"duration": 120, "default_tone": "educational"}}
        override = {"project": {"default_tone": "cinematic"}}
        merged = merge_dicts(base, override)
        assert merged["project"]["duration"] == 120
        assert merged["project"]["default_tone"] == "cinematic"

    def test_deep_nested(self) -> None:
        base = {"render": {"resolution": {"width": 1920, "height": 1080}}}
        override = {"render": {"resolution": {"height": 720}}}
        merged = merge_dicts(base, override)
        assert merged["render"]["resolution"]["width"] == 1920
        assert merged["render"]["resolution"]["height"] == 720

    def test_list_replaced(self) -> None:
        base = {"assets": {"stock_sources": ["pexels", "unsplash"]}}
        override = {"assets": {"stock_sources": ["sd"]}}
        merged = merge_dicts(base, override)
        assert merged["assets"]["stock_sources"] == ["sd"]

    def test_new_key_added(self) -> None:
        base: dict = {}
        override = {"new_key": "value"}
        merged = merge_dicts(base, override)
        assert merged["new_key"] == "value"

    def test_empty_overrides(self) -> None:
        base = {"project": {"duration": 120}}
        merged = merge_dicts(base, {})
        assert merged == base

    def test_empty_base(self) -> None:
        override = {"project": {"duration": 120}}
        merged = merge_dicts({}, override)
        assert merged == override


# ============================================================
# Validation tests
# ============================================================


class TestValidateAndBuild:
    def test_valid_minimal(self) -> None:
        cfg = validate_and_build({})
        assert isinstance(cfg, Config)
        assert cfg.project.duration == 120

    def test_invalid_fps(self) -> None:
        with pytest.raises(ConfigValidationError):
            validate_and_build({"render": {"fps": 29}})

    def test_invalid_tone(self) -> None:
        with pytest.raises(ConfigValidationError):
            validate_and_build({"project": {"default_tone": "unknown"}})

    def test_invalid_resolution_odd(self) -> None:
        with pytest.raises(ConfigValidationError):
            validate_and_build({"render": {"resolution": {"width": 1921, "height": 1080}}})

    def test_field_out_of_range(self) -> None:
        with pytest.raises(ConfigValidationError):
            validate_and_build({"project": {"duration": 5}})

    def test_validate_partial_passes(self) -> None:
        err = validate_partial({})
        assert err is None

    def test_validate_partial_fails(self) -> None:
        err = validate_partial({"render": {"fps": 29}})
        assert err is not None
        assert isinstance(err, ConfigValidationError)


# ============================================================
# Environment variable override tests
# ============================================================


class TestEnvironmentOverrides:
    def _set_env(self, key: str, value: str) -> None:
        os.environ[key] = value

    def _unset_env(self, key: str) -> None:
        os.environ.pop(key, None)

    def test_basic_override(self) -> None:
        self._set_env("DOCSHORT__PROJECT__DURATION", "60")
        try:
            overrides = load_env_overrides()
            assert overrides["project"]["duration"] == 60
        finally:
            self._unset_env("DOCSHORT__PROJECT__DURATION")

    def test_string_value(self) -> None:
        self._set_env("DOCSHORT__PROJECT__DEFAULT_TONE", "cinematic")
        try:
            overrides = load_env_overrides()
            assert overrides["project"]["default_tone"] == "cinematic"
        finally:
            self._unset_env("DOCSHORT__PROJECT__DEFAULT_TONE")

    def test_bool_coercion(self) -> None:
        self._set_env("DOCSHORT__ASSETS__FALLBACK_TO_SD", "false")
        try:
            overrides = load_env_overrides()
            assert overrides["assets"]["fallback_to_sd"] is False
        finally:
            self._unset_env("DOCSHORT__ASSETS__FALLBACK_TO_SD")

    def test_list_coercion(self) -> None:
        self._set_env("DOCSHORT__ASSETS__STOCK_SOURCES", '["pexels", "unsplash"]')
        try:
            overrides = load_env_overrides()
            assert overrides["assets"]["stock_sources"] == ["pexels", "unsplash"]
        finally:
            self._unset_env("DOCSHORT__ASSETS__STOCK_SOURCES")

    def test_env_ai_max_retries_coercion(self) -> None:
        self._set_env("DOCSHORT__AI__MAX_RETRIES", "5")
        try:
            overrides = load_env_overrides()
            assert overrides["ai"]["max_retries"] == 5
            assert isinstance(overrides["ai"]["max_retries"], int)
        finally:
            self._unset_env("DOCSHORT__AI__MAX_RETRIES")

    def test_ignores_non_prefixed(self) -> None:
        self._set_env("MY_VAR", "value")
        try:
            overrides = load_env_overrides()
            assert "my_var" not in overrides
        finally:
            self._unset_env("MY_VAR")

    def test_ignores_empty_value(self) -> None:
        self._set_env("DOCSHORT__PROJECT__DURATION", "")
        try:
            overrides = load_env_overrides()
            assert "duration" not in overrides.get("project", {})
        finally:
            self._unset_env("DOCSHORT__PROJECT__DURATION")


# ============================================================
# Integration: ConfigManager
# ============================================================


class TestConfigManager:
    def test_load_defaults_only(self) -> None:
        mgr = ConfigManager()
        cfg = mgr.load()
        assert isinstance(cfg, Config)
        assert cfg.project.duration == 120
        assert cfg.render.fps == 24

    def test_access_before_load(self) -> None:
        mgr = ConfigManager()
        with pytest.raises(RuntimeError):
            _ = mgr.config

    def test_with_user_config_yaml(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            yaml.dump({"project": {"duration": 30}}, f)
            path = f.name
        try:
            mgr = ConfigManager()
            cfg = mgr.load(user_config_path=path)
            assert cfg.project.duration == 30
        finally:
            Path(path).unlink(missing_ok=True)

    def test_with_user_config_json(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump({"project": {"duration": 45}}, f)
            path = f.name
        try:
            mgr = ConfigManager()
            cfg = mgr.load(user_config_path=path)
            assert cfg.project.duration == 45
        finally:
            Path(path).unlink(missing_ok=True)

    def test_cli_overrides(self) -> None:
        mgr = ConfigManager()
        cfg = mgr.load(cli_overrides={"project": {"duration": 90}})
        assert cfg.project.duration == 90

    def test_runtime_overrides_highest(self) -> None:
        mgr = ConfigManager()
        cfg = mgr.load(
            cli_overrides={"project": {"duration": 90}},
            runtime_overrides={"project": {"duration": 30}},
        )
        assert cfg.project.duration == 30

    def test_env_overrides(self) -> None:
        os.environ["DOCSHORT__PROJECT__DURATION"] = "15"
        try:
            mgr = ConfigManager()
            cfg = mgr.load()
            assert cfg.project.duration == 15
        finally:
            os.environ.pop("DOCSHORT__PROJECT__DURATION", None)

    def test_precedence_order(self) -> None:
        """Verify: defaults < user < env < cli < runtime."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            yaml.dump({"project": {"duration": 60}}, f)
            path = f.name
        try:
            os.environ["DOCSHORT__PROJECT__DURATION"] = "30"
            try:
                mgr = ConfigManager()
                cfg = mgr.load(
                    user_config_path=path,
                    cli_overrides={"project": {"duration": 15}},
                )
                assert cfg.project.duration == 15
            finally:
                os.environ.pop("DOCSHORT__PROJECT__DURATION", None)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_user_config_not_found(self) -> None:
        mgr = ConfigManager()
        with pytest.raises(ConfigFileNotFoundError):
            mgr.load(user_config_path="/nonexistent/config.yaml")

    def test_invalid_user_config(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write("invalid: [")
            path = f.name
        try:
            mgr = ConfigManager()
            with pytest.raises(ConfigParseError):
                mgr.load(user_config_path=path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_validation_error_in_cli(self) -> None:
        mgr = ConfigManager()
        with pytest.raises(ConfigValidationError):
            mgr.load(cli_overrides={"render": {"fps": 29}})


# ============================================================
# Error message tests
# ============================================================


class TestErrorMessages:
    def test_file_not_found_message(self) -> None:
        try:
            load_config_file("/missing.yaml")
        except ConfigFileNotFoundError as exc:
            assert "not found" in str(exc).lower()
            assert exc.path is not None

    def test_validation_error_has_field(self) -> None:
        try:
            validate_and_build({"render": {"fps": 29}})
        except ConfigValidationError as exc:
            assert exc.field is not None

    def test_config_file_not_found_has_path(self) -> None:
        try:
            load_config_file("/nonexistent.yaml")
        except ConfigFileNotFoundError as exc:
            assert "nonexistent.yaml" in exc.path


# ============================================================
# Edge case tests
# ============================================================


class TestEdgeCases:
    def test_extra_fields_ignored(self) -> None:
        """Unknown fields should be silently ignored (Pydantic default)."""
        cfg = Config.model_validate({"unknown_field": "value"})  # type: ignore[typeddict-unknown-key]
        assert isinstance(cfg, Config)

    def test_partial_override(self) -> None:
        """Override only one field in a nested section."""
        raw = {"project": {"duration": 60}}
        cfg = Config.model_validate(raw)
        assert cfg.project.duration == 60
        assert cfg.project.default_tone == "educational"

    def test_empty_cli_overrides(self) -> None:
        mgr = ConfigManager()
        cfg = mgr.load(cli_overrides={})
        assert cfg.project.duration == 120

    def test_none_config_path(self) -> None:
        mgr = ConfigManager()
        cfg = mgr.load(user_config_path=None)
        assert isinstance(cfg, Config)

    def test_boolean_env_true_variants(self) -> None:
        for val in ("true", "True", "1", "yes"):
            os.environ["DOCSHORT__ASSETS__FALLBACK_TO_SD"] = val
            try:
                overrides = load_env_overrides()
                assert overrides["assets"]["fallback_to_sd"] is True, f"Failed for {val}"
            finally:
                os.environ.pop("DOCSHORT__ASSETS__FALLBACK_TO_SD", None)

    def test_boolean_env_false_variants(self) -> None:
        for val in ("false", "False", "0", "no"):
            os.environ["DOCSHORT__ASSETS__FALLBACK_TO_SD"] = val
            try:
                overrides = load_env_overrides()
                assert overrides["assets"]["fallback_to_sd"] is False, f"Failed for {val}"
            finally:
                os.environ.pop("DOCSHORT__ASSETS__FALLBACK_TO_SD", None)


class TestReload:
    def test_reload_without_load_raises_runtime_error(self) -> None:
        mgr = ConfigManager()
        with pytest.raises(RuntimeError) as exc_info:
            mgr.reload()
        assert "Configuration not loaded" in str(exc_info.value)

    def test_reload_preserves_load_parameters(self) -> None:
        mgr = ConfigManager()
        cli_overrides = {"project": {"duration": 45}}
        cfg = mgr.load(cli_overrides=cli_overrides)
        assert cfg.project.duration == 45

        # Perform reload
        reloaded_cfg = mgr.reload()
        assert reloaded_cfg.project.duration == 45
        assert reloaded_cfg is not cfg  # Reload creates a new instance

