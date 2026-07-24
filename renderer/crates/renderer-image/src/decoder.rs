//! Image decoding into RGBA pixel buffers.
//!
//! The [`ImageDecoder`] reads image files from disk and produces
//! [`DecodedImage`] values containing an [`image::RgbaImage`] and its
//! [`ImageMetadata`].  All images are converted to 8-bit RGBA
//! regardless of the source format.
//!
//! Supported formats: PNG, JPEG, WebP, BMP, TIFF.

use std::path::Path;

use image::RgbaImage;

use crate::error::ImageError;
use crate::formats::ImageFormat;
use crate::metadata::ImageMetadata;

/// A decoded image: pixel buffer plus metadata.
///
/// This is the primary output of the decode phase.  It is stored in
/// the [`crate::cache::ImageCache`] and consumed by downstream
/// rendering stages.
#[derive(Debug, Clone)]
pub struct DecodedImage {
    /// The pixel data in RGBA8 format.
    pub rgba: RgbaImage,
    /// Image metadata (dimensions, format, etc.).
    pub metadata: ImageMetadata,
}

impl DecodedImage {
    /// Width in pixels.
    pub fn width(&self) -> u32 {
        self.rgba.width()
    }

    /// Height in pixels.
    pub fn height(&self) -> u32 {
        self.rgba.height()
    }
}

/// Stateless image decoder.
///
/// Reads an image file from disk, decodes it, converts to RGBA8,
/// and returns a [`DecodedImage`].
///
/// # Examples
///
/// ```no_run
/// use renderer_image::decoder::ImageDecoder;
/// use std::path::Path;
///
/// let decoder = ImageDecoder::new();
/// let decoded = decoder.decode_file(Path::new("photo.png")).unwrap();
/// assert!(decoded.width() > 0);
/// ```
pub struct ImageDecoder {
    max_dimension: u32,
}

impl ImageDecoder {
    /// Creates a decoder with default limits (max 10000 px per side).
    pub fn new() -> Self {
        Self {
            max_dimension: 10_000,
        }
    }

    /// Creates a decoder with a custom maximum dimension.
    pub fn with_max_dimension(max_dimension: u32) -> Self {
        Self { max_dimension }
    }

    /// Returns the configured maximum dimension.
    pub fn max_dimension(&self) -> u32 {
        self.max_dimension
    }

    /// Detects the image format from the file extension.
    ///
    /// Returns an error if the extension is not recognized.
    pub fn detect_format(path: &Path) -> Result<ImageFormat, ImageError> {
        let ext =
            path.extension()
                .and_then(|e| e.to_str())
                .ok_or_else(|| ImageError::Validation {
                    message: "file has no extension".into(),
                })?;

        ImageFormat::from_extension(ext).ok_or_else(|| ImageError::UnsupportedFormat {
            format: ext.to_lowercase(),
            path: Some(path.to_path_buf()),
        })
    }

    /// Detects the image format from the file's magic bytes.
    ///
    /// Reads the first 12 bytes and matches against known signatures.
    pub fn detect_format_from_bytes(path: &Path) -> Result<ImageFormat, ImageError> {
        let mut header = [0u8; 12];
        let mut file = std::fs::File::open(path).map_err(|e| ImageError::Io {
            message: e.to_string(),
            path: Some(path.to_path_buf()),
            source: Some(e),
        })?;

        use std::io::Read;
        file.read_exact(&mut header).map_err(|e| ImageError::Io {
            message: e.to_string(),
            path: Some(path.to_path_buf()),
            source: Some(e),
        })?;

        ImageFormat::from_magic_bytes(&header).ok_or_else(|| ImageError::UnsupportedFormat {
            format: "unknown".into(),
            path: Some(path.to_path_buf()),
        })
    }

    /// Decodes an image file into an RGBA buffer.
    ///
    /// Format is detected from the file extension.  The image is
    /// converted to RGBA8 regardless of source format.
    pub fn decode_file(&self, path: &Path) -> Result<DecodedImage, ImageError> {
        let format = Self::detect_format(path)?;

        let file_size = std::fs::metadata(path)
            .map_err(|e| ImageError::Io {
                message: e.to_string(),
                path: Some(path.to_path_buf()),
                source: Some(e),
            })?
            .len();

        let file = std::fs::File::open(path).map_err(|e| ImageError::Io {
            message: e.to_string(),
            path: Some(path.to_path_buf()),
            source: Some(e),
        })?;

        let reader = std::io::BufReader::new(file);
        let decoder = image::ImageReader::with_format(reader, format.to_image_format());

        let dynamic = decoder.decode().map_err(|e| ImageError::Decode {
            message: e.to_string(),
            path: Some(path.to_path_buf()),
        })?;

        let metadata = ImageMetadata::from_dynamic_image(&dynamic, format, file_size);

        if !metadata.dimensions_valid(self.max_dimension) {
            return Err(ImageError::DimensionsOutOfBounds {
                width: metadata.width,
                height: metadata.height,
                max: self.max_dimension,
            });
        }

        let rgba = dynamic.to_rgba8();

        tracing::debug!(
            width = metadata.width,
            height = metadata.height,
            format = %metadata.format,
            "Decoded image"
        );

        Ok(DecodedImage { rgba, metadata })
    }

