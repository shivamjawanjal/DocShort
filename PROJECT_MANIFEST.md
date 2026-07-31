# DocShort AI — Project Manifest

**Version:** 0.2.0

**Mission:** Generate documentary-style short videos (30s–2min) from a single topic using AI.

**Languages:** Python (AI/planning), Rust (rendering, audio/encoding via FFmpeg subprocess)

**Primary AI Model:** Grok API (MVP); local LLM support planned

**Renderer:** Rust — standalone binary invoked as subprocess

**Intermediate Format:** AITL (AI Timeline Language) — JSON-based, versioned, extensible

**Knowledge Framework:** OKF (Open Knowledge Framework)

---

## Current Milestone

Sprint 1 — Core Infrastructure

## Current Task

TASK-009A: Engineering Task Management System

## Sprint 1 Tasks

| Task | Priority | Status |
|---|---|---|
| TASK-007: Configuration System | Critical | DONE |
| TASK-008: Logging Framework | High | PLANNED |
| TASK-009: CLI Framework | High | PLANNED |
| TASK-010: Project Manager | High | PLANNED |
| TASK-011: AITL SDK | High | PLANNED |
| TASK-012: Asset Manager | Medium | PLANNED |
| TASK-013: Plugin System | Medium | PLANNED |

## Repository Structure

```
tasks/                 ← Engineering task specifications
  README.md
  TEMPLATE.md
  Sprint-1/
  Sprint-2/
  Backlog/
  Archive/
```

See [tasks/README.md](tasks/README.md) for the task lifecycle and workflow.
