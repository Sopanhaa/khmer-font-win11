# Khmer-System-Fonts-Win11

A safe, open-source toolkit for inspecting, validating, building, and installing **Khmer OpenType fonts** on Windows 11.

- **1-command install** from any `.ttf` or `.otf` font (auto-instances Regular/Bold from variable fonts, checks licenses, verifies Khmer shaping with HarfBuzz, and installs safely).
- **Safe by default:** dry-run preview before making changes, per-user installation (no admin required), SHA-256 verification, and automatic rollback on failure.
- **Non-destructive:** never replaces or modifies Windows system fonts (`C:\Windows\Fonts` / Microsoft UI fonts).

---

## Quick Start

### 1. Requirements
- **Windows 11** (or Windows 10 1809+) with built-in Windows PowerShell 5.1+
- **Python 3.11+**

### 2. Install the Tool
```powershell
git clone https://github.com/Sopanhaa/Khmer-System-Fonts-Win11.git
cd Khmer-System-Fonts-Win11
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[shaping]"
```

### 3. Install a Khmer Font in 1 Command
Download a Khmer font (for example, [Noto Sans Khmer](https://fonts.google.com/noto/specimen/Noto+Sans+Khmer) under SIL OFL 1.1) and run:

```powershell
# Preview what will be built and installed (dry-run, makes no changes)
khmerfonts install "path\to\NotoSansKhmer-VariableFont_wdth,wght.ttf"

# Build, verify Khmer shaping, and install for your Windows user account
khmerfonts install "path\to\NotoSansKhmer-VariableFont_wdth,wght.ttf" --yes
```

Restart open apps (Notepad, Word, Edge, etc.) and select **`Khmer System Noto Sans Khmer`** (or your custom `--family` name) from the font picker.

---

## Common Commands

| Task | Command |
| --- | --- |
| **1-command install** (per-user) | `khmerfonts install path\to\font.ttf --yes` |
| **Custom family name** | `khmerfonts install path\to\font.ttf --family "My Khmer Font" --yes` |
| **All-users install** *(Admin prompt)* | `khmerfonts install path\to\font.ttf --scope machine --yes` |
| **Check installed fonts & collisions** | `khmerfonts status` |
| **Inspect font metadata & Khmer tables** | `khmerfonts inspect path\to\font.ttf` |
| **Validate Khmer coverage & OpenType** | `khmerfonts validate path\to\font.ttf` |
| **Build from a JSON profile** | `khmerfonts build config\profile.example.json` |
| **Install from a build report** | `khmerfonts install out\build-report.json --yes` |
| **Back up installed managed fonts** | `khmerfonts backup` |
| **Restore from a backup** | `khmerfonts restore "%LOCALAPPDATA%\KhmerSystemFonts\backups\<id>" --yes` |
| **Remove a managed font** | `khmerfonts remove "Khmer System Noto Sans Khmer" --yes` |

> Add `--json` to any command for structured JSON output.

---

## Safety Guarantees

- **Dry-run by default:** `install`, `remove`, and `restore` only preview changes unless you pass `--yes`.
- **System fonts protected:** Built-in Windows fonts (`Leelawadee UI`, `Khmer UI`, `Segoe UI`, etc.) are never overwritten, shadowed, or removed.
- **License & RFN guard:** Preserves original font copyright/license metadata and blocks prohibited renaming of Reserved Font Names.
- **HarfBuzz shaping verification:** Confirms Khmer OpenType shaping (`pref`, `blwf`, `abvf`, `pstf`, marks, split vowels) before exporting or installing.
- **Manifest, journal & rollback:** Tracks every installed font with SHA-256 checksums, rolls back failed or Ctrl+C-interrupted installs, and refuses to remove files modified outside the tool.

---

## Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Invalid CLI arguments, configuration error, or font load failure |
| `2` | Font failed validation (structural, Khmer coverage, or OpenType layout) |
| `3` | Build or export failed (including RFN / name collision) |
| `4` | HarfBuzz shaping verification failed |
| `5` | Windows or PowerShell environment not supported |
| `6` | System operation failed, rolled back, or missing elevation (`ELEVATION_REQUIRED`) |
| `7` | Interrupted operation needs attention (`journal.json`) |

---

## Documentation

- **Users:** [`docs/user-guide.md`](docs/user-guide.md) — full step-by-step usage, backup/restore, and troubleshooting.
- **Developers:** [`docs/developer-guide.md`](docs/developer-guide.md) — architecture, processing pipeline, PowerShell bridge, and contributing.
- **Design & Research:** [`docs/architecture.md`](docs/architecture.md) · [`docs/technical-decisions.md`](docs/technical-decisions.md) · [`docs/adr-014-all-users-install-plan.md`](docs/adr-014-all-users-install-plan.md) · [`docs/font-layout-analysis.md`](docs/font-layout-analysis.md) · [`docs/khmer-character-review.md`](docs/khmer-character-review.md)
- **Verification & Releases:** [`docs/vm-verification-guide.md`](docs/vm-verification-guide.md) · [`docs/release-readiness-report.md`](docs/release-readiness-report.md) · [`CHANGELOG.md`](CHANGELOG.md)

---

## Running Tests (Developers)

```powershell
pip install -e ".[dev,shaping]"

# Python unit & integration tests (real-font tests auto-skip if Noto Sans Khmer is absent)
pytest -v

# Include opt-in real Windows PowerShell -WhatIf test
$env:KHMERFONTS_RUN_WINDOWS_WHATIF='1'; pytest -v

# PowerShell module tests (Windows PowerShell 5.1 + built-in Pester 3.4.0)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command 'Import-Module Pester; Invoke-Pester -Script tests\ps\KhmerFontSystem.Tests.ps1 -EnableExit'
```

---

## License

- **Codebase:** Licensed under the **MIT License** — see [`LICENSE`](LICENSE).
- **Third-party notices:** See [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md). External source fonts processed by this tool remain under their own licenses (e.g., SIL OFL 1.1 for Noto Sans Khmer).
