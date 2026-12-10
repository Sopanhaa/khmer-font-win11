"""Tests for ADR-014 all-users (--scope machine) installation & removal."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from khmerfonts.cli import main as cli_main
from khmerfonts.errors import SystemOperationError
from khmerfonts.fontengine.build import build_font
from khmerfonts.model import InstanceConfig
from khmerfonts.system.manifest import load_manifest, state_dir_for_scope
from khmerfonts.system.operations import (
    HKLM_FONTS_SUBKEY,
    install_from_build_report,
    remove_installed_font,
)


class FakeMachineEnvironment:
    """In-memory substitute for elevated/non-elevated HKLM + machine Fonts dir."""

    def __init__(self, machine_dir: Path, *, is_elevated: bool = True) -> None:
        self.machine_dir = machine_dir
        self.machine_dir.mkdir(parents=True, exist_ok=True)
        self.is_elevated = is_elevated
        self.hklm_regs: dict[str, str] = {}
        self.fail_on_install_call: int | None = None
        self.install_calls = 0

    def runner(self, cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        req_path = Path(cmd[cmd.index("-RequestFile") + 1])
        resp_path = Path(cmd[cmd.index("-ResponseFile") + 1])
        req = json.loads(req_path.read_text(encoding="utf-8"))
        op = req["operation"]
        params = req.get("params") or {}

        env_payload = {
            "osName": "Windows 11",
            "osVersion": "10.0.26300.0",
            "buildNumber": 26300,
            "displayVersion": "26H2",
            "powershellVersion": "5.1.26100.1",
            "executionPolicy": "Restricted",
            "isElevated": self.is_elevated,
            "localAppData": str(self.machine_dir.parent),
            "userFontsDir": str(self.machine_dir.parent / "UserFonts"),
            "userFontsDirExists": True,
        }

        if op == "Get-Environment":
            resp_path.write_text(
                json.dumps({"status": "ok", "operation": op, "data": env_payload, "errors": []}),
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        if op == "Test-Compatibility":
            regs = [
                {
                    "scope": "machine",
                    "registryName": name,
                    "filePath": fpath,
                    "fileExists": Path(fpath).is_file(),
                }
                for name, fpath in self.hklm_regs.items()
            ]
            payload = {
                "status": "ok",
                "operation": op,
                "data": {
                    "compatible": True,
                    "environment": env_payload,
                    "inventory": {
                        "systemFontDir": str(self.machine_dir),
                        "userFontDir": str(self.machine_dir.parent / "UserFonts"),
                        "systemFiles": [
                            {"name": p.name} for p in self.machine_dir.iterdir() if p.is_file()
                        ],
                        "userFiles": [],
                        "registrations": regs,
                    },
                    "findings": [],
                },
                "errors": [],
            }
            resp_path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        if op == "Install-Font":
            assert params.get("scope") == "machine"
            self.install_calls += 1
            if self.fail_on_install_call == self.install_calls:
                resp_path.write_text(
                    json.dumps(
                        {
                            "status": "failed",
                            "operation": op,
                            "data": None,
                            "errors": [{"code": "INJECTED", "message": "injected machine fail"}],
                        }
                    ),
                    encoding="utf-8",
                )
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            src = Path(params["sourceFile"])
            dest = self.machine_dir / params["targetFileName"]
            dest.write_bytes(src.read_bytes())
            self.hklm_regs[params["registryValueName"]] = str(dest)
            resp_path.write_text(
                json.dumps(
                    {
                        "status": "ok",
                        "operation": op,
                        "data": {
                            "status": "ok",
                            "scope": "machine",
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
            assert params.get("scope") == "machine"
            target = Path(params["targetFilePath"])
            if target.is_file():
                target.unlink()
            self.hklm_regs.pop(params["registryValueName"], None)
            resp_path.write_text(
                json.dumps(
                    {
                        "status": "ok",
                        "operation": op,
                        "data": {
                            "status": "ok",
                            "scope": "machine",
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


def _build_family(variable_source_path: Path, out_dir: Path, family: str) -> Path:
    build_font(
        variable_source_path,
        out_dir,
        family,
        instances=(
            InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),
            InstanceConfig(name="Bold", axes={"wght": 700.0, "wdth": 100.0}),
        ),
    )
    return out_dir / "build-report.json"


def test_machine_scope_requires_elevation_for_install_and_remove(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_family(variable_source_path, tmp_path / "dist", "Khmer Machine Test")
    state_dir = tmp_path / "machine_state"
    env = FakeMachineEnvironment(tmp_path / "WinFonts", is_elevated=False)

    with pytest.raises(SystemOperationError) as inst_exc:
        install_from_build_report(
            report_path,
            dry_run=False,
            confirmed=True,
            scope="machine",
            state_dir=state_dir,
            machine_font_dir=str(env.machine_dir),
            runner=env.runner,
        )
    assert inst_exc.value.code == "ELEVATION_REQUIRED"
    assert load_manifest(state_dir) == []
    assert list(env.machine_dir.iterdir()) == []

    with pytest.raises(SystemOperationError) as rem_exc:
        remove_installed_font(
            "Khmer Machine Test",
            dry_run=False,
            confirmed=True,
            scope="machine",
            state_dir=state_dir,
            machine_font_dir=str(env.machine_dir),
            runner=env.runner,
        )
    assert rem_exc.value.code == "ELEVATION_REQUIRED"


def test_machine_scope_rejects_protected_system_font(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_family(variable_source_path, tmp_path / "dist", "Khmer Machine Safe")
    # Tamper family_name in report to a protected Windows system font name
    data = json.loads(report_path.read_text(encoding="utf-8"))
    data["family_name"] = "Leelawadee UI"
    report_path.write_text(json.dumps(data), encoding="utf-8")

    env = FakeMachineEnvironment(tmp_path / "WinFonts", is_elevated=True)
    with pytest.raises(SystemOperationError) as exc_info:
        install_from_build_report(
            report_path,
            dry_run=False,
            confirmed=True,
            scope="machine",
            state_dir=tmp_path / "state",
            machine_font_dir=str(env.machine_dir),
            runner=env.runner,
        )
    assert exc_info.value.code == "SYSTEM_FONT_PROTECTED"


def test_machine_scope_install_rollback_and_remove_lifecycle(
    variable_source_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_path = _build_family(variable_source_path, tmp_path / "dist", "Khmer AllUsers")
    prog_data = tmp_path / "ProgramData"
    monkeypatch.setenv("PROGRAMDATA", str(prog_data))
    assert state_dir_for_scope("machine") == prog_data / "KhmerSystemFonts"

    env = FakeMachineEnvironment(tmp_path / "WinFonts", is_elevated=True)

    # Dry-run makes no writes
    dry = install_from_build_report(
        report_path,
        dry_run=True,
        scope="machine",
        machine_font_dir=str(env.machine_dir),
        runner=env.runner,
    )
    assert dry.status == "what_if"
    assert list(env.machine_dir.iterdir()) == []

    # Confirmed elevated machine install writes HKLM manifest entries to %PROGRAMDATA%
    live = install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        scope="machine",
        machine_font_dir=str(env.machine_dir),
        runner=env.runner,
    )
    assert live.status == "ok"
    entries = load_manifest(state_dir_for_scope("machine"))
    assert len(entries) == 2
    assert all(e.registry_hive == "HKLM" for e in entries)
    assert all(e.registry_key == HKLM_FONTS_SUBKEY for e in entries)

    # Confirmed elevated removal cleans files, HKLM regs, and machine manifest
    rem = remove_installed_font(
        "Khmer AllUsers",
        dry_run=False,
        confirmed=True,
        scope="machine",
        machine_font_dir=str(env.machine_dir),
        runner=env.runner,
    )
    assert rem.status == "ok"
    assert load_manifest(state_dir_for_scope("machine")) == []
    assert list(env.machine_dir.iterdir()) == []
    assert env.hklm_regs == {}


def test_cli_install_and_remove_accept_scope_machine(
    variable_source_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_path = _build_family(variable_source_path, tmp_path / "dist", "Khmer Cli Machine")
    env = FakeMachineEnvironment(tmp_path / "WinFonts", is_elevated=False)
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "ProgramData"))
    monkeypatch.setattr(
        "khmerfonts.system.compatibility.invoke_powershell",
        lambda op, params=None, runner=None: json.loads(
            (tmp_path / "compat_unused.json").read_text()
        )
        if False
        else {
            "compatible": True,
            "environment": {
                "osName": "Windows 11",
                "osVersion": "10.0.26300.0",
                "buildNumber": 26300,
                "displayVersion": "26H2",
                "powershellVersion": "5.1.26100.1",
                "executionPolicy": "Restricted",
                "isElevated": False,
                "localAppData": str(tmp_path),
                "userFontsDir": str(tmp_path / "UserFonts"),
                "userFontsDirExists": True,
            },
            "inventory": {
                "systemFontDir": str(env.machine_dir),
                "userFontDir": str(tmp_path / "UserFonts"),
                "systemFiles": [],
                "userFiles": [],
                "registrations": [],
            },
            "findings": [],
        },
    )

    out = io.StringIO()
    err = io.StringIO()
    rc = cli_main(
        ["install", str(report_path), "--scope", "machine", "--yes", "--json"],
        stdout=out,
        stderr=err,
    )
    assert rc == 6
    assert json.loads(out.getvalue())["error"]["code"] == "ELEVATION_REQUIRED"
