#!/usr/bin/env pwsh
# Build all components of DocShort AI

$ErrorActionPreference = "Stop"

Write-Host "=== DocShort AI Build ===" -ForegroundColor Cyan

# Step 1: Python
Write-Host "`n[1/3] Building Python package..." -ForegroundColor Yellow
pip install -e ".[dev]"
if ($LASTEXITCODE -ne 0) { throw "Python build failed" }

# Step 2: Rust renderer
Write-Host "`n[2/3] Building Rust renderer..." -ForegroundColor Yellow
Push-Location renderer
cargo build --release
if ($LASTEXITCODE -ne 0) { throw "Rust build failed" }
Pop-Location

# Step 3: C++ engines
Write-Host "`n[3/3] Building C++ engines..." -ForegroundColor Yellow
cmake -B build -S .
cmake --build build --config Release
if ($LASTEXITCODE -ne 0) { throw "C++ build failed" }

Write-Host "`n=== Build Complete ===" -ForegroundColor Green
