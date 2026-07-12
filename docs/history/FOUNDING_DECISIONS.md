# Founding Decisions

**Project:** DocShort AI

**Document Version:** 1.0

**Status:** Active

**Last Updated:** July 2026

---

# Purpose

This document records the original vision, motivations, principles, and major founding decisions behind DocShort AI.

Unlike Architecture Decision Records (ADRs), which document individual technical decisions, this document explains **why the project exists** and the philosophy that guides every future decision.

Future contributors should read this document before making major architectural or product changes.

---

# Why DocShort AI Exists

DocShort AI was created with a simple goal:

> Make high-quality documentary video creation accessible to anyone using AI.

Traditional documentary production requires:

- Research
- Script writing
- Voice narration
- Image collection
- Video editing
- Motion graphics
- Sound design
- Rendering

This process is expensive, slow, and requires expertise across multiple creative disciplines.

The vision of DocShort AI is to automate as much of this workflow as possible while maintaining professional quality.

---

# Initial Constraints

The project was started by a college student with:

- Limited budget
- A single laptop
- No development team
- No cloud infrastructure
- No paid rendering farm

Available hardware:

- Intel Core i5-12450HX
- RTX 3050 6GB
- 16GB DDR5 RAM
- 500GB NVMe SSD

These constraints influenced every architectural decision.

The project must be able to run locally without requiring expensive cloud services.

---

# Long-Term Vision

The long-term goal is to build an AI-powered documentary production platform capable of generating complete short documentary videos from a single topic.

Example:

Input:

```
"The Rise of SpaceX"
```

Output:

- Research
- Script
- Scene planning
- Narration
- Images
- Motion
- Music
- Captions
- Timeline
- Rendered documentary video

Ultimately, DocShort AI should function as an autonomous documentary production pipeline.

---

# MVP Strategy

Instead of attempting full-length documentaries immediately, development begins with a smaller and achievable objective.

MVP Goal:

Generate documentary-style videos between **30 seconds and 2 minutes**.

Reasons:

- Faster iteration
- Lower rendering cost
- Easier debugging
- Better testing
- Suitable for YouTube Shorts and social media
- Realistic for available hardware

The MVP is intended to validate the architecture before expanding to longer productions.

---

# Engineering Philosophy

DocShort AI follows several core engineering principles.

## 1. Documentation First

Design before implementation.

Every major component should have documentation before production code.

Planning reduces technical debt.

---

## 2. Modular Architecture

Every subsystem should be replaceable.

Examples:

- AI provider
- Renderer
- TTS engine
- Image generator
- Asset providers

Changing one component should not require rewriting the system.

---

## 3. Local-First Development

Development should not depend on cloud infrastructure.

The project should function entirely on a local machine whenever possible.

Cloud integration is optional.

---

## 4. Open Standards

Communication between components should use open, documented formats.

No hidden binary protocols.

No undocumented interfaces.

---

## 5. Testability

Every subsystem should be independently testable.

Testing is a first-class engineering requirement.

---

# Why Three Programming Languages?

The project intentionally uses multiple languages based on their strengths.

## Python

Responsibilities:

- AI orchestration
- Workflow
- Research
- Prompt execution
- Project management
- Asset planning

Python is chosen for rapid development and AI ecosystem support.

---

## Rust

Responsibilities:

- Rendering
- Timeline execution
- Motion
- Effects
- Camera
- Compositing

Rust is selected for safety, predictable performance, and modern systems programming.

---

## C++

Responsibilities:

- FFmpeg integration
- Codec interfaces
- Audio processing
- Hardware encoding
- Performance-critical media operations

C++ is used where direct integration with media libraries provides the greatest flexibility and performance.

---

# Why AITL Exists

Existing editing formats were not designed as AI-native timeline representations.

DocShort AI introduces:

**AITL — AI Timeline Language**

AITL is the universal communication format between all project components.

Every AI agent produces AITL.

Every renderer consumes AITL.

AITL is the project's single source of truth for timelines.

---

# Why OKF Was Adopted

As the project grows, multiple AI agents will collaborate on development.

Knowledge cannot remain inside chat history.

OKF provides:

- Structured knowledge
- Skills
- Agents
- Prompts
- References
- Engineering documentation

This allows new AI sessions to understand the project by reading the repository instead of relying on previous conversations.

---

# AI Development Strategy

AI assistants are treated as engineering collaborators, not decision makers.

Architecture decisions originate from documented specifications.

AI implementations must follow:

- PRD
- Architecture
- AITL
- Engineering Standards
- ADRs

AI should execute approved designs rather than invent new ones.

---

# Quality Principles

Every production feature should include:

- Documentation
- Tests
- Logging
- Error handling
- Validation
- Type safety where applicable

Quality is more important than development speed.

---

# Review Process

Major milestones require independent review.

The review process consists of:

1. Architecture Review
2. AI Systems Review
3. Engineering Review
4. CTO Approval

Implementation begins only after approval.

---

# Scope Control

The project intentionally avoids unnecessary complexity during early development.

The MVP does **not** include:

- Cloud rendering
- User accounts
- Billing
- Team collaboration
- Mobile applications
- Enterprise features

These may be considered after the core platform is stable.

---

# Success Definition

Sprint 1 success is defined as a working CLI capable of:

- Creating a project
- Loading configuration
- Validating AITL
- Managing project metadata
- Preparing the rendering pipeline

A successful MVP should demonstrate the complete workflow from topic input to rendered documentary.

---

# Guiding Principle

Whenever a technical decision is unclear, choose the solution that best satisfies the following priorities:

1. Simplicity
2. Maintainability
3. Modularity
4. Reliability
5. Performance
6. Extensibility

Premature optimization should be avoided unless supported by measurement.

---

# Closing Statement

DocShort AI began as a student project with limited resources but ambitious goals.

The project's success depends not on the size of the team or budget, but on disciplined engineering, thoughtful architecture, continuous learning, and steady iteration.

Every contributor—human or AI—is encouraged to improve the system while respecting the principles recorded in this document.

This document should evolve only when the project's vision fundamentally changes.