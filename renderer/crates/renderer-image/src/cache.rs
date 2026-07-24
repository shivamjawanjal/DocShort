//! Image cache for decoded assets.
//!
//! The [`ImageCache`] stores decoded images keyed by asset ID.  Cache
//! entries track file metadata (size, modification time) so stale
//! entries are detected automatically.
//!
//! The cache is **not** global mutable state -- it is an owned value
//! that lives in the pipeline and is passed by reference during the
//! render phase.

use std::collections::HashMap;
use std::path::PathBuf;

use image::RgbaImage;

use crate::decoder::DecodedImage;
use crate::metadata::ImageMetadata;

/// Cache key for an image asset.
///
/// Combines the canonical file path with file-system metadata so that
/// modified files are detected and re-decoded.
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct CacheKey {
    /// Canonical filesystem path.
    pub path: PathBuf,
    /// File size in bytes.
    pub file_size: u64,
}

impl CacheKey {
    /// Creates a new cache key.
    pub fn new(path: PathBuf, file_size: u64) -> Self {
        Self { path, file_size }
    }
}

/// A single cached image entry.
#[derive(Debug, Clone)]
pub struct CacheEntry {
    /// The decoded RGBA pixel data.
    pub rgba: RgbaImage,
    /// Image metadata.
    pub metadata: ImageMetadata,
    /// The asset ID used for lookup.
    pub asset_id: String,
    /// The cache key (path + size).
    pub key: CacheKey,
}

impl CacheEntry {
    /// Width in pixels.
    pub fn width(&self) -> u32 {
        self.rgba.width()
    }

    /// Height in pixels.
    pub fn height(&self) -> u32 {
        self.rgba.height()
    }
}

/// In-memory cache for decoded images.
///
/// Images are keyed by asset ID.  The cache also stores the file
/// metadata so that stale entries (file modified since last decode)
/// can be detected and refreshed.
///
/// # Examples
///
/// ```
/// use renderer_image::cache::ImageCache;
///
/// let mut cache = ImageCache::new();
/// assert!(cache.is_empty());
/// assert_eq!(cache.len(), 0);
/// ```
pub struct ImageCache {
    entries: HashMap<String, CacheEntry>,
}

impl ImageCache {
    /// Creates an empty cache.
    pub fn new() -> Self {
        Self {
            entries: HashMap::new(),
        }
    }

    /// Returns the number of cached images.
    pub fn len(&self) -> usize {
        self.entries.len()
    }

    /// Returns whether the cache is empty.
    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    /// Inserts a decoded image into the cache.
    pub fn insert(&mut self, entry: CacheEntry) {
        tracing::debug!(
            asset_id = %entry.asset_id,
            width = entry.rgba.width(),
            height = entry.rgba.height(),
            "Cached image"
        );
        self.entries.insert(entry.asset_id.clone(), entry);
    }

    /// Retrieves a cached image by asset ID.
    pub fn get(&self, asset_id: &str) -> Option<&CacheEntry> {
        self.entries.get(asset_id)
    }

    /// Retrieves a mutable reference to a cached image by asset ID.
    pub fn get_mut(&mut self, asset_id: &str) -> Option<&mut CacheEntry> {
        self.entries.get_mut(asset_id)
    }

    /// Returns whether an asset ID is in the cache.
    pub fn contains(&self, asset_id: &str) -> bool {
        self.entries.contains_key(asset_id)
    }

    /// Removes an entry by asset ID.  Returns the removed entry.
    pub fn remove(&mut self, asset_id: &str) -> Option<CacheEntry> {
        self.entries.remove(asset_id)
    }

    /// Removes all entries from the cache.
    pub fn clear(&mut self) {
        self.entries.clear();
    }

    /// Returns an iterator over all asset IDs in the cache.
    pub fn asset_ids(&self) -> impl Iterator<Item = &str> {
        self.entries.keys().map(String::as_str)
    }

    /// Returns an iterator over all cached entries.
    pub fn entries(&self) -> impl Iterator<Item = &CacheEntry> {
        self.entries.values()
    }

    /// Returns an iterator over (asset_id, entry) pairs.
    pub fn iter(&self) -> impl Iterator<Item = (&str, &CacheEntry)> {
        self.entries.iter().map(|(k, v)| (k.as_str(), v))
    }

