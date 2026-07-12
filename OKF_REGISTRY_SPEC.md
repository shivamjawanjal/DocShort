# DocShort OKF Registry Spec

**Registry specification for the Open Knowledge Framework**  
**Part of DocShort Open Knowledge Framework v1.0**  
**Last updated:** 2026-07-12  

---

## 1. Purpose

The registry system provides a controlled vocabulary of concept types and tags that ensures consistency across all documents in the OKF, enables automated indexing and discovery for AI agents, and allows agents to filter and route documents based on typed frontmatter.

---

## 2. Registry location

The master registry file is:

```
.okf/registry.yaml
```

This is the sole authoritative source for the OKF type system and tag taxonomy.

---

## 3. Registry format

The registry is a YAML file containing two sections: `types` and `tags`.

### 3.1 Types section

```yaml
types:
  domain-concept:
    description: A durable piece of domain knowledge
    plural: domain-concepts
    allowed_locations:
      - knowledge/*/

  skill:
    description: A reusable executable skill definition
    plural: skills
    allowed_locations:
      - skills/

  agent:
    description: An AI agent configuration
    plural: agents
    allowed_locations:
      - agents/

  prompt:
    description: An LLM prompt template
    plural: prompts
    allowed_locations:
      - prompts/

  spec:
    description: An OKF specification document
    plural: specs
    allowed_locations:
      - ./
```

### 3.2 Tags section

```yaml
tags:
  # Pipeline stages
  - planning
  - narration
  - visuals
  - subtitles
  - motion-effects
  - music-bed
  - rendering

  # Domains
  - editing
  - documentary
  - storytelling
  - cinematography
  - typography
  - motion
  - camera
  - audio
  - ai

  # Technical
  - ffmpeg
  - whisper
  - grok
  - python
  - rust
  - cpp

  # Lifecycle
  - draft
  - approved
  - deprecated
```

---

## 4. How to register a new type

1. Add an entry to `.okf/registry.yaml` under `types` with the format above.
2. Add the entry to this document (section 6).
3. Create a template file if needed.
4. Commit.

Requires one approval from the Lead Knowledge Architect or CTO.

---

## 5. How to register a new tag

1. Add the tag to `.okf/registry.yaml` under `tags`.
2. Add the tag to this document (section 7).
3. Commit.

No approval required for tags, but the PR author should explain the need.

---

## 6. Type reference

### domain-concept

The most common type. A durable piece of knowledge that lives inside a `knowledge/` subdirectory. Covers everything from FFmpeg filter graphs to documentary narrative structures to subtitle timing algorithms.

```yaml
type: domain-concept
title: Concept Name
description: One-sentence summary
status: draft | approved | deprecated
date: YYYY-MM-DD
tags: []
see_also: []
```

### skill

A reusable executable capability definition. Each `.skill.md` file in `skills/` defines what a skill does, how to invoke it, its inputs/outputs, and its dependencies.

```yaml
type: skill
title: Skill Name
description: What this skill does
icon: optional
dependencies: []
tags: []
updated: YYYY-MM-DD
```

### agent

An AI agent configuration. Each file in `agents/` defines an agent's identity, tools, skills, model, and behavioral rules.

```yaml
type: agent
title: Agent Name
description: Agent purpose
model: grok | whisper | custom
skills: []
tools: []
tags: []
```

### prompt

An LLM prompt template. Each file in `prompts/` contains a prompt with `{{variable}}` placeholders.

```yaml
type: prompt
title: Prompt Name
description: What this prompt is for
model: grok | whisper | tts
tags: []
updated: YYYY-MM-DD
```

### spec

An OKF specification document. Reserved for the four OKF documents at the root.

```yaml
type: spec
title: Spec Title
description: Spec description
okf_version: "1.0"
date: YYYY-MM-DD
```

---

## 7. Tag reference

### Pipeline stage tags

| Tag | Use for |
|---|---|
| planning | Script generation, scene breakdown, timeline planning |
| narration | TTS generation, voice settings, narration alignment |
| visuals | Stock asset sourcing, image/video selection |
| subtitles | Caption generation, subtitle formatting |
| motion-effects | Transitions, Ken Burns, motion graphics |
| music-bed | Background music selection and mixing |
| rendering | FFmpeg assembly, output formats |

### Domain tags

| Tag | Use for |
|---|---|
| editing | Video editing concepts |
| documentary | Documentary-specific knowledge |
| storytelling | Narrative design and script structure |
| cinematography | Visual composition and shot types |
| typography | Font rendering and text layout |
| motion | Motion effects and transitions |
| camera | Virtual camera techniques |
| audio | Audio processing and mixing |
| ai | AI model usage and integration |

### Technical tags

| Tag | Use for |
|---|---|
| ffmpeg | FFmpeg filter graphs, encoding, compositing |
| whisper | Whisper model, transcription, alignment |
| grok | Grok API usage |
| python | Python module conventions |
| rust | Rust module conventions |
| cpp | C++ module conventions |

### Lifecycle tags

| Tag | Use for |
|---|---|
| draft | Document is in initial draft stage |
| approved | Document has been reviewed and approved |
| deprecated | Document is obsolete |

---

## 8. Registry validation

The OKF validator performs these registry-specific checks:

1. **Registered types**: If a document's `type` is known, the validator checks that the file location matches `allowed_locations`. Unknown types trigger a warning, not an error.
2. **Registered tags**: Unknown tags trigger only a note-level log.
3. **Registry completeness**: The validator checks that `.okf/registry.yaml` exists and is parseable YAML. If missing, validation uses a hardcoded minimal fallback.
