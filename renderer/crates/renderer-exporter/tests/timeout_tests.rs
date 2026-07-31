//! Timeout protection tests for the Exporter.
//!
//! Verifies that:
//! - Timeout is enforced on write_frame, write_audio, finalize
//! - Timeout returns RenderError::Timeout
//! - Sticky timeout: once exceeded, all subsequent calls fail
//! - Configurable timeout_seconds field
//! - Resources are cleaned up on timeout
//!
//! These tests use a very short timeout (1 second) to trigger
//! timeout conditions. Timeout is enforced by the wall clock
//! duration since Exporter creation.

mod common;

use std::time::Duration;

use renderer_core::error::RenderError;
use renderer_exporter::config::ExportConfig;
use renderer_exporter::exporter::Exporter;
use renderer_exporter::state::ExportState;

use common::*;

fn timeout_config(output: &std::path::Path, seconds: u64) -> ExportConfig {
    let mut config = test_export_config(output);
    config.timeout_seconds = seconds;
    config
}

// ---------------------------------------------------------------------------
// Timeout field defaults
// ---------------------------------------------------------------------------

#[test]
fn default_timeout_is_300_seconds() {
    let config = test_export_config(std::path::Path::new("out.mp4"));
    assert_eq!(config.timeout_seconds, 300);
}

// ---------------------------------------------------------------------------
// Timeout enforcement in write_frame
// ---------------------------------------------------------------------------

#[test]
fn write_frame_returns_timeout_after_deadline() {
    if !ffmpeg_available() {
        eprintln!("SKIP: ffmpeg not available");
        return;
    }

    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("out.mp4");
    let config = timeout_config(&output, 1);

    let mut exporter = Exporter::new(config).unwrap();
    assert_eq!(exporter.state(), ExportState::Idle);

    // Sleep past the timeout
    std::thread::sleep(Duration::from_secs(2));

    // write_frame should now fail with Timeout
    let frame = generate_rgba_frame(320, 240, [0; 4]);
    let result = exporter.write_frame(&frame);
    assert!(result.is_err(), "Expected timeout error after deadline");
    match result {
        Err(RenderError::Timeout { stage, .. }) => {
            assert!(
                stage.contains("write_frame"),
                "Expected stage 'write_frame', got '{stage}'"
            );
        }
        other => panic!("Expected Timeout error, got: {other:?}"),
    }
}

#[test]
fn timeout_is_sticky() {
    if !ffmpeg_available() {
        eprintln!("SKIP: ffmpeg not available");
        return;
    }

    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("out.mp4");
    let config = timeout_config(&output, 1);

    let mut exporter = Exporter::new(config).unwrap();

    // Sleep past the timeout
    std::thread::sleep(Duration::from_secs(2));

    // First call should fail with timeout
    let frame = generate_rgba_frame(320, 240, [0; 4]);
    let result1 = exporter.write_frame(&frame);
    assert!(result1.is_err(), "First call should timeout");

    // Second call should ALSO fail (sticky)
    let result2 = exporter.write_frame(&frame);
    assert!(
        result2.is_err(),
        "Second call should also fail (sticky timeout)"
    );
    match result2 {
        Err(RenderError::Timeout { .. }) => {} // expected
        other => panic!("Expected Timeout error, got: {other:?}"),
    }
}

// ---------------------------------------------------------------------------
// Timeout enforcement in write_audio
// ---------------------------------------------------------------------------

#[test]
fn write_audio_returns_timeout_after_deadline() {
    if !ffmpeg_available() {
        eprintln!("SKIP: ffmpeg not available");
        return;
    }

    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("out.mp4");
    let config = timeout_config(&output, 1);

    let mut exporter = Exporter::new(config).unwrap();

    // Sleep past the timeout
    std::thread::sleep(Duration::from_secs(2));

    let pcm = generate_test_pcm(0.1, 44100, 2, 440.0);
    let result = exporter.write_audio(&pcm);
    assert!(result.is_err(), "Expected timeout error after deadline");
    match result {
        Err(RenderError::Timeout { stage, .. }) => {
            assert!(
                stage.contains("write_audio"),
                "Expected stage 'write_audio', got '{stage}'"
            );
        }
        other => panic!("Expected Timeout error, got: {other:?}"),
    }
}

