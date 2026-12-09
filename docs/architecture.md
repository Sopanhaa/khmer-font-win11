# Architecture: Khmer-System-Fonts-Win11

**Status:** Proposed — awaiting approval. Nothing in this document has been implemented.
**Date:** 2026-12-09
**Inputs:** [`research.md`](research.md), [`windows-font-architecture.md`](windows-font-architecture.md),
[`compatibility.md`](compatibility.md)
**Related:** [`technical-decisions.md`](technical-decisions.md) (decision records and the
research review), [`development-roadmap.md`](development-roadmap.md) (phases and tasks)

---

## 1. Purpose and scope

This document defines a modular architecture for a tool that lets a user build a
customized Khmer font from an openly licensed source font and install it safely on
Windows 11 (and Windows 10 where the same mechanisms apply).

In scope for the first version:

- Inspecting a font and reporting its Khmer coverage and OpenType layout support.
- Producing customized fonts: static instances of variable fonts, optional script
  subsetting, and renaming to a new family name.
- Verifying that a produced font shapes Khmer identically to its source.
- Per-user installation, removal, backup and restore with a manifest and rollback.

Out of scope for the first version (see the decision records):

- Replacing, overwriting or renaming files in `%WINDIR%\Fonts`.
- Copying names or outlines from Microsoft fonts into produced fonts.
- Moving individual glyphs between fonts (glyph replacement or merging).
- Scaling glyph outlines.
- Changes to font linking, font substitution or any other registry setting outside the
  tool's own font registrations.

## 2. Principles

1. **Add, never replace.** The tool only adds fonts under a family name it owns and only
   removes what it added.
2. **Keep fonts whole.** Khmer shaping depends on glyphs, `GSUB`, `GPOS` and `GDEF`
   staying consistent. Every allowed operation must preserve that consistency, and the
   result is verified with a real shaping engine.
3. **Separate font engineering from system changes.** Python never writes to the
   registry or to a font directory. PowerShell never edits font data.
4. **Dry-run by default.** Every command shows its plan first and changes nothing unless
   the user confirms.
5. **Recorded, reversible changes.** A journal is written before any change so that an
   interrupted operation can be completed or undone on the next run.
6. **Few dependencies.** Runtime: `fonttools` and `uharfbuzz`. Development: `pytest`.
   Everything else uses the Python standard library and built-in Windows PowerShell.

## 3. Context and constraints

| Constraint | Source | Consequence for the design |
| --- | --- | --- |
| System font files are owned by `TrustedInstaller` | Phase 1, local observation | The tool has no code path that writes to `%WINDIR%\Fonts` |
| Per-user fonts: file under `%LOCALAPPDATA%\Microsoft\Windows\Fonts`, registration under `HKCU\...\Fonts` with a full path | Phase 1, local observation; not found in official reference documentation | Installation is hidden behind an interface with two candidate strategies (section 9.2) |
| The exact shell "Install" behaviour is not documented | Phase 1, Unknown | Strategies are selected by a test, not by assumption |
| `fontTools` requires Python 3.11 or later | fontTools README (read in review) | Minimum Python version is 3.11 |
| `uharfbuzz` is a compiled extension with Apache-2.0 licence | uharfbuzz README (read in review) | Shaping verification is a separate, optional-to-install component with a clear failure mode |
| Khmer requires `khmr` GSUB features and GPOS mark positioning | Microsoft Khmer OpenType guide | Layout inspection and shaping verification are mandatory steps |

## 4. Overview

```
                user
                 |
                 v
        +------------------+
        |      cli.py      |  argparse, confirmation, exit codes
        +---------+--------+
                  |
      +-----------+------------+
      |                        |
      v                        v
+-------------+        +----------------+
|  build /    |        | system manager |  install, remove, backup,
|  verify     |        |    (Python)    |  restore, compatibility
+------+------+        +-------+--------+
       |                       |
       v                       v
+-----------------+     +---------------------+        +---------------------------+
| font engine     |     | psbridge.py         |------->| PowerShell entry script   |
| (pure Python)   |     | JSON request/response|<-------| ps/kfs.ps1               |
| inspect,        |     +---------------------+        | + KhmerFontSystem.psm1    |
| validate,       |                                    +---------------------------+
| process, shape, |
| export          |                                    | only code that touches   |
+--------+--------+                                    | registry / font folders  |
         |                                           +---------------------------+
         v
   font file on disk (new file, in the tool's output folder)
```

