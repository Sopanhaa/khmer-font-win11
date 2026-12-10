"""Phase 3.13 integration tests: real Noto Sans Khmer v2.004, full lifecycle, safety, and -WhatIf."""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

import pytest

from khmerfonts.cli import main as cli_main
from khmerfonts.errors import (
    BuildError,
    ConfigError,
    FontLoadError,
    RollbackRequiredError,
    SystemOperationError,
)
from khmerfonts.fontengine.build import build_font
from khmerfonts.fontengine.export import validate_and_export_font
from khmerfonts.fontengine.load import load_font
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.fontengine.shaping import compare_shaping
from khmerfonts.model import InstanceConfig, JournalEntry
from khmerfonts.psbridge import invoke_powershell
from khmerfonts.system.backup import create_backup
from khmerfonts.system.inventory import find_family_collisions, get_inventory
from khmerfonts.system.manifest import load_journal, load_manifest, upsert_journal_entry
from khmerfonts.system.operations import install_from_build_report, remove_installed_font
from khmerfonts.system.restore import restore_backup
from tests.test_restore import _full_runner
from tests.test_system_operations import FakeWindowsEnvironment


def _locate_noto_sans_khmer() -> tuple[Path | None, Path | None]:
    env_override = os.environ.get("KHMERFONTS_NOTO_PATH")
    vf = (
        Path(env_override)
        if env_override
        else Path.home()
        / "Downloads"
        / "Noto_Sans_Khmer"
        / "NotoSansKhmer-VariableFont_wdth,wght.ttf"
    )
    if not vf.is_file():
        return None, None
    ofl = vf.parent / "OFL.txt"
    return vf, (ofl if ofl.is_file() else None)


@pytest.mark.integration
def test_noto_inspect_and_validate_cli() -> None:
    noto_vf, _ = _locate_noto_sans_khmer()
    if noto_vf is None:
        pytest.skip("Noto Sans Khmer v2.004 not present locally")

    before_sha = file_sha256(noto_vf)

    out_ins = io.StringIO()
    rc_ins = cli_main(["inspect", str(noto_vf), "--json"], stdout=out_ins, stderr=io.StringIO())
    assert rc_ins == 0
    ins_data = json.loads(out_ins.getvalue())
    assert ins_data["font_info"]["is_variable"] is True
    assert ins_data["coverage"]["khmer_block_present_count"] == 114
    assert ins_data["coverage"]["khmer_symbols_present_count"] == 32
    assert set(ins_data["layout"]["gsub"]["features"]) >= {"pref", "blwf", "abvf", "pstf"}

    out_val = io.StringIO()
    rc_val = cli_main(["validate", str(noto_vf), "--json"], stdout=out_val, stderr=io.StringIO())
    assert rc_val == 0
    assert json.loads(out_val.getvalue())["validation"]["is_valid"] is True
    assert file_sha256(noto_vf) == before_sha


@pytest.mark.integration
def test_noto_build_instancing_renaming_shaping_and_reproducibility(
    tmp_path: Path,
) -> None:
    noto_vf, noto_ofl = _locate_noto_sans_khmer()
    if noto_vf is None:
        pytest.skip("Noto Sans Khmer v2.004 not present locally")

    before_sha = file_sha256(noto_vf)
    instances = (
        InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),
        InstanceConfig(name="Bold", axes={"wght": 700.0, "wdth": 100.0}),
    )
    licenses = (noto_ofl,) if noto_ofl is not None else ()

    r1 = build_font(
        noto_vf,
        tmp_path / "run1",
        "Khmer System Noto QA",
        instances=instances,
        license_files=licenses,
    )
    r2 = build_font(
        noto_vf,
        tmp_path / "run2",
        "Khmer System Noto QA",
        instances=instances,
        license_files=licenses,
    )

    assert r1.status == "ok" and r2.status == "ok"
    assert len(r1.artifacts) == 2
    assert [a.output_sha256 for a in r1.artifacts] == [a.output_sha256 for a in r2.artifacts]

    for art, inst in zip(r1.artifacts, instances):
        assert art.font_info.is_variable is False
        assert art.font_info.names["family"] == "Khmer System Noto QA"
        assert art.font_info.names["subfamily"] == inst.name
        assert "Open Font License" in art.font_info.names.get("license", "")
        assert art.shaping.passed is True
        assert art.shaping.corpus_reviewed is False
        assert art.shaping.total_cases == 12

        # Independent shaping verification against the exported file on disk
        recheck = compare_shaping(
            noto_vf,
            Path(art.output_path),
            source_variations=inst.axes,
            strict=True,
        )
        assert recheck.passed is True

    assert file_sha256(noto_vf) == before_sha


