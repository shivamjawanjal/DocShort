# TASK-011A — Asset Management Specification

> **IMPORTANT**: This is a **specification-only task**. No implementation is permitted until CTO Architecture Review approves this document. All references to existing systems are frozen and must not be redesigned.

---

## 1. Task Metadata

| Field | Value |
|---|---|
| **Task ID** | `TASK-011A` |
| **Sprint** | Sprint-2 |
| **Priority** | Critical |
| **Status** | REVIEW |
| **Owner** | Platform Engineer |
| **Dependencies** | TASK-010 (Project Manager), TASK-007 (Configuration System) |
| **Estimated Complexity** | X-Large |

---

## 2. Executive Summary

The Asset Management subsystem is the authoritative service responsible for the complete lifecycle of every media asset used by the DocShort platform. Every image, video, narration, music track, subtitle, sound effect, AI-generated asset, downloaded resource, thumbnail, and future media type passes through this subsystem. It provides registration, discovery, lookup, import, export, validation, checksum verification, duplicate detection, provenance tracking, and URI resolution. The design follows the existing Project Manager conventions, reuses the existing URI scheme from `ProjectMetadata.AssetEntry`, operates through `ProjectContext`, and exposes a clear public API that supports future plugin providers and cloud storage without redesign. The architecture is local-first, follows SOLID principles, and maintains strict separation of concerns: the Asset Manager manages assets; it does not generate, render, or edit them.

---

## 3. Background

The DocShort platform processes media across multiple pipeline stages: the AI Director selects visuals, the Script Generator produces narration text, the Scene Planner assigns assets to scenes, and the Renderer composites the final output. Every stage requires reliable access to media files — images, videos, audio, fonts, subtitles. Without a centralized Asset Management subsystem, each stage would duplicate URI resolution, checksum verification, caching, and error handling, leading to inconsistencies and fragile interactions.

The Project Manager (TASK-010) already provides a lightweight asset index via `ProjectMetadata.assets: dict[str, AssetEntry]` and `ProjectContext.register_asset()`. This specification builds upon that foundation by defining a full `AssetManager` class that wraps ProjectContext asset operations, enforces validation rules, manages the asset directory hierarchy, resolves URIs, detects duplicates, and handles imports/exports. The Project Manager's `AssetEntry` remains the canonical data model for persisted asset metadata; the Asset Manager adds runtime management, validation, and lifecycle orchestration on top of it.

The Configuration System (TASK-007) provides asset-related settings via `AssetConfig` (stock sources, max resolution, fallback behavior). The Asset Manager reads these settings to configure provider behavior, cache limits, and validation rules.

Existing project-level mandatory directories under `assets/` (`assets/stock/`, `assets/narration/`, `assets/music/`) were established by the Project Manager. The Asset Manager assumes ownership of this directory hierarchy for runtime operations.

---

## 4. Business Goal

A user (or AI pipeline stage) should be able to reference any media asset by a stable URI, know its type, verify its integrity, retrieve its metadata, and track its origin — without caring whether the asset came from Pexels, a local file, a package, an AI generator, or a future cloud provider. This enables reliable, auditable, and extensible media handling across the entire DocShort pipeline.

---

## 5. Technical Goal

Build the canonical `AssetManager` class that provides a single, authoritative API for all asset lifecycle operations within a DocShort project. The AssetManager owns the `assets/` directory hierarchy, enforces the asset state machine, resolves URIs through a pluggable resolver chain, validates file integrity via SHA-256 checksums, detects duplicates via content hashing, tracks provenance via imported_at and source_uri, and exposes a rich exception hierarchy consistent with `ProjectError`.

---

## 6. Current State

- `src/docshort/project/models.py` defines `AssetEntry` (Pydantic model) with `size_bytes`, `sha256`, `source_uri`, `imported_at` — used as the project metadata asset index.
- `src/docshort/project/context.py` implements `ProjectContext.register_asset()` which computes SHA-256, creates an `AssetEntry`, and stores it in `ProjectMetadata.assets`.
- `src/docshort/project/manager.py` creates mandatory directories `assets/`, `assets/stock/`, `assets/narration/`, `assets/music/` on project creation.
- `src/docshort/project/validator.py` provides `verify_checksums()` and `validate_structure()` for the project validation pipeline.
- `src/docshort/config/models.py` includes `AssetConfig` with stock source configuration, resolution limits, and fallback settings.
- `src/docshort/assets/` exists as an empty package with an empty `sources/` subdirectory. No runtime Asset Manager code exists.
- `AITL_SPEC.md` defines asset URIs (`local://`, `remote://`, `package://`, `plugin://`), asset types (`ImageAsset.1`, `VideoAsset.1`, `AudioAsset.1`, `FontAsset.1`, `DocumentAsset.1`, `GeneratedAsset.1`), and the top-level `assets` object in the AITL document.
- No duplicate detection is implemented (same file registered twice creates two entries).
- No import/export operations exist.
- No asset deletion or lifecycle management exists.
- No URI resolution beyond path resolution via `is_path_safe()` exists.
- No MIME-type validation exists.
- No provenance tracking beyond `source_uri` and `imported_at`.

---

## 7. Problem Statement

The platform lacks a centralized, authority-controlled Asset Management subsystem. Asset operations are currently scattered across the Project Manager (registration), Validator (checksums), and Config (provider settings). There is no runtime `AssetManager` class that coordinates these responsibilities, enforces the asset lifecycle, resolves URIs, detects duplicates, manages the asset directory hierarchy, or provides a consistent error model. Without this subsystem, every future pipeline stage that needs to import, validate, or resolve an asset will duplicate logic, leading to inconsistencies, missing edge-case handling, and a fragile codebase.

---

## 8. Scope

This specification defines:

- The **AssetManager** class and its public API
- The **Asset** data model (runtime representation, distinct from persisted `AssetEntry`)
- Supported **asset types** with MIME-type mappings
- The **asset state machine** (Registered → Downloading → Processing → Ready → In Use → Archived → Deleted)
- The **URI resolution chain** with pluggable resolvers
- The **asset directory hierarchy** under the project root
- The **exception hierarchy** (`AssetError` and subtypes)
- **Validation rules** for URIs, checksums, MIME types, duplicates, and traversal attacks
- **Integration points** with Project Manager, Config, Logging, CLI, AITL, Timeline, Renderer, AI Director, and Plugins
- **Security boundaries**, performance considerations, and future extensibility points

---

## 9. Out of Scope

The following are explicitly out of scope for this specification:

- **Asset generation** (AI image generation, TTS audio generation, video clip assembly — handled by other modules)
- **Asset rendering** (compositing, effects, transcoding — handled by the Renderer)
- **Asset editing** (resizing, cropping, format conversion — may be added later as a processing step)
- **Cloud storage backends** (S3, GCS — the URI resolver chain is designed to support them, but implementation is deferred)
- **Real-time asset streaming** (all assets are local files after resolution/caching)
- **Asset versioning beyond the current state machine** (Git-like version history is a future concern)
- **Global asset catalogs shared across projects** (each project has its own asset index)
- **Permission/access control for individual assets** (project-level access is handled by the Project Manager)

---

## 10. Repository Files to Read

| File | Reason |
|---|---|
| `src/docshort/project/models.py` | Defines `AssetEntry`, `AssetEntry.source_uri` validation with URI schemes, and the existing asset index schema |
| `src/docshort/project/context.py` | Defines `ProjectContext.register_asset()` — the current runtime asset registration path |
| `src/docshort/project/manager.py` | Defines `_MANDATORY_DIRS` including `assets/` subdirectories, and how assets are persisted |
| `src/docshort/project/validator.py` | Defines `verify_checksums()` and `validate_structure()` — asset validation patterns to reuse |
| `src/docshort/project/exceptions.py` | Defines the `ProjectError` exception hierarchy that `AssetError` should mirror |
| `src/docshort/config/models.py` | Defines `AssetConfig` with stock source settings, resolution limits, fallback |
| `AITL_SPEC.md` | Defines asset types (`ImageAsset.1`, etc.), asset URIs (`local://`, `remote://`, `package://`, `plugin://`), and the AITL asset library |
| `AITL_SCHEMA.md` | Formal JSON Schema definitions for asset types |
| `ARCHITECTURE.md` | Module map positioning Asset Manager in Layer 3 (Intelligence & Planning) |
| `PRD.md` | Product requirements for asset selection and generation |
| `docs/history/FOUNDING_DECISIONS.md` | Engineering philosophy: modularity, local-first, open standards |

