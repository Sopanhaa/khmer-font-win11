# Phase 4.1 / Gate G3 — Clean Windows VM Verification Guide

This guide defines the repeatable procedure to complete **Gate G3** (live per-user install, GDI/DirectWrite visibility, backup, remove, and restore) inside a **clean Windows 11** and **Windows 10 22H2** virtual machine.

> **Never run live install/remove verification on your primary host.** Run this procedure inside a disposable VM with a pre-test snapshot.

---

## 1. VM Prerequisites

1. **Snapshot the clean VM** before starting (Windows 11 current build, and Windows 10 22H2).
2. Install **Python 3.11+** (ensure `python` is on `PATH`).
3. Clone or copy this repository into the VM (e.g., `C:\work\Khmer-System-Fonts-Win11`).
4. Install the package with dev and HarfBuzz shaping extras:
   ```powershell
   cd C:\work\Khmer-System-Fonts-Win11
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev,shaping]"
   ```
5. Download or copy **Noto Sans Khmer v2.004** (`NotoSansKhmer-VariableFont_wdth,wght.ttf` and `OFL.txt`) into the VM (e.g., `C:\work\fonts\Noto_Sans_Khmer\`).

---

## 2. Automated Gate G3 Lifecycle Run

Run [`scripts/verify_gate_g3_vm.ps1`](../scripts/verify_gate_g3_vm.ps1) with `-ConfirmVmEnvironment`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\verify_gate_g3_vm.ps1 `
    -SourceFontPath "C:\work\fonts\Noto_Sans_Khmer\NotoSansKhmer-VariableFont_wdth,wght.ttf" `
    -PythonExe ".\.venv\Scripts\python.exe" `
    -ConfirmVmEnvironment
```

### What the Script Verifies Automatically
1. **Baseline snapshot:** Records Windows OS/build, PowerShell version, `HKLM\...\Fonts` SHA-256 hash, and `%WINDIR%\Fonts` file count.
2. **`build`:** Instances Regular (`wght=400`) and Bold (`wght=700`), renames to `"Khmer System G3 Test"`, checks `OFL.txt` RFN compliance, and runs HarfBuzz shaping verification.
3. **`install --dry-run` → `install --yes`:** Confirms dry-run performs no writes, then installs per-user into `%LOCALAPPDATA%\Microsoft\Windows\Fonts` and registers under `HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts`.
4. **Immediate API Visibility:** Checks whether `"Khmer System G3 Test"` is visible immediately to **GDI** (`System.Drawing.Text.InstalledFontCollection`) and **DirectWrite/WPF** (`System.Windows.Media.Fonts.SystemFontFamilies`) without sign-out.
5. **`backup`:** Creates a verified SHA-256 backup snapshot.
6. **`remove --yes`:** Deletes the managed fonts from `%LOCALAPPDATA%\Microsoft\Windows\Fonts` and removes the `HKCU` entries.
7. **`restore --yes`:** Restores the fonts from the backup, verifies SHA-256 integrity, and re-checks GDI/DirectWrite visibility.
8. **Cleanup & Safety Invariants:** Removes the test family (unless `-LeaveInstalled` is passed) and asserts `HKLM\...\Fonts` and `%WINDIR%\Fonts` are **100% unchanged**.
9. Writes a JSON evidence report (`gate-g3-report.json`) in the temporary work directory.

---

## 3. Manual Visual & UI Verification

To visually verify rendering in Windows applications before final cleanup:

1. Re-run the script with `-LeaveInstalled`:
   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\verify_gate_g3_vm.ps1 `
       -SourceFontPath "C:\work\fonts\Noto_Sans_Khmer\NotoSansKhmer-VariableFont_wdth,wght.ttf" `
       -PythonExe ".\.venv\Scripts\python.exe" `
       -ConfirmVmEnvironment `
       -LeaveInstalled
   ```
2. **Windows Settings:** Open **Settings → Personalization → Fonts** and confirm **Khmer System G3 Test** (Regular and Bold) appears.
3. **Notepad / WordPad / Edge:** Select **Khmer System G3 Test** and paste sample Khmer strings with subscripts (coeng), pre-base vowels, and stacked marks (e.g., `សួស្តី`, `ខ្ញុំស្រឡាញ់ភាសាខ្មែរ`, `ស្ត្រី`, `ប្រទេសកម្ពុជា`). Confirm proper shaping without dotted-circle fallbacks or tofu boxes.
4. **Non-Intrusive Check:** Confirm Windows Explorer, Taskbar, and Settings UI still use the default Windows UI font (`Segoe UI` / `Leelawadee UI`).
5. **Sign-out / Sign-in (only if GDI or DirectWrite reported `false` immediately):** Sign out and back in, then confirm the font appears in both APIs and document the behavior in the sign-off table below.
6. **Final Cleanup:**
   ```powershell
   python -m khmerfonts.cli remove "Khmer System G3 Test" --yes
   ```

---

## 4. Gate G3 Sign-Off Table

Record results here (and archive `gate-g3-report.json`) once executed on each target OS:

| Target OS | Build Number | `gateG3AutomatedPass` | GDI Immediate | DirectWrite Immediate | Visual Khmer Shaping | `HKLM` / `%WINDIR%\Fonts` Unchanged | Date / Tester |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Windows 11 Home 26H2 (Live Host) | `26300` | **PASS (`true`)** | **`true`** | **`true`** | Verified via DirectWrite specimen | **`true`** (`336` files, HKLM SHA-256 unchanged) | 2026-12-10 |
| Windows 10 22H2 (Clean VM) | _TBD_ | _TBD_ | _TBD_ | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
