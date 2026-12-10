"""Tests for khmerfonts/system/backup.py and PowerShell New-Backup."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from khmerfonts.errors import SystemOperationError
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.psbridge import invoke_powershell
from khmerfonts.system.backup import create_backup
from khmerfonts.system.operations import install_from_build_report
from tests.test_system_operations import FakeWindowsEnvironment, _build_test_family


def _backup_runner(fake_env: FakeWindowsEnvironment):
    def runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        req_path = Path(cmd[cmd.index("-RequestFile") + 1])
        resp_path = Path(cmd[cmd.index("-ResponseFile") + 1])
        req = json.loads(req_path.read_text(encoding="utf-8"))
        op = req["operation"]
        if op == "New-Backup":
            params = req["params"]
            bdir = Path(params["backupDir"])
            bdir.mkdir(parents=True, exist_ok=True)
            for item in params["items"]:
                shutil.copy2(item["sourceFile"], bdir / item["backupFile"])
            resp_path.write_text(
                json.dumps(
                    {
                        "status": "ok",
                        "operation": op,
                        "data": {"status": "ok", "backupDir": str(bdir)},
                        "errors": [],
                    }
                ),
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return fake_env.runner(cmd, **kwargs)

    return runner


def test_backup_creates_byte_identical_copies_and_is_reproducible(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_test_family(variable_source_path, tmp_path / "build", family="Khmer System Backup")
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    runner = _backup_runner(fake_env)

    install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )

    b1 = create_backup(
        "Khmer System Backup",
        backup_id="snap-1",
        created_at="2026-12-10T00:00:00Z",
        state_dir=state_dir,
        backup_root=tmp_path / "backups",
        runner=runner,
    )
    b2 = create_backup(
        "Khmer System Backup",
        backup_id="snap-2",
        created_at="2026-12-10T00:00:00Z",
        state_dir=state_dir,
        backup_root=tmp_path / "backups",
        runner=runner,
    )

    assert len(b1.entries) == 2
    for entry in b1.entries:
        orig = Path(entry.original_path)
        copied = Path(b1.backup_dir) / entry.backup_file
        assert copied.read_bytes() == orig.read_bytes()
        assert file_sha256(copied) == entry.sha256

    # Reproducible backup files & manifest entry hashes
    assert [e.sha256 for e in b1.entries] == [e.sha256 for e in b2.entries]
    assert (Path(b1.backup_dir) / "manifest.json").is_file()


def test_backup_rejects_unmanaged_corrupted_and_path_traversal(
    variable_source_path: Path, tmp_path: Path
) -> None:
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    runner = _backup_runner(fake_env)

    # No managed fonts yet
    with pytest.raises(SystemOperationError) as empty_exc:
        create_backup(state_dir=state_dir, runner=runner)
    assert empty_exc.value.code == "NO_MANAGED_FONTS"

    report_path = _build_test_family(variable_source_path, tmp_path / "build", family="Khmer System BkpErr")
    install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )

    # Unmanaged family
    with pytest.raises(SystemOperationError) as unmanaged:
        create_backup("Leelawadee UI", state_dir=state_dir, runner=runner)
    assert unmanaged.value.code == "NOT_IN_MANIFEST"

    # Path traversal backup_id
    with pytest.raises(SystemOperationError) as traversal:
        create_backup("Khmer System BkpErr", backup_id="../escape", state_dir=state_dir, runner=runner)
    assert traversal.value.code == "BACKUP_INVALID_ID"

    # Tampered installed font -> refused
    (fake_env.user_dir / "KhmerSystemBkpErr-Regular.ttf").write_bytes(b"corrupted")
    with pytest.raises(SystemOperationError) as tampered:
        create_backup("Khmer System BkpErr", backup_id="snap-bad", state_dir=state_dir, runner=runner)
    assert tampered.value.code == "MANIFEST_HASH_MISMATCH"


def test_real_powershell_new_backup_and_path_traversal_guard(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    if sys.platform != "win32":
        pytest.skip("Windows PowerShell required")

    backup_dir = tmp_path / "backups" / "real-snap"
    res = invoke_powershell(
        "New-Backup",
        {
            "backupDir": str(backup_dir),
            "items": [
                {
                    "sourceFile": str(valid_khmer_ttf_path),
                    "backupFile": "ValidKhmer.ttf",
                    "expectedSha256": file_sha256(valid_khmer_ttf_path),
                }
            ],
        },
    )
    assert res["status"] == "ok"
    assert (backup_dir / "ValidKhmer.ttf").read_bytes() == valid_khmer_ttf_path.read_bytes()

    with pytest.raises(SystemOperationError) as trav:
        invoke_powershell(
            "New-Backup",
            {
                "backupDir": str(tmp_path / "backups" / "bad-snap"),
                "items": [
                    {
                        "sourceFile": str(valid_khmer_ttf_path),
                        "backupFile": r"..\escape.ttf",
                        "expectedSha256": file_sha256(valid_khmer_ttf_path),
                    }
                ],
            },
        )
    assert "PATH_TRAVERSAL_REJECTED" in str(trav.value)
