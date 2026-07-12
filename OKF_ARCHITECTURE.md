# DocShort OKF Architecture

**Open Knowledge Framework v1.0**  
**Last updated:** 2026-07-12  
**Status:** Approved  
**Author:** Lead Knowledge Architect  

---

## 1. Purpose

The DocShort OKF is a structured directory-of-markdown-files framework that serves as the single source of truth for all non-code knowledge in the DocShort AI project. It stores domain knowledge, conventions, prompts, agent configurations, workflow designs, and skills in a format that is simultaneously:

- Readable by humans without special tools
- Parseable by AI agents without custom SDKs
- Diffable and versionable in git
- Portable across environments

This document describes the top-level architecture, the principle of Progressive Discovery, and the contracts that govern how agents and humans interact with the OKF.

---

## 2. Guiding Principles

### 2.1 Progressive Discovery

Knowledge is not dumped on the reader all at once. The OKF is organized such that a reader (human or AI) starts with a minimal map of what exists, then drill down into exactly what is needed for the task.

Each domain directory inside `knowledge/` contains an `index.md` that surfaces its contents. Concept files link to each other. The goal: a new agent can understand where things live within seconds of reading the top-level index files, without loading hundreds of files.

### 2.2 Single Source of Truth

Each piece of domain knowledge, convention, decision, or configuration lives in exactly one file and is cross-referenced from other files. There is no duplication.

### 2.3 Agent-Readable by Default

All content must be parseable by AI agents without custom SDKs. YAML frontmatter carries metadata. Markdown body uses structural elements (headings, lists, tables, fenced code blocks). Cross-references use root-relative paths. Dates are ISO 8601.

### 2.4 Humans are First-Class Citizens

All content is readable by humans without tools. The format is plain markdown with no custom DSL. Templates exist for each content type so humans know exactly what to fill in.

---

## 3. Top-level folder hierarchy

```
DocShort/
├── .okf/                   ← internal OKF support files (config, registry, scripts)
│   ├── README.md           ← quick-start guide to the OKF
│   ├── config.yaml         ← OKF version, default settings
│   ├── registry.yaml       ← controlled vocabulary of types and tags
│   ├── schemas/            ← JSON schema files for frontmatter validation
│   └── scripts/            ← validation and automation scripts
│
├── knowledge/              ← all durable domain knowledge
│   ├── index.md            ← master index of all domain folders
│   ├── editing/            ← video editing domain knowledge
│   ├── documentary/        ← documentary structure, pacing, narrative techniques
│   ├── storytelling/       ← narrative design, script structure, hooks, acts
│   ├── cinematography/     ← camera language, visual composition
│   ├── typography/         ← font selection, subtitle styling, text layout
│   ├── subtitles/          ← caption generation, timing, formats, animation
│   ├── motion/             ← Ken Burns, transitions, motion graphics
│   ├── camera/             ← shot types, angles, movement (virtual camera)
│   ├── audio/              ← narration, music, ducking, mixing
│   ├── ffmpeg/             ← FFmpeg filter graphs, encoding, compositing
│   ├── rust/               ← Rust-specific conventions and modules
│   ├── cpp/                ← C++-specific conventions and modules
│   ├── python/             ← Python-specific conventions and modules
│   └── ai/                 ← AI model knowledge (LLMs, TTS, Whisper)
│
├── skills/                 ← executable, shareable skill definitions
│   ├── index.md            ← master index of all skills
│   ├── director.skill.md   ← orchestrates the full pipeline
│   ├── planner.skill.md    ← script and scene planning
│   ├── motion.skill.md     ← motion graphics and transitions
│   ├── subtitle.skill.md   ← subtitle generation and animation
│   ├── renderer.skill.md   ← FFmpeg compositing and encoding
│   ├── ffmpeg.skill.md     ← FFmpeg utility operations
│   ├── audio.skill.md      ← narration and music processing
│   └── reviewer.skill.md   ← quality review and validation
│
├── agents/                 ← AI agent configurations
│   ├── index.md            ← master index of all agents
│   └── *.md                ← one file per agent
│
├── prompts/                ← LLM prompt templates
│   ├── index.md            ← master index of all prompts
│   └── *.md                ← one file per prompt
│
├── PRD.md                  ← product requirements document
├── log.md                  ← OKF change history
├── AGENTS.md               ← entry point for AI agents
└── README.md               ← human entry point
```

---

## 4. The `.okf/` directory

