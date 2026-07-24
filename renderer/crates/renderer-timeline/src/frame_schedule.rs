//! Frame cursor for iterating over a frame schedule.
//!
//! The [`FrameCursor`] provides an iterator interface over a
//! [`FrameSchedule`], yielding references to each [`FrameEntry`]
//! in order. It also supports seeking to specific frames and
//! querying boundary information.
//!
//! The cursor is lightweight and borrows the schedule immutably.

use crate::schedule::{FrameEntry, FrameSchedule};

/// An iterator over frame entries in a [`FrameSchedule`].
///
/// Yields `&FrameEntry` references in ascending `frame_index` order.
///
/// # Example
///
/// ```ignore
/// let schedule = TimelineBuilder::build(&project, &config)?;
/// let cursor = FrameCursor::new(&schedule);
/// for entry in cursor {
///     println!("Frame {}: scene={}", entry.frame_index, entry.scene_id);
/// }
/// ```
pub struct FrameCursor<'a> {
    schedule: &'a FrameSchedule,
    position: usize,
    end: usize,
}

impl<'a> FrameCursor<'a> {
    /// Create a new cursor at the start of the schedule.
    #[must_use]
    pub fn new(schedule: &'a FrameSchedule) -> Self {
        let end = schedule.entries.len();
        Self {
            schedule,
            position: 0,
            end,
        }
    }

    /// Create a cursor starting at the given frame index.
    ///
    /// If `frame_index` is beyond the schedule, the cursor starts
    /// at the end (yields no entries).
    #[must_use]
    pub fn at(schedule: &'a FrameSchedule, frame_index: u64) -> Self {
        let position = schedule
            .entries
            .binary_search_by_key(&frame_index, |e| e.frame_index)
            .unwrap_or_else(|i| i);
        let end = schedule.entries.len();
        Self {
            schedule,
            position,
            end,
        }
    }

    /// Create a cursor limited to a specific frame range `[start, end)`.
    ///
    /// The cursor will only yield entries with `frame_index` in
    /// `start..end`.
    #[must_use]
    pub fn range(schedule: &'a FrameSchedule, start: u64, end: u64) -> Self {
        let start_pos = schedule
            .entries
            .binary_search_by_key(&start, |e| e.frame_index)
            .unwrap_or_else(|i| i);
        let end_pos = schedule
            .entries
            .binary_search_by_key(&end, |e| e.frame_index)
            .unwrap_or_else(|i| i);
        Self {
            schedule,
            position: start_pos,
            end: end_pos,
        }
    }

    /// Get the current position (index into entries).
    #[must_use]
    pub fn position(&self) -> usize {
        self.position
    }

    /// Get the number of remaining entries from current position.
    #[must_use]
    pub fn remaining(&self) -> usize {
        self.end.saturating_sub(self.position)
    }

    /// Check if there are more entries.
    #[must_use]
    pub fn has_next(&self) -> bool {
        self.position < self.end
    }

    /// Check if the cursor has no remaining entries.
    #[must_use]
    pub fn is_empty(&self) -> bool {
        self.position >= self.end
    }

    /// Peek at the next entry without advancing.
    #[must_use]
    pub fn peek(&self) -> Option<&'a FrameEntry> {
        self.schedule.entries.get(self.position)
    }

    /// Advance to the next entry and return the current one.
    pub fn next_entry(&mut self) -> Option<&'a FrameEntry> {
        if self.position < self.end {
            let entry = self.schedule.entries.get(self.position);
            if entry.is_some() {
                self.position += 1;
            }
            entry
        } else {
            None
        }
    }

    /// Seek to the given frame index.
    ///
    /// If the frame exists in the schedule, positions the cursor
    /// at that entry. If not, positions at the next entry that
    /// would follow.
    pub fn seek_to(&mut self, frame_index: u64) {
        self.position = self
            .schedule
            .entries
            .binary_search_by_key(&frame_index, |e| e.frame_index)
            .unwrap_or_else(|i| i);
    }

    /// Reset the cursor to the beginning.
    pub fn reset(&mut self) {
        self.position = 0;
    }

    /// Get a reference to the underlying schedule.
    #[must_use]
    pub fn schedule(&self) -> &'a FrameSchedule {
        self.schedule
    }
}