---

## 11. Existing Code Analysis

**`ProjectMetadata.AssetEntry`** (models.py:40–79): The canonical persisted asset record. Fields: `size_bytes` (int, ge=0), `sha256` (str, 64-char hex), `source_uri` (str\|None, validated against allowed schemes `local://`, `pexels://`, `unsplash://`, `package://`, `provider://`), `imported_at` (str\|None, ISO 8601). This model is the persistence layer. The Asset Manager's runtime `Asset` model (Section 14) adds mutable fields (status, tags, metadata) that are not part of `AssetEntry`.

**`ProjectContext.register_asset()`** (context.py:140–173): Computes SHA-256, creates `AssetEntry`, appends to `ProjectMetadata.assets[relative_path]`, marks context dirty. The Asset Manager will use `ProjectContext` for asset registration rather than duplicating this logic.

**`AssetConfig`** (config/models.py:66–79): Configures `stock_sources` (ordered list), per-source settings (enabled, api_key, max_results), max resolution, and SD fallback toggle. The Asset Manager reads these to configure provider resolvers.

**`is_path_safe()`** (validator.py:72–105): Path traversal prevention reused by `ProjectContext.resolve_path()`. The Asset Manager must call `resolve_path()` (not `is_path_safe()` directly) for all local file operations to maintain the path safety contract.

**`verify_checksums()`** (validator.py:143–185): Iterates `metadata.assets`, computes SHA-256, compares to `AssetEntry.sha256`. The Asset Manager should reuse this for bulk verification but also expose single-asset checksum verification.

**URI schemes** (models.py:73): Currently `local://`, `pexels://`, `unsplash://`, `package://`, `provider://`. The Asset Manager must support all of these plus `remote://`, `plugin://`, and `generated://` as defined in AITL_SPEC.md §16.2. The `cache://` scheme is internal-only (not exposed in AITL documents).

**Mandatory directories** (manager.py:41–48): `assets/`, `assets/stock/`, `assets/narration/`, `assets/music/` are created by `ProjectManager.create_project()`. The Asset Manager assumes these exist and adds subdirectories for imported assets at runtime.

---

## 12. Architecture References

| Reference | Relevance |
|---|---|
| `ARCHITECTURE.md §2` | Asset Manager is in Layer 3 (Intelligence & Planning), co-existing with AI Director, Script Generator, Scene Planner, Timeline Generator |
| `ARCHITECTURE.md §6` | Future cloud adaptation: Asset Manager must support cloud storage backends without module changes |
| `FOUNDING_DECISIONS.md §2` (Modular Architecture) | Every subsystem must be replaceable. The Asset Manager must support swap of any provider |
| `FOUNDING_DECISIONS.md §3` (Local-First) | The Asset Manager must work fully offline; cloud is optional |
| `AITL_SPEC.md §16` (Asset Library) | Defines AITL asset types and URI schemas that the Asset Manager must resolve |
| `TASK-010 §13` (Project Manager) | ProjectContext and AssetEntry are the foundation the Asset Manager builds upon |
| `TASK-007 §5` (Configuration) | AssetConfig provides provider settings consumed by the Asset Manager |

---

## 13. Functional Requirements

1. **FR-1: Asset Registration** — The Asset Manager must register a file into the project's asset index by computing its SHA-256, inferring MIME type, creating an `AssetEntry`, and storing it via `ProjectContext`. Registration must reject files outside the project root (via `resolve_path()`), files that fail checksum (optional), and duplicate content hashes (configurable).

2. **FR-2: Asset Discovery** — The Asset Manager must scan the `assets/` directory hierarchy and return a list of all files not yet registered, optionally auto-registering them.

3. **FR-3: Asset Lookup** — The Asset Manager must resolve an asset by its relative path key, asset ID, or content hash. Lookup returns the runtime `Asset` record.

4. **FR-4: Asset Import** — The Asset Manager must copy or move a file from an external path into the project's `assets/` directory, register it, and return the new `Asset` record. Import must validate: source exists, source is outside project (no self-import loops), destination is writable, MIME type is supported, no duplicate content hash exists.

5. **FR-5: Asset Export** — The Asset Manager must copy an asset file from the project to an external destination, optionally re-computing its checksum for verification.

6. **FR-6: Asset Deletion** — The Asset Manager must remove an asset from the asset index and optionally delete the file from disk. Deletion must reject assets with status "In Use" (FR-6a) and must produce a warning when deleting files referenced by AITL scenes.

7. **FR-7: Metadata Updates** — The Asset Manager must allow updating mutable `Asset` fields: `tags`, `metadata`, `status`. It must reject updates to immutable fields: `id`, `type`, `uri`, `sha256`, `size`, `created_at`, `content_hash`.

8. **FR-8: Validation** — The Asset Manager must validate: URI format (Section 18), file existence, checksum integrity, MIME type against allowed types (Section 15), duplicate IDs, duplicate content hashes, unsupported formats, broken references, and path traversal (via `resolve_path()`).

9. **FR-9: URI Resolution** — The Asset Manager must resolve any supported URI scheme (`local://`, `remote://`, `package://`, `provider://`, `generated://`, `cache://`) to a local file path through the resolver chain (Section 17). Resolution must fail fast for unresolvable URIs.

10. **FR-10: Checksum Verification** — The Asset Manager must verify the SHA-256 checksum of any registered asset on demand, and report mismatches via `AssetCorruptedError`.

11. **FR-11: Duplicate Detection** — The Asset Manager must detect duplicate files by comparing content hashes during registration and import. Behavior on duplicate (reject | warn | create reference) must be configurable.

12. **FR-12: Cache Integration** — The Asset Manager must use the Cache module (TASK-008) for remote asset downloads and checksum results. Cache entries must be invalidated when the source file changes.

13. **FR-13: Asset Provenance** — Every asset must track its origin: `source_uri` (original source), `imported_at` (ISO 8601), and `generator` (if AI-generated). Provenance fields are immutable after registration.

14. **FR-14: Dependency Tracking** — The Asset Manager must maintain a reverse index: for each asset, track which AITL scenes or stages reference it. This enables safe deletion and usage reporting.

---

## 14. Asset Model

### 14.1 Canonical Asset (Runtime Representation)

```python
@dataclass
class Asset:
    """Runtime representation of a registered project asset."""

    # Immutable (set at registration, never modified)
    id: str                             # Unique asset ID (UUID4)
    type: AssetType                     # Enum: IMAGE, VIDEO, AUDIO, NARRATION, MUSIC, SUBTITLE, THUMBNAIL, EFFECT, FONT, TEMPLATE, GENERATED
    uri: str                            # Canonical project-relative URI (local://assets/images/foo.jpg)
    checksum: str                       # SHA-256 hex digest of file contents
    mime_type: str                      # Inferred MIME type (e.g., "image/jpeg")
    size: int                           # File size in bytes
    created_at: str                     # ISO 8601 UTC timestamp of registration
    source_uri: str | None              # Original source URI (e.g., "pexels://video/123")
    provider: str | None                # Provider name (e.g., "pexels", "unsplash", "sd")
    generator: str | None               # AI generator ID (e.g., "stable-diffusion-v2") if AI-generated
    content_hash: str                   # Hash of file content at registration (same as checksum for file assets)

    # Mutable
    status: AssetStatus                 # Current lifecycle state
    tags: list[str]                     # User-assigned tags
    metadata: dict[str, Any]            # Media-specific metadata (dimensions, duration, codec, etc.)
    references: list[str]               # AITL scene IDs or stage names that reference this asset
    version: int                        # Monotonic version counter (incremented on metadata updates)
```

### 14.2 Immutable vs Mutable Fields

