# Technical Decisions and Research Review

**Project:** Khmer-System-Fonts-Win11
**Status:** Proposed — awaiting approval. Nothing has been implemented.
**Date:** 2026-12-09

This document has three parts:

1. Review of the Phase 1 research (what was re-checked, what was wrong or unsupported,
   what is missing).
2. Decision records for the architecture in [`architecture.md`](architecture.md).
3. Unresolved questions.

---

## 1. Review of the Phase 1 research

### 1.1 What was re-checked in this review

| Claim in Phase 1 | How it was checked now | Result |
| --- | --- | --- |
| `fontTools` is MIT-licensed and requires Python 3.11 or later | fontTools `README.rst` | Confirmed |
| Glyph closure should use a public fontTools API | `fontTools/subset/__init__.py` | **Not supported.** The `Subsetter` class exposes `populate` and `subset`; `_closure_glyphs` is private. There is no public closure method |
| Variable fonts can be turned into static instances | `fontTools/varLib/instancer/__init__.py` | Confirmed: `instantiateVariableFont(..., static=False)` and `setRibbiBits` exist |
| The `name` table can be edited for renaming | `fontTools/ttLib/tables/_n_a_m_e.py` | Confirmed: `setName`, `removeNames`, `getName`, `getDebugName` exist |
| `uharfbuzz` shapes text with the documented calls | uharfbuzz README | Confirmed: `Blob`, `Face`, `Font`, `Buffer`, `add_str`, `guess_segment_properties`, `shape`, `glyph_infos`, `glyph_positions`. Licence: Apache-2.0 |
| `uharfbuzz` documentation URL | Fetch | The documentation site returned "not found". The README example is the usable reference |
| `IDWriteFactory2::GetSystemFontFallback` | Reference page read | The page contains one sentence: "Creates a font fallback object from the system font fallback list." It says nothing about where the list is stored or whether it can be configured |
| The optional-feature capability name for Khmer fonts | Attempted to read Microsoft's capability list | **Still unconfirmed.** The documentation source file was not retrievable and the published page contained no matching name |
| Windows naming rules for fonts | OpenType `name` table specification | Added to the design: family/subfamily names are limited to four style-linked members; typographic names (IDs 16, 17) are needed for other weights |

### 1.2 Incorrect or unsupported findings

| # | Finding in Phase 1 | Problem | Correction made |
| --- | --- | --- | --- |
| 1 | `research.md`, executive finding 4: "Verified — no documented Windows mechanism replaces glyphs that a font already contains" | An absence of documentation cannot be verified. Only "not found in the sources reviewed" can be claimed | Relabelled **Inferred** with a note |
| 2 | `windows-font-architecture.md`, section 5.5: lookup types for `blwm` and `abvm` given as "mark-to-base (4), mark-to-mark (6), often in chained context (8)" | The Microsoft guide says "GPOS lookup type 4, 5" and describes a chaining-context lookup. The Phase 1 text did not match its source | Replaced with what the source states |
| 3 | `windows-font-architecture.md`, section 5.4: lookup type for `pres`, `blws`, `abvs`, `psts` given as "contextual" | The Microsoft guide does not specify lookup types for these features | Changed to "not specified in the Microsoft guide" |
| 4 | `compatibility.md`, section 2.10: "use public fontTools APIs instead of `_closure_glyphs`" | No public closure API exists | Replaced: the default workflow keeps fonts whole and does not need closure; subsetting obtains closure from the subsetter itself |
| 5 | `windows-font-architecture.md`, section 2.1: Leelawadee UI described as "User-interface font for Southeast Asian scripts (Buginese, Khmer, Lao, Thai)", labelled Verified | The quotation came from a search-result excerpt; the page was not read | Annotated; the "font used in Windows for Khmer" statement comes from the International fonts page, which was read in full |

Claims that remain supported only by local observation or non-official sources (they
were labelled correctly in Phase 1 and keep those labels):

- The per-user font folder and `HKCU` registration: observed on one Windows 11 machine;
  the "introduced in Windows 10 version 1809" statement is from community sources.
- The font cache and the "Windows Font Cache Service": community sources only.
- The capability name `Language.Fonts.Khmr~~~und-KHMR~0.0.1.0`: community answers; the
  naming pattern is confirmed by Microsoft examples for other scripts.
- Windows 11 compatibility of the original project: one user report.

### 1.3 Missing technical information