@pytest.mark.integration
def test_noto_full_lifecycle_build_install_backup_remove_restore(
    tmp_path: Path,
) -> None:
    noto_vf, noto_ofl = _locate_noto_sans_khmer()
    if noto_vf is None:
        pytest.skip("Noto Sans Khmer v2.004 not present locally")

    build_dir = tmp_path / "dist"
    state_dir = tmp_path / "state"
    backups_dir = tmp_path / "backups"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    runner = _full_runner(fake_env)

    build_report = build_font(
        noto_vf,
        build_dir,
        "Khmer System Lifecycle",
        instances=(
            InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),
            InstanceConfig(name="Bold", axes={"wght": 700.0, "wdth": 100.0}),
        ),
        license_files=(noto_ofl,) if noto_ofl is not None else (),
    )
    report_path = Path(build_report.report_path)

    # 1. Install per-user (isolated fake env)
    inst_res = install_from_build_report(
        report_path,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )
    assert inst_res.status == "ok"
    assert len(load_manifest(state_dir)) == 2

    # 2. Verify inventory detects installed family
    inv = get_inventory(runner=runner)
    assert len(find_family_collisions(inv, "Khmer System Lifecycle")) == 2

    # 3. Create backup
    backup = create_backup(
        "Khmer System Lifecycle",
        backup_id="lifecycle-snap",
        state_dir=state_dir,
        backup_root=backups_dir,
        runner=runner,
    )
    assert len(backup.entries) == 2

    # 4. Remove managed fonts
    rm_res = remove_installed_font(
        "Khmer System Lifecycle",
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )
    assert rm_res.status == "ok"
    assert load_manifest(state_dir) == []
    assert list(fake_env.user_dir.iterdir()) == []

    # 5. Restore from backup and verify hashes & manifest
    restore_res = restore_backup(
        backup.backup_dir,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(fake_env.user_dir),
        runner=runner,
    )
    assert restore_res.status == "ok"
    restored_manifest = load_manifest(state_dir)
    assert len(restored_manifest) == 2
    built_hashes = {a.output_sha256 for a in build_report.artifacts}
    restored_hashes = {file_sha256(Path(e.file_path)) for e in restored_manifest}
    assert restored_hashes == built_hashes
    assert all(j.state == "completed" for j in load_journal(state_dir))


def test_safety_and_failure_matrix(
    valid_khmer_ttf_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Corrupted font rejected
    corrupt = tmp_path / "corrupt.ttf"
    corrupt.write_bytes(b"\x00\x01\x00\x00" + b"\xff" * 24)
    with pytest.raises(FontLoadError):
        load_font(corrupt)

    # 2. Invalid manifest rejected
    bad_state = tmp_path / "bad_state"
    bad_state.mkdir()
    (bad_state / "manifest.json").write_text('{"entries": "not-a-list"}', encoding="utf-8")
    with pytest.raises(ConfigError):
        load_manifest(bad_state)

    # 3. Export into %WINDIR%\Fonts rejected
    fake_win = tmp_path / "WinDir"
    monkeypatch.setenv("WINDIR", str(fake_win))
    with pytest.raises(BuildError) as win_exc:
        validate_and_export_font(valid_khmer_ttf_path.read_bytes(), fake_win / "Fonts" / "Test.ttf")
    assert win_exc.value.code == "EXPORT_FORBIDDEN_PATH"

    # 4. Path traversal backup ID rejected
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    runner = _full_runner(fake_env)
    with pytest.raises(SystemOperationError):
        create_backup(backup_id="../bad", state_dir=state_dir, runner=runner)

    # 5. Interrupted journal blocks new operations
    upsert_journal_entry(
        JournalEntry(
            operation_id="interrupted-qa",
            operation="install",
            state="needs_attention",
            timestamp="2026-12-10T00:00:00Z",
            target_family="Any",
            planned_changes=("copy",),
            completed_changes=(),
            errors=("locked",),
        ),
        state_dir,
    )
    with pytest.raises(RollbackRequiredError):
        remove_installed_font("Any", state_dir=state_dir, runner=runner)


@pytest.mark.windows_whatif
def test_opt_in_real_windows_kfs_whatif(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    """Opt-in test running real ps/kfs.ps1 in read-only and -WhatIf mode on Windows."""
    if sys.platform != "win32":
        pytest.skip("Windows required")
    if os.environ.get("KHMERFONTS_RUN_WINDOWS_WHATIF") != "1":
        pytest.skip("Set KHMERFONTS_RUN_WINDOWS_WHATIF=1 to run opt-in Windows -WhatIf test")

    env = invoke_powershell("Get-Environment")
    assert env["buildNumber"] >= 17763

    compat = invoke_powershell("Test-Compatibility", {"familyName": "Khmer System QA NonExistent"})
    assert compat["compatible"] is True

    user_dir = tmp_path / "WhatIfFonts"
    user_dir.mkdir()
    whatif_install = invoke_powershell(
        "Install-Font",
        {
            "sourceFile": str(valid_khmer_ttf_path),
            "targetFileName": "WhatIfTest.ttf",
            "registryValueName": "Khmer System QA WhatIf (TrueType)",
            "familyName": "Khmer System QA WhatIf",
            "expectedSha256": file_sha256(valid_khmer_ttf_path),
            "userFontDir": str(user_dir),
            "hkcuFontsKey": r"HKCU:\Software\KhmerFontsWhatIfNonExistent",
            "skipSessionLoad": True,
            "whatIf": True,
        },
    )
    assert whatif_install["status"] == "what_if"
    assert list(user_dir.iterdir()) == []