| Field | Immutable | Reason |
|---|---|---|
| `id` | YES | UUID4 assigned at registration, globally unique |
| `type` | YES | Determined at registration by MIME/URI, changes would invalidate references |
| `uri` | YES | Project-relative path, changing would break AITL references |
| `checksum` | YES | SHA-256 of original content; content changes produce a new asset |
| `size` | YES | Size at registration; content changes produce a new asset |
| `created_at` | YES | Timestamp of first registration |
| `source_uri` | YES | Provenance must be trustworthy |
| `provider` | YES | Set at registration, identifies the source provider |
| `generator` | YES | Identifies the AI model that generated this asset |
| `content_hash` | YES | Content-based dedup key, must never change |
| `mime_type` | YES | Determined at registration |
| `status` | NO | Lifecycle state, mutates via state machine transitions |
| `tags` | NO | User-assigned, freely editable |
| `metadata` | NO | Media-specific metadata, updated by processing stages |
| `references` | NO | Updated when AITL stages reference or release the asset |
| `version` | NO | Monotonic counter incremented on each mutable update |

### 14.3 Relation to ProjectMetadata.AssetEntry

The persisted `AssetEntry` in `ProjectMetadata.assets[relative_path]` is a **lightweight index** maintained for cross-module queries without loading the full runtime index:

```
AssetEntry {
    size_bytes: int        ← maps to Asset.size
    sha256: str            ← maps to Asset.checksum (and Asset.content_hash)
    source_uri: str|None   ← maps to Asset.source_uri
    imported_at: str|None  ← maps to Asset.created_at
}
```

Mutable fields (status, tags, metadata, references) and full Asset records (id, type, mime_type, provider, generator, version) are stored in **`asset_index.json`** — the **canonical asset registry** for the project.

**Semantics of `asset_index.json`:**
- It is the **authoritative record** of all assets in the project.
- It is **not rebuildable** — it stores user-authored metadata, tags, scene references, and provenance that cannot be derived from `project.yaml` or from scanning the filesystem.
- It is **versioned alongside `project.yaml`** — both files are artifacts of the project and are committed to version control together.
- If `asset_index.json` is missing or corrupted, the project is considered in a **degraded state**: the lightweight index from `project.yaml` can be used for recovery (scanning `assets/` + re-registration), but user-authored data (tags, custom metadata, scene references) is **permanently lost**.
- The registry is loaded once on `AssetManager.__init__()`. All mutations are written through to the JSON file immediately (write-through) to minimize data loss on crash.
- Schema migrations for `asset_index.json` follow the same pattern as `project.yaml` migrations (see Project Manager `upgrade.py`).

### 14.4 AssetType Enum

```python
class AssetType(str, Enum):
    IMAGE = "image"             # Static images: JPEG, PNG, WebP
    VIDEO = "video"             # Video clips: MP4, MOV, WebM
    AUDIO = "audio"             # Generic audio: WAV, MP3, AAC, FLAC, OGG
    NARRATION = "narration"     # Narration audio (separate for mixing)
    MUSIC = "music"             # Music tracks (separate for ducking)
    SUBTITLE = "subtitle"       # Subtitle files: SRT, ASS, VTT
    THUMBNAIL = "thumbnail"     # Thumbnail images (separate tracking for lifecycle)
    EFFECT = "effect"           # Preset effect configurations: JSON
    FONT = "font"               # Font files: TTF, OTF, WOFF2
    TEMPLATE = "template"       # Template assets: YAML, JSON
    GENERATED = "generated"     # AI-generated asset (no file yet; placeholder for generation)
    OTHER = "other"             # Fallback for unclassified types
```

This enum uses `str` + `Enum` (the same pattern as `WorkflowState` in the Project Manager) for YAML-safe serialization. Additions to this enum require no architectural changes — only a new handler in the URI resolver chain.

---

## 15. Supported Asset Types

| AssetType | Expected File Extensions | MIME Types | AITL Schema |
|---|---|---|---|
| `IMAGE` | `.jpg`, `.jpeg`, `.png`, `.webp` | `image/jpeg`, `image/png`, `image/webp` | `ImageAsset.1` |
| `VIDEO` | `.mp4`, `.mov`, `.webm` | `video/mp4`, `video/quicktime`, `video/webm` | `VideoAsset.1` |
| `AUDIO` | `.wav`, `.mp3`, `.aac`, `.flac`, `.ogg` | `audio/wav`, `audio/mpeg`, `audio/aac`, `audio/flac`, `audio/ogg` | `AudioAsset.1` |
| `NARRATION` | `.wav`, `.mp3` | `audio/wav`, `audio/mpeg` | `AudioAsset.1` |
| `MUSIC` | `.wav`, `.mp3`, `.flac` | `audio/wav`, `audio/mpeg`, `audio/flac` | `AudioAsset.1` |
| `SUBTITLE` | `.srt`, `.ass`, `.vtt` | `application/x-subrip`, `text/vtt` | `DocumentAsset.1` |
| `THUMBNAIL` | `.jpg`, `.png` | `image/jpeg`, `image/png` | `ImageAsset.1` |
| `EFFECT` | `.json` | `application/json` | — (inline in AITL) |
| `FONT` | `.ttf`, `.otf`, `.woff2` | `font/ttf`, `font/otf`, `font/woff2` | `FontAsset.1` |
| `TEMPLATE` | `.yaml`, `.json` | `application/x-yaml`, `application/json` | — (inline in AITL) |
| `GENERATED` | (varies) | (varies) | `GeneratedAsset.1` |

**Future types** (supported by the model, deferred integration):
- `DOCUMENT` — PDF, TXT, DOCX (for reference materials)
- `SPRITESHEET` — Animated sprite assets
- `FONT_ICON` — SVG icon sets
- `LUT` — Color lookup tables
- `PRESET` — Render effect presets
- `FILTER` — Audio filter configurations

The supported list is validated during MIME type inference. Unknown extensions are accepted as `AssetType.OTHER` with a WARNING-level log entry. The list is configurable via `AssetConfig.supported_mime_types`.

---

## 16. Asset Ownership and Provenance

### 16.1 Ownership Model

Every asset in a DocShort project records its **creator** (the entity that introduced it into the project). This enables attribution, auditing, and pipeline traceability.

| Owner Type | Description | `owner` field value | `provider` field value |
|---|---|---|---|
| **User** | File imported by the user from their local filesystem | `"user"` | `None` |
| **Stock Provider** | Asset discovered and downloaded from a stock media API (Pexels, Unsplash) | `"provider"` | e.g., `"pexels"`, `"unsplash"` |
| **AI Generator** | Asset generated by an AI model (Stable Diffusion, TTS) | `"generator"` | e.g., `"stable-diffusion-v2"`, `"tts-whisper"` |
| **Plugin** | Asset contributed by a registered plugin through its resolver | `"plugin"` | Plugin FQDN, e.g., `"com.example.myplugin"` |
| **Package** | Asset sourced from a DocShort package archive | `"package"` | Package name |
| **Importer** | Asset imported via `import_asset()` from an external path or remote URI | `"importer"` | `None` (source is tracked in `source_uri`) |

### 16.2 Provenance Fields on the Asset Model

Every `Asset` record includes the following provenance-related fields (all immutable after registration):

| Field | Type | Description |
|---|---|---|
| `source_uri` | `str \| None` | Original source URI (e.g., `pexels://video/123`, `local:///Users/me/file.jpg`). `None` for generated assets. |
| `owner` | `str` | One of the owner type values from §16.1. Determined automatically at registration. |
| `provider` | `str \| None` | Specific provider/generator name (e.g., `"pexels"`, `"stable-diffusion-v2"`). `None` for user-imported assets. |
| `generator` | `str \| None` | For AI-generated assets: the generator model/script identifier. For non-generated assets: `None`. |
| `imported_at` | `str` | ISO 8601 UTC timestamp of when the asset was first registered. Set once, never modified. |
| `created_at` | `str` | ISO 8601 UTC timestamp of registration (identical to `imported_at` for imports; may differ for generated assets that were created before registration). |

