# Third-Party Notices

This document records the verified licenses and copyright notices of third-party software, data, and external candidate source fonts used by **Khmer-System-Fonts-Win11**.

> **Project License:** The `khmerfonts` Python and PowerShell codebase is licensed under the **MIT License** (see [`LICENSE`](LICENSE)). External source fonts processed by this tool remain under their own licenses (e.g., SIL OFL 1.1 for Noto Sans Khmer).

---

## 1. Runtime & Development Dependencies

### fontTools (`fonttools==4.63.0`)
- **License:** MIT License
- **Copyright:** `Copyright (c) 2017 Just van Rossum`
- **Source:** <https://github.com/fonttools/fonttools>
- **Notes:** Pure-Python font parsing, instancing, subsetting, and table inspection library.

### uharfbuzz (`uharfbuzz==0.57.0`, optional `[shaping]` extra)
- **License:** Apache License, Version 2.0 (<http://www.apache.org/licenses/>)
- **Source:** <https://github.com/trufont/uharfbuzz>
- **Notes:** Python binding for HarfBuzz used for Khmer shaping verification (`khmerfonts/fontengine/shaping.py`).

### pytest (`pytest==9.0.3`, optional `[dev]` extra)
- **License:** MIT License
- **Copyright:** `Copyright (c) 2004 Holger Krekel and others`
- **Source:** <https://github.com/pytest-dev/pytest>
- **Notes:** Development test runner only; not required at runtime.

---

## 2. Unicode Character Database Data

### `data/khmer-codepoints.json`
- **Source:** Generated from Python's built-in `unicodedata` module (Unicode Character Database `16.0.0`).
- **Standard:** The Unicode Consortium, *The Unicode Standard* (<https://www.unicode.org/license.txt>).

---

## 3. External Candidate Source Fonts (Not Bundled in Repository)

No third-party font binaries are committed to this repository (ADR-013). When users supply external source fonts, those fonts remain governed by their own licenses and copyright notices (preserved in `name` IDs `0`, `13`, and `14` by `khmerfonts`):

### Noto Sans Khmer (`v2.004`, approved primary source)
- **License:** SIL Open Font License, Version 1.1 (<https://scripts.sil.org/OFL>)
- **Copyright:** `Copyright 2022 The Noto Project Authors (https://github.com/notofonts/khmer)`
- **Reserved Font Name:** None declared in `OFL.txt` or embedded `name` table.
- **Embedded `OS/2.fsType`:** `0x0000` (Installable Embedding).
- **Obligations under SIL OFL 1.1:** Any modified or redistributed font software must retain the original copyright notice and SIL OFL 1.1 license text and must remain licensed under SIL OFL 1.1.

### Windows System Fonts (Not Redistributed or Modified)
- Windows system fonts such as `Leelawadee UI` (`© 2026 Microsoft Corporation. All Rights Reserved.`) are Microsoft-supplied proprietary fonts. Per ADR-001 and ADR-002, `khmerfonts` never modifies, copies, or redistributes Microsoft font outlines or `name` tables.
