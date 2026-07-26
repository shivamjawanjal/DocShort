# ADR-012: Subtitle Engine Architecture

**Status:** Accepted
**Date:** 2026-07-26
**Authors:** Platform Architecture
**Deciders:** Principal Rendering Architect, Platform Engineer
**Task:** TASK-027

---

## 1. Context

The DocShort Rust renderer contains twelve crates organized by rendering responsibility. Seven are complete and production-hardened: renderer-core, renderer-timeline, renderer-image, renderer-motion, renderer-camera, renderer-effects, renderer-compositor. The eighth, renderer-subtitle, exists with a working implementation but has not undergone production hardening.

### Current Implementation State

The crate contains four source modules with 52 passing tests:

- **lib.rs** (120 lines) — Module declarations, re-exports, inline architecture compliance tests
- **font.rs** (452 lines) — Font loading via ab_glyph, metrics extraction, DPI-aware sizing, hex colour parsing
- **layout.rs** (503 lines) — Word positioning, line breaking at whitespace boundaries, background pill computation, caption style resolution
- **render.rs** (509 lines) — Glyph rasterization via ab_glyph, word-level colour highlighting, background pill drawing, frame buffer validation

The crate depends on renderer-core (for project types and error types) and ab_glyph (for font rasterization). It also declares unused dependencies on serde and tracing.

### Existing Strengths

The rendering pipeline correctly resolves caption styles with defaults, breaks words into lines at whitespace boundaries, positions lines within frame dimensions respecting margins and top or bottom placement, computes background pill rectangles, resolves word-level timing to a highlight index, and rasterizes glyphs with per-character colour selection.

The architecture is stateless: render_caption accepts all inputs and produces output with no hidden global state. The dependency direction is clean: renderer-subtitle depends only on renderer-core and ab_glyph, with no circular dependencies. The use of ab_glyph for font rasterization is appropriate for CPU-based rendering.

### Known Architectural Defects

Three defects were identified during the design review that must be fixed before any feature work:

**Defect 1 — Production panic path.** font.rs line 130 contains an expect() call on the font cache lookup. This is a production panic path. The architecture test for no_unwrap checks for unwrap() but does not catch expect(), creating a false-negative in compliance testing.

**Defect 2 — Silent error swallowing.** layout.rs line 275 calls measure_text_width with unwrap_or(0.0), silently discarding measurement errors. If a word cannot be measured due to corrupted font data or encoding issues, it receives width 0.0 and the layout becomes corrupt without any error indication.

**Defect 3 — Word spacing mismatch.** The break_into_lines function receives a word_spacing parameter from the caller (computed as frame_width multiplied by 0.005), but the position_lines function independently hardcodes word spacing as font_size multiplied by 0.25. These values can disagree, causing line breaking to estimate a different effective line width than the actual positioning uses.

### Why Changes Are Required

The crate lacks a domain-specific error type, using renderer-core's RenderError directly with ad-hoc stage strings. It has no pre-flight validator. It uses the outdated inline test module pattern rather than the modern tests subdirectory structure established by renderer-motion, renderer-camera, and renderer-effects. The architecture compliance tests do not catch expect() calls. Two declared dependencies (serde, tracing) are unused.

### Scope of This ADR

This ADR documents the architectural decisions for TASK-027: which changes to make, which to defer, and which to reject. It covers the production hardening of renderer-subtitle (bug fixes, error type, validator, test modernization) and the controlled feature expansion (animation, caching, karaoke) across three implementation milestones.

---

## 2. Problem Statement

### Production Hardening Goals

renderer-subtitle must meet the same engineering standards as the other renderer crates. This means: a domain-specific error type with structured variants, a stateless validator for pre-flight checks, architecture compliance tests that catch all prohibited patterns (including expect()), modern test infrastructure with boundary, determinism, regression, and stress categories, and removal of unused dependencies.

Three known defects (panic path, silent error swallowing, word spacing mismatch) must be fixed before any new features are added.

### Maintainability Goals

The module structure must remain simple enough for a new contributor to understand in a single reading. The existing three-module structure (font, layout, render) is adequate. Adding infrastructure modules (error, validator) is justified. Adding organizational modules (style, cache, engine) is not justified for the current scope.