Data flow for a build:

```
source font file
   -> load -> inspect metadata -> validate Khmer coverage -> inspect OpenType tables
   -> process (instancing, optional subsetting, renaming)
   -> validate output (reload, re-inspect, shaping comparison)
   -> export (new file + build report + SHA-256)
```

Data flow for an installation:

```
built font + build report
   -> compatibility check -> plan (shown to user) -> confirmation
   -> journal "planned" -> install -> verification -> journal "completed"
   -> on any failure: undo what was done, journal "rolled back" or "needs attention"
```

## 5. Layering rules

1. `fontengine` modules do not import `psbridge` or `cli`.
2. `psbridge` is the only Python module that starts a process.
3. Only the PowerShell entry script and its module touch the registry or font folders.
4. Modules pass plain data objects (dataclasses) — no module reaches into another
   module's internals.
5. Every function that changes anything takes a `dry_run` flag or is wrapped by a plan.

## 6. Python package layout

Proposed package name: `khmerfonts`.

```
khmerfonts/
  __init__.py
  errors.py          exception hierarchy
  model.py           dataclasses shared by all modules
  config.py          JSON configuration loading and validation
  unicodedata_khmer.py  Khmer code point sets loaded from data/khmer-codepoints.json
  logging_setup.py   console and file logging
  fontengine/
    __init__.py
    load.py          step 1: load
    inspect.py       step 2: metadata
    coverage.py      step 3: Khmer Unicode coverage
    layout.py        step 4: OpenType table inspection
    process/
      __init__.py    pipeline runner
      instancing.py  variable font -> static instance
      subsetting.py  optional script subsetting with layout closure
      renaming.py    new family names
    shaping.py       HarfBuzz shaping comparison
    export.py        step 7: atomic export and report
    build.py         orchestrates steps 1-7
  system/
    __init__.py
    inventory.py     query installed fonts (through psbridge)
    compatibility.py compatibility rules
    manifest.py      manifest and journal handling
    operations.py    install / remove / backup / restore orchestration
  psbridge.py        runs the PowerShell entry script
  cli.py             command-line interface
data/
  khmer-codepoints.json
config/
  project.defaults.json
  profile.example.json
tests/
  ...
ps/
  kfs.ps1
  KhmerFontSystem.psm1
```

### 6.1 Shared model (`model.py`)

Plain dataclasses, no third-party validation library:

| Dataclass | Contents |
| --- | --- |
| `FontInfo` | path, font index in a collection, table list, outline format (`glyf` or `CFF`), units per em, glyph count, axes (for variable fonts), names, weight, width, selection flags, embedding permission bits |
| `CoverageReport` | per-severity lists: required, recommended, optional; each with present and missing code points; and code points that map to the notdef glyph |
| `LayoutReport` | scripts, languages, features and lookup types in `GSUB` and `GPOS`; glyph classes and mark classes in `GDEF`; invalid glyph references |
| `ValidationReport` | list of `Issue(severity, code, message, detail)` |
| `BuildSpec` | source path, instances to produce, optional keep-list of scripts, new family name, output folder |
| `BuildReport` | the spec, every report produced along the way, output path, SHA-256, tool and `fontTools` versions |
| `ManifestEntry` | one installed font: id, family, style, file path, SHA-256, registry hive, key and value name, install time, backup path |
| `JournalEntry` | operation id, state, planned changes, completed changes, errors |
| `OperationResult` | status, changes, issues |

Severity levels: `error` (stops the workflow), `warning` (continues, must be shown),
`info`.

### 6.2 Configuration (`config.py`)

- Input: one or more JSON files (defaults shipped with the tool, then a user profile).
- Output: frozen `Config` dataclasses.
- Validation is hand-written: unknown keys are rejected, types and ranges are checked,
  and every error names the JSON path.
