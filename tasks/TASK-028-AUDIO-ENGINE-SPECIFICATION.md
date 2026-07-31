# TASK-028 Phase 3: Audio Engine Engineering Specification

**Document Version**: 2.0
**Created**: 2026-07-27
**Revised**: 2026-07-27 (Post Architecture Review)
**Status**: Phase 3 Specification — Revised
**Previous Version**: 1.0 (Architecture Review: REQUIRES MINOR REVISION)

---

## 1. Executive Summary

The Audio Engine extends the `renderer-audio` crate to provide complete audio processing for DocShort video rendering. It handles narration, music, and sound effects processing via FFmpeg subprocess operations (per ADR-004).

**Current State**: `renderer-audio` contains `AudioMixer` with basic decode/mix/duck/fade capabilities (691 lines, 30 tests).

**Target State**: Full audio engine with probe, trim, concat, gain, silence generation, resampling, timeline-aware mixing, and encoding support.

**AITL Integration**: The engine processes AITL audio segments (NarrationClip.1, MusicClip.1, SFXClip.1) and respects DuckingConfig.1 for sidechain compression.

**Timeline Integration**: The engine operates as a library called by the timeline renderer, processing audio tracks per-scene with frame-accurate timing.

---

## 2. Scope and Responsibilities

### 2.1 In Scope

| Operation | Description |
|-----------|-------------|
| **Probe** | Extract audio metadata (duration, sample rate, channels, codec) |
| **Decode** | Convert any audio format to PCM (f32le) |
| **Trim** | Extract time range from audio file |
| **Concat** | Join multiple audio clips sequentially |
| **Mix** | Combine multiple tracks with volume control |
| **Duck** | Sidechain compression (narration ducks music) |
| **Fade** | Apply fade-in/fade-out |
| **Gain** | Apply volume adjustment |
| **Silence** | Generate silence of specified duration |
| **Resample** | Convert between sample rates |
| **Encode** | Convert PCM to AAC (via `renderer-encoder`) |
| **Verify** | Validate audio output integrity |
| **AITL Process** | Process AITL audio segments (NarrationClip, MusicClip, SFXClip) |

### 2.2 Out of Scope

- Real-time audio playback
- Audio effects (reverb, echo, EQ) — deferred to Phase 4
- Audio visualization
- Multi-language audio tracks
- Audio transcription
- Video processing (handled by other renderer crates)

---

## 3. Architecture

### 3.1 Subprocess Model (ADR-004 Compliant)

```
┌─────────────────────────────────────────────────────────────┐
│                    renderer-audio                           │
│  ┌─────────────────────────────────────────────────────┐   │
│  │                   AudioEngine                        │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │   │
│  │  │ AudioProbe  │  │ AudioTrim   │  │ AudioMix    │ │   │
│  │  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘ │   │
│  │         │                │                │         │   │
│  │  ┌──────┴──────┐  ┌──────┴──────┐  ┌──────┴──────┐ │   │
│  │  │ AudioDuck   │  │ AudioFade   │  │ AudioGain   │ │   │
│  │  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘ │   │
│  │         │                │                │         │   │
│  │  ┌──────┴──────┐  ┌──────┴──────┐  ┌──────┴──────┐ │   │
│  │  │ AudioSilence│  │ AudioResamp │  │ AudioConcat │ │   │
│  │  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘ │   │
│  └─────────┼────────────────┼────────────────┼─────────┘   │
│            │                │                │             │
│            └────────────────┴────────────────┘             │
│                           │                                │
│                           ▼                                │
│              ┌─────────────────────────┐                   │
│              │    ffmpeg.rs (shared)   │                   │
│              │  spawn_ffmpeg()         │                   │
│              │  validate_ffmpeg()      │                   │
│              └─────────────────────────┘                   │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
              ┌─────────────────────────┐
              │    FFmpeg subprocess    │
              │  (isolated process)     │
              └─────────────────────────┘
```

### 3.2 No C++ FFI

Per ADR-004, all audio processing uses FFmpeg subprocess calls. The existing `audio-engine/` C++ stubs are frozen and will be removed in a future cleanup task.

---

## 4. Module Structure

### 4.1 File Layout

