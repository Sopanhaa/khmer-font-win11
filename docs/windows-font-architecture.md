# Windows 11 Font Architecture and Khmer Font Rendering

**Project:** Khmer-System-Fonts-Win11 — Phase 1 research
**Date:** 2026-12-09

Evidence labels: **Verified** (official source, or read-only observation on the research
machine), **Inferred**, **Unknown**. Recommendations are marked **Recommendation**.
The research machine was Windows 11 Home Single Language, build 26300, with `en-US` as
the only language.

---

## 1. Overview

A font file on Windows is involved in five separate steps:

| Step | What happens | Where it is controlled |
| --- | --- | --- |
| Storage | The font file is placed in a font directory. | File system |
| Registration | An entry maps a display name to the file. | Registry (`HKLM` or `HKCU`) |
| Loading | The font is added to the session's font table. | GDI / DirectWrite font services |
| Selection | An application asks for a font by name; missing glyphs are covered by fallback or linking. | GDI, DirectWrite, Uniscribe, application frameworks |
| Shaping and rendering | Characters are converted to positioned glyphs and drawn. | Shaping engine + the font's OpenType tables + rasteriser |

A customization tool must understand all five. Most failures come from treating "copy a
file into the Fonts folder" as if it were the whole job.

## 2. Windows 11 Khmer font inventory

### 2.1 Fonts documented by Microsoft