- Dependencies: standard library only.
- Errors: `ConfigError` (exit code 1).

### 6.3 Errors (`errors.py`)

```
KhmerFontsError
  +- ConfigError
  +- FontLoadError
  +- ValidationError
  +- BuildError
  +- ShapingVerificationError
  +- EnvironmentError          unsupported Windows or PowerShell version
  +- SystemOperationError      a PowerShell operation failed
  +- RollbackRequiredError     the system is left in a state that needs attention
```

Each exception carries a stable error code and a user-readable message.

## 7. Font engine modules

All modules in this section are pure: they read a file, return data or write a new file
in the output folder. None of them touches the system.

### 7.1 Load (`fontengine/load.py`)

- **Responsibility:** open a font file completely so that corrupt data is detected here.
- **Input:** path, optional font number for `.ttc`/`.otc` collections.
- **Output:** a loaded `fontTools.ttLib.TTFont` and `FontInfo`.
- **Dependencies:** `fontTools`.
- **Error handling:** `FontLoadError` for a missing file, an unsupported format, a
  collection without a font number, or a table that fails to decompress. Loading is not
  lazy, so a broken table fails in this step instead of during export.
- **Accepted input in the first version:** `.ttf` and `.otf` files. WOFF and WOFF2
  containers are rejected with a clear message (they would add an optional dependency).

### 7.2 Inspect metadata (`fontengine/inspect.py`)

- **Responsibility:** extract the metadata listed in `FontInfo` and check that the
  required tables exist (`head`, `hhea`, `hmtx`, `maxp`, `cmap`, `name`, `OS/2`, `post`,
  and either `glyf` with `loca` or `CFF`).
- **Input:** loaded font.
- **Output:** `FontInfo`, plus `ValidationReport` entries for structural problems.
- **Dependencies:** `fontTools`.
- **Error handling:** structural problems are reported as issues, not exceptions, so the
  user sees all problems at once.

### 7.3 Validate Khmer coverage (`fontengine/coverage.py`)

- **Responsibility:** compare the font's `cmap` with the Khmer code point sets.
- **Input:** loaded font, code point sets from `data/khmer-codepoints.json`.
- **Output:** `CoverageReport`.
- **Rules (defaults; each set is data, not code):**

| Severity | Default content | Behaviour when missing |
| --- | --- | --- |
| Required | consonants `U+1780–17A2`, dependent vowel signs `U+17B6–17C5`, the signs needed for syllable structure (`U+17C6–17D3`, `U+17DD`), digits `U+17E0–17E9`, dotted circle `U+25CC`, zero-width non-joiner `U+200C` | Error: the font is not usable for Khmer |
| Recommended | independent vowels, punctuation, currency symbol `U+17DB`, zero-width joiner `U+200D`, zero-width space `U+200B` | Warning |
| Optional | deprecated and discouraged characters (`U+17A3`, `U+17A4`, `U+17B4`, `U+17B5`, `U+17D8`), Khmer Symbols `U+19E0–19FF` | Information only |

- **Error handling:** a required code point that maps to the notdef glyph counts as
  missing. Missing required characters produce `ValidationError`.
- **Note:** the default sets are a first proposal and must be reviewed by a native Khmer
  reader before the first release (roadmap, Phase 3).

### 7.4 Inspect OpenType tables (`fontengine/layout.py`)

- **Responsibility:** describe `GSUB`, `GPOS` and `GDEF`, and check that the font can be
  shaped by a Windows Khmer shaper.
- **Input:** loaded font.
- **Output:** `LayoutReport` and `ValidationReport` entries.
- **Checks:**

| Check | Result on failure |
| --- | --- |
| `GSUB` has a `khmr` script record (or a `DFLT` script record) | Error |
| The `khmr` language system (or default) registers the features `pref`, `blwf`, `abvf`, `pstf` that Microsoft lists as required | Error |
| `GPOS` provides mark positioning for the script (`abvm`, `blwm`, `mkmk` or `mark`/`mkmk`) | Warning — marks may be misplaced |
| Every glyph ID referenced by a lookup exists in the font | Error |
| Mark glyphs used by mark attachment have a mark class in `GDEF` | Warning |

