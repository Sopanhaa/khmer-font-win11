"""Tests for task 3.7: HarfBuzz Khmer shaping verification."""

from __future__ import annotations

from pathlib import Path

import pytest
from fontTools.ttLib import TTFont

from khmerfonts.errors import ConfigError, ShapingVerificationError
from khmerfonts.fontengine import shaping
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.fontengine.process.pipeline import run_pipeline
from khmerfonts.fontengine.shaping import (
    ShapingCase,
    ShapingCorpus,
    compare_shaping,
    load_shaping_corpus,
    shape_text,
)
from khmerfonts.model import ProcessSpec
from tests.conftest import (
    EXTRA_KHMER_GLYPHS,
    FULL_KHMER_FEATURE_CODE,
    all_khmer_codepoints,
    build_process_source,
    build_synthetic_ttf,
)

# Synthetic corpus exercising pref, blwf, abvf, pstf, and GPOS abvm/blwm marks
# matching FULL_KHMER_FEATURE_CODE in tests/conftest.py.
SYNTHETIC_CORPUS = ShapingCorpus(
    name="synthetic-khmer",
    reviewed_by_native=False,
    cases=(
        ShapingCase("pref_ro", "pref", "\u178f\u17d2\u179a", ("Khmer",)),
        ShapingCase("blwf_ka", "blwf", "\u1780\u17d2\u1780", ("Khmer",)),
        ShapingCase("abvf_robat", "abvf", "\u1780\u17cc", ("Khmer",)),
        ShapingCase("pstf_oe", "pstf", "\u1780\u17be", ("Khmer",)),
        ShapingCase("gpos_abvm", "gpos_mark", "\u1780\u17b7", ("Khmer",)),
        ShapingCase("gpos_blwm", "gpos_mark", "\u1780\u17bb", ("Khmer",)),
    ),
)


def test_load_default_shaping_corpus() -> None:
    corpus = load_shaping_corpus()
    assert corpus.name == "khmer-basic"
    assert corpus.reviewed_by_native is False
    assert len(corpus.cases) >= 10
    categories = {c.category for c in corpus.cases}
    assert {"pref", "blwf", "abvf", "pstf", "split_vowel", "gpos_mark"} <= categories


def test_load_missing_or_invalid_corpus_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as missing:
        load_shaping_corpus(tmp_path / "missing.json")
    assert missing.value.code == "SHAPING_CORPUS_NOT_FOUND"

    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError) as invalid:
        load_shaping_corpus(bad)
    assert invalid.value.code == "SHAPING_CORPUS_INVALID"


def test_missing_uharfbuzz_produces_clear_error(
    static_source_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shaping, "_hb", None)
    with pytest.raises(ShapingVerificationError) as exc_info:
        compare_shaping(static_source_path, static_source_path, corpus=SYNTHETIC_CORPUS)
    assert exc_info.value.code == "SHAPING_DEPENDENCY_MISSING"
    assert "uharfbuzz" in str(exc_info.value)


def test_invalid_fonts_and_variations_handled_safely(
    static_source_path: Path, tmp_path: Path
) -> None:
    with pytest.raises(ShapingVerificationError) as missing:
        shape_text(tmp_path / "missing.ttf", "\u1780")
    assert missing.value.code == "SHAPING_INVALID_FONT"

    malformed = tmp_path / "malformed.ttf"
    malformed.write_bytes(b"NOT_A_FONT")
    with pytest.raises(ShapingVerificationError) as bad_hdr:
        shape_text(malformed, "\u1780")
    assert bad_hdr.value.code == "SHAPING_INVALID_FONT"

    with pytest.raises(ShapingVerificationError) as bad_var:
        shape_text(static_source_path, "\u1780", variations={"wght": 400.0})
    assert bad_var.value.code == "SHAPING_INVALID_VARIATIONS"


def test_khmer_shaping_behaviors_pref_blwf_abvf_pstf_gpos(
    static_source_path: Path,
) -> None:
    # pre-base coeng RO: U+178F U+17D2 U+179A -> coeng_ro reordered before uni178F
    pref_run = shape_text(static_source_path, "\u178f\u17d2\u179a")
    assert not pref_run.has_notdef
    pref_names = [g.glyph_name for g in pref_run.glyphs]
    assert "coeng_ro" in pref_names
    assert pref_names.index("coeng_ro") < pref_names.index("uni178F")

    # below-base coeng KA: U+1780 U+17D2 U+1780 -> uni1780 + coeng_ka
    blwf_run = shape_text(static_source_path, "\u1780\u17d2\u1780")
    assert [g.glyph_name for g in blwf_run.glyphs] == ["uni1780", "coeng_ka"]

    # above-base ROBAT: U+1780 U+17CC -> uni1780 + robat_alt
    abvf_run = shape_text(static_source_path, "\u1780\u17cc")
    assert [g.glyph_name for g in abvf_run.glyphs] == ["uni1780", "robat_alt"]

    # post-base / split vowel OE: U+1780 U+17BE -> uni17C1 (pre-base) + uni1780 + vowel_oe_pst
    pstf_run = shape_text(static_source_path, "\u1780\u17be")
    assert "vowel_oe_pst" in [g.glyph_name for g in pstf_run.glyphs]

    # GPOS mark positioning: base(x_advance=500, anchor=(250,750)) + mark(anchor=(0,750))
    # -> x_offset = 250 - 0 - 500 = -250
    gpos_run = shape_text(static_source_path, "\u1780\u17b7")
    mark_glyph = gpos_run.glyphs[1]
    assert mark_glyph.glyph_name == "uni17B7"
    assert mark_glyph.x_offset == -250


