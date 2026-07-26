//! # Renderer Core
//!
//! Core types, error hierarchy, configuration, project model,
//! progress reporting, IPC protocol, and deterministic serialization
//! for the DocShort AI rendering engine.
//!
//! This crate contains no rendering logic. It defines the shared
//! types and interfaces consumed by all renderer sub-crates.
//!
//! # Modules
//!
//! - [`math`] — Shared 2D affine matrix implementation ([`impl_affine_matrix!`])
//! - [`validation`] — Shared validation utilities (numeric, range, opacity, dimensions)

pub mod config;
pub mod deterministic;
pub mod error;
pub mod ipc;
pub mod math;
pub mod progress;
pub mod project;
pub mod validation;
