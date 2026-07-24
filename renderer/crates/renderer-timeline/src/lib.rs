//! Timeline analysis and frame schedule construction.
//!
//! `renderer-timeline` converts an AITL [`Project`] and
//! [`RuntimeConfig`] into a deterministic [`FrameSchedule`]
//! containing one [`FrameEntry`] per output frame, scene
//! boundaries, and per-track segment summaries.
//!
//! # Architecture
//!
//! The module hierarchy is:
//!
//! - [`interpolation`] — Easing curves (linear, ease-in, etc.)
//! - [`segment`] — Internal frame-accurate segment representation
//! - [`schedule`] — Frame schedule data structures
//! - [`frame_schedule`] — Iterator cursors over the schedule
//! - [`builder`] — Timeline construction and validation
//!
//! # Usage
//!
//! ```ignore
//! use renderer_timeline::builder::TimelineBuilder;
//!
//! let schedule = TimelineBuilder::build(&project, &config)?;
//! for entry in &schedule.entries {
//!     // render each frame...
//! }
//! ```

pub mod builder;
pub mod frame_schedule;
pub mod interpolation;
pub mod schedule;
pub mod segment;
