"""Tests for khmerfonts/psbridge.py (cross-platform mocked + real PS smoke test)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from khmerfonts.errors import EnvironmentError, SystemOperationError
from khmerfonts.psbridge import (
    DEFAULT_SCRIPT_PATH,
    invoke_powershell,
)


def _extract_file_arg(cmd: list[str], flag: str) -> Path:
    idx = cmd.index(flag)
    return Path(cmd[idx + 1])


def test_bridge_passes_list_args_and_parses_json_response() -> None:
    captured_cmds: list[list[str]] = []

    def fake_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured_cmds.append(cmd)
        req_path = _extract_file_arg(cmd, "-RequestFile")
        resp_path = _extract_file_arg(cmd, "-ResponseFile")
        req = json.loads(req_path.read_text(encoding="utf-8"))
        assert req == {"operation": "Get-Environment", "params": {}}
        resp_path.write_text(
            json.dumps(
                {
                    "status": "ok",
                    "operation": "Get-Environment",
                    "data": {"buildNumber": 26300},
                    "errors": [],
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    data = invoke_powershell("Get-Environment", runner=fake_runner)
    assert data == {"buildNumber": 26300}
    assert "-ExecutionPolicy" in captured_cmds[0]
    assert "Bypass" in captured_cmds[0]
    assert str(DEFAULT_SCRIPT_PATH) in captured_cmds[0]


def test_bridge_rejects_disallowed_operations() -> None:
    with pytest.raises(SystemOperationError) as exc_info:
        invoke_powershell("Invoke-Expression")
    assert exc_info.value.code == "PS_DISALLOWED_OPERATION"


def test_bridge_rejects_non_windows_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("khmerfonts.psbridge.sys.platform", "linux")
    with pytest.raises(EnvironmentError) as exc_info:
        invoke_powershell("Get-Environment")
    assert exc_info.value.code == "UNSUPPORTED_PLATFORM"


def test_bridge_handles_missing_powershell_executable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("khmerfonts.psbridge.sys.platform", "win32")
    monkeypatch.setattr("khmerfonts.psbridge.shutil.which", lambda _name: None)
    monkeypatch.setenv("WINDIR", str(tmp_path / "NoWin"))
    monkeypatch.setenv("SystemRoot", str(tmp_path / "NoWin"))
    with pytest.raises(EnvironmentError) as exc_info:
        invoke_powershell("Get-Environment")
    assert exc_info.value.code == "POWERSHELL_NOT_FOUND"


def test_bridge_handles_timeout() -> None:
    def hanging_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs.get("timeout", 1.0))

    with pytest.raises(SystemOperationError) as exc_info:
        invoke_powershell("Get-Environment", timeout=0.5, runner=hanging_runner)
    assert exc_info.value.code == "PS_TIMEOUT"


def test_bridge_handles_launch_error() -> None:
    def failing_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise OSError("cannot execute")

    with pytest.raises(SystemOperationError) as exc_info:
        invoke_powershell("Get-Environment", runner=failing_runner)
    assert exc_info.value.code == "PS_LAUNCH_ERROR"


def test_bridge_rejects_missing_and_malformed_responses() -> None:
    def no_response(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="boom")

    with pytest.raises(SystemOperationError) as no_resp:
        invoke_powershell("Get-Environment", runner=no_response)
    assert no_resp.value.code == "PS_NO_RESPONSE"

    def bad_json(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        resp_path = _extract_file_arg(cmd, "-ResponseFile")
        resp_path.write_text("{not valid json", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    with pytest.raises(SystemOperationError) as bad_json_exc:
        invoke_powershell("Get-Environment", runner=bad_json)
    assert bad_json_exc.value.code == "PS_MALFORMED_RESPONSE"

    def missing_keys(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        resp_path = _extract_file_arg(cmd, "-ResponseFile")
        resp_path.write_text('{"status": "ok"}', encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    with pytest.raises(SystemOperationError) as missing_exc:
        invoke_powershell("Get-Environment", runner=missing_keys)
    assert missing_exc.value.code == "PS_MALFORMED_RESPONSE"


def test_bridge_handles_failed_operation_status() -> None:
    def failed_op(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        resp_path = _extract_file_arg(cmd, "-ResponseFile")
        resp_path.write_text(
            json.dumps(
                {
                    "status": "failed",
                    "operation": "Get-Inventory",
                    "data": None,
                    "errors": [{"code": "ERR", "message": "access denied"}],
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

    with pytest.raises(SystemOperationError) as exc_info:
        invoke_powershell("Get-Inventory", runner=failed_op)
    assert exc_info.value.code == "PS_OPERATION_FAILED"
    assert "access denied" in str(exc_info.value)


def test_real_powershell_read_only_inventory_with_substitute_dirs(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    """On Windows, exercise real ps/kfs.ps1 against temporary font directories."""
    if sys.platform != "win32":
        pytest.skip("Windows PowerShell required")

    sys_dir = tmp_path / "sys_fonts"
    user_dir = tmp_path / "user_fonts"
    sys_dir.mkdir()
    user_dir.mkdir()
    (user_dir / "CustomKhmer.ttf").write_bytes(valid_khmer_ttf_path.read_bytes())

    data = invoke_powershell(
        "Get-Inventory",
        {
            "systemFontDir": str(sys_dir),
            "userFontDir": str(user_dir),
            "hklmFontsKey": r"HKLM:\SOFTWARE\KhmerFontsNonExistentTestKey",
            "hkcuFontsKey": r"HKCU:\Software\KhmerFontsNonExistentTestKey",
        },
    )
    assert [f["name"] for f in data["userFiles"]] == ["CustomKhmer.ttf"]
    assert data["systemFiles"] == []
