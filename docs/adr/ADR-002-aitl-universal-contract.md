# ADR-002: AITL as Universal Pipeline Contract

**Status:** Accepted
**Date:** 2026-07-12

## Context

Multiple AI stages produce data that must be consumed by downstream stages and the renderer. Without a universal contract, each stage would need to understand the internal formats of other stages, creating tight coupling.

## Decision

All modules communicate exclusively via AITL (AI Timeline Language), a versioned JSON format. No prompts, scripts, or any other format cross module boundaries.

## Consequences

- Any module can be replaced as long as it speaks AITL
- Golden-file testing is trivial: compare AITL output against known-good snapshots
- Pipeline stages can be reordered, parallelized, or distributed
- Slight overhead of serializing/deserializing JSON at each stage boundary
- AITL schema must be versioned carefully