    /// Decodes raw bytes into an RGBA buffer.
    ///
    /// The `format` must be provided explicitly since there is no
    /// file path to infer from.
    pub fn decode_bytes(
        &self,
        data: &[u8],
        format: ImageFormat,
        source_path: Option<&Path>,
    ) -> Result<DecodedImage, ImageError> {
        if data.is_empty() {
            return Err(ImageError::Validation {
                message: "image data is empty".into(),
            });
        }

        let decoder =
            image::ImageReader::with_format(std::io::Cursor::new(data), format.to_image_format());

        let dynamic = decoder.decode().map_err(|e| ImageError::Decode {
            message: e.to_string(),
            path: source_path.map(|p| p.to_path_buf()),
        })?;

        let metadata = ImageMetadata::from_dynamic_image(&dynamic, format, data.len() as u64);

        if !metadata.dimensions_valid(self.max_dimension) {
            return Err(ImageError::DimensionsOutOfBounds {
                width: metadata.width,
                height: metadata.height,
                max: self.max_dimension,
            });
        }

        let rgba = dynamic.to_rgba8();

        Ok(DecodedImage { rgba, metadata })
    }
}

impl Default for ImageDecoder {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::TempDir;

    fn create_test_png(dir: &std::path::Path, width: u32, height: u32) -> std::path::PathBuf {
        let path = dir.join("test.png");
        let img =
            image::DynamicImage::ImageRgba8(image::RgbaImage::from_fn(width, height, |x, y| {
                image::Rgba([(x % 256) as u8, (y % 256) as u8, 128, 255])
            }));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Png,
        )
        .unwrap();
        path
    }

    fn create_test_jpeg(dir: &std::path::Path, width: u32, height: u32) -> std::path::PathBuf {
        let path = dir.join("test.jpg");
        let img = image::DynamicImage::ImageRgb8(image::RgbImage::new(width, height));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Jpeg,
        )
        .unwrap();
        path
    }

    fn create_test_bmp(dir: &std::path::Path, width: u32, height: u32) -> std::path::PathBuf {
        let path = dir.join("test.bmp");
        let img = image::DynamicImage::ImageRgb8(image::RgbImage::new(width, height));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Bmp,
        )
        .unwrap();
        path
    }

    // -- detect_format --

    #[test]
    fn detect_format_png() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("a.png");
        assert_eq!(
            ImageDecoder::detect_format(&path).unwrap(),
            ImageFormat::Png
        );
    }

    #[test]
    fn detect_format_jpg() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("a.jpg");
        assert_eq!(
            ImageDecoder::detect_format(&path).unwrap(),
            ImageFormat::Jpeg
        );
    }

    #[test]
    fn detect_format_jpeg() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("a.jpeg");
        assert_eq!(
            ImageDecoder::detect_format(&path).unwrap(),
            ImageFormat::Jpeg
        );
    }

    #[test]
    fn detect_format_webp() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("a.webp");
        assert_eq!(
            ImageDecoder::detect_format(&path).unwrap(),
            ImageFormat::Webp
        );
    }

    #[test]
    fn detect_format_bmp() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("a.bmp");
        assert_eq!(
            ImageDecoder::detect_format(&path).unwrap(),
            ImageFormat::Bmp
        );
    }

    #[test]
    fn detect_format_tiff() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("a.tiff");
        assert_eq!(
            ImageDecoder::detect_format(&path).unwrap(),
            ImageFormat::Tiff
        );
    }

    #[test]
    fn detect_format_tif() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("a.tif");
        assert_eq!(
            ImageDecoder::detect_format(&path).unwrap(),
            ImageFormat::Tiff
        );
    }

    #[test]
    fn detect_format_unknown() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("a.gif");
        assert!(ImageDecoder::detect_format(&path).is_err());
    }

    #[test]
    fn detect_format_no_extension() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("noext");
        assert!(ImageDecoder::detect_format(&path).is_err());
    }

    // -- detect_format_from_bytes --

    #[test]
    fn detect_format_from_bytes_png() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 4, 4);
        assert_eq!(
            ImageDecoder::detect_format_from_bytes(&path).unwrap(),
            ImageFormat::Png
        );
    }

    #[test]
    fn detect_format_from_bytes_jpeg() {
        let dir = TempDir::new().unwrap();
        let path = create_test_jpeg(dir.path(), 4, 4);
        assert_eq!(
            ImageDecoder::detect_format_from_bytes(&path).unwrap(),
            ImageFormat::Jpeg
        );
    }

    #[test]
    fn detect_format_from_bytes_nonexistent() {
        let path = std::path::Path::new("/nonexistent.png");
        assert!(ImageDecoder::detect_format_from_bytes(path).is_err());
    }

    // -- decode_file --

    #[test]
    fn decode_file_png() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let decoder = ImageDecoder::new();
        let decoded = decoder.decode_file(&path).unwrap();
        assert_eq!(decoded.width(), 10);
        assert_eq!(decoded.height(), 10);
        assert_eq!(decoded.metadata.format, ImageFormat::Png);
        assert!(decoded.metadata.has_alpha);
    }

    #[test]
    fn decode_file_jpeg() {
        let dir = TempDir::new().unwrap();
        let path = create_test_jpeg(dir.path(), 20, 15);
        let decoder = ImageDecoder::new();
        let decoded = decoder.decode_file(&path).unwrap();
        assert_eq!(decoded.width(), 20);
        assert_eq!(decoded.height(), 15);
        assert_eq!(decoded.metadata.format, ImageFormat::Jpeg);
        assert!(!decoded.metadata.has_alpha);
    }

    #[test]
    fn decode_file_bmp() {
        let dir = TempDir::new().unwrap();
        let path = create_test_bmp(dir.path(), 8, 6);
        let decoder = ImageDecoder::new();
        let decoded = decoder.decode_file(&path).unwrap();
        assert_eq!(decoded.width(), 8);
        assert_eq!(decoded.height(), 6);
        assert_eq!(decoded.metadata.format, ImageFormat::Bmp);
    }

    #[test]
    fn decode_file_nonexistent() {
        let decoder = ImageDecoder::new();
        let result = decoder.decode_file(std::path::Path::new("/nope.png"));
        assert!(result.is_err());
    }

    #[test]
    fn decode_file_not_an_image() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("fake.png");
        std::fs::write(&path, b"not a real png").unwrap();
        let decoder = ImageDecoder::new();
        let result = decoder.decode_file(&path);
        assert!(result.is_err());
    }

    #[test]
    fn decode_file_unsupported_extension() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("anim.gif");
        std::fs::write(&path, b"fake").unwrap();
        let decoder = ImageDecoder::new();
        let result = decoder.decode_file(&path);
        assert!(result.is_err());
    }

    #[test]
    fn decode_file_exceeds_max_dimension() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 100);
        let decoder = ImageDecoder::with_max_dimension(50);
        let result = decoder.decode_file(&path);
        assert!(result.is_err());
    }

    // -- decode_bytes --

    #[test]
    fn decode_bytes_png() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let data = std::fs::read(&path).unwrap();
        let decoder = ImageDecoder::new();
        let decoded = decoder
            .decode_bytes(&data, ImageFormat::Png, Some(&path))
            .unwrap();
        assert_eq!(decoded.width(), 10);
        assert_eq!(decoded.height(), 10);
    }

    #[test]
    fn decode_bytes_empty() {
        let decoder = ImageDecoder::new();
        let result = decoder.decode_bytes(&[], ImageFormat::Png, None);
        assert!(result.is_err());
    }

    #[test]
    fn decode_bytes_corrupt() {
        let decoder = ImageDecoder::new();
        let result = decoder.decode_bytes(b"not valid image data", ImageFormat::Png, None);
        assert!(result.is_err());
    }

    #[test]
    fn decode_bytes_exceeds_max_dimension() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 100);
        let data = std::fs::read(&path).unwrap();
        let decoder = ImageDecoder::with_max_dimension(50);
        let result = decoder.decode_bytes(&data, ImageFormat::Png, None);
        assert!(result.is_err());
    }

    // -- Default trait --

    #[test]
    fn default_decoder() {
        let decoder = ImageDecoder::default();
        assert_eq!(decoder.max_dimension(), 10_000);
    }

    // -- DecodedImage methods --

    #[test]
    fn decoded_image_width_height() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 32, 24);
        let decoder = ImageDecoder::new();
        let decoded = decoder.decode_file(&path).unwrap();
        assert_eq!(decoded.width(), 32);
        assert_eq!(decoded.height(), 24);
    }

    // -- Pixel data integrity --

    #[test]
    fn decode_preserves_pixel_data() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 4, 4);
        let decoder = ImageDecoder::new();
        let decoded = decoder.decode_file(&path).unwrap();

        // Check that the first pixel has the expected values
        let pixel = decoded.rgba.get_pixel(0, 0);
        assert_eq!(pixel.0[0], 0); // x % 256 = 0
        assert_eq!(pixel.0[1], 0); // y % 256 = 0
        assert_eq!(pixel.0[2], 128);
        assert_eq!(pixel.0[3], 255);
    }

    // -- Metadata from decoded --

    #[test]
    fn decode_populates_metadata() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 64, 48);
        let decoder = ImageDecoder::new();
        let decoded = decoder.decode_file(&path).unwrap();
        assert_eq!(decoded.metadata.width, 64);
        assert_eq!(decoded.metadata.height, 48);
        assert!(decoded.metadata.file_size > 0);
        assert_eq!(decoded.metadata.format, ImageFormat::Png);
    }

    // -- Architecture --

    #[test]
    fn no_unsafe_in_decoder_module() {
        let source = include_str!("decoder.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("unsafe "), "no unsafe in production code");
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("decoder.rs");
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
        let source = include_str!("decoder.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("println!"), "no println! in production code");
    }
}
