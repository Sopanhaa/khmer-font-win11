# Research: Windows 11 Khmer Font Architecture

**Project:** Khmer-System-Fonts-Win11
**Phase:** 1 (research only — nothing was implemented)
**Date:** 2026-12-09
**Companion documents:**

- [`windows-font-architecture.md`](windows-font-architecture.md) — Windows font architecture, Khmer fonts and Khmer rendering in detail
- [`compatibility.md`](compatibility.md) — analysis of the original project, Windows 10 vs Windows 11, risks and recommendations
- [`font-layout-analysis.md`](font-layout-analysis.md) — Phase 2b real font `GSUB`/`GPOS`/`GDEF` dumps, licensing, and build reproducibility checks
- [`khmer-character-review.md`](khmer-character-review.md) — Phase 2b review of `data/khmer-codepoints.json` and items for native Khmer review

Architecture documents (added after the research review):
[`architecture.md`](architecture.md) · [`technical-decisions.md`](technical-decisions.md)
· [`development-roadmap.md`](development-roadmap.md)

---

## 1. Purpose and method

The goal of this research is to understand how Windows 11 stores, registers, selects and
renders Khmer fonts, and to use that understanding to define a safe design for an
open-source Khmer font customization tool.

Method:

1. Read official Microsoft documentation (font lists, optional features, font fallback and
   linking, GDI and DirectWrite APIs, Khmer OpenType development guide, OpenType
   specification).
2. Read Unicode Consortium data files (`UnicodeData.txt`, `Blocks.txt`, `Scripts.txt`) and
   the OpenType Khmer shaping reference.
3. Read the actual source of the original project
   (`fidele007/Khmer-System-Fonts-Win10`, `master`, commit
   `2bf1687b487ed124b70e6924152b654cb21180b6`, last pushed 2026-08-26).
4. Inspect the local machine **read-only** (Windows 11 Home Single Language, build 26300):
   file listings, registry reads, file permissions, and font metadata loaded from disk.
   No font was installed, removed or modified. No registry value was changed.
5. Download the original project's release package into a temporary folder and read the
   font metadata inside it (nothing was installed).

## 2. Evidence labels

Every finding carries one of these labels:

| Label | Meaning |
| --- | --- |
| **Verified** | Confirmed in an official Microsoft / Unicode / OpenType source, by reading the original project's source, or by direct read-only observation on the local Windows 11 machine. The source is stated. |
| **Inferred** | A conclusion drawn from verified facts or from non-official (community) sources. Reasonable, but not directly confirmed. |
| **Unknown** | Not established by this research. Listed so it can be investigated in Phase 2. |

Recommendations are marked **Recommendation** and are kept separate from facts.

## 3. Executive findings

1. **Verified — Windows 11 ships one Khmer-capable family by default.** Leelawadee UI
   (Regular, Semilight, Bold) is in the standard Windows 11 font list and is the font
   Windows documents for Khmer (`km-KH`). Khmer UI, Khmer UI Bold, DaunPenh and MoolBoran
   belong to the optional feature "Khmer Supplemental Fonts" and are not present unless
   that feature (or the Khmer language) is installed.
2. **Verified (local) — this matches reality.** The research machine has the three
   Leelawadee UI files but no `KhmerUI.ttf`, and no "Khmer UI" registration. Each
   Leelawadee UI file maps all 114 assigned characters of the Khmer block plus the 32
   Khmer Symbols.
3. **Verified — the original project relies on same-name replacement.** Its release files
   carry the system family names (`Khmer UI`, `Leelawadee UI`) while the glyph data comes
   from the Hanuman font. Its converter copies the system font's entire `name` table into
   the output. There is no evidence in the repository of testing on Windows 11 beyond one
   user report in issue #3.
