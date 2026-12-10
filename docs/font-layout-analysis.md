# Real-World Khmer Font Layout Analysis (Phase 2b — I1, I6, I7)

**Project:** Khmer-System-Fonts-Win11
**Date:** 2026-12-09
**Method:** Read-only inspection using `fontTools` (`4.63.0`) and `khmerfonts.fontengine` (`Phase 3.1–3.5`) on Windows 11 Home Single Language (build `26300.10248`, `26H2`). No files were modified, installed, or written to system locations.

---

## 1. Fonts Inspected

| Font | File | Source / Location | Version | UPM | Glyphs | Outline |
| --- | --- | --- | --- | --- | --- | --- |
| Leelawadee UI Regular | `C:\Windows\Fonts\LeelawUI.ttf` | Windows 11 built-in (`HKLM`) | 6.00 | 2048 | 1055 | `glyf` |
| Leelawadee UI Semilight | `C:\Windows\Fonts\LeelUIsl.ttf` | Windows 11 built-in (`HKLM`) | 6.00 | 2048 | 1055 | `glyf` |
| Leelawadee UI Bold | `C:\Windows\Fonts\LeelaUIb.ttf` | Windows 11 built-in (`HKLM`) | 6.00 | 2048 | 1055 | `glyf` |
| Segoe UI Regular | `C:\Windows\Fonts\segoeui.ttf` | Windows 11 built-in (`HKLM`) | 5.72 | 2048 | 5395 | `glyf` |
| Noto Sans Khmer (Variable) | `%LOCALAPPDATA%\Microsoft\Windows\Fonts\NotoSansKhmer-VariableFont_wdth,wght.ttf` | Per-user install (`HKCU`) & Downloads | 2.004 | 1000 | 673 | `glyf` |
| Noto Sans Khmer Regular | `Downloads\Noto_Sans_Khmer\static\NotoSansKhmer-Regular.ttf` | Candidate source (static) | 2.004 | 1000 | 673 | `glyf` |
| Noto Sans Khmer Bold | `Downloads\Noto_Sans_Khmer\static\NotoSansKhmer-Bold.ttf` | Candidate source (static) | 2.004 | 1000 | 673 | `glyf` |
| Khmer Regular | `Downloads\Khmer\Khmer-Regular.ttf` | Candidate source (legacy) | 2.00 (2013-02-08) | 2048 | 295 | `glyf` |

> **Not available locally:** `KhmerUI.ttf`, `KhmerUIB.ttf`, `Daunpenh.ttf`, and `Moolbor.ttf` ("Khmer Supplemental Fonts" FOD) are not present on this machine.

---

## 2. Coverage & Validation Results (`khmerfonts` Inspector)

| Font | Khmer Block (`114`) | Khmer Symbols (`32`) | Auxiliary (`4`: `200B/C/D`, `25CC`) | `khmerfonts` Gate |
| --- | --- | --- | --- | --- |
| Leelawadee UI (Reg / SL / Bold) | 114 / 114 | 32 / 32 | 4 / 4 | **PASS** (0 errors, 0 warnings) |
| Segoe UI Regular | 11 / 114 | 0 / 32 | 4 / 4 (note: `25CC` etc. present) | **FAIL** (missing 66 required; stub `khmr`) |
| Noto Sans Khmer (Var / Reg / Bold) | 114 / 114 | 32 / 32 | 4 / 4 | **PASS** (0 errors, 0 warnings) |
| Khmer Regular | 100 / 114 | 0 / 32 | 1 / 4 (`U+200B` only) | **FAIL** (missing `U+17DD`, `U+200C`, `U+25CC`, `abvf`) |

**Verified `segoeui.ttf` Khmer mappings (11 characters):** `U+17DB` (RIEL) and `U+17E0..U+17E9` (digits 0–9). It contains zero Khmer consonants, vowels, or signs.

**Verified `Khmer-Regular.ttf` missing Khmer-block characters (14):** `U+17B4`, `U+17B5`, `U+17DC`, `U+17DD`, `U+17F0..U+17F9` (plus `U+200C`, `U+200D`, `U+25CC` auxiliary characters).

---

## 3. OpenType Layout Comparison (`GSUB`, `GPOS`, `GDEF`)

### 3.1 `GSUB` Features under `khmr` / `dflt`

