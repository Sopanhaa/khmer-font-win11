"""Tests for task 3.4: Khmer coverage and OpenType layout validation."""

from __future__ import annotations

from pathlib import Path

from khmerfonts.fontengine import analyze_font
from khmerfonts.fontengine.coverage import inspect_coverage
from khmerfonts.fontengine.layout import inspect_layout
from khmerfonts.unicodedata_khmer import load_khmer_codepoints
from tests.conftest import (
    EXTRA_KHMER_GLYPHS,
    FULL_KHMER_FEATURE_CODE,
    build_synthetic_ttf,
)


def test_valid_font_passes_all_gates(valid_khmer_ttf_path: Path) -> None:
    report = analyze_font(valid_khmer_ttf_path)
    assert report.validation.is_valid
    assert report.validation.errors == []
    assert report.validation.warnings == []
    assert report.coverage.khmer_block_present_count == 114
    assert report.coverage.khmer_symbols_present_count == 32
    assert "khmr" in report.layout.gsub.scripts
    assert set(report.layout.gsub.features) >= {"pref", "blwf", "abvf", "pstf"}
    assert set(report.layout.gpos.features) >= {"abvm", "blwm", "mkmk"}
    assert report.layout.invalid_glyph_references == []
    assert report.layout.unclassified_mark_glyphs == []


def test_coverage_missing_required_and_notdef() -> None:
    cp_set = load_khmer_codepoints()
    required_cps = [e.codepoint for e in cp_set.required]
    recommended_cps = [e.codepoint for e in cp_set.recommended]

    # Omit U+1780 (KA) completely and map U+1781 (KHA) to .notdef
    kept = [cp for cp in required_cps if cp != 0x1780] + recommended_cps
    font = build_synthetic_ttf(codepoints=kept, notdef_mapped_cps=[0x1781])
    try:
        cov, report = inspect_coverage(font, codepoint_set=cp_set)
    finally:
        font.close()

    assert not report.is_valid
    assert 0x1780 in cov.required.missing
    assert 0x1781 in cov.required.notdef_mapped
    assert 0x1781 in cov.required.missing

    codes = {issue.code for issue in report.errors}
    assert "COV_MISSING_REQUIRED" in codes
    assert "COV_NOTDEF_REQUIRED" in codes

    # Optional codepoints were omitted, so an info issue should be emitted
    assert any(issue.code == "COV_MISSING_OPTIONAL" for issue in report.infos)


def test_coverage_missing_recommended_is_warning_only() -> None:
    cp_set = load_khmer_codepoints()
    # Include all required + optional, omit recommended
    cps = [e.codepoint for e in cp_set.required] + [e.codepoint for e in cp_set.optional]
    font = build_synthetic_ttf(codepoints=cps)
    try:
        cov, report = inspect_coverage(font, codepoint_set=cp_set)
    finally:
        font.close()

    assert report.is_valid
    assert cov.required.missing == []
    assert len(cov.recommended.missing) == len(cp_set.recommended)
    assert any(issue.code == "COV_MISSING_RECOMMENDED" for issue in report.warnings)


def test_layout_missing_gsub_fails() -> None:
    font = build_synthetic_ttf()
    try:
        layout, report = inspect_layout(font)
    finally:
        font.close()

    assert not layout.gsub.present
    assert not report.is_valid
    assert any(issue.code == "LAYOUT_MISSING_GSUB" for issue in report.errors)
    assert any(issue.code == "LAYOUT_MISSING_GPOS" for issue in report.warnings)


def test_layout_gsub_without_khmr_or_dflt_fails() -> None:
    fea = """
    languagesystem latn dflt;
    feature liga { sub uni1780 uni1781 by coeng_ka; } liga;
    """
    font = build_synthetic_ttf(extra_glyphs=("coeng_ka",), feature_code=fea)
    try:
        _, report = inspect_layout(font)
    finally:
        font.close()

    assert any(issue.code == "LAYOUT_GSUB_NO_KHMR_SCRIPT" for issue in report.errors)


def test_layout_gsub_missing_required_khmer_features_fails() -> None:
    fea = """
    languagesystem khmr dflt;
    feature pref { sub uni17D2 uni179A by coeng_ro; } pref;
    feature blwf { sub uni17D2 uni1780 by coeng_ka; } blwf;
    """
    font = build_synthetic_ttf(
        extra_glyphs=("coeng_ro", "coeng_ka"), feature_code=fea
    )
    try:
        _, report = inspect_layout(font)
    finally:
        font.close()

    matching = [
        issue
        for issue in report.errors
        if issue.code == "LAYOUT_GSUB_MISSING_REQUIRED_FEATURES"
    ]
    assert len(matching) == 1
    assert "abvf" in matching[0].message
    assert "pstf" in matching[0].message


def test_layout_dflt_fallback_and_missing_gpos_marks_warning() -> None:
    fea = """
    languagesystem DFLT dflt;
    feature pref { sub uni17D2 uni179A by coeng_ro; } pref;
    feature blwf { sub uni17D2 uni1780 by coeng_ka; } blwf;
    feature abvf { sub uni17CC by robat_alt; } abvf;
    feature pstf { sub uni17BE by vowel_oe_pst; } pstf;
    feature kern { pos uni1780 uni1781 -20; } kern;
    """
    font = build_synthetic_ttf(
        extra_glyphs=EXTRA_KHMER_GLYPHS, feature_code=fea
    )
    try:
        _, report = inspect_layout(font)
    finally:
        font.close()

    assert report.is_valid
    assert any(issue.code == "LAYOUT_GSUB_USING_DFLT" for issue in report.infos)
    assert any(
        issue.code == "LAYOUT_GPOS_MISSING_MARK_FEATURES" for issue in report.warnings
    )


def test_layout_invalid_glyph_reference_detected() -> None:
    font = build_synthetic_ttf(
        extra_glyphs=EXTRA_KHMER_GLYPHS,
        feature_code=FULL_KHMER_FEATURE_CODE,
    )
    try:
        # Inject a nonexistent glyph name into a GSUB ligature subtable
        subtable = font["GSUB"].table.LookupList.Lookup[0].SubTable[0]
        first_key = next(iter(subtable.ligatures))
        subtable.ligatures[first_key][0].LigGlyph = "ghost_missing_glyph"

        layout, report = inspect_layout(font)
    finally:
        font.close()

    assert not report.is_valid
    assert any(
        ref.glyph == "ghost_missing_glyph" and ref.table == "GSUB"
        for ref in layout.invalid_glyph_references
    )
    assert any(issue.code == "LAYOUT_INVALID_GLYPH_REF" for issue in report.errors)


def test_layout_unclassified_gdef_mark_warns() -> None:
    font = build_synthetic_ttf(
        extra_glyphs=EXTRA_KHMER_GLYPHS,
        feature_code=FULL_KHMER_FEATURE_CODE,
    )
    try:
        # Remove mark classification for uni17B7 in GDEF
        font["GDEF"].table.GlyphClassDef.classDefs["uni17B7"] = 1
        layout, report = inspect_layout(font)
    finally:
        font.close()

    assert report.is_valid
    assert "uni17B7" in layout.unclassified_mark_glyphs
    assert any(
        issue.code == "LAYOUT_UNCLASSIFIED_MARK_GLYPHS" for issue in report.warnings
    )