// ---------------------------------------------------------------------------
// Timeout enforcement in finalize
// ---------------------------------------------------------------------------

#[test]
fn finalize_returns_timeout_after_deadline() {
    if !ffmpeg_available() {
        eprintln!("SKIP: ffmpeg not available");
        return;
    }

    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("out.mp4");
    let config = timeout_config(&output, 1);

    let exporter = Exporter::new(config).unwrap();

    // Sleep past the timeout
    std::thread::sleep(Duration::from_secs(2));

    let result = exporter.finalize();
    assert!(result.is_err(), "Expected timeout error after deadline");
    match result {
        Err(RenderError::Timeout { stage, .. }) => {
            assert!(
                stage.contains("finalize"),
                "Expected stage 'finalize', got '{stage}'"
            );
        }
        other => panic!("Expected Timeout error, got: {other:?}"),
    }
}

// ---------------------------------------------------------------------------
// Timeout cleanup verification
// ---------------------------------------------------------------------------

#[test]
fn timeout_cleans_up_temp_files() {
    if !ffmpeg_available() {
        eprintln!("SKIP: ffmpeg not available");
        return;
    }

    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("out.mp4");
    let config = timeout_config(&output, 1);

    let before: Vec<_> = std::fs::read_dir(dir.path())
        .unwrap()
        .filter_map(|e| e.ok())
        .collect();

    {
        let mut exporter = Exporter::new(config).unwrap();
        std::thread::sleep(Duration::from_secs(2));
        let _ = exporter.write_frame(&generate_rgba_frame(320, 240, [0; 4]));
        // Exporter dropped here — Drop should clean up
    }

    let after: Vec<_> = std::fs::read_dir(dir.path())
        .unwrap()
        .filter_map(|e| e.ok())
        .collect();

    assert_eq!(
        before.len(),
        after.len(),
        "Timeout did not clean up temp files"
    );
}

// ---------------------------------------------------------------------------
// Timeout does not affect normal operations
// ---------------------------------------------------------------------------

#[test]
fn normal_operations_succeed_before_timeout() {
    if !ffmpeg_available() {
        eprintln!("SKIP: ffmpeg not available");
        return;
    }

    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("out.mp4");
    let config = timeout_config(&output, 30); // 30 second timeout

    let mut exporter = Exporter::new(config).unwrap();

    // Operations within the timeout should succeed
    let frame = generate_rgba_frame(320, 240, [0; 4]);
    let write_result = exporter.write_frame(&frame);
    // write_frame may still fail if FFmpeg pipe is broken on this platform,
    // but it should NOT be a timeout error
    if let Err(RenderError::Timeout { .. }) = &write_result {
        panic!("Unexpected timeout on fast operation");
    }

    let pcm = generate_test_pcm(0.05, 44100, 2, 440.0);
    let audio_result = exporter.write_audio(&pcm);
    if let Err(RenderError::Timeout { .. }) = &audio_result {
        panic!("Unexpected timeout on fast operation");
    }
}

// ---------------------------------------------------------------------------
// RenderError::Timeout variant behavior
// ---------------------------------------------------------------------------

#[test]
fn timeout_error_has_correct_properties() {
    let err = RenderError::Timeout {
        message: "Export timed out after 1s during write_frame".into(),
        stage: "export_write_frame".into(),
    };

    assert_eq!(err.variant_name(), "timeout");
    assert_eq!(err.stage(), "export_write_frame");
    assert_eq!(err.path(), None);
    assert_eq!(err.exit_code(), None);
    assert!(err.to_string().contains("Timeout error"));
}