| Feature | Leelawadee UI (v6.00) | Noto Sans Khmer (v2.004) | Khmer Regular (v2.00) | Segoe UI (v5.72) |
| --- | --- | --- | --- | --- |
| `pref` | Yes `[4]` (1 lookup) | Yes `[4]` (1 lookup) | Yes `[4, 6]` (2 lookups) | No |
| `blwf` | Yes `[4]` (1 lookup) | Yes `[4, 6]` (5 lookups) | Yes `[4, 6]` (13 lookups) | No |
| `abvf` | Yes `[1, 4]` (2 lookups) | Yes `[1]` (1 lookup) | **No** | No |
| `pstf` | Yes `[1, 4]` (2 lookups) | Yes `[4]` (1 lookup) | Yes `[4, 6]` (3 lookups) | No |
| `pres` | **No** | Yes `[6]` (1 lookup) | No | No |
| `blws` | Yes `[6]` (7 lookups) | Yes `[6]` (4 lookups) | No | No |
| `abvs` | Yes `[6]` (3 lookups) | Yes `[4, 6]` (5 lookups) | Yes `[4, 6]` (2 lookups) | No |
| `psts` | **No** | Yes `[1, 6]` (5 lookups) | No | No |
| `ccmp` | Yes `[2, 4, 5, 6]` (10 lookups) | Yes `[4, 6]` (2 lookups) | No | No |
| `clig` | Yes `[4, 6]` (4 lookups) | Yes `[4, 6]` (3 lookups) | Yes `[4, 6]` (12 lookups) | No |
| `rlig` | Yes `[4]` (1 lookup) | No | No | No |
| Other | — | `aalt` `[1]`, `liga` `[4]`, `ordn` `[6]` | — | `tnum` `[7]` |

Numbers in brackets are `GSUB` `LookupType` values (`1` single, `2` multiple, `4` ligature, `5` contextual, `6` chained contextual, `7` extension).

### 3.2 `GPOS` Features under `khmr` / `dflt`

| Feature | Leelawadee UI (v6.00) | Noto Sans Khmer (v2.004) | Khmer Regular (v2.00) | Segoe UI (v5.72) |
| --- | --- | --- | --- | --- |
| `abvm` | Yes `[4, 6, 8]` (7 lookups) | Yes `[4, 5, 6, 8]` (10 lookups) | **No `GPOS` scripts** | No |
| `blwm` | Yes `[4, 6, 8]` (16 lookups) | Yes `[8]` (2 lookups) | **No `GPOS` scripts** | No |
| `dist` | Yes `[8]` (2 lookups) | Yes `[8]` (3 lookups) | **No `GPOS` scripts** | No |
| `kern` | Yes `[2]` (3 lookups) | Yes `[8]` (1 lookup) | **No `GPOS` scripts** | No |
| `mark` | Yes `[4, 8]` (20 lookups) | Yes `[4]` (2 lookups) | **No `GPOS` scripts** | No |
| `mkmk` | Yes `[6]` (5 lookups) | Yes `[6]` (2 lookups) | **No `GPOS` scripts** | No |

Numbers in brackets are `GPOS` `LookupType` values (`2` pair, `4` mark-to-base, `5` mark-to-ligature, `6` mark-to-mark, `8` chained contextual).

### 3.3 `GDEF` Structure

| Font | `GlyphClassDef` Counts | `MarkAttachClassDef` | `MarkGlyphSetsDef` |
| --- | --- | --- | --- |
| Leelawadee UI Regular | `base`: 816, `mark`: 220, `ligature`: 18 | `True` | 26 sets |
| Leelawadee UI Semilight | `base`: 818, `mark`: 220, `ligature`: 16 | `True` | 26 sets |
| Leelawadee UI Bold | `base`: 816, `mark`: 220, `ligature`: 18 | `True` | 26 sets |
| Noto Sans Khmer | `base`: 294, `ligature`: 103, `mark`: 95 | `False` | 5 sets |
| Khmer Regular | `base`: 295 (no marks/ligatures classified) | `False` | 0 sets |

### 3.4 Calibration Conclusions for `layout.py` (Task 3.4)

1. **Required `GSUB` features (`pref`, `blwf`, `abvf`, `pstf`):** Confirmed on both `Leelawadee UI` and `Noto Sans Khmer`. Checking only for the presence of the `khmr` script tag is **insufficient**, because `segoeui.ttf` registers `khmr` with only `tnum`.
2. **Optional contextual features (`pres`, `psts`, `rlig`):** `Leelawadee UI` does not declare `pres` or `psts` (it uses `rlig`, `abvs`, `blws`, `clig`, `ccmp`), so `layout.py` was right **not** to require `pres` or `psts`.
3. **GPOS mark positioning:** Both `Leelawadee UI` and `Noto Sans Khmer` rely on `abvm`, `blwm`, `mark`, `mkmk`, and `dist` (often wrapped in chained-contextual type `8` lookups). The `layout.py` warning when `GPOS` or mark features are absent is calibrated correctly.
4. **Legacy fonts (`Khmer-Regular.ttf`):** Lacks `abvf`, has an empty `GPOS` script list, classifies all glyphs as `base` in `GDEF`, and misses `U+17DD`, `U+200C`, and `U+25CC`. It is therefore unsuitable as a primary reference font for Windows 11 modern Khmer shaping.

---

## 4. Variable Font & Naming Observations (I1, I6)

