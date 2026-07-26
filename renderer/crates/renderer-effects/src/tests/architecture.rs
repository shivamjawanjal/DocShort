//! Architecture compliance tests.
//!
//! Verifies that no forbidden patterns, unsafe code, or disallowed
//! dependencies exist in production source modules.
//!
//! These tests enforce the engineering standards established by
//! `renderer-motion` and `renderer-camera`.

use super::*;

// ═══════════════════════════════════════════════════════════════════════
// Forbidden pattern checks — applied to ALL modules
// ═══════════════════════════════════════════════════════════════════════

/// Verifies no `unsafe` in production code across all modules.
#[test]
fn arch_no_unsafe_in_any_module() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "{name} contains `unsafe` in production code"
        );
    }
}

/// Verifies no `.unwrap()` or `.expect()` in production code across all modules.
#[test]
fn arch_no_unwrap_or_expect_in_production() {
    for &(name, source) in ALL_MODULES {
        let lines: Vec<(usize, &str)> = source.lines().enumerate().collect();
        for (i, line) in &lines {
            let trimmed = line.trim();
            if trimmed.starts_with("#[cfg(test)]") {
                break;
            }
            // Allow comments and doc comments
            if trimmed.starts_with("//") || trimmed.starts_with("///") || trimmed.starts_with("//!")
            {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "{name} line {}: `.unwrap()` in production code: {}",
                i + 1,
                trimmed
            );
            assert!(
                !trimmed.contains(".expect("),
                "{name} line {}: `.expect()` in production code: {}",
                i + 1,
                trimmed
            );
        }
    }
}

/// Verifies no `println!`, `dbg!`, `eprintln!`, `eprint!` in production code.
#[test]
fn arch_no_println_dbglog_in_production() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "{name} contains println! in production code"
        );
        assert!(
            !prod.contains("dbg!"),
            "{name} contains dbg! in production code"
        );
        assert!(
            !prod.contains("eprintln!"),
            "{name} contains eprintln! in production code"
        );
        assert!(
            !prod.contains("eprint!"),
            "{name} contains eprint! in production code"
        );
    }
}

/// Verifies no `TODO`, `FIXME`, `HACK`, `todo!()`, `unimplemented!()` in production code.
#[test]
fn arch_no_todo_fixme_hack_in_production() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(
            !prod.contains("TODO"),
            "{name} contains TODO in production code"
        );
        assert!(
            !prod.contains("FIXME"),
            "{name} contains FIXME in production code"
        );
        assert!(
            !prod.contains("HACK"),
            "{name} contains HACK in production code"
        );
        assert!(
            !prod.contains("todo!"),
            "{name} contains todo!() panic macro"
        );
        assert!(
            !prod.contains("unimplemented!"),
            "{name} contains unimplemented!() panic macro"
        );
    }
}

/// Verifies no `panic!()` in production code paths.
/// Note: `panic!()` in test-only code is allowed.
#[test]
fn arch_no_panic_in_production() {
    for &(name, source) in ALL_MODULES {
        let lines: Vec<(usize, &str)> = source.lines().enumerate().collect();
        for (i, line) in &lines {
            let trimmed = line.trim();
            if trimmed.starts_with("#[cfg(test)]") {
                break;
            }
            // Allow comments and doc comments
            if trimmed.starts_with("//") || trimmed.starts_with("///") || trimmed.starts_with("//!")
            {
                continue;
            }
            assert!(
                !trimmed.contains("panic!("),
                "{name} line {}: `panic!()` in production code: {}",
                i + 1,
                trimmed
            );
        }
    }
}

/// Verifies no `thread_rng` or `rand::` in production code (non-deterministic).
#[test]
fn arch_no_thread_rng_or_random() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(
            !prod.contains("thread_rng"),
            "{name} uses thread_rng (non-deterministic)"
        );
        assert!(
            !prod.contains("rand::"),
            "{name} uses rand crate (non-deterministic)"
        );
    }
}

/// Verifies no `static mut` in production code.
#[test]
fn arch_no_mutable_statics_in_production() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(
            !prod.contains("static mut "),
            "{name} contains `static mut` in production code"
        );
    }
}

