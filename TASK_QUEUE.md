# DocShort AI — Task Queue

## Active

| ID | Task | Module | Assignee | Status |
|---|---|---|---|---|
| TASK-006 | Repository Bootstrap | — | DevOps | **In Progress** |

## Backlog (Priority Order)

| ID | Task | Module | Dependencies | Est. Effort |
|---|---|---|---|---|
| TASK-007 | CLI | CLI | TASK-008, TASK-009 | 2d |
| TASK-008 | Configuration | Config | None | 1d |
| TASK-009 | Project Manager | Project | TASK-008 | 1d |
| TASK-010 | Workflow Engine | Workflow | TASK-008, TASK-011 | 3d |
| TASK-011 | AITL Validator | Validator | None | 2d |
| TASK-012 | Template Manager | Templates | TASK-008 | 1d |
| TASK-013 | Plugin Manager | Plugins | TASK-008 | 2d |
| TASK-014 | AI Director | Director | TASK-008, Cache | 2d |
| TASK-015 | Script Generator | Script | TASK-014, TASK-011 | 2d |
| TASK-016 | Scene Planner | Planner | TASK-014, TASK-011 | 2d |
| TASK-017 | TTS / Narration | TTS | TASK-008 | 2d |
| TASK-018 | Asset Manager | Assets | TASK-008, Cache, TASK-014 | 3d |
| TASK-019 | Timeline Generator | Timeline | TASK-011, TASK-008 | 2d |
| TASK-020 | Renderer (Rust) | Renderer | TASK-021–TASK-027 | 5d |
| TASK-021 | Motion Engine | Motion | None | 2d |
| TASK-022 | Camera Engine | Camera | TASK-023 | 2d |
| TASK-023 | Effects Engine | Effects | None | 3d |
| TASK-024 | Subtitle Engine | Subtitle | None | 2d |
| TASK-025 | Audio Engine (C++) | Audio | FFmpeg libs | 3d |
| TASK-026 | FFmpeg Engine (C++) | FFmpeg | FFmpeg libs | 3d |
| TASK-027 | Exporter | Exporter | TASK-025, TASK-026 | 2d |

## Future (unsorted)

| ID | Task | Module |
|---|---|---|
| TASK-028 | Integration testing | Tests |
| TASK-029 | Golden-file render tests | Tests |
| TASK-030 | Documentation pass | Docs |
| TASK-031 | CLI polish (progress bars, colors) | CLI |
| TASK-032 | Plugin system examples | Plugins |
| TASK-033 | Performance benchmarks | All |
| TASK-034 | Multi-language support | Script |
| TASK-035 | Cloud deployment config | DevOps |
