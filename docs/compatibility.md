# Compatibility: Windows 10 vs Windows 11, Original Project Analysis, Risks and Recommendations

**Project:** Khmer-System-Fonts-Win11 — Phase 1 research
**Date:** 2026-12-09

Evidence labels: **Verified** (official source, original project source, or read-only
observation on the research machine), **Inferred**, **Unknown**. Recommendations are
marked **Recommendation**. The research machine was Windows 11 Home Single Language,
build 26300.

---

## 1. Scope

This document answers three questions:

1. How does the original project (`fidele007/Khmer-System-Fonts-Win10`) work, and which
   of its techniques can be reused?
2. What is actually different between Windows 10 and Windows 11 for Khmer fonts?
3. What should the new project do, and what must be investigated before implementation?

## 2. Original project analysis

Analysed at commit `2bf1687b487ed124b70e6924152b654cb21180b6` (`master`, last pushed
2026-08-26). Repository: <https://github.com/fidele007/Khmer-System-Fonts-Win10>.

### 2.1 Repository layout

| Path | Content | Label |
| --- | --- | --- |
| `README.md` | Project description and manual install / uninstall instructions | Verified (source) |
| `tools/replace_khmer_font.py` | Python converter (fontTools), about 200 lines, added 2026-08-26 | Verified (source) |
| `tools/README.md` | End-user guide for the converter | Verified (source) |
| `backup/Build 1809/` | `KhmerUI.ttf`, `KhmerUIb.ttf`, `LeelUIsl.ttf`, `LeelaUIb.ttf`, `LeelawUI.ttf` | Verified (tree listing) |
| `backup/Build 1903/` | the same five files plus `LEELAWAD.TTF`, `LEELAWDB.TTF` | Verified (tree listing) |
| `backup/Restore_KhmerUI.reg` | Registry file that points the `Khmer UI` entries back to the Microsoft file names | Verified (source) |
| `dist/` | Three ZIP packages: `Khmer_System_Fonts_Hanuman_v0.3.zip`, `_v0.3.1.zip`, `_v0.3.2.zip` | Verified (tree listing) |
| `var/` | Work files per version, including Hanuman fonts, `daunpenh.ttf` and `Replace_KhmerUI.reg` | Verified (tree listing) |
| `LICENSE` | SIL Open Font License text with the copyright and reserved-name placeholders left unfilled | Verified (source) |

- **Verified (tree listing)** — the five Khmer-related files in `Build 1809` and
  `Build 1903` have identical Git blob identifiers, so those font files did not change
  between those two builds.
- **Verified (source)** — `var/v0.3.1/Replace_KhmerUI.reg` sets
  `"KhmerUI (TrueType)"="Hanuman Version 2.00.ttf"` and
  `"KhmerUIb (TrueType)"="Hanuman Bold Version 2.00.ttf"` under
  `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts`.
  `backup/Restore_KhmerUI.reg` sets the same values back to `KhmerUI.ttf` and `KhmerUIb.ttf`.
  The registry approach was used up to v0.3.1; v0.3.2 uses renamed font files instead
  (**Inferred** from the folder layout and the package contents).
- **Verified (package)** — release 0.3.2 contains five files and no readme or registry
  file: `KhmerUI.ttf`, `KhmerUI-Bold.ttf`, `LeelawadeeUI.ttf`,
  `LeelawadeeUI-Semilight.ttf`, `LeelawadeeUI-Bold.ttf`.
  The release note says: "Hanuman as system Khmer fonts compatible up to Windows 10
  Build 1809".

### 2.2 Installation and restoration approach (README)

- **Verified (source)** — install: get a package, unzip, select all fonts, right-click,
  choose **Install for all users**, replace the existing fonts, restart the computer.
- **Verified (source)** — uninstall: "Install and overwrite all fonts in `backup`
  directory".
- **Verified (source)** — the README instructs users to copy the installed fonts from
  `%WINDIR%\Fonts` to a working directory and not to edit the installed files directly.
- **Inferred** — the approach replaces protected Windows font files with files that keep
  the original names. There is no automated backup of the user's own files, no record of
  what was replaced, and no rollback other than manually installing the repository's
  copies, which were taken from specific Windows 10 builds.

### 2.3 Release package metadata

Read from the v0.3.2 package with the Windows font metadata API (nothing installed):

