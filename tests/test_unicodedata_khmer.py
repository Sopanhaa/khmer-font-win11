"""Tests for task 3.3: Khmer Unicode character set data and loader."""

from __future__ import annotations

from khmerfonts.unicodedata_khmer import (
    DATA_FILE_PATH,
    KhmerCodepointSet,
    compare_with_unicodedata,
    load_khmer_codepoints,
)


def test_khmer_codepoints_counts_and_groups() -> None:
    assert DATA_FILE_PATH.is_file()
    cp_set = load_khmer_codepoints()

    assert len(cp_set.khmer_block_codepoints) == 114
    assert len(cp_set.khmer_symbols_codepoints) == 32
    assert len(cp_set.entries) == 150

    required_cps = {e.codepoint for e in cp_set.required}
    recommended_cps = {e.codepoint for e in cp_set.recommended}
    optional_cps = {e.codepoint for e in cp_set.optional}

    # No overlap across severity groups
    assert not (required_cps & recommended_cps)
    assert not (required_cps & optional_cps)
    assert not (recommended_cps & optional_cps)

    # Spot-check key required/recommended/optional rules from architecture.md 7.3
    assert {0x1780, 0x17A2, 0x17B6, 0x17D2, 0x17DD, 0x17E0, 0x25CC, 0x200C} <= required_cps
    assert {0x17A5, 0x17D4, 0x17DB, 0x200B, 0x200D} <= recommended_cps
    assert {0x17A3, 0x17A4, 0x17B4, 0x17B5, 0x17D8, 0x19E0, 0x19FF} <= optional_cps


def test_khmer_codepoints_match_python_unicodedata() -> None:
    cp_set = load_khmer_codepoints()
    differences = compare_with_unicodedata(cp_set)
    assert differences == []


def test_compare_with_unicodedata_detects_mismatch() -> None:
    cp_set = load_khmer_codepoints()
    truncated = KhmerCodepointSet(
        unicode_version=cp_set.unicode_version,
        entries=cp_set.entries[1:],
    )
    differences = compare_with_unicodedata(truncated)
    assert len(differences) == 1
    assert "U+1780" in differences[0]