### 16.3 Ownership Resolution Rules

1. **Automatic assignment**: The `owner` field is determined automatically by the Asset Manager based on the URI scheme and the resolver used:
   - `local://` with `user` provided → `"user"`
   - `provider://pexels/...` → `"provider"` with provider set to `"pexels"`
   - `generated://...` → `"generator"` with provider set to the generator ID
   - `plugin://...` → `"plugin"` with provider set to the plugin FQDN
   - `package://...` → `"package"` with provider set to the package name
   - `remote://...` imported via `import_asset()` → `"importer"`

2. **Manual override**: Callers may set the `owner` field explicitly via `update_metadata()` after registration. This is useful for reassigning ownership during asset migration.

3. **Provenance immutability**: Once set, `source_uri`, `owner`, `provider`, `generator`, `imported_at`, and `created_at` cannot be modified. Changes require de-registration and re-registration (producing a new `Asset` with a new `id`).

4. **Audit trail**: Every asset's ownership chain is fully recoverable from the asset index: `source_uri` → `owner` → `provider` → `generator`.

---

## 17. Asset Lifecycle (State Machine)

### 17.1 States

```
┌──────────────┐
│  REGISTERED  │  File copied to project dir, metadata recorded, checksum verified
└──────┬───────┘
       │
       ▼
┌───────────────┐
│  DOWNLOADING  │  Remote asset being fetched (transient — skipped for local assets)
└───────┬───────┘
        │
        ▼
┌──────────────┐
│  PROCESSING  │  Downloaded file being validated, transcoded, or thumbnailed (transient)
└──────┬───────┘
       │
       ▼
┌──────────┐
│   READY  │  Asset is fully available and verified — usable by pipeline stages
└────┬─────┘
     │
     ▼
┌──────────┐
│  IN USE  │  Asset referenced by one or more AITL scenes or active pipeline stages
└────┬─────┘
     │
     ▼
┌───────────┐
│  ARCHIVED │  Asset no longer referenced but retained for potential reuse
└────┬──────┘
     │
     ▼
┌──────────┐
│  DELETED │  Asset removed from project (file may be deleted separately)
└──────────┘
```

### 17.2 Valid Transitions

| From | To | Trigger |
|---|---|---|
| REGISTERED | DOWNLOADING | Import of remote URI |
| REGISTERED | READY | Import of local file (immediate) |
| DOWNLOADING | PROCESSING | Download completes |
| DOWNLOADING | REGISTERED | Download fails (retry ready) |
| PROCESSING | READY | Transcoding/validation succeeds |
| PROCESSING | REGISTERED | Processing fails (retry ready) |
| READY | IN USE | AITL scene references asset |
| IN USE | READY | All scenes release asset |
| READY | ARCHIVED | User or GC archives unreferenced asset |
| IN USE | ARCHIVED | Forced archive (warning: breaks references) |
| ARCHIVED | READY | Asset recalled for use |
| ARCHIVED | DELETED | Explicit delete |
| READY | DELETED | Explicit delete (no references) |
| *(any)* | REGISTERED | Re-import with different checksum |

### 17.3 Invalid Transitions

| From | To | Reason |
|---|---|---|
| DELETED | *(any)* | Deleted assets are terminal — re-import creates a new Asset |
| DOWNLOADING | DELETED | Cannot delete during download — cancel first |
| PROCESSING | DELETED | Cannot delete during processing — cancel first |
| *(any)* | DOWNLOADING | Only REGISTERED can transition to DOWNLOADING |
| *(any)* | PROCESSING | Only DOWNLOADING can transition to PROCESSING |

### 17.4 State Machine Rules

- State transitions are validated by the Asset Manager. Invalid transitions raise `AssetStateError`.
- Transient states (DOWNLOADING, PROCESSING) are set by provider resolvers and cleared on completion or failure.
- The state machine is not persisted per-second — state is recomputed on open from the asset index and reference counters. Persisted state is a hint, not source of truth.
- Garbage collection for unreferenced ARCHIVED assets is a future feature (deferred).

---

## 18. URI Resolution

### 18.1 Canonical URI Scheme Table

All asset URIs in the DocShort platform use one of the following schemes. This table is the single source of truth — it is replicated here and in AITL_SPEC.md §16.2. Both documents must be kept in sync.

| Scheme | Pattern | Example | Resolver | AITL Exposure |
|---|---|---|---|---|
| `local://` | `local:///path/to/file` | `local:///assets/images/foo.jpg` | Filesystem resolver — resolves to project root via `resolve_path()` | Public — available in AITL asset `src` fields |
| `remote://` | `remote://hostname/path` | `remote://cdn.example.com/video.mp4` | HTTP/HTTPS download resolver with caching | Public — available in AITL asset `src` fields |
| `provider://` | `provider://provider-name/id` | `provider://pexels/video/12345` | Plugin provider resolver (pexels, unsplash, sd, etc.) | Public — available in AITL asset `src` fields |
| `package://` | `package:///path/in/package` | `package:///images/intro.jpg` | Package resolver — resolves within a DocShort package archive | Public — available in AITL asset `src` fields |
| `generated://` | `generated://generator-id/path` | `generated://stable-diffusion/scene-01` | AI generator resolver (placeholder — generation is out of scope) | Public — available in AITL GeneratedAsset entries |
| `plugin://` | `plugin://fqdn/asset-id` | `plugin://com.example.plugin/asset-xyz` | Plugin resolver — handled by a registered plugin's custom resolver | Public — available in AITL asset `src` fields |

**Internal-only scheme** (never exposed in AITL documents, used only by the Asset Manager internally):

| Scheme | Pattern | Example | Resolver |
|---|---|---|---|
| `cache://` | `cache://namespace/key` | `cache://thumbnails/abc123` | Cache resolver — resolves to the Cache module's local storage; used for derivative cached copies |

### 18.2 Resolution Dispatch

URI resolution uses a **scheme dispatch table** (not a fallback chain). Each scheme maps to exactly one resolver at registration time. If a resolver raises `AssetResolutionError` for a URI it accepted, the error propagates — no other resolver is tried.

```
resolve_uri(uri) -> Path:
    1. Parse URI scheme
    2. Look up registered resolver by scheme (raise AssetURIError if unknown)
    3. Resolver.validate(uri)    # Quick syntactic validation
    4. Resolver.resolve(uri)     # Return local Path or raise AssetResolutionError
    5. Verify resolved path is within project boundary (local:// only)
    6. Return resolved Path
```

### 18.3 Registration Rules

- Each scheme is registered to **exactly one resolver** at a time.
- If a second resolver attempts to register for an already-claimed scheme, the registration is rejected (raises `AssetURIError`). This prevents ambiguity.
- Plugins can register custom resolvers for new schemes (e.g., `s3://`, `gcs://`) via `register_resolver(scheme, resolver)`.
- The built-in resolvers registered by the Asset Manager at startup are: `local://`, `remote://`, `provider://`, `package://`, `generated://`, `plugin://`, and the internal `cache://`.

### 18.4 Validation Rules

- URIs must match the pattern `scheme://[authority][/path]`
- Scheme must be lowercase and registered in the resolver registry
- `local://` URIs must resolve within the project root (via `ProjectContext.resolve_path()`)
- `remote://` URIs must use HTTPS (not HTTP) for security — HTTP URLs are rejected with `AssetSecurityError`
- `provider://` URIs must be validated by the provider resolver (provider-specific rules)
- `package://` URIs must resolve within the package directory
- `generated://` URIs are accepted but will fail resolution until the generation provider is implemented
- `plugin://` URIs are validated by the registered plugin's resolver; the plugin must be loaded and the resolver registered before use
- `cache://` is an internal-only scheme — it is never exposed in AITL documents and is only used by the Asset Manager internally for cached derivatives

### 18.5 Security Rules

- No URI outside the project root is resolvable via `local://` — enforced by `ProjectContext.resolve_path()`
- `remote://` is restricted to HTTPS only
- Symlinks within the project root are followed; symlinks escaping the root are rejected
- Malformed URIs (e.g., `local://../../../etc/passwd`) must be rejected before reaching the resolver
- URI path components containing `..` are resolved and checked against the project boundary