| File | Family name in file | Face | Version string | Copyright string in file | Glyphs | Khmer characters |
| --- | --- | --- | --- | --- | --- | --- |
| `KhmerUI.ttf` | Khmer UI | Regular | Version 2.00 August 13, 2011 | Copyright by Danh Hong, 2011. | 401 | 100 |
| `KhmerUI-Bold.ttf` | Khmer UI | Bold | Version 2.00 August 14, 2011 | Copyright by Danh Hong, 2011. | 401 | 100 |
| `LeelawadeeUI.ttf` | Leelawadee UI | Regular | Version 1.00 | © 2013 Microsoft Corporation. All Rights Reserved. | 401 | 100 |
| `LeelawadeeUI-Semilight.ttf` | Leelawadee UI Semilight | Regular | Version 1.00 | © 2013 Microsoft Corporation. All Rights Reserved. | 401 | 100 |
| `LeelawadeeUI-Bold.ttf` | Leelawadee UI | Bold | Version 1.00 | © 2013 Microsoft Corporation. All Rights Reserved. | 401 | 100 |

- **Verified (package)** — the files report the Windows family names. The two `Khmer UI`
  files carry the Hanuman author's copyright and version, so they are the Hanuman font
  renamed to `Khmer UI`.
- **Verified (package)** — the three `Leelawadee UI` files have the same glyph count and
  Khmer coverage as the Hanuman files (401 / 100), and the Khmer coverage is lower than
  the 114 characters that the real Leelawadee UI maps on the research machine.
- **Inferred** — the `Leelawadee UI` files are also built on Hanuman's glyph set with the
  Microsoft name and copyright strings carried over.
- **Verified (package)** — none of the five files contains a license description string.

### 2.4 Font conversion implementation (`tools/replace_khmer_font.py`)

**Verified (source)** — `process_pair` performs these steps for each
`--pair INPUT REPLACEMENT OUTPUT`:

1. Loads the system font (`input`) and the replacement font.
2. Calls `copy_non_khmer_outlines`: for every code point that is not Khmer and exists in
   both fonts, copies the system font's glyph outline and horizontal metrics into the
   replacement font, scaled by the ratio of the units per em.
3. Calls `enlarge_khmer`: optionally scales Khmer glyphs and their positioning by
   `--scale`.
4. Replaces the replacement font's `name` table with a copy of the system font's `name`
   table.
5. Saves the replacement font as the output file.

Everything not explicitly copied comes from the replacement font: outlines, glyph order,
`cmap`, `hmtx`, `GSUB`, `GPOS`, `GDEF`, `OS/2`, `head`, `post` and any other tables.

### 2.5 Font metadata handling

| Aspect | Behaviour in the script | Assessment |
| --- | --- | --- |
| Family and style names | Entire `name` table copied from the system font, including localized names | **Verified (source).** The output is presented to Windows as the Microsoft font. |
| Version and copyright strings | Copied with the `name` table | **Verified (source).** The output claims the system font's version and copyright. |
| `OS/2`, `head`, `post`, `meta` | Kept from the replacement font | **Verified (source).** Metrics, embedding permission flags and script-designation tags describe the replacement font, not the names shown to the user. |
| Table checksums | Recalculated by fontTools when saving | **Inferred** (fontTools default behaviour). |

### 2.6 Glyph replacement logic

| Aspect | Behaviour in the script | Assessment |
| --- | --- | --- |
| Structural base | The replacement font is the base; its Khmer glyph set, glyph order and layout tables stay together | **Verified (source).** This is the correct core idea. |
| Khmer identification | Code points in `U+1780–17FF` and `U+19E0–19FF` | **Verified (source).** The supporting characters `U+25CC`, `U+200B`, `U+200C`, `U+200D` are not treated as Khmer. |
| Non-Khmer outlines | Copied from the system font by code point, **simple glyphs only** | **Verified (source).** Composite glyphs are skipped, so accented characters keep the replacement font's design while base letters come from the system font. |
| Code points missing in the replacement | Silently skipped | **Verified (source).** A rebuilt Leelawadee UI would lose every script the replacement font does not cover. |
| Outline scaling | Coordinates and advance widths scaled by units-per-em ratio | **Verified (source).** |
| Outline instructions | Copied unchanged with the glyph | **Inferred.** Hinting programs are not rescaled and may not match the new coordinate grid. |
| Variable fonts | Not handled | **Verified (source).** The script requires a `glyf` table and performs no instancing. |