```
renderer/crates/renderer-audio/
├── Cargo.toml
├── src/
│   ├── lib.rs              # Crate root, re-exports
│   ├── engine.rs           # AudioEngine orchestrator
│   ├── ffmpeg.rs           # FFmpeg subprocess utilities (existing)
│   ├── mixer.rs            # AudioMixer (existing, extend)
│   ├── probe.rs            # Audio metadata extraction
│   ├── trim.rs             # Time range extraction
│   ├── concat.rs           # Sequential clip joining
│   ├── gain.rs             # Volume adjustment
│   ├── silence.rs          # Silence generation
│   ├── resample.rs         # Sample rate conversion
│   ├── validate.rs         # Output validation
│   ├── format.rs           # AudioFormat, AudioMetadata types
│   └── aitl.rs             # AITL segment processing (NEW)
└── tests/
    ├── integration/
    │   ├── probe_tests.rs
    │   ├── trim_tests.rs
    │   ├── concat_tests.rs
    │   ├── gain_tests.rs
    │   ├── silence_tests.rs
    │   ├── resample_tests.rs
    │   ├── engine_tests.rs
    │   ├── validate_tests.rs
    │   └── aitl_tests.rs    # AITL integration tests (NEW)
    └── common/
        └── fixtures.rs     # Test audio generators
```

### 4.2 Dependency Graph

```
renderer-audio
├── renderer-core (error types, project model)
├── serde, serde_json (AITL data)
├── tracing (structured logging)
├── tempfile (PCM buffer files)
├── which (FFmpeg discovery)
└── once_cell (FFmpeg path caching)
```

---

## 5. Public API Design

### 5.1 Core Types

```rust
/// Audio metadata extracted from probing.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AudioMetadata {
    pub duration_secs: f64,
    pub sample_rate: u32,
    pub channels: u32,
    pub codec: String,
    pub bit_rate: Option<u64>,
}

/// Time range for trimming/concatenation.
#[derive(Debug, Clone, Copy)]
pub struct TimeRange {
    pub start_secs: f64,
    pub end_secs: f64,
}

/// Volume gain specification.
#[derive(Debug, Clone, Copy)]
pub struct GainSpec {
    /// Gain in dB (e.g., -6.0 for 50% reduction).
    pub gain_db: f64,
}

/// Ducking configuration per AITL spec.
#[derive(Debug, Clone)]
pub struct DuckConfig {
    pub sidechain_source_id: String,
    pub reduction_db: f64,
    pub attack_ms: f64,
    pub release_ms: f64,
    pub threshold_db: f64,
}

/// Fade specification.
#[derive(Debug, Clone, Copy)]
pub struct FadeSpec {
    pub fade_in_secs: f64,
    pub fade_out_secs: f64,
}

/// Audio track type for AITL processing.
#[derive(Debug, Clone)]
pub enum AudioTrackType {
    Narration,
    Music,
    Sfx,
}
```

### 5.2 AudioEngine API

```rust
/// Central audio processing engine.
pub struct AudioEngine {
    ffmpeg_path: PathBuf,
}

impl AudioEngine {
    /// Create a new engine, discovering FFmpeg.
    pub fn new() -> Result<Self, RenderError>;

    /// Probe audio file metadata.
    pub fn probe(&self, path: &Path) -> Result<AudioMetadata, RenderError>;

    /// Trim audio to time range.
    pub fn trim(
        &self,
        input: &Path,
        range: TimeRange,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Concatenate audio files sequentially.
    pub fn concat(
        &self,
        inputs: &[PathBuf],
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Apply gain (volume) to audio file.
    pub fn gain(
        &self,
        input: &Path,
        spec: GainSpec,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Generate silence of specified duration.
    pub fn generate_silence(
        &self,
        duration_secs: f64,
        sample_rate: u32,
        channels: u32,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Resample audio to target sample rate.
    pub fn resample(
        &self,
        input: &Path,
        target_sample_rate: u32,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Mix multiple audio files with per-track volume.
    pub fn mix(
        &self,
        inputs: &[(&Path, f64)],  // (path, gain_db)
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Apply sidechain compression (ducking).
    pub fn duck(
        &self,
        target: &Path,      // music to duck
        sidechain: &Path,   // narration
        config: DuckConfig,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Apply fade-in/fade-out.
    pub fn fade(
        &self,
        input: &Path,
        spec: FadeSpec,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Validate audio output (duration, format check).
    pub fn validate(
        &self,
        path: &Path,
        expected_duration_secs: Option<f64>,
    ) -> Result<(), RenderError>;
}
```

### 5.3 AITL Integration API

