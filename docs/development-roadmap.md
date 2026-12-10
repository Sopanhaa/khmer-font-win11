# Development Roadmap

**Project:** Khmer-System-Fonts-Win11
**Status:** Proposed — awaiting approval. No implementation has started.
**Date:** 2026-12-09

Related documents: [`architecture.md`](architecture.md),
[`technical-decisions.md`](technical-decisions.md).

---

## 1. Phases

| Phase | Name | Status | Exit condition |
| --- | --- | --- | --- |
| 1 | Research | Complete | `research.md`, `windows-font-architecture.md`, `compatibility.md` |
| 2 | Architecture and review | Complete, pending approval | `architecture.md`, `technical-decisions.md`, this document |
| 2b | Open investigations | Partially complete (read-only local & font investigations done; VM & native review items open) | Answers to the questions that block implementation tasks (section 2) |
| 3 | Implementation | In progress — tasks 3.1–3.12 complete (project `LICENSE` pending approval; Gate G3 pending VM test) | All tasks in section 3 with their acceptance criteria met |
| 4 | Hardening and release | Not started | Validation on clean virtual machines; documentation complete |

Phase 2b can run in parallel with the early Phase 3 tasks, because those tasks are pure
font processing and do not depend on Windows behaviour.

## 2. Phase 2b: open investigations

These investigations answer questions from `technical-decisions.md`, section 4. They
are experiments, not product features. They run in virtual machines or on copies of
font files and never on the developer's everyday system.

| # | Investigation | Answers | Blocks | Phase 2b Status |
| --- | --- | --- | --- | --- |
| I1 | Dump the `GSUB`, `GPOS`, `GDEF`, `cmap` and `name` tables of Leelawadee UI, Khmer UI, DaunPenh, MoolBoran and the candidate source fonts | Q1 | Task 3.4 (calibration of the layout rules) | **Partially complete** ([`font-layout-analysis.md`](font-layout-analysis.md)): `Leelawadee UI`, `Segoe UI`, `Noto Sans Khmer`, and `Khmer Regular` dumped and calibrated; optional-feature fonts (`Khmer UI`, `DaunPenh`, `MoolBoran`) absent locally |
| I2 | Test Explorer's install action and a manual per-user registration from PowerShell, in GDI and DirectWrite applications | Q2, Q5, Q9 | Tasks 3.9 and 3.10 | **Partial (read-only):** Explorer `InstallFont` COM handler and `HKCU` format verified; live VM install/GDI/DirectWrite tests still required before 3.9–3.10 |
| I3 | Confirm the minimum Windows build for per-user fonts | Q3 | Task 3.8 (compatibility rule) | **Verified (docs) / VM open:** Per-user fonts introduced in Windows 10 v1809 (build 17763); Win10 VM confirmation deferred to Phase 4 |
| I4 | Compare a variable font and its static instance in GDI-based applications | Q6 | Confirmation of ADR-006 | **Verified (docs) / VM open:** Microsoft Learn confirms limited GDI variable-font support vs DirectWrite; `Noto_Sans_Khmer/README.txt` advises static fonts for legacy apps |
| I5 | Compare Uniscribe, DirectWrite and HarfBuzz output for the test corpus | Q7 | Task 3.7 (interpretation of the shaping comparison) | **Partial (docs) / Execution open:** HarfBuzz (`hb-ot-shaper-khmer.cc`) targets Windows parity but shapes independently; requires `uharfbuzz` + Windows rendering check before 3.7 sign-off |
| I6 | Read the licence of each candidate source font and note any Reserved Font Names | Q8 | Task 3.6 (renaming rules) and the list of recommended fonts | **Complete for initial candidates (Verified)** ([`font-layout-analysis.md`](font-layout-analysis.md)): `Noto Sans Khmer` (OFL 1.1, no RFN) approved; `Khmer-Regular.ttf` rejected (OFL/Apache-2.0 discrepancy). **Task 3.6 unblocked** |
| I7 | Check reproducible build options in `fontTools` | Q10 | Task 3.8 (export) | **Complete (Verified):** `recalcTimestamp=False` yields identical SHA-256 digests for both static saves and `varLib.instancer.instantiateVariableFont(..., static=True)` |
| I8 | Check on a clean Windows 11 system: per-user font folder, PowerShell script execution, availability of a PowerShell test framework | Q11, Q13, Q14 | Tasks 3.9 and 3.13 | **Complete (Verified on Win11 26300.10248):** `Pester 3.4.0` present, `ExecutionPolicy` is `Restricted` (use `-ExecutionPolicy Bypass`), `%LOCALAPPDATA%\Microsoft\Windows\Fonts` must be created if missing on clean profiles |
| I9 | Have a native Khmer reader review the test corpus and the required/recommended character sets | Q12 | Tasks 3.3 and 3.7 | **Technical review complete (Verified UCD + Ch. 16); native review open** ([`khmer-character-review.md`](khmer-character-review.md)) |
| I10 | Optional: test whether a `FontSubstitutes` entry affects DirectWrite applications | Q4 | No implementation task; may lead to a new decision record | **Deferred (Inferred from Microsoft Learn, ADR-012):** DirectWrite uses its own typographic matching model; out of scope for v1 |

