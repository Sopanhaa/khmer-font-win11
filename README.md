# Khmer-System-Fonts-Win11

Python tooling for inspecting, validating, and safely managing Khmer OpenType fonts for Windows 11.

> **Current status:** Phase 3 tasks **3.1–3.7** are implemented (package scaffold, JSON configuration loader, Khmer Unicode character sets, font inspection/validation engine, read-only CLI commands `inspect` and `validate`, font processing pipeline under `khmerfonts/fontengine/process/`, and HarfBuzz shaping verification in `khmerfonts/fontengine/shaping.py`). Build/export (`3.8`) and PowerShell Windows management (`3.9+`) are not yet implemented.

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

### Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Invalid CLI arguments, configuration error, or font load failure |
| `2` | Font failed validation (structural, Khmer coverage, or OpenType layout) |

## Running Tests

```powershell
pytest -v
```

Unit tests generate synthetic TTF, OTF (CFF), and variable fonts in memory/temporary directories using `fontTools.fontBuilder.FontBuilder` without touching any system fonts or registry entries.
