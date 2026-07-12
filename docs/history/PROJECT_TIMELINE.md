# Founding Decisions

**Project:** DocShort AI  
**Document Version:** 1.0  
**Status:** Active  
**Last Updated:** July 2026

---

# Purpose

This document records the founding vision, motivations, engineering philosophy, and long-term direction of **DocShort AI**.

Unlike Architecture Decision Records (ADRs), which explain individual technical decisions, this document explains **why the project exists** and the principles that guide every future decision.

Every contributor—human or AI—should read this document before making significant architectural or product decisions.

---

# The Story

DocShort AI did not begin as a startup with funding or a team of engineers.

It began with a college student who wanted to build something much bigger than the resources available.

The goal was never simply to make another video editor.

The goal was to build an **AI Documentary Production System** capable of taking a single idea and automatically producing a complete documentary video.

This project exists because modern AI has reached a point where many creative tasks can be automated, but there is still no open, modular, AI-native system dedicated to documentary creation.

Instead of replacing creativity, DocShort AI aims to become an intelligent production partner.

---

# Why This Project Exists

Creating a documentary requires many independent skills:

- Research
- Fact organization
- Script writing
- Storytelling
- Voice narration
- Image selection
- Motion graphics
- Subtitle creation
- Sound design
- Video editing
- Rendering

Most creators spend far more time producing a documentary than researching the actual topic.

DocShort AI exists to automate repetitive production work while allowing creators to focus on ideas and storytelling.

---

# The Original Constraints

The project intentionally started with extremely limited resources.

Available hardware:

- Intel Core i5-12450HX
- RTX 3050 Laptop GPU (6GB VRAM)
- 16GB DDR5 RAM
- 500GB NVMe SSD

Budget:

Nearly zero.

No paid engineering team.

No cloud infrastructure.

No enterprise GPUs.

No expensive software licenses.

These constraints shaped every technical decision.

The architecture must always allow development on a single consumer laptop.

Cloud services are optional enhancements—not requirements.

---

# Vision

Our vision is to create the world's most modular AI documentary production platform.

A future version of DocShort AI should be capable of generating an entire documentary from a single topic.

Example:

Input:

```
"The Rise of SpaceX"
```

Desired Output:

- Research
- Fact verification
- Story structure
- Documentary script
- Narration
- Visual planning
- AI-generated motion
- Timeline
- Rendering
- Final video

The user should be able to move from an idea to a publishable documentary with minimal manual work.

---

# Mission

Build an open, modular, AI-first documentary production engine that anyone can run locally.

The project should remain:

- Fast
- Reliable
- Extensible
- Offline-capable
- Open
- Developer-friendly

---

# MVP Strategy

The project intentionally begins with a small but valuable objective.

Instead of trying to generate 30-minute documentaries immediately, the MVP focuses on:

**30-second to 2-minute documentary videos.**

Reasons:

- Faster iteration
- Easier debugging
- Lower GPU requirements
- Lower rendering time
- Better for YouTube Shorts
- Better for social platforms
- Faster user feedback

The MVP validates the architecture before scaling.

---

# Long-Term Roadmap

The long-term vision extends far beyond short videos.

Future milestones include:

- AI research pipeline
- Automatic citation management
- Multi-language narration
- AI motion graphics
- Timeline editing
- Multi-style documentary generation
- Long-form documentary support
- Cloud rendering
- Team collaboration
- Plugin marketplace
- AI-assisted editing
- Automatic publishing

---

# Engineering Philosophy

## Documentation Before Code

Every important system should be designed before implementation.

Planning reduces technical debt.

Documentation is treated as part of the product.

---

## Modular Design

Every subsystem should be replaceable.

Examples include:

- LLM provider
- Voice engine
- Renderer
- Image generation
- Subtitle engine
- Asset provider

Replacing one component should not require rewriting the system.

---

## Local First

The project must always function on local hardware whenever possible.

Cloud computing should improve performance—not become a dependency.

---

## Open Standards

Communication between components should use documented formats.

No hidden binary protocols.

No undocumented APIs.

No vendor lock-in.

---

## Quality Over Speed

Fast development is valuable.

Maintainable development is essential.

Every feature should include:

- Tests
- Documentation
- Logging
- Validation
- Error handling

---

# Technology Decisions

## Python

Chosen because of its exceptional AI ecosystem.

Responsibilities:

- Workflow orchestration
- AI agents
- Prompt execution
- Research
- Project management
- Asset management
- Timeline generation

---

## Rust

Chosen for performance and safety.

Responsibilities:

- Timeline execution
- Rendering
- Motion engine
- Camera system
- Effects
- Subtitle rendering
- Compositing

---

## C++

Chosen because of mature multimedia libraries.

Responsibilities:

- FFmpeg integration
- Hardware acceleration
- Codec management
- Audio engine
- Encoding
- Decoding

---

# Why AITL Exists

Existing editing formats were designed for humans.

DocShort AI requires a timeline format designed for AI.

AITL (AI Timeline Language) is the universal communication contract.

Every AI agent produces AITL.

Every renderer consumes AITL.

No renderer should directly consume prompts.

No AI should directly manipulate rendering code.

AITL separates planning from execution.

---

# Why OKF Exists

As AI agents become more capable, chat history becomes an unreliable source of knowledge.

Knowledge should live inside the repository.

OKF provides:

- Skills
- Knowledge
- Prompts
- Agents
- References
- Engineering standards

Every AI session should be able to understand the project by reading the repository.

---

# AI Development Philosophy

AI is treated as an engineering collaborator.

AI is **not** the architect.

The repository is the source of truth.

AI must follow:

- PRD
- Architecture
- Engineering Standards
- ADRs
- AITL Specification
- OKF

AI implements approved decisions.

Humans approve architectural changes.

---

# Development Process

Every major milestone follows a formal review process.

1. Architecture Review
2. AI Systems Review
3. Engineering Review
4. CTO Approval

Implementation begins only after approval.

Architecture changes require ADRs.

---

# Scope Discipline

The project deliberately excludes many features during early development.

Not part of the MVP:

- Authentication
- Billing
- Teams
- SaaS platform
- Mobile application
- Enterprise features
- Cloud rendering

The first goal is a working local AI documentary generator.

---

# Success Metrics

Sprint 1 is successful when the CLI can:

- Create a project
- Load configuration
- Validate AITL
- Display project information
- Prepare the rendering workflow

The MVP is successful when a user can provide a topic and receive a complete 30-second to 2-minute documentary.

---

# Core Principles

When making engineering decisions, prioritize:

1. Simplicity
2. Reliability
3. Maintainability
4. Modularity
5. Extensibility
6. Performance

Optimize only after measuring.

Avoid unnecessary complexity.

---

# The Human Side

This project is also a learning journey.

The founder began with limited experience and no funding, learning each technology as required to solve real problems.

Every new language, framework, and system has been learned through building.

The goal is not only to create software, but to become a better engineer through disciplined practice and continuous improvement.

---

# Final Statement

DocShort AI is more than a software project.

It is an attempt to build an open, AI-native documentary production platform that demonstrates what can be achieved through thoughtful architecture, disciplined engineering, and continuous learning.

The project will evolve, technologies will change, and new AI models will emerge.

However, the founding principles recorded in this document should remain constant:

- Build with purpose.
- Design before implementation.
- Prefer simplicity over complexity.
- Keep the system modular.
- Let documentation guide development.
- Treat quality as a feature.
- Never stop learning.

---

> **"Great software is not built by writing code first. It is built by making good decisions consistently."**

**— Founding Principle of DocShort AI**