4. **Inferred — no documented Windows mechanism was found that replaces glyphs a
   font already contains.** Font linking only adds code points missing from the base
   font, and font substitution is documented as a "last resort". Changing the default
   Windows UI font for Khmer therefore appears to require either replacing the system
   font under its own name (unsupported) or accepting that only apps where the font is
   chosen explicitly will use the custom font. (Relabelled from "Verified" in the Phase 2
   review: an absence of documentation cannot be verified, only reported as not found.)
5. **Verified — system font files are protected.** On the local machine,
   `C:\Windows\Fonts\LeelawUI.ttf` is owned by `TrustedInstaller`; Administrators have
   read/execute only. Overwriting such a file requires taking ownership, which this
   project must not do.
6. **Verified — Khmer rendering depends on OpenType layout tables, not only outlines.**
   Subscripts, split vowels, reordering and mark placement are produced by a shaping
   engine that applies GSUB features (`pref`, `blwf`, `abvf`, `pstf`, `pres`, `blws`,
   `abvs`, `psts`, `clig`) and GPOS features (`blwm`, `abvm`, `mkmk`) under the `khmr`
   script. Copying glyph outlines without the matching layout data produces incorrect
   Khmer.
7. **Recommendation — do not clone Microsoft font names or copy Microsoft outlines.**
   Build custom Khmer fonts under their own family name from openly licensed source
   fonts, validate them with a real shaping engine, and install them as an additional
   family (per-user or all users) with a backup manifest and rollback. Treat any
   same-name replacement as a separate, clearly labelled, opt-in legacy mode.

## 4. Terminology

| Term | Meaning |
| --- | --- |
| TrueType / OpenType font | Font file (`.ttf`, `.otf`, `.ttc`) containing tables such as `cmap`, `glyf`/`CFF`, `hmtx`, `GSUB`, `GPOS`, `name`. |
| `cmap` | Table mapping Unicode code points to default glyph IDs. |
| `glyf` | TrueType outline table (quadratic curves). OpenType/CFF fonts use `CFF ` instead and have no `glyf` table. |
| GSUB | OpenType glyph substitution table (ligatures, contextual forms, subscript forms). |
| GPOS | OpenType glyph positioning table (mark attachment, distances). |
| Shaping | Converting a character sequence into positioned glyphs: syllable analysis, reordering, GSUB, GPOS. |
| Coeng | Khmer subscript form of a consonant, triggered by `U+17D2 KHMER SIGN COENG`. |
| Units per em (UPM) | The font's design grid size (`head.unitsPerEm`). Coordinates are expressed in font units. |
| Variable font | A font with design axes (for example weight and width). A *static instance* is one fixed combination. |
| Feature on demand (FOD) | Optional Windows feature package, installed through Settings, Windows Update or DISM. |
| Per-user font | Font registered for one user (file under `%LOCALAPPDATA%`, registration under `HKEY_CURRENT_USER`). |
| Font fallback | Switching to another font when the selected font lacks glyphs or script support. |
| Font linking | GDI mechanism that links extra fonts to a base font for code points the base font lacks. |
| Font substitution | Mapping one font name to another font by registry entry. |

## 5. Findings by research task

### 5.1 Windows 11 Khmer font inventory

| Font | Files (as listed by Microsoft) | How it arrives | Status |
| --- | --- | --- | --- |
| Leelawadee UI (Regular, Semilight, Bold) | `Leelawui.ttf`, `Leeluisl.ttf`, `Leelauib.ttf` | Included with Windows 11 | Verified — Windows 11 font list |
| Khmer UI, Khmer UI Bold | `KhmerUI.ttf`, `KhmerUIB.ttf` | Optional feature "Khmer Supplemental Fonts" | Verified — Windows 11 font list (FOD section) |
| DaunPenh | `Daunpenh.ttf` | Optional feature "Khmer Supplemental Fonts" | Verified — same |
| MoolBoran | `Moolbor.ttf` | Optional feature "Khmer Supplemental Fonts" | Verified — same |

Notes:

