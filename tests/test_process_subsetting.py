"""Tests for fontengine/process/subsetting.py."""

from __future__ import annotations

from typing import Any

import pytest
from fontTools.ttLib import TTFont

from khmerfonts.errors import BuildError
from khmerfonts.fontengine.layout import inspect_layout
from khmerfonts.fontengine.process import subsetting
from khmerfonts.fontengine.process.common import serialize_font, sha256_hex
from khmerfonts.fontengine.process.subsetting import subset_scripts
from tests.conftest import (
    CYRILLIC_TEST_CODEPOINTS,
    EXTRA_KHMER_GLYPHS,
    LATIN_TEST_CODEPOINTS,
    all_khmer_codepoints,
    build_process_source,
    build_synthetic_ttf,
)


@pytest.fixture
def multiscript_font() -> TTFont:
    # Khmer + Latin + Cyrillic + unreferenced GSUB substitution targets.
    return build_process_source(
        variable=False,
        extra_codepoints=[*LATIN_TEST_CODEPOINTS, *CYRILLIC_TEST_CODEPOINTS],
    )


def test_subset_keeps_khmer_and_requested_script_and_drops_others(multiscript_font: TTFont) -> None:
    subsetted, changes = subset_scripts(multiscript_font, ["Khmer", "Latin"])
    cmap = subsetted.getBestCmap() or {}
    glyphs = set(subsetted.getGlyphOrder())

    for cp in all_khmer_codepoints():
        assert cp in cmap
    for cp in (0x0041, 0x0061, 0x0020):  # Latin 'A', 'a', space
        assert cp in cmap
    for cp in CYRILLIC_TEST_CODEPOINTS:
        assert cp not in cmap

    # OpenType layout closure must retain every Khmer substitution glyph.
    for gname in EXTRA_KHMER_GLYPHS:
        assert gname in glyphs

    layout, report = inspect_layout(subsetted)
    assert report.is_valid
    assert set(layout.gsub.scripts["khmr"]["dflt"]) >= {"pref", "blwf", "abvf", "pstf"}
    assert set(layout.gpos.scripts["khmr"]["dflt"]) >= {"abvm", "blwm", "mkmk"}
    assert any("layout_closure=True" in change for change in changes)


def test_subset_khmer_only_drops_latin_and_cyrillic(multiscript_font: TTFont) -> None:
    subsetted, _ = subset_scripts(multiscript_font, ["Khmer"])
    cmap = subsetted.getBestCmap() or {}
    assert 0x0041 not in cmap
    assert 0x0410 not in cmap
    for cp in all_khmer_codepoints():
        assert cp in cmap


def test_subset_does_not_mutate_input_and_is_reproducible(multiscript_font: TTFont) -> None:
    before = serialize_font(multiscript_font)
    first, _ = subset_scripts(multiscript_font, ["Khmer", "Latin"])
    second, _ = subset_scripts(multiscript_font, ["Khmer", "Latin"])
    assert serialize_font(multiscript_font) == before
    assert sha256_hex(serialize_font(first)) == sha256_hex(serialize_font(second))


def test_subset_rejects_dropping_khmer_or_unknown_script(multiscript_font: TTFont) -> None:
    with pytest.raises(BuildError) as empty:
        subset_scripts(multiscript_font, [])
    assert empty.value.code == "SUBSET_SCRIPTS_EMPTY"

    with pytest.raises(BuildError) as no_khmer:
        subset_scripts(multiscript_font, ["Latin"])
    assert no_khmer.value.code == "SUBSET_KHMER_REQUIRED"

    with pytest.raises(BuildError) as unknown:
        subset_scripts(multiscript_font, ["Khmer", "Klingon"])
    assert unknown.value.code == "SUBSET_UNKNOWN_SCRIPT"


def test_subset_rejects_variable_and_invalid_source() -> None:
    variable = build_process_source(variable=True)
    with pytest.raises(BuildError) as var_exc:
        subset_scripts(variable, ["Khmer"])
    assert var_exc.value.code == "SUBSET_VARIABLE_UNSUPPORTED"

    broken = build_synthetic_ttf(codepoints=[0x1780])
    with pytest.raises(BuildError) as invalid_exc:
        subset_scripts(broken, ["Khmer"])
    assert invalid_exc.value.code == "SUBSET_SOURCE_INVALID"


def test_subset_rejects_when_required_khmer_or_feature_is_lost(
    multiscript_font: TTFont, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_subset = subsetting.subset.Subsetter.subset

    def drop_ka(self: Any, font: TTFont) -> None:
        real_subset(self, font)
        for table in font["cmap"].tables:
            table.cmap.pop(0x1780, None)

    monkeypatch.setattr(subsetting.subset.Subsetter, "subset", drop_ka)
    with pytest.raises(BuildError) as lost_cp:
        subset_scripts(multiscript_font, ["Khmer"])
    assert lost_cp.value.code == "SUBSET_LOST_KHMER"


def test_subset_rejects_when_layout_feature_is_lost(
    multiscript_font: TTFont, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_subset = subsetting.subset.Subsetter.subset

    def drop_abvf(self: Any, font: TTFont) -> None:
        real_subset(self, font)
        records = font["GSUB"].table.FeatureList.FeatureRecord
        abvf_idx = [i for i, r in enumerate(records) if r.FeatureTag == "abvf"][0]
        for sr in font["GSUB"].table.ScriptList.ScriptRecord:
            if sr.ScriptTag == "khmr":
                sr.Script.DefaultLangSys.FeatureIndex = [
                    i for i in sr.Script.DefaultLangSys.FeatureIndex if i != abvf_idx
                ]

    monkeypatch.setattr(subsetting.subset.Subsetter, "subset", drop_abvf)
    with pytest.raises(BuildError) as lost_feat:
        subset_scripts(multiscript_font, ["Khmer"])
    assert lost_feat.value.code == "SUBSET_LAYOUT_FAILED"
    assert "abvf" in str(lost_feat.value)


def test_subset_wraps_subsetter_error(
    multiscript_font: TTFont, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self: Any, font: TTFont) -> None:
        raise RuntimeError("subsetter failure")

    monkeypatch.setattr(subsetting.subset.Subsetter, "subset", boom)
    with pytest.raises(BuildError) as exc_info:
        subset_scripts(multiscript_font, ["Khmer"])
    assert exc_info.value.code == "SUBSET_FAILED"
