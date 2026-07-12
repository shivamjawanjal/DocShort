# Engineering Task Specifications

## Purpose

Every engineering task in DocShort AI exists as a standalone Markdown specification in this directory. These documents are the single source of truth for implementation work. AI coding agents and human developers consume these specs directly from the repository — never from chat history or session logs.

## Sprint Organization

Tasks are organized into sprints under directories matching the sprint name:

```
tasks/
  README.md
  TEMPLATE.md
  Sprint-1/
  Sprint-2/
  Backlog/
  Archive/
```

- **Sprint-N/** — Active tasks assigned to the current sprint. Each sprint directory contains the full specification documents for every task in that sprint.
- **Backlog/** — Tasks that have been identified but not yet scheduled. Ordered by priority within the backlog.
- **Archive/** — Completed tasks moved here after final review. Archived tasks are read-only — no further changes expected.

## Naming Conventions

Each task file uses the format:

```
TASK-XXX_SHORT_NAME.md
```

Examples:

```
TASK-007_CONFIGURATION_SYSTEM.md
TASK-008_LOGGING_FRAMEWORK.md
```

- The task ID (`TASK-XXX`) is globally unique and never reused.
- The short name is uppercase, underscore-separated, descriptive.
- The short name may change between sprint planning and implementation, but the TASK ID remains fixed.
- Archived tasks retain their original filename.

## Task Lifecycle

Every task flows through these states:

```
                 ┌──────────┐
                 │ PLANNED  │
                 └────┬─────┘
                      │
                 ┌────▼─────┐
                 │  READY   │
                 └────┬─────┘
                      │
               ┌──────▼────────┐
               │  IN PROGRESS  │
               └──────┬────────┘
                      │
               ┌──────▼──────┐
               │   REVIEW    │
               └──────┬──────┘
                      │
          ┌───────────┼───────────┐
          │           │           │
   ┌──────▼─────┐  ┌──▼──────┐   │
   │  APPROVED  │  │ CHANGES │   │
   └──────┬─────┘  │ REQUESTED│  │
          │        └──┬───────┘   │
          │           │           │
          │     (back to REVIEW)  │
          │           │           │
          └───────────┼───────────┘
                      │
                 ┌────▼─────┐
                 │   DONE   │
                 └────┬─────┘
                      │
                 ┌────▼──────┐
                 │ ARCHIVED  │
                 └───────────┘
```

## Status Definitions

| Status | Meaning |
|---|---|
| **PLANNED** | Task identified, rough scope defined, not yet ready for implementation |
| **READY** | Specification complete, dependencies met, available for assignment |
| **IN PROGRESS** | Active implementation work underway |
| **REVIEW** | Implementation complete, awaiting peer/architect review |
| **CHANGES REQUESTED** | Review identified issues; author must address feedback before re-entering REVIEW |
| **APPROVED** | Review passed; task ready for merge and closure |
| **DONE** | Implementation merged and verified against acceptance criteria |
| **ARCHIVED** | Task specification moved to Archive/ directory; no further changes expected |

## Review Workflow

1. Author moves task to **REVIEW** and opens a pull request.
2. Reviewer inspects implementation against all acceptance criteria in the task spec.
3. Reviewer either:
   - Approves → task moves to **APPROVED**.
   - Requests changes → task moves to **CHANGES REQUESTED** with documented feedback.
4. Author addresses feedback, returns to **REVIEW**.
5. Once **APPROVED**, the PR is merged and the task moves to **DONE**.

## Completion Workflow

1. Ensure all **Acceptance Criteria** are met.
2. Run all tests; ensure they pass.
3. Verify documentation is updated (README, MODULES.md, CHANGELOG.md, PROJECT_MANIFEST.md, SESSION_LOG.md).
4. Update the task spec status to **DONE**.
5. Move task file from `Sprint-N/` to `Archive/`.
6. Commit all changes.

## Reading Task Specifications

When beginning work on a task:

1. Read the **Executive Summary** and **Background** first — understand the "why."
2. Read **Scope** and **Out of Scope** — understand the boundaries.
3. Read **Repository Files to Read** and **Existing Code Analysis** — understand what exists.
4. Read **Functional Requirements** and **Public API Requirements** — understand what to build.
5. Implement against **Acceptance Criteria** and **Definition of Done**.
6. Complete the **Self Review Checklist** before requesting review.
