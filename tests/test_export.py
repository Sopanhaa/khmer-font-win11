"""Tests for fontengine/export.py (atomic validation and export)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from khmerfonts.errors import BuildError, ShapingVerificationError
from khmerfonts.fontengine.export import validate_and_export_font, write_json_atomic
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.fontengine.process.pipeline import run_pipeline
from khmerfonts.fontengine.shaping import compare_shaping
from khmerfonts.model import ProcessSpec
from tests.conftest import build_synthetic_ttf
from tests.test_shaping import SYNTHETIC_CORPUS


def test_atomic_export_succeeds_and_leaves_no_temp_files(
    static_source_path: Path, tmp_path: Path
) -> None:
    out_dir = tmp_path / "out"
    res = run_pipeline(static_source_path, ProcessSpec(family_name="Khmer System Export"))
    try:
        target = out_dir / "KhmerSystemExport-Regular.ttf"
        exported = validate_and_export_font(
            res.font_bytes,
            target,
            source_path=static_source_path,
            shaping_check=lambda p: compare_shaping(
                static_source_path, p, corpus=SYNTHETIC_CORPUS
            ),
        )
        assert exported.output_path == target
        assert target.is_file()
        assert exported.output_sha256 == file_sha256(target)
        assert exported.validation.is_valid
        assert exported.shaping is not None and exported.shaping.passed
        # Only the final target file should remain in out_dir
        assert [p.name for p in out_dir.iterdir()] == ["KhmerSystemExport-Regular.ttf"]
    finally:
        res.font.close()


def test_export_refuses_overwriting_source_and_windows_fonts(
    static_source_path: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(BuildError) as exc_info:
        validate_and_export_font(b"ignored", static_source_path, source_path=static_source_path)
    assert exc_info.value.code == "EXPORT_OVERWRITE_SOURCE"

    fake_win = tmp_path / "FakeWin"
    monkeypatch.setenv("WINDIR", str(fake_win))
    with pytest.raises(BuildError) as win_exc:
        validate_and_export_font(b"ignored", fake_win / "Fonts" / "Custom.ttf")
    assert win_exc.value.code == "EXPORT_FORBIDDEN_PATH"


def test_export_cleans_temp_file_on_validation_or_shaping_failure(
    static_source_path: Path, tmp_path: Path
) -> None:
    out_dir = tmp_path / "out"

    # Invalid font bytes -> load_font fails -> temp file must be removed
    with pytest.raises(Exception):
        validate_and_export_font(b"NOT_A_FONT", out_dir / "Bad.ttf")
    assert list(out_dir.iterdir()) == []

    # Incomplete font -> reload validation fails -> temp file must be removed
    incomplete = build_synthetic_ttf(codepoints=[0x1780], license_names=True)
    bad_path = tmp_path / "tmp_incomplete.ttf"
    incomplete.save(bad_path)
    incomplete.close()
    with pytest.raises(BuildError) as val_exc:
        validate_and_export_font(bad_path.read_bytes(), out_dir / "Incomplete.ttf")
    assert val_exc.value.code == "EXPORT_VALIDATION_FAILED"
    assert list(out_dir.iterdir()) == []

    # Shaping failure -> temp file must be removed and target must not exist
    res = run_pipeline(static_source_path, ProcessSpec(family_name="Khmer System Fail"))
    try:
        def fail_shaping(_path: Path):
            raise ShapingVerificationError("mismatch", code="SHAPING_MISMATCH")

        with pytest.raises(ShapingVerificationError):
            validate_and_export_font(
                res.font_bytes,
                out_dir / "FailShaping.ttf",
                source_path=static_source_path,
                shaping_check=fail_shaping,
            )
        assert list(out_dir.iterdir()) == []
    finally:
        res.font.close()


def test_export_replace_failure_cleans_up_temp_file(
    static_source_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out_dir = tmp_path / "out"
    res = run_pipeline(static_source_path, ProcessSpec(family_name="Khmer System ReplaceFail"))
    try:
        def boom(_src: Path, _dst: Path) -> None:
            raise OSError("disk full")

        monkeypatch.setattr("khmerfonts.fontengine.export.os.replace", boom)
        with pytest.raises(BuildError) as exc_info:
            validate_and_export_font(
                res.font_bytes,
                out_dir / "FailReplace.ttf",
                source_path=static_source_path,
            )
        assert exc_info.value.code == "EXPORT_WRITE_ERROR"
        assert list(out_dir.iterdir()) == []
    finally:
        res.font.close()


def test_write_json_atomic(tmp_path: Path) -> None:
    report_path = tmp_path / "sub" / "build-report.json"
    written = write_json_atomic({"status": "ok", "count": 1}, report_path)
    assert written == report_path
    assert json.loads(report_path.read_text(encoding="utf-8")) == {"status": "ok", "count": 1}
    assert [p.name for p in report_path.parent.iterdir()] == ["build-report.json"]