### 2.7 Font scaling logic

| Aspect | Behaviour in the script | Assessment |
| --- | --- | --- |
| Glyph selection | Khmer closure computed with the fontTools subsetter, so glyphs produced by GSUB (subscripts, ligatures) are included | **Verified (source).** Correct idea. |
| API used | `subset.Subsetter()._closure_glyphs` — a private (underscore) method | **Verified (source).** May break on fontTools updates. |
| Outlines and advances | Scaled by the factor; composite offsets and matrix scaled | **Verified (source).** |
| Positioning | Scales `XPlacement`, `YPlacement`, `XAdvance`, `YAdvance` and anchor `x`/`y` in lookups attached to features `abvm`, `blwm`, `mark`, `mkmk` | **Verified (source).** The `dist` and `kern` features are not scaled. |
| Vertical metrics | Not adjusted | **Inferred.** Enlarged glyphs can exceed the ascent and descent recorded in the font. |

- **Inferred** — Khmer fonts that position subscripts with the `dist` feature would be
  misaligned after scaling, because those values are not scaled. This must be tested per
  source font in Phase 2.

### 2.8 Evidence about Windows 11

- **Verified (repository)** — issue #3 (2024-07-30) contains a user report that the
  instructions "works great, change system font for both Window 10 and Window 11". It has
  no maintainer reply and no build number.
- **Verified (repository)** — nothing in the README, the converter guide or the release
  notes states Windows 11 support. The repository topic is `windows-10`.
- **Unknown** — behaviour on current Windows 11 builds, after Windows updates, and with
  per-user profiles. One user report is not evidence of compatibility.

### 2.9 Licensing observations (factual notes, not legal advice)

- **Verified (local)** — the installed Leelawadee UI carries a license string that
  prohibits use other than as permitted by the Microsoft product terms.
- **Verified (source)** — the repository publishes copies of Microsoft font files in
  `backup/` and release files that carry Microsoft family names and copyright strings.
- **Verified (source)** — the repository's `LICENSE` file is an unmodified OFL template
  with placeholders.
- **Inferred** — a new project that copies Microsoft `name` tables or outlines into
  distributable fonts would inherit the same licensing exposure. Using openly licensed
  source fonts under their own (renamed) family avoids it.

### 2.10 Reuse versus redesign

| Technique from the original project | Decision | Reason |
| --- | --- | --- |
| Pure converter: reads copies, writes a new file, never touches the system | **Reuse** | Clean separation of font engineering from system changes |
| Replacement font as structural base, keeping GSUB/GPOS/GDEF together with glyphs | **Reuse** | The only way to keep Khmer shaping consistent |
| Keep every glyph reachable through GSUB (closure) | **Reuse the idea** | Correct in principle. Phase 2 review found that fontTools has no public closure method (`Subsetter._closure_glyphs` is private), so closure is only obtained indirectly by running the subsetter. The default workflow of the new project avoids closure altogether by keeping fonts whole; see `technical-decisions.md` |
| Units-per-em-aware coordinate scaling | **Reuse** | Needed when outlines come from fonts with different grids |
| Command-line design with repeatable pairs and validated scale | **Reuse** | Simple and testable |
| Per-build backups of original fonts | **Reuse the idea, change the practice** | Back up the user's own files locally with hashes; do not redistribute Microsoft fonts |
| Copying the system font's `name` table | **Redesign** | Presents a derivative as a Microsoft font; licensing and support risk |
| Copying non-Khmer outlines from the system font | **Redesign** | Licensing, composite-glyph gaps, loss of Thai/Lao coverage |
| Enlarging Khmer glyphs by a factor | **Redesign or drop** | `dist`/`kern` and vertical metrics are not handled; prefer a source font designed at the right size |
| Manual "Install for all users" over existing fonts | **Redesign** | Replaces protected system files with no manifest or rollback |
| Registry files (`.reg`) to redirect font entries | **Drop** | Direct registry edits of Windows font registration; superseded even in the original project |

## 3. Windows 10 vs Windows 11

### 3.1 Verified similarities