impl<'a> Iterator for FrameCursor<'a> {
    type Item = &'a FrameEntry;

    fn next(&mut self) -> Option<Self::Item> {
        if self.position < self.end {
            let entry = self.schedule.entries.get(self.position);
            self.position += 1;
            entry
        } else {
            None
        }
    }

    fn size_hint(&self) -> (usize, Option<usize>) {
        let remaining = self.remaining();
        (remaining, Some(remaining))
    }
}

impl<'a> ExactSizeIterator for FrameCursor<'a> {}

/// Range-based cursor for iterating over a subset of frames.
pub struct FrameRange<'a> {
    schedule: &'a FrameSchedule,
    start: usize,
    end: usize,
}

impl<'a> FrameRange<'a> {
    /// Create a range cursor for frames `start_frame..end_frame`.
    #[must_use]
    pub fn new(schedule: &'a FrameSchedule, start_frame: u64, end_frame: u64) -> Self {
        let start = schedule
            .entries
            .binary_search_by_key(&start_frame, |e| e.frame_index)
            .unwrap_or_else(|i| i);
        let end = schedule
            .entries
            .binary_search_by_key(&end_frame, |e| e.frame_index)
            .unwrap_or_else(|i| i);
        Self {
            schedule,
            start,
            end,
        }
    }

    /// Get the number of entries in this range.
    #[must_use]
    pub fn len(&self) -> usize {
        self.end.saturating_sub(self.start)
    }

    /// Check if the range is empty.
    #[must_use]
    pub fn is_empty(&self) -> bool {
        self.start >= self.end
    }
}

impl<'a> Iterator for FrameRange<'a> {
    type Item = &'a FrameEntry;

    fn next(&mut self) -> Option<Self::Item> {
        if self.start < self.end {
            let entry = self.schedule.entries.get(self.start);
            self.start += 1;
            entry
        } else {
            None
        }
    }

    fn size_hint(&self) -> (usize, Option<usize>) {
        let remaining = self.len();
        (remaining, Some(remaining))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::schedule::{FrameEntry, FrameSchedule, SceneBoundary};
    use indexmap::IndexMap;

    fn make_entries(count: u64) -> Vec<FrameEntry> {
        (0..count)
            .map(|i| FrameEntry {
                frame_index: i,
                scene_id: format!("scene-{}", i / 10),
                tracks: IndexMap::new(),
            })
            .collect()
    }

    fn make_schedule(count: u64) -> FrameSchedule {
        FrameSchedule {
            entries: make_entries(count),
            segments: vec![],
            boundaries: vec![SceneBoundary {
                frame_index: 0,
                prev_scene_id: "".into(),
                next_scene_id: "scene-0".into(),
            }],
            tracks: IndexMap::new(),
            total_frames: count,
            fps: 24.0,
        }
    }

    // ------------------------------------------------------------------
    // FrameCursor::new tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_new_starts_at_zero() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::new(&sched);
        assert_eq!(cursor.position(), 0);
    }

