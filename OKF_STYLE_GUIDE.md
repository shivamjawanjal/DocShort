# DocShort OKF Style Guide

**Formatting, writing, and citation standards for the Open Knowledge Framework**  
**Part of DocShort Open Knowledge Framework v1.0**  
**Last updated:** 2026-07-12  

---

## 1. Purpose

Defines the formatting, voice, and citation rules for all documents in the DocShort OKF. Consistency ensures both humans and AI agents can parse, navigate, and trust the content.

---

## 2. Voice and tone

- Write in **plain, direct English**.
- Use present tense: "The pipeline composes scenes" not "will compose scenes".
- Use second person for instructions: "Run `.okf/scripts/okf-validate.sh`".
- Use third person for concept descriptions: "This document defines the FFmpeg filter graph".
- No marketing language, superlatives, or subjective claims.
- Prefer shorter sentences and shorter words.
- One idea per paragraph. Maximum 8 lines per paragraph.

---

## 3. Headings

- ATX-style (`#` prefix), not Setext-style.
- Document titles: Title Case ("Architecture Decision Record: FFmpeg Encoding Preset").
- Section headings: Sentence case ("Encoding preset selection").
- Maximum depth: 3 levels (`#` → `##` → `###`).
- No skip levels.
- One blank line before and after headings.

---

## 4. Prose

- **Lists**: `-` for unordered, `1.` for ordered. Not `*`.
- **Bold**: `**bold**` for emphasis, not ALL CAPS.
- **Code**: `` `inline code` ``. Fenced blocks for multi-line.
- **Paragraphs**: One blank line between paragraphs. Two blank lines between sections.
- **Tables**: Pipe tables with dash alignment rows.

```markdown
| Stage | Input | Output |
|---|---|---|
| Plan | Topic string | Script JSON |
```

---

## 5. Links

### 5.1 Internal links

Root-relative paths with `.md` extension:

```
[Ken Burns Parameters](/knowledge/motion/ken-burns-parameters.md)
[SRT Format](/knowledge/subtitles/srt-format.md)
```

### 5.2 Section anchors

```
[Encoding Presets](/knowledge/ffmpeg/encoding-presets.md#h264-presets)
```

### 5.3 External links

Full URLs, no shorteners:

```
[OKF v0.1](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
```

### 5.4 Link text

Descriptive link text. Not "click here" or "this".

**Good:** `[Whisper alignment](/knowledge/ai/whisper-alignment.md)`

**Bad:** `Learn more [here](/knowledge/ai/whisper-alignment.md).`

---

## 6. Code blocks

### 6.1 Language tags

| Content | Tag |
|---|---|
| YAML | `yaml` |
| JSON | `json` |
| Shell | `bash` |
| Python | `python` |
| Rust | `rust` |
| FFmpeg command | `bash` |
| Plain text output | `text` |

### 6.2 Inline code

Use inline code for: variable names (`duration_seconds`), file names (`config.yaml`), terminal commands (`ffmpeg -i`), values (`1080p`), frontmatter keys (`type: domain-concept`).

### 6.3 Command blocks

```bash
.okf/scripts/okf-validate.sh knowledge/motion/ken-burns-parameters.md
```

---

## 7. Citations

### 7.1 When to cite

Cite sources for factual claims that:
- Are not common knowledge
- Are contested
- Come from external papers, articles, or specifications
- Are measurements or benchmarks

### 7.2 Citation format

```
Some claim [1].

## References

1. Author. "Title." Publication, Year. URL
```

### 7.3 Internal references

Link to reference documents in `knowledge/`:

```
[1]: /knowledge/ai/whisper-paper-summary.md
```

---

## 8. Diagrams

### 8.1 Formats

- **Mermaid**: for flowcharts and sequence diagrams (inline fenced code block).
- **ASCII**: for simple structures (inline fenced code block with tag `text`).
- **Images**: for complex diagrams (placed at `knowledge/` level not specified; use root-level path if needed).

### 8.2 Mermaid example

```mermaid
graph LR
    A[Topic] --> B[Script]
    B --> C[Narration]
    B --> D[Visuals]
    C --> E[Assembly]
    D --> E
    E --> F[MP4]
```

---

## 9. Metadata conventions

| Element | Convention | Example |
|---|---|---|
| Frontmatter fields | snake_case | `okf_version` |
| File names | kebab-case | `whisper-integration.md` |
| Directory names | kebab-case | `knowledge/subtitles/` |
| Tags | kebab-case | `motion-effects` |
| Environment variables | UPPER_SNAKE_CASE | `DOCSHORT_MODELS_DIR` |
| Code variables | snake_case | `duration_seconds` |
| Document titles (frontmatter) | Title Case | "Whisper Integration" |

---

## 10. Frontmatter formatting

- Spaces, not tabs.
- 2-space indentation.
- Booleans: `true` / `false` (lowercase).
- Lists with `- ` prefix.
- Strings without quotes unless they contain special characters.

```yaml
---
type: domain-concept
title: Whisper Integration
description: How Whisper transcribes and aligns narration for subtitle generation
status: approved
date: 2026-07-12
tags:
  - narration
  - whisper
see_also:
  - /knowledge/audio/tts-pipeline.md
  - /knowledge/subtitles/format.md
---
```

---

## 11. Readability targets

| Rule | Target |
|---|---|
| Average sentence length | ≤ 20 words |
| Paragraph length | ≤ 8 lines |
| Maximum heading depth | 3 levels |
| List nesting | ≤ 2 levels |
| Table columns | ≤ 6 |
| File size | ≤ 100 KB |
| Body text | ≤ 300 lines |

---

## 12. Prohibited patterns

- No HTML in body (unless markdown cannot express it).
- No emojis.
- No inline CSS or style attributes.
- No empty frontmatter blocks.
- No trailing whitespace.
- No tabs in YAML.
- No bold as heading substitutes.
- No "click here" or "read more" link text.
- No footnotes (use references section).
- No external images.

---

## 13. Agent-specific conventions

When AI agents generate or modify OKF documents:

1. Agents MUST read `OKF_ARCHITECTURE.md` and `OKF_CONVENTIONS.md` before editing any OKF document.
2. Agents MUST validate all frontmatter against `.okf/registry.yaml`.
3. Agents MUST update the parent directory's `index.md` when adding a new document.
4. Agents MUST use root-relative links for cross-references.
5. Agents MUST set `status: draft` on newly created documents.
6. Agents MUST NOT modify `index.md`, `log.md`, `AGENTS.md`, or `README.md` without updating them in the same session.
7. Agents MUST add a `log.md` entry when creating or deprecating a document.