| Aspect | Evidence |
| --- | --- |
| Khmer fonts included by default | Both font lists include Leelawadee UI (Regular, Semilight, Bold), listed at version 5.05 |
| Khmer fonts in optional features | Both lists contain "Khmer Supplemental Fonts": DaunPenh, Khmer UI, Khmer UI Bold, MoolBoran |
| UI font for Khmer | Leelawadee UI since Windows 8.1, therefore the same in both |
| Fallback, linking and substitution | Documented without distinction between the two versions |
| Font APIs | `AddFontResourceEx`, `RemoveFontResourceEx`, `WM_FONTCHANGE`, DirectWrite custom font sets — minimum versions are older than both systems |
| Optional features and languages | Microsoft documents the same feature for both, with different menu paths |

### 3.2 Verified differences

| Aspect | Windows 10 | Windows 11 | Relevance |
| --- | --- | --- | --- |
| System UI font | Segoe UI | Segoe UI Variable added | None for Khmer fonts |
| Icon font | Segoe MDL2 Assets | Segoe Fluent Icons added | None |
| Settings path for optional features | System > Optional features (Apps > Apps & features on older versions) | System > Optional features (Apps on some versions) | User documentation only |
| Settings path for fonts | — | Personalization > Fonts | User documentation only |

### 3.3 Not verified

| Question | Status |
| --- | --- |
| Do Windows 11 cumulative updates overwrite or conflict with replaced system fonts? | **Unknown** |
| Does Explorer on Windows 11 handle "Install for all users" over an existing system font exactly as on Windows 10? | **Unknown** |
| Are file permissions on Windows 10 font files identical to those observed on Windows 11? | **Inferred** — same protection model expected; observed only on Windows 11 |
| Do system file integrity tools restore replaced fonts? | **Unknown** |
| Is per-user font installation available on Windows 10 before version 1809? | **Inferred** — no; introduced with 1809 according to non-official sources |

- **Verified (local)** — the installed Leelawadee UI is version 6.00 on the research
  machine, while both font lists document 5.05. **Inferred** — Windows updates change
  font files over time, so a tool must never assume a fixed version or file hash.

### 3.4 Compatibility assessment of the original technique on Windows 11

- **Inferred** — the technique can work on Windows 11 in principle, because the fonts,
  registration model and Khmer UI font are the same as in Windows 10, and one user
  reports success.
- **Inferred** — it carries the same risks on both systems: protected files are replaced,
  the UI Khmer font depends on the name `Leelawadee UI`, and updates may change the
  original files.
- **Unknown** — reliability across Windows 11 builds. The new project must not claim
  Windows 11 compatibility for same-name replacement until it is tested in a virtual
  machine on the target builds.

## 4. Compatibility risks and mitigations

| # | Risk | Affected area | Likelihood / impact | Mitigation (**Recommendation**) |
| --- | --- | --- | --- | --- |
| R1 | Broken font file (truncated, invalid tables) | Any install | Medium / high — font is rejected or renders wrongly | Validate with fontTools (`TTFont` reload, table checks) and with a real shaping engine before installing; never install a file that fails validation |
| R2 | Incorrect Khmer shaping | Fonts assembled from mixed parts, or missing `khmr` features | Medium / high — text unreadable | Use complete source fonts; verify shaping results against the unmodified source font |
| R3 | Missing glyphs (tofu) | Source font lacks some of the 114 Khmer characters or the dotted circle | Medium / medium | Check coverage of all assigned Khmer characters, `U+25CC`, `U+200B/C/D`; warn before installing |
| R4 | Loss of Thai, Lao or Buginese coverage | Rebuilding Leelawadee UI from a font without those scripts | High if attempted / high | Do not rebuild Windows fonts; install a separate family instead |
| R5 | Wrong mark positions after scaling | Manual outline scaling without all GPOS values | Medium / medium | Do not scale by default; if scaling is offered, scale every positioning value and re-verify |
| R6 | Font substitution problems | Two fonts with the same family name, or per-user font shadowing a system font | Medium / medium | Use a unique family name; detect existing registrations before installing |
| R7 | Windows UI rendering problems | Replacing a system font that Windows components rely on | Low if nothing is replaced / high | Never replace system fonts in the default mode |
| R8 | Stale font cache | Application keeps the old font loaded | High / low | Broadcast `WM_FONTCHANGE`; ask the user to restart applications or sign out |
| R9 | Update interference | Windows Update replaces or repairs system font files | Unknown for replaced fonts; none for added fonts | Install as a separate family so updates do not compete |
| R10 | No rollback | Original technique keeps no record of what changed | High / high | Write a manifest before every change and provide one-command rollback |
| R11 | Privilege misuse | Tool runs elevated for everything | Medium / high | Per-user default; elevate only for an explicit all-users install |
| R12 | Licensing of derivatives | Distributing fonts with Microsoft names or outlines | — / high | Use openly licensed sources under a new family name; keep license notices |
| R13 | Variable font incompatibility | GDI-based applications may not handle variable fonts | Unknown / medium | Generate static instances and verify them in both DirectWrite and GDI |

