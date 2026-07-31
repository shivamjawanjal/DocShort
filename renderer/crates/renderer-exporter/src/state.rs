//! Pipeline state machine for the export workflow.
//!
//! Manages the [`Exporter`](crate::exporter::Exporter) lifecycle
//! transitions. The state machine enforces valid transitions and
//! prevents illegal operations (e.g. writing frames after finalization).

/// Lifecycle state of the export pipeline.
///
/// # Valid Transitions
///
/// ```text
/// Idle → Encoding       (first write_frame or write_audio)
/// Encoding → Finalizing (finalize called)
/// Finalizing → Verified (output verified)
/// Verified → Done       (report produced)
/// Idle/Encoding → Cancelled (cancel called)
/// Any → Error           (unrecoverable failure)
/// ```
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum ExportState {
    /// Initial state; no frames or audio have been written yet.
    Idle,
    /// Frames or audio have been written; finalize not yet called.
    Encoding,
    /// `finalize()` has been called; encoders finishing, muxing, verifying.
    Finalizing,
    /// Output verified successfully.
    Verified,
    /// Export completed; report available.
    Done,
    /// Export was cancelled; resources cleaned up.
    Cancelled,
    /// An unrecoverable error occurred.
    Error,
}

impl ExportState {
    /// Returns `true` if the pipeline can still accept frames or audio.
    pub fn can_write(self) -> bool {
        matches!(self, Self::Idle | Self::Encoding)
    }

    /// Returns `true` if the pipeline is in a terminal state.
    pub fn is_terminal(self) -> bool {
        matches!(self, Self::Done | Self::Cancelled | Self::Error)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn idle_can_write() {
        assert!(ExportState::Idle.can_write());
    }

    #[test]
    fn encoding_can_write() {
        assert!(ExportState::Encoding.can_write());
    }

    #[test]
    fn finalizing_cannot_write() {
        assert!(!ExportState::Finalizing.can_write());
    }

    #[test]
    fn verified_cannot_write() {
        assert!(!ExportState::Verified.can_write());
    }

    #[test]
    fn done_cannot_write() {
        assert!(!ExportState::Done.can_write());
    }

    #[test]
    fn cancelled_cannot_write() {
        assert!(!ExportState::Cancelled.can_write());
    }

    #[test]
    fn error_cannot_write() {
        assert!(!ExportState::Error.can_write());
    }

    #[test]
    fn done_is_terminal() {
        assert!(ExportState::Done.is_terminal());
    }

    #[test]
    fn cancelled_is_terminal() {
        assert!(ExportState::Cancelled.is_terminal());
    }

    #[test]
    fn error_is_terminal() {
        assert!(ExportState::Error.is_terminal());
    }

    #[test]
    fn idle_is_not_terminal() {
        assert!(!ExportState::Idle.is_terminal());
    }

    #[test]
    fn encoding_is_not_terminal() {
        assert!(!ExportState::Encoding.is_terminal());
    }

    #[test]
    fn finalizing_is_not_terminal() {
        assert!(!ExportState::Finalizing.is_terminal());
    }

    #[test]
    fn verified_is_not_terminal() {
        assert!(!ExportState::Verified.is_terminal());
    }

    #[test]
    fn state_is_cloneable() {
        let state = ExportState::Encoding;
        let cloned = state;
        assert_eq!(state, cloned);
    }

    #[test]
    fn state_is_debug() {
        let state = ExportState::Idle;
        let debug_str = format!("{:?}", state);
        assert_eq!(debug_str, "Idle");
    }

    // ------------------------------------------------------------------
    // Architecture compliance
    // ------------------------------------------------------------------

    fn production_code(source: &str) -> &str {
        match source.find("#[cfg(test)]") {
            Some(idx) => &source[..idx],
            None => source,
        }
    }

    #[test]
    fn no_unsafe_in_state_production() {
        let source = include_str!("state.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "state.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_state_production() {
        let source = include_str!("state.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "state.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_state_production() {
        let source = include_str!("state.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "state.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_state_production() {
        let source = include_str!("state.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "state.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_state_production() {
        let source = include_str!("state.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "state.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_state_production() {
        let source = include_str!("state.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "state.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_state_production() {
        let source = include_str!("state.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "state.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_state_production() {
        let source = include_str!("state.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "state.rs must not contain FIXME in production code"
        );
    }
}
