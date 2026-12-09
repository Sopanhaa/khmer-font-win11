"""Shared fixtures and synthetic font builders for khmerfonts tests."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph

from khmerfonts.unicodedata_khmer import load_khmer_codepoints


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
) -> TTFont:
    """Build an in-memory synthetic TrueType font for testing."""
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
    fb.setupGlyf({g: Glyph() for g in glyph_order})
    fb.setupHorizontalMetrics({g: (500, 0) for g in glyph_order})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family_name, "styleName": style_name})
    fb.setupOS2()
    fb.setupPost()

    if feature_code:
        fb.addOpenTypeFeatures(feature_code)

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