The Phase 1 research did not cover the following. Each is either addressed by the
architecture or listed as an open question.

| Gap | Effect on the design |
| --- | --- |
| Contents of the `GSUB`, `GPOS` and `GDEF` tables of Leelawadee UI, Khmer UI, DaunPenh and of candidate source fonts | The layout checks in the architecture are based on the Microsoft Khmer guide, not on real fonts. They must be calibrated on real fonts (Q1) |
| Windows rules for font family names (four-member style-linked families, typographic family names) | Now included: the renaming step follows the OpenType `name` table rules |
| The Reserved Font Name clause of the SIL Open Font License | Now included as a guard in the renaming step |
| Behaviour of variable fonts in GDI-based applications | Open (Q6); the architecture produces static instances |
| How Windows Explorer installs a font and whether that action can be started from PowerShell | Open (Q2); hidden behind an installation interface |
| Whether per-user fonts are visible to every kind of process (elevated programs, services, other sessions) | Open (Q5) |
| Differences between the Windows shapers (Uniscribe, DirectWrite) and HarfBuzz | Open (Q7); the architecture verifies with HarfBuzz and adds a Windows rendering check before release |
| Reproducible builds with fontTools (timestamps, layout table repacking) | Open (Q10) |
| Licensing of candidate source fonts | Open (Q8) |
| Availability of a PowerShell test framework on default systems | Open (Q11); the design does not depend on one |

---

## 2. Decision records

Status of every record: **Proposed**.

### ADR-001: The tool adds fonts; it never replaces system fonts

- **Context:** System font files are protected Windows components. The original project
  replaces them. There is no supported Windows mechanism for swapping the Khmer glyphs of
  Leelawadee UI.
- **Decision:** The tool installs fonts under a family name it owns and removes only what
  it installed. It contains no code path that writes to `%WINDIR%\Fonts`.
- **Consequences:** The default Windows UI Khmer font does not change. Users who want the
  custom font in an application select it in that application. This limitation must be
  stated clearly in the user documentation.

### ADR-002: Produced fonts get a new family name; Microsoft names and outlines are never copied

- **Context:** The original converter copies the system font's `name` table and outlines
  into its output. The installed Leelawadee UI carries a restrictive licence string.
- **Decision:** Renaming writes a family name supplied by the user. Copyright and licence
  records are kept from the source font. A guard refuses a name that is a Reserved Font
  Name of the source.
- **Consequences:** No licensing exposure from Microsoft font data. The project must
  still check the licence of every source font it recommends (Q8).

### ADR-003: Python for font processing, PowerShell for Windows management, one bridge

- **Context:** Font engineering needs `fontTools`. Windows font management needs Windows
  APIs and registry access.
- **Decision:** Python modules do not touch the system. One PowerShell entry script
  performs all system operations and returns JSON. One Python module (`psbridge`) is the
  only place that starts a process.
- **Consequences:** The privileged code is small and can be reviewed on its own. Pure
  modules are testable on any operating system. The bridge adds a process boundary, so
  every system operation needs explicit error handling and a timeout.

### ADR-004: No glyph replacement or font merging in the first version

- **Context:** The brief for this phase requires that glyph replacement must not be
  assumed safe without preserving shaping behaviour. Khmer glyphs for subscripts and split
  vowels are reachable only through `GSUB`, and marks are placed by `GPOS` anchors.
- **Decision:** The processing pipeline allows only instancing, optional subsetting with
  layout closure, and renaming. Copying outlines between fonts, editing layout tables by
  hand, and merging fonts are rejected by the pipeline.
- **Consequences:** The tool cannot combine Khmer glyphs from one font with the design of
  another in the first version. Combining fonts would have to be designed as a separate
  feature that carries glyphs, `GSUB`, `GPOS` and `GDEF` together and is verified by the
  shaping comparison.

### ADR-005: No glyph scaling in the first version

- **Context:** The original tool enlarges Khmer glyphs and scales the features `abvm`,
  `blwm`, `mark` and `mkmk`, but not `dist` or `kern`, and does not adjust vertical
  metrics.
- **Decision:** Scaling is not offered. If Khmer appears too small next to Latin text, the
  user chooses a source font designed with the desired proportions.
- **Consequences:** One user-visible feature of the original project is not available.
  A future scaling feature would have to scale every positioning value, every anchor and
  the vertical metrics, and pass the shaping comparison with tolerance rules.

