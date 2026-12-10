"""Shared fixtures and synthetic font builders for khmerfonts tests."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.ttLib.tables.TupleVariation import TupleVariation

from khmerfonts.unicodedata_khmer import load_khmer_codepoints

OFL_LICENSE_DESCRIPTION = (
    "This Font Software is licensed under the SIL Open Font License, Version 1.1. "
    "This license is available with a FAQ at: https://scripts.sil.org/OFL"
)
LATIN_TEST_CODEPOINTS: list[int] = list(range(0x20, 0x7F))
CYRILLIC_TEST_CODEPOINTS: list[int] = list(range(0x410, 0x430))


def all_khmer_codepoints() -> list[int]:
    """Every code point of data/khmer-codepoints.json."""
    return [entry.codepoint for entry in load_khmer_codepoints().entries]


def _square_glyph(size: int = 400) -> Glyph:
    pen = TTGlyphPen(None)
    pen.moveTo((0, 0))
    pen.lineTo((0, size))
    pen.lineTo((size, size))
    pen.lineTo((size, 0))
    pen.closePath()
    return pen.glyph()


def _make_glyph_name(cp: int) -> str:
    return f"uni{cp:04X}"


def build_synthetic_ttf(
    *,
    codepoints: Iterable[int] | None = None,
    extra_glyphs: Iterable[str] = (),
    notdef_mapped_cps: Iterable[int] = (),
    feature_code: str | None = None,
    family_name: str = "Synthetic Khmer",
    style_name: str = "Regular",
    units_per_em: int = 1000,
    variable: bool = False,
    license_names: bool = False,
) -> TTFont:
    """Build an in-memory synthetic TrueType font for testing.

    ``variable=True`` adds ``wght`` (100..400..900) and ``wdth`` (62.5..100..100) axes
    with square outlines whose right edge and advance grow with weight.
    ``license_names=True`` writes copyright (ID 0) and OFL 1.1 licence (ID 13) records.
    """
    cp_set = load_khmer_codepoints()
    if codepoints is None:
        cps = [e.codepoint for e in cp_set.entries]
    else:
        cps = list(codepoints)

    notdef_set = set(notdef_mapped_cps)
    cmap: dict[int, str] = {}
    glyph_order: list[str] = [".notdef"]

    for cp in cps:
        if cp in notdef_set:
            cmap[cp] = ".notdef"
        else:
            gname = _make_glyph_name(cp)
            cmap[cp] = gname
            if gname not in glyph_order:
                glyph_order.append(gname)

    for gname in extra_glyphs:
        if gname not in glyph_order:
            glyph_order.append(gname)

    fb = FontBuilder(units_per_em, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    if variable:
        fb.setupGlyf({g: _square_glyph() for g in glyph_order})
    else:
        fb.setupGlyf({g: Glyph() for g in glyph_order})
    fb.setupHorizontalMetrics({g: (500, 0) for g in glyph_order})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family_name, "styleName": style_name})
    fb.setupOS2()
    fb.setupPost()

    if feature_code:
        fb.addOpenTypeFeatures(feature_code)

    if variable:
        fb.setupFvar(
            [("wght", 100.0, 400.0, 900.0, "Weight"), ("wdth", 62.5, 100.0, 100.0, "Width")],
            [
                {"location": {"wght": 400.0, "wdth": 100.0}, "stylename": "Regular"},
                {"location": {"wght": 700.0, "wdth": 100.0}, "stylename": "Bold"},
            ],
        )
        # 4 outline points + 4 phantom points; the right edge and advance grow at wght=900.
        deltas = [(0, 0), (0, 0), (100, 0), (100, 0), (0, 0), (100, 0), (0, 0), (0, 0)]
        fb.setupGvar(
            {g: [TupleVariation({"wght": (0.0, 1.0, 1.0)}, list(deltas))] for g in glyph_order}
        )

    if license_names:
        name = fb.font["name"]
        name.setName("Copyright 2022 The Synthetic Authors", 0, 3, 1, 0x409)
        name.setName(OFL_LICENSE_DESCRIPTION, 13, 3, 1, 0x409)
        name.setName("https://scripts.sil.org/OFL", 14, 3, 1, 0x409)

    return fb.font


def build_synthetic_otf(
    *,
    codepoints: Iterable[int] | None = None,
    family_name: str = "Synthetic Khmer CFF",
    style_name: str = "Regular",
    units_per_em: int = 1000,
) -> TTFont:
    """Build an in-memory synthetic CFF OpenType (.otf) font for testing."""
    cp_set = load_khmer_codepoints()
    cps = [e.codepoint for e in cp_set.required] if codepoints is None else list(codepoints)

    cmap = {cp: _make_glyph_name(cp) for cp in cps}
    glyph_order = [".notdef", *[_make_glyph_name(cp) for cp in cps]]

    charstrings = {}
    for gname in glyph_order:
        pen = T2CharStringPen(500, None)
        pen.moveTo((0, 0))
        pen.lineTo((100, 0))
        pen.lineTo((100, 100))
        pen.closePath()
        charstrings[gname] = pen.getCharString()

    fb = FontBuilder(units_per_em, isTTF=False)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    fb.setupCFF(
        psName="SyntheticKhmerCFF-Regular",
        fontInfo={"FullName": f"{family_name} {style_name}"},
        charStringsDict=charstrings,
        privateDict={},
    )
    fb.setupHorizontalMetrics({g: (500, 0) for g in glyph_order})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family_name, "styleName": style_name})
    fb.setupOS2()
    fb.setupPost()
    return fb.font


FULL_KHMER_FEATURE_CODE = """
languagesystem DFLT dflt;
languagesystem khmr dflt;

