//! High-level image loader.
//!
//! The [`ImageLoader`] is the main entry point for the image asset
//! pipeline.  It orchestrates validation, decoding, caching, and
//! optional resizing in a single call.
//!
//! # Pipeline
//!
//! ```text
//! validate(path) -> decode(path) -> cache(id, decoded) -> optional resize
//! ```

use std::path::{Path, PathBuf};

use image::RgbaImage;

use crate::cache::{CacheEntry, CacheKey, ImageCache};
use crate::decoder::ImageDecoder;
use crate::error::ImageError;
use crate::formats::ImageFormat;
use crate::resize::{ResizeEngine, ResizeMode};
use crate::validator::ImageValidator;

/// High-level image loader combining validation, decode, cache, and resize.
///
/// # Examples
///
/// ```no_run
/// use renderer_image::loader::ImageLoader;
/// use std::path::Path;
///
/// let mut loader = ImageLoader::new();
/// let decoded = loader.load(Path::new("photo.png"), "asset-1").unwrap();
/// assert!(decoded.width() > 0);
/// ```
pub struct ImageLoader {
    decoder: ImageDecoder,
    validator: ImageValidator,
    resizer: ResizeEngine,
    cache: ImageCache,
}

impl ImageLoader {
    /// Creates a new loader with default settings.
    pub fn new() -> Self {
        Self {
            decoder: ImageDecoder::new(),
            validator: ImageValidator::new(),
            resizer: ResizeEngine::new(),
            cache: ImageCache::new(),
        }
    }

    /// Creates a loader with custom maximum dimension.
    pub fn with_max_dimension(max_dimension: u32) -> Self {
        Self {
            decoder: ImageDecoder::with_max_dimension(max_dimension),
            validator: ImageValidator::with_max_dimension(max_dimension),
            resizer: ResizeEngine::new(),
            cache: ImageCache::new(),
        }
    }

    /// Returns a reference to the internal cache.
    pub fn cache(&self) -> &ImageCache {
        &self.cache
    }

    /// Returns a mutable reference to the internal cache.
    pub fn cache_mut(&mut self) -> &mut ImageCache {
        &mut self.cache
    }

    /// Consumes the loader, returning the cache.
    pub fn into_cache(self) -> ImageCache {
        self.cache
    }

    /// Loads an image from disk, validates, decodes, and caches it.
    ///
    /// If the asset is already cached, returns the cached version.
    pub fn load(&mut self, path: &Path, asset_id: &str) -> Result<&CacheEntry, ImageError> {
        // Check cache first
        if self.cache.contains(asset_id) {
            // Check staleness
            let file_size = std::fs::metadata(path)
                .map_err(|e| ImageError::Io {
                    message: e.to_string(),
                    path: Some(path.to_path_buf()),
                    source: Some(e),
                })?
                .len();

            if !self.cache.is_stale(asset_id, file_size) {
                tracing::debug!(asset_id = %asset_id, "Cache hit");
                return self
                    .cache
                    .get(asset_id)
                    .ok_or_else(|| ImageError::Internal {
                        message: "cache entry disappeared".into(),
                    });
            }
            tracing::debug!(asset_id = %asset_id, "Cache stale, re-decoding");
            self.cache.remove(asset_id);
        }

        // Validate
        self.validator.validate_file(path)?;

        // Decode
        let decoded = self.decoder.decode_file(path)?;

        // Cache
        let entry = CacheEntry::from_decoded(asset_id.to_string(), decoded, path.to_path_buf());
        self.cache.insert(entry);

        self.cache
            .get(asset_id)
            .ok_or_else(|| ImageError::Internal {
                message: "cache insert failed".into(),
            })
    }

    /// Loads and resizes an image in one call.
    pub fn load_and_resize(
        &mut self,
        path: &Path,
        asset_id: &str,
        target_w: u32,
        target_h: u32,
        mode: ResizeMode,
    ) -> Result<RgbaImage, ImageError> {
        let rgba = self.load(path, asset_id)?.rgba.clone();
        let resized = self.resizer.resize(&rgba, target_w, target_h, mode);
        Ok(resized)
    }

