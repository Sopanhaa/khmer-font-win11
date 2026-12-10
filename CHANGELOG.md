# Changelog

All notable changes to **Khmer-System-Fonts-Win11** are documented in this file.

## [0.1.0-rc1] — Unreleased (Pre-Release Candidate)

### Added
- **Font Inspection & Validation (`khmerfonts inspect`, `khmerfonts validate`):**
  - TTF/OTF loading via `fontTools`, metadata extraction, Khmer Unicode block (`U+1780..U+17FF`) and Khmer Symbols (`U+19E0..U+19FF`) coverage checks from authoritative UCD data (`data/khmer-codepoints.json`), and OpenType `GSUB`/`GPOS`/`GDEF` layout validation.
- **Font Processing Pipeline (`khmerfonts/fontengine/process/`):**
  - Static instancing from variable fonts, RIBBI-compliant unique family/PostScript renaming, SIL OFL Reserved Font Name (RFN) guard, and safe optional script subsetting.
- **Khmer Shaping Verification (`khmerfonts/fontengine/shaping.py`):**
  - `uharfbuzz` integration comparing source and processed fonts across the provisional Khmer shaping corpus (`data/khmer-shaping-corpus.json`, `reviewedByNative: false`).
- **Atomic Build & Export (`khmerfonts build`):**
  - Atomic temporary-file export, source immutability enforcement, and deterministic `build-report.json` generation with SHA-256 checksums.
- **Windows Per-User Lifecycle (`status`, `install`, `remove`, `backup`, `restore`):**
  - Safe PowerShell 5.1+ bridge (`ps/KhmerFontSystem.psm1`, `ps/kfs.ps1`), read-only inventory & collision checks, dry-run/confirmation gates, atomic manifest & journal tracking, rollback on failure or `KeyboardInterrupt`, and byte-identical SHA-256 verified backup/restore.
- **Testing & Hardening:**
  - 225 `pytest` tests (unit, real `Noto Sans Khmer v2.004` integration, interrupted-operation crash/Ctrl+C recovery, elevated `--scope machine`, opt-in real Windows `-WhatIf`) and 17 Pester 3.4.0 PowerShell tests.
  - Phase 4.1 clean Windows VM Gate G3 harness (`scripts/verify_gate_g3_vm.ps1`, `docs/vm-verification-guide.md`).
  - Phase 4.2 DirectWrite/Uniscribe vs. HarfBuzz Markdown + JSON comparison generator (`scripts/generate_rendering_comparison.py`).
  - Phase 4.5 all-users (`--scope machine`) installation & removal with elevation guard, protected system-font deny list, and `%PROGRAMDATA%` state isolation (`docs/adr-014-all-users-install-plan.md`).
  - GitHub Actions CI workflow (`.github/workflows/ci.yml`) for Linux and Windows + Pester.
- **Documentation & Licensing:**
  - User guide, developer guide, release-readiness report, third-party notices, and **MIT License** (`LICENSE`).

### Known Pending Gates Before v1.0.0
- Gate G3 live clean Windows 11 & Windows 10 22H2 VM verification (`scripts/verify_gate_g3_vm.ps1`).
- Native Khmer reader review of `data/khmer-codepoints.json` and `data/khmer-shaping-corpus.json` (I9) and DirectWrite/Uniscribe visual sign-off (I5).
