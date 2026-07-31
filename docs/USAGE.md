# DocShort Usage Guide

Practical guide for using DocShort AI to generate documentary-style short videos.

## 1. Prerequisites

- **Python 3.10+**, **Rust 1.75+**
- One AI provider. DocShort picks the first available, in order:
  1. `OPENAI_API_KEY` env var
  2. `OLLAMA_HOST` env var (local, free, no key — offline-first)
  3. `ai.api_key` in `docshort.yaml`
  4. `GEMINI_API_KEY` env var

## 2. Install

```bash
git clone https://github.com/shivamjawanjal/DocShort.git
cd DocShort
pip install -e .
cd renderer && cargo build --release && cd ..
```

Set your key, e.g.:

```powershell
$env:OPENAI_API_KEY = "sk-..."
# or, fully offline:
$env:OLLAMA_HOST = "http://localhost:11434"
```

## 3. Generate a video

```bash
docshort generate --prompt "History of Computing" --duration 120 --tone educational
```

Flags:

| Flag | Purpose |
|---|---|
| `--prompt` | Topic or prompt (required) |
| `--duration` | Target duration in seconds |
| `--style` | Script style (e.g. `documentary`, `cinematic`) |
| `--audience` | Target audience (e.g. `general`, `technical`) |
| `--tone` | Narrative tone (default: `educational`) |
| `--lang` | ISO 639-1 language code (default: `en`) |
| `--path` | Project root directory (default: cwd) |
| `--json` | Output in JSON format |

The pipeline: script → scene plan → narration → asset search → timeline →
Rust renderer. **Output MP4:** `exports/<project_id>.mp4`.

## 4. Optional keys (richer output)

| Env var | What it adds |
|---|---|
| `FREESOUND_API_KEY` | Background music (without it: narration only) |
| `PEXELS_API_KEY` | Stock video/images |

## 5. Other commands

```bash
docshort init <name>                    # create a project directory
docshort project list | info            # manage projects
docshort asset import <url>             # import an asset
docshort timeline validate --path <dir> # validate a project's timeline
docshort doctor                         # check env + renderer binary
docshort version                        # DocShort AI v0.1.0
```

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| `Rust renderer executable 'docshort-renderer' not found` | `cargo build --release --manifest-path renderer/Cargo.toml` or put the binary on `PATH` |
| Narration/TTS not working (`kokoro`) | `pip install -e ".[tts]"` |
| No music | Set `FREESOUND_API_KEY` |
| No LLM configured | Set one of `OPENAI_API_KEY` / `OLLAMA_HOST` / `GEMINI_API_KEY` |

---

See [README.md](../README.md) for features, architecture, and project status.
