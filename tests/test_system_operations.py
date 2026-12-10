"""Tests for khmerfonts/system/operations.py and PowerShell Install/Remove safety."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from khmerfonts.errors import RollbackRequiredError, SystemOperationError
from khmerfonts.fontengine.build import build_font
from khmerfonts.model import InstanceConfig, JournalEntry
from khmerfonts.psbridge import invoke_powershell
from khmerfonts.system.manifest import load_journal, load_manifest, upsert_journal_entry
from khmerfonts.system.operations import install_from_build_report, remove_installed_font
from tests.test_shaping import SYNTHETIC_CORPUS


class FakeWindowsEnvironment:
    """In-memory substitute for HKLM/HKCU + per-user font directory."""

    def __init__(self, user_dir: Path, *, hklm_regs: list[dict[str, Any]] | None = None) -> None:
        self.user_dir = user_dir
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self.hklm_regs = hklm_regs or []
        self.hkcu_regs: dict[str, str] = {}
        self.fail_on_install_call: int | None = None
        self.fail_on_remove: bool = False
        self.install_calls = 0

    def runner(self, cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        req_path = Path(cmd[cmd.index("-RequestFile") + 1])
        resp_path = Path(cmd[cmd.index("-ResponseFile") + 1])
        req = json.loads(req_path.read_text(encoding="utf-8"))
        op = req["operation"]
        params = req.get("params") or {}

        if op == "Test-Compatibility":
            regs = list(self.hklm_regs)
            for name, fpath in self.hkcu_regs.items():
                regs.append(
                    {
                        "scope": "user",
                        "registryName": name,
                        "filePath": fpath,
                        "fileExists": Path(fpath).is_file(),
                    }
                )
            payload = {
                "status": "ok",
                "operation": op,
                "data": {
                    "compatible": True,
                    "environment": {
                        "osName": "Windows 11",
                        "osVersion": "10.0.26300.0",
                        "buildNumber": 26300,
                        "displayVersion": "26H2",
                        "powershellVersion": "5.1.26100.1",
                        "executionPolicy": "Restricted",
                        "isElevated": False,
                        "localAppData": str(self.user_dir.parent),
                        "userFontsDir": str(self.user_dir),
                        "userFontsDirExists": True,
                    },
                    "inventory": {
                        "systemFontDir": r"C:\Windows\Fonts",
                        "userFontDir": str(self.user_dir),
                        "systemFiles": [],
                        "userFiles": [{"name": p.name} for p in self.user_dir.iterdir() if p.is_file()],
                        "registrations": regs,
                    },
                    "findings": [],
                },
                "errors": [],
            }
            resp_path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        if op == "Get-Inventory":
            regs = [
                {
                    "scope": "user",
                    "registryName": name,
                    "filePath": fpath,
                    "fileExists": Path(fpath).is_file(),
                }
                for name, fpath in self.hkcu_regs.items()
            ]
            payload = {
                "status": "ok",
                "operation": op,
                "data": {
                    "systemFontDir": r"C:\Windows\Fonts",
                    "userFontDir": str(self.user_dir),
                    "systemFiles": [],
                    "userFiles": [{"name": p.name} for p in self.user_dir.iterdir() if p.is_file()],
                    "registrations": regs,
                },
                "errors": [],
            }
            resp_path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        if op == "Install-Font":
            self.install_calls += 1
            if self.fail_on_install_call == self.install_calls:
                resp_path.write_text(
                    json.dumps(
                        {
                            "status": "failed",
                            "operation": op,
                            "data": None,
                            "errors": [{"code": "INJECTED", "message": "injected install failure"}],
                        }
                    ),
                    encoding="utf-8",
                )
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

            src = Path(params["sourceFile"])
            dest = self.user_dir / params["targetFileName"]
            dest.write_bytes(src.read_bytes())
            self.hkcu_regs[params["registryValueName"]] = str(dest)
            resp_path.write_text(
                json.dumps(
                    {
                        "status": "ok",
                        "operation": op,
                        "data": {
                            "status": "ok",
                            "targetPath": str(dest),
                            "completedChanges": [
                                f"copied:{dest}",
                                f"registry:{params['registryValueName']}",
                            ],
                        },
                        "errors": [],
                    }
                ),
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        if op == "Remove-Font":
            if self.fail_on_remove:
                resp_path.write_text(
                    json.dumps(
                        {
                            "status": "failed",
                            "operation": op,
                            "data": None,
                            "errors": [{"code": "FILE_LOCKED", "message": "file in use"}],
                        }
                    ),
                    encoding="utf-8",
                )
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

            target = Path(params["targetFilePath"])
            if target.is_file():
                target.unlink()
            self.hkcu_regs.pop(params["registryValueName"], None)
            resp_path.write_text(
                json.dumps(
                    {
                        "status": "ok",
                        "operation": op,
                        "data": {
                            "status": "ok",
                            "targetPath": str(target),
                            "completedChanges": [
                                f"registry_delete:{params['registryValueName']}",
                                f"file_delete:{target}",
                            ],
                        },
                        "errors": [],
                    }
                ),
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        raise AssertionError(f"Unexpected op: {op}")


def _build_test_family(variable_source_path: Path, out_dir: Path, family: str = "Khmer System Ops") -> Path:
    build_font(
        variable_source_path,
        out_dir,
        family,
        instances=(
            InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),
            InstanceConfig(name="Bold", axes={"wght": 700.0, "wdth": 100.0}),
        ),
        corpus=SYNTHETIC_CORPUS,
    )
    return out_dir / "build-report.json"


def test_install_dry_run_confirmed_and_remove_lifecycle(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_test_family(variable_source_path, tmp_path / "build")
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")

    # 1. Dry-run makes no changes
    dry = install_from_build_report(
        report_path, dry_run=True, state_dir=state_dir, runner=fake_env.runner
    )
    assert dry.status == "what_if"
    assert len(dry.planned_changes) == 2
    assert load_manifest(state_dir) == []
    assert load_journal(state_dir) == []

    # 2. Non-dry-run without confirmation is refused
    with pytest.raises(SystemOperationError) as conf_exc:
        install_from_build_report(
            report_path,
            dry_run=False,
            confirmed=False,
            state_dir=state_dir,
            runner=fake_env.runner,
        )
    assert conf_exc.value.code == "CONFIRMATION_REQUIRED"

    # 3. Confirmed install succeeds, writes manifest + completed journal
    installed = install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=fake_env.runner,
    )
    assert installed.status == "ok"
    assert len(installed.manifest_entries) == 2
    assert (fake_env.user_dir / "KhmerSystemOps-Regular.ttf").is_file()
    assert (fake_env.user_dir / "KhmerSystemOps-Bold.ttf").is_file()
    assert len(fake_env.hkcu_regs) == 2
    assert load_journal(state_dir)[-1].state == "completed"

    # 4. Duplicate install is refused
    with pytest.raises(SystemOperationError) as dup_exc:
        install_from_build_report(
            report_path,
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            runner=fake_env.runner,
        )
    assert dup_exc.value.code == "ALREADY_INSTALLED"

    # 5. Removal dry-run leaves files intact; confirmed removal removes both
    rm_dry = remove_installed_font(
        "Khmer System Ops", dry_run=True, state_dir=state_dir, runner=fake_env.runner
    )
    assert rm_dry.status == "what_if"
    assert len(load_manifest(state_dir)) == 2

    rm_ok = remove_installed_font(
        "Khmer System Ops",
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=fake_env.runner,
    )
    assert rm_ok.status == "ok"
    assert load_manifest(state_dir) == []
    assert fake_env.hkcu_regs == {}
    assert not (fake_env.user_dir / "KhmerSystemOps-Regular.ttf").exists()
    assert load_journal(state_dir)[-1].state == "completed"


def test_install_rejects_hklm_protected_family(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_test_family(variable_source_path, tmp_path / "build", family="Khmer System Protected")
    fake_env = FakeWindowsEnvironment(
        tmp_path / "UserFonts",
        hklm_regs=[
            {
                "scope": "machine",
                "registryName": "Khmer System Protected (TrueType)",
                "filePath": r"C:\Windows\Fonts\protected.ttf",
                "fileExists": False,
            }
        ],
    )
    with pytest.raises(SystemOperationError) as exc_info:
        install_from_build_report(
            report_path,
            dry_run=False,
            confirmed=True,
            state_dir=tmp_path / "state",
            runner=fake_env.runner,
        )
    assert exc_info.value.code == "COMPAT_FAMILY_IN_HKLM"


def test_install_rollback_on_second_artifact_failure(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_test_family(variable_source_path, tmp_path / "build", family="Khmer System Rollback")
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    fake_env.fail_on_install_call = 2

    with pytest.raises(SystemOperationError):
        install_from_build_report(
            report_path,
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            user_font_dir=str(fake_env.user_dir),
            runner=fake_env.runner,
        )

    # First installed file & registry entry must be rolled back; manifest empty; journal = rolled_back
    assert list(fake_env.user_dir.iterdir()) == []
    assert fake_env.hkcu_regs == {}
    assert load_manifest(state_dir) == []
    assert load_journal(state_dir)[-1].state == "rolled_back"


def test_remove_rejects_unmanaged_and_modified_fonts_and_interrupted_journal(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_test_family(variable_source_path, tmp_path / "build", family="Khmer System Tamper")
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")

    # Unmanaged font cannot be removed
    with pytest.raises(SystemOperationError) as not_managed:
        remove_installed_font("Leelawadee UI", state_dir=state_dir, runner=fake_env.runner)
    assert not_managed.value.code == "NOT_IN_MANIFEST"

    install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=fake_env.runner,
    )

    # Tamper with installed file -> hash mismatch blocks removal
    regular_file = fake_env.user_dir / "KhmerSystemTamper-Regular.ttf"
    regular_file.write_bytes(b"tampered")
    with pytest.raises(SystemOperationError) as tampered:
        remove_installed_font(
            "Khmer System Tamper",
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            runner=fake_env.runner,
        )
    assert tampered.value.code == "MANIFEST_HASH_MISMATCH"

    # Interrupted journal entry blocks subsequent install/remove
    upsert_journal_entry(
        JournalEntry(
            operation_id="interrupted-1",
            operation="install",
            state="planned",
            timestamp="2026-12-10T00:00:00Z",
            target_family="Other",
            planned_changes=("copy",),
            completed_changes=(),
            errors=(),
        ),
        state_dir,
    )
    with pytest.raises(RollbackRequiredError) as pending_exc:
        remove_installed_font("Khmer System Tamper", state_dir=state_dir, runner=fake_env.runner)
    assert pending_exc.value.code == "INTERRUPTED_OPERATION_PENDING"


def test_real_powershell_install_whatif_and_safety_rejections(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    """Exercise real ps/kfs.ps1 Install-Font -WhatIf and path/HKLM safety guards without touching registry."""
    if sys.platform != "win32":
        pytest.skip("Windows PowerShell required")

    user_dir = tmp_path / "UserFonts"
    user_dir.mkdir()

    # WhatIf returns what_if and copies nothing
    whatif_res = invoke_powershell(
        "Install-Font",
        {
            "sourceFile": str(valid_khmer_ttf_path),
            "targetFileName": "SyntheticKhmer.ttf",
            "registryValueName": "Synthetic Khmer (TrueType)",
            "familyName": "Synthetic Khmer",
            "userFontDir": str(user_dir),
            "hkcuFontsKey": r"HKCU:\Software\KhmerFontsNonExistentTestKey",
            "skipSessionLoad": True,
            "whatIf": True,
        },
    )
    assert whatif_res["status"] == "what_if"
    assert list(user_dir.iterdir()) == []

    # Path traversal outside userFontDir or into %WINDIR%\Fonts is rejected
    with pytest.raises(SystemOperationError) as traversal:
        invoke_powershell(
            "Install-Font",
            {
                "sourceFile": str(valid_khmer_ttf_path),
                "targetFileName": r"..\escape.ttf",
                "registryValueName": "Escape (TrueType)",
                "familyName": "Escape",
                "userFontDir": str(user_dir),
                "hkcuFontsKey": r"HKCU:\Software\KhmerFontsNonExistentTestKey",
                "skipSessionLoad": True,
            },
        )
    assert "TARGET_OUTSIDE_USER_DIR" in str(traversal.value)

    # HKLM target key is explicitly refused
    with pytest.raises(SystemOperationError) as hklm_write:
        invoke_powershell(
            "Install-Font",
            {
                "sourceFile": str(valid_khmer_ttf_path),
                "targetFileName": "Bad.ttf",
                "registryValueName": "Bad (TrueType)",
                "familyName": "Bad",
                "userFontDir": str(user_dir),
                "hkcuFontsKey": r"HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts",
                "skipSessionLoad": True,
            },
        )
    assert "HKLM_FORBIDDEN" in str(hklm_write.value)
