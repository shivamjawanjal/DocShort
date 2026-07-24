# renderer-encoder

Video and audio encoding and muxing via external FFmpeg subprocess for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `ffmpeg` | FFmpeg discovery, command building, process execution |
| `video` | `VideoEncoder` — RGBA frames to H.264 via FFmpeg pipe |
| `audio_enc` | `AudioEncoder` — PCM f32le to AAC via FFmpeg pipe |
| `muxer` | `Muxer` — combine encoded video and audio into MP4 |

## Encoding Pipeline

1. RGBA frames → H.264 via `-f rawvideo -pix_fmt rgba`
2. PCM audio → AAC via `-f f32le -c:a aac`
3. Combine into MP4 via muxer with `-c copy -shortest`

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- Interleaved encoding to prevent OOM on long renders
- Uses `tracing` for logging