### ADR-006: Variable fonts are exported as static instances

- **Context:** Noto Sans Khmer is distributed as a variable font, and a variable copy was
  installed per user on the research machine. Support for variable fonts in GDI-based
  applications is not established (Q6).
- **Decision:** The build produces one static font per requested instance (for example
  Regular and Bold) using `fontTools.varLib.instancer`.
- **Consequences:** More than one file per family. The naming step must group the
  instances correctly for Windows (regular and bold in one style-linked family).

### ADR-007: A shaping comparison is required before a font is exported

- **Context:** A font can pass structural checks and still render Khmer incorrectly.
- **Decision:** Every produced font is shaped with HarfBuzz (`uharfbuzz`) over a corpus of
  Khmer test strings and compared with its source. A mismatch blocks the export.
- **Consequences:** `uharfbuzz` is a required dependency, and it is a compiled extension.
  If it cannot be installed, the tool cannot build fonts; it refuses rather than exporting
  an unverified font. HarfBuzz is not the Windows shaper, so an additional Windows
  rendering check is needed before release (Q7).

### ADR-008: Configuration is JSON validated in code

- **Context:** The brief requires JSON configuration and few dependencies.
- **Decision:** Profiles are JSON files validated by hand-written code. Unknown keys and
  wrong types are rejected with the location of the problem.
- **Consequences:** No schema library. Validation code must be written and tested for
  every field.

### ADR-009: Minimal dependencies

- **Decision:** Runtime: `fonttools`, `uharfbuzz`. Development: `pytest`. Command line:
  `argparse`. No external PowerShell modules.
- **Consequences:** Features such as coloured terminal output, image previews or
  automatic updates are not available unless they are implemented with the standard
  library.

### ADR-010: Per-user installation only, behind an installation interface

- **Context:** Per-user installation needs no elevation and does not touch protected
  files. The exact installation procedure is not documented (Q2).
