"""TTS provider implementations for the Narration module.

This package contains concrete TTS provider implementations that
satisfy the ``NarrationProvider`` protocol.  Each provider wraps a
specific TTS engine and translates its API into the unified
``NarrationProvider`` interface.

Providers:

    - ``KokoroProvider`` -- Kokoro-82M local TTS inference

Import pattern:

    Providers with heavy dependencies (torch, kokoro) are NOT
    eagerly imported.  Import directly::

        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

    This avoids import errors when the provider's dependencies
    are not installed.

Architecture:

    Providers are thin wrappers.  They:

    ✓ Accept a ``NarrationRequest``
    ✓ Build normalized text via ``NarrationBuilder``
    ✓ Generate speech audio via the TTS engine
    ✓ Return a ``NarrationGenerationResult``
    ✓ Translate exceptions into ``NarrationProviderError``

    They do NOT:

    ✗ Write files to disk
    ✗ Perform retries or caching
    ✗ Manage timelines or orchestrations
    ✗ Access the AI Director, Renderer, or Cache
"""

from __future__ import annotations

# NOTE: Provider imports are intentionally omitted here.
# KokoroProvider depends on torch, kokoro, and other heavy
# packages.  Import it directly when needed:
#
#     from docshort.narration.providers.kokoro_provider import (
#         KokoroProvider,
#     )
