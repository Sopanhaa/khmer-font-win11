# User Guide — Khmer-System-Fonts-Win11

This guide explains how to inspect, validate, build, install per-user, back up, restore, and remove custom Khmer fonts on Windows 11 using `khmerfonts`.

---

## 1. What This Tool Does — and Does Not Do

- **Does:** Builds validated static Khmer font families from openly licensed source fonts (primarily **Noto Sans Khmer v2.004**, SIL OFL 1.1) and installs them **per-user** under a new, unique family name.
- **Does NOT:** Replace Windows system fonts (`%WINDIR%\Fonts`), modify `HKLM` registry keys, change the default Windows UI Khmer font (`Leelawadee UI`), copy Microsoft outlines/names, or scale/merge glyphs. Applications must select your newly installed custom family name.

---

## 2. Requirements & Installation

- **Operating System:** Windows 11, or Windows 10 version 1809 (build `17763`) or later for per-user font installation.
- **Python:** Python `3.11` or later.
- **PowerShell:** Built-in Windows PowerShell `5.1` or later (no external PowerShell modules required).

Install from a source checkout:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[shaping]"
```

> **Note:** `uharfbuzz` (`[shaping]` extra) is required for `khmerfonts build`. Read-only `inspect` and `validate` work with `fonttools` alone.

Verify the installation:

```powershell
khmerfonts --version
khmerfonts --help
```

---

## 3. Inspecting & Validating Fonts (Read-Only)

Neither `inspect` nor `validate` modifies any font file, registry key, or system folder.

### Inspect metadata, coverage, and layout

```powershell
khmerfonts inspect path\to\font.ttf
khmerfonts inspect path\to\font.ttf --json
```

For `.ttc` / `.otc` collections, pass `--font-number <index>`:

```powershell
khmerfonts inspect path\to\collection.ttc --font-number 0
```

### Validate against Khmer gates

```powershell
khmerfonts validate path\to\font.ttf
khmerfonts validate path\to\font.ttf --json
```

`validate` exits with `0` if all structural, required Khmer Unicode coverage, and OpenType (`GSUB` `khmr`/`DFLT` with `pref`, `blwf`, `abvf`, `pstf`, valid glyph references) gates pass, or `2` if validation fails.

---

## 4. Building & Exporting Custom Fonts

1. Copy [`config/profile.example.json`](../config/profile.example.json) to your own profile JSON file and set:
   - `source`: path to your source `.ttf`/`.otf` font (e.g. `NotoSansKhmer-VariableFont_wdth,wght.ttf`)
   - `outputDirectory`: folder where built fonts and `build-report.json` will be written
   - `familyName`: a unique family name (must not match any Windows family name or any Reserved Font Name of the source)
   - `instances`: list of static instances and axis coordinates for variable fonts (e.g. `Regular` at `wght: 400`, `Bold` at `wght: 700`)

2. Run `build`:

```powershell
khmerfonts build my-profile.json
```

Optional flags:

- `--output-dir <DIR>` — override `outputDirectory` from the profile.
- `--subset` — enable optional script subsetting using `keepScripts` (Khmer is always retained with OpenType layout closure).
- `--license <FILE>` — pass an accompanying `OFL.txt` / licence file for Reserved Font Name verification.
- `--json` — emit the `build-report.json` payload to stdout.

`build` verifies every produced font with `uharfbuzz` against the source font over the Khmer shaping corpus before finalizing the output files atomically.

---

## 5. Checking Windows Status

Check your Windows build, PowerShell version, installed Khmer fonts, and compatibility for a target family name:

```powershell
khmerfonts status
khmerfonts status --family "Khmer System Noto"
khmerfonts status --json
```

---

## 6. Per-User Installation & Removal

All mutating commands run in **dry-run mode by default** and make no changes unless `--yes` is passed.

### Install (per-user)

Preview the installation plan:

```powershell
khmerfonts install out\build-report.json
```

Execute per-user installation (copies to `%LOCALAPPDATA%\Microsoft\Windows\Fonts`, registers under `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts`, loads into the current session, and records entries in `%LOCALAPPDATA%\KhmerSystemFonts\manifest.json`):

```powershell
khmerfonts install out\build-report.json --yes
```

After installation, restart open applications so they pick up the newly registered font.

### Remove (managed fonts only)

`remove` only removes fonts recorded in `khmerfonts`'s own manifest whose file hash still matches what was installed.

Preview removal:

```powershell
khmerfonts remove "Khmer System Noto"
```

Execute removal:

```powershell
khmerfonts remove "Khmer System Noto" --yes
```

### Optional: All-Users Scope (`--scope machine`, ADR-014)

Per-user (`--scope user`) is the default. To install or remove custom fonts for all local Windows accounts, run from an **elevated Administrator PowerShell session** with `--scope machine`:

```powershell
khmerfonts install out\build-report.json --scope machine --yes
khmerfonts remove "Khmer System Noto" --scope machine --yes
```

- Machine-scope state is stored separately under `%PROGRAMDATA%\KhmerSystemFonts\`.
- Non-elevated `--scope machine` calls fail cleanly with `ELEVATION_REQUIRED` (exit code `6`).
- Protected Windows system fonts (e.g., `Leelawadee UI`, `Khmer UI`, `Segoe UI`) are always rejected (`SYSTEM_FONT_PROTECTED`), and existing files or `HKLM` entries are never overwritten.

---

## 7. Backup & Restore

### Create a backup

Back up currently managed fonts (byte-for-byte copies + `manifest.json`) under `%LOCALAPPDATA%\KhmerSystemFonts\backups\<timestamp>\`:

```powershell
khmerfonts backup
khmerfonts backup --family "Khmer System Noto" --backup-id pre-update
```

`backup` never modifies installed fonts or the registry.

### Restore from a backup

Preview restoration:

```powershell
khmerfonts restore "%LOCALAPPDATA%\KhmerSystemFonts\backups\<timestamp>"
```

Execute per-user restoration (verifies backup SHA-256 hashes and font validity before restoring):

```powershell
khmerfonts restore "%LOCALAPPDATA%\KhmerSystemFonts\backups\<timestamp>" --yes
```

---

## 8. Safety Limitations & Troubleshooting

- **Cannot change Windows UI font:** Per ADR-001, `khmerfonts` never replaces, overwrites, or modifies Microsoft system fonts (even in elevated `--scope machine` mode). Select your installed custom font inside applications that support font selection.
- **Exit code `6` (`ELEVATION_REQUIRED`):** `--scope machine` requires an elevated Administrator PowerShell prompt; use the default `--scope user` for non-elevated per-user installation.
- **Exit code `4` (`SHAPING_DEPENDENCY_MISSING`):** Install `uharfbuzz` via `pip install -e ".[shaping]"`.
- **Exit code `3` (`RFN_VIOLATION` / `NAME_COLLISION`):** Choose a unique `familyName` that does not collide with Windows fonts or any Reserved Font Name declared by the source font.
- **Exit code `7` (`INTERRUPTED_OPERATION_PENDING` / `REMOVE_NEEDS_ATTENTION`):** A previous install/remove/restore was interrupted or a font file was locked by a running application. Close applications using the font (or sign out and back in), inspect `%LOCALAPPDATA%\KhmerSystemFonts\journal.json`, and resolve the pending entry before running new operations.
- **PowerShell execution policy:** Windows defaults to `Restricted`; `khmerfonts` invokes its fixed script `ps\kfs.ps1` with `-NoProfile -NonInteractive -ExecutionPolicy Bypass`.

See [`README.md`](../README.md) for exit code definitions.
