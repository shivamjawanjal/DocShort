# renderer-encoder

Video and audio encoding and muxing via external FFmpeg subprocess for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `ffmpeg` | FFmpeg discovery, command building, process execution, output probing |
| `codec` | Video/audio codec definitions with FFmpeg encoder name mapping, CRF defaults, preset mapping |
| `container` | Container definitions (MP4, MOV, WebM, GIF) with extensions, MIME types, faststart flags |
| `config` | `EncoderConfig`, `VideoEncodeConfig`, `AudioEncodeConfig`, `ContainerConfig` with validation |
| `video` | `VideoEncoder` — RGBA frames to H.264/H.265/VP9/AV1 via FFmpeg pipe |
| `audio_enc` | `AudioEncoder` — PCM f32le to AAC/Opus via FFmpeg pipe |
| `muxer` | `Muxer` — combine encoded video and audio into MP4/MOV/WebM/GIF |
| `validation` | Codec/container compatibility matrix, encoding parameter validation, output validation |

## Encoding Pipeline

1. RGBA frames → H.264/H.265/VP9/AV1 via `-f rawvideo -pix_fmt rgba`
2. PCM audio → AAC/Opus via `-f f32le -c:a aac/libopus`
3. Combine into MP4/MOV/WebM/GIF via muxer with `-c copy -shortest`

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- Interleaved encoding to prevent OOM on long renders
- Uses `tracing` for logging
