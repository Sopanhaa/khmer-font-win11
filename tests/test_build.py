"""Tests for fontengine/build.py (end-to-end build and report generation)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from khmerfonts.errors import BuildError, FontLoadError, ShapingVerificationError
from khmerfonts.fontengine.build import build_font, build_from_config
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.model import Config, InstallConfig, InstanceConfig, VerificationConfig
from tests.conftest import build_synthetic_ttf
from tests.test_shaping import SYNTHETIC_CORPUS


def test_build_variable_family_succeeds_and_writes_report(
    variable_source_path: Path, tmp_path: Path
) -> None:
    before_sha = file_sha256(variable_source_path)
    out_dir = tmp_path / "dist"
    instances = (
        InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),
        InstanceConfig(name="Bold", axes={"wght": 700.0, "wdth": 100.0}),
    )
    report = build_font(
        variable_source_path,
        out_dir,
        "Khmer System Build",
        instances=instances,
        corpus=SYNTHETIC_CORPUS,
    )
    assert report.status == "ok"
    assert len(report.artifacts) == 2
    assert (out_dir / "KhmerSystemBuild-Regular.ttf").is_file()
    assert (out_dir / "KhmerSystemBuild-Bold.ttf").is_file()

    report_file = out_dir / "build-report.json"
    assert report_file.is_file()
    payload = json.loads(report_file.read_text(encoding="utf-8"))
    assert payload["status"] == "ok"
    assert payload["source_sha256"] == before_sha
    assert len(payload["artifacts"]) == 2
    assert all(a["shaping"]["passed"] for a in payload["artifacts"])
    assert "uharfbuzz" in payload["tool_versions"]
    assert file_sha256(variable_source_path) == before_sha


def test_build_is_reproducible(
    variable_source_path: Path, tmp_path: Path
) -> None:
    instances = (InstanceConfig(name="Bold", axes={"wght": 700.0, "wdth": 100.0}),)
    out1 = tmp_path / "b1"
    out2 = tmp_path / "b2"
    r1 = build_font(
        variable_source_path, out1, "Khmer System Repro", instances=instances, corpus=SYNTHETIC_CORPUS
    )
    r2 = build_font(
        variable_source_path, out2, "Khmer System Repro", instances=instances, corpus=SYNTHETIC_CORPUS
    )
    assert r1.artifacts[0].output_sha256 == r2.artifacts[0].output_sha256
    assert (out1 / "KhmerSystemRepro-Bold.ttf").read_bytes() == (
        out2 / "KhmerSystemRepro-Bold.ttf"
    ).read_bytes()


def test_build_rejects_invalid_source_and_writes_failed_report(tmp_path: Path) -> None:
    out_dir = tmp_path / "out_missing"
    with pytest.raises(FontLoadError):
        build_font(tmp_path / "missing.ttf", out_dir, "Khmer System Test", corpus=SYNTHETIC_CORPUS)

    failed_report = json.loads((out_dir / "build-report.json").read_text(encoding="utf-8"))
    assert failed_report["status"] == "failed"
    assert failed_report["error"]["code"] == "FONT_NOT_FOUND"
    assert [p.name for p in out_dir.iterdir()] == ["build-report.json"]

    incomplete = build_synthetic_ttf(codepoints=[0x1780], license_names=True)
    inc_path = tmp_path / "Incomplete.ttf"
    incomplete.save(inc_path)
    incomplete.close()
    out_inc = tmp_path / "out_inc"
    with pytest.raises(BuildError) as exc_info:
        build_font(inc_path, out_inc, "Khmer System Inc", corpus=SYNTHETIC_CORPUS)
    assert exc_info.value.code == "PIPELINE_SOURCE_INVALID"
    assert [p.name for p in out_inc.iterdir()] == ["build-report.json"]


def test_build_rolls_back_earlier_artifacts_on_shaping_failure(
    variable_source_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out_dir = tmp_path / "out_rollback"
    calls = 0

    def fail_on_second(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ShapingVerificationError("injected mismatch", code="SHAPING_MISMATCH")
        from khmerfonts.fontengine.shaping import compare_shaping

        return compare_shaping(*args, **kwargs)

    monkeypatch.setattr("khmerfonts.fontengine.build.compare_shaping", fail_on_second)
    instances = (
        InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),
        InstanceConfig(name="Bold", axes={"wght": 700.0, "wdth": 100.0}),
    )
    with pytest.raises(ShapingVerificationError):
        build_font(
            variable_source_path,
            out_dir,
            "Khmer System Rollback",
            instances=instances,
            corpus=SYNTHETIC_CORPUS,
        )

    # First artifact must have been rolled back; only build-report.json remains.
    assert [p.name for p in out_dir.iterdir()] == ["build-report.json"]
    failed = json.loads((out_dir / "build-report.json").read_text(encoding="utf-8"))
    assert failed["status"] == "failed"
    assert failed["error"]["code"] == "SHAPING_MISMATCH"


def test_build_rejects_disallowed_operations(
    static_source_path: Path, tmp_path: Path
) -> None:
    with pytest.raises(BuildError) as exc_info:
        build_font(
            static_source_path,
            tmp_path / "out",
            "Khmer System BadOp",
            operations=("instancing", "glyph_scaling", "renaming"),
            corpus=SYNTHETIC_CORPUS,
        )
    assert exc_info.value.code == "PIPELINE_DISALLOWED_OPERATION"


def test_build_from_config(static_source_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cfg_out"
    cfg = Config(
        schema_version=1,
        source=str(static_source_path),
        output_directory=str(out_dir),
        family_name="Khmer System Config",
        instances=(),
        keep_scripts=("Khmer", "Latin"),
        verification=VerificationConfig(corpus="khmer-basic"),
        install=InstallConfig(scope="user", strategy="auto"),
    )
    report = build_from_config(cfg, subset=True, corpus=SYNTHETIC_CORPUS)
    assert report.status == "ok"
    assert (out_dir / "KhmerSystemConfig-Regular.ttf").is_file()
    assert (out_dir / "build-report.json").is_file()


def test_build_real_noto_sans_khmer_if_present(tmp_path: Path) -> None:
    noto_vf = (
        Path.home()
        / "Downloads"
        / "Noto_Sans_Khmer"
        / "NotoSansKhmer-VariableFont_wdth,wght.ttf"
    )
    noto_ofl = Path.home() / "Downloads" / "Noto_Sans_Khmer" / "OFL.txt"
    if not noto_vf.is_file():
        pytest.skip("Noto Sans Khmer variable font not present locally")

    out_dir = tmp_path / "noto_out"
    report = build_font(
        noto_vf,
        out_dir,
        "Khmer System Noto",
        instances=(
            InstanceConfig(name="Regular", axes={"wght": 400.0, "wdth": 100.0}),
            InstanceConfig(name="Bold", axes={"wght": 700.0, "wdth": 100.0}),
        ),
        license_files=(noto_ofl,) if noto_ofl.is_file() else (),
    )
    assert report.status == "ok"
    assert len(report.artifacts) == 2
    assert (out_dir / "KhmerSystemNoto-Regular.ttf").is_file()
    assert (out_dir / "KhmerSystemNoto-Bold.ttf").is_file()
    assert (out_dir / "build-report.json").is_file()
