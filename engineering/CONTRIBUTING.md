# Engineering Contributing Guide

This file supplements the project-wide [CONTRIBUTING.md](../CONTRIBUTING.md) with engineering-specific practices.

## Branch Naming

| Pattern | Example |
|---|---|
| `feature/<module>-<description>` | `feature/cli-topic-flag` |
| `fix/<module>-<description>` | `fix/renderer-frame-offset` |
| `docs/<description>` | `docs/asset-manager-readme` |
| `chore/<description>` | `chore/upgrade-ffmpeg-libs` |

## Task Specification

All implementation work must be driven by a task specification document in `tasks/`. See [tasks/README.md](../tasks/README.md) for the full task lifecycle, status definitions, and workflow.

Before starting any implementation:
1. Verify the task has status **READY**.
2. Read the full task specification.
3. Read all referenced repository files.
4. Update the task status to **IN PROGRESS**.
5. After implementation, move through REVIEW → DONE → ARCHIVED.

## Commit Scope Reference

| Scope | Module |
|---|---|
| `cli` | CLI module |
| `config` | Configuration |
| `project` | Project Manager |
| `workflow` | Workflow Engine |
| `plugins` | Plugin Manager |
| `templates` | Template Manager |
| `director` | AI Director |
| `script` | Script Generator |
| `planner` | Scene Planner |
| `narration` | TTS / Narration Gen |
| `assets` | Asset Manager |
| `timeline` | Timeline Generator |
| `validator` | AITL Validator |
| `renderer` | Rust Renderer |
| `motion` | Motion Engine |
| `camera` | Camera Engine |
| `effects` | Effects Engine |
| `subtitle` | Subtitle Engine |
| `audio` | Audio Engine (Rust, FFmpeg subprocess) |
| `ffmpeg` | FFmpeg Engine (Rust, FFmpeg subprocess) |
| `exporter` | Exporter |
| `aitl` | AITL spec/schema |
| `okf` | Open Knowledge Framework |
| `docs` | Documentation |
| `build` | Build system |
| `ci` | CI/CD |
| `deps` | Dependency updates |