Internal OKF infrastructure. Content authors should not edit these files except `config.yaml` and `registry.yaml` when adding new types or tags.

| File | Purpose |
|---|---|
| `README.md` | Quick-start guide for anyone (human or agent) entering the OKF |
| `config.yaml` | OKF version, default settings, allowed top-level directories |
| `registry.yaml` | Controlled vocabulary of concept types and tags |
| `schemas/` | JSON Schema files for frontmatter validation per type |
| `scripts/` | Validation scripts (e.g., `okf-validate.sh`) and utilities |

---

## 5. The `knowledge/` directory

This is the heart of the OKF. Every domain subdirectory contains:

- An `index.md` that acts as a directory listing (no frontmatter)
- One or more concept files (`.md` with YAML frontmatter)
- Any number of cross-references to files in other domains

### 5.1 Domain directory purposes

| Directory | Knowledge it contains |
|---|---|
| `editing/` | Video editing concepts: cuts, transitions, pacing, timeline structure |
| `documentary/` | Documentary-specific knowledge: narrative arcs, styles, structures, tones |
| `storytelling/` | General narrative design: hooks, acts, script structure, audience retention |
| `cinematography/` | Visual composition: shot types, lighting concepts, framing, visual flow |
| `typography/` | Font rendering, text layout, font pairing, subtitle styling |
| `subtitles/` | Caption generation: timing, word-level sync, formats (SRT, ASS), animation |
| `motion/` | Motion effects: Ken Burns parameters, easing, transition types, keyframes |
| `camera/` | Virtual camera: zoom, pan, tilt, dolly, shot sequencing |
| `audio/` | Audio pipeline: narration generation, music selection, ducking, mixing |
| `ffmpeg/` | FFmpeg: filter graphs, encoding presets, compositing pipelines |
| `rust/` | Rust: project structure, crate organization, performance patterns |
| `cpp/` | C++: module structure, FFmpeg bindings, optimization notes |
| `python/` | Python: module organization, dependency management, test patterns |
| `ai/` | AI models: LLM usage, Whisper integration, TTS models, prompt engineering |

### 5.2 Adding a new domain

To add a new domain to `knowledge/`:

1. Create a new directory under `knowledge/`.
2. Create an `index.md` for the directory.
3. Add the directory to the master `knowledge/index.md`.
4. Register the directory path in `.okf/config.yaml` under `allowed_domains`.

---

## 6. The `skills/` directory

Skills are single `.skill.md` files — flat, no subdirectories. Each skill is a self-contained definition of a reusable workflow capability. Skills are not AI agents; they are units of automated behavior that agents or humans may invoke.

| File | Purpose |
|---|---|
| `director.skill.md` | Orchestrates the full pipeline end to end |
| `planner.skill.md` | Generates scripts and scene breakdowns from a topic |
| `motion.skill.md` | Applies Ken Burns effects, transitions, and motion graphics |
| `subtitle.skill.md` | Generates and animates subtitles from narration timestamps |
| `renderer.skill.md` | Composits all assets into final MP4 via FFmpeg |
| `ffmpeg.skill.md` | Utility operations: encoding, frame extraction, format conversion |
| `audio.skill.md` | Generates narration, selects music, applies ducking and mixing |
| `reviewer.skill.md` | Validates output quality and pipeline artifacts |

---

## 7. Cross-reference relationships

All cross-references between documents use root-relative paths with `.md` extension. The specific kind of relationship (depends-on, references, part-of) is conveyed by the surrounding prose, not by a formal link type.

```
[Whisper Integration](/knowledge/ai/whisper-integration.md)
[Subtitle Format](/knowledge/subtitles/srt-format.md)
```

Consumers must tolerate broken links — a link whose target does not exist simply represents not-yet-written knowledge.

---

## 8. Scalability strategy

The OKF is designed to scale with the full AI Documentary Studio vision:

- **Horizontal scaling**: New domain directories can be added to `knowledge/` without changing the structure of existing directories.
- **Vertical scaling**: Each domain directory holds up to 100+ concept files before any subdivision is needed.
- **Skill scaling**: New `.skill.md` files can be added to `skills/` at any time.
- **Agent scaling**: New agent configuration files can be added to `agents/` at any time.
- **Prompt scaling**: New prompt files can be added to `prompts/` at any time.

The flat scheme inside each directory scales to 100+ files. When a directory exceeds that threshold, subdirectories may be created (e.g., `ai/llm/`, `ai/whisper/`).