/// Verifies only allowed external dependencies are used.
/// The crate's Cargo.toml allows: renderer-core, serde, serde_json,
/// thiserror, tracing
#[test]
fn arch_only_allowed_external_dependencies() {
    let allowed_prefixes = &[
        "renderer_core",
        "serde",
        "serde_json",
        "thiserror",
        "tracing",
        // std library
        "std::",
        "core::",
        "alloc::",
        // crate-internal
        "crate::",
    ];

    for &(name, source) in ALL_MODULES {
        let lines: Vec<(usize, &str)> = source.lines().enumerate().collect();
        for (i, line) in &lines {
            let trimmed = line.trim();
            if trimmed.starts_with("#[cfg(test)]") {
                break;
            }
            // Check `use` statements for external dependencies
            if trimmed.starts_with("use ") || trimmed.starts_with("extern ") {
                let dep_name = trimmed
                    .trim_start_matches("use ")
                    .trim_start_matches("pub ")
                    .trim_start_matches("pub(crate) ")
                    .trim_start_matches("extern ")
                    .split("::")
                    .next()
                    .unwrap_or("")
                    .trim();

                // Skip blank, empty, or self-referencing
                if dep_name.is_empty() || dep_name == "self" || dep_name == "super" {
                    continue;
                }

                let is_allowed = allowed_prefixes
                    .iter()
                    .any(|prefix| dep_name == prefix.trim_end_matches("::"));

                if !is_allowed {
                    // Check if it's a local crate module (like `crate::`)
                    if !trimmed.contains("crate::") {
                        panic!(
                            "{name} line {}: disallowed dependency `{}`: {}",
                            i + 1,
                            dep_name,
                            trimmed
                        );
                    }
                }
            }
        }
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Statelessness verification
// ═══════════════════════════════════════════════════════════════════════

/// Verifies `EffectsEngine` is a zero-sized type (stateless).
#[test]
fn arch_effects_engine_is_stateless() {
    let engine = EffectsEngine;
    let _ = std::mem::size_of_val(&engine);
    assert_eq!(
        std::mem::size_of::<EffectsEngine>(),
        0,
        "EffectsEngine must be a zero-sized type (stateless)"
    );
}

/// Verifies `EffectValidator` is a zero-sized type (stateless).
#[test]
fn arch_effect_validator_is_stateless() {
    assert_eq!(
        std::mem::size_of::<EffectValidator>(),
        0,
        "EffectValidator must be a zero-sized type (stateless)"
    );
}

// ═══════════════════════════════════════════════════════════════════════
// Public API verification
// ═══════════════════════════════════════════════════════════════════════

/// Verifies all public types implement required traits.
#[test]
fn arch_public_types_have_required_derives() {
    use std::fmt::Debug;

    // All key types should implement Debug
    fn assert_debug<T: Debug>() {}
    assert_debug::<EffectError>();
    assert_debug::<EffectType>();
    assert_debug::<Effect>();
    assert_debug::<EffectParams>();
    assert_debug::<EffectsEngine>();
    assert_debug::<EffectsPipeline>();
    assert_debug::<EffectValidator>();
}

/// Verifies all re-exports from lib.rs compile and are usable.
#[test]
fn arch_all_re_exports_resolve() {
    // Re-exports from lib.rs
    let _ = crate::EffectsEngine::new();
    let _ = crate::EffectError::Internal {
        message: "test".into(),
    };
    let _ = crate::EffectType::Brightness;
    let _ = crate::EffectsPipeline::empty();
    let _ = crate::EffectValidator;

    // Module-level re-exports
    let _ = crate::context::EffectContext::new(100, 100);
    let _ = crate::effect::EffectType::all_names();
    let _ = crate::effect::BlurType::Gaussian;
    let _ = crate::validator::EffectValidator::validate_effect;
}

// ═══════════════════════════════════════════════════════════════════════
// Legacy tests (kept for backwards compatibility)
// ═══════════════════════════════════════════════════════════════════════

/// Checks a single source file for forbidden patterns in production code.
fn check_no_forbidden(source: &str, module: &str) {
    let prod = production_code(source);
    assert!(
        !prod.contains("TODO"),
        "{module} contains TODO in production code"
    );
    assert!(
        !prod.contains("FIXME"),
        "{module} contains FIXME in production code"
    );
    assert!(
        !prod.contains("HACK"),
        "{module} contains HACK in production code"
    );
    assert!(
        !prod.contains("todo!"),
        "{module} contains todo!() in production code"
    );
    assert!(
        !prod.contains("unimplemented!"),
        "{module} contains unimplemented!() in production code"
    );
    assert!(
        !prod.contains("println!"),
        "{module} contains println! in production code"
    );
}

/// Verifies no TODO, FIXME, HACK, todo!, unimplemented!, or println!
/// in production code across all modules.
#[test]
fn no_forbidden_patterns_in_production_code() {
    for &(name, source) in ALL_MODULES {
        check_no_forbidden(source, name);
    }
}

/// Verifies all public types have required derives.
#[test]
fn public_types_have_debug() {
    use std::fmt::Debug;

    // All key types should implement Debug
    fn assert_debug<T: Debug>() {}
    assert_debug::<crate::error::EffectError>();
    assert_debug::<crate::effect::EffectType>();
    assert_debug::<crate::effect::Effect>();
    assert_debug::<crate::effect::EffectParams>();
    assert_debug::<crate::effect::BlurType>();
    assert_debug::<crate::pipeline::EffectsPipeline>();
    assert_debug::<crate::validator::EffectValidator>();
    assert_debug::<crate::EffectsEngine>();
}

/// Verifies all re-exports resolve correctly.
#[test]
fn re_exports_resolve() {
    let _ = crate::EffectsEngine::new();
    let _ = crate::EffectError::Internal {
        message: "test".into(),
    };
    let _ = crate::EffectError::InvalidParameter {
        message: "test".into(),
        effect_name: "test".into(),
        param_name: "test".into(),
    };
    let _ = crate::EffectType::Brightness;
    let _ = crate::EffectType::all_names();
    let _ = crate::EffectsPipeline::empty();
    let _ = crate::EffectValidator;
    let _ = crate::context::EffectContext::new(100, 100);
}
