#!/usr/bin/env pwsh
# Run all tests for DocShort AI

$ErrorActionPreference = "Stop"

Write-Host "=== DocShort AI Tests ===" -ForegroundColor Cyan

# Step 1: Python tests
Write-Host "`n[1/3] Running Python tests..." -ForegroundColor Yellow
pytest src/tests/ -v --cov=src/docshort
if ($LASTEXITCODE -ne 0) { throw "Python tests failed" }

# Step 2: Rust tests
Write-Host "`n[2/3] Running Rust tests..." -ForegroundColor Yellow
cargo test --manifest-path renderer/Cargo.toml --release
if ($LASTEXITCODE -ne 0) { throw "Rust tests failed" }

# Step 3: C++ tests
Write-Host "`n[3/3] Running C++ tests..." -ForegroundColor Yellow
ctest --test-dir build --output-on-failure
if ($LASTEXITCODE -ne 0) { throw "C++ tests failed" }

Write-Host "`n=== All Tests Passed ===" -ForegroundColor Green
