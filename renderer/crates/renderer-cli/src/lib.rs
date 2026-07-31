//! # renderer-cli library
//!
//! Shared pipeline modules for the DocShort renderer CLI.
//!
//! The binary entry point (`main.rs`) is a thin caller of the modules
//! exposed here, so integration tests can exercise the real glue code
//! instead of re-implementing it.

pub mod audio_pipeline;
