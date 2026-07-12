# DocuShort AI — Product Requirements Document (MVP)

**Status:** Draft v1  
**Author:** Lead Product Architect  
**Reviewer:** CTO  
**Date:** 2026-07-12

---

## 1. Product Vision

DocuShort AI turns a single topic into a finished documentary-style short video (30 seconds to 2 minutes) with zero manual editing. The user provides a topic; the system does the rest — research, scripting, narration, asset selection, subtitles, motion graphics, music, and rendering — in a single offline pipeline.

Long-term, DocuShort evolves into a full AI Documentary Studio capable of producing multi-scene, long-form documentaries with branching narratives, style presets, and fine-grained editorial control. The MVP is the smallest viable step toward that vision.

---

## 2. Problem Statement

Creating a documentary video today requires:

- Research and scriptwriting
- Narration recording or voice talent
- Sourcing or creating visuals (stock footage, images, motion graphics)
- Video editing, transitions, subtitles, and color grading
- Audio mixing (narration + music + sound design)

This process takes hours to days per video and requires expertise in multiple disciplines. Individual creators, educators, and small channels are priced out of documentary production.

Existing AI video tools either produce generic slideshows, require heavy manual assembly, or are locked behind expensive cloud subscriptions with watermarked outputs.

**There is no open, offline-first tool that accepts a topic and outputs a production-ready documentary MP4 in a single pass.**

---

## 3. Target Users

| Segment | Description |
|---|---|
| Documentary YouTubers | Creators running faceless documentary channels on history, science, tech, true crime, nature |
| Educational content creators | Teachers and edutubers producing lesson-based short documentaries |
| History creators | Niche channels focused on historical events, timelines, biographical profiles |
| Science creators | Channels covering physics, biology, space, technology explainers |
| Students | Producing video projects for assignments and presentations |
| Teachers | Creating engaging classroom material quickly |

---

## 4. User Personas

### Persona A — Alex (The Faceless YouTuber)

- **Demographics:** 28, male, runs a "History in 60 Seconds" channel with 50K subscribers
- **Goal:** Publish one documentary short per day across YouTube Shorts, TikTok, and Instagram Reels
- **Pain point:** Spends 4+ hours per video researching, scripting, sourcing clips, and editing. Cannot scale output alone.
- **Why DocuShort:** Cuts production time from 4 hours to 5 minutes. Consistent quality. No editing skills needed.

### Persona B — Priya (The Educator)

- **Demographics:** 34, female, high school science teacher
- **Goal:** Create 90-second documentary clips explaining concepts like photosynthesis, black holes, or the water cycle for classroom use
- **Pain point:** No video production budget at school. Existing tools require learning curves she doesn't have time for.
- **Why DocuShort:** Type a topic, get a video. Works offline in the classroom. No subscription needed.

### Persona C — Marcus (The College Student)

- **Demographics:** 21, male, history major
- **Goal:** Produce a 2-minute documentary for a final project on the fall of the Roman Empire
- **Pain point:** Zero video editing experience. Can't afford freelance editors.
- **Why DocuShort:** Generates a polished, citation-ready video from his topic in minutes.

---

## 5. Goals (MVP)

1. **Single-input-to-video:** Accept a topic string and output a finished MP4 in one pipeline run.
2. **Professional narration:** Generate natural-sounding voiceover via Whisper/TTS, not robotic text-to-speech.
3. **Context-aware visuals:** Select or generate images/video clips relevant to each script segment — not random stock.
4. **Animated subtitles:** Word-level or phrase-level caption highlighting synced to narration.
5. **Motion graphics:** Ken Burns effects on images, smooth transitions between scenes, optional lower thirds.
6. **Music bed:** Auto-selected background music that matches the documentary tone.
7. **Output duration control:** User specifies target length (30s–120s); system constructs script and pacing to match.
8. **Works fully offline:** No cloud dependency for core pipeline. All models and assets local.

