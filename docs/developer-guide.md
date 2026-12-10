# Developer Guide — Khmer-System-Fonts-Win11

This guide covers the codebase architecture, font engineering pipeline, PowerShell bridge, state persistence, and testing workflow.

---

## 1. Architecture & Layering

Design and decision records live in [`architecture.md`](architecture.md) and [`technical-decisions.md`](technical-decisions.md). Key layering rules:

1. `khmerfonts/fontengine/` modules never import `psbridge`, `system`, or `cli`.
2. `khmerfonts/psbridge.py` is the **only** Python module that spawns a subprocess.
3. `ps/kfs.ps1` and `ps/KhmerFontSystem.psm1` are the **only** code touching the Windows Registry or font folders.
4. Cross-module data passes through plain/frozen dataclasses in [`khmerfonts/model.py`](../khmerfonts/model.py).

---

## 2. Package Layout

```
khmerfonts/
  cli.py                  argparse CLI & exit-code mapping
  config.py               hand-written two-file JSON config loader
  errors.py               KhmerFontsError hierarchy + exit codes
  logging_setup.py        stderr & optional file logging
  model.py                shared dataclasses
  psbridge.py             list-arg subprocess bridge to ps/kfs.ps1
  unicodedata_khmer.py    authoritative Khmer UCD loader/generator
  fontengine/
    load.py               step 1: eager SFNT loading (.ttf/.otf)
    inspect.py            step 2: metadata & required table checks
    coverage.py           step 3: Khmer cmap coverage by severity
    layout.py             step 4: GSUB/GPOS/GDEF Khmer rules & glyph-ref checks
    shaping.py            step 6: uharfbuzz shaping verification
    export.py             step 7: atomic temp-file reload, validation & replace
    build.py              end-to-end build orchestration + build-report.json
    process/
      common.py           non-mutating clone, deterministic serialize, SHA-256
      rfn_guard.py        OFL 1.1 & Reserved Font Name guard
      instancing.py       variable -> static instancing via fontTools.varLib.instancer
      subsetting.py       optional script subsetting via fontTools.subset.Subsetter
      renaming.py         OpenType/Windows RIBBI & typographic naming
      pipeline.py         allow-listed operation runner
  system/
    inventory.py          Windows font inventory & collision detection
    compatibility.py      architecture §9.6 compatibility checks
    manifest.py           atomic manifest.json & journal.json persistence
    operations.py         per-user install/remove orchestration & rollback
    backup.py             managed-font atomic backup
    restore.py            verified per-user restore & rollback
ps/
  kfs.ps1                 fixed JSON request/response entry script
  KhmerFontSystem.psm1    Windows PowerShell 5.1 module
```

---

## 3. Processing Pipeline (`fontengine/process/`)

`validate_operations` in [`pipeline.py`](../khmerfonts/fontengine/process/pipeline.py) enforces `ALLOWED_OPERATIONS = ("instancing", "subsetting", "renaming")` in fixed order (ADR-004, ADR-005).

- **RFN Guard (`rfn_guard.py`):** Inspects `name` IDs `0`, `13`, `14` and supplied licence files. Requires unambiguous `OFL-1.1`, rejects contradicting/missing/non-OFL licences, and blocks any candidate name containing a declared Reserved Font Name.
- **Instancing (`instancing.py`):** Pins all `fvar` axes with `instantiateVariableFont(..., inplace=False, static=True)`, removes unused variation name records, verifies variation tables are removed, and asserts `GSUB`/`GPOS`/`GDEF`/`cmap`/glyph order remain identical.
- **Subsetting (`subsetting.py`):** Optional (`keep_scripts=None` skips). Uses public `Subsetter.populate` + `Subsetter.subset` with `layout_closure=True` and `recalc_timestamp=False`, always preserving all entries in [`data/khmer-codepoints.json`](../data/khmer-codepoints.json) and `khmr`/`DFLT` features.
- **Renaming (`renaming.py`):** Enforces Windows GDI `nameID 1` (≤31 chars, 4-member RIBBI grouping) and PostScript `nameID 6` (≤63 printable ASCII chars without `[](){}<>/%`) rules, updates `OS/2.fsSelection` and `head.macStyle`, preserves `nameID`s `0`, `13`, `14`, and refuses collisions with `WINDOWS_FAMILY_NAMES`, `reserved_family_names`, or the source font.

---

## 4. Shaping Verification & Build/Export

- **Shaping (`shaping.py`):** Uses `uharfbuzz` (`hb.Blob`, `hb.Face`, `hb.Font`, `hb.Buffer`, `hb.shape`) over [`data/khmer-shaping-corpus.json`](../data/khmer-shaping-corpus.json) (provisional until native review under I9). Compares `.notdef` absence, glyph-name sequence, clusters, and UPM-scaled advances/offsets (`position_tolerance_units=2` for variable instancing, `0` otherwise).
- **Atomic Export (`export.py` & `build.py`):** Writes output bytes to a temporary `.ttf`/`.otf` file in the target folder, reloads via `load_font`, re-runs steps 2–4 and `compare_shaping`, atomically moves into place with `os.replace`, and writes `build-report.json` even on failure. Multi-artifact builds roll back earlier files if a later instance fails.
- **Determinism:** All `TTFont` instances keep `recalcTimestamp = False` (verified under I7).

---

## 5. PowerShell Bridge, Manifest & Journal

- **Bridge (`psbridge.py`):** Invokes `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File ps/kfs.ps1 -RequestFile ... -ResponseFile ...` as an argument list. Rejects non-Windows platforms (`EnvironmentError`), disallowed operations, timeouts (`30s` default), and malformed JSON responses.
- **PowerShell Safety (`ps/KhmerFontSystem.psm1`):** No `Invoke-Expression`, no dynamic `Add-Type` (only a static P/Invoke helper for `AddFontResourceExW`, `RemoveFontResourceExW`, and `SendMessageTimeoutW`, skipped when `-SkipSessionLoad` is passed). Enforces `Assert-SafeHkcuKey` (`HKCU:` only) and `Assert-SafeUserFontPath` (inside `-UserFontDir`, never `%WINDIR%\Fonts`). All mutating cmdlets support `-WhatIf` and `-Confirm`.
- **Manifest & Journal (`system/manifest.py`):** Persists `manifest.json` and `journal.json` atomically under `%LOCALAPPDATA%\KhmerSystemFonts` (or test `state_dir`). Mutating operations write a `planned` journal entry before touching Windows, block if any `planned`/`needs_attention` entry is pending, and transition to `completed`, `rolled_back`, or `needs_attention`.

---

## 6. Testing & Contribution Workflow

Run the full check suite:

```powershell
pytest -v
ruff check khmerfonts tests
mypy --ignore-missing-imports --explicit-package-bases khmerfonts tests
```

- **Synthetic fonts:** Unit tests generate TTF, CFF OTF, and variable fonts using `fontTools.fontBuilder.FontBuilder` ([`tests/conftest.py`](../tests/conftest.py)); no third-party font binaries are committed (ADR-013).
- **Adding a validation rule:** Add the check and stable `Issue.code` to `fontengine/inspect.py`, `coverage.py`, or `layout.py`, and add both passing and failing synthetic font unit tests.
- **System tests:** Python system tests use mocked `CommandRunner` callbacks and temporary directories; PowerShell tests exercise `ps/kfs.ps1` with `-WhatIf` and substitute directories without touching the live registry.
