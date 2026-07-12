# DocShort OKF Conventions

**Conventions for naming, validation, documentation, and workflow**  
**Part of DocShort Open Knowledge Framework v1.0**  
**Last updated:** 2026-07-12  

---

## 1. Folder naming conventions

All directory names use `kebab-case` and are singular nouns representing a domain or category.

| Rule | Example | Anti-example |
|---|---|---|
| kebab-case | `motion-graphics/` | `motion_graphics/`, `MotionGraphics/` |
| singular nouns | `knowledge/editing/` | `knowledge/editing-concepts/` |
| lowercase | `knowledge/ai/` | `knowledge/AI/` |

The four top-level directories are fixed: `.okf/`, `knowledge/`, `skills/`, `agents/`, `prompts/`.

---

## 2. File naming conventions

All file names use `kebab-case.md`.

| Rule | Example | Anti-example |
|---|---|---|
| kebab-case | `ken-burns-parameters.md` | `kenBurns.md`, `ken_burns.md` |
| max 60 characters | (enforced by validation) | |
| no spaces | `srt-format.md` | `srt format.md` |
| no special characters except hyphen | `ffmpeg-h264-config.md` | `ffmpeg h264 config.md` |
| skill files must end with `.skill.md` | `renderer.skill.md` | `renderer.md` |

---

## 3. Reserved filenames

These filenames have special meaning and must follow specific rules.

| Filename | Rule |
|---|---|
| `index.md` | No YAML frontmatter. Contains directory listing with summaries. Permitted only at directory root level. |
| `log.md` | No YAML frontmatter. Flat list of date-grouped changes, newest first. Heading format: `## YYYY-MM-DD`. |
| `AGENTS.md` | No YAML frontmatter. Entry point for AI agents entering the project. |
| `README.md` | No YAML frontmatter. Human entry point for the project root or `.okf/` directory. |

No other filename is reserved.

---

## 4. Markdown standards

All OKF documents use standard CommonMark markdown with YAML frontmatter. No custom syntax, no HTML (except where markdown cannot express what is needed).

### 4.1 Frontmatter

Every non-reserved `.md` file MUST have YAML frontmatter delimited by `---`. The only exceptions are `index.md`, `log.md`, `AGENTS.md`, and `README.md`.

Frontmatter fields:

| Field | Required | Type | Description |
|---|---|---|---|
| `type` | **YES** | string | One of the registered types (see registry spec) |
| `title` | recommended | string | Human-readable title |
| `description` | recommended | string | One-sentence summary for search and indexes |
| `status` | no | string | `draft`, `review`, `approved`, `deprecated` |
| `tags` | no | list | Cross-cutting tags from the controlled tag list |
| `date` | recommended | string | ISO 8601 date of creation (YYYY-MM-DD) |
| `updated` | no | string | ISO 8601 date of last meaningful change |
| `author` | no | string | Author name or handle |
| `see_also` | no | list | Root-relative paths to related concept files |

### 4.2 Body structure

```
# Title

One-paragraph summary of what this concept is.

## Overview

## Details

## Usage

## Examples

## Related

- [Related Concept](/knowledge/some/path.md)

## References (optional)

1. Source title — URL
```

Only `# Title` is required. All other sections are optional.

### 4.3 Headings

`##` for sections, `###` for subsections. No more than three levels deep. No skip levels.

### 4.4 Code blocks

Fenced code blocks with language annotation:

```yaml
key: value
```

---

## 5. Cross-referencing

### 5.1 Root-relative paths

All internal links use root-relative paths:

```
[Whisper Integration](/knowledge/ai/whisper-integration.md)
[Subtitle Animation](/knowledge/subtitles/animation.md)
```

### 5.2 External links

External links use full URLs:

```
[OKF v0.1 Spec](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
```

---

## 6. Versioning strategy

### 6.1 OKF version

The DocShort OKF itself is versioned independently. Current version: **1.0**.

Follows Semantic Versioning (MAJOR.MINOR):

