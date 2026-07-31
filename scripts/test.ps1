#!/usr/bin/env pwsh
# Run all tests for DocShort AI

$ErrorActionPreference = "Stop"

Write-Host "=== DocShort AI Tests ===" -ForegroundColor Cyan

# Step 1: Python tests
Write-Host "`n[1/2] Running Python tests..." -ForegroundColor Yellow
pytest src/tests/ -v --cov=src/docshort
if ($LASTEXITCODE -ne 0) { throw "Python tests failed" }

# Step 2: Rust tests
Write-Host "`n[2/2] Running Rust tests..." -ForegroundColor Yellow
cargo test --manifest-path renderer/Cargo.toml --release
if ($LASTEXITCODE -ne 0) { throw "Rust tests failed" }

# Note: C++ engine directories contain stub code only (see ADR-004).
# No C++ tests exist. FFmpeg operations use Rust subprocess crates.

Write-Host "`n=== All Tests Passed ===" -ForegroundColor Green