- **Dependencies:** `fontTools`.
- **Error handling:** issues are collected; the pipeline stops at the next gate.

### 7.5 Process (`fontengine/process/`)

The pipeline is an ordered list of operations. Each operation receives the font and the
`BuildSpec` and returns the changes it made for the build report.

**Layout-safety contract.** An operation is allowed only if it keeps, for every glyph
that remains in the font, the outline, its advance width, its anchors and every lookup
that refers to it consistent with each other. The pipeline enforces this by allowing
only the operations in this table:

| Order | Operation | What it changes | Why it is safe |
| --- | --- | --- | --- |
| 1 | Instancing (`instancing.py`) | Applies variation data at one location of the design axes | `fontTools.varLib.instancer` updates outlines, metrics and layout variations together |
| 2 | Subsetting, optional (`subsetting.py`) | Removes glyphs and scripts the user did not ask for | The fontTools subsetter removes lookups together with the glyphs they reference and keeps glyphs that lookups produce |
| 3 | Renaming (`renaming.py`) | Names only: name IDs 1, 2, 3, 4, 6, 16, 17; adds a modification note | No glyph, metric or layout data is touched |

**Not allowed in the pipeline** (the runner rejects any other operation):

- Copying a glyph outline from another font.
- Scaling or moving an outline without its anchors, metrics and lookups.
- Editing `GSUB`, `GPOS` or `GDEF` by hand.

If a future version needs glyphs from two fonts in one family, it must be designed as a
separate feature with its own verification (see `technical-decisions.md`, ADR-004).

Details:

- **Instancing.** Uses `fontTools.varLib.instancer.instantiateVariableFont` with all axes
  pinned, producing a static font. After instancing, `setRibbiBits` keeps the style bits
  consistent with regular/italic/bold. Skipped for fonts that are not variable.
- **Subsetting.** Off by default. Uses the fontTools `Subsetter`; the user chooses which
  scripts to keep. Closure over OpenType layout is left enabled so that subscript and
  ligature glyphs survive. Khmer is always kept.
- **Renaming.** Writes a new family name chosen by the user and derived subfamily, full
  and PostScript names following the OpenType `name` table rules: family name (ID 1) with
  subfamily (ID 2) limited to regular, italic, bold and bold italic; typographic family
  and subfamily (IDs 16, 17) for other weights. Copyright (ID 0), licence (IDs 13, 14),
  trademark and designer records are kept from the source. The version string (ID 5)
  records the modification.
- **Reserved Font Name guard.** If the source copyright or licence text declares a
  Reserved Font Name and the requested family name equals one of them, renaming stops
  with an error.
- **Error handling:** each operation validates its own preconditions and raises
  `BuildError` with the failing step. The font in memory is never saved unless all later
  gates pass.

### 7.6 Shaping verification (`fontengine/shaping.py`)

- **Responsibility:** prove that the produced font shapes Khmer in the same way as its
  source.
- **Input:** source font (and, for a variable source, the axis location), produced font,
  a corpus of Khmer test strings.
- **Output:** `ShapingReport` with, per string, the glyph sequences and positions of
  both fonts and whether they match.
- **Method:** shape each string with HarfBuzz through `uharfbuzz`
  (`hb.Face` → `hb.Font` → `hb.Buffer` → `hb.shape`) and compare the sequence of glyph
  names and the advance and offset values, scaled by units per em.
- **Pass criteria:**
  - Instancing and renaming: identical glyph sequences and positions. A tolerance of a
    few font units is allowed for instancing because coordinates are rounded.
  - Subsetting: identical for every string that uses only retained scripts.
- **Dependencies:** `uharfbuzz`.
- **Error handling:** a mismatch is a `ShapingVerificationError` and the font is not
  exported. If `uharfbuzz` cannot be imported, the build stops with an explanation
  instead of exporting an unverified font.

### 7.7 Validate output and export (`fontengine/export.py`, `build.py`)

- **Responsibility:** save the font to a temporary file, reload that file, run steps 2
  to 4 and the shaping comparison on the reloaded file, then move the file into place.
