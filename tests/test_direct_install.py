"""Tests for 1-command direct font installation (`install_font_direct` & CLI `install font.ttf`)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from khmerfonts.cli import main as cli_main
from khmerfonts.system.manifest import load_manifest
from khmerfonts.system.operations import install_font_direct
from tests.test_system_operations import FakeWindowsEnvironment


def test_install_font_direct_variable_font_builds_and_installs(
    variable_source_path: Path, tmp_path: Path
) -> None:
    state_dir = tmp_path / "state"
    out_dir = tmp_path / "built"
    env = FakeWindowsEnvironment(tmp_path / "UserFonts")

    res = install_font_direct(
        variable_source_path,
        family_name="Khmer Quick Noto",
        output_dir=out_dir,
        dry_run=False,
        confirmed=True,
        state_dir=state_dir,
        user_font_dir=str(env.user_dir),
        runner=env.runner,
    )
    assert res.status == "ok"
    assert (out_dir / "build-report.json").is_file()
    entries = load_manifest(state_dir)
    assert len(entries) == 2
    assert {e.style for e in entries} == {"Regular", "Bold"}
    assert all(e.family == "Khmer Quick Noto" for e in entries)


def test_install_font_direct_static_font_and_cli_dispatch(
    static_source_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = FakeWindowsEnvironment(tmp_path / "UserFonts")
    local_app = tmp_path / "LocalAppData"
    monkeypatch.setenv("LOCALAPPDATA", str(local_app))

    # Dry-run via CLI directly on a .ttf file
    captured: dict[str, object] = {}

    def fake_direct(src: Path, **kwargs: object) -> object:
        captured["src"] = src
        captured.update(kwargs)
        return install_font_direct(
            src,
            family_name=kwargs.get("family_name"),  # type: ignore[arg-type]
            output_dir=kwargs.get("output_dir"),  # type: ignore[arg-type]
            license_files=kwargs.get("license_files", ()),  # type: ignore[arg-type]
            dry_run=bool(kwargs.get("dry_run", True)),
            confirmed=bool(kwargs.get("confirmed", False)),
            scope=kwargs.get("scope", "user"),  # type: ignore[arg-type]
            user_font_dir=str(env.user_dir),
            runner=env.runner,
        )

    monkeypatch.setattr("khmerfonts.cli.install_font_direct", fake_direct)

    out = io.StringIO()
    err = io.StringIO()
    rc = cli_main(
        ["install", str(static_source_path), "--yes", "--json"],
        stdout=out,
        stderr=err,
    )
    assert rc == 0
    payload = json.loads(out.getvalue())
    assert payload["status"] == "ok"
    assert len(payload["manifest_entries"]) == 1
    assert payload["manifest_entries"][0]["family"].startswith("Khmer System ")