```rust
/// AITL audio segment processing (§11).
impl AudioEngine {
    /// Process a NarrationClip segment.
    pub fn process_narration(
        &self,
        asset_path: &Path,
        volume: f64,
        ducking: Option<&DuckConfig>,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Process a MusicClip segment.
    pub fn process_music(
        &self,
        asset_path: &Path,
        volume: f64,
        fade_in: Option<f64>,
        fade_out: Option<f64>,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Process an SFXClip segment.
    pub fn process_sfx(
        &self,
        asset_path: &Path,
        volume: f64,
        output: &Path,
    ) -> Result<(), RenderError>;

    /// Process an audio track (dispatches to specific handler).
    pub fn process_audio_track(
        &self,
        track_type: AudioTrackType,
        asset_path: &Path,
        volume: f64,
        ducking: Option<&DuckConfig>,
        fade_in: Option<f64>,
        fade_out: Option<f64>,
        output: &Path,
    ) -> Result<(), RenderError>;
}
```

### 5.4 Backward Compatibility

The existing `AudioMixer` API remains unchanged. New functionality is added via `AudioEngine` and new modules. `AudioMixer` is retained for backward compatibility; deprecation will occur in a future phase after migration is complete (§13).

---

## 6. Error Model

All errors use `RenderError` from `renderer-core`:

| Error Variant | Usage |
|---------------|-------|
| `Validation` | Invalid parameters (empty input, negative duration, etc.) |
| `Asset` | File not found or unreadable |
| `Ffmpeg` | FFmpeg process failure (non-zero exit, stderr captured) |
| `Io` | Temp file creation/write failures |

### 6.1 Error Context

Every error includes:
- `stage`: Operation name (e.g., `"audio_trim"`, `"audio_mix"`)
- `message`: Human-readable description
- `path`: Optional file path involved

### 6.2 FFmpeg Error Handling

```rust
/// Parse FFmpeg stderr for useful error messages.
fn parse_ffmpeg_error(stderr: &str) -> String {
    // Extract last few lines of FFmpeg output
    // Focus on "Error" or "Invalid" messages
    // Return cleaned-up message for user
}
```

---

## 7. Validation Rules

### 7.1 Input Validation

| Rule | Error | Stage |
|------|-------|-------|
| File must exist | `Asset` | `probe`, `trim`, `gain`, etc. |
| `TimeRange.start < end` | `Validation` | `trim` |
| `TimeRange.start >= 0` | `Validation` | `trim` |
| `inputs.len() > 0` | `Validation` | `concat`, `mix` |
| `gain_db` finite | `Validation` | `gain` |
| `duration_secs > 0` | `Validation` | `silence` |
| `sample_rate > 0` | `Validation` | `silence`, `resample` |
| `channels > 0` | `Validation` | `silence` |
| `volume` in [0.0, 1.0] | `Validation` | AITL processing |

### 7.2 FFmpeg Operation Validation

| Operation | Validation |
|-----------|------------|
| `probe` | Parse JSON output, verify fields present |
| `trim` | Output file created, duration matches expected |
| `concat` | All inputs decoded to PCM first (codec-agnostic) |
| `mix` | All inputs compatible format, duration policy applied |
| `duck` | Sidechain not empty, output duration matches target |
| `fade` | Fade durations clamped to audio duration |
| `gain` | Output not silent (unless gain_db very low) |
| `resample` | Output sample rate matches target |
| `validate` | Duration within tolerance (±0.02s) |

### 7.3 Validation Tolerance

**Canonical Tolerance**: ±0.02 seconds (half a frame at 24fps).

**Rationale**: 
- Frame-accurate rendering requires sub-frame precision
- At 24fps, one frame = 41.67ms
- ±0.02s = ±20ms = ~0.48 frames
- This tolerance ensures frame-accurate alignment while allowing for FFmpeg's internal processing precision
- Tighter tolerance (±0.01s) is unnecessary and may cause false failures
- Looser tolerance (±0.1s) would allow frame-accurate mismatches

---

## 8. FFmpeg Operations

### 8.1 Probe

```bash
ffprobe -v quiet -print_format json -show_format -show_streams <input>
```

**Parse**: `format.duration`, `streams[0].sample_rate`, `streams[0].channels`, `streams[0].codec_name`

### 8.2 Trim

```bash
ffmpeg -i <input> -ss <start> -t <duration> -c copy <output>
```