- **MAJOR**: Incompatible change to the folder structure, required frontmatter fields, or validation rules.
- **MINOR**: Addition of new concept types, optional fields, or conventions.

Declared in `.okf/config.yaml`:

```yaml
okf_version: "1.0"
```

### 6.2 Document-level versioning

Individual documents declare their last-updated date in the `updated` frontmatter field. No individual semantic versions.

---

## 7. Review workflow

1. **Author** writes/edits the document and sets `status: draft`.
2. **Author** runs `.okf/scripts/okf-validate.sh path/to/file.md`.
3. **Reviewer** reads the document and either approves or requests changes.
4. On approval, author sets `status: approved` and `updated: YYYY-MM-DD`.
5. Change is committed.

Minor edits (typos, formatting) may bypass review. Author sets `status: approved` directly.

---

## 8. Deprecation policy

1. Set frontmatter `status: deprecated`.
2. Add `superseded_by` field if a replacement exists:

```yaml
status: deprecated
superseded_by: /knowledge/some/replacement.md
```

3. Add a note at the top of the body:

```markdown
> **Deprecated** — Superseded by [Replacement](/knowledge/some/replacement.md).
```

4. Deprecated files are NOT deleted for at least 6 months. After 6 months, they may be archived.

---

## 9. Contribution rules

1. All content must be in English.
2. All dates must be ISO 8601 (YYYY-MM-DD).
3. All files must be valid UTF-8.
4. Every concept document must have a non-empty `type` frontmatter field.
5. All cross-references must use root-relative paths or absolute URLs.
6. No binary files, except documentation images.
7. No file may exceed 100 KB.
8. No concept file may exceed 300 lines of body text.

---

## 10. Validation rules

The OKF validator (`.okf/scripts/okf-validate.sh`) enforces:

| Rule | Severity | Check |
|---|---|---|
| Frontmatter parseable | Error | Every non-reserved `.md` file has parseable YAML frontmatter |
| `type` non-empty | Error | Every frontmatter block has a non-empty `type` |
| `type` is registered | Warning | Value exists in registry |
| Broken internal links | Warning | All `](/` links resolve to existing files |
| File size < 100 KB | Error | Hard limit |
| Body < 300 lines | Warning | Soft limit |
| Reserved filenames have no frontmatter | Error | `index.md`, `log.md`, `AGENTS.md`, `README.md` |

The validator MUST NOT reject for unknown types, missing optional fields, or unknown frontmatter keys.

---

## 11. Update workflow

To add a new concept:

1. Choose the correct `knowledge/` subdirectory.
2. Create a new `.md` file with frontmatter (at minimum `type`, `title`, `status: draft`).
3. Write content.
4. Run `.okf/scripts/okf-validate.sh`.
5. Update the parent directory's `index.md`.
6. If registering a new type or tag, update `.okf/registry.yaml`.

To update an existing concept:

1. Edit the file.
2. Set `updated: YYYY-MM-DD`.
3. Update `status` if changes are significant.
4. Validate and commit.

---

## 12. Skill organization strategy

Skills are flat files in `skills/`, one per capability. Each `.skill.md` file defines:

- What the skill does
- Inputs and outputs
- Dependencies (other skills, tools, models)
- How to invoke it (CLI command, API call, or agent instruction)
- When to use it vs. when not to

Skills are NOT AI agents. Skills are reusable units of automated behavior.

---

## 13. Agent organization strategy

Agent configurations are flat files in `agents/`, one per agent. Each file defines:

- Agent identity and purpose
- Tools and skills available
- Memory configuration
- Model selection
- Behavioral rules

The `agents/` directory contains agent *configurations*, not agent implementations.

---

## 14. Prompt organization strategy

Prompts are flat files in `prompts/`, one per prompt template. Each file contains:

- Frontmatter: type, model target, purpose, tags
- Body: the prompt text with `{{variable}}` placeholders
- Instructions for when to use the prompt