---

## 6. Non-Goals (MVP)

- No user accounts or authentication
- No multi-user collaboration
- No cloud rendering service
- No web UI (CLI or simple local GUI only)
- No real-time preview timeline
- No custom branding / watermarks
- No long-form support (videos longer than 2 minutes)
- No multi-language narration
- No AI avatar / talking head
- No automated YouTube upload
- No analytics or A/B testing
- No fact-checking or citation verification
- No 4K output (1080p max for MVP)

---

## 7. Success Metrics

| Metric | Target (MVP) |
|---|---|
| Time from topic to rendered video | < 10 minutes (on consumer hardware) |
| Output resolution | 1080p @ 30fps |
| Narration naturalness (subjective rating) | ≥ 4 / 5 across test users |
| Visual relevance (does imagery match script)? | ≥ 80% approval in user testing |
| First-run success rate (no errors) | ≥ 90% |
| Average output length | Within ±15% of user-specified target |
| File size | < 50 MB per minute of output |

---

## 8. MVP Features

### 8.1 Topic Input

- Accept a plain-text topic (e.g., "The Rise of Artificial Intelligence")
- Accept optional duration target (30–120 seconds)
- Accept optional tone/style hint (educational, cinematic, archival)

### 8.2 AI Script Generation

- Uses Grok API (or equivalent LLM) to produce a documentary-style script
- Script is structured into scenes with narration text per scene
- Each scene has a visual suggestion hint embedded (e.g., "Show early computers", "Show modern AI chips")

### 8.3 Asset Selection & Generation

- **Images:** Download relevant images from open sources (Pexels, Unsplash) based on scene hints
- **Video clips:** Select short stock video clips for scenes where motion is appropriate
- **Fallback:** Generate images via local Stable Diffusion if no suitable stock found
- Each asset is cached locally to avoid re-download

### 8.4 Narration Generation

- Use WhisperX or local TTS (e.g., Coqui, Piper) to generate voiceover from the script
- Voice selection: default neutral-documentary tone; one alternate voice for MVP
- Narration timestamps are exported for subtitle sync

### 8.5 Subtitle Generation (Animated Captions)

- Burn subtitles into video frames using FFmpeg drawtext or a compositor
- Word-level or phrase-level highlighting in sync with narration timestamps
- Font: clean sans-serif (e.g., Inter, Roboto)
- Style: white text with dark drop shadow, positioned bottom-center

### 8.6 Motion & Effects

- Ken Burns slow-pan/zoom on static images
- Crossfade transitions between scenes (0.5s default)
- Lower-third text overlay for scene titles (optional, configurable)
- Motion is driven by a YAML timeline config generated by the planner

### 8.7 Music Bed

- Select background music from a local library of royalty-free tracks
- Music is ducked under narration (narration at -3dB, music at -20dB baseline)
- Track selection based on tone (cinematic, uplifting, mysterious, neutral)
- Fade in/out at beginning and end

### 8.8 Rendering

- Final assembly via FFmpeg
- Output: MP4 (H.264, 1080p, 30fps, AAC audio)
- Intermediate artifacts (script JSON, audio WAV, subtitle SRT, timeline YAML) are preserved for debugging

### 8.9 Pipeline Orchestration

- A single entry point (CLI: `docushort --topic "..." --duration 90`)
- Each stage is isolated and can be re-run independently
- Pipeline state is logged to a JSON file for reproducibility

---

## 9. Future Features (Post-MVP)

| Feature | Description |
|---|---|
| Long-form mode | 5–30 minute documentaries with multi-act structure |
| Custom voice cloning | Upload 30s of audio to clone a voice |
| Multi-language | Narration and subtitles in 10+ languages |
| Style presets | "BBC Documentary", "Vox Explainer", "60 Minutes" |
| AI visual generation | Full scene generation via local video diffusion models |
| Web GUI | Browser-based drag-and-drop editing |
| Template library | Pre-built documentary structures for history, science, biography, etc. |
| Bulk generation | CSV of topics → batch of videos |
| Custom intro/outro | Uploadable branding |
| Chapter markers | YouTube chapter support in output |
| Thumbnail generation | Auto-generated thumbnail from key frame |
| Script editing | Edit AI-generated script before rendering (not just topic input) |

