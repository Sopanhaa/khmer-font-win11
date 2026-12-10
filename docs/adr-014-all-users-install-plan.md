# Proposed ADR-014: All-Users Font Installation Plan (Phase 4.5)

- **Status:** Proposed (Design Only — Not Implemented)
- **Date:** 2026-12-10
- **Depends On:** ADR-001 (No System Font Replacement), ADR-002 (Per-User Default), ADR-009 (PowerShell Bridge), ADR-011 (Manifest & Journal)

---

## 1. Context

Version `0.1.0` supports **per-user installation only** (`%LOCALAPPDATA%\Microsoft\Windows\Fonts` + `HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts`) with zero UAC elevation required (ADR-002). Some enterprise or multi-user workstation scenarios require installing custom Khmer fonts for all local accounts (`all-users` scope).

Per roadmap task **4.5**, all-users installation must be designed as a separate, explicitly opt-in feature with strict elevation, safety, and rollback boundaries.

---

## 2. Proposed Architecture (When Approved)

### 2.1 Explicit Opt-In & Elevation Boundary
- Per-user (`--scope user`) remains the default.
- All-users installation requires an explicit `--scope machine` flag plus `--yes`.
- Elevation check happens **before** any file or registry mutation:
  - Python queries `Get-Environment` (`isElevated: bool`).
  - If `isElevated == false`, `khmerfonts` exits cleanly with a dedicated error code (`ELEVATION_REQUIRED`) and instructions to re-run from an elevated PowerShell session — **never** silently auto-elevating or spawning hidden UAC prompts.

### 2.2 Target Paths & Protected System-Font Allow/Deny Rules
- **Font file destination:** `%WINDIR%\Fonts` (only for new, non-colliding filenames).
- **Registry key:** `HKLM:\Software\Microsoft\Windows NT\CurrentVersion\Fonts`.
- **Hard invariants (unchanged from ADR-001):**
  - Never overwrite any existing file in `%WINDIR%\Fonts`.
  - Never modify or delete any existing `HKLM` value not created by `khmerfonts`.
  - Reject any family or filename matching Windows built-in Khmer/UI fonts (`Leelawadee UI`, `Khmer UI`, `DaunPenh`, `MoolBoran`, `Segoe UI`, etc.).
  - Never touch `FontSubstitutes`, `FontLink\SystemLink`, or `WindowsTrustedRT` protected system fonts.

### 2.3 Separate Machine-Scope State Directory
- Machine-scope state must live outside per-user `%LOCALAPPDATA%`:
  - Manifest: `%PROGRAMDATA%\KhmerSystemFonts\manifest.json`
  - Journal: `%PROGRAMDATA%\KhmerSystemFonts\journal.json`
  - Backups: `%PROGRAMDATA%\KhmerSystemFonts\backups\<backup-id>\`
- Per-user and machine-scope manifests stay strictly isolated so an unprivileged user cannot tamper with machine-scope hashes.

### 2.4 Session Activation & Rollback
- Registration order mirrors per-user safety:
  1. Pre-flight: check elevation, disk collision, `HKLM` collision, SHA-256, and protected-name deny list.
  2. Write `planned` entry to `%PROGRAMDATA%\KhmerSystemFonts\journal.json`.
  3. Copy font to `%WINDIR%\Fonts` (refuse overwrite).
  4. Write `HKLM:\...\Fonts` value (filename only, matching Windows convention for `%WINDIR%\Fonts`).
  5. Call `AddFontResourceExW(path, 0, 0)` (public font, not `FR_PRIVATE`) + `SendNotifyMessageW(HWND_BROADCAST, WM_FONTCHANGE, 0, 0)`.
  6. Update `%PROGRAMDATA%\KhmerSystemFonts\manifest.json` and mark journal `completed`.
- Failure at any step triggers reverse rollback and `needs_attention` journaling if rollback fails.

---

## 3. Verification Requirements Before Implementation

1. Explicit owner approval of ADR-014.
2. Dedicated Pester tests with mocked `HKLM` and elevated-check enforcement.
3. Clean Windows 11 and Windows 10 22H2 VM verification with two local user accounts (verifying font visibility in both accounts, clean removal, and zero mutation of Microsoft system fonts).