- **Decision:** The first version installs per user. Two candidate strategies (Windows
  Explorer's install action, or a manual per-user registration) sit behind one interface;
  the choice is made after the Phase 2 test. Installation for all users is a later
  milestone.
- **Consequences:** Fonts installed by the tool are available to one user.

### ADR-011: A journal and a manifest record every change

- **Decision:** Before a change, the intended steps are written to a journal. After each
  step, the completed part is recorded. A later run can finish or undo an interrupted
  operation.
- **Consequences:** The tool has state under the user's local application data folder.
  Removing a font is possible only if it is recorded in the manifest and its file still
  has the recorded hash.

### ADR-012: Font substitution and font linking are not used

- **Context:** `FontSubstitutes` is the only documented mechanism that might redirect a
  system font name to another font. Microsoft calls it "a last resort approach". Its
  effect on DirectWrite applications is unknown (Q4).
- **Decision:** The tool does not write to `FontSubstitutes` or `FontLink\SystemLink`.
  The question is kept open for investigation.
- **Consequences:** The tool does not change the default Khmer UI font. If the
  investigation shows a supported and reliable effect, it can be proposed as a separate,
  optional feature with its own decision record.

### ADR-013: Tests generate their own fonts

- **Decision:** Unit tests build small fonts with `fontTools.fontBuilder.FontBuilder`.
  No third-party font files are committed. Tests that need a real Khmer font are marked
  as integration tests and are skipped when the font is absent.
- **Consequences:** No licensing questions about test data. The integration tests depend
  on a font that the developer provides.

### ADR-014: PowerShell operations are testable with substitute roots

- **Decision:** The PowerShell functions take the font folder and registry location as
  parameters with production defaults. Tests pass temporary locations.
- **Consequences:** Install and removal logic can be tested without touching the real
  registry or font folders.

---

## 3. Risks carried into implementation

| Risk | Related decision | Mitigation |
| --- | --- | --- |
| A produced font is structurally valid but shapes incorrectly | ADR-007 | Shaping comparison before export; Windows rendering check before release |
| The installation strategy works on one build but not another | ADR-010 | Interface with two strategies; compatibility check before each operation; virtual-machine tests |
| An interrupted installation leaves a partial registration | ADR-011 | Journal, undo on failure, recovery on next run |
| A user believes the tool will change the Windows UI font | ADR-001, ADR-012 | Clear documentation; the plan output states the family name that is added |
| A source font's licence does not permit modification or redistribution | ADR-002 | Licence check before a font is recommended; licence records kept in the font |
| `uharfbuzz` cannot be installed on the user's Python | ADR-007 | Clear error message; the tool does not build without it |
| HarfBuzz and the Windows shapers disagree for a font | ADR-007 | Open question Q7; Windows rendering check before release |

## 4. Question Status (updated after Phase 2b)

| # | Question | Status / Finding (Phase 2b) | Remaining Action |
| --- | --- | --- | --- |
| Q1 | Which `GSUB`, `GPOS` and `GDEF` features and lookup types do the Windows Khmer fonts and the candidate source fonts actually contain? | **Partially resolved** ([`font-layout-analysis.md`](font-layout-analysis.md)). Verified for `Leelawadee UI` v6.00, `Segoe UI` v5.72, `Noto Sans Khmer` v2.004, and `Khmer Regular` v2.00. Confirms `pref`, `blwf`, `abvf`, `pstf` in `GSUB` and `abvm`, `blwm`, `mark`, `mkmk`, `dist` in `GPOS` (`pres`/`psts` are optional since `Leelawadee UI` omits them). | Inspect `Khmer UI`, `DaunPenh`, and `MoolBoran` if the optional FOD is installed in a test VM. |
| Q2 | Can Explorer's font install action be started reliably from PowerShell, and does a manual per-user registration behave the same in all applications? | **Partially resolved (read-only).** Explorer's install verb is provided by COM handler `HKCR\ttffile\shellex\ContextMenuHandlers\InstallFont` (`{1a184871-359e-4f67-aad9-5b9905d62232}`), not a static shell verb. Manual per-user registration matches the `HKCU` entry observed locally for `Noto Sans Khmer`. | VM test of Explorer COM invocation vs manual `HKCU` + `AddFontResourceEx` + `WM_FONTCHANGE` before Tasks 3.9–3.10. |
| Q3 | From which Windows 10 build are per-user fonts available? | **Verified (documentation) / Inferred (no Win10 VM tested).** Per-user non-admin font installation into `%LOCALAPPDATA%\Microsoft\Windows\Fonts` + `HKCU\...\Fonts` was introduced in Windows 10 version 1809 (build `17763`). | Confirm on Windows 10 22H2 VM in Phase 4. |
| Q4 | Does a `FontSubstitutes` entry change the font that DirectWrite applications use for a named system font? | **Inferred (Microsoft Learn) / Deferred (ADR-012).** `FontSubstitutes` is a legacy GDI mechanism; DirectWrite uses its own typographic matching model and may ignore GDI-centric registry substitutions unless interoperating via `IDWriteGdiInterop`. Out of scope for v1. | Optional VM experiment only. |
| Q5 | Are per-user fonts visible to elevated programs, services and other sessions? | **Unknown (VM required).** | Test in VM during Phase 2b/3.9. |
| Q6 | Do GDI-based applications render variable fonts correctly on Windows 11? | **Verified (Microsoft Learn & vendor docs); VM test open.** Microsoft Learn (*OpenType Variable Fonts*) documents continuous variable-axis support in DirectWrite/Direct2D with limited GDI comprehension; `Noto_Sans_Khmer/README.txt` confirms *"Not all apps support variable fonts, and in those cases you can use the static font files"*. Reinforces ADR-006. | Confirm in GDI test apps in VM. |
| Q7 | Do Uniscribe, DirectWrite and HarfBuzz produce the same Khmer glyphs for the same font? | **Inferred (HarfBuzz docs) / Unknown locally.** HarfBuzz (`hb-ot-shaper-khmer.cc`) shapes independently of Uniscribe/DirectWrite and was rewritten to closely match Windows Khmer shaping, though edge-case discrepancies have historically been tracked. `uharfbuzz` is not installed locally and no VM rendering run has been executed. | Run corpus comparison before Task 3.7 sign-off. |
| Q8 | Under which licences are the candidate source fonts distributed, and do they declare Reserved Font Names? | **Verified for evaluated candidates** ([`font-layout-analysis.md`](font-layout-analysis.md)). `Noto Sans Khmer` (v2.004) is SIL OFL 1.1 with **no RFN** and `fsType=0x0000` (recommended). `Khmer-Regular.ttf` (v2.00) has a license discrepancy (`OFL.txt` says OFL 1.1 with RFN `"Khmer"`, while embedded `nameID 13` says Apache-2.0) and is not recommended. | Evaluate any additional candidate fonts before recommending them. |
| Q9 | How do applications pick up a newly installed per-user font (restart, sign-out, cache)? | **Unknown (VM required).** | Test in VM during Phase 2b/3.10. |
| Q10 | How can builds be made reproducible with `fontTools` (font timestamps, layout table repacking)? | **Verified (in-memory `fontTools`).** `TTFont(..., recalcTimestamp=False)` produces identical SHA-256 digests across repeated static saves (`NotoSansKhmer-Regular.ttf`) AND across repeated `varLib.instancer.instantiateVariableFont(..., static=True)` runs (`NotoSansKhmer-VariableFont_wdth,wght.ttf`). | Enforce `recalcTimestamp=False` in Tasks 3.6 and 3.8. |
| Q11 | Is a PowerShell test framework such as Pester available on default Windows 11 installations? | **Verified (local Win11 26300.10248).** `Pester 3.4.0` is pre-installed. | Decide test harness in Task 3.13. |
| Q12 | Which Khmer characters are required, recommended and optional for a general-purpose font? | **Verified (UCD `16.0.0` + Unicode Ch. 16); native review open** ([`khmer-character-review.md`](khmer-character-review.md)). Unicode Ch. 16 confirms `U+17D3` and `U+17DD` are obsolete/rare and `U+17D7` is standard repetition punctuation. Flagged `U+17D4..U+17D7`, `U+17A5..U+17B3`, `U+17DB`, and `U+17D1`/`U+17D3`/`U+17DD` for native Khmer review. | Obtain native Khmer reader sign-off before release. |
| Q13 | Does the per-user font folder exist before the first per-user font is installed? | **Inferred (local profile already has a per-user font).** Exists on this profile (`NotoSansKhmer` installed), but may be absent on clean profiles; installer must create it (`New-Item -Force`). | Confirm on a clean VM profile in Phase 4. |
| Q14 | Do default Windows settings allow the PowerShell entry script to run? | **Verified (local Win11 26300.10248).** Default `Get-ExecutionPolicy` is `Restricted`. `psbridge.py` must invoke PowerShell with `-NoProfile -ExecutionPolicy Bypass -File ...`. | Document in Phase 3.9 design. |

## 4b. Decisions Requiring Approval Before Tasks 3.6–3.10

1. **Primary source font for Phase 3.6–3.8:** Approve `Noto Sans Khmer` (v2.004, SIL OFL 1.1, no RFN) as the primary supported source font, and keep legacy `Khmer-Regular.ttf` out of the recommended list.
2. **ADR status sign-off:** Confirm ADR-001 through ADR-014 (specifically per-user only installation per ADR-010, no system font replacement per ADR-001/ADR-012, static instancing per ADR-006, and `uharfbuzz` gating per ADR-007).
3. **Khmer character severity policy (I9 / Q12):** Decide whether to keep current `data/khmer-codepoints.json` severities until native Khmer review completes, or promote `U+17D4..U+17D7`/`U+17DB`/everyday independent vowels and demote `U+17D3`/`U+17DD` after native confirmation.

## 5. References

- Phase 1 documents: [`research.md`](research.md),
  [`windows-font-architecture.md`](windows-font-architecture.md),
  [`compatibility.md`](compatibility.md)
- Phase 2b documents: [`font-layout-analysis.md`](font-layout-analysis.md),
  [`khmer-character-review.md`](khmer-character-review.md)
- Microsoft Learn, *OpenType Variable Fonts*: <https://learn.microsoft.com/en-us/windows/win32/directwrite/opentype-variable-fonts>
- The Unicode Consortium, *The Unicode Standard, Chapter 16 (Khmer)*: <https://www.unicode.org/versions/Unicode16.0.0/core-spec/chapter-16/>
- fontTools: <https://github.com/fonttools/fonttools> (`README.rst`,
  `Lib/fontTools/subset/__init__.py`, `Lib/fontTools/varLib/instancer/__init__.py`,
  `Lib/fontTools/ttLib/tables/_n_a_m_e.py`)
- uharfbuzz: <https://github.com/harfbuzz/uharfbuzz>
- OpenType `name` table: <https://learn.microsoft.com/en-us/typography/opentype/spec/name>
- DirectWrite system font fallback:
  <https://learn.microsoft.com/en-us/windows/win32/api/dwrite_2/nf-dwrite_2-idwritefactory2-getsystemfontfallback>
