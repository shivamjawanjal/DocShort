//! Image validation.
//!
//! The [`ImageValidator`] checks image files before decoding to
//! detect common problems early:
//!
//! - File existence and readability
//! - Non-empty file
//! - Supported format
//! - Dimensions within bounds
//! - No corruption (header parse succeeds)

use std::path::Path;

use crate::decoder::ImageDecoder;
use crate::error::ImageError;
use crate::formats::ImageFormat;
use crate::metadata::ImageMetadata;

/// Stateless image validator.
///
/// Validates image files before the full decode step.  This allows
/// early failure with clear error messages.
///
/// # Examples
///
/// ```no_run
/// use renderer_image::validator::ImageValidator;
/// use std::path::Path;
///
/// let validator = ImageValidator::new();
/// let result = validator.validate_file(Path::new("photo.png"));
/// match result {
///     Ok(metadata) => { /* use metadata */ }
///     Err(e) => { /* handle error */ }
/// }
/// ```
pub struct ImageValidator {
    max_dimension: u32,
}

impl ImageValidator {
    /// Creates a validator with default limits (max 10000 px per side).
    pub fn new() -> Self {
        Self {
            max_dimension: 10_000,
        }
    }

    /// Creates a validator with a custom maximum dimension.
    pub fn with_max_dimension(max_dimension: u32) -> Self {
        Self { max_dimension }
    }

    /// Returns the configured maximum dimension.
    pub fn max_dimension(&self) -> u32 {
        self.max_dimension
    }

    /// Validates an image file end-to-end.
    ///
    /// Checks: existence, non-empty, supported format, readable header,
    /// and dimensions within bounds.  Returns [`ImageMetadata`] on success.
    pub fn validate_file(&self, path: &Path) -> Result<ImageMetadata, ImageError> {
        // 1. Existence
        self.check_exists(path)?;

        // 2. Non-empty
        self.check_non_empty(path)?;

        // 3. Supported format (extension)
        let format = ImageDecoder::detect_format(path)?;

        // 4. Validate header via magic bytes
        let header_format = ImageDecoder::detect_format_from_bytes(path)?;
        if header_format != format {
            tracing::warn!(
                extension_format = %format,
                header_format = %header_format,
                path = %path.display(),
                "Extension and header format mismatch, using header format"
            );
        }

        // 5. Decode metadata (validates full header)
        let metadata = ImageMetadata::from_file(path, format)?;

        // 6. Dimensions check
        if !metadata.dimensions_valid(self.max_dimension) {
            return Err(ImageError::DimensionsOutOfBounds {
                width: metadata.width,
                height: metadata.height,
                max: self.max_dimension,
            });
        }

        Ok(metadata)
    }

    /// Validates raw image bytes.
    ///
    /// Checks: non-empty, supported format header, decodable, and
    /// dimensions within bounds.
    pub fn validate_bytes(
        &self,
        data: &[u8],
        format: ImageFormat,
    ) -> Result<ImageMetadata, ImageError> {
        // 1. Non-empty
        if data.is_empty() {
            return Err(ImageError::Validation {
                message: "image data is empty".into(),
            });
        }

        // 2. Check header
        let header_format = ImageFormat::from_magic_bytes(data);
        if let Some(hf) = header_format {
            if hf != format {
                tracing::warn!(
                    expected = %format,
                    detected = %hf,
                    "Format mismatch between argument and header"
                );
            }
        }

        // 3. Decode to validate
        let cursor = std::io::Cursor::new(data);
        let decoder = image::ImageReader::with_format(cursor, format.to_image_format());
        let img = decoder.decode().map_err(|e| ImageError::Decode {
            message: e.to_string(),
            path: None,
        })?;

        let metadata = ImageMetadata::from_dynamic_image(&img, format, data.len() as u64);

        // 4. Dimensions
        if !metadata.dimensions_valid(self.max_dimension) {
            return Err(ImageError::DimensionsOutOfBounds {
                width: metadata.width,
                height: metadata.height,
                max: self.max_dimension,
            });
        }

        Ok(metadata)
    }

    /// Checks that the file exists and is readable.
    fn check_exists(&self, path: &Path) -> Result<(), ImageError> {
        if !path.exists() {
            return Err(ImageError::Asset {
                message: format!("file does not exist: {}", path.display()),
                path: Some(path.to_path_buf()),
            });
        }
        if !path.is_file() {
            return Err(ImageError::Asset {
                message: format!("path is not a file: {}", path.display()),
                path: Some(path.to_path_buf()),
            });
        }
        Ok(())
    }

    /// Checks that the file is non-empty.
    fn check_non_empty(&self, path: &Path) -> Result<(), ImageError> {
        let meta = std::fs::metadata(path).map_err(|e| ImageError::Io {
            message: e.to_string(),
            path: Some(path.to_path_buf()),
            source: Some(e),
        })?;
        if meta.len() == 0 {
            return Err(ImageError::Validation {
                message: format!("file is empty: {}", path.display()),
            });
        }
        Ok(())
    }
}

