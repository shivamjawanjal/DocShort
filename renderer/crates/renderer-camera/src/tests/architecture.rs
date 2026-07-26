//! Architecture compliance tests.
//!
//! These tests verify that the crate adheres to architectural rules:
//! - No `unsafe` in production code
//! - No `unwrap()` / `expect()` in production code
//! - No `println!` / `dbg!` in production code
//! - No `TODO` / `FIXME` / `HACK` in production code
//! - No duplicated math logic

use std::fs;

/// Returns the production source for a given file name.
/// Skips doc comment lines (/// or //!) since those are not executable code.
fn production_source(file_name: &str) -> String {
    let path = format!("src/{file_name}");
    let full_source =
        fs::read_to_string(&path).unwrap_or_else(|e| panic!("failed to read {path}: {e}"));
    let lines: Vec<&str> = full_source.lines().collect();
    let mut result = Vec::new();
    for line in &lines {
        if line.trim().starts_with("#[cfg(test)]") {
            break;
        }
        // Skip doc comment lines — they are not production code
        let trimmed = line.trim();
        if trimmed.starts_with("///") || trimmed.starts_with("//!") {
            continue;
        }
        result.push(*line);
    }
    result.join("\n")
}

/// Checks a source file for forbidden patterns in production code.
fn assert_no_forbidden_patterns(file_name: &str) {
    let prod = production_source(file_name);

    assert!(
        !prod.contains("unsafe "),
        "{file_name}: must not contain unsafe in production code"
    );
    assert!(
        !prod.contains(".unwrap()"),
        "{file_name}: must not contain unwrap() in production code"
    );
    assert!(
        !prod.contains(".expect("),
        "{file_name}: must not contain expect() in production code"
    );
    assert!(
        !prod.contains("println!"),
        "{file_name}: must not contain println! in production code"
    );
    assert!(
        !prod.contains("dbg!"),
        "{file_name}: must not contain dbg! in production code"
    );
    assert!(
        !prod.contains("TODO"),
        "{file_name}: must not contain TODO in production code"
    );
    assert!(
        !prod.contains("FIXME"),
        "{file_name}: must not contain FIXME in production code"
    );
    assert!(
        !prod.contains("HACK"),
        "{file_name}: must not contain HACK in production code"
    );
}

#[test]
fn errors_rs_compliant() {
    assert_no_forbidden_patterns("errors.rs");
}

#[test]
fn models_rs_compliant() {
    assert_no_forbidden_patterns("models.rs");
}

#[test]
fn interpolation_rs_compliant() {
    assert_no_forbidden_patterns("interpolation.rs");
}

#[test]
fn transforms_rs_compliant() {
    assert_no_forbidden_patterns("transforms.rs");
}

#[test]
fn presets_rs_compliant() {
    assert_no_forbidden_patterns("presets.rs");
}

#[test]
fn validator_rs_compliant() {
    assert_no_forbidden_patterns("validator.rs");
}

#[test]
fn engine_rs_compliant() {
    assert_no_forbidden_patterns("engine.rs");
}

#[test]
fn lib_rs_compliant() {
    assert_no_forbidden_patterns("lib.rs");
}

#[test]
fn no_duplicated_lerp_math() {
    // lerp should only be defined in interpolation.rs
    let interp_source = production_source("interpolation.rs");
    let interp_count = interp_source.matches("fn lerp").count();

    let transforms_source = production_source("transforms.rs");
    let transforms_count = transforms_source.matches("fn lerp").count();

    assert!(
        interp_count >= 1,
        "lerp should be defined in interpolation.rs"
    );
    assert_eq!(
        transforms_count, 0,
        "lerp must NOT be duplicated in transforms.rs"
    );
}

#[test]
fn no_duplicated_interpolation_math() {
    // lerp is the core interpolation helper — it must only be in interpolation.rs
    let interp_source = production_source("interpolation.rs");
    let interp_count = interp_source.matches("fn lerp").count();
    assert!(interp_count >= 1, "lerp must exist in interpolation.rs");

    // Verify no other module defines its own lerp
    for file_name in &["transforms.rs", "engine.rs", "presets.rs", "validator.rs"] {
        let source = production_source(file_name);
        let count = source.matches("fn lerp").count();
        assert_eq!(count, 0, "lerp must NOT be duplicated in {file_name}");
    }
}

#[test]
fn all_source_files_present() {
    let expected_files = [
        "errors.rs",
        "models.rs",
        "interpolation.rs",
        "transforms.rs",
        "presets.rs",
        "validator.rs",
        "engine.rs",
        "lib.rs",
    ];
    for file_name in &expected_files {
        let path = format!("src/{file_name}");
        assert!(
            std::path::Path::new(&path).exists(),
            "source file {path} must exist"
        );
    }
}