**Why `-t` not `-to`**: When `-ss` is after `-i`, it is an output option that resets output timestamps to 0. `-to <end>` then refers to the output timestamp, producing incorrect duration. `-t <duration>` specifies exact output length regardless of timestamp reset.

For PCM processing: decode → trim sample range → output.

### 8.3 Concat (Canonical Strategy)

**Strategy**: Always decode to PCM first, then concatenate, then encode.

**Why**:
1. **Codec Compatibility**: Input files may have different codecs (MP3, AAC, WAV)
2. **Consistency**: PCM concatenation is deterministic and codec-agnostic
3. **Quality**: No generation loss from multiple encode/decode cycles
4. **Simplicity**: Single code path for all input combinations

**Implementation**:
```bash
# Step 1: Decode all inputs to PCM
ffmpeg -i <input1> -f f32le -acodec pcm_f32le -ar 44100 -ac 2 pipe:1 > track1.pcm
ffmpeg -i <input2> -f f32le -acodec pcm_f32le -ar 44100 -ac 2 pipe:1 > track2.pcm

# Step 2: Concatenate PCM buffers (sequential write)
cat track1.pcm track2.pcm > combined.pcm

# Step 3: Encode to output format
ffmpeg -f f32le -ar 44100 -ac 2 -i combined.pcm -c:a aac -b:a 192k <output>
```

**Alternative (Same Codec Only)**:
If all inputs have identical codec, sample rate, and channels:
```bash
ffmpeg -f concat -safe 0 -i <filelist> -c copy <output>
```
This optimization is detected automatically by probing all inputs first.

### 8.4 Gain

```bash
ffmpeg -i <input> -af "volume=<gain_db>dB" <output>
```

### 8.5 Silence Generation

```bash
ffmpeg -f lavfi -i "anullsrc=r=<sample_rate>:cl=<channels>" -t <duration> <output>
```

### 8.6 Resample

```bash
ffmpeg -i <input> -af "aresample=<target_rate>" <output>
```

### 8.7 Mix (Duration Policy)

**Canonical Policy**: `duration=first`

**Rationale**:
- The first input represents the primary track (e.g., narration)
- Secondary tracks (music, SFX) should not extend beyond the primary
- Consistent with existing `AudioMixer` behavior in `mixer.rs` (line 198)
- Predictable output duration for timeline alignment

**Implementation**:
```bash
ffmpeg -i <input1> -i <input2> ... -filter_complex "amix=inputs=N:duration=first" <output>
```

**With Per-Track Volume**:
```bash
-filter_complex "[0:a]volume=<db1>dB[a0];[1:a]volume=<db2>dB[a1];[a0][a1]amix=inputs=2:duration=first"
```

**Edge Case Handling**:
- If primary track is empty: return error (`Validation`)
- If secondary tracks are shorter than primary: they end when exhausted, primary continues
- If secondary tracks are longer than primary: they are truncated to primary duration

### 8.8 Duck (Sidechain Compress)

```bash
ffmpeg -i <music> -i <narration> -filter_complex \
  "[0:a][1:a]sidechaincompress=threshold=<thresh>:ratio=<ratio>:attack=<atk>:release=<rel>" \
  <output>
```

**Edge Case Handling**:
- **Empty Sidechain**: If sidechain (narration) is empty, return target unchanged (no ducking applied)
- **Late Sidechain**: If sidechain starts after target begins, ducking starts at sidechain entry point
- **Short Narration**: If narration is shorter than music, ducking stops at narration end, music returns to full volume
- **Multiple Narration Clips**: Each narration clip triggers ducking independently; music ducks for each clip

### 8.9 Fade

```bash
ffmpeg -i <input> -af "afade=t=in:st=0:d=<fade_in>,afade=t=out:st=<start>:d=<fade_out>" <output>
```

**Edge Case Handling**:
- **Fade Longer Than Clip**: Fade duration is clamped to clip duration (full clip fades in/out)
- **Overlapping Fades**: If `fade_in + fade_out > duration`, both are reduced proportionally to fit
- **Zero Duration**: No fade applied (no-op)
- **Negative Duration**: Return `Validation` error with stage `"audio_fade"`

### 8.10 Validate

```bash
ffprobe -v quiet -print_format json -show_format <output>
```

Check `format.duration` matches expected (±0.02s tolerance).

---

## 9. Test Strategy

### 9.1 Test Categories

