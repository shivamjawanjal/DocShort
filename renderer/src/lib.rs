/// Main rendering engine for DocShort AI.
///
/// Reads an AITL document, resolves assets, renders frames,
/// mixes audio, and produces the final MP4 output.

pub mod ali;
pub mod motion;
pub mod camera;
pub mod effects;
pub mod subtitle;
pub mod exporter;
pub mod bridge;

use std::path::Path;

/// Render a documentary from an AITL file.
pub fn render(aitl_path: &Path, output_path: &Path) -> Result<(), Box<dyn std::error::Error>> {
    let _project = ali::parse_aitl(aitl_path)?;
    eprintln!("Rendering {} -> {}", aitl_path.display(), output_path.display());
    // TODO: Frame loop, compositing, encoding, muxing
    Ok(())
}
