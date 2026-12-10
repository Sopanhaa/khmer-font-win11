"""Phase 4.3 tests: interrupted operations (hard process termination & KeyboardInterrupt)."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from khmerfonts.cli import main as cli_main
from khmerfonts.errors import RollbackRequiredError, SystemOperationError
from khmerfonts.fontengine.build import build_font
from khmerfonts.model import InstanceConfig
from khmerfonts.system.manifest import load_journal, load_manifest, pending_journal_entries
from khmerfonts.system.operations import (
    inspect_pending_journal,
    install_from_build_report,
    remove_installed_font,
)
from tests.test_system_operations import FakeWindowsEnvironment


def _build_two_weight_family(variable_source_path: Path, out_dir: Path, family: str) -> Path:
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


def test_hard_kill_during_install_blocks_subsequent_runs_and_diagnoses_state(
    variable_source_path: Path, tmp_path: Path
) -> None:
    """Simulate process kill (os._exit) after font 1 of 2 during install, then re-run tool."""
    report_path = _build_two_weight_family(variable_source_path, tmp_path / "dist", "Khmer Crash Inst")
    state_dir = tmp_path / "state"
    user_dir = tmp_path / "UserFonts"

    child_code = f"""
import os, sys
from pathlib import Path
from khmerfonts.system.operations import install_from_build_report
from tests.test_system_operations import FakeWindowsEnvironment

env = FakeWindowsEnvironment(Path({str(user_dir)!r}))
def crashing_runner(cmd, **kwargs):
    res = env.runner(cmd, **kwargs)
    if env.install_calls == 1:
        os._exit(137)
    return res

install_from_build_report(
    Path({str(report_path)!r}),
    dry_run=False,
    confirmed=True,
    state_dir=Path({str(state_dir)!r}),
    user_font_dir=str(env.user_dir),
    runner=crashing_runner,
)
"""
    proc = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True)
    assert proc.returncode == 137

    # Journal stayed 'planned'; 1 font was written to disk before kill; manifest still empty.
    pending = pending_journal_entries(state_dir)
    assert len(pending) == 1
    assert pending[0].operation == "install"
    assert pending[0].state == "planned"
    assert load_manifest(state_dir) == []

    diag = inspect_pending_journal(state_dir)
    assert len(diag) == 1
    on_disk = [t for t in diag[0]["targets"] if t["file_exists_on_disk"]]
    missing = [t for t in diag[0]["targets"] if not t["file_exists_on_disk"]]
    assert len(on_disk) == 1
    assert len(missing) == 1
    assert all(not t["present_in_manifest"] for t in diag[0]["targets"])

    # Re-running the tool must refuse with RollbackRequiredError (exit code 7 via CLI).
    env = FakeWindowsEnvironment(user_dir)
    with pytest.raises(RollbackRequiredError) as exc_info:
        install_from_build_report(
            report_path,
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            user_font_dir=str(user_dir),
            runner=env.runner,
        )
    assert exc_info.value.code == "INTERRUPTED_OPERATION_PENDING"

    # CLI also returns exit code 7 when LOCALAPPDATA points to the crashed state dir.
    local_root = tmp_path / "localappdata"
    app_state = local_root / "KhmerSystemFonts"
    app_state.mkdir(parents=True)
    (app_state / "journal.json").write_text(
        (state_dir / "journal.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    out = io.StringIO()
    err = io.StringIO()
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("LOCALAPPDATA", str(local_root))
        rc = cli_main(["install", str(report_path), "--yes", "--json"], stdout=out, stderr=err)
    assert rc == 7
    assert json.loads(out.getvalue())["error"]["code"] == "INTERRUPTED_OPERATION_PENDING"


def test_hard_kill_during_remove_blocks_subsequent_runs_and_diagnoses_state(
    variable_source_path: Path, tmp_path: Path
) -> None:
    """Simulate process kill (os._exit) after font 1 of 2 during remove, then re-run tool."""
    report_path = _build_two_weight_family(variable_source_path, tmp_path / "dist", "Khmer Crash Rem")
    state_dir = tmp_path / "state"
    user_dir = tmp_path / "UserFonts"

    env = FakeWindowsEnvironment(user_dir)
    install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(user_dir),
        runner=env.runner,
    )
    assert len(load_manifest(state_dir)) == 2

    child_code = f"""
import os
from pathlib import Path
from khmerfonts.system.operations import remove_installed_font
from tests.test_system_operations import FakeWindowsEnvironment