| Category | Count Target | Description |
|----------|--------------|-------------|
| Unit Tests | 180+ | Each module's public API |
| Integration Tests | 50+ | End-to-end FFmpeg operations |
| Architecture Tests | 20+ | `no_unsafe`, `no_unwrap`, `no_println`, `no_todo` |
| Edge Cases | 30+ | Boundary conditions, error paths |
| **Total** | **≥250** | |

### 9.2 Test Fixtures

```rust
/// Generate a sine wave PCM buffer for testing.
pub fn generate_sine_pcm(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
    frequency: f64,
) -> Vec<u8>;

/// Generate silence PCM buffer.
pub fn generate_silence_pcm(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
) -> Vec<u8>;

/// Write PCM to temp file, return path.
pub fn create_temp_pcm(pcm: &[u8]) -> Result<PathBuf, RenderError>;

/// Create test WAV file with specified duration.
pub fn create_test_wav(duration_secs: f64) -> Result<PathBuf, RenderError>;

/// Create test MP3 file with specified duration.
pub fn create_test_mp3(duration_secs: f64) -> Result<PathBuf, RenderError>;
```

### 9.3 Test Matrix

| Module | Happy Path | Edge Cases | Error Paths | Architecture |
|--------|------------|------------|-------------|--------------|
| `probe.rs` | 5 | 3 | 3 | 4 |
| `trim.rs` | 8 | 5 | 4 | 4 |
| `concat.rs` | 6 | 4 | 3 | 4 |
| `gain.rs` | 6 | 4 | 3 | 4 |
| `silence.rs` | 5 | 3 | 2 | 4 |
| `resample.rs` | 5 | 3 | 3 | 4 |
| `engine.rs` | 10 | 6 | 5 | 4 |
| `validate.rs` | 5 | 4 | 3 | 4 |
| `aitl.rs` | 8 | 5 | 4 | 4 |
| `mixer.rs` (existing) | — | — | — | 10 |
| **Total** | **58** | **37** | **30** | **42** |

### 9.4 Architecture Compliance Tests

Every module file must include:

```rust
#[cfg(test)]
mod tests {
    #[test]
    fn no_unsafe_in_production_code() { /* ... */ }

    #[test]
    fn no_unwrap_in_production_code() { /* ... */ }

    #[test]
    fn no_println_in_production_code() { /* ... */ }

    #[test]
    fn no_fixme_in_production_code() { /* ... */ }
}
```

---

## 10. Quality Gates

### 10.1 Pre-Merge Checklist

- [ ] `cargo build --workspace` succeeds
- [ ] `cargo test --workspace` passes (≥250 audio tests)
- [ ] `cargo clippy --workspace` clean
- [ ] `cargo fmt --check` clean
- [ ] No `unsafe` in production code
- [ ] No `.unwrap()` in production code
- [ ] No `println!` in production code
- [ ] No `TODO`/`FIXME` in production code
- [ ] All FFmpeg operations use subprocess (no FFI)
- [ ] Error messages include stage and context
- [ ] Documentation examples compile

### 10.2 Performance Benchmarks

| Benchmark | Target |
|-----------|--------|
| Probe (1MB file) | < 50ms |
| Trim (30s clip) | < 500ms |
| Mix (3 tracks, 60s) | < 2s |
| Duck (30s) | < 1s |
| Silence (60s) | < 100ms |
| Resample (60s) | < 500ms |
| AITL Process (narration, 30s) | < 1s |

---

## 11. AITL Integration Layer

### 11.1 AITL Audio Segment Types

The Audio Engine processes three AITL audio segment types:

| Segment Type | AITL Schema | Purpose | Fields |
|--------------|-------------|---------|--------|
| `NarrationClip` | `NarrationClip.1` | Voice-over audio | `asset_id`, `volume`, `ducking` |
| `MusicClip` | `MusicClip.1` | Background music | `asset_id`, `volume`, `fade_in`, `fade_out`, `duck_groups` |
| `SFXClip` | `SFXClip.1` | Sound effects | `asset_id`, `volume` |

### 11.2 Processing Contract

**Input**:
- AITL segment (NarrationClip, MusicClip, or SFXClip)
- Asset path (resolved from `asset_id` by caller)
- Audio parameters (volume, ducking, fades)

**Output**:
- Processed audio file (PCM or encoded format)
- Metadata (duration, sample rate, channels)

**Responsibilities**:
1. Validate segment parameters
2. Decode source asset
3. Apply segment-specific processing (volume, fades, ducking)
4. Output processed audio