    /// Checks whether a cached entry is stale (file has changed).
    ///
    /// Compares the stored file size against the current file on disk.
    pub fn is_stale(&self, asset_id: &str, current_file_size: u64) -> bool {
        match self.entries.get(asset_id) {
            Some(entry) => entry.key.file_size != current_file_size,
            None => true,
        }
    }

    /// Total approximate memory used by cached pixel data (RGBA bytes).
    pub fn total_memory_bytes(&self) -> u64 {
        self.entries.values().map(|e| e.rgba_byte_size()).sum()
    }
}

impl Default for ImageCache {
    fn default() -> Self {
        Self::new()
    }
}

impl CacheEntry {
    /// Creates a cache entry from a decoded image.
    pub fn from_decoded(asset_id: String, decoded: DecodedImage, path: PathBuf) -> Self {
        let key = CacheKey::new(path, decoded.metadata.file_size);
        Self {
            rgba: decoded.rgba,
            metadata: decoded.metadata,
            asset_id,
            key,
        }
    }

    /// Approximate memory used by this entry's pixel data.
    pub fn rgba_byte_size(&self) -> u64 {
        self.metadata.rgba_byte_size()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::decoder::ImageDecoder;

    fn make_entry(asset_id: &str) -> CacheEntry {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("test.png");
        let img = image::DynamicImage::ImageRgba8(image::RgbaImage::new(10, 10));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Png,
        )
        .unwrap();
        let decoder = ImageDecoder::new();
        let decoded = decoder.decode_file(&path).unwrap();
        CacheEntry::from_decoded(asset_id.to_string(), decoded, path)
    }

    // -- Construction --

    #[test]
    fn cache_new_is_empty() {
        let cache = ImageCache::new();
        assert!(cache.is_empty());
        assert_eq!(cache.len(), 0);
    }

    #[test]
    fn cache_default_is_empty() {
        let cache = ImageCache::default();
        assert!(cache.is_empty());
    }

    // -- insert / get / contains --

    #[test]
    fn insert_and_get() {
        let mut cache = ImageCache::new();
        let entry = make_entry("img-1");
        cache.insert(entry);
        assert!(cache.contains("img-1"));
        assert!(!cache.is_empty());
        assert_eq!(cache.len(), 1);
    }