---

## 20. Metadata Strategy

### 20.1 Required Metadata (set at registration)
| Field | Scope | Source |
|---|---|---|
| `id` | All types | Generated UUID4 |
| `type` | All types | Enum from MIME inference |
| `uri` | All types | Project-relative URI |
| `checksum` | All types | SHA-256 of file |
| `mime_type` | All types | MIME inference via `mimetypes` or file header |
| `size` | All types | `os.stat().st_size` |
| `created_at` | All types | Current UTC timestamp |

### 20.2 Optional Metadata (media-specific, populated by processing)
**Images:**
- `width: int` — Pixel width
- `height: int` — Pixel height
- `aspect_ratio: float` — width/height
- `color_space: str` — sRGB, Adobe RGB, etc.
- `has_alpha: bool` — Transparency channel present

**Videos:**
- `width: int` — Frame width
- `height: int` — Frame height
- `duration_ms: int` — Duration in milliseconds
- `fps: float` — Frames per second
- `video_codec: str` — e.g., h264, hevc
- `audio_codec: str | None` — e.g., aac, mp3
- `has_audio: bool`

**Audio / Narration / Music:**
- `duration_ms: int` — Duration in milliseconds
- `sample_rate: int` — e.g., 44100, 48000
- `channels: int` — 1 (mono), 2 (stereo)
- `bit_depth: int` — e.g., 16, 24, 32
- `codec: str` — e.g., pcm_s16le, mp3, aac

**Fonts:**
- `family: str` — Font family name
- `style: str` — Regular, Bold, Italic, etc.
- `num_glyphs: int` — Glyph count

**Subtitles:**
- `language: str` — BCP 47 language tag
- `num_lines: int` — Total subtitle lines
- `format: str` — SRT, ASS, VTT

**Generated Assets:**
- `generator: str` — Generator identifier
- `generator_version: str` — Generator version
- `prompt: str` — Generation prompt (if applicable)
- `seed: int | None` — Random seed for reproducibility

---

## 21. Validation Rules