**Failure Behavior**:
- Invalid parameters → `Validation` error
- Missing asset → `Asset` error
- FFmpeg failure → `Ffmpeg` error with stderr captured
- All errors include stage context for debugging

### 11.3 Segment Processing Rules

#### NarrationClip Processing

```
1. Validate volume ∈ [0.0, 1.0]
2. Decode asset to PCM
3. Apply volume gain
4. If ducking specified:
   a. Resolve sidechain source (by ID from timeline)
   b. Apply sidechain compression to music track
5. Output processed audio
```

**DuckingConfig Integration**:
- `sidechain_source_id`: References another audio clip ID in the timeline
- `reduction_db`: Music reduction during narration (default: -15dB)
- `attack_ms`: Ducking attack time (default: 50ms)
- `release_ms`: Ducking release time (default: 200ms)
- `threshold_db`: Compression threshold (default: -20dB)

#### MusicClip Processing

```
1. Validate volume ∈ [0.0, 1.0]
2. Decode asset to PCM
3. Apply volume gain
4. Apply fade-in (if specified)
5. Apply fade-out (if specified)
6. Output processed audio
```

**Duck Groups**:
- `duck_groups`: List of clip IDs that trigger ducking on this music clip
- When any clip in `duck_groups` is active, this music clip is ducked
- Implementation: Multiple sidechain compress operations per duck group member

#### SFXClip Processing

```
1. Validate volume ∈ [0.0, 1.0]
2. Decode asset to PCM
3. Apply volume gain
4. Output processed audio
```

### 11.4 Timeline Integration

**Caller**: Timeline Renderer (Rust crate `renderer-timeline`)

**Call Pattern**:
```rust
// For each scene in timeline:
for scene in timeline.scenes {
    // Process audio tracks
    for track in scene.audio_tracks {
        match track.kind {
            "narration" => {
                audio_engine.process_narration(
                    &assets[track.asset_id],
                    track.volume,
                    track.ducking.as_ref(),
                    &output_path,
                )?;
            }
            "music" => {
                audio_engine.process_music(
                    &assets[track.asset_id],
                    track.volume,
                    track.fade_in,
                    track.fade_out,
                    &output_path,
                )?;
            }
            "sfx" => {
                audio_engine.process_sfx(
                    &assets[track.asset_id],
                    track.volume,
                    &output_path,
                )?;
            }
            _ => return Err(RenderError::Validation { ... }),
        }
    }
    
    // Mix all audio tracks for this scene
    audio_engine.mix(&track_outputs, &scene_audio_output)?;
}
```

---

## 12. Timeline Renderer Integration

### 12.1 Pipeline Flow

```
┌─────────────────────────────────────────────────────────────┐
│                    Timeline Renderer                         │
│  ┌─────────────────────────────────────────────────────┐   │
│  │                   Scene Loop                         │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │   │
│  │  │ Scene 1     │  │ Scene 2     │  │ Scene N     │ │   │
│  │  │ Audio Track │  │ Audio Track │  │ Audio Track │ │   │
│  │  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘ │   │
│  └─────────┼────────────────┼────────────────┼─────────┘   │
│            │                │                │             │
│            ▼                ▼                ▼             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              AudioEngine (per-scene)                 │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │   │
│  │  │ Process     │  │ Process     │  │ Process     │ │   │
│  │  │ Narration   │  │ Music       │  │ SFX         │ │   │
│  │  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘ │   │
│  │         │                │                │         │   │
│  │         └────────────────┴────────────────┘         │   │
│  │                          │                          │   │
│  │                          ▼                          │   │
│  │                 ┌─────────────┐                     │   │
│  │                 │ Mix Tracks  │                     │   │
│  │                 └──────┬──────┘                     │   │
│  └────────────────────────┼────────────────────────────┘   │
│                           │                                │
│                           ▼                                │
│              ┌─────────────────────────┐                   │
│              │  Intermediate Audio     │                   │
│              │  (PCM per scene)        │                   │
│              └─────────────┬───────────┘                   │
└────────────────────────────┼────────────────────────────────┘
                             │
                             ▼
              ┌─────────────────────────┐
              │    Encoder              │
              │  (renderer-encoder)     │
              │  Audio: PCM → AAC       │
              │  Mux: Audio + Video     │
              └─────────────────────────┘
```

### 12.2 Scene Boundaries