The test infrastructure must follow the established repository pattern (architecture, boundary, determinism, regression, stress subdirectories) so that contributors familiar with renderer-motion or renderer-effects can immediately understand the subtitle test suite.

### Future Extensibility

The architecture must accommodate future features without breaking changes: animation (fade, scale, colour), caching (glyph, layout), advanced highlight modes (karaoke, typewriter), font fallback, and subtitle format parsers. Each of these must be addable through additive API changes.

### Performance Expectations

The current implementation without caching handles a 10-word caption at 30fps in approximately 24ms per second of CPU time (15ms for rasterization, 9ms for layout), totaling less than 2% of a single CPU core. This is adequate for the product requirements. Caching is deferred until benchmarks demonstrate measurable benefit.

### Compatibility Requirements

renderer-subtitle must integrate with the existing renderer pipeline: it consumes Caption, WordTiming, and CaptionStyle from renderer-core, produces RGBA pixel data that the renderer orchestrator wraps in a Layer for the compositor, and converts errors to RenderError for the orchestrator's error handling. The crate must not introduce dependencies on renderer-compositor or any other renderer crate beyond renderer-core.

---

## 3. Decision

### 3.1 Overall Architecture Classification

**What:** TASK-027 is classified as Production Hardening and Controlled Feature Expansion. The subtitle renderer will not be rewritten. The existing architecture is preserved. Changes are limited to bug fixes, infrastructure additions, and incremental feature work.

**Why:** The existing implementation makes correct architectural choices (ab_glyph, stateless rendering, integration with renderer-core types). The defects found are fixable without structural changes. A rewrite would introduce regression risk for no architectural benefit.

**Constraints:** All work must be backward-compatible with the existing public API. No existing type signatures may change.

### 3.2 Module Structure

**What:** The crate retains its existing three-module structure (font.rs, layout.rs, render.rs). Two new modules are added: error.rs and validator.rs. No other modules are introduced.

**Why:** Five modules is the correct count for the current scope. The existing three modules have clear, non-overlapping responsibilities. error.rs is needed because every crate requires a domain-specific error type. validator.rs is needed because pre-flight validation is an established repository pattern. Organizational modules (style.rs, cache.rs, engine.rs) would extract functions from their only call sites without functional benefit.

**Constraints:** Contributors must understand that future modules (animation, cache) may be added in later milestones, but only when justified by demonstrated need.

### 3.3 Public API Strategy

**What:** The existing public API is preserved without modification. All changes are additive. The only visibility change is reducing render_words from pub to pub(crate).

**Why:** Existing consumers (the renderer orchestrator) depend on the current function signatures and type definitions. Breaking changes would require coordinating changes across the orchestrator and all test files.

**Constraints:** New types (SubtitleError, SubtitleValidator) must be designed carefully on first introduction, because subsequent changes to their public interface require an API review.

### 3.4 Dependency Rules

**What:** renderer-subtitle may depend on exactly three sources: renderer-core, ab_glyph, and the Rust standard library. The unused dependencies on serde and tracint are removed.

**Why:** renderer-core provides the project types (Caption, WordTiming, CaptionStyle) and error types (RenderError) that subtitle rendering requires. ab_glyph provides font rasterization. The standard library provides HashMap, Vec, String, and other basic types. No other dependencies are needed for the current scope.

**Constraints:** Adding a new external dependency requires a measurable, demonstrable benefit and must be documented. Dependencies like harfbuzz (for RTL shaping) or rustybungen (for emoji) are deferred to future milestones when their benefits are proven.

### 3.5 Ownership Boundaries

**What:** renderer-subtitle owns font loading and caching, caption style resolution, word positioning and line breaking, background pill computation, word-level timing resolution, glyph rasterization onto RGBA buffers, and subtitle-specific validation. renderer-subtitle does not own frame compositing (renderer-compositor), motion transforms (renderer-motion), camera transforms (renderer-camera), visual effects (renderer-effects), timeline scheduling (renderer-timeline), project model definitions (renderer-core), or frame encoding (renderer-encoder).

