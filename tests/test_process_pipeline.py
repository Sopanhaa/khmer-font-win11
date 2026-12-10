"""Tests for fontengine/process/pipeline.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from khmerfonts.errors import BuildError
from khmerfonts.fontengine.coverage import inspect_coverage
from khmerfonts.fontengine.layout import inspect_layout
from khmerfonts.fontengine.process.common import file_sha256, layout_signature
from khmerfonts.fontengine.process.pipeline import (
    run_family_pipeline,
    run_pipeline,
    run_pipeline_on_font,
    validate_operations,
)
from khmerfonts.model import ProcessSpec
from tests.conftest import (
    CYRILLIC_TEST_CODEPOINTS,
    LATIN_TEST_CODEPOINTS,
    OFL_LICENSE_DESCRIPTION,
    build_process_source,
    build_synthetic_ttf,
)

FAMILY = "Khmer System Noto"


def test_variable_source_produces_valid_static_output_without_touching_source(
    variable_source_path: Path,
) -> None:
    before_sha = file_sha256(variable_source_path)
    spec = ProcessSpec(
        family_name=FAMILY,
        style_name="Bold",
        axes={"wght": 700, "wdth": 100},
    )
    result = run_pipeline(variable_source_path, spec)
    try:
        assert "fvar" not in result.font
        assert result.font["OS/2"].usWeightClass == 700
        assert result.font["name"].getName(1, 3, 1, 0x409).toUnicode() == FAMILY
        assert result.font["name"].getName(2, 3, 1, 0x409).toUnicode() == "Bold"
        assert result.report.source_sha256 == before_sha
        assert result.report.output_validation.is_valid
        assert [s.operation for s in result.report.steps] == ["instancing", "subsetting", "renaming"]
        assert "skipped:" in result.report.steps[1].changes[0]
        assert file_sha256(variable_source_path) == before_sha
    finally:
        result.font.close()


def test_static_source_skips_instancing_and_preserves_layout(static_source_path: Path) -> None:
    spec = ProcessSpec(family_name=FAMILY, style_name="Regular")
    result = run_pipeline(static_source_path, spec)
    try:
        assert result.report.steps[0].changes == ("skipped: source font is static",)
        _, cov = inspect_coverage(result.font)
        _, lay = inspect_layout(result.font)
        assert cov.is_valid and lay.is_valid
    finally:
        result.font.close()


def test_full_pipeline_with_instancing_subsetting_and_renaming(tmp_path: Path) -> None:
    src_font = build_process_source(
        variable=True, extra_codepoints=[*LATIN_TEST_CODEPOINTS, *CYRILLIC_TEST_CODEPOINTS]
    )
    src_path = tmp_path / "Multi.ttf"
    src_font.save(src_path)
    src_font.close()

    spec = ProcessSpec(
        family_name=FAMILY,
        style_name="Regular",
        axes={"wght": 400, "wdth": 100},
        keep_scripts=("Khmer", "Latin"),
    )
    result = run_pipeline(src_path, spec)
    try:
        cmap = result.font.getBestCmap() or {}
        assert 0x0041 in cmap
        assert 0x0410 not in cmap
        assert 0x1780 in cmap
        assert result.report.output_glyph_count < len(build_process_source(variable=False, extra_codepoints=[*LATIN_TEST_CODEPOINTS, *CYRILLIC_TEST_CODEPOINTS]).getGlyphOrder())
    finally:
        result.font.close()


def test_repeated_pipeline_runs_are_reproducible(variable_source_path: Path) -> None:
    spec = ProcessSpec(
        family_name=FAMILY,
        style_name="Bold",
        axes={"wght": 700, "wdth": 100},
        keep_scripts=("Khmer", "Latin"),
    )
    first = run_pipeline(variable_source_path, spec)
    second = run_pipeline(variable_source_path, spec)
    try:
        assert first.font_bytes == second.font_bytes
        assert first.report.output_sha256 == second.report.output_sha256
        assert first.report.to_dict() == second.report.to_dict()
    finally:
        first.font.close()
        second.font.close()


def test_family_pipeline_builds_style_linked_regular_and_bold(
    variable_source_path: Path,
) -> None:
    specs = [
        ProcessSpec(family_name=FAMILY, style_name="Regular", axes={"wght": 400, "wdth": 100}),
        ProcessSpec(family_name=FAMILY, style_name="Bold", axes={"wght": 700, "wdth": 100}),
    ]
    results = run_family_pipeline(variable_source_path, specs)
    try:
        assert len(results) == 2
        assert results[0].report.names["nameID2_subfamily"] == "Regular"
        assert results[1].report.names["nameID2_subfamily"] == "Bold"
        assert results[0].report.output_sha256 != results[1].report.output_sha256
    finally:
        for res in results:
            res.font.close()


def test_family_pipeline_rejects_duplicate_style_slot(variable_source_path: Path) -> None:
    specs = [
        ProcessSpec(family_name=FAMILY, style_name="Regular", axes={"wght": 400, "wdth": 100}),
        ProcessSpec(family_name=FAMILY, style_name="regular", axes={"wght": 450, "wdth": 100}),
    ]
    with pytest.raises(BuildError) as exc_info:
        run_family_pipeline(variable_source_path, specs)
    assert exc_info.value.code == "NAME_STYLE_DUPLICATE"


@pytest.mark.parametrize(
    ("ops", "code"),
    [
        ([], "PIPELINE_EMPTY"),
        (["instancing", "glyph_replacement", "renaming"], "PIPELINE_DISALLOWED_OPERATION"),
        (["instancing", "glyph_scaling", "renaming"], "PIPELINE_DISALLOWED_OPERATION"),
        (["instancing", "merge_fonts", "renaming"], "PIPELINE_DISALLOWED_OPERATION"),
        (["instancing"], "PIPELINE_RENAMING_REQUIRED"),
        (["renaming", "instancing"], "PIPELINE_INVALID_ORDER"),
        (["renaming", "renaming"], "PIPELINE_INVALID_ORDER"),
    ],
)
def test_disallowed_or_out_of_order_operations_are_rejected(ops: list[str], code: str) -> None:
    with pytest.raises(BuildError) as exc_info:
        validate_operations(ops)
    assert exc_info.value.code == code


def test_pipeline_rejects_rfn_and_windows_collision(
    static_source_path: Path, tmp_path: Path
) -> None:
    ofl_with_rfn = tmp_path / "OFL.txt"
    ofl_with_rfn.write_text(
        'Copyright (c) 2022 Author, with Reserved Font Name "Angkor".\n' + OFL_LICENSE_DESCRIPTION,
        encoding="utf-8",
    )
    with pytest.raises(BuildError) as rfn_exc:
        run_pipeline(
            static_source_path,
            ProcessSpec(family_name="Angkor System", license_files=(ofl_with_rfn,)),
        )
    assert rfn_exc.value.code == "RFN_VIOLATION"

    with pytest.raises(BuildError) as win_exc:
        run_pipeline(static_source_path, ProcessSpec(family_name="Leelawadee UI"))
    assert win_exc.value.code == "NAME_COLLISION"


def test_pipeline_rejects_invalid_source_font(tmp_path: Path) -> None:
    broken = build_synthetic_ttf(codepoints=[0x1780], license_names=True)
    broken_path = tmp_path / "Incomplete.ttf"
    broken.save(broken_path)
    broken.close()

    with pytest.raises(BuildError) as exc_info:
        run_pipeline(broken_path, ProcessSpec(family_name=FAMILY))
    assert exc_info.value.code == "PIPELINE_SOURCE_INVALID"


def test_pipeline_rejects_missing_or_extra_axes(
    variable_source_path: Path, static_source_path: Path
) -> None:
    with pytest.raises(BuildError) as missing_axes:
        run_pipeline(variable_source_path, ProcessSpec(family_name=FAMILY, axes=None))
    assert missing_axes.value.code == "INSTANCING_AXES_MISSING"

    with pytest.raises(BuildError) as unexpected_axes:
        run_pipeline(static_source_path, ProcessSpec(family_name=FAMILY, axes={"wght": 400}))
    assert unexpected_axes.value.code == "INSTANCING_NOT_VARIABLE"


def test_in_memory_pipeline_does_not_mutate_source() -> None:
    src = build_process_source(variable=True)
    sig_before = layout_signature(src)
    res = run_pipeline_on_font(
        src, ProcessSpec(family_name=FAMILY, axes={"wght": 400, "wdth": 100})
    )
    try:
        assert "fvar" in src
        assert layout_signature(src) == sig_before
        assert "fvar" not in res.font
    finally:
        res.font.close()
        src.close()


def test_real_noto_sans_khmer_if_present() -> None:
    """Optional integration smoke check when Noto Sans Khmer is present in Downloads."""
    noto_vf = Path.home() / "Downloads" / "Noto_Sans_Khmer" / "NotoSansKhmer-VariableFont_wdth,wght.ttf"
    noto_ofl = Path.home() / "Downloads" / "Noto_Sans_Khmer" / "OFL.txt"
    if not noto_vf.is_file():
        pytest.skip("Noto Sans Khmer variable font not present locally")

    spec = ProcessSpec(
        family_name="Khmer System Noto Test",
        style_name="Bold",
        axes={"wght": 700, "wdth": 100},
        license_files=(noto_ofl,) if noto_ofl.is_file() else (),
    )
    res1 = run_pipeline(noto_vf, spec)
    res2 = run_pipeline(noto_vf, spec)
    try:
        assert res1.report.output_sha256 == res2.report.output_sha256
        assert res1.report.output_validation.is_valid
        assert "fvar" not in res1.font
    finally:
        res1.font.close()
        res2.font.close()