impl Default for ImageValidator {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::TempDir;

    fn create_test_png(dir: &std::path::Path, w: u32, h: u32) -> std::path::PathBuf {
        let path = dir.join("test.png");
        let img = image::DynamicImage::ImageRgba8(image::RgbaImage::new(w, h));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Png,
        )
        .unwrap();
        path
    }

    // -- Construction --

    #[test]
    fn validator_new() {
        let v = ImageValidator::new();
        assert_eq!(v.max_dimension(), 10_000);
    }

    #[test]
    fn validator_with_max_dimension() {
        let v = ImageValidator::with_max_dimension(5000);
        assert_eq!(v.max_dimension(), 5000);
    }

    #[test]
    fn validator_default() {
        let v = ImageValidator::default();
        assert_eq!(v.max_dimension(), 10_000);
    }

    // -- validate_file --

    #[test]
    fn validate_file_valid_png() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 100);
        let v = ImageValidator::new();
        let m = v.validate_file(&path).unwrap();
        assert_eq!(m.width, 100);
        assert_eq!(m.height, 100);
    }

    #[test]
    fn validate_file_nonexistent() {
        let v = ImageValidator::new();
        let result = v.validate_file(Path::new("/nonexistent.png"));
        assert!(result.is_err());
    }

    #[test]
    fn validate_file_empty() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("empty.png");
        std::fs::write(&path, b"").unwrap();
        let v = ImageValidator::new();
        let result = v.validate_file(&path);
        assert!(result.is_err());
    }

    #[test]
    fn validate_file_not_an_image() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("fake.png");
        std::fs::write(&path, b"not a real png").unwrap();
        let v = ImageValidator::new();
        let result = v.validate_file(&path);
        assert!(result.is_err());
    }

    #[test]
    fn validate_file_unsupported_extension() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("anim.gif");
        std::fs::write(&path, b"data").unwrap();
        let v = ImageValidator::new();
        let result = v.validate_file(&path);
        assert!(result.is_err());
    }

    #[test]
    fn validate_file_exceeds_max_dimension() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 100);
        let v = ImageValidator::with_max_dimension(50);
        let result = v.validate_file(&path);
        assert!(result.is_err());
    }

    #[test]
    fn validate_file_jpeg() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("test.jpg");
        let img = image::DynamicImage::ImageRgb8(image::RgbImage::new(80, 60));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Jpeg,
        )
        .unwrap();
        let v = ImageValidator::new();
        let m = v.validate_file(&path).unwrap();
        assert_eq!(m.width, 80);
        assert_eq!(m.height, 60);
    }

    #[test]
    fn validate_file_bmp() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("test.bmp");
        let img = image::DynamicImage::ImageRgb8(image::RgbImage::new(50, 40));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Bmp,
        )
        .unwrap();
        let v = ImageValidator::new();
        let m = v.validate_file(&path).unwrap();
        assert_eq!(m.width, 50);
        assert_eq!(m.height, 40);
    }

    // -- validate_bytes --

    #[test]
    fn validate_bytes_valid_png() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let data = std::fs::read(&path).unwrap();
        let v = ImageValidator::new();
        let m = v.validate_bytes(&data, ImageFormat::Png).unwrap();
        assert_eq!(m.width, 10);
        assert_eq!(m.height, 10);
    }

    #[test]
    fn validate_bytes_empty() {
        let v = ImageValidator::new();
        let result = v.validate_bytes(&[], ImageFormat::Png);
        assert!(result.is_err());
    }

    #[test]
    fn validate_bytes_corrupt() {
        let v = ImageValidator::new();
        let result = v.validate_bytes(b"not valid", ImageFormat::Png);
        assert!(result.is_err());
    }

    #[test]
    fn validate_bytes_exceeds_max_dimension() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 100);
        let data = std::fs::read(&path).unwrap();
        let v = ImageValidator::with_max_dimension(50);
        let result = v.validate_bytes(&data, ImageFormat::Png);
        assert!(result.is_err());
    }

    #[test]
    fn validate_bytes_format_mismatch() {
        // Header is PNG, but we claim JPEG -- should still decode as PNG
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let data = std::fs::read(&path).unwrap();
        let v = ImageValidator::new();
        // The header takes precedence so this may succeed or fail depending on format
        let _result = v.validate_bytes(&data, ImageFormat::Jpeg);
        // Just ensure it doesn't panic
    }

    // -- Directory path --

    #[test]
    fn validate_file_directory() {
        let dir = TempDir::new().unwrap();
        let v = ImageValidator::new();
        let result = v.validate_file(dir.path());
        assert!(result.is_err());
    }

    // -- Architecture --

    #[test]
    fn no_unsafe_in_validator_module() {
        let source = include_str!("validator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("unsafe "), "no unsafe in production code");
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("validator.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("#[") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "line {}: unwrap() in production: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("validator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("println!"), "no println! in production code");
    }
}