- **Leelawadee UI style linking (Verified — local `fontTools`):** `LeelawUI.ttf` (`Regular`, weight 400) and `LeelaUIb.ttf` (`Bold`, weight 700) share `nameID 1 = "Leelawadee UI"` and `nameID 16 = "Leelawadee UI"`. `LeelUIsl.ttf` (`weight = 350`) uses `nameID 1 = "Leelawadee UI Semilight"`, `nameID 2 = "Regular"`, `nameID 16 = "Leelawadee UI"`, `nameID 17 = "Semilight"`. This confirms Windows' 4-member style-linked family naming pattern required for Task 3.6 (`renaming.py`). `LeelawUI.ttf` carries 25 Windows `name` language IDs (`platformID=3, platEncID=1`), whereas `NotoSansKhmer-Regular.ttf` carries `(3, 1, 1033)` (`en-US`) only.
- **OS/2 Khmer Unicode range bit (Verified — local `fontTools`):** `LeelawUI.ttf`, `NotoSansKhmer-Regular.ttf`, and `Khmer-Regular.ttf` all set `ulUnicodeRange3` bit 16 (`0x00010000`, OpenType bit 80 = Khmer).
- **Noto Sans Khmer variable axes (Verified — local `fontTools`):** `fvar` defines `wght` (`100.0..400.0..900.0`) and `wdth` (`62.5..100.0..100.0`) with 9 named instances (`Thin` through `Black` at `wdth=100.0`).
- **Variable fonts in GDI vs DirectWrite (Verified — Microsoft Learn & vendor docs):** Microsoft Learn (*OpenType Variable Fonts*, *What's new in DirectWrite*) documents full variable axis control in DirectWrite/Direct2D, while legacy GDI lacks continuous variable-axis comprehension. `Noto_Sans_Khmer/README.txt` independently warns: *"Not all apps support variable fonts, and in those cases you can use the static font files"*, reinforcing ADR-006.
- **Vertical metrics comparison (Verified — local `fontTools`):**
  - `Leelawadee UI` (`UPM=2048`): `hhea=(2210, -514, 0)`, `typo=(1491, -431, 269)`, `win=(2210, 514)`.
  - `Noto Sans Khmer` (`UPM=1000`): `hhea=(1069, -293, 0)`, `typo=(1069, -293, 0)`, `win=(1155, 707)`.
  - Consistent with ADR-005, no outline scaling is needed or permitted when using Noto Sans Khmer as a complete source font.

---

## 5. Source Font Licensing Findings (I6 / Q8)

| Font | `OFL.txt` Text | Embedded `nameID 13` / `14` | `OS/2.fsType` | Reserved Font Name (RFN) | Assessment |
| --- | --- | --- | --- | --- | --- |
| **Noto Sans Khmer** (v2.004) | SIL OFL 1.1; Copyright 2022 The Noto Project Authors (`https://github.com/notofonts/khmer`) | SIL OFL 1.1 (`https://scripts.sil.org/OFL`) | `0x0000` (Installable) | **None declared** | **Recommended candidate.** Openly licensed; permits renaming/instancing under OFL 1.1; no RFN conflict. |
| **Khmer** (`Khmer-Regular.ttf`, v2.00) | SIL OFL 1.1; Copyright 2010 Danh Hong, **with Reserved Font Name `Khmer`** | `Licensed under the Apache License, Version 2.0` (`http://www.apache.org/licenses/LICENSE-2.0`) | `0x0008` (Editable) | `"Khmer"` in `OFL.txt` | **Not recommended.** License mismatch between `OFL.txt` and embedded `name` table, plus incomplete coverage/layout. |
| **Leelawadee UI** (v6.00) | — (Microsoft system font) | Microsoft proprietary license (`Use ... as permitted by the license terms of the Microsoft product`) | `0x0008` (Editable) | N/A | **Prohibited** for redistribution or derivative copying (ADR-002). |

---

## 6. Reproducible Build Check (I7 / Q10)

Tested in memory (`io.BytesIO`) using `fontTools.ttLib.TTFont(..., recalcTimestamp=False)` (**Verified — local `fontTools`**):

- **Static serialization:** Two consecutive loads and saves of `NotoSansKhmer-Regular.ttf` produced the exact same SHA-256 digest (`4bed5e2a4fe8c4bf...`).
- **Variable instancing:** Two consecutive runs of `fontTools.varLib.instancer.instantiateVariableFont(..., {"wght": 400, "wdth": 100}, static=True)` on `NotoSansKhmer-VariableFont_wdth,wght.ttf` removed `fvar`, preserved `GSUB`, `GPOS`, and `GDEF`, and produced the exact same SHA-256 digest (`283ce7799dfe619f...`).
- **Requirement for Task 3.8 (`export.py`):** Open and save output fonts with `recalcTimestamp=False` (preserving `head.created` / `head.modified` from the source) so builds remain deterministic.

## 7. Primary References

- Microsoft Learn, *Developing OpenType Fonts for Khmer Script* — <https://learn.microsoft.com/en-us/typography/script-development/khmer>
- Microsoft Learn, *OpenType Variable Fonts* — <https://learn.microsoft.com/en-us/windows/win32/directwrite/opentype-variable-fonts>
- `notofonts/khmer` (`OFL.txt`, `Noto Sans Khmer` v2.004) — <https://github.com/notofonts/khmer>
- `danhhong/Hanuman` (`OFL.txt` reference) — <https://github.com/danhhong/Hanuman>
s