## 3. Phase 3: implementation tasks

Tasks are ordered by dependency. "Done" means the acceptance criteria are met and the
tests pass. No task installs, removes or replaces a font on a real system.

### 3.1 Project scaffold (Implemented)

- Create the package layout from `architecture.md`, section 6.
- Add the project metadata file with Python 3.11 as the minimum version and the pinned
  dependencies (`fonttools`, `uharfbuzz`, `pytest` for development).
- Implement `errors.py`, `model.py` and logging.

Acceptance criteria: the package installs into a fresh virtual environment; a smoke
test runs.

### 3.2 Configuration loader (Implemented)

- Implement `config.py` for the two-file JSON model with unknown-key rejection and
  path-formatted error messages.
- Add `config/project.defaults.json` and `config/profile.example.json`.

Acceptance criteria: unit tests cover valid profiles, unknown keys, wrong types and
missing required fields.

### 3.3 Khmer character sets (Implemented)

- Generate `data/khmer-codepoints.json` from the Unicode Character Database with the
  severity levels of `architecture.md`, section 7.3.
- Implement `unicodedata_khmer.py`.

Acceptance criteria: the data file contains 114 assigned Khmer characters and the 32
Khmer Symbols in the expected groups; a test compares the set with Python's built-in
Unicode data and reports any difference; the groups are reviewed under I9.

### 3.4 Inspection and validation (font workflow steps 1 to 4) (Implemented; calibrated under I1)

- Implement `load.py`, `inspect.py`, `coverage.py` and `layout.py`.
- Build synthetic test fonts with `fontTools.fontBuilder.FontBuilder` for the tests.
- Calibrate the layout rules with the results of I1.

Acceptance criteria: for each rule there is a test with a font that passes and a font
that fails; a damaged font produces `FontLoadError`; every issue has a code and a
message.

### 3.5 Command-line commands `inspect` and `validate` (Implemented)

- Implement `cli.py` with `argparse` and the two read-only commands.

Acceptance criteria: both commands run against any font file without writing anything;
exit codes follow `architecture.md`, section 11.

**Gate G1:** the tool reports coverage and layout for a real Khmer font and the report
agrees with a manual `fontTools` dump.

### 3.6 Processing pipeline (font workflow step 5) (Implemented)

- Implement the pipeline runner with the list of allowed operations.
- Implement `instancing.py`, `renaming.py` and `subsetting.py`.
- Implement the Reserved Font Name guard.

Acceptance criteria: instancing of a synthetic variable font produces a font without an
`fvar` table; renaming sets name IDs 1, 2, 3, 4, 6, 16 and 17 consistently and keeps
IDs 0, 13 and 14; a regular and a bold instance form one style-linked family; subsetting
keeps every Khmer glyph and its lookups; an operation that is not in the allowed list is
rejected.

### 3.7 Shaping comparison (font workflow step 6) (Implemented; pending I5/I9 sign-off)

- Implement `shaping.py` with `uharfbuzz`.
- Add the Khmer test corpus as a data file (reviewed under I9).

Acceptance criteria: a font and an unchanged copy of it compare as equal; a font whose
Khmer lookup is deliberately damaged compares as different and blocks the export; a
missing `uharfbuzz` installation produces a clear error.

### 3.8 Build command and export (font workflow steps 6 and 7) (Implemented)

- Implement `build.py` and `export.py`: temporary file, reload, full validation, atomic
  rename, `build-report.json` with SHA-256 and tool versions.
- Implement the `build` command.

Acceptance criteria: an injected failure at any step leaves no font file in the output
folder; two builds from the same input produce files with the same SHA-256 (after I7
decides the `fontTools` options); the build report contains every intermediate report.

**Gate G2:** a real openly licensed Khmer font is built, passes all gates, and its build
report is complete.

### 3.9 PowerShell module: read-only operations (Implemented)

- Implement `ps/KhmerFontSystem.psm1` and `ps/kfs.ps1` with `Get-Environment`,
  `Get-Inventory` and `Test-Compatibility`.
- Implement `psbridge.py` and the `status` command.
- Implement `system/inventory.py` and `system/compatibility.py`.