- **Output:** the font file, `build-report.json`, SHA-256 of the font file.
- **Atomicity:** the font is written to a temporary name in the output folder and renamed
  only after all checks pass. A failed build leaves no partial font.
- **Determinism:** the build report records the versions of Python, `fontTools` and
  `uharfbuzz`. Timestamps inside the font are not refreshed so that identical inputs
  give identical outputs (to be confirmed in Phase 3 when the relevant `fontTools`
  options are tested).

## 8. Font processing workflow (end to end)

| Step | Module | Input | Output | Stops when |
| --- | --- | --- | --- | --- |
| 1. Load | `load.py` | font path | loaded font, `FontInfo` | file cannot be read or parsed |
| 2. Inspect metadata | `inspect.py` | loaded font | `FontInfo`, structural issues | required table missing |
| 3. Validate Khmer coverage | `coverage.py` | loaded font | `CoverageReport` | required character missing |
| 4. Inspect OpenType tables | `layout.py` | loaded font | `LayoutReport` | required `khmr` feature missing or invalid glyph reference |
| 5. Process | `process/` | loaded font, `BuildSpec` | processed font, list of changes | operation precondition fails |
| 6. Validate output | `export.py`, `shaping.py` | saved temporary file | `ValidationReport`, `ShapingReport` | any error, or shaping differs from the source |
| 7. Export | `export.py` | validated temporary file | font file, `build-report.json` | output folder not writable |

Gate rule: steps 2 to 4 run again on the produced file. A font is exported only if both
the source and the result pass every gate.

## 9. Windows management

### 9.1 PowerShell entry script and module (`ps/kfs.ps1`, `ps/KhmerFontSystem.psm1`)

- **Responsibility:** every interaction with Windows: inventory, compatibility
  information, installation, removal, backup and restore.
- **Interface:** `kfs.ps1 -RequestFile <path.json> -ResponseFile <path.json>`. The
  request is a JSON document naming one operation and its parameters. The response is a
  JSON document with `OperationResult`. Paths and names are passed as data, never as
  script text.
- **Dependencies:** Windows PowerShell 5.1 (built in) and .NET types available in it.
  No external PowerShell modules.
- **Operations:**

| Operation | Reads | Writes |
| --- | --- | --- |
| `Get-Environment` | Windows version, PowerShell version, elevation state | nothing |
| `Get-Inventory` | `%WINDIR%\Fonts`, per-user font folder, `HKLM` and `HKCU` font registrations | nothing |
| `Test-Compatibility` | the above plus the manifest and font file | nothing |
| `New-Backup` | font files named in the request | backup folder under the tool's data folder |
| `Install-Font` | font file, manifest | per-user font folder, `HKCU` font registration, journal |
| `Remove-Font` | manifest, journal | removes entries recorded in the manifest |
| `Restore-Backup` | backup manifest | per-user font folder, `HKCU` font registration |
| `Read-Journal` | journal | nothing |

- **Error handling:** every operation returns a status (`ok`, `failed`, `cancelled`,
  `what-if`) and a list of completed changes, so the caller can undo a partial run.
  All mutating functions support `-WhatIf` and `-Confirm`.
- **Security:** see section 12.

### 9.2 Installation workflow

Installation strategies are hidden behind one interface in PowerShell. The strategy is
chosen in Phase 2 by test, not by assumption:

| Strategy | Description | Status |
| --- | --- | --- |
| Shell install | Ask Windows Explorer's own font installation action to install the file for the current user | Preferred if the action can be invoked reliably from PowerShell |
| Manual per-user install | Copy the file to the per-user font folder, create the `HKCU` registration, load the font for the session with `AddFontResourceEx`, notify applications with `WM_FONTCHANGE` | Fallback; mirrors the state observed on Windows 11 in Phase 1 |

Sequence:

1. **Plan.** Load the build report and the font file; verify the SHA-256 recorded at
   build time; run the compatibility check; compute whether a font with the same family
   name or file name is already registered.
2. **Show the plan.** Family name, file name, target folder, registry value that will be
   created, and anything that conflicts.
