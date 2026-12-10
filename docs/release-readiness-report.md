# Release Readiness Report — Phase 3.13

**Project:** `Khmer-System-Fonts-Win11`  
**Scope:** Phase 3.13 Integration & Release Testing (Phases 3.1–3.13 complete)  
**Test Environment:** Windows 11 Home Single Language (Build `26300.10248` / `26H2`), Windows PowerShell `5.1.26100.10248`, Pester `3.4.0`, Python `3.14.6`, `fonttools 4.63.0`, `uharfbuzz 0.57.0`, `pytest 9.0.3`, `ruff 0.15.1`, `mypy 1.20.2`.

---

## 1. Automated Test Results

| Suite | Command | Result |
| --- | --- | --- |
| Python unit + integration + opt-in Windows `-WhatIf` | `KHMERFONTS_RUN_WINDOWS_WHATIF=1 pytest -q` | **216 passed**, 0 failed, 0 skipped (38.08s) |
| PowerShell module tests (Pester 3.4.0) | `Invoke-Pester -Script tests\ps\KhmerFontSystem.Tests.ps1 -EnableExit` | **14 passed**, 0 failed, 0 skipped (1.76s) |
| Lint (`ruff`) | `ruff check khmerfonts tests` | **Passed** (0 issues) |
| Type checking (`mypy`) | `mypy --ignore-missing-imports --explicit-package-bases khmerfonts tests` | **Passed** (0 issues across 52 source files) |

---

## 2. Integration & Safety Coverage

### 2.1 Real Font Integration (`Noto Sans Khmer v2.004`)

Tested in [`tests/test_integration_noto.py`](../tests/test_integration_noto.py) against `NotoSansKhmer-VariableFont_wdth,wght.ttf` (v2.004, SIL OFL 1.1, no Reserved Font Name):

- **Inspect & Validate CLI:** Verified variable font detection, `114/114` Khmer block and `32/32` Khmer Symbols coverage, OpenType `GSUB` features (`pref`, `blwf`, `abvf`, `pstf`, etc.), `validation.is_valid == True`, and source file SHA-256 immutability.
- **Static Instancing, Renaming & Shaping:** Verified variable-to-static Regular (`wght=400, wdth=100`) and Bold (`wght=700, wdth=100`) builds, unique family/PostScript RIBBI naming without Windows collisions, RFN guard acceptance with `OFL.txt`, HarfBuzz shaping comparison against the source variable font, and byte-identical reproducibility across repeated builds.
- **Full Lifecycle Integration:** Verified end-to-end `build` → per-user `install` (isolated fake Windows environment) → `get_inventory` + `find_family_collisions` + `manifest.json` verification → `backup` → `remove` → `restore` → byte-for-byte SHA-256 and manifest/journal integrity.

### 2.2 PowerShell Testing (Pester 3.4.0 Compatibility)

Evaluated pre-installed **Pester 3.4.0** on Windows PowerShell 5.1:

- **Verdict:** Compatible and fast (`1.76s`), requiring zero external module downloads on clean Windows 11 systems.
- **Known Pester 3.4.0 Quirk:** Under `Set-StrictMode -Version Latest`, `Mock -ModuleName ... -MockWith { ... }` executes in the target module's scope and rejects `[scriptblock]::Create(...)` (`Test-IsClosure` null module). Passing values via scoped test environment variables inside literal scriptblocks resolves this cleanly.
- **Coverage ([`tests/ps/KhmerFontSystem.Tests.ps1`](../tests/ps/KhmerFontSystem.Tests.ps1)):** `Get-Environment`, `Get-Inventory`, `Test-Compatibility`, `Install-Font` (`-WhatIf`, `HKLM` rejection, `%WINDIR%\Fonts` rejection, path traversal rejection, SHA-256 mismatch, rollback after copy, rollback after mocked registry write), `Remove-Font` (hash mismatch rejection, `-WhatIf`, confirmed removal with mocked `HKCU`), `New-Backup` (atomic byte-identical copy + traversal rejection), and `Restore-Backup` (`-WhatIf` + hash mismatch rejection).

### 2.3 Safety & Failure Matrix

Verified across `tests/test_integration_noto.py`, `tests/ps/KhmerFontSystem.Tests.ps1`, `tests/test_backup.py`, `tests/test_restore.py`, and `tests/test_system_operations.py`:

- Corrupted font file rejection (`FontLoadError`)
- Invalid manifest schema rejection (`ConfigError`)
- SHA-256 mismatch rejection on install, remove, backup, and restore
- Path traversal rejection (`../`, outside target root)
- `HKLM` registry target rejection (`REGISTRY_FORBIDDEN_HIVE`)
- `%WINDIR%\Fonts` system-font directory protection (`EXPORT_FORBIDDEN_PATH`, `SYSTEM_FONT_PROTECTED`)
- Interrupted operation journal blocking (`RollbackRequiredError` when `state == "needs_attention"`)

### 2.4 Opt-in Real Windows `-WhatIf` Test

`test_opt_in_real_windows_kfs_whatif` (enabled via `KHMERFONTS_RUN_WINDOWS_WHATIF=1`) invokes the real `ps/kfs.ps1` bridge on Windows 11 with `Get-Environment`, `Test-Compatibility`, and `Install-Font -WhatIf` against a temporary user font directory — verifying zero live registry writes and zero file mutations.

---

## 3. Documentation & Licensing Verification

- **Markdown Links:** Verified 0 broken relative links across `README.md`, `THIRD-PARTY-NOTICES.md`, and all `docs/*.md` files.
- **CLI Help Parity:** All 9 CLI entrypoints (`--help` and `inspect`, `validate`, `build`, `status`, `install`, `remove`, `backup`, `restore`) exit `0` and match documented flags in [`docs/user-guide.md`](user-guide.md) and [`README.md`](../README.md).
- **Third-Party Notices:** [`THIRD-PARTY-NOTICES.md`](../THIRD-PARTY-NOTICES.md) records `fontTools` (MIT), `uharfbuzz` (Apache-2.0), Unicode Character Database, and `Noto Sans Khmer v2.004` (SIL OFL 1.1, no RFN).
- **Provisional Corpus Status:** `data/khmer-shaping-corpus.json` remains explicitly marked `"reviewedByNative": false` (awaiting native Khmer review).
- **Unresolved Project `LICENSE`:** No repository `LICENSE` file has been created because the project owner has not yet approved a project license (e.g., MIT or Apache-2.0).

---

## 4. Gate G3 & Unresolved Risks

| Item | Status | Impact / Next Action |
| --- | --- | --- |
| **Gate G3 — Live Windows 11 VM Install/Remove** | **Pending** | Hyper-V (`Get-VM`) and Windows Sandbox (`WindowsSandbox.exe`) are unavailable on this Windows 11 Home host. Automated VM harness ([`scripts/verify_gate_g3_vm.ps1`](../scripts/verify_gate_g3_vm.ps1)) and checklist ([`docs/vm-verification-guide.md`](vm-verification-guide.md)) are ready for execution in a clean Windows 11 VM (Phase 4.1). |
| **Project `LICENSE` Approval** | **Unresolved** | Owner must approve and commit a `LICENSE` file before any public release or package publication. |
| **Phase 2b I5 — Uniscribe/DirectWrite vs. HarfBuzz** | **Open (Phase 4.2)** | Shaping verification currently validates via `uharfbuzz` only; visual/engine parity on Windows DirectWrite/Uniscribe is scheduled for Phase 4.2. |
| **Phase 2b I9 — Native Khmer Review** | **Open (Phase 4.4)** | `data/khmer-codepoints.json` severity tiers and `data/khmer-shaping-corpus.json` (`reviewedByNative: false`) remain provisional pending native Khmer reader review. |

---

## 5. Release-Readiness Recommendation

**Recommendation: Ready for Internal / Pre-Release Testing (Phase 4 Hardening); NOT Ready for Public v1.0 Release.**

- **Approved to proceed:** Codebase, safety controls, build/shaping pipeline, backup/restore, Pester 3.4.0 tests, and documentation are complete and passing (`216/216` Python tests, `14/14` PowerShell tests, `ruff` & `mypy` clean).
- **Required before public v1.0 release:**
  1. Owner approval and creation of the repository `LICENSE` file.
  2. Execution of Gate G3 in a clean Windows 11 VM (and Windows 10 22H2 per Phase 4.1) to confirm live `HKCU` registration and GDI/DirectWrite visibility.
  3. Phase 4.2 DirectWrite/Uniscribe rendering check and Phase 4.4 native Khmer review of the character sets and shaping corpus.