---

## 10. Competitive Advantage

| Differentiator | DocuShort AI | Competitors (FluxNote, Kutly, StoryShort, etc.) |
|---|---|---|
| **Offline-first** | Entire pipeline runs locally. No cloud dependency. | All are cloud-only SaaS products. |
| **No subscription** | One-time free tool. No credits, no tiers, no watermarks. | $15–$30/mo for Pro plans. Watermarks on free tiers. |
| **Open pipeline** | Each stage produces inspectable intermediate files (JSON, YAML, SRT, WAV). Full transparency. | Black-box generation. No access to intermediate artifacts. |
| **Tech stack fit** | Python + Rust + C++ + FFmpeg = fast, native, composable. | Web-first stacks (Node.js, Docker). Heavier, slower. |
| **Duration precision** | Script is constructed to hit a specific target duration (±15%). | Most competitors only offer preset lengths (30s, 60s). |
| **Motion-first** | Ken Burns, transitions, animated captions, lower thirds built in. | Many competitors produce static slideshows with voiceover. |

The core thesis: **a locally-run, transparent, composable pipeline that outputs a production-ready documentary is the gap in the market.** Everyone else is building walled-garden SaaS products.

---

## 11. User Workflow (Happy Path)

```
1. User runs: docushort --topic "The Rise of Artificial Intelligence" --duration 90

2. [Plan]     LLM generates a 90-second script divided into 4-6 scenes
              → output: plan.json

3. [Narrate]  TTS generates voiceover audio from script
              → output: narration.wav, timestamps.json

4. [Visuals]  For each scene: download relevant stock image/clip or generate via SD
              → output: assets/scene_*.{jpg,mp4}

5. [Timeline] Planner creates a timeline YAML with per-scene duration, asset, transition, effect
              → output: timeline.yaml

6. [Subs]     Generate subtitle SRT with word-level timing from narration timestamps
              → output: captions.srt

7. [Music]    Select and duck royalty-free background music
              → output: music_processed.wav

8. [Render]   FFmpeg composites everything → final MP4
              → output: docushort_rise_of_ai.mp4

Total: < 10 minutes on consumer hardware
```

---

## 12. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| LLM generates poor or factually wrong scripts | High | Script is inspectable before render. User can re-run with custom prompt. MVP does not claim factual accuracy. |
| Stock asset search returns irrelevant visuals | Medium | Scene-level hint system. Fallback to local Stable Diffusion generation. |
| TTS narration sounds unnatural | Medium | Use high-quality local TTS models. Provide voice sample selection. |
| Rendering fails on low-spec hardware | Medium | Document minimum requirements (8GB RAM, GPU optional). Graceful fallback to CPU-only rendering. |
| Copyright liability from downloaded assets | Low | Use only permissively-licensed sources (Pexels, Unsplash, CC0). Clearly document asset provenance. |
| Pipeline takes longer than 10 minutes | Medium | Parallelize asset downloading. Optimize FFmpeg encoding presets for speed over file size. |

---

## 13. Constraints

- **Local execution only.** No cloud services in the MVP pipeline. LLM calls (Grok API) are the single exception and can be swapped for a local model in a future iteration.
- **Consumer hardware target.** Must run on a laptop with 8GB RAM, no GPU required (GPU optional for acceleration).
- **No runtime dependencies beyond what is documented.** User installs Python + Rust + FFmpeg + Whisper models and runs.
- **Output is 1080p max.** No 4K upscaling in MVP.
- **Single-threaded pipeline.** No distributed processing or job queues.