3. **Confirm.** Nothing happens without an explicit confirmation on the command line.
4. **Journal.** Write the operation as `planned` before changing anything.
5. **Back up.** If an existing font would be shadowed by the same family name, copy it
   to the backup folder first and record it.
6. **Install** using the selected strategy.
7. **Verify.** The file exists with the expected hash and the registration is present.
8. **Notify.** Applications are told that the font list changed; the user is advised to
   restart running programs.
9. **Journal** the operation as `completed`.

Failure handling: if any step fails after step 4, the script undoes the changes listed
in its own result (unload the font, remove the registration, remove the file) and records
`rolled back`. If the undo fails, the state is `needs attention` and the next run of the
tool offers to finish the undo.

Rules that the script enforces regardless of the request:

- The target family name must not be registered in `HKLM` (that would shadow a system
  font).
- The target path must be inside the per-user font folder.
- The request is refused if its resolved path is inside `%WINDIR%\Fonts`.

Installation for all users (needs elevation, writes to `%WINDIR%\Fonts` and `HKLM`) is
**not part of the first version**. It is recorded as a later milestone with its own
design (elevation hand-off, audit trail).

### 9.3 Removal workflow

1. Look up the font in the manifest by family name or file name. Fonts that are not in
   the manifest are refused: the tool removes only what it installed.
2. Verify that the file still has the SHA-256 recorded in the manifest. If it differs,
   refuse and explain (the file was changed outside the tool).
3. Show the plan, confirm, journal.
4. Unload the font from the session (`RemoveFontResourceEx`, repeated until it
   succeeds), delete the recorded registry value, delete the file.
5. Verify that the registration and the file are gone. If the file is still in use,
   record `needs attention` and tell the user to sign out and run the removal again.

### 9.4 Backup workflow