markClass uni17B7 <anchor 0 750> @ABV_MARK;
markClass uni17BB <anchor 0 -100> @BLW_MARK;

feature pref {
    sub uni17D2 uni179A by coeng_ro;
} pref;

feature blwf {
    sub uni17D2 uni1780 by coeng_ka;
} blwf;

feature abvf {
    sub uni17CC by robat_alt;
} abvf;

feature pstf {
    sub uni17BE by vowel_oe_pst;
} pstf;

feature abvm {
    pos base uni1780 <anchor 250 750> mark @ABV_MARK;
} abvm;

feature blwm {
    pos base uni1780 <anchor 250 -100> mark @BLW_MARK;
} blwm;

feature mkmk {
    pos mark uni17B7 <anchor 0 850> mark @ABV_MARK;
} mkmk;
"""

EXTRA_KHMER_GLYPHS = ("coeng_ro", "coeng_ka", "robat_alt", "vowel_oe_pst")


@pytest.fixture
def valid_khmer_ttf_path(tmp_path: Path) -> Path:
    """Create a valid synthetic Khmer TTF file on disk."""
    font = build_synthetic_ttf(
        extra_glyphs=EXTRA_KHMER_GLYPHS,
        feature_code=FULL_KHMER_FEATURE_CODE,
    )
    out = tmp_path / "ValidKhmer.ttf"
    font.save(out)
    font.close()
    return out


@pytest.fixture
def valid_khmer_otf_path(tmp_path: Path) -> Path:
    """Create a valid synthetic Khmer OTF (CFF) file on disk."""
    font = build_synthetic_otf()
    out = tmp_path / "ValidKhmer.otf"
    font.save(out)
    font.close()
    return out


def build_process_source(*, variable: bool, extra_codepoints: Iterable[int] = ()) -> TTFont:
    """Synthetic font that passes every inspection gate: full Khmer set, Khmer features, OFL names."""
    font = build_synthetic_ttf(
        codepoints=[*all_khmer_codepoints(), *extra_codepoints],
        extra_glyphs=EXTRA_KHMER_GLYPHS,
        feature_code=FULL_KHMER_FEATURE_CODE,
        variable=variable,
        license_names=True,
    )
    font.recalcTimestamp = False
    return font


@pytest.fixture
def variable_source_path(tmp_path: Path) -> Path:
    """Variable synthetic font (Khmer + Latin) saved to disk."""
    font = build_process_source(variable=True, extra_codepoints=LATIN_TEST_CODEPOINTS)
    out = tmp_path / "SourceVariable.ttf"
    font.save(out)
    font.close()
    return out


@pytest.fixture
def static_source_path(tmp_path: Path) -> Path:
    """Static synthetic font (Khmer + Latin) saved to disk."""
    font = build_process_source(variable=False, extra_codepoints=LATIN_TEST_CODEPOINTS)
    out = tmp_path / "SourceStatic.ttf"
    font.save(out)
    font.close()
    return out