env = FakeWindowsEnvironment(Path({str(user_dir)!r}))
removed = 0
def crashing_remove_runner(cmd, **kwargs):
    global removed
    removed += 1
    if removed == 2:
        os._exit(137)
    return env.runner(cmd, **kwargs)

remove_installed_font(
    "Khmer Crash Rem",
    dry_run=False,
    confirmed=True,
    state_dir=Path({str(state_dir)!r}),
    user_font_dir=str(env.user_dir),
    runner=crashing_remove_runner,
)
"""
    proc = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True)
    assert proc.returncode == 137

    pending = pending_journal_entries(state_dir)
    assert len(pending) == 1
    assert pending[0].operation == "remove"
    assert pending[0].state == "planned"
    assert len(load_manifest(state_dir)) == 1

    diag = inspect_pending_journal(state_dir)
    assert len(diag) == 1
    still_on_disk = [t for t in diag[0]["targets"] if t["file_exists_on_disk"]]
    removed_from_disk = [t for t in diag[0]["targets"] if not t["file_exists_on_disk"]]
    assert len(still_on_disk) == 1
    assert len(removed_from_disk) == 1
    assert still_on_disk[0]["present_in_manifest"] is True
    assert removed_from_disk[0]["present_in_manifest"] is False

    with pytest.raises(RollbackRequiredError) as exc_info:
        remove_installed_font(
            "Khmer Crash Rem",
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            user_font_dir=str(user_dir),
            runner=env.runner,
        )
    assert exc_info.value.code == "INTERRUPTED_OPERATION_PENDING"


def test_keyboard_interrupt_during_install_rolls_back_cleanly(
    variable_source_path: Path, tmp_path: Path
) -> None:
    """Ctrl+C (KeyboardInterrupt) mid-install rolls back font 1 and records 'rolled_back'."""
    report_path = _build_two_weight_family(variable_source_path, tmp_path / "dist", "Khmer CtrlC Inst")
    state_dir = tmp_path / "state"
    env = FakeWindowsEnvironment(tmp_path / "UserFonts")

    def interrupt_on_second(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        req_op = json.loads(Path(cmd[cmd.index("-RequestFile") + 1]).read_text(encoding="utf-8"))["operation"]
        if env.install_calls == 1 and req_op == "Install-Font":
            raise KeyboardInterrupt()
        return env.runner(cmd, **kwargs)

    with pytest.raises(SystemOperationError) as exc_info:
        install_from_build_report(
            report_path,
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            user_font_dir=str(env.user_dir),
            runner=interrupt_on_second,
        )
    assert exc_info.value.code == "INSTALL_ROLLED_BACK"
    assert list(env.user_dir.iterdir()) == []
    assert env.hkcu_regs == {}
    assert load_manifest(state_dir) == []
    assert pending_journal_entries(state_dir) == []
    assert load_journal(state_dir)[-1].state == "rolled_back"


def test_keyboard_interrupt_during_remove_marks_needs_attention(
    variable_source_path: Path, tmp_path: Path
) -> None:
    """Ctrl+C (KeyboardInterrupt) mid-remove transitions journal to 'needs_attention'."""
    report_path = _build_two_weight_family(variable_source_path, tmp_path / "dist", "Khmer CtrlC Rem")
    state_dir = tmp_path / "state"
    env = FakeWindowsEnvironment(tmp_path / "UserFonts")

    install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(env.user_dir),
        runner=env.runner,
    )

    remove_calls = 0

    def interrupt_on_second_remove(
        cmd: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        nonlocal remove_calls
        req_op = json.loads(Path(cmd[cmd.index("-RequestFile") + 1]).read_text(encoding="utf-8"))["operation"]
        if req_op == "Remove-Font":
            remove_calls += 1
            if remove_calls == 2:
                raise KeyboardInterrupt()
        return env.runner(cmd, **kwargs)

    with pytest.raises(RollbackRequiredError) as exc_info:
        remove_installed_font(
            "Khmer CtrlC Rem",
            dry_run=False,
            confirmed=True,
            state_dir=state_dir,
            user_font_dir=str(env.user_dir),
            runner=interrupt_on_second_remove,
        )
    assert exc_info.value.code == "REMOVE_NEEDS_ATTENTION"
    pending = pending_journal_entries(state_dir)
    assert len(pending) == 1
    assert pending[0].state == "needs_attention"
