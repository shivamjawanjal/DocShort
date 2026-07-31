# Examples

Example AITL documents and workflows for testing, reference, and learning.

## AITL Documents

Sample AITL (`Project.1`) documents you can render or feed into validators/tests:

| File | What it shows |
|---|---|
| `aitl/sample_minimal.aitl.json` | Minimal valid document — one scene, one video track, builtin solid image |
| `aitl/sample_single_scene.aitl.json` | Simple — one scene with video + narration + caption, effects, remote image |
| `aitl/sample_three_scene.aitl.json` | Advanced — three scenes, narration + music tracks, captions, per-scene effects |

All samples are plain JSON and validate against the AITL `Project.1` structure:

```bash
python -c "from docshort.validate.validator import validate_file; assert validate_file('examples/aitl/sample_minimal.aitl.json').valid"
```

(`docshort timeline validate --path <project-root>` validates a project directory;
the one-liner above validates a standalone AITL file.)

## Sample AI Documentary Project

A full end-to-end sample project is produced by the CLI itself (a project directory with
a generated script, scene plan, timeline, and a rendered MP4):

```bash
docshort init sample-doc
docshort generate --prompt "The History of the Bicycle" --duration 120 --tone educational
```

The finished MP4 lands in `exports/<project_id>.mp4`. If you want a ready-made rendered
demo, re-run the golden end-to-end test which produces one through the real renderer:

```bash
python -m pytest src/tests/test_golden_e2e.py -v
```

## Output

Rendered output MP4 files (from local runs) are placed in `exports/`; this directory is
gitignored — do not commit generated media here.