---

## 14. Development Philosophy

1. **Ship the pipeline, not the platform.** The MVP is a command-line tool that works end to end. A web GUI is a future concern.
2. **Intermediate files are public.** Every stage writes human-readable artifacts (JSON, YAML, SRT, WAV). Debugging and customization are first-class citizens.
3. **Fast iteration.** Each stage is independently runnable. Change the script without re-downloading visuals. Change the music without re-rendering narration.
4. **Composable over monolithic.** The pipeline is a directed acyclic graph of stages. New stages can be inserted (e.g., "add intro clip" without touching the rest).
5. **Optimize for correctness first, speed second.** Generate correct output; then profile and optimize hot paths.

---

## 15. Product Principles

1. **One topic, one video.** The user types a subject and gets a finished MP4. No multi-step wizards, no dashboards, no signup.
2. **Default professional.** Default settings produce a watchable documentary. Customization is optional, not required.
3. **Offline by default.** The tool works without internet after the initial model download. The user owns their data and their pipeline.
4. **Transparent.** Every decision the AI makes (script, visuals, timing) is inspectable and editable in plain-text files.
5. **No lock-in.** Intermediate artifacts are standard formats (JSON, YAML, SRT, WAV, MP4). No proprietary binary formats.

---

## 16. Version Roadmap

| Version | Focus | Key Deliverables |
|---|---|---|
| **v0.1 — Core Pipeline** | End-to-end topic → MP4 | CLI entry point, LLM script gen, TTS narration, stock image download, FFmpeg assembly, basic Ken Burns, static subtitles, one music track |
| **v0.2 — Quality Pass** | Better visuals, audio, subtitles | Animated word-level captions, music ducking, scene transitions, lower thirds, multiple voice options, image generation fallback |
| **v0.3 — UX & Config** | Usability and customization | YAML config file, tone/style presets, custom intro/outro support, batch mode (CSV input), progress logging, error recovery |
| **v0.4 — Local LLM** | Remove API dependency | Swap Grok API for local LLM (Llama, Mistral, etc.). Fully offline pipeline. |
| **v1.0 — Stable Release** | Production-ready | Tested on Windows/macOS/Linux. Documentation. Example outputs. Model download script. |

---

## 17. Feature Priority (MVP Must-Have vs. Nice-to-Have)

### Must-Have (v0.1)

- [ ] Topic → script generation (LLM)
- [ ] Script → narration (TTS with timestamps)
- [ ] Scene-aware visual selection (stock download)
- [ ] FFmpeg composite: images + narration + music + static subs
- [ ] Basic Ken Burns effect on images
- [ ] Background music bed
- [ ] 1080p MP4 output
- [ ] CLI entry point
- [ ] Pipeline state logging (JSON per stage)

### Nice-to-Have (v0.2+)

- [ ] Animated word-level subtitles
- [ ] Music ducking (sidechain compression)
- [ ] Crossfade transitions
- [ ] Lower-third scene titles
- [ ] Multiple TTS voice options
- [ ] Local image generation fallback (Stable Diffusion)
- [ ] YAML config file for defaults
- [ ] Tone/style presets
- [ ] Batch CSV mode
- [ ] Error recovery / resume

---

## 18. Product Summary

DocuShort AI is an offline, open-pipeline documentary video generator that accepts a topic and outputs a professional short documentary (30–120 seconds) as a finished MP4. It uses LLMs for scriptwriting, TTS for narration, stock imagery for visuals, and FFmpeg for final composition — all orchestrated through a single CLI command.

It is designed for individual creators, educators, and students who need high-quality documentary shorts without editing skills, cloud subscriptions, or manual assembly.

The MVP (v0.1) focuses on a working end-to-end pipeline. Quality enhancements, configurability, and full offline capability come in subsequent iterations.

**The goal is not to build a SaaS platform. The goal is to build the best local documentary generator — and give it away.**
