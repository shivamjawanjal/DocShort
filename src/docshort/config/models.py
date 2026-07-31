"""Pydantic models for all configuration sections."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _Resolution(BaseModel):
    """Render resolution in pixels."""

    width: int = Field(ge=1, le=7680, description="Frame width in pixels")
    height: int = Field(ge=1, le=4320, description="Frame height in pixels")

    @field_validator("width", "height")
    @classmethod
    def _must_be_even(cls, v: int) -> int:
        if v % 2 != 0:
            raise ValueError(f"Must be an even number, got {v}")
        return v


class ProjectConfig(BaseModel):
    """Settings for the documentary project."""

    duration: int = Field(ge=15, le=3600, default=120, description="Target duration in seconds")
    default_tone: str = Field(default="educational", description="Default narrative tone")
    output_dir: str = Field(default="./output", description="Output directory for generated files")

    @field_validator("default_tone")
    @classmethod
    def _tone_must_be_valid(cls, v: str) -> str:
        allowed = {"educational", "cinematic", "archival", "fast-paced", "minimalist"}
        if v not in allowed:
            raise ValueError(f"Unknown tone '{v}'. Allowed: {', '.join(sorted(allowed))}")
        return v


class AIConfig(BaseModel):
    """Settings for AI / LLM integration."""

    model: str = Field(default="grok-1", description="AI model identifier")
    api_endpoint: str = Field(default="https://api.x.ai/v1", description="API endpoint URL")
    api_key: str | None = Field(default=None, description="API key (loaded from env by default)")
    max_retries: int = Field(ge=0, le=10, default=3, description="Maximum API retry attempts")
    timeout_seconds: int = Field(ge=5, le=300, default=60, description="Request timeout in seconds")


class _StockSourceConfig(BaseModel):
    """Configuration for a single stock media source."""

    enabled: bool = True
    api_key: str | None = None
    max_results: int = Field(default=5, ge=1, le=50)


class _StockSources(BaseModel):
    """Stock media source configurations."""

    pexels: _StockSourceConfig = Field(default_factory=lambda: _StockSourceConfig())
    unsplash: _StockSourceConfig = Field(default_factory=lambda: _StockSourceConfig())
    sd: _StockSourceConfig = Field(
        default_factory=lambda: _StockSourceConfig(enabled=False, max_results=2)
    )
    freesound: _StockSourceConfig = Field(default_factory=lambda: _StockSourceConfig(enabled=True))


class AssetSearchConfig(BaseModel):
    """Configuration for the multi-provider asset search service."""

    provider_priority: list[str] = Field(
        default=["pexels", "unsplash", "pixabay", "freesound", "ai_image"],
        description="Ordered list of provider names for search priority",
    )
    max_workers: int = Field(default=4, ge=1, le=16, description="Max concurrent provider searches")
    timeout_seconds: int = Field(
        default=30, ge=5, le=120, description="Per-provider search timeout"
    )
    max_assets: int = Field(
        default=50, ge=1, le=200, description="Max assets to return from a search"
    )
    cache_ttl_seconds: int = Field(
        default=300, ge=0, le=86400, description="TTL for cached search results (0 = no cache)"
    )
    ranking_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "keyword_relevance": 0.30,
            "resolution": 0.10,
            "aspect_ratio": 0.10,
            "orientation": 0.10,
            "duration": 0.10,
            "popularity": 0.10,
            "quality": 0.10,
            "freshness": 0.05,
            "license": 0.05,
        },
        description="Ranking weight configuration",
    )


class AssetConfig(BaseModel):
    """Settings for asset sourcing and management."""

    stock_sources: list[str] = Field(
        default=["pexels", "unsplash"],
        description="Ordered list of stock sources to query",
    )
    stock_source_config: _StockSources = Field(default_factory=_StockSources)
    max_resolution: _Resolution = Field(
        default_factory=lambda: _Resolution(width=1920, height=1080)
    )
    fallback_to_sd: bool = Field(
        default=True, description="Fall back to SD generation when stock returns nothing"
    )
    # ── TASK-011B: Asset Manager fields ────────────────────────────────
    supported_mime_types: list[str] = Field(
        default_factory=list,
        description=(
            "Whitelist of acceptable MIME types for registration. "
            "Empty list means all known types are accepted."
        ),
    )
    dedup_mode: str = Field(
        default="warn",
        description="Behavior on duplicate content hash detection: reject, warn, or reference",
    )
    max_file_size_mb: int = Field(
        default=500,
        ge=1,
        le=10240,
        description="Maximum file size in megabytes for allowed imports",
    )
    search: AssetSearchConfig = Field(default_factory=AssetSearchConfig)
    strict_mime_check: bool = Field(
        default=True,
        description=(
            "When True, unknown extensions are rejected; "
            "when False, classified as OTHER with a warning"
        ),
    )

    @field_validator("dedup_mode")
    @classmethod
    def _dedup_mode_must_be_valid(cls, v: str) -> str:
        allowed = {"reject", "warn", "reference"}
        if v not in allowed:
            raise ValueError(f"Invalid dedup_mode '{v}'. Allowed: {', '.join(sorted(allowed))}")
        return v


class RenderConfig(BaseModel):
    """Settings for video rendering."""

    fps: int = Field(default=24, description="Frames per second")
    resolution: _Resolution = Field(default_factory=lambda: _Resolution(width=1920, height=1080))
    video_codec: str = Field(default="h264", description="Video codec")
    audio_codec: str = Field(default="aac", description="Audio codec")
    quality: str = Field(default="high", description="Render quality preset")

    @field_validator("fps")
    @classmethod
    def _fps_must_be_valid(cls, v: int) -> int:
        allowed = {24, 25, 30, 48, 50, 60}
        if v not in allowed:
            raise ValueError(f"Invalid fps {v}. Allowed: {sorted(allowed)}")
        return v

    @field_validator("video_codec")
    @classmethod
    def _video_codec_must_be_valid(cls, v: str) -> str:
        allowed = {"h264", "h265", "hevc", "av1"}
        if v not in allowed:
            raise ValueError(f"Unknown video codec '{v}'. Allowed: {sorted(allowed)}")
        return v

    @field_validator("audio_codec")
    @classmethod
    def _audio_codec_must_be_valid(cls, v: str) -> str:
        allowed = {"aac", "mp3", "opus", "flac"}
        if v not in allowed:
            raise ValueError(f"Unknown audio codec '{v}'. Allowed: {sorted(allowed)}")
        return v

    @field_validator("quality")
    @classmethod
    def _quality_must_be_valid(cls, v: str) -> str:
        allowed = {"draft", "low", "medium", "high", "production"}
        if v not in allowed:
            raise ValueError(f"Unknown quality '{v}'. Allowed: {sorted(allowed)}")
        return v


class LoggingConfig(BaseModel):
    """Settings for logging."""

    level: str = Field(default="INFO", description="Log level")
    file: str = Field(default="docshort.log", description="Log file path")
    json_lines: bool = Field(default=True, description="Output JSON lines format")

    @field_validator("level")
    @classmethod
    def _level_must_be_valid(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "FATAL"}
        if v.upper() not in allowed:
            raise ValueError(f"Invalid log level '{v}'. Allowed: {sorted(allowed)}")
        return v.upper()


class CacheConfig(BaseModel):
    """Settings for caching."""

    max_disk_size_mb: int = Field(
        ge=50, le=100_000, default=1024, description="Max disk cache size in MB"
    )
    in_memory_max_items: int = Field(
        ge=1, le=10_000, default=100, description="Max in-memory cache items"
    )
    ttl_seconds: int = Field(ge=0, le=2_592_000, default=86_400, description="Cache TTL in seconds")


class Config(BaseModel):
    """Root configuration model for DocShort AI."""

    project: ProjectConfig = Field(default_factory=ProjectConfig)
    ai: AIConfig = Field(default_factory=AIConfig)
    assets: AssetConfig = Field(default_factory=AssetConfig)
    render: RenderConfig = Field(default_factory=RenderConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    cache: CacheConfig = Field(default_factory=CacheConfig)

    model_config = ConfigDict(frozen=True)