**Why:** Each renderer crate has a single, well-defined responsibility. The subtitle crate's responsibility is converting caption data into RGBA pixels. All higher-level concerns (compositing, Z-ordering, transforms) belong to the orchestrator and the compositor.

**Constraints:** renderer-subtitle must never import or reference renderer-compositor. Integration happens at the orchestrator level via Layer data.

### 3.6 Rendering Philosophy

**What:** All rendering in renderer-subtitle must be deterministic, stateless, CPU-based, reproducible, and free of hidden global state.

**Why:** Determinism is essential for video rendering: the same inputs must produce the same pixels on every run. Statelessness simplifies testing and reasoning. CPU-based rendering is consistent with the rest of the renderer (motion, effects, compositor are all CPU-based). Reproducibility enables golden-image testing.

**Constraints:** No thread-local storage, no static mutable variables, no singleton patterns, no randomness. The renderer may not use HashMap iteration order for any visible output.

### 3.7 Error Handling Strategy

**What:** A domain-specific SubtitleError type with four variants (Font, Layout, Render, Validation) is introduced. It implements Display, std::error::Error, and FromSubtitleError for RenderError. No production code may use unwrap() or expect().

**Why:** Every other renderer crate has its own error type (CompositionError, EffectError). Using RenderError directly with ad-hoc stage strings is fragile and inconsistent. The four variants cover the distinct failure modes without over-fragmenting (the previous review proposed seven variants; Font and FontParse were merged because font parse failures occur during loading).

**Constraints:** All new error paths must propagate with context. Architecture compliance tests are updated to catch both unwrap() and expect() patterns.

### 3.8 Validation Strategy

**What:** SubtitleValidator provides six pre-flight validation methods: validate_caption, validate_font_size, validate_dpi, validate_timestamps, validate_frame_buffer, validate_color.

**Why:** Validation should prevent errors that cause panics, data corruption, or undefined behaviour. Six rules cover all dangerous cases. The previous review proposed twelve rules; six were rejected as unnecessary (overlapping timings, empty captions, unknown positions, Unicode validation, line length limits, maximum subtitle counts) because the rendering pipeline already handles them gracefully.

**Constraints:** Validation is permissive of edge cases that the rendering pipeline handles correctly. Empty captions return early. Unknown position strings default to Bottom. Non-BMP characters render as .notdef glyphs.

### 3.9 Testing Strategy

**What:** The test infrastructure uses the modern repository pattern: tests subdirectory with architecture, boundary, determinism, regression, and stress submodules. Architecture tests verify no unwrap, no expect, no unsafe, no println, no TODO/FIXME, no mutable statics, no randomness, and no forbidden dependencies.

**Why:** This pattern is established by renderer-motion (TASK-024), renderer-camera (TASK-025), and renderer-effects (TASK-026). Consistency enables contributors to navigate any renderer crate's tests identically. The no-expect check is added because the current tests miss the expect() call in font.rs.

**Constraints:** Adding a new source module requires one line addition to the ALL_MODULES const. The production_code() helper must strip both #[cfg(test)] and doc comments.

### 3.10 Performance Philosophy

**What:** Correctness is the first priority. Performance optimization occurs only after measurement demonstrates a need. Glyph caching and layout caching are deferred until benchmarks show they are necessary.

**Why:** The current implementation without caching handles the product requirements (less than 2% of a CPU core at 30fps). Premature optimization adds complexity without proven value. When caching is added, it should be a simple HashMap with manual clear(), not an LRU cache with eviction policies.

**Constraints:** Benchmarks must be established before caching is implemented. The benchmark suite measures end-to-end render time, layout time, and glyph rasterization time.

### 3.11 Extensibility Strategy

**What:** The architecture accommodates future features through additive API changes. Animation parameters will be added to render_caption. Caching will be introduced as optional state managed by the caller. Format parsers will be a separate task producing Caption instances.

**Why:** Additive changes preserve backward compatibility. The free-function API can be wrapped in a trait implementation when GPU rendering is needed, without breaking existing code. The flat layout-then-render pipeline naturally accommodates animation by adding pre-render processing (opacity, colour interpolation) without restructuring.

**Constraints:** Each future feature must be designed to fit the existing module structure. Features that would require restructuring the core pipeline require an ADR update.