- **Verified** — Microsoft documents that since Windows 8.1 the Windows UI font for Khmer is
  Leelawadee UI (it was Khmer UI in Windows 8).
- **Verified (local)** — file names on disk use different letter case (`LeelawUI.ttf`,
  `LeelUIsl.ttf`, `LeelaUIb.ttf`). Windows file names and registry value data are
  case-insensitive, so lookups must be case-insensitive.
- **Verified (local)** — the installed Leelawadee UI is version 6.00; the documentation
  lists 5.05. Microsoft warns that version numbers differ with updates.
- Details and verification commands: see
  [`windows-font-architecture.md`, section 2](windows-font-architecture.md#2-windows-11-khmer-font-inventory).

### 5.2 Windows font architecture

- **Verified** — system-wide fonts live in `%WINDIR%\Fonts` and are registered under
  `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts`. The `AddFontResourceEx`
  documentation states that a font must be listed in this registry key to remain
  installed after a restart.
- **Verified (local)** — per-user fonts live under
  `%LOCALAPPDATA%\Microsoft\Windows\Fonts` and are registered under
  `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts` with a full path as the value
  data.
- **Inferred** — per-user installation appeared in Windows 10 version 1809. This is widely
  reported but was not found in the official reference documentation reviewed.
- **Verified** — relevant APIs: `AddFontResourceEx` / `RemoveFontResourceEx` (session-only
  font loading), `WM_FONTCHANGE` (notify applications), DirectWrite custom font sets
  (`IDWriteFontSetBuilder`), DirectWrite system font fallback
  (`IDWriteFactory2::GetSystemFontFallback`), Uniscribe `ScriptShape` fallback handling.
- Details: [`windows-font-architecture.md`, sections 3 and 4](windows-font-architecture.md).

### 5.3 Font fallback and substitution

- **Verified** — Windows provides font fallback in GDI, Uniscribe, GDI+ and DirectWrite.
  The fallback font for a script is chosen by the rendering system, not by a public
  configuration file that this research could find.
- **Verified** — Font linking (`HKLM\...\FontLink\SystemLink`) can only add code points
  that the base font lacks: "A font later in the chain can only add glyphs to an earlier
  font; you can't override or replace glyphs in the early font."
- **Verified** — Font substitution (`HKLM\...\FontSubstitutes`) maps font names to other
  fonts and "should be considered a last resort approach".
- **Inferred** — because Leelawadee UI already contains Khmer glyphs, neither linking nor
  substitution can be used to swap its Khmer glyphs for another font. These mechanisms
  solve missing-glyph problems, not replacement problems.
- Details: [`windows-font-architecture.md`, section 4](windows-font-architecture.md#4-font-fallback-linking-and-substitution).

### 5.4 Khmer Unicode and OpenType

- **Verified** — the Khmer block is `U+1780..U+17FF` with 114 assigned characters; the
  Khmer Symbols block is `U+19E0..U+19FF` with 32 characters.
- **Verified** — the Khmer shaping engine analyses syllables, reorders characters (for
  example pre-base parts of split vowels and the subscript form of RO), applies GSUB
  features in a fixed order and then applies GPOS features for mark positioning.
- **Verified** — a Khmer OpenType font should also contain a dotted circle (`U+25CC`)
  and the zero-width characters `U+200B`, `U+200C`, `U+200D`.
- **Inferred** — copying glyph outlines alone is insufficient: the copied glyphs would not
  match the glyph IDs, glyph order, GSUB lookups, GDEF mark classes and GPOS anchors of the
  destination font.
- Details: [`windows-font-architecture.md`, section 5](windows-font-architecture.md#5-khmer-unicode-and-opentype).

### 5.5 Original project analysis

- **Verified (source)** — the repository contains pre-built replacement fonts (`dist/`,
  `var/`), original Windows 10 fonts (`backup/`), two registry files for mapping and
  restoring `Khmer UI`, and a Python converter (`tools/replace_khmer_font.py`, added
  2026-08-26) that uses the replacement font as the structural base, copies simple
  non-Khmer outlines back from the system font, optionally enlarges Khmer glyphs and
  copies the system font's `name` table.
- **Verified (source)** — installation is manual: select the files in Explorer and choose
  "Install for all users", replacing the existing fonts; uninstall by installing the
  `backup` files over them. There is no installer, no automated backup and no rollback.
- **Verified (package metadata)** — the v0.3.2 release files are named `KhmerUI.ttf`,
  `KhmerUI-Bold.ttf`, `LeelawadeeUI.ttf`, `LeelawadeeUI-Semilight.ttf`,
  `LeelawadeeUI-Bold.ttf`, and internally report the family names `Khmer UI` and
  `Leelawadee UI`. The two `Khmer UI` files carry the Hanuman copyright
  ("Copyright by Danh Hong, 2011", version 2.00).
- **Unknown** — whether the approach works reliably on current Windows 11 builds. The
  only Windows 11 evidence is a single user comment (issue #3, 2024-07-30) saying it
  "works great" on Windows 10 and 11. The release notes state compatibility only "up to
  Windows 10 Build 1809".
- Details: [`compatibility.md`, section 2](compatibility.md#2-original-project-analysis).

### 5.6 Windows 10 vs Windows 11

- **Verified** — the documented Khmer font inventory is the same on both: Leelawadee UI
  included, and the same four Khmer fonts in the optional feature.
- **Verified** — differences documented for Windows 11 (Segoe UI Variable, Segoe Fluent
  Icons, Settings navigation for optional features) do not concern Khmer fonts.
- **Unknown** — whether Windows 11 updates behave differently toward replaced system
  fonts, and whether the Explorer "Install for all users" replacement path is identical.
- Details: [`compatibility.md`, section 3](compatibility.md#3-windows-10-vs-windows-11).

### 5.7 Safe installation and removal

- **Verified** — Microsoft supports installing fonts from Explorer ("Install" for the
  current user, "Install for all users" for every account), from Settings and from the
  Microsoft Store, and uninstalling them from Settings > Personalization > Fonts.
- **Recommendation** — install custom fonts as a new family (never over a Windows font),
  record a manifest (path, SHA-256, registry value), and provide a rollback that removes
  exactly what was added. Do not take ownership of, or overwrite, files in
  `%WINDIR%\Fonts`.
- Details: [`windows-font-architecture.md`, section 6](windows-font-architecture.md#6-safe-installation-and-removal).

### 5.8 Risks and recovery

Risks identified: broken font files, incorrect Khmer shaping, missing glyphs (including
loss of Thai/Lao coverage if Leelawadee UI is rebuilt from a font without those scripts),
font substitution conflicts, stale font caches, Windows Update interactions, and licensing
of derivative fonts. Details and mitigations:
[`compatibility.md`, sections 4](compatibility.md#4-compatibility-risks-and-mitigations).

## 6. Conclusions

Facts:

- The Khmer font that Windows 11 actually uses for Khmer UI text by default is
  Leelawadee UI, and it is a protected system file.
- Khmer UI is optional and absent on systems without the Khmer optional feature.
- Windows has no documented, supported way to replace the Khmer glyphs of Leelawadee UI
  with another font.
- Correct Khmer rendering requires complete and consistent OpenType layout data.
- The original project works by replacing system fonts under their original names, which
  is an unsupported modification of Windows components.

Recommendations:

- Design the new tool around **adding** validated custom Khmer fonts under their own
  family names, with per-user installation as the default and all-users installation as
  an elevated option.
- Keep all font engineering in Python and all system interaction in a small, auditable
  PowerShell module.
- Validate every generated font with a real shaping engine before it is installed.
- Treat same-name replacement of Windows fonts as a separate legacy mode that requires an
  explicit warning, an automatic backup and a tested rollback — and decide whether to
  offer it at all only after the Phase 2 investigation and a licensing review.

## 7. Research limitations (updated with Phase 2b observations)

| Limitation | Effect |
| --- | --- |
| Phase 1 lacked `fontTools`; Phase 2b inspected available fonts with `fontTools` `4.63.0` | `GSUB`, `GPOS`, `GDEF`, `cmap`, `fvar`, and `name` tables are now **Verified** for `Leelawadee UI` (`LeelawUI.ttf`, `LeelUIsl.ttf`, `LeelaUIb.ttf`), `Segoe UI` (`segoeui.ttf`), `Noto Sans Khmer` (`v2.004`, variable and static), and `Khmer Regular` (`v2.00`). Optional-feature fonts (`KhmerUI.ttf`, `Daunpenh.ttf`, `Moolbor.ttf`) remain absent on this machine. See [`font-layout-analysis.md`](font-layout-analysis.md). |
| Only one machine was inspected (Windows 11 Home Single Language, build 26300.10248, `26H2`, `en-US` only). | Local observations confirm the documentation on one system. Other editions and builds were not tested. |
| No Windows 10 machine was available. | The Windows 10 side of the comparison relies on Microsoft documentation only. |
| Querying optional features requires elevation. | The installed state of "Khmer Supplemental Fonts" was inferred from the absence of the files, not from the feature manager. |
| No font was installed, removed or replaced. | Read-only registry inspection confirmed `HKCR\ttffile\shellex\ContextMenuHandlers\InstallFont` (`{1a184871-359e-4f67-aad9-5b9905d62232}`) implements Explorer's install verb (no static `shell\install` verb), and `Get-ExecutionPolicy` defaults to `Restricted`. Interactive install/removal and VM rendering tests remain open. |
| Documentation on the per-user font location and on the font cache is mostly non-official. | These points are labelled Inferred or Unknown. |
| Web documentation changes over time. | URLs were valid on 2026-12-09. |
| The project repository URL in the brief (`your-username/Khmer-System-Fonts-Win11`) is a placeholder. | No existing fork or related project was analysed. |
| Legal questions were not evaluated. | Licensing observations (including `Noto Sans Khmer` OFL 1.1 with no RFN, and the `Khmer-Regular.ttf` OFL/Apache-2.0 metadata discrepancy) are factual notes, not legal advice. |

## 7b. Phase 2b verified additions (read-only)

- **Verified (local `fontTools`):** Both `Leelawadee UI` (`v6.00`) and `Noto Sans Khmer` (`v2.004`) map all 114 Khmer block characters, 32 Khmer Symbols, and 4 auxiliary shaping characters (`U+200B`, `U+200C`, `U+200D`, `U+25CC`), and declare `pref`, `blwf`, `abvf`, and `pstf` in `GSUB` plus `abvm`, `blwm`, `dist`, `kern`, `mark`, and `mkmk` in `GPOS` under `khmr`. `Leelawadee UI` does not declare `pres` or `psts` (it uses `rlig`, `abvs`, `blws`, `clig`, `ccmp`).
- **Verified (local `fontTools`):** `segoeui.ttf` (`v5.72`) maps 11 Khmer characters (`U+17DB` and `U+17E0..U+17E9`) and has a `khmr` `GSUB` record containing only `tnum` (and an empty `khmr` `GPOS` record), confirming that layout checks must verify required shaping features rather than script tags alone.
- **Verified (local `fontTools`):** `Khmer-Regular.ttf` (`v2.00`, 2013) maps 100/114 Khmer characters, omits `U+17DD`, `U+200C`, `U+25CC`, and `abvf`, has an empty `GPOS` script list, and exhibits a license mismatch between `OFL.txt` (SIL OFL 1.1, RFN `"Khmer"`) and `nameID 13` (Apache-2.0).
- **Verified (local PowerShell / registry):** On Windows 11 build `26300.10248`, `Get-ExecutionPolicy` is `Restricted`, `Pester` `3.4.0` is installed, and `HKCR\ttffile\shellex\ContextMenuHandlers\InstallFont` handles Explorer font installation.
- **Verified (in-memory `fontTools`):** Saving `NotoSansKhmer-Regular.ttf` with `TTFont(..., recalcTimestamp=False)` yields identical SHA-256 hashes across runs.

## 8. References

Official Microsoft documentation:

1. Font List Windows 11 — <https://learn.microsoft.com/en-us/typography/fonts/windows_11_font_list>
2. Font List Windows 10 — <https://learn.microsoft.com/en-us/typography/fonts/windows_10_font_list>
3. How to add fonts missing after upgrading Windows — <https://learn.microsoft.com/en-us/windows/deployment/windows-missing-fonts>
4. Script and font support in Windows — <https://learn.microsoft.com/en-us/globalization/fonts-layout/font-support>
5. Customize font selection with font fallback and font linking — <https://learn.microsoft.com/en-us/globalization/fonts-layout/fonts>
6. International fonts — <https://learn.microsoft.com/en-us/windows/apps/design/globalizing/loc-international-fonts>
7. Khmer UI font family — <https://learn.microsoft.com/en-us/typography/font-list/khmer-ui>
8. Leelawadee UI font family — <https://learn.microsoft.com/en-us/typography/font-list/leelawadee-ui>
9. Developing OpenType Fonts for Khmer Script — <https://learn.microsoft.com/en-us/typography/script-development/khmer>
10. OpenType specification: GSUB — <https://learn.microsoft.com/en-us/typography/opentype/spec/gsub>
11. OpenType specification: GPOS — <https://learn.microsoft.com/en-us/typography/opentype/spec/gpos>
12. AddFontResourceExW — <https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-addfontresourceexw>
13. RemoveFontResourceExW — <https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-removefontresourceexw>
14. WM_FONTCHANGE — <https://learn.microsoft.com/en-us/windows/win32/gdi/wm-fontchange>
15. Custom Font Sets (DirectWrite) — <https://learn.microsoft.com/en-us/windows/win32/directwrite/custom-font-sets-win10>
16. What's new in DirectWrite — <https://learn.microsoft.com/en-us/windows/win32/directwrite/what-s-new-in-directwrite-for-windows-8-consumer-preview>
17. Using Font Fallback (Uniscribe) — <https://learn.microsoft.com/en-us/windows/win32/intl/using-font-fallback>
18. Manage Fonts in Windows (Microsoft Support) — <https://support.microsoft.com/en-us/windows/experience/personalization/manage-fonts-in-windows>

Unicode and OpenType shaping:

19. Unicode Character Database: `Blocks.txt`, `Scripts.txt`, `UnicodeData.txt` — <https://www.unicode.org/Public/UCD/latest/ucd/>
20. Unicode code chart: Khmer — <https://www.unicode.org/charts/PDF/U1780.pdf>
21. OpenType Shaping Documents: Khmer — <https://fontspec.org/opentype-shaping/opentype-shaping-khmer.html>

Tools:

22. fontTools documentation — <https://fonttools.readthedocs.io/en/latest/>
23. uharfbuzz (HarfBuzz Python binding) — <https://github.com/harfbuzz/uharfbuzz>

Original project:

24. Repository — <https://github.com/fidele007/Khmer-System-Fonts-Win10>
25. Converter — <https://github.com/fidele007/Khmer-System-Fonts-Win10/blob/master/tools/replace_khmer_font.py>
26. Converter guide — <https://github.com/fidele007/Khmer-System-Fonts-Win10/blob/master/tools/README.md>
27. Release 0.3.2 — <https://github.com/fidele007/Khmer-System-Fonts-Win10/releases/tag/0.3.2>
28. Issue #3 (Windows 11 report) — <https://github.com/fidele007/Khmer-System-Fonts-Win10/issues/3>