def test_missing_glyph_detected_and_fails_comparison(
    static_source_path: Path, tmp_path: Path
) -> None:
    incomplete = build_synthetic_ttf(
        codepoints=[cp for cp in all_khmer_codepoints() if cp != 0x1780],
        extra_glyphs=EXTRA_KHMER_GLYPHS,
        feature_code=FULL_KHMER_FEATURE_CODE.replace("uni1780", "uni1781"),
        license_names=True,
    )
    incomplete_path = tmp_path / "MissingKa.ttf"
    incomplete.save(incomplete_path)
    incomplete.close()

    run = shape_text(incomplete_path, "\u1780")
    assert run.has_notdef
    assert run.glyphs[0].glyph_id == 0

    report = compare_shaping(
        static_source_path,
        incomplete_path,
        corpus=SYNTHETIC_CORPUS,
        strict=False,
    )
    assert not report.passed
    assert report.failed_cases > 0

    with pytest.raises(ShapingVerificationError) as exc_info:
        compare_shaping(static_source_path, incomplete_path, corpus=SYNTHETIC_CORPUS)
    assert exc_info.value.code == "SHAPING_MISMATCH"


def test_damaged_gsub_lookup_blocks_comparison(
    static_source_path: Path, tmp_path: Path
) -> None:
    damaged = TTFont(static_source_path)
    # Break abvf feature substitution by removing the abvf feature from khmr
    records = damaged["GSUB"].table.FeatureList.FeatureRecord
    abvf_idx = next(i for i, r in enumerate(records) if r.FeatureTag == "abvf")
    for sr in damaged["GSUB"].table.ScriptList.ScriptRecord:
        if sr.ScriptTag == "khmr":
            sr.Script.DefaultLangSys.FeatureIndex = [
                i for i in sr.Script.DefaultLangSys.FeatureIndex if i != abvf_idx
            ]
    damaged_path = tmp_path / "DamagedGSUB.ttf"
    damaged.save(damaged_path)
    damaged.close()

    report = compare_shaping(
        static_source_path,
        damaged_path,
        corpus=SYNTHETIC_CORPUS,
        strict=False,
    )
    assert not report.passed
    failed = [c for c in report.cases if not c.matched]
    assert any(c.case_id == "abvf_robat" for c in failed)

    with pytest.raises(ShapingVerificationError) as exc_info:
        compare_shaping(static_source_path, damaged_path, corpus=SYNTHETIC_CORPUS)
    assert exc_info.value.code == "SHAPING_MISMATCH"


def test_original_vs_processed_static_and_subsetted_match(
    static_source_path: Path,
) -> None:
    before_sha = file_sha256(static_source_path)
    spec = ProcessSpec(
        family_name="Khmer System Synthetic",
        style_name="Regular",
        keep_scripts=("Khmer",),
    )
    result = run_pipeline(static_source_path, spec)
    try:
        report = compare_shaping(
            static_source_path,
            result.font_bytes,
            corpus=SYNTHETIC_CORPUS,
            keep_scripts=("Khmer",),
        )
        assert report.passed
        assert report.passed_cases == report.total_cases
        assert all(c.max_position_delta == 0.0 for c in report.cases)
        assert file_sha256(static_source_path) == before_sha
    finally:
        result.font.close()


def test_original_vs_processed_variable_font_matches_and_is_reproducible(
    variable_source_path: Path,
) -> None:
    axes = {"wght": 700.0, "wdth": 100.0}
    spec = ProcessSpec(
        family_name="Khmer System Synthetic",
        style_name="Bold",
        axes=axes,
    )
    result = run_pipeline(variable_source_path, spec)
    try:
        r1 = compare_shaping(
            variable_source_path,
            result.font_bytes,
            corpus=SYNTHETIC_CORPUS,
            source_variations=axes,
        )
        r2 = compare_shaping(
            variable_source_path,
            result.font_bytes,
            corpus=SYNTHETIC_CORPUS,
            source_variations=axes,
        )
        assert r1.passed
        assert r1.position_tolerance_units == 2
        assert r1.to_dict() == r2.to_dict()
    finally:
        result.font.close()


def test_in_memory_source_not_mutated() -> None:
    font = build_process_source(variable=False)
    report = compare_shaping(font, font, corpus=SYNTHETIC_CORPUS)
    assert report.passed
    font.close()


def test_real_noto_sans_khmer_shaping_if_present() -> None:
    """Integration check against real Noto Sans Khmer variable font when present."""
    noto_vf = (
        Path.home()
        / "Downloads"
        / "Noto_Sans_Khmer"
        / "NotoSansKhmer-VariableFont_wdth,wght.ttf"
    )
    noto_ofl = Path.home() / "Downloads" / "Noto_Sans_Khmer" / "OFL.txt"
    if not noto_vf.is_file():
        pytest.skip("Noto Sans Khmer variable font not present locally")

    axes = {"wght": 700.0, "wdth": 100.0}
    spec = ProcessSpec(
        family_name="Khmer System Noto Shaping",
        style_name="Bold",
        axes=axes,
        license_files=(noto_ofl,) if noto_ofl.is_file() else (),
    )
    result = run_pipeline(noto_vf, spec)
    try:
        report = compare_shaping(
            noto_vf,
            result.font_bytes,
            source_variations=axes,
        )
        assert report.passed
        assert report.total_cases == 12
        assert report.corpus_reviewed is False
    finally:
        result.font.close()