---

## 4. Alternatives Considered

### 4.1 Complete Rewrite

**Description:** Discard the existing implementation and rebuild renderer-subtitle from scratch with a new module structure, new API, and new test suite.

**Advantages:** Opportunity to fix all defects at once. Clean slate for design decisions. No legacy code to maintain.

**Disadvantages:** High regression risk. Existing 52 tests would need to be rewritten. The current code makes correct architectural choices that would be re-discovered. Timeline impact: estimated 14 days versus 8 days for hardening.

**Reason for Rejection:** The existing implementation makes correct architectural choices (ab_glyph, stateless rendering, renderer-core integration). The three defects found are fixable in under one day. A rewrite would spend two weeks re-discovering decisions that are already documented.

### 4.2 SubtitleEngine Wrapper Struct

**Description:** Introduce a SubtitleEngine struct owning FontCache, GlyphCache, and LayoutCache, following the EffectsEngine pattern. The struct would expose a render_frame method that encapsulates the full pipeline.

**Advantages:** Encapsulates state. Convenient single-call API. Follows the EffectsEngine pattern familiar to existing contributors.

**Disadvantages:** The caller (renderer orchestrator) already manages font loading and passes CachedFont to render_caption. The wrapper struct adds indirection without functional benefit. The EffectsEngine pattern works because effects have complex state (multiple effects, pipeline ordering, validation). Subtitles are simpler: one font, one render call per frame. Testing becomes harder because the struct couples font management with rendering.

**Reason for Rejection:** The free-function API is simpler and sufficient. If caching is needed in the future, the state can live in the orchestrator without a new crate-level abstraction.

### 4.3 Scene Graph Subtitle Renderer

**Description:** Build a tree of TextNode, GroupNode, and TransformNode objects. Render by traversing the graph, applying transforms, and compositing nodes.

**Advantages:** Highly extensible. Supports hierarchical transforms. Natural model for complex layouts.

**Disadvantages:** Subtitle content is a flat list of words with timing data. There is no hierarchical structure to model. A scene graph adds complexity (node allocation, visitor patterns, dirty tracking) without corresponding benefit. Over-engineered for the data model.

**Reason for Rejection:** The flat layout-then-render pipeline is the correct abstraction for a list of words. Scene graphs are for hierarchical scene composition, which subtitles are not.

### 4.4 Renderer Trait Abstraction

**Description:** Define a SubtitleRenderer trait with render_frame as the required method. Implement it for a CPU renderer now and leave room for a GPU renderer later.

**Advantages:** GPU renderer swap-in. Future-proof. Clean abstraction boundary.

**Disadvantages:** There is no GPU renderer and no concrete plan for one. Adding a trait for a hypothetical future implementation is premature abstraction. Traits add complexity (associated types, lifetimes, dynamic dispatch) without current benefit. The free-function API can be wrapped in a trait implementation trivially when needed.

**Reason for Rejection:** Premature abstraction. The free-function API is already swappable. When a GPU renderer exists, the trait can be introduced without breaking existing code.

### 4.5 Nine-Module Architecture

**Description:** Expand from three modules to nine: lib, font, layout, render, error, validator, style, cache, engine.

**Advantages:** Separation of concerns. Each module has a single responsibility. Style resolution separated from layout. Caching isolated in its own module.

**Disadvantages:** style.rs would extract resolve_style and parse_hex_color from their only call sites, creating import churn for zero functional benefit. cache.rs is premature optimization. engine.rs is over-engineering. Five modules is the correct count; nine is over-engineered for the current scope.

**Reason for Rejection:** Module count should match complexity. The current three modules plus two infrastructure modules (error, validator) is appropriate. Organizational modules can be added later if the codebase grows to justify them.

### 4.6 Premature Caching

**Description:** Add GlyphCache and LayoutCache in the first implementation milestone, before benchmarks demonstrate the need.

**Advantages:** Potential performance improvement. Cache infrastructure ready from day one.

**Disadvantages:** The current implementation works correctly without caching. Measured performance (less than 2% of a CPU core at 30fps) does not justify the added complexity. Caching introduces invalidation concerns, memory management, and additional test surface. Premature optimization violates the principle of measure before optimizing.

