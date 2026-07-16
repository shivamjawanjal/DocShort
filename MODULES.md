# DocShort AI — Module Specifications

**Version 1.0**  
**Date:** 2026-07-12  

---

This document specifies every module in the DocShort system. Each entry includes purpose, responsibilities, inputs, outputs, dependencies, public API, internal API, and future extensions.

---

## 1. CLI

**Language:** Python  
**Layer:** Foundation  

**Purpose:** Entry point for all user interaction. Parses commands, dispatches to the appropriate workflow.

**Responsibilities:**
- Parse CLI arguments (topic, duration, tone, config path, output path)
- Load configuration
- Initialize project manager
- Invoke the Workflow Engine for the requested command
- Display progress to stdout (progress bars, log tailing)

**Inputs:**
- CLI arguments from `sys.argv`

**Outputs:**
- Exit code 0 (success), 1 (user error), 2 (system error)

**Dependencies:** Configuration, Project Manager, Workflow Engine

**Public API:**
```
docushort generate --topic <str> [--duration <int>] [--tone <str>] [--config <path>] [--output <path>] [--verbose]
docushort validate --input <path>
docushort cache [clean|status|clear]
docushort version
```

**Internal API:**
```python
class DocShortApp:
    def generate(self, topic: str, duration: int, tone: str, config: Config) -> int
    def validate(self, input_path: Path) -> int
    def cache_status(self) -> dict
```

**Future Extensions:**
- `docushort serve` for HTTP API mode
- `docushort batch --csv <path>` for batch processing
- `docushort web` for launching a local GUI

---

## 2. Configuration

**Language:** Python  
**Layer:** Foundation  

**Purpose:** Load, merge, validate, and provide access to all configuration values.

**Source files:** `src/docshort/config/`
- `models.py` — Pydantic models (ProjectConfig, AIConfig, AssetConfig, RenderConfig, LoggingConfig, CacheConfig, Config)
- `exceptions.py` — ConfigError, ConfigFileNotFoundError, ConfigParseError, ConfigValidationError, ConfigMergeError, ConfigTypeError
- `defaults.py` — Loads packaged defaults.yaml via importlib.resources
- `loader.py` — YAML/JSON file loading with format detection; deep merge utility
- `schema.py` — Pydantic-based validation, partial validation, value coercion
- `environment.py` — DOCSHORT__ prefixed env var overrides with type coercion
- `manager.py` — ConfigManager with 6-layer precedence merging

**Responsibilities:**
- Load defaults from packaged `defaults.yaml`
- Load optional user config file (YAML/JSON)
- Load optional project-level config file
- Load `DOCSHORT__` prefixed environment variable overrides
- Merge CLI flag overrides
- Support runtime programmatic overrides
- Validate all values against typed Pydantic models
- Provide frozen, validated `Config` object to all downstream modules

**Inputs:**
- Packaged defaults.yaml (bundled)
- User config file path (optional, YAML/JSON)
- Project config file path (optional, YAML/JSON)
- Environment variables (DOCSHORT__AI__API_KEY)
- CLI overrides (dict)
- Runtime overrides (dict)

**Outputs:**
- Frozen `Config` instance (Pydantic BaseModel with `frozen=True`)

**Dependencies:** None

**Public API:**
```python
class ConfigManager:
    def load(
        self,
        user_config_path: Optional[str | Path] = None,
        project_config_path: Optional[str | Path] = None,
        cli_overrides: Optional[dict] = None,
        runtime_overrides: Optional[dict] = None,
    ) -> Config

    @property
    def config(self) -> Config

# Top-level convenience:
validate_and_build(raw: dict, source: str = "<unknown>") -> Config
validate_partial(raw: dict, source: str = "<unknown>") -> Optional[ConfigValidationError]
load_config_file(path: str | Path) -> dict
load_env_overrides() -> dict
merge_dicts(base: dict, override: dict) -> dict

# Model classes:
class Config(BaseModel, frozen=True)
    project: ProjectConfig
    ai: AIConfig
    assets: AssetConfig
    render: RenderConfig
    logging: LoggingConfig
    cache: CacheConfig

class ProjectConfig(BaseModel)
    duration: int = Field(ge=15, le=3600)
    default_tone: str  # educational, cinematic, archival, fast-paced, minimalist
    output_dir: str

class AIConfig(BaseModel)
    model: str
    api_endpoint: str
    api_key: Optional[str]
    max_retries: int = Field(ge=0, le=10)
    timeout_seconds: int = Field(ge=5, le=300)

class AssetConfig(BaseModel)
    stock_sources: list[str]
    max_resolution: _Resolution  # width/height, must be even
    fallback_to_sd: bool

class RenderConfig(BaseModel)
    fps: int  # 24, 25, 30, 48, 50, or 60
    resolution: _Resolution
    video_codec: str  # h264, h265, hevc, av1
    audio_codec: str  # aac, mp3, opus, flac
    quality: str  # draft, low, medium, high, production

class LoggingConfig(BaseModel)
    level: str  # DEBUG, INFO, WARNING, ERROR, FATAL
    file: str
    json_lines: bool

class CacheConfig(BaseModel)
    max_disk_size_mb: int = Field(ge=50, le=100_000)
    in_memory_max_items: int = Field(ge=1, le=10_000)
    ttl_seconds: int = Field(ge=0, le=2_592_000)
```

