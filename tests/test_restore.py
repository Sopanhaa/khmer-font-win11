"""Tests for khmerfonts/system/restore.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from khmerfonts.errors import ConfigError, RollbackRequiredError, SystemOperationError
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.model import JournalEntry
from khmerfonts.psbridge import invoke_powershell
from khmerfonts.system.backup import create_backup
from khmerfonts.system.manifest import load_journal, load_manifest, upsert_journal_entry
from khmerfonts.system.operations import install_from_build_report, remove_installed_font
from khmerfonts.system.restore import restore_backup
from tests.test_backup import _backup_runner
from tests.test_system_operations import FakeWindowsEnvironment, _build_test_family


def _full_runner(fake_env: FakeWindowsEnvironment):
    bkp_runner = _backup_runner(fake_env)

    def runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        req_path = Path(cmd[cmd.index("-RequestFile") + 1])
        resp_path = Path(cmd[cmd.index("-ResponseFile") + 1])
        req = json.loads(req_path.read_text(encoding="utf-8"))
        op = req["operation"]
        params = req.get("params") or {}
        if op == "Restore-Backup":
            fake_env.install_calls += 1
            if fake_env.fail_on_install_call == fake_env.install_calls:
                resp_path.write_text(
                    json.dumps(
                        {
                            "status": "failed",
                            "operation": op,
                            "data": None,
                            "errors": [{"code": "INJECTED", "message": "injected restore failure"}],
                        }
                    ),
                    encoding="utf-8",
                )
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            src = Path(params["backupFile"])
            dest = fake_env.user_dir / params["targetFileName"]
            dest.write_bytes(src.read_bytes())
            fake_env.hkcu_regs[params["registryValueName"]] = str(dest)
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
        return bkp_runner(cmd, **kwargs)

    return runner


def test_backup_remove_and_restore_roundtrip(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_test_family(variable_source_path, tmp_path / "build", family="Khmer System Restore")
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    runner = _full_runner(fake_env)

    install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )
    backup = create_backup(
        "Khmer System Restore",
        backup_id="b1",
        state_dir=state_dir,
        backup_root=tmp_path / "backups",
        runner=runner,
    )
    remove_installed_font(
        "Khmer System Restore",
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )
    assert load_manifest(state_dir) == []

    # Dry-run restore
    dry = restore_backup(backup.backup_dir, dry_run=True, state_dir=state_dir, runner=runner)
    assert dry.status == "what_if"
    assert len(dry.planned_changes) == 2
    assert load_manifest(state_dir) == []

    # Confirmed restore
    restored = restore_backup(
        backup.backup_dir,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )
    assert restored.status == "ok"
    assert len(restored.manifest_entries) == 2
    assert len(load_manifest(state_dir)) == 2
    assert len(fake_env.hkcu_regs) == 2
    assert load_journal(state_dir)[-1].state == "completed"


def test_restore_rejects_corrupted_hash_traversal_and_non_hkcu(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_test_family(variable_source_path, tmp_path / "build", family="Khmer System BadBkp")
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    runner = _full_runner(fake_env)

    install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )
    backup = create_backup(
        "Khmer System BadBkp",
        backup_id="b-bad",
        state_dir=state_dir,
        backup_root=tmp_path / "backups",
        runner=runner,
    )
    remove_installed_font(
        "Khmer System BadBkp",
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )

    bdir = Path(backup.backup_dir)
    manifest_file = bdir / "manifest.json"
    orig_manifest = manifest_file.read_text(encoding="utf-8")

    # 1. Tamper with backup font file -> hash mismatch
    font_file = bdir / backup.entries[0].backup_file
    orig_bytes = font_file.read_bytes()
    font_file.write_bytes(b"corrupt")
    with pytest.raises(SystemOperationError) as hash_exc:
        restore_backup(bdir, state_dir=state_dir, runner=runner)
    assert hash_exc.value.code == "BACKUP_HASH_MISMATCH"
    font_file.write_bytes(orig_bytes)

    # 2. Path traversal in backup_file
    parsed = json.loads(orig_manifest)
    parsed["entries"][0]["backup_file"] = "../escape.ttf"
    manifest_file.write_text(json.dumps(parsed), encoding="utf-8")
    with pytest.raises(SystemOperationError) as trav_exc:
        restore_backup(bdir, state_dir=state_dir, runner=runner)
    assert trav_exc.value.code == "BACKUP_PATH_TRAVERSAL"

    # 3. Non-HKCU hive in backup manifest -> refused
    parsed = json.loads(orig_manifest)
    parsed["entries"][0]["registry_hive"] = "HKLM"
    manifest_file.write_text(json.dumps(parsed), encoding="utf-8")
    with pytest.raises(SystemOperationError) as hklm_exc:
        restore_backup(bdir, state_dir=state_dir, runner=runner)
    assert hklm_exc.value.code == "RESTORE_NON_HKCU_FORBIDDEN"

    # 4. Corrupt JSON manifest
    manifest_file.write_text("{corrupt", encoding="utf-8")
    with pytest.raises(ConfigError) as cfg_exc:
        restore_backup(bdir, state_dir=state_dir, runner=runner)
    assert cfg_exc.value.code == "BACKUP_MANIFEST_CORRUPT"


def test_restore_rejects_existing_target_collision_and_rolls_back_on_failure(
    variable_source_path: Path, tmp_path: Path
) -> None:
    report_path = _build_test_family(variable_source_path, tmp_path / "build", family="Khmer System Col")
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    runner = _full_runner(fake_env)

    install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )
    backup = create_backup(
        "Khmer System Col",
        backup_id="b-col",
        state_dir=state_dir,
        backup_root=tmp_path / "backups",
        runner=runner,
    )
    remove_installed_font(
        "Khmer System Col",
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )

    # Unmanaged file collision on disk -> refused
    unmanaged = fake_env.user_dir / "KhmerSystemCol-Regular.ttf"
    unmanaged.write_bytes(b"unmanaged")
    with pytest.raises(SystemOperationError) as col_exc:
        restore_backup(
            backup.backup_dir,
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            user_font_dir=str(fake_env.user_dir),
            runner=runner,
        )
    assert col_exc.value.code == "TARGET_ALREADY_EXISTS"
    unmanaged.unlink()

    # Rollback on second font restore failure
    fake_env.install_calls = 0
    fake_env.fail_on_install_call = 2
    with pytest.raises(SystemOperationError):
        restore_backup(
            backup.backup_dir,
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            user_font_dir=str(fake_env.user_dir),
            runner=runner,
        )
    assert list(fake_env.user_dir.iterdir()) == []
    assert fake_env.hkcu_regs == {}
    assert load_manifest(state_dir) == []
    assert load_journal(state_dir)[-1].state == "rolled_back"

    # Interrupted journal entry blocks restore
    upsert_journal_entry(
        JournalEntry(
            operation_id="pending-op",
            operation="restore",
            state="planned",
            timestamp="2026-12-10T00:00:00Z",
            target_family="Khmer System Col",
            planned_changes=("restore",),
            completed_changes=(),
            errors=(),
        ),
        state_dir,
    )
    with pytest.raises(RollbackRequiredError):
        restore_backup(backup.backup_dir, state_dir=state_dir, runner=runner)


def test_real_powershell_restore_backup_whatif(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    if sys.platform != "win32":
        pytest.skip("Windows PowerShell required")

    user_dir = tmp_path / "UserFonts"
    user_dir.mkdir()
    res = invoke_powershell(
        "Restore-Backup",
        {
            "backupFile": str(valid_khmer_ttf_path),
            "targetFileName": "ValidKhmer.ttf",
            "registryValueName": "Synthetic Khmer (TrueType)",
            "familyName": "Synthetic Khmer",
            "expectedSha256": file_sha256(valid_khmer_ttf_path),
            "userFontDir": str(user_dir),
            "hkcuFontsKey": r"HKCU:\Software\KhmerFontsNonExistentTestKey",
            "skipSessionLoad": True,
            "whatIf": True,
        },
    )
    assert res["status"] == "what_if"
    assert list(user_dir.iterdir()) == []
