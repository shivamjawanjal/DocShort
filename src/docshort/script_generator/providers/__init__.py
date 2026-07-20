"""LLM Provider implementations for the Script Generator.

This package contains concrete LLM provider implementations that
satisfy the ``LLMProvider`` protocol.  Each provider wraps a specific
AI service (Ollama, OpenAI, Gemini, Claude) and translates its API
into the unified ``LLMProvider`` interface.

Providers:

    - ``OllamaProvider``    — local Ollama server
    - ``OpenAIProvider``    — OpenAI API (GPT models)
    - ``GeminiProvider``    — Google Gemini API
    - ``ClaudeProvider``    — Anthropic Claude API

Architecture:

    Providers are thin wrappers.  They:

    ✓ Accept a prompt string
    ✓ Send it to the model
    ✓ Return raw response text
    ✓ Translate exceptions

    They do NOT:

    ✗ Build prompts
    ✗ Parse responses
    ✗ Create Script objects
    ✗ Perform retries or caching
"""

from __future__ import annotations

from docshort.script_generator.providers.claude_provider import ClaudeProvider
from docshort.script_generator.providers.gemini_provider import GeminiProvider
from docshort.script_generator.providers.ollama_provider import OllamaProvider
from docshort.script_generator.providers.openai_provider import OpenAIProvider

__all__: list[str] = [
    "ClaudeProvider",
    "GeminiProvider",
    "OllamaProvider",
    "OpenAIProvider",
]
