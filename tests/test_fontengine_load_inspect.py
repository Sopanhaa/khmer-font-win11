"""Tests for task 3.4: font loading and structural metadata inspection."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph

from khmerfonts.errors import FontLoadError
from khmerfonts.fontengine.inspect import inspect_font
from khmerfonts.fontengine.load import load_font
from tests.conftest import build_synthetic_ttf


def test_load_and_inspect_valid_ttf(valid_khmer_ttf_path: Path) -> None:
    font = load_font(valid_khmer_ttf_path)
    try:
        info, report = inspect_font(font, path=valid_khmer_ttf_path)
    finally:
        font.close()

    assert report.is_valid
    assert info.outline_format == "glyf"
    assert info.units_per_em == 1000
    assert info.glyph_count == len(font.getGlyphOrder())
    assert info.names["family"] == "Synthetic Khmer"
    assert info.names["subfamily"] == "Regular"
    assert info.is_variable is False


def test_load_and_inspect_valid_otf(valid_khmer_otf_path: Path) -> None:
    font = load_font(valid_khmer_otf_path)
    try:
        info, report = inspect_font(font, path=valid_khmer_otf_path)
    finally:
        font.close()

    assert report.is_valid
    assert info.outline_format == "CFF"
    assert "CFF " in info.tables
    assert info.names["family"] == "Synthetic Khmer CFF"


def test_inspect_variable_font_axes(tmp_path: Path) -> None:
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "ka"])
    fb.setupCharacterMap({0x1780: "ka"})
    fb.setupGlyf({".notdef": Glyph(), "ka": Glyph()})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "ka": (500, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "Var Khmer", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    fb.setupFvar([("wght", 100.0, 400.0, 900.0, "Weight")], [])
    var_path = tmp_path / "VarKhmer.ttf"
    fb.font.save(var_path)
    fb.font.close()

    font = load_font(var_path)
    try:
        info, report = inspect_font(font, path=var_path)
    finally:
        font.close()

    assert report.is_valid
    assert info.is_variable is True
    assert len(info.axes) == 1
    assert info.axes[0].tag == "wght"
    assert (info.axes[0].min_value, info.axes[0].default_value, info.axes[0].max_value) == (
        100.0,
        400.0,
        900.0,
    )


def test_load_missing_and_directory_fail(tmp_path: Path) -> None:
    with pytest.raises(FontLoadError) as missing_exc:
        load_font(tmp_path / "does_not_exist.ttf")
    assert missing_exc.value.code == "FONT_NOT_FOUND"

    with pytest.raises(FontLoadError) as dir_exc:
        load_font(tmp_path)
    assert dir_exc.value.code == "FONT_NOT_FILE"


def test_load_unsupported_formats_fail(tmp_path: Path) -> None:
    woff2 = tmp_path / "font.woff2"
    woff2.write_bytes(b"wOF2" + b"\x00" * 32)
    with pytest.raises(FontLoadError) as exc_info:
        load_font(woff2)
    assert exc_info.value.code == "FONT_UNSUPPORTED_FORMAT"

    disguised_woff = tmp_path / "disguised.ttf"
    disguised_woff.write_bytes(b"wOFF" + b"\x00" * 32)
    with pytest.raises(FontLoadError) as disguised_exc:
        load_font(disguised_woff)
    assert disguised_exc.value.code == "FONT_UNSUPPORTED_FORMAT"

    ttc = tmp_path / "family.ttc"
    ttc.write_bytes(b"ttcf" + b"\x00" * 32)
    with pytest.raises(FontLoadError) as ttc_exc:
        load_font(ttc)
    assert ttc_exc.value.code == "FONT_COLLECTION_INDEX_REQUIRED"


def test_load_malformed_font_files_fail(tmp_path: Path) -> None:
    garbage = tmp_path / "garbage.ttf"
    garbage.write_bytes(b"NOT_A_FONT_HEADER_12345")
    with pytest.raises(FontLoadError) as exc_info:
        load_font(garbage)
    assert exc_info.value.code == "FONT_INVALID_HEADER"

    zero_tables = tmp_path / "zero_tables.ttf"
    zero_tables.write_bytes(b"\x00\x01\x00\x00" + b"\x00" * 8)
    with pytest.raises(FontLoadError) as zero_exc:
        load_font(zero_tables)
    assert zero_exc.value.code == "FONT_NO_TABLES"

    truncated = tmp_path / "truncated.ttf"
    truncated.write_bytes(b"\x00\x01\x00\x00\x00\x01" + b"\x00" * 6)
    with pytest.raises(FontLoadError):
        load_font(truncated)


def test_load_corrupt_table_detected_eagerly(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    raw = bytearray(valid_khmer_ttf_path.read_bytes())
    # Locate the 'cmap' table entry in SFNT directory (starts at offset 12, 16 bytes each)
    num_tables = struct.unpack(">H", raw[4:6])[0]
    corrupted = False
    for idx in range(num_tables):
        entry_offset = 12 + idx * 16
        tag = raw[entry_offset : entry_offset + 4]
        if tag == b"cmap":
            table_offset, table_length = struct.unpack(
                ">II", raw[entry_offset + 8 : entry_offset + 16]
            )
            # Corrupt table header with invalid subtable count / garbage
            raw[table_offset : table_offset + min(12, table_length)] = b"\xff" * min(
                12, table_length
            )
            corrupted = True
            break
    assert corrupted

    broken_path = tmp_path / "corrupt_cmap.ttf"
    broken_path.write_bytes(raw)
    with pytest.raises(FontLoadError) as exc_info:
        load_font(broken_path)
    assert exc_info.value.code == "FONT_CORRUPT_TABLE"
    assert exc_info.value.detail == "cmap"


def test_inspect_reports_missing_required_tables() -> None:
    font: TTFont = build_synthetic_ttf(codepoints=[0x1780])
    try:
        del font["OS/2"]
        del font["loca"]
        info, report = inspect_font(font)
    finally:
        font.close()

    codes = {issue.code for issue in report.errors}
    assert "STRUCT_MISSING_TABLE" in codes
    assert "STRUCT_MISSING_LOCA" in codes
    assert info.weight_class is None


def test_inspect_reports_missing_unicode_cmap() -> None:
    font = build_synthetic_ttf(codepoints=[0x1780])
    try:
        font["cmap"].tables = []
        _, report = inspect_font(font)
    finally:
        font.close()

    assert any(issue.code == "STRUCT_NO_UNICODE_CMAP" for issue in report.errors)
