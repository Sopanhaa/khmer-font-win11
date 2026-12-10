"""Tests for khmerfonts/system/inventory.py and khmerfonts/system/compatibility.py."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.system.compatibility import (
    check_compatibility,
    get_environment,
    get_system_status,
)
from khmerfonts.system.inventory import (
    all_registered_family_names,
    find_family_collisions,
    get_inventory,
    strip_registry_suffix,
)


def _mock_runner(response_data: dict[str, Any]):
    def runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        idx = cmd.index("-ResponseFile")
        resp_path = Path(cmd[idx + 1])
        req_idx = cmd.index("-RequestFile")
        req = json.loads(Path(cmd[req_idx + 1]).read_text(encoding="utf-8"))
        resp_path.write_text(
            json.dumps(
                {
                    "status": "ok",
                    "operation": req["operation"],
                    "data": response_data,
                    "errors": [],
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    return runner


def test_inventory_reads_metadata_and_detects_collisions_and_duplicates(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    missing_path = tmp_path / "MissingFont.ttf"
    raw_inventory = {
        "systemFontDir": r"C:\Windows\Fonts",
        "userFontDir": str(tmp_path),
        "systemFiles": [{"name": "LeelawUI.ttf"}, {"name": "segoeui.ttf"}],
        "userFiles": [{"name": valid_khmer_ttf_path.name}],
        "registrations": [
            {
                "scope": "machine",
                "registryName": "Leelawadee UI (TrueType)",
                "filePath": r"C:\Windows\Fonts\NoSuchFileForUnitTest.ttf",
                "fileExists": False,
            },
            {
                "scope": "user",
                "registryName": "Synthetic Khmer Regular (TrueType)",
                "filePath": str(valid_khmer_ttf_path),
                "fileExists": True,
            },
            {
                "scope": "machine",
                "registryName": "Synthetic Khmer (TrueType)",
                "filePath": str(missing_path),
                "fileExists": False,
            },
        ],
    }

    inv = get_inventory(runner=_mock_runner(raw_inventory))
    assert strip_registry_suffix("Leelawadee UI (TrueType)") == "Leelawadee UI"
    assert len(inv.registrations) == 3
    assert len(inv.khmer_fonts) == 3

    # Case-insensitive collision lookup matches both registry and extracted font name
    hits = find_family_collisions(inv, "  synthetic khmer  ")
    assert len(hits) == 2
    assert {h.scope for h in hits} == {"machine", "user"}

    # Duplicate family detection across machine and user scopes
    assert "synthetic khmer" in inv.duplicate_families
    assert "Leelawadee UI" in all_registered_family_names(inv)


def test_inventory_handles_missing_and_corrupt_font_files_safely(
    tmp_path: Path,
) -> None:
    corrupt = tmp_path / "Corrupt.ttf"
    corrupt.write_bytes(b"not a valid font")
    raw_inventory = {
        "systemFontDir": str(tmp_path),
        "userFontDir": str(tmp_path),
        "systemFiles": [],
        "userFiles": [],
        "registrations": [
            {
                "scope": "user",
                "registryName": "Corrupt Font (TrueType)",
                "filePath": str(corrupt),
                "fileExists": True,
            },
            {
                "scope": "user",
                "registryName": "Gone Font (TrueType)",
                "filePath": str(tmp_path / "Gone.ttf"),
                "fileExists": False,
            },
        ],
    }

    inv = get_inventory(runner=_mock_runner(raw_inventory))
    assert len(inv.registrations) == 2
    assert all(r.extracted_family is None for r in inv.registrations)


def test_compatibility_checks_build_ps_hklm_and_hash(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    valid_env = {
        "osName": "Windows 11",
        "osVersion": "10.0.26300.0",
        "buildNumber": 26300,
        "displayVersion": "26H2",
        "powershellVersion": "5.1.26100.1",
        "executionPolicy": "Restricted",
        "isElevated": False,
        "localAppData": r"C:\Users\Test\AppData\Local",
        "userFontsDir": r"C:\Users\Test\AppData\Local\Microsoft\Windows\Fonts",
        "userFontsDirExists": True,
    }
    inv = {
        "systemFontDir": r"C:\Windows\Fonts",
        "userFontDir": str(tmp_path),
        "systemFiles": [],
        "userFiles": [],
        "registrations": [
            {
                "scope": "machine",
                "registryName": "Leelawadee UI (TrueType)",
                "filePath": r"C:\Windows\Fonts\leelawui.ttf",
                "fileExists": False,
            },
            {
                "scope": "user",
                "registryName": "Khmer System Noto (TrueType)",
                "filePath": str(valid_khmer_ttf_path),
                "fileExists": True,
            },
        ],
    }

    # Compatible with matching hash and HKCU-only non-blocking warning
    ok_report = check_compatibility(
        family_name="Khmer System Noto",
        font_path=valid_khmer_ttf_path,
        expected_sha256=file_sha256(valid_khmer_ttf_path),
        runner=_mock_runner({"environment": valid_env, "inventory": inv}),
    )
    assert ok_report.compatible is True
    assert any(f.code == "COMPAT_FAMILY_IN_HKCU" and not f.blocking for f in ok_report.findings)

    # Blocked when family is in HKLM or hash mismatches
    blocked_hklm = check_compatibility(
        family_name="Leelawadee UI",
        font_path=valid_khmer_ttf_path,
        expected_sha256="0" * 64,
        runner=_mock_runner({"environment": valid_env, "inventory": inv}),
    )
    assert blocked_hklm.compatible is False
    codes = {f.code for f in blocked_hklm.findings if f.blocking}
    assert {"COMPAT_FAMILY_IN_HKLM", "COMPAT_HASH_MISMATCH"} <= codes

    # Blocked when Windows build or PowerShell version is too old or LOCALAPPDATA missing
    old_env = {
        **valid_env,
        "buildNumber": 17134,
        "powershellVersion": "4.0",
        "localAppData": "",
    }
    blocked_env = check_compatibility(
        runner=_mock_runner({"environment": old_env, "inventory": inv}),
    )
    assert blocked_env.compatible is False
    assert {f.code for f in blocked_env.findings if f.blocking} == {
        "COMPAT_UNSUPPORTED_WINDOWS_BUILD",
        "COMPAT_UNSUPPORTED_POWERSHELL",
        "COMPAT_MISSING_LOCALAPPDATA",
    }

    env_info = get_environment(runner=_mock_runner(valid_env))
    assert env_info.build_number == 26300

    status = get_system_status(
        family_name="Khmer System Noto",
        runner=_mock_runner({"environment": valid_env, "inventory": inv}),
    )
    assert status.compatibility.compatible is True
    assert len(status.inventory.khmer_fonts) == 2