**Rule**: Each scene is processed independently.

**Rationale**:
- Scenes may have different audio configurations
- Simplifies timing (no cross-scene alignment)
- Enables parallel scene processing in future

**Implementation**:
- Timeline renderer calls `AudioEngine` once per scene
- Each scene produces one intermediate audio file
- Encoder receives scene audio files and video files
- Muxer combines audio and video into final output

### 12.3 Timing Model

**Canonical Time Representation**: Seconds (f64)

**Rationale**:
- AITL uses `RationalTime` with value/rate pairs
- FFmpeg operations work in seconds
- Frame-accurate conversion happens at timeline renderer level
- Audio Engine operates in continuous time (not frame-based)

**Frame ↔ Seconds Conversion**:
```rust
/// Convert frames to seconds.
pub fn frames_to_secs(frames: u64, frame_rate: f64) -> f64 {
    frames as f64 / frame_rate
}

/// Convert seconds to frames (with rounding).
pub fn secs_to_frames(secs: f64, frame_rate: f64) -> u64 {
    (secs * frame_rate).round() as u64
}
```

**Sample Rate Assumptions**:
- Internal processing: 44100 Hz (standard audio sample rate)
- FFmpeg operations: Resample to 44100 Hz if needed
- Output: Match input sample rate unless resampling specified

**Rounding Policy**:
- Frame conversion: Round to nearest frame (`.round()`)
- Duration calculations: Round to nearest sample
- No floor/ceiling bias

**Timing Tolerance**:
- Validation: ±0.02 seconds (§7.3)
- Scene boundaries: Exact (no tolerance)
- Clip alignment: Frame-accurate (±1 frame)

### 12.4 Clip Scheduling

**Order**: Narration → Music → SFX (layered)

**Rationale**:
- Narration is primary (most important)
- Music provides background (ducked by narration)
- SFX are supplemental (mixed on top)

**Implementation**:
1. Process narration tracks first
2. Process music tracks (with ducking if narration present)
3. Process SFX tracks
4. Mix all tracks together

**Deterministic Processing**:
- Same input always produces same output
- No random elements
- No time-dependent behavior
- FFmpeg commands are deterministic

### 12.5 Intermediate Outputs

**Format**: PCM (f32le, 44100 Hz, stereo)

**Location**: Temp directory (auto-cleaned by `tempfile` crate)

**Naming**: `scene_{id}_audio.pcm`

**Lifecycle**:
1. Created during scene processing
2. Consumed by encoder
3. Deleted after muxing

---

## 13. Frame-Accurate Timing

### 13.1 Canonical Time Representation

**Internal**: Seconds (f64)

**AITL Interface**: RationalTime (value, rate)

**Frame Interface**: Frame count (u64) + frame rate (f64)

### 13.2 Conversion Functions

```rust
/// Convert AITL RationalTime to seconds.
pub fn rational_to_secs(value: u64, rate: u64) -> f64 {
    value as f64 / rate as f64
}

/// Convert seconds to AITL RationalTime.
pub fn secs_to_rational(secs: f64, rate: u64) -> (u64, u64) {
    let value = (secs * rate as f64).round() as u64;
    (value, rate)
}

/// Convert frames to seconds.
pub fn frames_to_secs(frames: u64, frame_rate: f64) -> f64 {
    frames as f64 / frame_rate
}

/// Convert seconds to frames (with rounding).
pub fn secs_to_frames(secs: f64, frame_rate: f64) -> u64 {
    (secs * frame_rate).round() as u64
}
```

### 13.3 Sample Rate Assumptions

| Context | Sample Rate | Rationale |
|---------|-------------|-----------|
| Internal processing | 44100 Hz | Standard audio, FFmpeg default |
| FFmpeg operations | 44100 Hz | Consistency, resample if needed |
| Output | Match input | Preserve original quality |

### 13.4 Rounding Policy