    /// Loads an image from raw bytes.
    pub fn load_bytes(
        &mut self,
        data: &[u8],
        asset_id: &str,
        format: ImageFormat,
    ) -> Result<&CacheEntry, ImageError> {
        if self.cache.contains(asset_id) && !self.cache.is_stale(asset_id, data.len() as u64) {
            return self
                .cache
                .get(asset_id)
                .ok_or_else(|| ImageError::Internal {
                    message: "cache entry disappeared".into(),
                });
        }

        let decoded = self.decoder.decode_bytes(data, format, None)?;

        let entry = CacheEntry {
            rgba: decoded.rgba,
            metadata: decoded.metadata,
            asset_id: asset_id.to_string(),
            key: CacheKey::new(PathBuf::new(), data.len() as u64),
        };
        self.cache.insert(entry);

        self.cache
            .get(asset_id)
            .ok_or_else(|| ImageError::Internal {
                message: "cache insert failed".into(),
            })
    }

    /// Loads multiple images from a list of (path, asset_id) pairs.
    pub fn load_batch(
        &mut self,
        assets: &[(std::path::PathBuf, String)],
    ) -> Vec<Result<(), ImageError>> {
        assets
            .iter()
            .map(|(path, id)| {
                self.load(path, id)?;
                Ok(())
            })
            .collect()
    }

    /// Returns the total memory used by cached images.
    pub fn cached_memory_bytes(&self) -> u64 {
        self.cache.total_memory_bytes()
    }
}

impl Default for ImageLoader {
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
    fn loader_new() {
        let loader = ImageLoader::new();
        assert!(loader.cache().is_empty());
    }

    #[test]
    fn loader_with_max_dimension() {
        let loader = ImageLoader::with_max_dimension(5000);
        assert_eq!(loader.cache().len(), 0);
    }

    #[test]
    fn loader_default() {
        let loader = ImageLoader::default();
        assert!(loader.cache().is_empty());
    }

    // -- load --