**Reason for Rejection:** The performance is adequate. Caching will be added when benchmarks demonstrate measurable benefit, not before.

### 4.7 GPU-First Implementation

**Description:** Use wgpu or a similar framework for GPU-accelerated text rendering from the start.

**Advantages:** Higher throughput for text rendering. Offloads work from CPU. Natural path for future GPU renderer.

**Disadvantages:** The renderer's current architecture is CPU-based (motion, effects, compositor are all CPU-based). Introducing GPU text rendering would require wgpu integration, shader development, texture atlas management, and a fundamentally different architecture. The product requirements do not specify GPU rendering. This would be a complete rewrite, not hardening.

**Reason for Rejection:** Fundamentally incompatible with the current CPU-based renderer architecture. Deferred indefinitely until the renderer adopts a GPU pipeline.

---

## 5. Consequences

### Benefits

**Stable API.** Existing consumers of render_caption, CachedFont, FontCache, and related types are unaffected by any TASK-027 work. The API strategy is additive-only.

**Simple architecture.** Five modules (three existing, two new) with clear responsibilities. No wrapper structs, no trait abstractions, no scene graphs. A new contributor can understand the full module structure in a single reading.

**Easier maintenance.** Fewer modules means fewer files to understand, fewer import paths, and fewer architectural decisions. The error type and validator follow established patterns from renderer-effects and renderer-compositor.

**Deterministic rendering.** The stateless, no-randomness design guarantees reproducible output, which is essential for video rendering and golden-image testing.

**Low regression risk.** Bug fixes and additive changes have minimal blast radius. No structural refactoring means no risk of breaking working code. Each milestone is independently shippable.

**Incremental evolution.** M1 (hardening) fixes defects and adds infrastructure. M2 (animation and caching) adds features. M3 (karaoke and typewriter) adds advanced modes. Each builds on the previous without modifying its decisions.

**Consistent with established patterns.** The error type follows CompositionError and EffectError. The validator follows CompositionValidator and EffectValidator. The test infrastructure follows renderer-motion, renderer-camera, and renderer-effects.

### Trade-offs

**No animation in M1.** Fade in, fade out, scale animation, and colour animation are deferred to M2. The first milestone produces no new visual features, only infrastructure improvements.

**No caching in M1.** Glyph and layout caching are deferred until benchmarks demonstrate need. The first milestone may not meet aggressive performance targets if they exist.

**CPU-only rendering.** All text rasterization happens on the CPU via ab_glyph. For high-resolution output (4K) or high frame rate content (60fps), this may become a bottleneck. GPU text rendering is deferred indefinitely.

**Limited Unicode support.** ab_glyph handles BMP characters correctly but produces .notdef glyphs for non-BMP characters (some emoji, historical scripts, rare CJK). This is documented as a known limitation.

**No RTL text shaping.** Arabic, Hebrew, and other right-to-left scripts render incorrectly. The product scope is English narration. RTL support requires HarfBuzz integration, which is deferred.

**No cross-platform pixel-perfect guarantee.** Font metric extraction may differ slightly across platforms (FreeType vs DirectWrite). Golden layout tests may need per-platform baselines. This is documented as a known limitation.

**Future work required.** Animation, caching, karaoke, font fallback, and format parsers are all deferred work items that will require additional milestones.

---

## 6. Architecture Invariants

The following invariants define the permanent architectural contract for renderer-subtitle. They should only be changed through a future ADR.

1. **Rendering must remain deterministic.** Identical inputs must produce identical outputs. No randomness, no iteration-order dependencies, no platform-specific behaviour in the rendering pipeline.

2. **Rendering must remain stateless.** The render_caption function accepts all inputs and produces output. No hidden global state, no interior mutability, no thread-local storage.

3. **Layout and rendering remain separate responsibilities.** layout_caption produces a CaptionLayout value object. render_caption consumes it. This separation enables layout caching and independent testing.

4. **No production unwrap() or expect().** All error paths must propagate with context. Architecture compliance tests verify this invariant for both patterns.

5. **renderer-subtitle remains independent of renderer-compositor.** The subtitle crate never imports or references the compositor. Integration happens at the orchestrator level via Layer data.