    #[test]
    fn cursor_new_has_remaining() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::new(&sched);
        assert_eq!(cursor.remaining(), 10);
    }

    #[test]
    fn cursor_new_has_next() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::new(&sched);
        assert!(cursor.has_next());
    }

    // ------------------------------------------------------------------
    // FrameCursor::at tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_at_exact_frame() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::at(&sched, 5);
        assert_eq!(cursor.position(), 5);
    }

    #[test]
    fn cursor_at_first_frame() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::at(&sched, 0);
        assert_eq!(cursor.position(), 0);
    }

    #[test]
    fn cursor_at_beyond_end() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::at(&sched, 100);
        assert_eq!(cursor.position(), 10);
        assert!(!cursor.has_next());
    }

    // ------------------------------------------------------------------
    // FrameCursor::range tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_range_limits_iteration() {
        let sched = make_schedule(20);
        let cursor = FrameCursor::range(&sched, 5, 10);
        let entries: Vec<_> = cursor.collect();
        assert_eq!(entries.len(), 5);
        assert_eq!(entries[0].frame_index, 5);
        assert_eq!(entries[4].frame_index, 9);
    }

    #[test]
    fn cursor_range_empty() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::range(&sched, 15, 20);
        assert!(cursor.is_empty());
    }

    // ------------------------------------------------------------------
    // Iterator tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_iterates_all() {
        let sched = make_schedule(5);
        let cursor = FrameCursor::new(&sched);
        let frames: Vec<u64> = cursor.map(|e| e.frame_index).collect();
        assert_eq!(frames, vec![0, 1, 2, 3, 4]);
    }

    #[test]
    fn cursor_iterate_empty() {
        let sched = make_schedule(0);
        let cursor = FrameCursor::new(&sched);
        let count = cursor.count();
        assert_eq!(count, 0);
    }

    #[test]
    fn cursor_collect() {
        let sched = make_schedule(3);
        let entries: Vec<_> = FrameCursor::new(&sched).collect();
        assert_eq!(entries.len(), 3);
    }

    #[test]
    fn cursor_chained() {
        let sched = make_schedule(10);
        let total: u64 = FrameCursor::new(&sched).map(|e| e.frame_index).sum();
        // 0+1+2+...+9 = 45
        assert_eq!(total, 45);
    }

    #[test]
    fn cursor_filter() {
        let sched = make_schedule(10);
        let evens: Vec<_> = FrameCursor::new(&sched)
            .filter(|e| e.frame_index % 2 == 0)
            .collect();
        assert_eq!(evens.len(), 5);
    }

    #[test]
    fn cursor_skip() {
        let sched = make_schedule(10);
        let mut cursor = FrameCursor::new(&sched);
        cursor.nth(3);
        assert_eq!(cursor.position(), 4);
    }

    #[test]
    fn cursor_take() {
        let sched = make_schedule(10);
        let taken: Vec<_> = FrameCursor::new(&sched).take(3).collect();
        assert_eq!(taken.len(), 3);
        assert_eq!(taken[2].frame_index, 2);
    }

    #[test]
    fn cursor_size_hint() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::new(&sched);
        assert_eq!(cursor.size_hint(), (10, Some(10)));
    }

    #[test]
    fn cursor_size_hint_after_advance() {
        let sched = make_schedule(10);
        let mut cursor = FrameCursor::new(&sched);
        cursor.next();
        cursor.next();
        assert_eq!(cursor.size_hint(), (8, Some(8)));
    }

    #[test]
    fn cursor_exact_size_iterator() {
        let sched = make_schedule(10);
        let cursor = FrameCursor::new(&sched);
        assert_eq!(cursor.len(), 10);
    }

    // ------------------------------------------------------------------
    // peek tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_peek() {
        let sched = make_schedule(5);
        let cursor = FrameCursor::new(&sched);
        let entry = cursor.peek().expect("peek");
        assert_eq!(entry.frame_index, 0);
        assert_eq!(cursor.position(), 0); // did not advance
    }

    #[test]
    fn cursor_peek_at_end() {
        let sched = make_schedule(0);
        let cursor = FrameCursor::new(&sched);
        assert!(cursor.peek().is_none());
    }

    // ------------------------------------------------------------------
    // next_entry tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_next_entry() {
        let sched = make_schedule(5);
        let mut cursor = FrameCursor::new(&sched);
        let entry = cursor.next_entry().expect("next");
        assert_eq!(entry.frame_index, 0);
        assert_eq!(cursor.position(), 1);
    }

    #[test]
    fn cursor_next_entry_at_end() {
        let sched = make_schedule(2);
        let mut cursor = FrameCursor::new(&sched);
        cursor.next_entry();
        cursor.next_entry();
        assert!(cursor.next_entry().is_none());
    }

    // ------------------------------------------------------------------
    // seek_to tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_seek_to_exact() {
        let sched = make_schedule(10);
        let mut cursor = FrameCursor::new(&sched);
        cursor.seek_to(7);
        assert_eq!(cursor.position(), 7);
    }

    #[test]
    fn cursor_seek_to_beyond() {
        let sched = make_schedule(10);
        let mut cursor = FrameCursor::new(&sched);
        cursor.seek_to(100);
        assert_eq!(cursor.position(), 10);
    }

    #[test]
    fn cursor_seek_to_beginning() {
        let sched = make_schedule(10);
        let mut cursor = FrameCursor::new(&sched);
        cursor.seek_to(5);
        cursor.seek_to(0);
        assert_eq!(cursor.position(), 0);
    }

    // ------------------------------------------------------------------
    // reset tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_reset() {
        let sched = make_schedule(10);
        let mut cursor = FrameCursor::new(&sched);
        cursor.next();
        cursor.next();
        cursor.reset();
        assert_eq!(cursor.position(), 0);
    }

    // ------------------------------------------------------------------
    // has_next / remaining edge cases
    // ------------------------------------------------------------------

    #[test]
    fn cursor_at_end_no_next() {
        let sched = make_schedule(5);
        let mut cursor = FrameCursor::new(&sched);
        for _ in 0..5 {
            cursor.next();
        }
        assert!(!cursor.has_next());
        assert_eq!(cursor.remaining(), 0);
    }

    // ------------------------------------------------------------------
    // FrameRange tests
    // ------------------------------------------------------------------

    #[test]
    fn frame_range_iterates() {
        let sched = make_schedule(20);
        let range = FrameRange::new(&sched, 5, 10);
        let entries: Vec<_> = range.collect();
        assert_eq!(entries.len(), 5);
        assert_eq!(entries[0].frame_index, 5);
        assert_eq!(entries[4].frame_index, 9);
    }

    #[test]
    fn frame_range_len() {
        let sched = make_schedule(20);
        let range = FrameRange::new(&sched, 3, 7);
        assert_eq!(range.len(), 4);
    }

    #[test]
    fn frame_range_empty() {
        let sched = make_schedule(10);
        let range = FrameRange::new(&sched, 15, 20);
        assert!(range.is_empty());
        assert_eq!(range.len(), 0);
    }

    #[test]
    fn frame_range_size_hint() {
        let sched = make_schedule(20);
        let range = FrameRange::new(&sched, 5, 15);
        assert_eq!(range.size_hint(), (10, Some(10)));
    }

    #[test]
    fn frame_range_exact_size() {
        let sched = make_schedule(20);
        let range = FrameRange::new(&sched, 2, 8);
        assert_eq!(range.len(), 6);
    }

    #[test]
    fn frame_range_single_entry() {
        let sched = make_schedule(10);
        let range = FrameRange::new(&sched, 5, 6);
        let entries: Vec<_> = range.collect();
        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].frame_index, 5);
    }

    #[test]
    fn frame_range_start_equals_end() {
        let sched = make_schedule(10);
        let range = FrameRange::new(&sched, 5, 5);
        assert!(range.is_empty());
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn cursor_deterministic_iteration() {
        let sched = make_schedule(50);
        let run1: Vec<u64> = FrameCursor::new(&sched).map(|e| e.frame_index).collect();
        let run2: Vec<u64> = FrameCursor::new(&sched).map(|e| e.frame_index).collect();
        assert_eq!(run1, run2);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_frame_schedule_production() {
        let source = include_str!("frame_schedule.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "frame_schedule.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_frame_schedule_production() {
        let source = include_str!("frame_schedule.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "frame_schedule.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_todo_or_fixme_in_frame_schedule() {
        let source = include_str!("frame_schedule.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let upper = line.to_uppercase();
            assert!(
                !upper.contains("TODO"),
                "frame_schedule.rs line {}: TODO found",
                i + 1
            );
            assert!(
                !upper.contains("FIXME"),
                "frame_schedule.rs line {}: FIXME found",
                i + 1
            );
        }
    }
}