**Rule**: Round to nearest (banker's rounding for ties).

**Rationale**:
- Unbiased rounding
- Consistent with IEEE 754
- No systematic over/under-estimation

**Implementation**:
```rust
// Use .round() for f64 (rounds to nearest, ties to even)
let frames = (secs * frame_rate).round() as u64;
```

### 13.5 Deterministic Behavior

**Guarantee**: Same input → same output.

**Enforced By**:
- No random number generation
- No time-dependent behavior
- No system-dependent floating point (use f64 consistently)
- FFmpeg commands are deterministic

---

## 14. AudioMixer Lifecycle

### 14.1 Current State

- `AudioMixer` exists in `mixer.rs` (691 lines, 30 tests)
- API: `decode_audio`, `mix_audio`, `apply_ducking`, `apply_fade`
- Used by nothing (no consumers yet)

### 14.2 Migration Strategy

**Phase 3 (Current)**:
- `AudioEngine` is introduced alongside `AudioMixer`
- `AudioMixer` remains unchanged for backward compatibility
- No deprecation warnings

**Phase 4 (Future)**:
- `AudioMixer` is marked `#[deprecated]` with migration guide
- All internal uses migrate to `AudioEngine`
- `AudioMixer` retained for external consumers

**Phase 5 (Future)**:
- `AudioMixer` removed if no external consumers
- Or retained as lightweight alternative if needed

### 14.3 Why Retain AudioMixer?

1. **Backward Compatibility**: Existing code may depend on it
2. **Simplicity**: Some use cases only need basic mix/duck/fade
3. **Testing**: Provides comparison baseline for `AudioEngine`
4. **No Cost**: Retaining code has no runtime cost

---

## 15. Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| FFmpeg version differences | High | Medium | Version detection, feature flags |
| Large file memory usage | Medium | Low | Stream processing, temp files |
| Temp file cleanup on error | Low | Medium | `tempfile` crate (auto-cleanup) |
| Concat codec mismatch | Medium | Low | Auto-transcode to PCM (§8.3) |
| Sample rate mismatch in mix | Medium | Low | Resample to 44100 Hz (§12.3) |
| Frame-accurate timing drift | High | Low | ±0.02s tolerance, deterministic processing |
| AITL segment validation | Medium | Low | Strict input validation (§7.1) |

---

## 16. Implementation Order

```
Phase 3.1: format.rs, probe.rs, validate.rs (M1)
Phase 3.2: trim.rs, concat.rs (M2)
Phase 3.3: gain.rs, silence.rs, resample.rs (M3)
Phase 3.4: mixer.rs extensions, engine.rs (M4)
Phase 3.5: aitl.rs, integration tests, benchmarks (M5)
```

---

## 17. Open Questions (Resolved)

### 17.1 Temp File Strategy

**Decision**: Use temp files for all intermediate audio.

**Rationale**:
- Simplicity: No memory management complexity
- Safety: No risk of OOM for large files
- Cleanup: `tempfile` crate auto-deletes on drop
- Performance: Acceptable for batch processing

**Future Optimization**: Memory-mapped files in Phase 4 if profiling shows temp files are a bottleneck.

### 17.2 Concat Codec Handling

**Decision**: Always decode to PCM first, then concatenate.

**Rationale**:
- Codec-agnostic: Works with any input combination
- Deterministic: Same code path for all inputs
- Quality: No generation loss
- Simplicity: Single implementation

**Optimization**: If all inputs have identical codec/sample rate/channels, use stream copy (`-c copy`).

### 17.3 Max Concurrent FFmpeg Processes

**Decision**: Single-threaded (sequential processing).

**Rationale**:
- Simplicity: No concurrency complexity
- Predictability: Deterministic execution order
- Resource Usage: Bounded FFmpeg processes
- Future: Parallelism in Phase 4 if needed

**Implementation**: Process tracks sequentially, mix at end.

### 17.4 Integration with Timeline Renderer

**Decision**: `AudioEngine` is a library called per-scene by timeline renderer.

**Rationale**:
- Clean separation: Audio Engine doesn't know about timeline
- Flexibility: Timeline renderer controls scene iteration
- Testability: Audio Engine can be tested independently
- Performance: Enables future parallel scene processing

**Contract** (§11.4):
- Input: AITL segment + asset path + parameters
- Output: Processed audio file
- Error: `RenderError` with context

---

## 18. References

- ADR-004: FFmpeg Subprocess Architecture
- AITL Schema: NarrationClip.1, MusicClip.1, SFXClip.1, DuckingConfig.1
- Existing: `renderer-audio/src/mixer.rs` (691 lines)
- Existing: `renderer-audio/src/ffmpeg.rs` (305 lines)
- Existing: `renderer-core/src/error.rs` (RenderError)

---

**Document Version**: 2.0
**Created**: 2026-07-27
**Revised**: 2026-07-27
**Status**: Phase 3 Specification — Revised
**Architecture Review**: All findings addressed
