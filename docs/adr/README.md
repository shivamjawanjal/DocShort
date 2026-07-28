# Architecture Decision Records

This directory contains Architecture Decision Records (ADRs) for DocShort AI.

## What is an ADR?

An ADR documents a significant architectural decision, including the context, options considered, and the chosen approach. ADRs are immutable — once accepted, they are never modified.

## ADR Status

- **Proposed** — Under review
- **Accepted** — Decision made
- **Deprecated** — Superseded by a later ADR
- **Superseded** — Replaced by another ADR

## Process

1. Create a new ADR file: `docs/adr/ADR-<number>-<title>.md`
2. Add it to the index below
3. Submit as a PR with label `status: needs review`

## Index

| ID | Title | Status |
|---|---|---|
| 001 | Use three-language architecture (Python + Rust + C++) | Accepted |
| 002 | Use AITL JSON as universal pipeline contract | Accepted |
| 003 | Separate Timeline Engine (data model) from Timeline Generator (assembler) | Accepted |
| 004 | FFmpeg subprocess as canonical media backend (supersedes ADR-001 C++ FFI) | Accepted |
| 005 | Consolidate ffprobe probing into renderer-encoder | Proposed |
