# DocShort — Benchmarking Guide

This document describes the benchmark workflow, baseline strategy, regression policy, profiling recommendations, and release checklist for the DocShort Rust crates.

---

## Overview

DocShort uses [Criterion.rs](https://bheisler.github.io/criterion.rs/book/) for micro-benchmarking. Criterion provides:
- Statistical rigor (confidence intervals, outlier detection)
- Automatic baseline comparison
- HTML reports with interactive graphs
- Regression detection

**Current benchmarked crate:** `renderer-motion` (22 benchmarks, 7 groups)

---

## Running Benchmarks

### All Benchmarks

```bash
cargo bench -p renderer-motion
```

### Single Benchmark Group

```bash
# Evaluate single/multi-property
cargo bench -p renderer-motion -- motion_engine_evaluate

# Batch evaluation
cargo bench -p renderer-motion -- motion_engine_evaluate_many

# Interpolation
cargo bench -p renderer-motion -- interpolator

# Easing functions
cargo bench -p renderer-motion -- easing

# Composition
cargo bench -p renderer-motion -- composition

# Matrix operations
cargo bench -p renderer-motion -- matrix_operations

# Full pipeline
cargo bench -p renderer-motion -- compute_frame_transform
```

### Filtering by Name

```bash
# Filter by partial name match
cargo bench -p renderer-motion -- "ken_burns"
cargo bench -p renderer-motion -- "opacity"
cargo bench -p renderer-motion -- "compose_chain"
```

---

## Benchmark Baseline Strategy

### First Run (Baseline Establishment)

```bash
# Clean previous results
rm -rf target/criterion

# Establish baseline
cargo bench -p renderer-motion
```

Results are saved to `target/criterion/` with the following structure:
```
target/criterion/
├── motion_engine_evaluate/
│   ├── base/          # Baseline (first run)
│   │   └── benchmark.json
│   ├── new/           # Latest comparison
│   └── report/
│       └── index.html
├── easing/
│   ├── base/
│   └── ...
└── report/
    └── index.html     # Summary report
```

### Subsequent Runs (Comparison)

```bash
# Compare against previous run
cargo bench -p renderer-motion

# Compare against a specific baseline
cargo bench -p renderer-motion -- --baseline some-baseline
```

### Viewing Reports

```bash
# Open the summary report
start target/criterion/report/index.html

# Open a specific benchmark report
start target/criterion/motion_engine_evaluate/report/index.html
```

---

## Interpreting Results

### Example Output

```
motion_engine_evaluate/opacity_single
                        time:   [226.12 ns 226.45 ns 226.81 ns]
                        change: [+0.12% +0.34% +0.58%] (p = 0.02 < 0.05)
                        Change within noise threshold.
```

### Key Metrics

| Metric | Meaning |
|--------|---------|
| `time` | Median execution time with 95% confidence interval |
| `change` | Percentage change from baseline (min/median/max) |
| `p` | p-value for statistical significance (lower = more significant) |

### Interpretation Guide

| Change | p-value | Meaning |
|--------|---------|---------|
| > 5% | < 0.05 | **Real regression** — investigate immediately |
| 1-5% | < 0.05 | **Possible regression** — run again to confirm |
| < 1% | < 0.05 | **Noise** — likely not meaningful |
| Any | > 0.05 | **Within noise** — no action needed |

### Current Baseline (v0.38.0)

| Benchmark | Time |
|-----------|------|
| `motion_engine_evaluate/opacity_single` | ~226 ns |
| `easing/linear` | ~240 ps |
| `matrix_operations/multiply` | ~500 ps |
| `compute_frame_transform/ken_burns_slow_in` | ~138 ns |

---

## Regression Policy

### Acceptable Regression Threshold

- **< 1%** — Ignored (noise)
- **1–5%** — Warning: run 3 times to confirm, document in PR if real
- **> 5%** — **Hard fail**: must be fixed before merge

### Regression Response Workflow

1. **Identify regression**: `cargo bench -p renderer-motion` shows >5% increase
2. **Bisect**: Run benchmarks on the specific change
3. **Profile**: Use profiling tools (see below) to identify hot path
4. **Fix**: Optimize the regressed code
5. **Verify**: Re-run benchmarks to confirm regression is resolved
6. **Document**: Add entry to CHANGELOG if regression was significant

---

## Profiling Recommendations

### Criterion Built-in Profiling

```bash
# Generate a flamegraph (requires cargo-flamegraph)
cargo bench -p renderer-motion -- --profile-time 10s
```

### cargo-flamegraph

```bash
# Install
cargo install cargo-flamegraph

# Profile a specific benchmark
cargo flamegraph -p renderer-motion --bench motion_benchmarks -- --bench --noplot "motion_engine_evaluate"
```

### perf (Linux)

```bash
# Record performance data
perf record -g --call-graph dwarf -- cargo bench -p renderer-motion -- --noplot

# Analyze
perf report
```

### Instruments (macOS)

```bash
# Use Instruments.app with the Time Profiler template
# Or use cargo-instruments
cargo install cargo-instruments
cargo instruments -p renderer-motion --bench motion_benchmarks
```

---

## Release Checklist

Before each release, ensure:

- [ ] All benchmarks pass (no >5% regression from established baseline)
- [ ] Benchmark baseline is committed to `target/criterion/` (CI will re-run)
- [ ] CHANGELOG updated with benchmark results if significant changes
- [ ] README benchmark section reflects current benchmark groups
- [ ] HTML reports generated and reviewed (at least for key benchmarks)

---

## Adding New Benchmarks

### File Location

```
crates/<crate>/benches/<benchmark_file>.rs
```

### Example

```rust
use criterion::{criterion_group, criterion_main, Criterion};

fn my_benchmark(c: &mut Criterion) {
    c.bench_function("my_function", |b| {
        b.iter(|| {
            // Code to benchmark
        });
    });
}

criterion_group!(benches, my_benchmark);
criterion_main!(benches);
```

### Cargo.toml Configuration

```toml
[[bench]]
name = "my_benchmarks"
harness = false

[dev-dependencies]
criterion = { version = "0.5", features = ["html_reports"] }
```

### Running New Benchmarks

```bash
cargo bench -p <crate> --bench <benchmark_file>
```

---

## Best Practices

1. **Isolate hot paths** — Benchmark the specific function, not the entire pipeline
2. **Use realistic data** — Use production-like inputs for benchmarks
3. **Warm up** — Criterion handles this automatically, but verify with `--warm-up-time`
4. **Repeat** — Criterion defaults to 100 iterations; use `--sample-size` for more
5. **Avoid I/O** — File/network I/O makes benchmarks unreliable
6. **Document changes** — When benchmark results change significantly, document why
7. **Compare apples to apples** — Same hardware, same OS, same Rust version

---

## CI Integration

For CI integration, consider:

```yaml
# GitHub Actions example
- name: Run benchmarks
  run: cargo bench -p renderer-motion 2>&1 | tee benchmark-results.txt

- name: Check for regressions
  run: |
    # Parse results and check for >5% regressions
    if grep -q "change.*\+[5-9][0-9]\." benchmark-results.txt; then
      echo "Benchmark regression detected!"
      exit 1
    fi
```

**Note:** CI benchmark results may vary due to shared infrastructure. Use percentage thresholds rather than absolute times.