A backup is a folder under the tool's data directory
(`%LOCALAPPDATA%\KhmerSystemFonts\backups\<timestamp>\`) containing:

- copies of the font files selected for backup (files that a planned installation would
  shadow, or files the user named explicitly);
- `manifest.json` with, for each file, its original path, SHA-256 and registration.

The backup operation never modifies the system. Backups exist so that the tool can
restore a previous state; they are not distributed.

### 9.5 Restore workflow

1. Read the backup manifest and verify each copied file against its recorded hash.
2. Show the plan: which files will be copied back and which registrations will be
   recreated.
3. Confirm, journal.
4. For each entry: copy the file back if it is missing, recreate the recorded
   per-user registration, load the font, notify applications.
5. Verify and journal.

Entries that refer to system-wide fonts are not restored automatically by the first
version. The tool reports them with the recorded original path so the user can decide.

### 9.6 Compatibility check (read-only)

The check runs before every operation and produces blocking and non-blocking findings:

| Check | Blocking when |
| --- | --- |
| Windows version is Windows 11, or Windows 10 build 17763 or later (per-user fonts) | older system |
| Windows PowerShell 5.1 or later is available | not available |
| PowerShell can execute the entry script | script execution is blocked |
| The requested family name is not registered for all users | it is registered in `HKLM` |
| The font file's hash equals the hash in the build report | it differs |
| The user profile folder is available | it is not |

The minimum build number for per-user fonts is based on non-official sources (Phase 1)
and must be confirmed in Phase 2.

## 10. JSON configuration

Two files, merged in order: shipped defaults and a user profile. Unknown keys are
errors. The example below illustrates the shape; field names are not final.

```json
{
  "schemaVersion": 1,
  "source": "C:/Fonts/NotoSansKhmer-VariableFont_wdth,wght.ttf",
  "outputDirectory": "C:/Fonts-out",
  "familyName": "Khmer System Noto",
  "instances": [
    { "name": "Regular", "axes": { "wght": 400, "wdth": 100 } },
    { "name": "Bold",    "axes": { "wght": 700, "wdth": 100 } }
  ],
  "keepScripts": ["Khmer", "Latin"],
  "verification": { "corpus": "khmer-basic" },
  "install": { "scope": "user", "strategy": "auto" }
}
```

`data/khmer-codepoints.json` holds the code point sets of section 7.3 with their
severity, generated from the Unicode Character Database and reviewed into the
repository as data.

## 11. Error model and exit codes

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Invalid arguments or configuration |
| 2 | Font failed validation (coverage or layout) |
| 3 | Build failed |
| 4 | Shaping verification failed |
| 5 | Environment not supported |
| 6 | System operation failed and was rolled back |
| 7 | System operation left the system needing attention |
| 8 | Cancelled by the user |

Errors are reported with a code, a message and the step in which they occurred. The
build report and the journal are written even when an operation fails.

## 12. Security boundaries

| Boundary | Rule |
| --- | --- |
| Python → system | Python has no code that writes to the registry or to a font directory. |
| Python → PowerShell | The bridge starts one fixed script with arguments passed as a list. Request data goes through a JSON file. Nothing from the user is ever placed into PowerShell command text. |
| PowerShell → script | No `Invoke-Expression`, no `Add-Type` with dynamic source, no downloaded scripts. |
| Path handling | Every path is resolved to its absolute form and checked against an allow-list of roots (the tool's data folder, the per-user font folder, the user's output folder). `%WINDIR%\Fonts` is an explicit deny-list entry for all write operations. |
| Privilege | The first version runs without elevation and installs per user only. |
| Untrusted input | Font files are parsed as data by `fontTools`, a pure-Python library. Only `.ttf` and `.otf` are accepted. |
| Registry | The only registry writes are the tool's own per-user font registrations (create on install, delete on removal), each limited to one value under `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts`. |
| Rollback | Every change is journalled before it is made. |
| Dependencies | Dependency versions are pinned in a lock file. |

For testing, the PowerShell functions accept substitute roots (a temporary folder in
place of the per-user font folder and a substitute registry path) so that tests never
touch the real registry or font folders.

## 13. Testing strategy

| Layer | What is tested | How |
| --- | --- | --- |
| Configuration | Valid and invalid profiles | `pytest` with JSON fixtures |
| Coverage and layout rules | Fonts with known gaps | Small synthetic fonts built with `fontTools.fontBuilder.FontBuilder` inside the tests |
| Processing | Instancing, subsetting, renaming | Synthetic variable and static fonts; assertions on names, tables and glyph sets |
| Shaping verification | The comparison itself detects a broken font | A synthetic font whose lookup is deliberately damaged must fail the comparison |
| Build pipeline | Gate order and atomic export | Tests inject failures at each step and assert that no font file is left behind |
| System manager | Plans, journal states, exit codes | PowerShell entry script run against temporary roots |
| PowerShell module | Inventory, compatibility, install and remove logic | Same mechanism: substitute roots; `-WhatIf` on a real machine is exercised by an opt-in test |

Rules:

- No third-party font binaries are committed to the repository. Tests generate their
  own fonts, which also avoids licensing questions.
- Tests that need real fonts (for example an OFL Khmer font for the shaping corpus) are
  marked as integration tests and are skipped when the font is not present.
- Tests never install, remove or replace a font on the developer's machine.

## 14. Command-line surface (proposal)

| Command | Effect | Changes the system? |
| --- | --- | --- |
| `khmerfonts inspect <font>` | Show metadata, coverage and layout | No |
| `khmerfonts validate <font>` | Run the validation gates and report | No |
| `khmerfonts build <profile.json>` | Build fonts described by the profile | No (writes only to the output folder) |
| `khmerfonts status` | Show fonts installed by the tool and pending journal entries | No |
| `khmerfonts install <build-report.json>` | Plan, then install per user after confirmation | Yes, per user |
| `khmerfonts remove <family>` | Plan, then remove a font installed by the tool | Yes, per user |
| `khmerfonts backup [--family ...]` | Copy named fonts to a backup folder | No (writes only to the tool's data folder) |
| `khmerfonts restore <backup>` | Plan, then restore a backup per user | Yes, per user |

Every command that changes the system accepts `--dry-run` (default) and requires `--yes`
to act.

## 15. Open points

The open points that affect this architecture are tracked in
`technical-decisions.md`, section 4 (unresolved questions). The most important are the
installation strategy (Q2), the minimum Windows build for per-user fonts (Q3), and the
licensing of the candidate source fonts (Q8).
