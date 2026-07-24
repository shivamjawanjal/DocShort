//! Deterministic JSON serialization.
//!
//! All JSON output from the renderer must be deterministic — same
//! input always produces the same output. This module provides
//! helpers to serialize values with sorted keys and compact formatting.

use serde::Serialize;

/// Serialize a value to deterministic JSON.
///
/// Keys are sorted alphabetically. Output uses compact separators
/// (no spaces after `,` or `:`). No trailing whitespace.
///
/// # Examples
///
/// ```rust
/// use renderer_core::deterministic::to_deterministic_json;
/// use indexmap::IndexMap;
///
/// let mut map = IndexMap::new();
/// map.insert("z", 1);
/// map.insert("a", 2);
/// let json = to_deterministic_json(&map).unwrap();
/// assert_eq!(json, r#"{"a":2,"z":1}"#);
/// ```
pub fn to_deterministic_json<T: Serialize>(value: &T) -> Result<String, serde_json::Error> {
    // Use serde_json to serialize, then sort keys in the Value
    let raw = serde_json::to_value(value)?;
    let sorted = sort_json_keys(raw);
    serde_json::to_string(&sorted)
}

/// Sort all JSON object keys alphabetically (recursively).
fn sort_json_keys(value: serde_json::Value) -> serde_json::Value {
    match value {
        serde_json::Value::Object(map) => {
            let mut sorted: Vec<(String, serde_json::Value)> = map.into_iter().collect();
            sorted.sort_by(|a, b| a.0.cmp(&b.0));
            let sorted_map: serde_json::Map<String, serde_json::Value> =
                sorted.into_iter().collect();
            serde_json::Value::Object(sorted_map)
        }
        serde_json::Value::Array(arr) => {
            serde_json::Value::Array(arr.into_iter().map(sort_json_keys).collect())
        }
        other => other,
    }
}

/// Serialize a value to deterministic, pretty-printed JSON.
pub fn to_deterministic_json_pretty<T: Serialize>(value: &T) -> Result<String, serde_json::Error> {
    let raw = serde_json::to_value(value)?;
    let sorted = sort_json_keys(raw);
    serde_json::to_string_pretty(&sorted)
}

#[cfg(test)]
mod tests {
    use super::*;
    use indexmap::IndexMap;
    use serde::{Deserialize, Serialize};

    #[derive(Serialize, Deserialize, Debug, PartialEq)]
    struct TestStruct {
        z_field: String,
        a_field: String,
        m_field: u32,
    }

    #[test]
    fn keys_sorted_alphabetically() {
        let s = TestStruct {
            z_field: "z".into(),
            a_field: "a".into(),
            m_field: 42,
        };
        let json = to_deterministic_json(&s).unwrap();
        let a_pos = json.find("a_field").unwrap();
        let m_pos = json.find("m_field").unwrap();
        let z_pos = json.find("z_field").unwrap();
        assert!(a_pos < m_pos);
        assert!(m_pos < z_pos);
    }

    #[test]
    fn compact_formatting() {
        let s = TestStruct {
            z_field: "z".into(),
            a_field: "a".into(),
            m_field: 42,
        };
        let json = to_deterministic_json(&s).unwrap();
        assert!(!json.contains(": "));
        assert!(!json.contains(", "));
        assert!(!json.contains("\n"));
    }

    #[test]
    fn nested_keys_sorted() {
        let mut inner = IndexMap::new();
        inner.insert("z", serde_json::json!(1));
        inner.insert("a", serde_json::json!(2));
        let mut outer = IndexMap::new();
        outer.insert("b_key", serde_json::json!(inner));
        outer.insert("a_key", serde_json::json!("val"));

        let json = to_deterministic_json(&outer).unwrap();
        // a_key before b_key at top level
        let a_pos = json.find("a_key").unwrap();
        let b_pos = json.find("b_key").unwrap();
        assert!(a_pos < b_pos);

        // a before z in nested object
        let nested_a = json.find(r#""a":2"#).unwrap();
        let nested_z = json.find(r#""z":1"#).unwrap();
        assert!(nested_a < nested_z);
    }

    #[test]
    fn array_order_preserved() {
        let mut map = IndexMap::new();
        map.insert("items", serde_json::json!([3, 1, 2]));
        map.insert("name", serde_json::json!("test"));

        let json = to_deterministic_json(&map).unwrap();
        assert!(json.contains("[3,1,2]"));
    }

    #[test]
    fn deterministic_output() {
        let s = TestStruct {
            z_field: "z".into(),
            a_field: "a".into(),
            m_field: 42,
        };
        let json1 = to_deterministic_json(&s).unwrap();
        let json2 = to_deterministic_json(&s).unwrap();
        assert_eq!(json1, json2);
    }

    #[test]
    fn pretty_formatting() {
        let s = TestStruct {
            z_field: "z".into(),
            a_field: "a".into(),
            m_field: 42,
        };
        let json = to_deterministic_json_pretty(&s).unwrap();
        assert!(json.contains('\n'));
        assert!(json.contains("  "));
    }

    #[test]
    fn null_values_handled() {
        let mut map = IndexMap::new();
        map.insert("a", serde_json::json!(null));
        map.insert("b", serde_json::json!(1));
        let json = to_deterministic_json(&map).unwrap();
        assert!(json.contains("null"));
    }

    #[test]
    fn empty_object() {
        let map: IndexMap<String, serde_json::Value> = IndexMap::new();
        let json = to_deterministic_json(&map).unwrap();
        assert_eq!(json, "{}");
    }

    #[test]
    fn string_values_not_sorted() {
        let mut map = IndexMap::new();
        map.insert("key", serde_json::json!("zzz aaa mmm"));
        let json = to_deterministic_json(&map).unwrap();
        assert!(json.contains("zzz aaa mmm"));
    }

    #[test]
    fn bool_and_number_values() {
        let mut map = IndexMap::new();
        map.insert("flag", serde_json::json!(true));
        map.insert("count", serde_json::json!(42));
        map.insert("ratio", serde_json::json!(1.618));
        let json = to_deterministic_json(&map).unwrap();
        assert!(json.contains("true"));
        assert!(json.contains("42"));
        assert!(json.contains("1.618"));
    }

    #[test]
    fn deep_nesting() {
        let mut level3 = IndexMap::new();
        level3.insert("z", serde_json::json!(1));
        level3.insert("a", serde_json::json!(2));

        let mut level2 = IndexMap::new();
        level2.insert("inner", serde_json::json!(level3));

        let mut level1 = IndexMap::new();
        level1.insert("outer", serde_json::json!(level2));

        let json = to_deterministic_json(&level1).unwrap();
        // Keys sorted at every level
        assert!(json.find("\"a\":2").unwrap() < json.find("\"z\":1").unwrap());
    }

    #[test]
    fn no_unsafe_in_deterministic_module() {
        let source = include_str!("deterministic.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "deterministic.rs must not contain unsafe in production code"
        );
    }
}
