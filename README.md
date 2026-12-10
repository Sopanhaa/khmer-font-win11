# Khmer-System-Fonts-Win11

Safely inspect, verify, and install Khmer OpenType fonts on Windows 11 without touching Windows system fonts.

## Install

Requires **Windows 11** (or Windows 10 1809+) and **Python 3.11+**.

```powershell
git clone https://github.com/Sopanhaa/Khmer-System-Fonts-Win11.git
cd Khmer-System-Fonts-Win11
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[shaping]"
```

## Quick Start

```powershell
# Preview (dry-run, makes no changes)
khmerfonts install "path\to\NotoSansKhmer-VariableFont_wdth,wght.ttf"

# 1-command build, HarfBuzz verify, and per-user install
khmerfonts install "path\to\NotoSansKhmer-VariableFont_wdth,wght.ttf" --yes
```

Restart open apps and pick your new font (e.g., **Khmer System Noto Sans Khmer**).

## Commands

```powershell
khmerfonts status                                        # Check environment & collisions
khmerfonts inspect font.ttf                              # Inspect metadata & Khmer tables
khmerfonts validate font.ttf                             # Validate coverage & OpenType
khmerfonts install font.ttf --family "My Khmer" --yes    # Custom family name
khmerfonts install font.ttf --scope machine --yes        # All-users install (Admin)
khmerfonts backup                                        # Back up managed fonts
khmerfonts restore "<backup-dir>" --yes                  # Restore from backup
khmerfonts remove "Khmer System Noto Sans Khmer" --yes   # Remove managed font
```

Add `--json` to any command for JSON output. All mutating commands are dry-run unless `--yes` is passed.

## Docs & Tests

- [`docs/user-guide.md`](docs/user-guide.md) · [`docs/developer-guide.md`](docs/developer-guide.md) · [`CHANGELOG.md`](CHANGELOG.md)
- Tests: `pip install -e ".[dev,shaping]"` then `pytest -v`

## License

MIT — see [`LICENSE`](LICENSE) and [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).
