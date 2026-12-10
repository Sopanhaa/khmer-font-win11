"""Tests for task 3.5: CLI inspect and validate commands."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

from khmerfonts.cli import main
from tests.conftest import build_synthetic_ttf


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_cli_inspect_text_and_json_valid_font(valid_khmer_ttf_path: Path) -> None:
    before_hash = _sha256(valid_khmer_ttf_path)

    out_text = io.StringIO()
    err_text = io.StringIO()
    rc_text = main(["inspect", str(valid_khmer_ttf_path)], stdout=out_text, stderr=err_text)
    assert rc_text == 0
    assert "Synthetic Khmer" in out_text.getvalue()
    assert "Validation: PASS" in out_text.getvalue()

    out_json = io.StringIO()
    err_json = io.StringIO()
    rc_json = main(
        ["inspect", str(valid_khmer_ttf_path), "--json"],
        stdout=out_json,
        stderr=err_json,
    )
    assert rc_json == 0
    payload = json.loads(out_json.getvalue())
    assert payload["font_info"]["outline_format"] == "glyf"
    assert payload["coverage"]["khmer_block_present_count"] == 114
    assert payload["validation"]["is_valid"] is True

    assert _sha256(valid_khmer_ttf_path) == before_hash


def test_cli_validate_pass_and_fail_exit_codes(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    out_pass = io.StringIO()
    rc_pass = main(["validate", str(valid_khmer_ttf_path)], stdout=out_pass, stderr=io.StringIO())
    assert rc_pass == 0

    # Font missing GSUB and Khmer coverage fails validation with exit code 2
    bad_font = build_synthetic_ttf(codepoints=[0x1780])
    bad_path = tmp_path / "Incomplete.ttf"
    bad_font.save(bad_path)
    bad_font.close()
    before_hash = _sha256(bad_path)

    out_fail = io.StringIO()
    err_fail = io.StringIO()
    rc_fail = main(["validate", str(bad_path), "--json"], stdout=out_fail, stderr=err_fail)
    assert rc_fail == 2
    payload = json.loads(out_fail.getvalue())
    assert payload["validation"]["is_valid"] is False
    assert payload["validation"]["error_count"] >= 2
    assert _sha256(bad_path) == before_hash


def test_cli_missing_and_malformed_font_exit_code_1(tmp_path: Path) -> None:
    out = io.StringIO()
    err = io.StringIO()
    rc_missing = main(
        ["inspect", str(tmp_path / "missing.ttf"), "--json"],
        stdout=out,
        stderr=err,
    )
    assert rc_missing == 1
    payload = json.loads(out.getvalue())
    assert payload["error"]["code"] == "FONT_NOT_FOUND"

    malformed = tmp_path / "malformed.ttf"
    malformed.write_bytes(b"corrupt")
    rc_bad = main(["validate", str(malformed)], stdout=io.StringIO(), stderr=io.StringIO())
    assert rc_bad == 1


def test_cli_invalid_config_and_arguments_exit_code_1(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    bad_cfg = tmp_path / "bad_profile.json"
    bad_cfg.write_text('{"schemaVersion": 1, "unknownField": true}', encoding="utf-8")

    err = io.StringIO()
    rc_cfg = main(
        ["--config", str(bad_cfg), "inspect", str(valid_khmer_ttf_path)],
        stdout=io.StringIO(),
        stderr=err,
    )
    assert rc_cfg == 1
    assert "CONFIG_UNKNOWN_KEY" in err.getvalue()

    try:
        main(["unknown-subcommand"])
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("Expected SystemExit on invalid CLI subcommand")


def test_cli_build_succeeds_and_writes_artifacts(
    variable_source_path: Path, tmp_path: Path
) -> None:
    out_dir = tmp_path / "cli_out"
    corpus_file = tmp_path / "corpus.json"
    corpus_file.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "corpusName": "synthetic-cli",
                "reviewedByNative": False,
                "cases": [
                    {"id": "ka", "category": "base", "text": "\u1780", "scripts": ["Khmer"]},
                    {
                        "id": "pref_ro",
                        "category": "pref",
                        "text": "\u178f\u17d2\u179a",
                        "scripts": ["Khmer"],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    profile = tmp_path / "profile.json"
    profile.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "source": str(variable_source_path),
                "outputDirectory": str(out_dir),
                "familyName": "Khmer System CLI",
                "instances": [
                    {"name": "Regular", "axes": {"wght": 400, "wdth": 100}},
                    {"name": "Bold", "axes": {"wght": 700, "wdth": 100}},
                ],
                "keepScripts": ["Khmer", "Latin"],
                "verification": {"corpus": str(corpus_file)},
                "install": {"scope": "user", "strategy": "auto"},
            }
        ),
        encoding="utf-8",
    )

    out = io.StringIO()
    err = io.StringIO()
    rc = main(["build", str(profile), "--json"], stdout=out, stderr=err)
    assert rc == 0
    payload = json.loads(out.getvalue())
    assert payload["status"] == "ok"
    assert len(payload["artifacts"]) == 2
    assert (out_dir / "KhmerSystemCLI-Regular.ttf").is_file()
    assert (out_dir / "KhmerSystemCLI-Bold.ttf").is_file()
    assert (out_dir / "build-report.json").is_file()


def test_cli_build_failure_exit_codes(
    static_source_path: Path, tmp_path: Path
) -> None:
    # Bad config -> exit 1
    rc_bad_cfg = main(
        ["build", str(tmp_path / "missing.json")],
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert rc_bad_cfg == 1

    # Collision with Windows family -> BuildError -> exit 3
    bad_profile = tmp_path / "collision.json"
    bad_profile.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "source": str(static_source_path),
                "outputDirectory": str(tmp_path / "out_fail"),
                "familyName": "Leelawadee UI",
            }
        ),
        encoding="utf-8",
    )
    out = io.StringIO()
    rc_build_err = main(["build", str(bad_profile), "--json"], stdout=out, stderr=io.StringIO())
    assert rc_build_err == 3
    err_payload = json.loads(out.getvalue())
    assert err_payload["error"]["code"] == "NAME_COLLISION"


def test_cli_status_text_json_and_unsupported_platform(
    monkeypatch,
) -> None:
    fake_payload = {
        "environment": {
            "osName": "Windows 11",
            "osVersion": "10.0.26300.0",
            "buildNumber": 26300,
            "displayVersion": "26H2",
            "powershellVersion": "5.1.26100.1",
            "executionPolicy": "Restricted",
            "isElevated": False,
            "localAppData": "C:\\Users\\Test\\AppData\\Local",
            "userFontsDir": "C:\\Users\\Test\\AppData\\Local\\Microsoft\\Windows\\Fonts",
            "userFontsDirExists": True,
        },
        "inventory": {
            "systemFontDir": "C:\\Windows\\Fonts",
            "userFontDir": "C:\\Users\\Test\\AppData\\Local\\Microsoft\\Windows\\Fonts",
            "systemFiles": [{"name": "LeelawUI.ttf"}],
            "userFiles": [],
            "registrations": [
                {
                    "scope": "machine",
                    "registryName": "Leelawadee UI (TrueType)",
                    "filePath": "C:\\Windows\\Fonts\\leelawui.ttf",
                    "fileExists": False,
                }
            ],
        },
    }

    monkeypatch.setattr(
        "khmerfonts.system.compatibility.invoke_powershell",
        lambda _op, _params=None, **_kw: fake_payload,
    )

    out_text = io.StringIO()
    rc_text = main(["status"], stdout=out_text, stderr=io.StringIO())
    assert rc_text == 0
    assert "Leelawadee UI" in out_text.getvalue()
    assert "Compatibility: OK" in out_text.getvalue()

    out_json = io.StringIO()
    rc_json = main(["status", "--json", "--no-metadata"], stdout=out_json, stderr=io.StringIO())
    assert rc_json == 0
    parsed = json.loads(out_json.getvalue())
    assert parsed["environment"]["build_number"] == 26300
    assert parsed["compatibility"]["compatible"] is True

    # Unsupported platform -> exit code 5
    from khmerfonts.errors import EnvironmentError

    def raise_env(*_args, **_kwargs):
        raise EnvironmentError("Windows required", code="UNSUPPORTED_PLATFORM")

    monkeypatch.setattr("khmerfonts.system.compatibility.invoke_powershell", raise_env)
    rc_env = main(["status"], stdout=io.StringIO(), stderr=io.StringIO())
    assert rc_env == 5


def test_cli_install_and_remove_dry_run_and_confirmed(
    variable_source_path: Path, tmp_path: Path, monkeypatch
) -> None:
    from khmerfonts.fontengine.build import build_font
    from khmerfonts.model import InstanceConfig
    from tests.test_shaping import SYNTHETIC_CORPUS
    from tests.test_system_operations import FakeWindowsEnvironment

    out_dir = tmp_path / "build"
    build_font(
        variable_source_path,
        out_dir,
        "Khmer System CLI Ops",
        instances=(InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),),
        corpus=SYNTHETIC_CORPUS,
    )
    report_path = out_dir / "build-report.json"
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")

    from khmerfonts.psbridge import invoke_powershell

    def fake_runner_call(op: str, params=None):
        return invoke_powershell(op, params, runner=fake_env.runner)

    monkeypatch.setattr("khmerfonts.system.manifest.default_state_dir", lambda: state_dir)
    monkeypatch.setattr(
        "khmerfonts.system.compatibility.invoke_powershell",
        lambda op, params=None, **kw: fake_runner_call(op, params),
    )
    monkeypatch.setattr(
        "khmerfonts.system.operations.invoke_powershell",
        lambda op, params=None, **kw: fake_runner_call(op, params),
    )

    # Default install is dry-run
    out_dry = io.StringIO()
    rc_dry = main(["install", str(report_path), "--json"], stdout=out_dry, stderr=io.StringIO())
    assert rc_dry == 0
    assert json.loads(out_dry.getvalue())["status"] == "what_if"

    # Confirmed install
    out_yes = io.StringIO()
    rc_yes = main(["install", str(report_path), "--yes", "--json"], stdout=out_yes, stderr=io.StringIO())
    assert rc_yes == 0
    assert json.loads(out_yes.getvalue())["status"] == "ok"

    # Confirmed remove
    out_rm = io.StringIO()
    rc_rm = main(["remove", "Khmer System CLI Ops", "--yes", "--json"], stdout=out_rm, stderr=io.StringIO())
    assert rc_rm == 0
    assert json.loads(out_rm.getvalue())["status"] == "ok"


def test_cli_backup_and_restore_commands(
    variable_source_path: Path, tmp_path: Path, monkeypatch
) -> None:
    from khmerfonts.fontengine.build import build_font
    from khmerfonts.model import InstanceConfig
    from khmerfonts.psbridge import invoke_powershell
    from tests.test_restore import _full_runner
    from tests.test_shaping import SYNTHETIC_CORPUS
    from tests.test_system_operations import FakeWindowsEnvironment

    out_dir = tmp_path / "build"
    build_font(
        variable_source_path,
        out_dir,
        "Khmer System CLI Bkp",
        instances=(InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),),
        corpus=SYNTHETIC_CORPUS,
    )
    report_path = out_dir / "build-report.json"
    state_dir = tmp_path / "state"
    fake_env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    runner = _full_runner(fake_env)

    def run_ps(op: str, params=None, **_kw):
        return invoke_powershell(op, params, runner=runner)

    monkeypatch.setattr("khmerfonts.system.manifest.default_state_dir", lambda: state_dir)
    monkeypatch.setattr("khmerfonts.system.backup.default_state_dir", lambda: state_dir)
    monkeypatch.setattr("khmerfonts.system.compatibility.invoke_powershell", run_ps)
    monkeypatch.setattr("khmerfonts.system.operations.invoke_powershell", run_ps)
    monkeypatch.setattr("khmerfonts.system.backup.invoke_powershell", run_ps)
    monkeypatch.setattr("khmerfonts.system.restore.invoke_powershell", run_ps)

    assert main(["install", str(report_path), "--yes"], stdout=io.StringIO(), stderr=io.StringIO()) == 0

    out_bkp = io.StringIO()
    rc_bkp = main(
        ["backup", "--family", "Khmer System CLI Bkp", "--backup-id", "cli-snap", "--json"],
        stdout=out_bkp,
        stderr=io.StringIO(),
    )
    assert rc_bkp == 0
    bkp_payload = json.loads(out_bkp.getvalue())
    bkp_dir = bkp_payload["backup_dir"]

    assert main(["remove", "Khmer System CLI Bkp", "--yes"], stdout=io.StringIO(), stderr=io.StringIO()) == 0

    # Dry-run restore
    out_dry = io.StringIO()
    assert main(["restore", bkp_dir, "--json"], stdout=out_dry, stderr=io.StringIO()) == 0
    assert json.loads(out_dry.getvalue())["status"] == "what_if"

    # Confirmed restore
    out_res = io.StringIO()
    assert main(["restore", bkp_dir, "--yes", "--json"], stdout=out_res, stderr=io.StringIO()) == 0
    assert json.loads(out_res.getvalue())["status"] == "ok"