    #[test]
    fn load_valid_image() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 80);
        let mut loader = ImageLoader::new();
        let entry = loader.load(&path, "img-1").unwrap();
        assert_eq!(entry.width(), 100);
        assert_eq!(entry.height(), 80);
        assert_eq!(entry.asset_id, "img-1");
    }

    #[test]
    fn load_caches_result() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let mut loader = ImageLoader::new();
        loader.load(&path, "a").unwrap();
        assert!(loader.cache().contains("a"));
        assert_eq!(loader.cache().len(), 1);
    }

    #[test]
    fn load_returns_cached_on_second_call() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let mut loader = ImageLoader::new();
        loader.load(&path, "a").unwrap();
        loader.load(&path, "a").unwrap();
        assert_eq!(loader.cache().len(), 1);
    }

    #[test]
    fn load_nonexistent() {
        let mut loader = ImageLoader::new();
        let result = loader.load(Path::new("/nope.png"), "a");
        assert!(result.is_err());
    }

    #[test]
    fn load_empty_file() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("empty.png");
        std::fs::write(&path, b"").unwrap();
        let mut loader = ImageLoader::new();
        let result = loader.load(&path, "a");
        assert!(result.is_err());
    }

    #[test]
    fn load_corrupt_file() {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join("bad.png");
        std::fs::write(&path, b"not a png").unwrap();
        let mut loader = ImageLoader::new();
        let result = loader.load(&path, "a");
        assert!(result.is_err());
    }

    #[test]
    fn load_exceeds_max_dimension() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 100);
        let mut loader = ImageLoader::with_max_dimension(50);
        let result = loader.load(&path, "a");
        assert!(result.is_err());
    }

    #[test]
    fn load_multiple_assets() {
        let dir = TempDir::new().unwrap();
        let p1 = create_test_png(dir.path(), 10, 10);
        let p2 = dir.path().join("test2.png");
        let img = image::DynamicImage::ImageRgba8(image::RgbaImage::new(20, 20));
        img.write_to(
            &mut std::fs::File::create(&p2).unwrap(),
            image::ImageFormat::Png,
        )
        .unwrap();
        let mut loader = ImageLoader::new();
        loader.load(&p1, "a").unwrap();
        loader.load(&p2, "b").unwrap();
        assert_eq!(loader.cache().len(), 2);
    }

    // -- load_and_resize --

    #[test]
    fn load_and_resize_fit() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 200, 100);
        let mut loader = ImageLoader::new();
        let resized = loader
            .load_and_resize(&path, "a", 100, 100, ResizeMode::Fit)
            .unwrap();
        assert_eq!(resized.width(), 100);
        assert_eq!(resized.height(), 100);
    }

    #[test]
    fn load_and_resize_stretch() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 50);
        let mut loader = ImageLoader::new();
        let resized = loader
            .load_and_resize(&path, "a", 200, 200, ResizeMode::Stretch)
            .unwrap();
        assert_eq!(resized.width(), 200);
        assert_eq!(resized.height(), 200);
    }

    #[test]
    fn load_and_resize_fill() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 200, 100);
        let mut loader = ImageLoader::new();
        let resized = loader
            .load_and_resize(&path, "a", 100, 100, ResizeMode::Fill)
            .unwrap();
        assert_eq!(resized.width(), 100);
        assert_eq!(resized.height(), 100);
    }

    #[test]
    fn load_and_resize_original() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 150, 75);
        let mut loader = ImageLoader::new();
        let resized = loader
            .load_and_resize(&path, "a", 100, 100, ResizeMode::Original)
            .unwrap();
        assert_eq!(resized.width(), 150);
        assert_eq!(resized.height(), 75);
    }

    // -- load_bytes --

    #[test]
    fn load_bytes_valid() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let data = std::fs::read(&path).unwrap();
        let mut loader = ImageLoader::new();
        let entry = loader
            .load_bytes(&data, "bytes-1", ImageFormat::Png)
            .unwrap();
        assert_eq!(entry.width(), 10);
        assert_eq!(entry.height(), 10);
    }

    #[test]
    fn load_bytes_empty() {
        let mut loader = ImageLoader::new();
        let result = loader.load_bytes(&[], "a", ImageFormat::Png);
        assert!(result.is_err());
    }

    #[test]
    fn load_bytes_corrupt() {
        let mut loader = ImageLoader::new();
        let result = loader.load_bytes(b"not valid", "a", ImageFormat::Png);
        assert!(result.is_err());
    }

    #[test]
    fn load_bytes_caches() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let data = std::fs::read(&path).unwrap();
        let mut loader = ImageLoader::new();
        loader.load_bytes(&data, "b", ImageFormat::Png).unwrap();
        assert!(loader.cache().contains("b"));
    }

    // -- load_batch --

    #[test]
    fn load_batch_all_valid() {
        let dir = TempDir::new().unwrap();
        let p1 = create_test_png(dir.path(), 10, 10);
        let p2 = create_test_png(dir.path(), 20, 20);
        let mut loader = ImageLoader::new();
        let results = loader.load_batch(&[(p1, "a".into()), (p2, "b".into())]);
        assert_eq!(results.len(), 2);
        assert!(results[0].is_ok());
        assert!(results[1].is_ok());
        assert_eq!(loader.cache().len(), 2);
    }

    #[test]
    fn load_batch_with_failure() {
        let dir = TempDir::new().unwrap();
        let p1 = create_test_png(dir.path(), 10, 10);
        let mut loader = ImageLoader::new();
        let results = loader.load_batch(&[
            (p1, "a".into()),
            (std::path::PathBuf::from("/nope.png"), "b".into()),
        ]);
        assert_eq!(results.len(), 2);
        assert!(results[0].is_ok());
        assert!(results[1].is_err());
    }

    #[test]
    fn load_batch_empty() {
        let mut loader = ImageLoader::new();
        let results = loader.load_batch(&[]);
        assert!(results.is_empty());
    }

    // -- cached_memory_bytes --

    #[test]
    fn cached_memory_bytes_empty() {
        let loader = ImageLoader::new();
        assert_eq!(loader.cached_memory_bytes(), 0);
    }

    #[test]
    fn cached_memory_bytes_with_entries() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 100, 100);
        let mut loader = ImageLoader::new();
        loader.load(&path, "a").unwrap();
        assert!(loader.cached_memory_bytes() > 0);
    }

    // -- into_cache --

    #[test]
    fn into_cache() {
        let dir = TempDir::new().unwrap();
        let path = create_test_png(dir.path(), 10, 10);
        let mut loader = ImageLoader::new();
        loader.load(&path, "a").unwrap();
        let cache = loader.into_cache();
        assert!(cache.contains("a"));
    }

    // -- cache_mut --

    #[test]
    fn cache_mut_allows_direct_access() {
        let mut loader = ImageLoader::new();
        loader.cache_mut().clear();
        assert!(loader.cache().is_empty());
    }

    // -- Architecture --

    #[test]
    fn no_unsafe_in_loader_module() {
        let source = include_str!("loader.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("unsafe "), "no unsafe in production code");
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("loader.rs");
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
        let source = include_str!("loader.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("println!"), "no println! in production code");
    }
}