6. **The Caption model lives in renderer-core.** renderer-subtitle does not define its own subtitle data model. It consumes Caption, WordTiming, and CaptionStyle from renderer_core::project.

7. **Public API changes are additive.** Existing public types and functions must not be modified in breaking ways. New types and functions may be added.

8. **Benchmark before optimisation.** Caching, SIMD, parallelism, and other performance techniques are introduced only after measurements demonstrate they are needed.

9. **Keep dependencies minimal.** renderer-subtitle depends on renderer-core, ab_glyph, and the standard library. New dependencies require documented justification.

---

## 7. Cross References

- **TASK-027** — Subtitle Engine (Sprint 7+, estimated 8 days across 3 milestones)
- **TASK-027.1** — Subtitle Format Parsers (SRT, WebVTT — separate task, not part of TASK-027)
- **PRD.md** — Feature 8.5 (Subtitle Generation), Goal #4 (Animated Subtitles), v1.0 Release Criteria
- **MODULES.md** — Section 15 (Subtitle Engine), Section 11 (Renderer orchestration)
- **DEPENDENCY_GRAPH.md** — Subtitle Engine depends on nothing; used by Renderer
- **TASK_QUEUE.md** — TASK-027 listed in Future Sprints
- **CURRENT_STATE.md** — Version 0.42.0, Sprint 7
- **ROADMAP_STATUS.md** — Subtitle Engine: Pending, Phase 3
- **ADR-001** — Three-Language Architecture (Rust for rendering)
- **ADR-002** — AITL as Universal Pipeline Contract
- **ADR-003** — Timeline Engine as Canonical Data Model (Caption model defined in renderer-core via project.rs)

---

## 8. Decision Status

**Accepted**

This ADR was reviewed by the Principal Rendering Architect and Platform Engineer on 2026-07-26. All architectural decisions were validated against the existing codebase, the product requirements, and the established engineering patterns. The ADR supersedes the preliminary design review recommendations (nine modules, SubtitleEngine wrapper, 14-day plan) and represents the final architectural contract for TASK-027.

---

## 9. Future Revisions

The following items are intentionally deferred. They are not current implementation requirements but are anticipated future work that the architecture is designed to accommodate.

### Deferred to M2

- **Glyph cache** — Simple HashMap keyed on (GlyphId, font_size, color) with manual clear(). Deferred until benchmarks show rasterization is a bottleneck.
- **Layout cache** — Simple HashMap keyed on (caption_hash, frame_width, frame_height) with manual clear(). Deferred until benchmarks show layout computation is a bottleneck.
- **Animation (fade, scale, colour)** — AnimationParams struct added to render_caption. Opacity interpolation, scale interpolation, and per-channel colour lerp. Feature work, not infrastructure.
- **Configurable pill colour** — Add pill_color field to ResolvedStyle with default [0, 0, 0, 160].
- **Font re-parsing optimization** — Restructure break_into_lines to accept a pre-parsed ScaledFont reference instead of raw font bytes.

### Deferred to M3

- **Karaoke highlight mode** — Highlight sweeps across word width over time. Requires HighlightMode enum.
- **Typewriter highlight mode** — Words appear one at a time based on timing.
- **Font fallback chain** — FontCache tries primary font, then fallback fonts on missing glyph.

### Deferred to TASK-027.1

- **SRT subtitle parser** — Parse SRT files into Vec of Caption.
- **WebVTT subtitle parser** — Parse WebVTT files into Vec of Caption.
- **SubtitleParser trait** — Common interface for all format parsers.

### Deferred Indefinitely

- **GPU text rendering** — Requires wgpu integration, shader development, texture atlas management. Deferred until the renderer adopts a GPU pipeline.
- **RTL text shaping** — Requires HarfBuzz or equivalent. Product scope is English narration.
- **Emoji rendering** — ab_glyph does not support color emoji. Requires rustybungen or equivalent.
- **ASS/SSA subtitle format** — Complex format with style overrides, positioning, animations. Deferred until basic format parsers are proven.

---

## Revision History

| Date | Author | Change |
|------|--------|--------|
| 2026-07-26 | Platform Architecture | Initial ADR — accepted |