**Exception Hierarchy:**
```
ConfigError
├── ConfigFileNotFoundError  # Config file path does not exist
├── ConfigParseError         # YAML/JSON parse failure
├── ConfigValidationError    # Field validation failure
├── ConfigMergeError         # Layer merge failure
└── ConfigTypeError          # Type mismatch
```

**Configuration Precedence (low → high):**
1. Defaults (packaged defaults.yaml)
2. User config file (--config)
3. Project config file (docshort.yaml in project dir)
4. Environment variables (DOCSHORT__*)
5. CLI overrides
6. Runtime overrides

**Loading:**
```python
from docshort.config import ConfigManager

manager = ConfigManager()
config = manager.load(
    user_config_path="~/.docshort/config.yaml",
    cli_overrides={"project": {"duration": 60}},
)
print(config.project.duration)   # 60
print(config.render.fps)         # 24 (from defaults)
```

**Environment Variable Mapping:**
```
DOCSHORT__AI__API_KEY=sk-xxx       → config.ai.api_key = "sk-xxx"
DOCSHORT__RENDER__FPS=30           → config.render.fps = 30
DOCSHORT__ASSETS__FALLBACK_TO_SD=false → config.assets.fallback_to_sd = False
```

**Future Extensions:**
- Remote config loading (HTTP URL)
- Profile-based config sets
- Secret resolution (keychain/vault)
- Config reload without restart

---

## 3. Project Manager

**Language:** Python  
**Layer:** Foundation  

**Purpose:** Manage the lifecycle of a single generation run. Creates working directories, tracks artifacts, cleans up on failure.

**Responsibilities:**
- Create project working directory (`~/.docshort/projects/<id>/`)
- Maintain artifact manifest (every file produced during generation)
- Track all intermediate AITL files per stage
- Provide artifact paths to all modules
- Clean up on completion or failure

**Inputs:** Project ID (UUID auto-generated) or user-specified name

**Outputs:** Project directory structure, artifact manifest

**Dependencies:** Configuration

**Public API:**
```python
class ProjectManager:
    def create(self, name: str) -> Project
    def get_artifact_path(self, stage: str, filename: str) -> Path
    def list_artifacts(self) -> list[Artifact]
    def cleanup(self) -> None
```

**Internal API:**
```python
def _create_directory_structure(self, root: Path) -> None
def _write_manifest(self) -> None
```

**Future Extensions:**
- Resume from previous project (re-use artifacts)
- Export project as a portable archive
- Project diff between runs

---

## 4. Workflow Engine

**Language:** Python  
**Layer:** Orchestration  

**Purpose:** Execute the pipeline as a directed acyclic graph of stages. Manages stage ordering, parallelism, checkpoints, and error recovery.

**Responsibilities:**
- Load the stage graph definition
- Execute stages in dependency order
- Support checkpoint/resume (each stage writes AITL to disk)
- Handle stage failure with configurable retry
- Fire plugin hooks at stage boundaries
- Report progress

**Inputs:**
- Stage graph definition (YAML or code)
- Initial AITL document (seed)
- Config