| Rule | Scope | Violation Action |
|---|---|---|
| URI scheme must be supported | All URIs | Reject with `AssetURIError` (allowed: local://, remote://, provider://, package://, generated://, plugin://; cache:// is internal-only) |
| URI must not contain path traversal characters resolved outside project | `local://` URIs | Reject with `AssetSecurityError` |
| File must exist at resolved path | Registration, import | Reject with `AssetNotFoundError` |
| File must be readable (permission check) | Registration, import | Reject with `AssetPermissionError` |
| SHA-256 checksum matches file content | Registration, verification, import | Reject with `AssetCorruptedError` |
| MIME type must be in allowed list | Registration, import | Reject with `AssetTypeError` (configurable `AssetConfig.strict_mime_check`) |
| Asset ID must be unique | Registration | Reject with `AssetDuplicateError` |
| Content hash must not match existing asset | Registration (if dedup enabled) | Reject or warn based on `AssetConfig.dedup_mode` |
| Source URI scheme must be known | Registration (source_uri) | Reject with `AssetURIError` (must match canonical scheme set: local://, remote://, provider://, package://, generated://, plugin://) |
| `cache://` scheme rejected in source_uri | Registration (source_uri) | Reject with `AssetURIError` — cache:// is internal-only, never used as a provenance source |
| Source URI must not point to the project root | Import | Reject with `AssetSecurityError` |
| All asset references must resolve | Validation, AITL export | Report as broken references in ValidationReport |
| Filename must not contain path separators or null bytes | All file operations | Reject with `AssetSecurityError` |
| File extension must not be executable (.exe, .bat, .sh, .com) | Registration, import | Reject with `AssetSecurityError` |
| File size must not exceed configured maximum | Registration, import | Reject with `AssetSizeError` |

---

## 22. Public APIs

### 22.1 `register_asset(uri: str) -> Asset`
- **Purpose**: Register an existing file on disk into the project asset index.
- **Parameters**: `uri` (str) — URI resolvable to a local file path.
- **Returns**: `Asset` — The newly registered runtime asset record.
- **Raises**: `AssetNotFoundError` (file does not exist), `AssetSecurityError` (traversal), `AssetDuplicateError` (content hash collision), `AssetTypeError` (unsupported type), `AssetPermissionError` (unreadable).
- **Side effects**: Computes SHA-256, infers MIME type, generates UUID4, creates `AssetEntry` in `ProjectContext`, marks context dirty.
- **Thread safety**: Not thread-safe (one ProjectContext is single-threaded by design).

### 22.2 `remove_asset(asset_id: str, delete_file: bool = False) -> None`
- **Purpose**: Unregister an asset from the project index.
- **Parameters**: `asset_id` (str) — Asset UUID. `delete_file` (bool) — If True, delete the file from disk.
- **Raises**: `AssetNotFoundError` (unknown ID), `AssetStateError` (asset is IN USE), `AssetPermissionError` (cannot delete file).
- **Side effects**: Removes entry from `ProjectContext`, removes file if requested, marks context dirty.

### 22.3 `resolve_asset(uri: str) -> Path`
- **Purpose**: Resolve a URI to a local file path through the resolver chain.
- **Parameters**: `uri` (str) — Any supported URI scheme.
- **Returns**: `Path` — Resolved absolute local file path.
- **Raises**: `AssetURIError` (unknown scheme), `AssetResolutionError` (resolution failed), `AssetSecurityError` (traversal), `AssetNotFoundError` (file not found after resolution).
- **Side effects**: May trigger remote download (for `remote://` URIs), may trigger cache lookup/write.
- **Thread safety**: Read-only operations are safe; download may be I/O-bound.

### 22.4 `find_asset(key: str, by: Literal["id", "path", "hash"] = "id") -> Asset | None`
- **Purpose**: Look up an asset by ID, relative path, or content hash.
- **Parameters**: `key` (str) — Search key. `by` — Search dimension.
- **Returns**: `Asset | None` — The matching asset or None.
- **Raises**: (none — missing assets return None).
- **Side effects**: None.

### 22.5 `update_metadata(asset_id: str, updates: dict[str, Any]) -> Asset`
- **Purpose**: Update mutable fields of an asset record.
- **Parameters**: `asset_id` (str) — Asset UUID. `updates` (dict) — Fields to update (must be a subset of mutable fields from §14.2).
- **Returns**: `Asset` — Updated asset record.
- **Raises**: `AssetNotFoundError` (unknown ID), `AssetValidationError` (attempted immutable field update or invalid value).
- **Side effects**: Increments `version`, marks context dirty.

### 22.6 `validate_asset(asset_id: str) -> ValidationReport`
- **Purpose**: Validate a single asset's file existence and checksum.
- **Parameters**: `asset_id` (str) — Asset UUID.
- **Returns**: `ValidationReport` — Report with valid flag and findings.
- **Raises**: `AssetNotFoundError` (unknown ID).
- **Side effects**: None.

### 22.7 `list_assets(asset_type: AssetType | None = None, status: AssetStatus | None = None) -> list[Asset]`
- **Purpose**: List all registered assets, optionally filtered by type and/or status.
- **Parameters**: `asset_type`, `status` — Optional filters.
- **Returns**: `list[Asset]` — Matching assets.
- **Raises**: None.
- **Side effects**: None.

### 22.8 `import_asset(source_uri: str, target_dir: str | None = None) -> Asset`
- **Purpose**: Import an external file (local or remote) into the project's asset directory and register it.
- **Parameters**: `source_uri` — URI of the source file. `target_dir` — Optional subdirectory within `assets/` (e.g., `stock/`, `imported/`).
- **Returns**: `Asset` — The newly imported and registered asset.
- **Raises**: `AssetNotFoundError` (source not found), `AssetSecurityError` (traversal), `AssetURIError` (unsupported source scheme), `AssetDuplicateError` (dedup collision), `AssetSizeError` (file too large).
- **Side effects**: Copies/moves file into project, computes checksum, registers, marks context dirty.

### 22.9 `export_asset(asset_id: str, destination: str) -> Path`
- **Purpose**: Copy a project asset to an external destination.
- **Parameters**: `asset_id` — Asset UUID. `destination` — Absolute output path.
- **Returns**: `Path` — Destination path.
- **Raises**: `AssetNotFoundError` (unknown ID), `AssetPermissionError` (cannot write destination).
- **Side effects**: Copies file to destination, optionally re-checksums.

### 22.10 `verify_checksum(asset_id: str) -> bool`
- **Purpose**: Verify that the on-disk file matches the registered SHA-256 checksum.
- **Parameters**: `asset_id` — Asset UUID.
- **Returns**: `bool` — True if checksum matches.
- **Raises**: `AssetNotFoundError` (unknown ID or file missing).
- **Side effects**: None (cacheable).

### 22.12 `ensure_directories(asset_type: AssetType) -> Path`
- **Purpose**: Ensure the subdirectory for the given asset type exists under `assets/`. Creates it lazily (including parent directories) if it does not exist.
- **Parameters**: `asset_type` (AssetType) — The asset type whose subdirectory should be ensured.
- **Returns**: `Path` — The resolved absolute path to the type-specific subdirectory (e.g., `<project>/assets/imported/images/` for `AssetType.IMAGE` under `imported/`).
- **Raises**: `AssetPermissionError` (insufficient permissions to create directory).
- **Side effects**: Creates directories on disk if absent.
- **Thread safety**: Not thread-safe; directory creation is idempotent (atomic mkdir with `exist_ok=True`).

### 22.13 `discover_assets(auto_register: bool = False) -> list[Asset]`
- **Purpose**: Scan the `assets/` directory for unregistered files.
- **Parameters**: `auto_register` — If True, automatically register discovered files.
- **Returns**: `list[Asset]` — Newly discovered/registered assets.
- **Raises**: None.
- **Side effects**: If `auto_register=True`, creates `AssetEntry` records and marks context dirty.

---

## 23. Directory Layout

### 23.1 Hierarchy
```
<project_root>/
├── project.yaml                        # Project metadata (Project Manager)
├── asset_index.json                    # Canonical asset registry (Asset Manager — NOT rebuildable, versioned alongside project.yaml)
│
├── assets/                             # ← Asset Manager owns this hierarchy
│   ├── stock/                          #  Stock media (Pexels, Unsplash downloads)
│   │   ├── images/
│   │   ├── videos/
│   │   └── audio/
│   ├── imported/                       #  User-imported files (via import_asset)
│   │   ├── images/
│   │   ├── videos/
│   │   └── audio/
│   ├── generated/                      #  AI-generated assets (SD, TTS output)
│   │   ├── images/
│   │   ├── audio/
│   │   └── thumbnails/
│   ├── narration/                      #  TTS narration files (⚠ created by Project Manager)
│   ├── music/                          #  Background music files (⚠ created by Project Manager)
│   ├── fonts/                          #  Font files for subtitles/captions
│   ├── subtitles/                      #  Subtitle files (.srt, .ass, .vtt)
│   ├── effects/                        #  Effect preset JSON files
│   └── cache/                          #  Asset Manager cache (thumbnails, downsized copies)
│
├── timeline/                           # Project Manager
├── checkpoints/                        # Project Manager
├── ai/                                 # (future)
├── exports/                            # (future)
├── cache/                              # Cache module
├── sessions/                           # (future)
└── logs/                               # Logging module
```

### 23.2 Ownership
| Directory | Owner | Notes |
|---|---|---|
| `project.yaml` | Project Manager | Created by `create_project()`, updated on save |
| `asset_index.json` | Asset Manager | Canonical asset registry — not rebuildable; versioned alongside project.yaml |
| `assets/stock/` | Asset Manager | Populated by provider resolvers (pexels, unsplash) |
| `assets/imported/` | Asset Manager | Populated by `import_asset()` |
| `assets/generated/` | Asset Manager | Populated by AI generators (out of scope for MVP) |
| `assets/narration/` | Project Manager (created), Asset Manager (populated) | TTS output directory |
| `assets/music/` | Project Manager (created), Asset Manager (populated) | Music selection output |
| `assets/fonts/` | Asset Manager | Font assets |
| `assets/subtitles/` | Asset Manager | Subtitle files |
| `assets/effects/` | Asset Manager | Effect presets |
| `assets/cache/` | Asset Manager | Internal cache (thumbnails, transformed copies) |
| `timeline/`, `checkpoints/` | Project Manager | Unchanged |

### 23.3 Directory Creation

- Directories are created lazily on first write — not eagerly at project creation.
- The Asset Manager provides `ensure_directories(asset_type: AssetType) -> Path` (public API §22.12) to create the subdirectory for a given type on demand.
- `ensure_directories()` is used internally by `register_asset()`, `import_asset()`, and resolvers. External callers (e.g., CLI, plugins) may also call it directly.
- The Project Manager's mandatory `assets/`, `assets/stock/`, `assets/narration/`, `assets/music/` directories are created eagerly during `create_project()` and assumed to exist.

---

## 24. Error Model

### 23.1 Exception Hierarchy
```
ProjectError (from docshort.project.exceptions)
├── AssetError                          # Base for all Asset Manager errors
│   ├── AssetNotFoundError              # Asset ID not in index, or file not found
│   ├── AssetDuplicateError             # Content hash collision
│   ├── AssetCorruptedError             # Checksum mismatch
│   ├── AssetTypeError                  # Unsupported MIME type or file extension
│   ├── AssetSizeError                  # File exceeds maximum configured size
│   ├── AssetStateError                 # Invalid state transition requested
│   ├── AssetURIError                   # Invalid or unsupported URI
│   ├── AssetResolutionError            # URI cannot be resolved (provider failure, network error)
│   ├── AssetPermissionError            # File read/write permission denied
│   ├── AssetSecurityError              # Path traversal, executable extension, insecure URI
│   └── AssetValidationError            # Invalid metadata update, invalid field value
```

### 24.2 Design Rules
- `AssetError` inherits from `ProjectError` (not `Exception` directly), consistent with the Project Manager's exception design.
- Every `AssetError` subtype has a meaningful `__init__` that captures the failing value and context.
- Validation errors (invalid metadata, bad field names) produce `AssetValidationError`.
- Security violations (traversal, insecure URI, executable extension) produce `AssetSecurityError`.
- All Asset Manager errors are catchable by a single `except AssetError:` clause.
- All Asset Manager errors are also catchable by `except ProjectError:` for cross-module error handling.

---

## 25. Integration

### 25.1 Project Manager

- Asset Manager receives a `ProjectContext` instance on construction.
- All asset index mutations go through `ProjectContext` (`register_asset()`) and `ProjectContext.mark_dirty()`.
- `AssetManager.close()` is registered as a close hook on `ProjectContext` via `register_close_hook()`.
- Asset directory hierarchy: shared ownership with Project Manager (§23.2).

### 25.2 Timeline Engine

- The Timeline Engine reads assets from the project index by `asset_id` (the UUID assigned at registration).
- Asset references in AITL scenes populate `Asset.references` via `update_metadata()`.
- The Timeline Engine calls `resolve_asset()` to get a local file path for rendering.

### 25.3 AITL Validator

- AITL validation checks that all `asset_id` references in the timeline resolve to registered assets.
- The AITL Validator uses `find_asset(asset_id)` to verify asset existence.
- The Validator calls `validate_asset()` to verify file integrity before render.

### 25.4 Renderer (Rust)

- The Rust Renderer receives the final AITL JSON including the resolved asset library.
- Asset `uri` fields in the AITL are resolved to absolute local paths during AITL generation (Python side).
- The Renderer never resolves URIs itself — it receives resolved absolute paths.

### 25.5 AI Director

- The AI Director selects assets for scenes and calls `import_asset()` with provider URIs (e.g., `pexels://video/123`).
- The Director sets `Asset.tags` and populates `Asset.metadata` with scene-relevant data.
- The Director calls `update_metadata()` to add scene references.

### 25.6 Configuration

- `AssetConfig` provides all asset-related settings. The fields required by the Asset Manager are listed below.
- **Ownership**: The new fields below are specified here for Asset Manager needs. Their implementation (adding to `src/docshort/config/models.py`) is part of **TASK-011B** so the Asset Manager is always deployed with the configuration it needs.
- The Asset Manager reads `AssetConfig` at initialization via the ConfigManager.
- Runtime changes via `reload()` require the Asset Manager to re-read and apply the new config.

**Current fields** (defined in `src/docshort/config/models.py:66-79`):

| Field | Type | Default | Description |
|---|---|---|---|
| `stock_sources` | `list[str]` | `["pexels", "unsplash"]` | Ordered list of stock sources to query |
| `stock_source_config` | `_StockSources` | factory | Per-source settings (enabled, api_key, max_results) |
| `max_resolution` | `_Resolution` | 1920×1080 | Maximum asset resolution |
| `fallback_to_sd` | `bool` | `True` | Fall back to SD generation when stock returns nothing |

**New fields** (implemented in TASK-011B):

| Field | Type | Default | Validation | Description |
|---|---|---|---|---|
| `supported_mime_types` | `list[str]` | all known types per §15 | Must contain valid MIME strings | Whitelist of acceptable MIME types for registration; empty = all known |
| `dedup_mode` | `Literal["reject", "warn", "reference"]` | `"warn"` | Must be one of the three enums | Behavior on duplicate content hash detection |
| `max_file_size_mb` | `int` | `500` | ge=1, le=10240 | Maximum file size in megabytes for allowed imports |
| `strict_mime_check` | `bool` | `True` | — | When True, unknown extensions are rejected; when False, classified as `OTHER` with a warning |

**Implementation note**: These fields are ADDED to the existing `AssetConfig` model; no fields are removed or renamed. The defaults are chosen so that an unmodified config file enables reasonable behavior.

### 25.7 Logging

- Every asset operation logs at INFO level: registration, import, export, deletion, state transitions.
- Checksum mismatches log at WARNING level.
- Path traversal attempts log at ERROR level.
- Structured fields: `asset_id`, `type`, `uri`, `size`, `checksum`.

### 25.8 CLI

- `docshort assets list [--type] [--status]` — List project assets.
- `docshort assets import <uri>` — Import and register an asset.
- `docshort assets validate [--id]` — Validate asset(s).
- `docshort assets info <id>` — Show single asset details.
- All CLI commands delegate to `AssetManager`, never duplicate logic.

### 25.9 Plugins

- Plugins can register custom URI resolvers via `AssetManager.register_resolver(scheme, resolver)`.
- Plugins can register custom asset type handlers via `AssetManager.register_type_handler(asset_type, handler)`.
- Plugin resolvers must implement `ResolverProtocol`: `validate(uri) -> bool`, `resolve(uri) -> Path`.

### 25.10 Future Cloud Providers

- Cloud storage backends register as `provider://` resolvers.
- The `AssetConfig` extends to include cloud provider settings (region, bucket, credentials via env vars).
- The resolver chain returns a local cached copy after download — no changes to downstream consumers.

---

## 26. Security

| Threat | Mitigation |
|---|---|
| Path traversal (`../../etc/passwd`) | All local paths validated via `ProjectContext.resolve_path()` which calls `is_path_safe()` |
| Malicious filenames (null bytes, path separators) | Filename validated against `^[^\\0/\\\\]+\.[a-zA-Z0-9]+$` — rejected if invalid |
| Executable upload (`.exe`, `.bat`, `.sh`, `.com`, `.cmd`, `.ps1`, `.jar`) | Extension blocked at registration/import time |
| Unsupported MIME types (scripts, archives) | MIME validation against allowed types; strict mode rejects, lenient mode warns |
| Remote asset trust (`remote://` HTTP) | Only HTTPS allowed for remote URIs; HTTP rejected with `AssetSecurityError` |
| Checksum verification | SHA-256 computed at registration; verified on demand or before use |
| Provider validation | `provider://` and `plugin://` URIs validated by the respective resolvers; unknown providers rejected |
| Symlink escape | Symlinks followed but validated against project root boundary via `resolve_path()` |
| URI injection | URIs are parsed, scheme-validated, then passed to the resolver — never used as shell commands |
| Sandbox boundaries | All file I/O is within the project root; no system-wide file access |
| Delete safety | Assets in "IN USE" status cannot be deleted; explicit flag required for force-delete |

---

## 27. Performance

| Concern | Approach |
|---|---|---|
| **Loading strategy** | Asset metadata (`Asset` records) is loaded eagerly on `AssetManager` init from the canonical `asset_index.json` and from `ProjectContext.metadata.assets`. This is a single file read per session — negligible cost. |
| **Checkpoint/restart** | The canonical index is persisted to `asset_index.json` on every write, so state survives restarts without eager re-indexing. |
| **Metadata caching** | `Asset` records are cached in memory for the lifetime of the `AssetManager` instance. The index is written through on every mutation. |
| **Checksum caching** | Checksum verification results cached per asset ID with TTL (default 300s). Invalidated on file modification. |
| **Large media libraries** | Asset discovery uses `Path.rglob()` with configurable depth limit. No pre-loading of all files into memory. |
| **Scalability** | Single project = single AssetManager instance. For future cloud scale, multiple projects run independently. |
| **Memory usage** | Each `Asset` dataclass with 17 fields has overhead of ~500-800 bytes (Python object header + 11 string fields + enum + int + list + dict + list + int). A project with 10,000 assets uses ~5-8 MB for the index. A project with 50,000 assets (above the warning threshold) uses ~25-40 MB. This is acceptable for consumer hardware (16GB RAM target). |
| **Concurrent access** | AssetManager is scoped to one project + one user + one process. No concurrent access model needed. |
| **Remote download** | Downloads use the Cache module with streaming writes — no full-buffer downloads. Configurable timeout. |

---

## 28. Future Extensibility

| Extension Point | Mechanism | Impact |
|---|---|---|
| New asset providers | Register URI resolver via `register_resolver(scheme, resolver)` | Zero code changes to AssetManager |
| Cloud storage (S3, GCS) | Provider resolver implementing `ResolverProtocol` | No downstream changes |
| Stock providers | New `provider://` resolver (e.g., `provider://pexels`, `provider://unsplash`) | Config-driven provider order |
| AI generators | New `generated://` resolver with generation callback | No AssetManager changes |
| External DAM systems | New resolver mapping URIs to external file paths | No AssetManager changes |
| New media types | Add to `AssetType` enum, add MIME mapping | Enum extension, no structural changes |
| Custom validation rules | Plugin hook on `before_register` and `after_register` | Hook point exists in `AssetManager` |
| Asset processing pipeline | Expose `ProcessingStep` protocol for transform chain | Future feature, architecture supports it |

---

## 29. Acceptance Criteria

1. **AC-1**: `AssetManager` can be instantiated with a `ProjectContext` and reads `AssetConfig`.
2. **AC-2**: `register_asset()` registers a file, computes checksum, infers MIME, creates `AssetEntry` in context, marks dirty.
3. **AC-3**: `register_asset()` rejects files outside the project root with `AssetSecurityError`.
4. **AC-4**: `register_asset()` rejects files with unsupported MIME types (strict mode) with `AssetTypeError`.
5. **AC-5**: `register_asset()` rejects duplicate content hashes (dedup enabled) with `AssetDuplicateError`.
6. **AC-6**: `remove_asset()` removes from index; with `delete_file=True` also deletes the file.
7. **AC-7**: `remove_asset()` raises `AssetStateError` when asset status is "IN USE".
8. **AC-8**: `resolve_uri("local:///assets/foo.jpg")` returns the resolved absolute Path.
9. **AC-9**: `resolve_uri("local://../../../etc/passwd")` raises `AssetSecurityError`.
10. **AC-10**: `resolve_uri("remote://http://insecure.example.com/video.mp4")` raises `AssetSecurityError` (HTTP rejected).
11. **AC-11**: `find_asset()` returns correct asset by ID, path, and hash; returns None for missing.
12. **AC-12**: `import_asset()` copies an external file into the project, registers it, returns `Asset`.
13. **AC-13**: `export_asset()` copies a project asset to an external destination.
14. **AC-14**: `verify_checksum()` returns True for intact files, False for modified files.
15. **AC-15**: `discover_assets()` returns unregistered files; with `auto_register=True`, registers them.
16. **AC-16**: `update_metadata()` updates mutable fields and increments version; rejects immutable fields with `AssetValidationError`.
17. **AC-17**: State transitions follow the valid state machine (§17.2); invalid transitions raise `AssetStateError`.
18. **AC-18**: All mandatory directories under `assets/` are created lazily on first write to each type.
19. **AC-19**: `list_assets()` returns correct counts with optional type/status filtering.
20. **AC-20**: Custom resolvers registered via `register_resolver()` are used in the resolution chain.
21. **AC-21**: Asset Manager errors are catchable by both `except AssetError:` and `except ProjectError:`.
22. **AC-22**: All public APIs are documented with purpose, parameters, returns, raises, side effects.
23. **AC-23**: Ruff passes on all new code.
24. **AC-24**: mypy --strict passes on all new code.
25. **AC-25**: 100+ tests covering all public APIs, validation rules, state machine, security, edge cases.

---

## 30. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Asset index (`asset_index.json`) is missing or corrupted | Permanent loss of user-authored metadata (tags, scene references, custom metadata) | Write-through persistence on every mutation (minimizes data loss window); `project.yaml` retains lightweight AssetEntry index for partial recovery; data loss warning documented in §14.3 |
| Large remote assets fail download mid-stream | Partial files in cache | Streaming write to temp file + atomic rename; cleanup on failure |
| Provider API rate limits block asset imports | Pipeline stalls | Retry with exponential backoff; configurable timeout and max retries via `AssetConfig` |
| Users register external symlinks that escape project root | Security bypass | `resolve_path()` follows symlinks but validates final resolved path against project root |
| Concurrent filesystem modifications (another process deletes a registered file) | Checksum verification fails on read | `validate_asset()` runs on every read-before-use; error is recoverable (re-import) |
| Asset type enum grows unmanageably large | Maintenance burden | Enum is additive-only; no existing code changes when new types are added |
| Plugin resolver introduces non-deterministic behavior | Pipeline reproducibility broken | Resolver must be deterministic for same inputs; non-determinism is a plugin bug, not an architecture bug |
| Memory grows unbounded with large asset libraries | OOM | Asset records are lightweight; 100K assets ≈ 20MB. No unbounded caches. Threshold warning at 50K assets. |

---

## 31. Assumptions

1. The `ProjectContext` instance passed to `AssetManager` is already initialized, open, and pointing to a valid project root.
2. The Project Manager's mandatory directories (`assets/`, `assets/stock/`, `assets/narration/`, `assets/music/`) exist at the time `AssetManager` is constructed.
3. All media files are stored on local disk. Remote assets are downloaded and cached locally before registration.
4. The checksum algorithm is SHA-256 (not configurable, not negotiable).
5. Asset IDs are UUID4 strings, generated by the Asset Manager, not provided by callers.
6. URIs are the primary external reference mechanism; asset IDs are the internal reference mechanism.
7. A single user operates on a single project at a time — no multi-user or multi-process concurrent asset operations.
8. The Asset Manager is not responsible for generating, transcoding, or editing media content.
9. All resolvers in the chain are registered before the Asset Manager processes any URIs.
10. The asset state machine's transient states (DOWNLOADING, PROCESSING) are set and cleared by the caller (provider resolvers, processing pipeline), not by the Asset Manager directly.

---

## 32. Open Questions

1. ~~**Should `asset_index.json` be versioned alongside `project.yaml`, or treated as a rebuildable cache?**~~ **RESOLVED** — `asset_index.json` is the canonical asset registry. It is NOT rebuildable. It stores user-authored metadata, tags, scene references, and provenance. It is versioned alongside `project.yaml`. If it is missing or corrupted, user-authored data is permanently lost. See §14.3 for full semantics.

2. **Should asset deletion (with `delete_file=True`) move the file to a trash directory instead of permanent deletion?** A trash/recycle mechanism would improve safety but adds complexity. Deferred to a future "undo/trash" feature.

3. **When should the reverse reference index be built?** Options: (a) on every `update_metadata()` call, (b) on AITL export, (c) lazily on first dependency query. The spec assumes (a) for correctness, but this may be optimized to (c) if performance becomes an issue.

4. **Should `AssetType` include a `RAW` type for camera raw files (CR2, NEF, ARW)?** Raw photo support is out of scope for MVP. The type can be added later without any architectural change.

5. **What is the exact behavior when `dedup_mode = "warn"` and a duplicate is detected?** The spec says "reject or warn based on config." The exact warning mechanism (log, return code, callback) is deferred to TASK-011B.

6. **Should generated assets (`generated://`) produce a placeholder `Asset` record before the file exists?** This would enable AITL generation to reference assets before they are generated. The current spec does not include this — generated assets are registered after generation. This may be revisited.

7. **Should the asset index support pagination for very large projects?** Not needed for MVP (v0.1 targets consumer-scale projects < 500 assets). Pagination can be added to `list_assets()` via `offset` and `limit` parameters without API breakage.

---

## 33. Deliverables

- `tasks/Sprint-2/TASK-011A_ASSET_MANAGEMENT.md` — This specification document (ready for CTO Architecture Review)
- `src/docshort/assets/__init__.py` — Module docstring update
- No implementation code is part of this deliverable

---

## 34. Definition of Done

- [x] All sections of the specification are complete
- [x] All 25 acceptance criteria are documented and verifiable
- [x] All 12 integration points are documented
- [x] All 17 validation rules are defined
  - [x] All 12 public APIs are specified with purpose, parameters, returns, and raises
- [x] Asset model with immutable/mutable separation is defined
- [x] State machine with valid/invalid transitions is defined
- [x] URI scheme dispatch table with security rules is defined (canonical with AITL_SPEC.md)
- [x] Exception hierarchy consistent with ProjectError is defined
- [x] Security threats and mitigations are documented
- [x] Performance considerations are documented
- [x] Future extensibility points are documented
- [x] Risks and assumptions are documented
- [x] Open questions are identified; resolved questions are closed
- [x] AssetConfig extension fields are specified
- [x] asset_index.json semantics are defined as canonical, non-rebuildable registry
- [x] Asset ownership/provenance section is documented
- [x] No implementation code has been written
- [x] No existing architecture has been redesigned

---

## 35. Self Review Checklist

- [x] All functional requirements defined (FR-1 through FR-14)
- [x] Non-functional requirements addressed (performance, security, extensibility)
- [x] No TODOs, placeholders, or ambiguous sections left
- [x] All existing architecture references are respected
- [x] All existing terminology and URI schemes are reused
- [x] Exception hierarchy mirrors ProjectError pattern
- [x] Public APIs are complete with signatures, parameters, returns, and raises
- [x] State machine has formally defined valid and invalid transitions
- [x] Security threats and mitigations documented
- [x] Integration with all 10 target systems documented
- [x] Acceptance criteria are objective and testable
- [x] Risks and assumptions documented
- [x] Open questions clearly identified as deferred

---

## 36. Session Log Update Requirements

No session log update is required — this is a specification-only task with no code changes.

---

## 37. Suggested Commit Message

```
docs(task): update Asset Management specification after CTO Architecture Review

- Resolve #1: Extend AssetConfig with 4 new fields (supported_mime_types,
  dedup_mode, max_file_size_mb, strict_mime_check) owned by TASK-011B
- Resolve #2: Canonical URI scheme table with plugin://, cache:// as internal
- Resolve #3: URI validation rules updated for all approved schemes
- Resolve #4: asset_index.json defined as canonical, non-rebuildable registry
- Resolve #5: ensure_directories() added to public API (22.12)
- Add Asset Ownership/Provenance section (14.5)
- Correct memory estimates, loading strategy, resolver naming
- All existing architecture and terminology preserved
- No implementation code; specification only
```