### Recovery and rollback strategy (**Recommendation**)

1. Every change is recorded in a manifest (file path, SHA-256, registry value name and
   hive, timestamp).
2. Rollback removes exactly the files and registry values listed in the manifest and then
   verifies that they are gone.
3. Backups of original files are kept in the tool's own data folder and are only ever
   restored by explicit user request.
4. If the tool never replaces a system font, the worst case is a custom font that a user
   removes from Settings > Personalization > Fonts.

## 5. Recommendations

### 5.1 Recommended project architecture

**Recommendation** — four layers, with system changes isolated in one small script
module:

| Layer | Language | Responsibility | Touches the system? |
| --- | --- | --- | --- |
| `fontlib` | Python | Inspect a font (coverage, features, names, version); create a static instance from a variable font; assign a new family name; keep license records; write a build report | No |
| `verify` | Python | Shape Khmer test strings with a real engine and compare with the source font; render preview images; reject fonts that fail | No (DirectWrite custom font sets or in-memory loading only) |
| `system` | PowerShell module | Inventory fonts and registrations; query optional features; back up; install per-user or all users; uninstall; rollback; emit JSON results | Yes — only here |
| `cli` | Python | Orchestrates the layers; dry-run by default; explicit confirmation before any change | Only through `system` |

Design rules (**Recommendation**):

- Default operation is **dry-run**: show what would be produced and installed.
- Default installation is **per-user**; all-users installation is an explicit, elevated
  option.
- Custom fonts always get a **new, unique family name**. Windows font names are never
  reused.
- No `.reg` files, no edits to `FontLink\SystemLink` or `FontSubstitutes`, no permission
  changes, no overwriting of files in `%WINDIR%\Fonts`.
- Same-name replacement of Windows fonts is **not** part of the default product. If it is
  ever offered, it must be a separate, opt-in legacy mode with its own warning, backup and
  rollback, added only after the Phase 2 investigation and a licensing review.

### 5.2 Recommended Python libraries

