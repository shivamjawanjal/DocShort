# ADR-003: Timeline Engine as Canonical Data Model

**Status:** Accepted
**Date:** 2026-07-13

## Context

The DocShort pipeline requires both a canonical data model for timeline manipulation (scenes, tracks, segments, temporal ordering) and a generator that assembles the final AITL document from upstream stage outputs. These two responsibilities have fundamentally different concerns:

- The data model must be stable, immutable-friendly, and independently usable for editing, validation, and inspection.
- The generator must orchestrate upstream outputs (script, narration, assets) into a complete AITL document.

Coupling these into a single module would force the data model to carry assembly logic, and the generator to carry data structure definitions, violating single-responsibility and making independent testing difficult.

## Decision

Separate timeline concerns into two distinct modules:

- **Timeline Engine** (Module #24, Layer 3 — Intelligence) — The canonical data model and manipulation API. Defines all timeline dataclasses (RationalTime, TimeRange, Scene, Track, segment types), provides editing operations (insert, remove, move, split, trim), enforces validation rules, manages object identity (UUID4), supports transactions, and handles AITL serialization/deserialization. The Timeline Engine does NOT assemble timelines from upstream outputs.

- **Timeline Generator** (Module #9, Layer 3 — Intelligence) — The assembler that produces the final AITL document. Merges all stage outputs (script, scenes, narration, assets, music) into a complete timeline, assigns transforms and camera motion, configures audio tracks, and validates the final output. The Timeline Generator consumes Timeline Engine data models but does not define them.

## Consequences

- Timeline Engine can be used independently for editing, validation, inspection, and testing without invoking the full pipeline
- Timeline Generator focuses purely on assembly logic and can be replaced or extended without affecting the data model
- Both modules share the same AITL dataclass definitions (Timeline Engine owns them)
- Clear module boundary: Timeline Generator imports from Timeline Engine, never the reverse
- Timeline Engine is initialized before Timeline Generator in the module dependency graph (init order: Config → ProjectManager → AssetManager → Timeline Engine → ... → Timeline Generator)
- Testing is simplified: data model tests (unit) are separate from assembly tests (integration)
