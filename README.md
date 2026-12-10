# Khmer-System-Fonts-Win11

Python tooling for inspecting, validating, and safely managing Khmer OpenType fonts for Windows 11.

> **Current status:** Phase 3 tasks **3.1–3.13** and Phase 4 hardening tools (**4.1** VM harness, **4.2** DirectWrite vs. HarfBuzz comparison generator, **4.3** interrupted-operation hardening) are implemented, and the repository is licensed under the **MIT License** ([`LICENSE`](LICENSE)). Gate G3 live Windows 11/10 VM verification and native Khmer review remain before public v1.0 release (see [`docs/release-readiness-report.md`](docs/release-readiness-report.md)).

## Architecture & Constraints

This implementation follows [`docs/architecture.md`](docs/architecture.md) and [`docs/technical-decisions.md`](docs/technical-decisions.md):

- **Read-only inspection:** `inspect` and `validate` never modify font files, the Windows Registry, or system font directories.
- **Minimal dependencies:** Runtime requires Python `>= 3.11` and `fonttools`. HarfBuzz shaping verification (`[shaping]` extra) requires `uharfbuzz`. Development tests require `pytest`.
- **Authoritative Unicode data:** [`data/khmer-codepoints.json`](data/khmer-codepoints.json) is generated from Python's built-in `unicodedata` module and partitioned into `required`, `recommended`, and `optional` severity groups.

## Installation (Development)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## CLI Usage

Inspect a `.ttf` or `.otf` font (metadata, Khmer Unicode coverage, and `GSUB`/`GPOS`/`GDEF` summary):

```powershell
khmerfonts inspect path\to\font.ttf
khmerfonts inspect path\to\font.ttf --json
```

Validate a font against structural, Khmer coverage, and OpenType layout gates:

```powershell
khmerfonts validate path\to\font.ttf
khmerfonts validate path\to\font.ttf --json
```

Validate a JSON build profile alongside inspection:

```powershell
khmerfonts --config config\profile.example.json inspect path\to\font.ttf
```

Build, shape-verify, and export fonts from a JSON profile (writes only to the configured output directory):

```powershell
khmerfonts build config\profile.example.json
khmerfonts build config\profile.example.json --subset --json
```

Query Windows font environment, Khmer font inventory, and compatibility status (read-only):

```powershell
khmerfonts status
khmerfonts status --family "Khmer System Noto" --json
```

Plan (dry-run by default) or execute 1-command installation directly from a `.ttf`/`.otf` (or from `build-report.json`), plus backup, restore, and removal:

```powershell
# 1-command build, verify, and install directly from a source font
khmerfonts install path\to\NotoSansKhmer-VariableFont_wdth,wght.ttf --yes

# Or install from an existing build-report.json
khmerfonts install out\build-report.json
khmerfonts install out\build-report.json --yes
khmerfonts install out\build-report.json --scope machine --yes   # elevated all-users (ADR-014)
khmerfonts backup --family "Khmer System Noto"
khmerfonts restore "%LOCALAPPDATA%\KhmerSystemFonts\backups\<timestamp>" --yes
khmerfonts remove "Khmer System Noto" --yes
khmerfonts remove "Khmer System Noto" --scope machine --yes      # elevated all-users (ADR-014)
```

### Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Invalid CLI arguments, configuration error, or font load failure |
| `2` | Font failed validation (structural, Khmer coverage, or OpenType layout) |
| `3` | Build or export failed |
| `4` | HarfBuzz shaping verification failed |
| `5` | Windows or PowerShell environment not supported |
| `6` | System operation failed (or rolled back) |
| `7` | System operation left state needing attention |

## Documentation

- [`docs/user-guide.md`](docs/user-guide.md) — installation, CLI commands, dry-run/confirmation, backup/restore, safety limits, and troubleshooting.
- [`docs/developer-guide.md`](docs/developer-guide.md) — architecture, processing pipeline, HarfBuzz shaping, PowerShell bridge, manifest/journal, and testing.
- [`docs/architecture.md`](docs/architecture.md) · [`docs/technical-decisions.md`](docs/technical-decisions.md) · [`docs/development-roadmap.md`](docs/development-roadmap.md)
- [`docs/font-layout-analysis.md`](docs/font-layout-analysis.md) · [`docs/khmer-character-review.md`](docs/khmer-character-review.md)
- [`docs/release-readiness-report.md`](docs/release-readiness-report.md) — Phase 3.13 test results, Gate G3 status, and release-readiness recommendation.
- [`docs/vm-verification-guide.md`](docs/vm-verification-guide.md) — Phase 4.1 / Gate G3 clean Windows VM verification checklist and harness ([`scripts/verify_gate_g3_vm.ps1`](scripts/verify_gate_g3_vm.ps1)).

## Licensing

- **Project license:** MIT License — see [`LICENSE`](LICENSE).
- Third-party dependency, UCD, and candidate font notices are recorded in [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).

## Running Tests

```powershell
# Python unit and integration tests (real-font tests auto-skip if Noto Sans Khmer is absent)
pytest -v

# Include opt-in real Windows PowerShell -WhatIf test
$env:KHMERFONTS_RUN_WINDOWS_WHATIF='1'; pytest -v

# PowerShell module tests (Windows PowerShell 5.1 + pre-installed Pester 3.4.0)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command 'Import-Module Pester; Invoke-Pester -Script tests\ps\KhmerFontSystem.Tests.ps1 -EnableExit'
```

Unit tests generate synthetic TTF, OTF (CFF), and variable fonts in memory/temporary directories using `fontTools.fontBuilder.FontBuilder` without touching any system fonts or registry entries.
