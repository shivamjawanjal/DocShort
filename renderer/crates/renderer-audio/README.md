# renderer-audio

Audio mixing, ducking, and fading via external FFmpeg subprocess for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `ffmpeg` | FFmpeg discovery (via `which` crate), health check, command builder, process spawning |
| `mixer` | `AudioMixer` — decode, mix, duck, and fade audio tracks via FFmpeg |

## Features

- FFmpeg discovery with caching
- Audio decode to PCM (`-f f32le`)
- Multi-track mixing via `amix` filter
- Ducking via `sidechaincompress` filter
- Fade-in/fade-out via `afade` filter

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- No embedded FFmpeg (subprocess only)
- Uses `tracing` for logging
