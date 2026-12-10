"""Tests for fontengine/process/instancing.py."""

from __future__ import annotations

from typing import Any

import pytest
from fontTools.ttLib import TTFont, newTable

from khmerfonts.errors import BuildError
from khmerfonts.fontengine.process import instancing
from khmerfonts.fontengine.process.common import layout_signature, serialize_font, sha256_hex
from khmerfonts.fontengine.process.instancing import instantiate_static, validate_axes
from tests.conftest import LATIN_TEST_CODEPOINTS, build_process_source

REGULAR = {"wght": 400, "wdth": 100}
BOLD = {"wght": 700, "wdth": 100}


@pytest.fixture
def variable_font() -> TTFont:
    return build_process_source(variable=True, extra_codepoints=LATIN_TEST_CODEPOINTS)


def advance(font: TTFont, glyph: str = "uni1780") -> int:
    return int(font["hmtx"][glyph][0])


def right_edge(font: TTFont, glyph: str = "uni1780") -> int:
    return int(font["glyf"][glyph].xMax)


def test_static_instance_has_no_variation_tables(variable_font: TTFont) -> None:
    static, changes = instantiate_static(variable_font, BOLD)
    for tag in ("fvar", "gvar", "avar", "HVAR", "MVAR"):
        assert tag not in static
    assert any("pinned axes: wdth=100, wght=700" in change for change in changes)
    assert static["OS/2"].usWeightClass == 700


def test_instances_differ_by_axis_location(variable_font: TTFont) -> None:
    regular, _ = instantiate_static(variable_font, REGULAR)
    bold, _ = instantiate_static(variable_font, BOLD)
    assert advance(regular) == 500
    assert advance(bold) == 560  # 400 -> 700 is 0.6 of the way to 900: 500 + 0.6 * 100
    assert right_edge(regular) == 400
    assert right_edge(bold) == 460
    assert regular["OS/2"].usWeightClass == 400


def test_layout_and_metadata_preserved(variable_font: TTFont) -> None:
    before = layout_signature(variable_font)
    static, changes = instantiate_static(variable_font, BOLD)
    after = layout_signature(static)
    assert before == after
    assert before["GSUB"]["present"] and before["GPOS"]["present"]
    assert set(after["GSUB"]["features"]) >= {"pref", "blwf", "abvf", "pstf"}
    assert any("unchanged" in change for change in changes)

    def texts(font: TTFont, name_id: int) -> list[str]:
        return [r.toUnicode() for r in font["name"].names if r.nameID == name_id]

    for name_id in (0, 13, 14):
        assert texts(static, name_id) == texts(variable_font, name_id) != []
    assert static["head"].unitsPerEm == variable_font["head"].unitsPerEm


def test_input_font_is_not_modified(variable_font: TTFont) -> None:
    before = serialize_font(variable_font)
    instantiate_static(variable_font, BOLD)
    assert "fvar" in variable_font
    assert serialize_font(variable_font) == before


def test_repeated_instancing_is_reproducible(variable_font: TTFont) -> None:
    first, _ = instantiate_static(variable_font, BOLD)
    second, _ = instantiate_static(variable_font, BOLD)
    assert sha256_hex(serialize_font(first)) == sha256_hex(serialize_font(second))


def test_unused_variation_names_are_cleaned_up(variable_font: TTFont) -> None:
    static, _ = instantiate_static(variable_font, REGULAR)
    leftover = [r.nameID for r in static["name"].names if r.nameID >= 256]
    assert leftover == []


@pytest.mark.parametrize(
    ("axes", "code"),
    [
        ({}, "INSTANCING_AXES_MISSING"),
        ({"wght": 400}, "INSTANCING_AXES_MISSING"),
        ({"wght": 400, "wdth": 100, "ital": 0}, "INSTANCING_UNKNOWN_AXIS"),
        ({"wght": 1000, "wdth": 100}, "INSTANCING_AXIS_OUT_OF_RANGE"),
        ({"wght": 50, "wdth": 100}, "INSTANCING_AXIS_OUT_OF_RANGE"),
        ({"wght": 400, "wdth": 120}, "INSTANCING_AXIS_OUT_OF_RANGE"),
        ({"wght": float("nan"), "wdth": 100}, "INSTANCING_INVALID_AXIS_VALUE"),
        ({"wght": float("inf"), "wdth": 100}, "INSTANCING_INVALID_AXIS_VALUE"),
        ({"wght": "400", "wdth": 100}, "INSTANCING_INVALID_AXIS_VALUE"),
        ({"wght": True, "wdth": 100}, "INSTANCING_INVALID_AXIS_VALUE"),
    ],
)
def test_invalid_axes_are_rejected(variable_font: TTFont, axes: dict[str, Any], code: str) -> None:
    with pytest.raises(BuildError) as exc_info:
        instantiate_static(variable_font, axes)
    assert exc_info.value.code == code


def test_static_font_cannot_be_instanced() -> None:
    static = build_process_source(variable=False)
    with pytest.raises(BuildError) as exc_info:
        instantiate_static(static, REGULAR)
    assert exc_info.value.code == "INSTANCING_NOT_VARIABLE"
    assert not instancing.is_variable(static)


def test_cff2_variable_fonts_are_unsupported(variable_font: TTFont) -> None:
    variable_font["CFF2"] = newTable("CFF2")
    with pytest.raises(BuildError) as exc_info:
        instantiate_static(variable_font, REGULAR)
    assert exc_info.value.code == "INSTANCING_UNSUPPORTED_OUTLINES"


def test_fonttools_failure_is_wrapped(
    variable_font: TTFont, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: Any, **kwargs: Any) -> TTFont:
        raise ValueError("synthetic failure")

    monkeypatch.setattr(instancing.instancer, "instantiateVariableFont", boom)
    with pytest.raises(BuildError) as exc_info:
        instantiate_static(variable_font, REGULAR)
    assert exc_info.value.code == "INSTANCING_FAILED"


def test_layout_change_is_detected(
    variable_font: TTFont, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = instancing.instancer.instantiateVariableFont

    def drop_gpos(font: TTFont, *args: Any, **kwargs: Any) -> TTFont:
        result = real(font, *args, **kwargs)
        del result["GPOS"]
        return result

    monkeypatch.setattr(instancing.instancer, "instantiateVariableFont", drop_gpos)
    with pytest.raises(BuildError) as exc_info:
        instantiate_static(variable_font, REGULAR)
    assert exc_info.value.code == "INSTANCING_LAYOUT_CHANGED"
    assert "GPOS" in str(exc_info.value)


def test_validate_axes_returns_floats(variable_font: TTFont) -> None:
    assert validate_axes(variable_font, {"wght": 400, "wdth": 100}) == {
        "wght": 400.0,
        "wdth": 100.0,
    }