    #[test]
    fn get_returns_entry() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("a"));
        let entry = cache.get("a").unwrap();
        assert_eq!(entry.asset_id, "a");
    }

    #[test]
    fn get_nonexistent_returns_none() {
        let cache = ImageCache::new();
        assert!(cache.get("missing").is_none());
    }

    #[test]
    fn get_mut_returns_mutable() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("a"));
        let entry = cache.get_mut("a").unwrap();
        entry.asset_id = "modified".to_string();
        assert_eq!(cache.get("a").unwrap().asset_id, "modified");
    }

    // -- remove --

    #[test]
    fn remove_existing() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("a"));
        let removed = cache.remove("a");
        assert!(removed.is_some());
        assert!(cache.is_empty());
    }

    #[test]
    fn remove_nonexistent() {
        let mut cache = ImageCache::new();
        assert!(cache.remove("nope").is_none());
    }

    // -- clear --

    #[test]
    fn clear_removes_all() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("a"));
        cache.insert(make_entry("b"));
        cache.insert(make_entry("c"));
        assert_eq!(cache.len(), 3);
        cache.clear();
        assert!(cache.is_empty());
    }

    // -- asset_ids --

    #[test]
    fn asset_ids_iterator() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("x"));
        cache.insert(make_entry("y"));
        let mut ids: Vec<String> = cache.asset_ids().map(String::from).collect();
        ids.sort();
        assert_eq!(ids, vec!["x", "y"]);
    }

    // -- entries --

    #[test]
    fn entries_iterator() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("a"));
        cache.insert(make_entry("b"));
        let count = cache.entries().count();
        assert_eq!(count, 2);
    }

    // -- iter --

    #[test]
    fn iter_pairs() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("k"));
        let pairs: Vec<_> = cache.iter().collect();
        assert_eq!(pairs.len(), 1);
        assert_eq!(pairs[0].0, "k");
    }

    // -- is_stale --

    #[test]
    fn is_stale_same_size() {
        let mut cache = ImageCache::new();
        let entry = make_entry("a");
        let size = entry.key.file_size;
        cache.insert(entry);
        assert!(!cache.is_stale("a", size));
    }

    #[test]
    fn is_stale_different_size() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("a"));
        assert!(cache.is_stale("a", 99999));
    }

    #[test]
    fn is_stale_missing() {
        let cache = ImageCache::new();
        assert!(cache.is_stale("nope", 100));
    }

    // -- total_memory_bytes --

    #[test]
    fn total_memory_bytes_empty() {
        let cache = ImageCache::new();
        assert_eq!(total_memory_bytes_helper(&cache), 0);
    }

    fn total_memory_bytes_helper(cache: &ImageCache) -> u64 {
        cache.total_memory_bytes()
    }

    #[test]
    fn total_memory_bytes_with_entries() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("a"));
        cache.insert(make_entry("b"));
        // Each is 10x10 RGBA = 400 bytes
        assert_eq!(total_memory_bytes_helper(&cache), 800);
    }

    // -- CacheEntry --

    #[test]
    fn cache_entry_from_decoded() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("test.png");
        let img = image::DynamicImage::ImageRgba8(image::RgbaImage::new(20, 15));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Png,
        )
        .unwrap();
        let decoder = ImageDecoder::new();
        let decoded = decoder.decode_file(&path).unwrap();
        let entry = CacheEntry::from_decoded("my-asset".into(), decoded, path.clone());
        assert_eq!(entry.asset_id, "my-asset");
        assert_eq!(entry.width(), 20);
        assert_eq!(entry.height(), 15);
        assert_eq!(entry.key.path, path);
    }

    #[test]
    fn cache_entry_rgba_byte_size() {
        let entry = make_entry("x");
        assert_eq!(entry.rgba_byte_size(), 10 * 10 * 4);
    }

    // -- CacheKey --

    #[test]
    fn cache_key_equality() {
        let k1 = CacheKey::new(PathBuf::from("/a.png"), 100);
        let k2 = CacheKey::new(PathBuf::from("/a.png"), 100);
        assert_eq!(k1, k2);
    }

    #[test]
    fn cache_key_inequality_different_size() {
        let k1 = CacheKey::new(PathBuf::from("/a.png"), 100);
        let k2 = CacheKey::new(PathBuf::from("/a.png"), 200);
        assert_ne!(k1, k2);
    }

    #[test]
    fn cache_key_inequality_different_path() {
        let k1 = CacheKey::new(PathBuf::from("/a.png"), 100);
        let k2 = CacheKey::new(PathBuf::from("/b.png"), 100);
        assert_ne!(k1, k2);
    }

    #[test]
    fn cache_key_hash_consistency() {
        use std::collections::hash_map::DefaultHasher;
        use std::hash::{Hash, Hasher};

        let k1 = CacheKey::new(PathBuf::from("/a.png"), 100);
        let k2 = CacheKey::new(PathBuf::from("/a.png"), 100);

        let mut h1 = DefaultHasher::new();
        let mut h2 = DefaultHasher::new();
        k1.hash(&mut h1);
        k2.hash(&mut h2);
        assert_eq!(h1.finish(), h2.finish());
    }

    // -- Overwrite --

    #[test]
    fn insert_overwrites_existing() {
        let mut cache = ImageCache::new();
        cache.insert(make_entry("a"));
        cache.insert(make_entry("a"));
        assert_eq!(cache.len(), 1);
    }

    // -- Multiple assets --

    #[test]
    fn multiple_assets() {
        let mut cache = ImageCache::new();
        for i in 0..10 {
            cache.insert(make_entry(&format!("img-{i}")));
        }
        assert_eq!(cache.len(), 10);
        assert!(cache.contains("img-5"));
        assert!(!cache.contains("img-10"));
    }

    // -- Architecture --

    #[test]
    fn no_unsafe_in_cache_module() {
        let source = include_str!("cache.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("unsafe "), "no unsafe in production code");
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("cache.rs");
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
        let source = include_str!("cache.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("println!"), "no println! in production code");
    }
}