**Outputs:**
- Final AITL document
- Stage manifest (each stage's output AITL path)

**Dependencies:** Configuration, AITL Validator, Plugin Manager

**Public API:**
```python
class WorkflowEngine:
    def run(self, topic: str, duration: int, tone: str, config: Config) -> Path
    def resume(self, project_id: str) -> Path
    def run_stage(self, stage_name: str, input_aitl: Path) -> Path
```

**Internal API:**
```python
class StageGraph:
    def topological_sort(self) -> list[Stage]
    def get_dependents(self, stage: str) -> list[Stage]

class Stage:
    name: str
    module: str
    function: str
    retries: int
    timeout_seconds: int
    checkpoint: bool
```

**Stage Graph (default):**
```
script_gen → scene_planner → narration_gen → asset_selection → timeline_gen → render
```

**Future Extensions:**
- Parallel stage execution (e.g., narration + asset selection)
- Custom stage graphs defined by templates
- Distributed execution via Celery

---

## 5. AI Director

**Language:** Python  
**Layer:** Intelligence  

**Purpose:** Coordinate all AI interactions. Manage LLM context window, enforce tone/style, route requests to correct model.

**Responsibilities:**
- Maintain conversation context across AI stages
- Enforce tone/style parameters (educational, cinematic, archival)
- Route to correct model (Grok API for MVP, local LLM in v0.4)
- Handle API rate limits and retries
- Provide prompt templates from `prompts/` directory

**Inputs:** Topic string, tone/style, duration, optional custom prompt

**Outputs:** LLM response (parsed into structured data)

**Dependencies:** Configuration, Cache

**Public API:**
```python
class AIDirector:
    def generate_script(self, topic: str, tone: str, duration: int) -> str
    def generate_visual_hints(self, scene_descriptions: list[str]) -> list[str]
    def select_music_tone(self, description: str) -> str
    def chat(self, prompt: str, system: str) -> str
```

**Internal API:**
```python
def _build_prompt(self, template_name: str, variables: dict) -> str
def _call_llm(self, prompt: str, system: str) -> str
def _handle_rate_limit(self, response: Response) -> str
```

**Future Extensions:**
- Local LLM support (v0.4 roadmap)
- Multi-model routing (GPT-4 for scripts, smaller model for hints)
- Fine-tuned documentary-specific models

---

## 6. Script Generator

**Language:** Python  
**Layer:** Intelligence  

**Purpose:** Generate a documentary-style script from a topic using the AI Director.

**Responsibilities:**
- Call AI Director with script generation prompt
- Parse LLM response into structured scene list
- Each scene must have: narration text, duration estimate, visual hint
- Validate script structure (minimum scenes, total duration within target)

**Inputs:** Topic string, target duration, tone

**Outputs:** AITL document with timeline skeleton (scenes + narration text + visual hints)

**Dependencies:** AI Director, AITL Validator

**Public API:**
```python
class ScriptGenerator:
    def generate(self, topic: str, duration: int, tone: str) -> dict
```

**Internal API:**
```python
def _parse_scenes(self, llm_output: str) -> list[Scene]
def _validate_duration(self, scenes: list[Scene], target: int) -> None
def _build_aitl_skeleton(self, scenes: list[Scene]) -> dict
```

**Future Extensions:**
- Multi-language script generation
- Fact-checking integration
- Citation embedding

---

## 7. Scene Planner

**Language:** Python  
**Layer:** Intelligence  

**Purpose:** Refine scenes with precise timing, visual assignments, and narrative flow.

**Responsibilities:**
- Assign exact timing to each scene based on narrated word count
- Generate visual search queries from scene descriptions
- Assign music segments and transitions between scenes
- Produce enriched AITL with timing and visual metadata

**Inputs:** AITL with scene skeletons (from Script Generator)

**Outputs:** AITL with timing, visual hints, transitions, music cues

**Dependencies:** AI Director, AITL Validator

**Public API:**
```python
class ScenePlanner:
    def plan(self, aitl: dict) -> dict
```

**Internal API:**
```python
def _compute_scene_timing(self, scenes: list, target_duration: int) -> list
def _generate_visual_queries(self, scenes: list) -> list
def _assign_transitions(self, scenes: list) -> list
def _plan_music_segments(self, scenes: list) -> list
```

**Future Extensions:**
- Dynamic pacing based on narration speed
- Act-based structural planning (3-act, 5-act)
- Branching narrative support

---

## 8. Asset Manager

**Language:** Python  
**Layer:** Intelligence  

**Purpose:** Source, download, cache, and register all media assets.

**Responsibilities:**
- For each scene visual hint: search stock sources (Pexels, Unsplash)
- Download images/video clips to asset cache
- If stock search returns no results: generate via Stable Diffusion
- Validate downloaded assets (dimensions, format, integrity)
- Register assets in AITL's `assets` section
- Generate `GeneratedAsset` entries for pipeline stages that will produce the asset

**Inputs:** AITL with visual hints per scene

**Outputs:** AITL with populated `assets` section (resolved file paths or generated references)

**Dependencies:** Configuration, Cache, AI Director (for SD prompts)

**Public API:**
```python
class AssetManager:
    def resolve_assets(self, aitl: dict) -> dict
    def search_image(self, query: str, count: int) -> list[AssetCandidate]
    def download_asset(self, url: str, checksum: str) -> Path
    def generate_image(self, prompt: str) -> Path
```

**Internal API:**
```python
def _match_query_to_source(self, hint: str) -> list[AssetCandidate]
def _select_best_candidate(self, candidates: list) -> AssetCandidate
def _validate_dimensions(self, path: Path) -> tuple[int, int]
def _compute_checksum(self, path: Path) -> str
```

**Future Extensions:**
- Video clip sourcing (Pexels video, Coverr)
- Audio/music sourcing (Freesound, Pixabay music)
- AI video generation (local video diffusion models)
- User-provided asset libraries

---

## 9. Timeline Generator

**Language:** Python  
**Layer:** Intelligence  

**Purpose:** Deterministic timeline assembly from structured planning data.

**Responsibilities:**
- Transform planning data into Timeline Engine objects
- Assemble scenes, tracks, and segments
- Calculate timeline timing using RationalTime arithmetic
- Insert transitions
- Validate generated timelines
- Produce generation reports and previews

**Inputs:** ProjectPlan, StoryPlan (frozen dataclasses)

**Outputs:** GenerationResult (Timeline + report + validation)

**Dependencies:** Timeline Engine, Asset Manager, Configuration, Logging

**Public API:**
```python
class TimelineGenerator:
    def __init__(self, asset_manager: AssetManager, config: Config) -> None: ...
    def generate(self, project_plan: ProjectPlan, story_plan: StoryPlan) -> GenerationResult: ...
    def validate_plan(self, project_plan: ProjectPlan, story_plan: StoryPlan) -> PlanningValidationResult: ...
    def estimate_duration(self, project_plan: ProjectPlan, story_plan: StoryPlan) -> RationalTime: ...
    def preview(self, project_plan: ProjectPlan, story_plan: StoryPlan) -> TimelinePreview: ...
    def generate_report(self, project_plan: ProjectPlan, story_plan: StoryPlan, result: GenerationResult) -> GenerationReport: ...
```

**Internal Components:**
```python
PlanningValidator    # Pre-generation validation (PG-001 to PG-014)
SceneAssembler       # Scene construction from ScenePlan
TrackAllocator       # Track allocation (video, audio, caption, effects); multi-effect types: drop-shadow, glow, color-grade, blur, chroma-key
SegmentFactory       # Segment creation (11 segment types); round-robin effect distribution
TimingCalculator     # RationalTime-based timing computation
TransitionPlanner    # Transition construction (16 AITL types)
TimelineBuilder      # Assembly orchestration (10-step pipeline)
ValidationAdapter    # Delegates to TimelineEngine.validate(mode="structural")
GenerationReporter   # Report and preview generation
```

**Future Extensions:**
- Incremental timeline generation
- Parallel scene generation
- Plugin-based planning adapters

---

## 10. AITL Validator

**Language:** Python  
**Layer:** Orchestration  

**Purpose:** Validate any AITL document against the schema and semantic rules.

**Responsibilities:**
- Validate JSON structure (required fields, types)
- Validate semantic rules (time ranges within parent, asset references exist)
- Validate render configuration
- Return list of errors (fatal) and warnings (non-fatal)
- Used by every module before accepting/producing AITL

**Inputs:** AITL document (dict or file path)

**Outputs:** Validation result (pass/fail + list of issues)

**Dependencies:** None (schema is self-contained)

**Public API:**
```python
class AITLValidator:
    def validate(self, aitl: dict) -> ValidationResult
    def validate_file(self, path: Path) -> ValidationResult
    def validate_asset_refs(self, aitl: dict) -> list[Issue]
    def validate_timing(self, aitl: dict) -> list[Issue]

@dataclass
class ValidationResult:
    valid: bool
    fatal_errors: list[Issue]
    warnings: list[Issue]

@dataclass
class Issue:
    severity: str  # "fatal" | "warning" | "info"
    path: str      # JSON path to the issue
    message: str
```

**Internal API:**
```python
def _check_schema(self, node: dict, schema: dict, path: str) -> list[Issue]
def _check_refs(self, assets: dict, timeline: dict) -> list[Issue]
def _check_timing(self, node: dict, parent_range: TimeRange, path: str) -> list[Issue]
```

**Future Extensions:**
- Schema generation from AITL_SPEC.md (spec-as-code)
- Custom validation rules from plugins
- Performance validation (estimated render time)

---

## 11. Renderer

**Language:** Rust  
**Layer:** Rendering  

**Purpose:** Master orchestrator of the rendering pipeline. Reads the final AITL, dispatches work to sub-engines, produces the output MP4.

**Responsibilities:**
- Parse AITL JSON into Rust structs
- Resolve all asset references (load images, video, audio into memory)
- For each scene, for each frame: composite all video tracks
- Apply motion, camera, effects, subtitles per segment
- Mix audio tracks with ducking
- Pass rendered frames and mixed audio to Exporter
- Report progress via stdout JSON lines

**Inputs:** AITL file path, output file path

**Outputs:** Rendered MP4 file

**Dependencies:** Motion Engine, Camera Engine, Effects Engine, Subtitle Engine, Audio Engine (via C++), FFmpeg Engine (via C++), Exporter

**Public API (CLI):**
```
renderer --input <path> --output <path>
```

**Rust API:**
```rust
pub fn render(aitl_path: &Path, output_path: &Path, progress: impl Fn(RenderProgress)) -> Result<(), RenderError>;

pub struct RenderProgress {
    pub stage: String,
    pub current: u64,
    pub total: u64,
}
```

**Internal API:**
```rust
fn parse_aitl(path: &Path) -> Result<Project>
fn resolve_assets(project: &Project) -> Result<AssetCache>
fn render_scene(scene: &Scene, assets: &AssetCache) -> Result<Vec<RenderedFrame>>
fn composite_frame(tracks: &[Track], frame_index: u64) -> Result<RenderedFrame>
```

**Future Extensions:**
- GPU-accelerated frame rendering (WGSL compute shaders)
- Distributed frame rendering across network
- Real-time preview mode

---

## 12. Motion Engine

**Language:** Rust  
**Layer:** Rendering  

**Purpose:** Apply Ken Burns and camera motion effects to image clips.

**Responsibilities:**
- Compute interpolated camera transforms at each frame
- Apply pan, zoom, and rotation via affine transforms
- Support all easing functions from AITL spec
- Support named motion presets (ken-burns-slow-in, etc.)
- Support custom keyframe-based animation

**Inputs:** CameraMotion config, frame index, clip transform, source image

**Outputs:** Transformed pixel buffer (sub-frame crop)

**Dependencies:** None (pure math + image processing)

**Public API:**
```rust
pub fn compute_frame_transform(motion: &CameraMotion, frame: u64, total_frames: u64) -> FrameTransform;
pub fn apply_motion(image: &[u8], transform: &FrameTransform, output_size: (u32, u32)) -> Vec<u8>;
```

**Internal API:**
```rust
fn interpolate(start: &CameraFrame, end: &CameraFrame, t: f64, easing: &str) -> CameraFrame;
fn affine_transform(src: &[u8], matrix: &[[f64; 3]; 3], size: (u32, u32)) -> Vec<u8>;
fn easing_apply(t: f64, easing: &str) -> f64;
```

**Future Extensions:**
- 3D camera transforms (perspective projection)
- Depth-of-field simulation
- Motion blur on fast movements

---

## 13. Camera Engine

**Language:** Rust  
**Layer:** Rendering  

**Purpose:** Multi-layer compositing of video tracks with Z-order, transforms, and blending.

**Responsibilities:**
- Composite all video tracks in Z-order (last = top)
- Apply per-clip transforms (position, scale, rotation, opacity)
- Handle alpha blending and compositing modes
- Apply track-level effects before compositing
- Produce final RGBA frame

**Inputs:** Vector of (Track, Vec<RenderedLayer>) for a single frame

**Outputs:** RGBA pixel buffer (final composited frame)

**Dependencies:** Effects Engine

**Public API:**
```rust
pub fn composite_frame(layers: &[CompositingLayer], output_size: (u32, u32)) -> Vec<u8>;

pub struct CompositingLayer {
    pub pixels: Vec<u8>,
    pub transform: FrameTransform,
    pub blend_mode: BlendMode,
    pub effects: Vec<Effect>,
}
```

**Internal API:**
```rust
fn apply_transform(pixels: &[u8], transform: &FrameTransform) -> Vec<u8>;
fn blend(a: &[u8], b: &[u8], mode: BlendMode) -> Vec<u8>;
fn apply_track_effects(pixels: &[u8], effects: &[Effect]) -> Vec<u8>;
```

**Future Extensions:**
- Multi-plane compositing (YCbCr direct)
- HDR compositing pipeline
- 3D layer stacking with depth sorting

---

## 14. Effects Engine

**Language:** Rust  
**Layer:** Rendering  

**Purpose:** Apply visual effects to clips, tracks, and scenes.

**Responsibilities:**
- Drop shadow (offset, blur, color, opacity)
- Glow (bloom effect with threshold)
- Blur (gaussian, box, directional)
- Color grade (lift/gamma/gain, contrast, saturation, temperature)
- Chroma key (green/blue screen with spill suppression)
- Crop and mask
- Custom pixel shader support (plugin-loaded)

**Inputs:** Pixel buffer, Effect config

**Outputs:** Modified pixel buffer

**Dependencies:** None (pure pixel math)

**Public API:**
```rust
pub fn apply_effect(pixels: &[u8], effect: &Effect, size: (u32, u32)) -> Vec<u8>;
```

**Internal API:**
```rust
fn drop_shadow(src: &[u8], params: &EffectParams, size: (u32, u32)) -> Vec<u8>;
fn glow(src: &[u8], params: &EffectParams, size: (u32, u32)) -> Vec<u8>;
fn gaussian_blur(src: &[u8], radius: f64, size: (u32, u32)) -> Vec<u8>;
fn color_grade(src: &[u8], params: &ColorGradeParams) -> Vec<u8>;
fn chroma_key(src: &[u8], key_color: [f32; 4], params: &ChromaKeyParams) -> Vec<u8>;
fn mask(src: &[u8], mask: &Mask, size: (u32, u32)) -> Vec<u8>;
```

**Future Extensions:**
- LUT-based color grading (load .cube files)
- GPU compute shaders for effects
- Plugin-loaded custom effects (.wasm or .so)

---

## 15. Subtitle Engine

**Language:** Rust  
**Layer:** Rendering  

**Purpose:** Render animated captions with word-level highlighting onto frames.

**Responsibilities:**
- For each caption segment: compute per-word positioning
- Render text using font rasterization (rusttype / ab_glyph)
- Apply word-level highlighting (currently spoken word in accent color)
- Support all playback behaviors: pop-on, karaoke, typewriter, fade-in-out
- Render background pill behind text
- Composite onto frame

**Inputs:** Frame buffer, Caption segment, current frame index

**Outputs:** Frame buffer with caption rendered

**Dependencies:** None (font rasterization is pure Rust)

**Public API:**
```rust
pub fn render_caption(frame: &mut [u8], caption: &Caption, frame_index: u64, output_size: (u32, u32));
```

**Internal API:**
```rust
fn compute_word_positions(words: &[Word], style: &CaptionStyle, max_width: f64) -> Vec<WordLayout>;
fn rasterize_text(text: &str, font: &Font, size: f64) -> (Vec<u8>, u32, u32);
fn draw_background(frame: &mut [u8], bounds: &Rect, color: &Color);
fn composite_glyph(frame: &mut [u8], glyph: &GlyphBitmap, position: (f64, f64), color: &Color);
```

**Future Extensions:**
- Multi-line caption support
- ASS/SSA subtitle format import
- Vertical text for Asian languages

---

## 16. Audio Engine

**Language:** C++  
**Layer:** Rendering  

**Purpose:** Decode, mix, duck, and encode all audio streams.

**Responsibilities:**
- Decode audio assets (WAV, MP3, AAC, FLAC) to float PCM
- Mix multiple audio tracks at configured volumes
- Apply ducking (sidechain compression): reduce music volume when narration is active
- Apply fades (in/out) to segments
- Sample rate conversion
- Output mixed float PCM buffer for encoding

**Inputs:** Asset file paths, audio track configs (volume, duck_groups, fades)

**Outputs:** Mixed float PCM buffer

**Dependencies:** FFmpeg Engine (for decode/encode)

**C API (Statically Linked, Secure memory bounds):**
```c
// All C FFI functions are reentrant and thread-safe under Rayon.
// Memory Ownership Contract: Rust allocates, C++ writes, Rust frees.
// Lifetimes: Pointers passed into functions are only valid for the duration of the call.
// Error Codes: Functions return an integer (0 = success, negative values = error codes).

// Initialize audio engine
int audio_engine_create(int sample_rate, int channels, AudioEngine** out_engine);

// Decode an audio file: Rust allocates float* buffer of size max_capacity.
// C++ writes to out_buffer, returning actual count in out_num_samples.
int audio_engine_decode(AudioEngine* engine, const char* path, float* out_buffer, int max_capacity, int* out_num_samples, int* out_channels, int* out_sample_rate);

// Mix multiple buffers: Rust allocates float* out_mixed of size max_capacity.
// C++ mixes the input buffers based on gains, writing up to max_capacity and returning count in out_written_samples.
int audio_engine_mix(AudioEngine* engine, const float** buffers, const int* buffer_lengths, const float* gains, int count, float* out_mixed, int max_capacity, int* out_written_samples);

// Apply ducking in-place: target buffer has target_capacity, sidechain buffer has sidechain_capacity.
int audio_engine_duck(float* target, int target_capacity, int target_samples, const float* sidechain, int sidechain_capacity, int sidechain_samples, float reduction_db, float attack_ms, float release_ms, float threshold_db, int sample_rate);

// Apply fade in/out in-place.
int audio_engine_fade(float* buffer, int buffer_capacity, int num_samples, int fade_samples, bool fade_in);

// Destroy engine
void audio_engine_destroy(AudioEngine* engine);
```

**Internal API (C++):**
```cpp
class Mixer {
    void add_stream(const float* buffer, int num_samples, float gain);
    std::vector<float> mix(int total_samples, int channels);
};

class DuckingProcessor {
    void process(float* target, const float* sidechain, const DuckingConfig& config);
};

class FadeProcessor {
    void apply(float* buffer, int num_samples, int fade_samples, bool is_fade_in);
};
```

**Future Extensions:**
- VST plugin support for audio effects
- Dynamic range compression
- Equalization per track
- Spatial audio / panning

---

## 17. FFmpeg Engine

**Language:** C++  
**Layer:** Rendering  

**Purpose:** Thin C++ wrapper around FFmpeg's libavcodec, libavformat, libavutil, libswscale.

**Responsibilities:**
- Encode RGBA frames to H.264/H.265 video packets
- Encode float PCM to AAC/MP3 audio packets
- Mux video and audio packets into MP4/MOV container
- Hardware acceleration detection and selection (NVIDIA NVENC, Intel QSV, AMD AMF)
- Handle encoding presets, CRF, bitrate, pixel format

**Inputs:** Raw RGBA frames, raw float PCM, RenderConfig

**Outputs:** Multiplexed media file (MP4)

**C API (Statically Linked, Bounded packets):**
```c
// All C FFI functions are reentrant and thread-safe under Rayon.
// Memory Ownership Contract: Rust allocates, C++ writes, Rust frees.
// Lifetimes: Pointers passed into functions are only valid for the duration of the call.
// Error Codes: Functions return an integer (0 = success, negative values = error codes).

// Video encoder
int video_encoder_create(int width, int height, int fps, const VideoConfig* config, VideoEncoder** out_enc);
int video_encoder_send_frame(VideoEncoder* enc, const uint8_t* rgba_data, int64_t pts);
int video_encoder_receive_packet(VideoEncoder* enc, uint8_t* out_data, int max_size, int* out_size, int64_t* out_pts);
void video_encoder_destroy(VideoEncoder* enc);

// Audio encoder
int audio_encoder_create(int sample_rate, int channels, const AudioConfig* config, AudioEncoder** out_enc);
int audio_encoder_send_samples(AudioEncoder* enc, const float* pcm_data, int num_samples);
int audio_encoder_receive_packet(AudioEncoder* enc, uint8_t* out_data, int max_size, int* out_size, int64_t* out_pts);
void audio_encoder_destroy(AudioEncoder* enc);

// Muxer
int muxer_create(const char* output_path, const VideoConfig* video_cfg, const AudioConfig* audio_cfg, Muxer** out_mux);
int muxer_write_video_packet(Muxer* mux, const uint8_t* data, int size, int64_t pts, int64_t dts);
int muxer_write_audio_packet(Muxer* mux, const uint8_t* data, int size, int64_t pts, int64_t dts);
void muxer_close(Muxer* mux);
```

**Internal API (C++):**
```cpp
class VideoEncoder {
    AVCodecContext* ctx_;
    AVPacket* pkt_;
    AVFrame* frame_;
};

class AudioEncoder {
    AVCodecContext* ctx_;
    SwrContext* resampler_;
};

class Muxer {
    AVFormatContext* fmt_ctx_;
    AVStream* video_stream_;
    AVStream* audio_stream_;
};
```

**Future Extensions:**
- HEVC / AV1 encoding
- Hardware encoder priority selection
- Segmented output (HLS, DASH)
- Per-title encoding optimization

---

## 18. Exporter

**Language:** Rust  
**Layer:** Rendering  

**Purpose:** Orchestrate the final output — collect encoded packets, verify output integrity, write metadata.

**Responsibilities:**
- Coordinate frame-by-frame encoding loop across all engines
- Pass RGBA frames to FFmpeg Engine for encoding
- Pass mixed PCM to FFmpeg Engine for encoding
- Call muxer for final assembly
- Verify output file (duration, resolution, frame count)
- Write sidecar files (AITL copy, render log)

**Inputs:** Rendered frames, mixed audio, RenderConfig

**Outputs:** Final MP4, render report

**Dependencies:** FFmpeg Engine, Audio Engine

**Public API:**
```rust
pub struct Exporter {
    video_encoder: VideoEncoderHandle,
    audio_encoder: AudioEncoderHandle,
    muxer: MuxerHandle,
}

impl Exporter {
    pub fn new(config: &RenderConfig) -> Result<Self>;
    pub fn write_frame(&mut self, frame: &RenderedFrame) -> Result<()>;
    pub fn write_audio(&mut self, pcm: &[f32]) -> Result<()>;
    pub fn finalize(self) -> Result<ExportReport>;
}

pub struct ExportReport {
    pub output_path: PathBuf,
    pub duration_seconds: f64,
    pub total_frames: u64,
    pub file_size_bytes: u64,
    pub video_bitrate: f64,
    pub audio_bitrate: f64,
}
```

**Internal API:**
```rust
fn verify_output(path: &Path, expected: &RenderConfig) -> Result<()>;
fn write_sidecar(path: &Path, aitl: &Project) -> Result<()>;
fn write_log(path: &Path, report: &ExportReport) -> Result<()>;
```

**Future Extensions:**
- Thumbnail generation from key frames
- Chapter marker embedding
- Custom metadata embedding (XMTP)

---

## 19. Template Manager

**Language:** Python  
**Layer:** Orchestration  

**Purpose:** Load, apply, and manage documentary structure templates.

**Responsibilities:**
- Load template YAML files from `templates/presets/`
- Apply template structure to AITL (scene count, duration per act, tone defaults)
- Provide template discovery and listing
- Support custom user templates

**Inputs:** Template name or path

**Outputs:** Template config (scene structure, defaults, transitions)

**Dependencies:** Configuration

**Public API:**
```python
class TemplateManager:
    def list_templates(self) -> list[TemplateInfo]
    def load_template(self, name: str) -> Template
    def apply(self, aitl: dict, template: Template) -> dict

@dataclass
class Template:
    name: str
    description: str
    scene_count_range: tuple[int, int]
    default_tone: str
    default_transition: str
    music_tone: str
    structure: list[SceneTemplate]
```

**Future Extensions:**
- User-created templates
- Community template marketplace
- Template inheritance

---

## 20. Plugin Manager

**Language:** Python  
**Layer:** Orchestration  

**Purpose:** Discover, load, and invoke plugins at defined hook points.

**Responsibilities:**
- Scan plugin directories for valid plugins
- Load plugins (Python modules following the plugin protocol)
- Register plugin handlers at hook points
- Invoke all registered handlers at each hook point
- Isolate plugin failures (one plugin crash does not crash the pipeline)

**Inputs:** Plugin directory paths

**Outputs:** Registered plugin handlers ready for invocation

**Dependencies:** Configuration

**Public API:**
```python
class PluginManager:
    def discover(self, paths: list[Path]) -> list[PluginInfo]
    def load_plugin(self, path: Path) -> Plugin
    def register_hooks(self, plugin: Plugin) -> None
    def invoke_hook(self, hook_point: str, context: dict) -> list[dict]

@dataclass
class HookPoint:
    name: str
    description: str
    stage: str   # "before", "after", or specific stage name
```

**Predefined Hook Points:**
| Hook Point | Fires | Passed Context |
|---|---|---|
| `before_pipeline` | Before any stage runs | Config, topic |
| `after_script_generation` | After script is generated | AITL (scenes only) |
| `after_asset_selection` | After assets are resolved | AITL (assets) |
| `before_render` | Before Rust renderer starts | Final AITL |
| `after_render` | After MP4 is produced | Output path, render report |

**Future Extensions:**
- Plugin configuration UI
- Remote plugin loading
- Plugin versioning and dependency resolution

---

## 21. Logging

**Language:** Python  
**Layer:** Foundation  

**Purpose:** Structured logging with severity levels, file output, and machine-parseable format.

**Responsibilities:**
- Log to stdout (human-readable) and file (JSON lines)
- Support levels: DEBUG, INFO, WARN, ERROR, FATAL
- Include structured context (stage name, module, duration, error type)
- Rotate log files
- Provide progress messages for CLI display

**Inputs:** Log messages from all modules

**Outputs:** Log files, stdout output

**Dependencies:** Configuration

**Public API:**
```python
class DocShortLogger:
    def debug(self, msg: str, **context)
    def info(self, msg: str, **context)
    def warn(self, msg: str, **context)
    def error(self, msg: str, **context)
    def fatal(self, msg: str, **context)
    def progress(self, stage: str, current: int, total: int)

logger = DocShortLogger.get_logger("module_name")
```

**Output Format (file):**
```jsonl
{"ts": "2026-07-12T14:30:00Z", "level": "INFO", "module": "script_gen", "msg": "Script generation complete", "duration_ms": 3450, "scenes": 5}
{"ts": "2026-07-12T14:31:00Z", "level": "WARN", "module": "assets", "msg": "No results for query 'early mainframe computers', falling back to generation", "query": "early mainframe computers"}
```

**Future Extensions:**
- Structured log viewer (terminal TUI)
- Remote log aggregation
- Metrics emission (prometheus format)

---

## 22. Testing

**Language:** Python, Rust, C++  
**Layer:** Foundation  

**Purpose:** Provide test infrastructure for all modules.

**Responsibilities:**
- Python: pytest with fixture generators for sample AITL documents
- Rust: integration tests that render known AITL documents and compare output checksums
- C++: Google Test for audio and FFmpeg engine
- Golden-file tests for renderer output

**Golden File Testing (Rust):**

Each integration test:
1. Takes a sample `.aitl.json` from `tests/fixtures/`
2. Runs the renderer
3. Compares output MP4 checksum against a known-good `.sha256` file
4. Fails if checksum differs

**AITL Fixture Generators (Python):**

```python
@pytest.fixture
def minimal_aitl() -> dict:  # returns a minimal valid AITL document
@pytest.fixture
def three_scene_aitl() -> dict:  # returns a 3-scene AITL document
@pytest.fixture
def aitl_with_missing_asset() -> dict:  # AITL with broken asset reference for error testing
```

---

## 23. Cache

**Language:** Python  
**Layer:** Foundation  

**Purpose:** Manage all caches: downloaded assets, LLM responses, model weights.

**Responsibilities:**
- LRU in-memory cache for hot assets
- Disk cache for downloaded images, audio, and models
- Cache keyed by content hash (SHA-256)
- Automatic eviction based on max size
- Cache status reporting

**Inputs:** Cache read/write requests from all modules

**Outputs:** Cached data or cache miss

**Dependencies:** Configuration

**Public API:**
```python
class CacheManager:
    def get(self, key: str) -> Optional[bytes]
    def set(self, key: str, data: bytes, ttl_seconds: Optional[int] = None)
    def get_path(self, key: str) -> Optional[Path]
    def has(self, key: str) -> bool
    def evict(self, key: str)
    def clear_all(self)
    def status(self) -> CacheStatus

@dataclass
class CacheStatus:
    disk_used_bytes: int
    disk_max_bytes: int
    in_memory_count: int
    hit_rate: float
```

**Cache Key Convention:**
```
{schema}:{checksum[:16]}:{asset_id}
img:sha256-e3b0:img-intro-001
audio:sha256-03ac:narration-wav
llm:sha256-9090:script-gen-prompt
```

**Future Extensions:**
- Cloud cache backend (S3, GCS)
- Shared cache across multiple DocShort instances
- Predictive pre-fetching

---

## 24. Timeline Engine

**Language:** Python  
**Layer:** Intelligence (Data Model)  

**Purpose:** Provide the canonical data model and manipulation API for all timeline operations — scenes, tracks, clips, layers, and temporal ordering.

**Responsibilities:**
- Define RationalTime (tick-based) and TimeRange data models matching AITL_SPEC.md
- Define Scene, Track, Clip, and Segment dataclasses for all 12 AITL segment types
- Enforce track-kind/segment-type compatibility (video, caption, audio, effects)
- Detect segment overlaps within tracks
- Compute scene and timeline durations
- Serialize to/from AITL JSON format
- Validate timelines (required fields, temporal bounds, segment compatibility)
- Integrate with Project Manager for persistence and Asset Manager for reference validation

**Inputs:** Timeline construction requests from Scene Planner, Script Generator, Timeline Generator

**Outputs:** Typed Python timeline dataclasses, validated AITL JSON

**Dependencies:** Configuration (for default tick rate), Project Manager (for persistence), Asset Manager (for reference validation)

**Public API:**
```python
class TimelineEngine:
    def create(self) -> Timeline
    def load(self) -> Timeline
    def save(self, timeline: Timeline) -> None
    def close(self) -> None
    def validate(self) -> TimelineValidationResult
    def to_aitl(self) -> dict
    def from_aitl(cls, ctx: ProjectContext, aitl: dict) -> Timeline
```

**Data Models:**
```python
class RationalTime:    # tick-based time (value: int, rate: int)
class TimeRange:       # start_time + duration (both RationalTime)
class Scene:           # id, name, duration, tracks[], transitions[]
class Track:           # id, kind, segments[], effects[]
class VideoClip:       # asset_id, source_range, timeline_range, transform
class ImageClip:       # asset_id, timeline_range, transform, camera_motion
class CaptionSegment:  # text, timeline_range, words[], style
class NarrationClip:   # asset_id, source_range, timeline_range, voice
class MusicClip:       # asset_id, source_range, timeline_range, duck_groups
class Gap:             # timeline_range (empty space, any track kind)
class Transition:      # transition_type, duration, direction
class Effect:          # effect_type, parameters, timeline_range
```

**Future Extensions:**
- Plugin-defined segment types
- Multi-timeline support per project
- Timeline diff and versioning
- Undo/redo editing history
- Timeline templates (reusable structures)