| Family | Styles | File names (Microsoft documentation) | Delivery | Label |
| --- | --- | --- | --- | --- |
| Leelawadee UI | Regular, Semilight, Bold | `Leelawui.ttf`, `Leeluisl.ttf`, `Leelauib.ttf` | Included with Windows 11 | Verified — [Windows 11 font list](https://learn.microsoft.com/en-us/typography/fonts/windows_11_font_list) |
| Khmer UI | Regular, Bold | `KhmerUI.ttf`, `KhmerUIB.ttf` | Optional feature **Khmer Supplemental Fonts** | Verified — same page, "Feature On Demand" section |
| DaunPenh | Regular | `Daunpenh.ttf` | Optional feature **Khmer Supplemental Fonts** | Verified — same |
| MoolBoran | Regular | `Moolbor.ttf` | Optional feature **Khmer Supplemental Fonts** | Verified — same |

Related facts:

- **Verified (quoted from a search-result excerpt; the page itself was not read in full)** —
  Windows describes Leelawadee UI as "User-interface font for Southeast Asian scripts
  (Buginese, Khmer, Lao, Thai)". The list of Leelawadee UI as the Khmer UI font in the
  next bullet is from the International fonts page, which was read in full. Sources:
  [Typography in Windows](https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/typography),
  [International fonts](https://learn.microsoft.com/en-us/windows/apps/design/globalizing/loc-international-fonts).
- **Verified** — the Leelawadee UI font page lists the design and supported scripts as
  Thai, Lao, Buginese, Khmer and Latin. [Leelawadee UI font family](https://learn.microsoft.com/en-us/typography/font-list/leelawadee-ui).
- **Verified** — "Khmer: the Windows 8 user interface font was Khmer UI; Windows 8.1 uses
  Leelawadee UI." [Script and font support in Windows](https://learn.microsoft.com/en-us/globalization/fonts-layout/font-support).
- **Verified** — Khmer script support was added in Windows Vista with DaunPenh and
  MoolBoran; true bold fonts for Khmer were added in Windows 7. Same source.
- **Verified** — "Leelawadee" (without "UI": `Leelawad.ttf`, `Leelawdb.ttf`) is a separate
  Thai family in the optional feature **Thai Supplemental Fonts**. It is not the Khmer UI
  font and must not be confused with Leelawadee UI.

### 2.2 Built-in versus optional

- **Verified** — Microsoft moved many fonts into optional features "to reduce the
  operating system footprint, improve performance and optimize disk usage". On a fresh
  install or after an upgrade these fonts are absent, and "the removal of these fonts is
  a permanent change in behavior for Windows". The Khmer Supplemental Fonts feature is
  added automatically when the associated language is enabled, or manually through
  Settings > Optional features. Source:
  [How to add fonts missing after upgrading Windows](https://learn.microsoft.com/en-us/windows/deployment/windows-missing-fonts).
- **Verified (local)** — the research machine has only `en-US` configured. It contains
  no `KhmerUI*.ttf`, `Daunpenh.ttf` or `Moolbor.ttf`, and the `HKLM` font registration has
  no "Khmer UI" entry. This is consistent with the documentation.
- **Inferred** — the optional feature is installed with a capability name following the
  pattern `Language.Fonts.<script-tag>~~~und-<script-tag>~0.0.1.0`
  (Microsoft examples exist for other scripts; the Khmer name
  `Language.Fonts.Khmr~~~und-KHMR~0.0.1.0` appears only in community answers). Confirm it
  with `Get-WindowsCapability -Online -Name 'Language.Fonts.*'` (requires elevation).

### 2.3 Local observation of Leelawadee UI

Read from the installed files with the Windows font metadata API (no modification):

| Property | `LeelawUI.ttf` | `LeelUIsl.ttf` | `LeelaUIb.ttf` |
| --- | --- | --- | --- |
| Family / face | Leelawadee UI / Regular | Leelawadee UI / Semilight | Leelawadee UI / Bold |
| Version string | Version 6.00 | Version 6.00 | Version 6.00 |
| Copyright | © 2026 Microsoft Corporation | same | same |
| Glyph count | 1055 | 1055 | 1055 |
| Mapped characters | 714 | 714 | 714 |
| Khmer block (`U+1780–17FF`) | 114 | 114 | 114 |
| Khmer Symbols (`U+19E0–19FF`) | 32 | 32 | 32 |

- **Verified (local)** — 114 is the total number of assigned characters in the Khmer
  block (94 in `U+1780–17DD`, 10 digits `U+17E0–17E9`, 10 numerical symbols
  `U+17F0–17F9`). Leelawadee UI therefore covers the complete Khmer block.
- **Verified (local)** — the embedded license string is: "Microsoft supplied font. You
  may use this font to create, display, and print content as permitted by the license
  terms or terms of use, of the Microsoft product, service, or content in which this font
  was included. … Any other use is prohibited."
- **Unknown** — the content of its `GSUB` and `GPOS` tables (no font-engineering library
  was available on the research machine).

### 2.4 File names and letter case

- **Verified (local)** — the files on disk are `LeelawUI.ttf`, `LeelUIsl.ttf`,
  `LeelaUIb.ttf`, while the documentation lists `Leelawui.ttf`, `Leeluisl.ttf`,
  `Leelauib.ttf`, and the registry values store lowercase names (`leelawui.ttf`).
- **Recommendation** — resolve font files and registry values case-insensitively and
  never rebuild file names from documentation strings; read them from the registry.

### 2.5 How to verify installed fonts

Read-only checks (safe to run):

```powershell
# 1. Font files in the system font directory
Get-ChildItem "$env:WINDIR\Fonts" -File |
    Where-Object Name -match '^(khmer|leel|daunpenh|moolbor)'

# 2. System-wide registration (HKLM)
(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts').PSObject.Properties |
    Where-Object Name -match 'Khmer|Leelawadee|DaunPenh|MoolBoran' |
    Select-Object Name, Value

# 3. Per-user registration (HKCU) — the key is absent until a per-user font is installed
Get-ItemProperty 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts' -ErrorAction SilentlyContinue

# 4. Optional feature state (requires elevation; confirm the capability name first)
Get-WindowsCapability -Online -Name 'Language.Fonts.*'

# 5. Per-user font directory
Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Windows\Fonts" -ErrorAction SilentlyContinue
```

Settings > Personalization > Fonts lists the fonts Windows considers available
(**Verified** — Microsoft Support). Note that "not all apps support custom fonts"
(same source).

## 3. Font storage, registration and loading

### 3.1 Font directories and registration

| Scope | Font directory | Registration | Label |
| --- | --- | --- | --- |
| System-wide (all users) | `%WINDIR%\Fonts` (normally `C:\Windows\Fonts`) | `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts` — value name such as `Leelawadee UI (TrueType)`, value data is a file name | Verified — registry path in the [`AddFontResourceEx` documentation](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-addfontresourceexw); value format observed locally |
| Per-user | `%LOCALAPPDATA%\Microsoft\Windows\Fonts` | `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts` — value data is the full path of the font file | Verified (local observation); Inferred as general Windows behaviour |
| Session only (no file copy) | any path | none — font added with `AddFontResourceEx` for the current session | Verified — `AddFontResourceEx` documentation |

- **Verified** — `AddFontResourceEx` "installs the font only for the current session.
  When the system restarts, the font will not be present. To have the font installed even
  after restarting the system, the font must be listed in the registry."
- **Verified (local)** — a per-user font was present on the research machine:
  `NotoSansKhmer-VariableFont_wdth,wght.ttf`, registered as
  `Noto Sans Khmer Regular (TrueType)` with its full path. This shows that per-user
  installation of a Khmer font works on Windows 11 without elevation (it was installed
  through the normal Windows UI).
- **Inferred** — per-user installation was introduced in Windows 10 version 1809. This is
  reported consistently by non-official sources; the official reference documentation
  reviewed does not describe the folder or the `HKCU` key.
- **Verified** — a font that is registered but stored outside `%WINDIR%\Fonts` "cannot be
  modified, deleted, or replaced as long as it is loaded in any session"
  (`AddFontResourceEx` documentation).

### 3.2 File protection

- **Verified (local)** — `C:\Windows\Fonts\LeelawUI.ttf` (and `segoeui.ttf`, checked for
  comparison) is owned by `NT SERVICE\TrustedInstaller`, has inheritance disabled, and
  grants Administrators, SYSTEM and Users read/execute only. Only `TrustedInstaller` has
  full control.
- **Verified (local)** — the `C:\Windows\Fonts` *directory* grants Administrators
  "Modify", so administrators can add entries to the directory even though they cannot
  overwrite an existing protected file.
- **Inferred** — replacing a system font therefore requires either changing the
  permissions of a Windows-protected file or replacing the directory entry. Both are
  modifications of protected Windows components.
- **Recommendation** — never change ownership or permissions of files in
  `%WINDIR%\Fonts`, and never overwrite them in place.

### 3.3 Loading and notification APIs

| API | Purpose | Label |
| --- | --- | --- |
| `AddFontResourceEx(name, flags, 0)` | Adds a font file to the current session. `FR_PRIVATE` restricts it to the calling process; `FR_NOT_ENUM` hides it from enumeration. | Verified — [AddFontResourceExW](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-addfontresourceexw) |
| `RemoveFontResourceEx(name, flags, 0)` | Removes a font added with the same flags. A font file with outstanding references cannot be replaced until the reference count reaches zero. | Verified — [RemoveFontResourceExW](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-removefontresourceexw) |
| `WM_FONTCHANGE` | Message to broadcast to top-level windows after the font pool changes. | Verified — [WM_FONTCHANGE](https://learn.microsoft.com/en-us/windows/win32/gdi/wm-fontchange) |
| DirectWrite `IDWriteFactory3::GetSystemFontSet`, `IDWriteFactory::GetSystemFontCollection` | Enumerate installed fonts. | Verified — [Custom Font Sets](https://learn.microsoft.com/en-us/windows/win32/directwrite/custom-font-sets-win10) |
| DirectWrite `IDWriteFontSetBuilder` / `AddFontFile` | Build a custom font set from files or memory without installing anything. | Verified — same |
| DirectWrite `IDWriteFactory2::GetSystemFontFallback` | Returns the system font fallback object. | Verified (page located; not read in full) — [reference page](https://learn.microsoft.com/en-us/windows/win32/api/dwrite_2/nf-dwrite_2-idwritefactory2-getsystemfontfallback) |

**Recommendation** — use DirectWrite custom font sets to validate a generated font
inside the tool (load, shape, render to an image) before anything is installed. This
touches no system state.

### 3.4 Rendering pipeline

- **Verified** — Windows has several text stacks: DirectWrite, GDI, Uniscribe, GDI+, WPF,
  RichEdit and others. DirectWrite and GDI have "complete parity in script and language
  support" because Uniscribe's complex-script support was integrated into DirectWrite.
  Source: [Script and font support in Windows](https://learn.microsoft.com/en-us/globalization/fonts-layout/font-support).
- **Verified** — Uniscribe shapes Khmer in three stages: analyse syllables and reorder
  characters, substitute glyphs using OpenType Layout, position glyphs using OpenType
  Layout. Source:
  [Developing OpenType Fonts for Khmer Script](https://learn.microsoft.com/en-us/typography/script-development/khmer).
- **Unknown** — whether GDI and DirectWrite select the same fallback font for every Khmer
  scenario on Windows 11. Test both stacks in Phase 2.

### 3.5 Font cache

- **Inferred** — Windows keeps font caches (the "Windows Font Cache Service" and
  per-framework caches such as the WPF font cache) so that font data does not need to be
  re-read for every process. These are described in community guides, not in the official
  documentation reviewed.
- **Unknown** — the official, supported procedure for refreshing the cache after a font
  change. The original project tells users to restart applications or Windows.
- **Recommendation** — after install or rollback, notify running applications
  (`WM_FONTCHANGE`), tell the user to restart open applications, and offer a sign-out or
  restart if an application still shows the old glyphs. Do not delete cache files or stop
  system services automatically.

## 4. Font fallback, linking and substitution

Source for this section unless stated otherwise:
[Customize font selection with font fallback and font linking](https://learn.microsoft.com/en-us/globalization/fonts-layout/fonts).

### 4.1 Font fallback

- **Verified** — when the selected font does not support a script, the rendering system
  "automatically switch[es] (fall back) to a predefined font that has appropriate glyphs".
  "Each application and each operating system can define its own fallback font for any
  Unicode script range."
- **Verified** — with Uniscribe, an application detects the need for fallback when
  `ScriptShape` returns `E_SCRIPT_NOT_IN_FONT` (complex script not supported by the font)
  or when glyphs map to the missing-glyph index. The application then chooses a fallback
  font. [Using Font Fallback](https://learn.microsoft.com/en-us/windows/win32/intl/using-font-fallback).
- **Verified** — WPF uses composite fonts for fallback; .NET exposes this through the
  `FontFamily` class.
- **Verified** — "platform frameworks don't provide font fallback behavior using
  nonsystem fonts" (stated in the context of the Universal Shaping Engine).
  [Script and font support](https://learn.microsoft.com/en-us/globalization/fonts-layout/font-support).
- **Verified (local)** — the installed Segoe UI (`segoeui.ttf`) maps only 11 of the 114
  Khmer block characters, so Khmer text cannot be rendered from Segoe UI alone.
- **Inferred** — Khmer text in the default UI font therefore relies on fallback, and the
  fallback font is Leelawadee UI, which is the font Microsoft documents for Khmer.
- **Unknown** — where the DirectWrite and GDI system fallback lists are stored and
  whether they can be inspected programmatically. No public, documented configuration
  mechanism was found.

### 4.2 Font linking (GDI)

- **Verified** — font linking "takes priority over font fallback". It links one or more
  fonts to a base font so that linked fonts supply code points missing from the base font.
- **Verified** — configuration: `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\FontLink\SystemLink`.
  Each value name is a base font family name; the data is a list of font files, with
  optional scaling factors such as `MEIRYO.TTC,Meiryo,128,85`.
- **Verified** — "A font later in the chain can only add glyphs to an earlier font; you
  can't override or replace glyphs in the early font."
- **Verified (local)** — no `SystemLink` value on the research machine refers to a Khmer
  font file (searched for `khmer`, `leelaw`, `daunpenh`).
- **Inferred** — font linking cannot replace the Khmer glyphs of Leelawadee UI, because
  Leelawadee UI already contains them. Editing `SystemLink` is a change to a
  machine-wide GDI setting and is not needed for this project.

### 4.3 Font substitution

- **Verified** — "Windows font substitution should be considered a last resort approach."
  It is set with entries under
  `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\FontSubstitutes`, for example
  `Helvetica` → `Arial`.
- **Verified (local)** — no `FontSubstitutes` entry on the research machine mentions a
  Khmer font.
- **Unknown** — whether DirectWrite-based applications honour `FontSubstitutes` for
  named-family lookups on Windows 11.

### 4.4 Documented versus unsupported mechanisms

| Mechanism | Documented by Microsoft | Effect on existing Khmer glyphs of a system font | Project position |
| --- | --- | --- | --- |
| Install an additional font (user or all users) | Yes (Explorer, Settings) | None — adds a new family | **Recommended** core mechanism |
| DirectWrite custom font set / `AddFontResourceEx` private font | Yes | None — application-scoped | Use for validation and preview |
| Font linking (`FontLink\SystemLink`) | Yes (described as GDI mechanism) | None — only adds missing code points | Not used |
| Font substitution (`FontSubstitutes`) | Yes ("last resort") | Replaces a font *name* with another font; effect on default UI selection unknown | Not used by default; investigate in Phase 2 only if a supported use is found |
| Editing undocumented fallback configuration | No | Unknown | Not used |
| Replacing a system font file under its own name | No | Replaces the font everywhere | Unsupported legacy technique; see `compatibility.md` |
| Taking ownership of files in `%WINDIR%\Fonts` | No | — | Never |

## 5. Khmer Unicode and OpenType

### 5.1 The Khmer Unicode block

- **Verified** — `Blocks.txt`: `1780..17FF; Khmer` and `19E0..19FF; Khmer Symbols`.
- **Verified** — the Unicode Character Database version current at the time of research
  is 18.0.0.
- **Verified** — the block has 114 assigned characters. Ranges and categories
  (from `Scripts.txt` and `UnicodeData.txt`):

| Range | Content | General category | Count |
| --- | --- | --- | --- |
| `U+1780–17A2` | Consonants (KA … QA) | Letters | 35 |
| `U+17A3–17B3` | Independent vowels | Letters | 17 |
| `U+17B4–17B5` | Inherent vowels AQ, AA (discouraged) | Non-spacing marks | 2 |
| `U+17B6–17C5` | Dependent vowel signs (AA, I, II, Y, YY, U, UU, UA, OE, YA, IE, E, AE, AI, OO, AU …) | Spacing and non-spacing marks | 16 |
| `U+17C6–17D3`, `U+17DD` | Signs: NIKAHIT, REAHMUK, YUUKALEAPINTU, MUUSIKATOAN, TRIISAP, BANTOC, ROBAT, TOANDAKHIAT, KAKABAT, AHSDA, SAMYOK SANNYA, VIRIAM, COENG, BATHAMASAT, ATTHACAN | Marks | 15 |
| `U+17D4–17DA`, `U+17DC` | Punctuation and signs (KHAN … KOOMUUT, AVAKRAHASANYA) | Punctuation, letter | 8 |
| `U+17DB` | Currency symbol RIEL | Currency | 1 |
| `U+17E0–17E9` | Digits zero to nine | Decimal numbers | 10 |
| `U+17F0–17F9` | Numerical symbols LEK ATTAK | Other numbers | 10 |

- **Verified** — the shaping reference lists `U+17A3` and `U+17A4` as deprecated and
  `U+17B4`, `U+17B5`, `U+17D8` as discouraged. [OpenType Shaping Documents: Khmer](https://fontspec.org/opentype-shaping/opentype-shaping-khmer.html).

### 5.2 Khmer writing units

- **Verified** — every consonant carries an inherent vowel. A syllable may add one
  dependent vowel, up to two subscript consonants, register shifters and signs.
- **Verified** — canonical order of a consonant-based syllable (Microsoft):
  `Cons + {COENG + (Cons | IndV)} + [PreV | BlwV] + [RegShift] + [AbvV] + {AbvS} + [PstV] + [PstS]`.
- **Verified** — `U+17D2 KHMER SIGN COENG` is a control character that is never rendered;
  it turns the following consonant into its subscript (coeng) form. Subscripts have
  three placement types: below the base, with a spacing "arm" on the left (coeng RO,
  reordered before the base), and with a spacing "arm" on the right.
- **Verified** — five dependent vowels (`U+17BE`, `U+17BF`, `U+17C0`, `U+17C4`, `U+17C5`)
  have two visual parts; the shaping engine prepends a pre-base part shaped like `U+17C1`
  to the syllable.
- **Verified** — register shifters `U+17C9 MUUSIKATOAN` and `U+17CA TRIISAP` may change to
  a below-base form when an above-base vowel follows; a zero-width non-joiner (`U+200C`)
  prevents this.
- **Verified** — invalid sequences (more than one vowel, more than two subscripts, wrong
  subscript order) are rendered on a dotted circle (`U+25CC`). A Khmer font should contain
  `U+25CC`, `U+200B`, `U+200C` and `U+200D`.
  Sources: [Developing OpenType Fonts for Khmer Script](https://learn.microsoft.com/en-us/typography/script-development/khmer).

### 5.3 Character mapping (`cmap`)

- **Verified** — the `cmap` table maps a character code to a single default glyph.
  Ligatures and context-dependent forms are not reachable through `cmap`; they are
  produced by GSUB. [OpenType specification: GSUB](https://learn.microsoft.com/en-us/typography/opentype/spec/gsub).
- **Verified** — subscript forms, the split parts of vowels and contextual ligatures
  therefore exist as glyphs that have no code point of their own.
- **Inferred** — a character-coverage count (as in section 2.3) proves that a font can
  display isolated Khmer characters, but says nothing about whether syllables are shaped
  correctly.

### 5.4 GSUB: glyph substitution

- **Verified** — GSUB lookup types: 1 single, 2 multiple, 3 alternate, 4 ligature,
  5 contextual, 6 chained contextual, 7 extension, 8 reverse chained contextual.
- **Verified** — Khmer features and the fixed order in which the Uniscribe Khmer shaper
  applies them (Microsoft):

| Feature | Name | Purpose | Lookup type used |
| --- | --- | --- | --- |
| `pref` | Pre-base forms | Pre-base form of a consonant in conjuncts (coeng RO) | 4 — ligature |
| `blwf` | Below-base forms | Subscript forms of consonants; below-base register shifter | 4 — ligature |
| `abvf` | Above-base forms | Above-base part of split vowels, ROBAT | 1 — single |
| `pstf` | Post-base forms | Post-base ligatures (second part of split vowels) | 4 — ligature |
| `pres`, `blws`, `abvs`, `psts` | Typographical substitutions | Contextually correct variants around the base | Not specified in the Microsoft guide |
| `clig` | Contextual ligatures | Ligatures required for correctness | 8 — chained contextual |

- **Verified** — the script tag is `khmr` and the language system tag is `KHM ` (Khmer)
  with `dflt` recommended as the default language system.
- **Verified** — the OpenType shaping reference gives a broader model that also applies
  `locl`, `ccmp`, `cfar`, `calt` and `liga`, and notes that Microsoft Uniscribe does not
  apply the `kern` feature.

### 5.5 GPOS: glyph positioning

- **Verified** — GPOS lookup types: 1 single adjustment, 2 pair adjustment, 3 cursive
  attachment, 4 mark-to-base, 5 mark-to-ligature, 6 mark-to-mark, 7 contextual,
  8 chained contextual, 9 extension. [OpenType specification: GPOS](https://learn.microsoft.com/en-us/typography/opentype/spec/gpos).
- **Verified** — Khmer positioning features (Microsoft):

| Feature | Purpose | Typical lookup types |
| --- | --- | --- |
| `dist` | Distances between glyphs (for example between subscripts and the base) | pair adjustment (2) |
| `blwm` | Position below-base marks and forms on the base | Chaining-context lookup that triggers mark attachments; the Microsoft guide cites lookup types 4 and 5 |
| `abvm` | Position above-base marks on the base | Chaining-context lookup that triggers mark attachments; the Microsoft guide cites lookup types 4 and 5 |
| `mkmk` | Position marks relative to other marks | Mark-to-mark (6) |

- **Verified** — mark-to-base attachment aligns an anchor point on the mark with an
  anchor point on the base for the mark's class. Anchor coordinates are stored in font
  units and refer to points on the outlines.
- **Inferred** — if a glyph outline is scaled or replaced, every anchor that refers to
  its geometry must be scaled or recomputed too, or marks will float away from their
  base.

### 5.6 Why copying glyph outlines alone is insufficient

| # | Reason | Label |
| --- | --- | --- |
| 1 | Khmer glyphs for subscripts and split vowels have no code points; they are reached only through GSUB lookups that reference glyph IDs. | Verified (specification) |
| 2 | The shaping engine reorders characters and expects specific features, in a specific order, under the `khmr` script. A font without those features renders unshaped, incorrect Khmer even if every outline is present. | Verified (Microsoft Khmer guide) |
| 3 | Marks are placed by GPOS anchors. Outlines copied without anchors and mark classes (in `GDEF`) will collide with or detach from their base. | Verified (specification) |
| 4 | GSUB and GPOS refer to glyphs by numeric ID and by glyph order. Inserting or replacing glyphs in another font invalidates every reference unless the tables are rebuilt. | Verified (specification); Inferred for the practical effect |
| 5 | Advance widths, side bearings, ascent and descent (`hmtx`, `OS/2`, `head`) must match the outlines, or spacing and line height are wrong. | Inferred |
| 6 | A font is licensed as a whole. Outlines from one font combined with layout data from another produce a derivative that must satisfy both licenses. | Inferred |

**Conclusion (Inferred)** — the only reliable way to move Khmer from one font to another
is to keep the font's own Khmer glyph set, glyph order, `GSUB`, `GPOS` and `GDEF` together,
which is what a subsetting or instancing operation on a complete font does.

## 6. Safe installation and removal

### 6.1 Supported installation methods

| Method | Scope | Elevation | Label |
| --- | --- | --- | --- |
| Explorer: right-click font file → **Install** | Current user | No | Verified — [Manage Fonts in Windows](https://support.microsoft.com/en-us/windows/experience/personalization/manage-fonts-in-windows) |
| Explorer: right-click font file → **Install for all users** | All users | Yes | Verified — same |
| Settings > Personalization > Fonts: drag and drop or browse | Depends on the option chosen | — | Inferred (the page exists; details not read in the source) |
| Microsoft Store | — | No | Verified — same source (not relevant to custom fonts) |
| Copy file to the font directory + registry value + `AddFontResourceEx` | User or system | System: yes | Inferred — this mirrors what Windows itself records; the combination is not documented as a supported procedure |
| `AddFontResourceEx` with `FR_PRIVATE` | Current process, current session | No | Verified — API documentation; not an installation |
| DirectWrite custom font set | Current application | No | Verified — DirectWrite documentation; not an installation |

### 6.2 Uninstallation

- **Verified** — Settings > Personalization > Fonts → font → **Uninstall**.
- **Verified** — per-user fonts can be uninstalled by the user who installed them; the
  file and the `HKCU` registration are removed together. (Inferred from the observed
  registration model.)
- **Recommendation** — uninstall only fonts the tool installed, identified by the SHA-256
  recorded in the tool's manifest, and verify afterwards that both the file and the
  registry value are gone.

### 6.3 Backup and restore

- **Recommendation** — before any change, write a manifest containing: font family and
  style, file path, SHA-256, registry hive/key/value name, and whether the font was
  present before the tool ran.
- **Recommendation** — the only system fonts the tool should copy are those it is asked to
  back up, copied to the tool's own data folder with their hashes recorded. Backups are
  for restoration, never as a source of outlines or names for redistribution.

### 6.4 Font cache considerations

- See section 3.5. **Recommendation** — treat "restart applications" as a normal last
  step and never delete cache files automatically.

### 6.5 What this project must not do

- **Recommendation** — do not overwrite, rename, delete or take ownership of files in
  `%WINDIR%\Fonts`.
- **Recommendation** — do not write to `FontLink\SystemLink` or `FontSubstitutes`.
- **Recommendation** — do not register a custom font under the family name of a Windows
  font.

## 7. Risks and recovery (summary)

| Risk | Typical cause | First recovery step |
| --- | --- | --- |
| Broken font file | Interrupted generation, unsupported outline format | Uninstall the custom font using the tool's rollback |
| Incorrect Khmer shaping | Font lacks required `khmr` features or was assembled from mixed parts | Uninstall; regenerate from a complete source font |
| Missing glyphs (tofu) | Source font does not cover all 114 Khmer characters | Choose a font with complete coverage; validate before installing |
| Wrong mark positions | Outlines changed without matching GPOS anchors | Regenerate; do not scale outlines by hand |
| Old glyphs still shown | Application kept the font loaded | Restart the application; sign out if needed |

The full risk register, including the risks of the original project's technique, is in
[`compatibility.md`, section 4](compatibility.md#4-compatibility-risks-and-mitigations).

## 8. References

- [Font List Windows 11](https://learn.microsoft.com/en-us/typography/fonts/windows_11_font_list)
- [How to add fonts missing after upgrading Windows](https://learn.microsoft.com/en-us/windows/deployment/windows-missing-fonts)
- [Script and font support in Windows](https://learn.microsoft.com/en-us/globalization/fonts-layout/font-support)
- [Customize font selection with font fallback and font linking](https://learn.microsoft.com/en-us/globalization/fonts-layout/fonts)
- [International fonts](https://learn.microsoft.com/en-us/windows/apps/design/globalizing/loc-international-fonts)
- [Khmer UI font family](https://learn.microsoft.com/en-us/typography/font-list/khmer-ui) · [Leelawadee UI font family](https://learn.microsoft.com/en-us/typography/font-list/leelawadee-ui)
- [Developing OpenType Fonts for Khmer Script](https://learn.microsoft.com/en-us/typography/script-development/khmer)
- [OpenType specification: GSUB](https://learn.microsoft.com/en-us/typography/opentype/spec/gsub) · [GPOS](https://learn.microsoft.com/en-us/typography/opentype/spec/gpos)
- [AddFontResourceExW](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-addfontresourceexw) · [RemoveFontResourceExW](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-removefontresourceexw) · [WM_FONTCHANGE](https://learn.microsoft.com/en-us/windows/win32/gdi/wm-fontchange)
- [Custom Font Sets](https://learn.microsoft.com/en-us/windows/win32/directwrite/custom-font-sets-win10) · [Using Font Fallback](https://learn.microsoft.com/en-us/windows/win32/intl/using-font-fallback)
- [Unicode Character Database](https://www.unicode.org/Public/UCD/latest/ucd/) · [Khmer code chart](https://www.unicode.org/charts/PDF/U1780.pdf)
- [OpenType Shaping Documents: Khmer](https://fontspec.org/opentype-shaping/opentype-shaping-khmer.html)