| Library | Use | Label |
| --- | --- | --- |
| [fontTools](https://fonttools.readthedocs.io/en/latest/) (`ttLib`, `subset`, `varLib.instancer`, `ttx`) | Reading and writing fonts, glyph closure through public APIs, static instancing, renaming, validation | Verified — MIT licence; requires Python 3.11 or later |
| [uharfbuzz](https://github.com/harfbuzz/uharfbuzz) | Shaping Khmer test strings with HarfBuzz to compare fonts and detect missing glyphs | Verified as the official HarfBuzz Python binding; not evaluated in code |
| Pillow | Rendering preview images for the user | Not reviewed in this research; optional |
| pytest | Unit tests for the pure layers | Not reviewed in this research |

Not recommended: writing to the registry or font directory from Python. Keep those
operations in PowerShell so they are few, readable and auditable.

### 5.3 Recommended PowerShell responsibilities

| Task | Notes |
| --- | --- |
| Detect Windows version and build | Record in the manifest |
| Inventory Khmer fonts | Case-insensitive scan of `%WINDIR%\Fonts` and the per-user folder; read `HKLM` and `HKCU` font registrations |
| Query optional features | `Get-WindowsCapability -Online` (elevation required; confirm the capability name first) |
| Back up | Copy the user's existing font files to the tool's data folder; record SHA-256 |
| Install (per-user) | Preferred: invoke the same shell "Install" action that Explorer uses. Alternative: copy to `%LOCALAPPDATA%\Microsoft\Windows\Fonts`, add the `HKCU` registration, call `AddFontResourceEx`, broadcast `WM_FONTCHANGE`. Both variants must be tested in Phase 2. |
| Install (all users) | Elevated only; invoke the shell "Install for all users" action; refuse if a font with the same family name is already registered |
| Uninstall / rollback | Remove only entries present in the manifest; verify removal |
| Report | Return structured JSON to the Python CLI; write a log |
| Restart hint | Tell the user to restart applications; never stop services or delete cache files automatically |

### 5.4 Phase 2 investigation tasks (before any implementation decision)

These tasks are now tracked as investigations I1 to I10 in
[`development-roadmap.md`, section 2](development-roadmap.md).

1. Set up virtual machines for Windows 11 (current stable build) and Windows 10 22H2;
   record builds, font versions and file hashes.
2. Install Python 3.11+ and fontTools; dump the `GSUB`, `GPOS`, `GDEF`, `cmap` and `name`
   tables of Leelawadee UI, Khmer UI, DaunPenh, MoolBoran and candidate source fonts.
3. Confirm the capability name and the state of "Khmer Supplemental Fonts" with
   `Get-WindowsCapability -Online -Name 'Language.Fonts.*'` on an elevated session.
4. Test per-user installation of a renamed Khmer font: GDI and DirectWrite applications,
   sign-out and restart behaviour, uninstall from Settings.
5. Test the shell "Install" and "Install for all users" actions from PowerShell and
   define which one the tool will call.
6. Observe, in a virtual machine only, what Explorer does to an existing system font file
   during a same-name replacement, and whether a cumulative update changes it afterwards.
   This is investigative work, not a product feature.
7. Compare Uniscribe/DirectWrite and HarfBuzz shaping of a set of Khmer test strings, and
   build the regression corpus (include subscripts of all three types, split vowels,
   register shifters with and without `U+200C`, two subscripts, invalid sequences).
8. Measure the rendering size of candidate source fonts (for example Noto Sans Khmer) next
   to Latin text to decide whether any scaling is needed at all.
9. Test static instancing of Noto Sans Khmer (a variable font is installed per-user on
   the research machine) and its behaviour in GDI-based applications.
10. Decide, with the project owner and a licensing reviewer, whether a same-name
    replacement mode will exist. The default recommendation is that it will not.

### 5.5 Suggested Khmer test strings

Code points only; have a native Khmer reader confirm the examples before they are used
in tests.

| Purpose | Characters | Code points |
| --- | --- | --- |
| Single consonant | ក | `U+1780` |
| Subscript consonant | ខ្មែរ | `U+1781 U+17D2 U+1798 U+17C4 U+179A` |
| Split vowel and subscript | សួស្តី | `U+179F U+17BE U+179F U+17D2 U+178F U+17B8` |
| Invalid mark (dotted circle) | `U+25CC U+17BB` | — |

## 6. References

- [Original repository](https://github.com/fidele007/Khmer-System-Fonts-Win10) · [converter source](https://github.com/fidele007/Khmer-System-Fonts-Win10/blob/master/tools/replace_khmer_font.py) · [release 0.3.2](https://github.com/fidele007/Khmer-System-Fonts-Win10/releases/tag/0.3.2) · [issue #3](https://github.com/fidele007/Khmer-System-Fonts-Win10/issues/3)
- [Font List Windows 10](https://learn.microsoft.com/en-us/typography/fonts/windows_10_font_list) · [Font List Windows 11](https://learn.microsoft.com/en-us/typography/fonts/windows_11_font_list)
- [How to add fonts missing after upgrading Windows](https://learn.microsoft.com/en-us/windows/deployment/windows-missing-fonts)
- [Script and font support in Windows](https://learn.microsoft.com/en-us/globalization/fonts-layout/font-support)
- [Customize font selection with font fallback and font linking](https://learn.microsoft.com/en-us/globalization/fonts-layout/fonts)
- [Manage Fonts in Windows](https://support.microsoft.com/en-us/windows/experience/personalization/manage-fonts-in-windows)
- [OpenType Shaping Documents: Khmer](https://fontspec.org/opentype-shaping/opentype-shaping-khmer.html)
- [fontTools documentation](https://fonttools.readthedocs.io/en/latest/) · [uharfbuzz](https://github.com/harfbuzz/uharfbuzz)