Acceptance criteria: inventory finds fonts in both the system and the per-user location
with case-insensitive matching; the bridge rejects malformed responses and times out on
a hanging script; no test writes to the registry.

### 3.10 PowerShell module: install and remove (per user) (Implemented; Gate G3 VM test pending)

- Implement `Install-Font` and `Remove-Font` with the strategy chosen after I2, the
  substitute-root parameters, `-WhatIf` and `-Confirm` support.
- Implement `manifest.py` (manifest and journal), `operations.py` and the `install` and
  `remove` commands.

Acceptance criteria: with substitute roots, an install creates the file, the registration
and the journal entry; a remove deletes exactly what the manifest records; a file whose
hash differs from the manifest is refused; an injected failure after the journal is
written triggers the undo path and the journal records it; a request targeting
`%WINDIR%\Fonts` or a family registered in `HKLM` is refused; no test touches the real
registry or font folders.

**Gate G3:** in a virtual machine, the per-user installation of a font built in G2 is
visible to applications, and removal leaves no registration behind.

### 3.11 Backup and restore (Implemented)

- Implement `New-Backup` and `Restore-Backup`, the `backup` and `restore` commands.

Acceptance criteria: a backup reproduces the original files byte for byte; a restore
recreates per-user registrations recorded in the backup manifest; a restore refuses
files whose hash does not match.

### 3.12 Documentation (Implemented)

- Write the user guide: what the tool does and does not do (it does not change the
  default Windows UI font), how to choose a source font, how to install and remove.
- Write the developer guide: how to run the tests, how to add a validation rule.
- Add the licence file and third-party notices.

Acceptance criteria: a new user can go from a source font to an installed font using
only the user guide.

### 3.13 Test suite completion (Implemented)

- Added real-font integration tests for `Noto Sans Khmer v2.004` (`tests/test_integration_noto.py`, skipped cleanly when the font is absent), covering inspect/validate, static instancing, renaming, HarfBuzz shaping, build reproducibility, full install/inventory/backup/remove/restore lifecycle, and safety/failure cases.
- Added the opt-in Windows `-WhatIf` test (`KHMERFONTS_RUN_WINDOWS_WHATIF=1`) invoking `ps/kfs.ps1` without modifying live state.
- Evaluated and adopted pre-installed **Pester 3.4.0** on Windows PowerShell 5.1 (`tests/ps/KhmerFontSystem.Tests.ps1`, 14 passing tests).
- Produced [`docs/release-readiness-report.md`](release-readiness-report.md).

Acceptance criteria: the unit tests pass on a clean checkout without any font file
present; the complete suite passes on Windows 11 (`216` pytest tests, `14` Pester tests,
`ruff`, and `mypy` clean). Gate G3 (live Windows 11 VM install/remove) and project
`LICENSE` approval remain tracked for Phase 4.

## 4. Phase 4: hardening and release

| Task | Description | Status |
| --- | --- | --- |
| 4.1 | Run the full workflow on clean virtual machines: current Windows 11 and Windows 10 22H2 | Harness ready ([`scripts/verify_gate_g3_vm.ps1`](../scripts/verify_gate_g3_vm.ps1), [`docs/vm-verification-guide.md`](vm-verification-guide.md)); awaiting VM execution |
| 4.2 | Compare Windows rendering (Uniscribe and DirectWrite) with the HarfBuzz results for the corpus | Generator ready ([`scripts/generate_rendering_comparison.py`](../scripts/generate_rendering_comparison.py)); awaiting visual sign-off |
| 4.3 | Test interrupted operations: end the process during install and remove, then run the tool again | **Completed** (`tests/test_interrupted_operations.py` + `KeyboardInterrupt`/journal hardening) |
| 4.4 | Publish a release candidate and collect feedback on the default character sets and the corpus | Prepared (`LICENSE` MIT, [`CHANGELOG.md`](../CHANGELOG.md)); awaiting `v0.1.0-rc1` tag & native Khmer feedback |
| 4.5 | Plan the all-users installation as a separate feature with elevation handling | **Completed** (Proposed [`docs/adr-014-all-users-install-plan.md`](adr-014-all-users-install-plan.md) — design only, not implemented) |

## 5. What is not planned

- Replacing or overwriting Windows system fonts.
- Copying Microsoft font names or outlines.
- Moving glyphs between fonts, merging fonts, or scaling glyphs (possible later
  features, each with its own decision record).
- Changes to font linking or font substitution settings.

## 6. Approval

Implementation starts only after `architecture.md`, `technical-decisions.md` and this
roadmap have been reviewed and approved. On approval, please also confirm:

1. That the first version installs per user only.
2. That the first version does not replace system fonts or change the default Windows
   Khmer UI font.
3. Which source fonts should be supported first, so that investigation I6 (licences) can
   start with them.
