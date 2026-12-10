"""Tests for fontengine/process/renaming.py."""

from __future__ import annotations

from typing import Any

import pytest
from fontTools.ttLib import TTFont

from khmerfonts import __version__
from khmerfonts.errors import BuildError
from khmerfonts.fontengine.process import renaming
from khmerfonts.fontengine.process.common import serialize_font, sha256_hex
from khmerfonts.fontengine.process.instancing import instantiate_static
from khmerfonts.fontengine.process.renaming import (
    FS_SELECTION_BOLD,
    FS_SELECTION_ITALIC,
    FS_SELECTION_REGULAR,
    apply_name_plan,
    check_collisions,
    clean_family_name,
    ensure_distinct_styles,
    parse_style,
    plan_names,
)
from tests.conftest import build_process_source, build_synthetic_otf, build_synthetic_ttf

FAMILY = "Khmer System Noto"


@pytest.fixture
def source() -> TTFont:
    return build_process_source(variable=False)


def records(font: TTFont, name_id: int) -> list[tuple[int, int, int, str]]:
    return [
        (r.platformID, r.platEncID, r.langID, r.toUnicode())
        for r in font["name"].names
        if r.nameID == name_id
    ]


def windows_name(font: TTFont, name_id: int) -> str:
    return str(font["name"].getName(name_id, 3, 1, 0x409).toUnicode())


@pytest.mark.parametrize(
    ("style", "id1", "id2", "id17", "full", "postscript", "bold", "italic"),
    [
        ("Regular", FAMILY, "Regular", "Regular", FAMILY, "KhmerSystemNoto-Regular", False, False),
        ("Bold", FAMILY, "Bold", "Bold", f"{FAMILY} Bold", "KhmerSystemNoto-Bold", True, False),
        ("Italic", FAMILY, "Italic", "Italic", f"{FAMILY} Italic", "KhmerSystemNoto-Italic", False, True),
        (
            "Bold Italic",
            FAMILY,
            "Bold Italic",
            "Bold Italic",
            f"{FAMILY} Bold Italic",
            "KhmerSystemNoto-BoldItalic",
            True,
            True,
        ),
        ("regular", FAMILY, "Regular", "Regular", FAMILY, "KhmerSystemNoto-Regular", False, False),
        (
            "Light",
            f"{FAMILY} Light",
            "Regular",
            "Light",
            f"{FAMILY} Light",
            "KhmerSystemNoto-Light",
            False,
            False,
        ),
        (
            "SemiBold",
            f"{FAMILY} SemiBold",
            "Regular",
            "SemiBold",
            f"{FAMILY} SemiBold",
            "KhmerSystemNoto-SemiBold",
            False,
            False,
        ),
        (
            "Light Italic",
            f"{FAMILY} Light",
            "Italic",
            "Light Italic",
            f"{FAMILY} Light Italic",
            "KhmerSystemNoto-LightItalic",
            False,
            True,
        ),
        (
            "Semi Bold",
            f"{FAMILY} Semi Bold",
            "Regular",
            "Semi Bold",
            f"{FAMILY} Semi Bold",
            "KhmerSystemNoto-SemiBold",
            False,
            False,
        ),
    ],
)
def test_style_linking_rules(
    source: TTFont,
    style: str,
    id1: str,
    id2: str,
    id17: str,
    full: str,
    postscript: str,
    bold: bool,
    italic: bool,
) -> None:
    plan = plan_names(source, FAMILY, style)
    assert (plan.family, plan.subfamily) == (id1, id2)
    assert plan.typographic_family == FAMILY
    assert plan.typographic_subfamily == id17
    assert plan.full_name == full
    assert plan.postscript_name == postscript
    assert (plan.bold, plan.italic) == (bold, italic)
    # IDs 1/2 may only ever use the four style-linked subfamily names.
    assert plan.subfamily in ("Regular", "Italic", "Bold", "Bold Italic")
    assert plan.unique_id.endswith(f";{postscript}")


def test_apply_writes_consistent_records_and_keeps_license(source: TTFont) -> None:
    before = {n: records(source, n) for n in (0, 13, 14)}
    assert all(before.values())
    # FontBuilder adds Macintosh records too; they must not survive the rename.
    assert any(r[0] == 1 for r in records(source, 1))

    plan = plan_names(source, FAMILY, "Bold")
    changes = apply_name_plan(source, plan)

    for name_id in (1, 2, 3, 4, 5, 6, 16, 17):
        found = records(source, name_id)
        assert len(found) == 1 and found[0][:3] == (3, 1, 0x409)
    assert windows_name(source, 1) == FAMILY
    assert windows_name(source, 2) == "Bold"
    assert windows_name(source, 16) == FAMILY
    assert windows_name(source, 17) == "Bold"
    assert windows_name(source, 4) == f"{FAMILY} Bold"
    assert windows_name(source, 6) == "KhmerSystemNoto-Bold"
    assert not any("Synthetic" in r[3] for n in (1, 4, 6, 16) for r in records(source, n))
    assert {n: records(source, n) for n in (0, 13, 14)} == before
    assert any("replaced" in change for change in changes)


def test_style_bits_follow_the_style(source: TTFont) -> None:
    for style, expected in (
        ("Regular", FS_SELECTION_REGULAR),
        ("Bold", FS_SELECTION_BOLD),
        ("Italic", FS_SELECTION_ITALIC),
        ("Bold Italic", FS_SELECTION_BOLD | FS_SELECTION_ITALIC),
        ("Light", FS_SELECTION_REGULAR),
    ):
        font = build_process_source(variable=False)
        font["OS/2"].fsSelection |= FS_SELECTION_BOLD | FS_SELECTION_ITALIC  # stale bits
        apply_name_plan(font, plan_names(font, FAMILY, style))
        mask = FS_SELECTION_ITALIC | FS_SELECTION_BOLD | FS_SELECTION_REGULAR
        assert font["OS/2"].fsSelection & mask == expected, style
        assert font["head"].macStyle & 0b11 == (
            (1 if "Bold" in style else 0) | (2 if "Italic" in style else 0)
        )


def test_regular_and_bold_instances_form_one_style_linked_family() -> None:
    variable = build_process_source(variable=True)
    members: list[TTFont] = []
    for style, axes in (("Regular", {"wght": 400, "wdth": 100}), ("Bold", {"wght": 700, "wdth": 100})):
        instance, _ = instantiate_static(variable, axes)
        apply_name_plan(instance, plan_names(variable, FAMILY, style))
        members.append(instance)
    regular, bold = members

    assert windows_name(regular, 1) == windows_name(bold, 1) == FAMILY
    assert windows_name(regular, 16) == windows_name(bold, 16) == FAMILY
    assert (windows_name(regular, 2), windows_name(bold, 2)) == ("Regular", "Bold")
    assert regular["OS/2"].fsSelection & FS_SELECTION_REGULAR
    assert bold["OS/2"].fsSelection & FS_SELECTION_BOLD
    assert not bold["OS/2"].fsSelection & FS_SELECTION_REGULAR
    assert (regular["OS/2"].usWeightClass, bold["OS/2"].usWeightClass) == (400, 700)
    assert (regular["head"].macStyle & 1, bold["head"].macStyle & 1) == (0, 1)
    plans = [plan_names(variable, FAMILY, s) for s in ("Regular", "Bold")]
    ensure_distinct_styles(plans)


def test_weight_mismatch_is_reported_not_hidden(source: TTFont) -> None:
    assert source["OS/2"].usWeightClass == 400
    changes = apply_name_plan(source, plan_names(source, FAMILY, "Bold"))
    assert any(c.startswith("warning:") and "700" in c for c in changes)


def test_duplicate_style_slots_are_rejected(source: TTFont) -> None:
    regular = plan_names(source, FAMILY, "Regular")
    with pytest.raises(BuildError) as exc_info:
        ensure_distinct_styles([regular, plan_names(source, FAMILY, "regular")])
    assert exc_info.value.code == "NAME_STYLE_DUPLICATE"
    # Two non-RIBBI styles are distinct because ID 1 contains the style.
    ensure_distinct_styles([plan_names(source, FAMILY, "Light"), plan_names(source, FAMILY, "Medium")])


def test_version_string_records_modification_once(source: TTFont) -> None:
    source["name"].setName("Version 2.004", 5, 3, 1, 0x409)
    plan = plan_names(source, FAMILY, "Regular")
    assert plan.version_string == f"Version 2.004;khmerfonts {__version__}"
    source["name"].setName(plan.version_string, 5, 3, 1, 0x409)
    assert plan_names(source, FAMILY, "Regular").version_string == plan.version_string


def test_otf_cff_names_are_updated() -> None:
    otf = build_synthetic_otf()
    plan = plan_names(otf, FAMILY, "Regular")
    apply_name_plan(otf, plan)
    cff = otf["CFF "].cff
    assert cff.fontNames[0] == plan.postscript_name == windows_name(otf, 6)
    assert cff.topDictIndex[0].FullName == plan.full_name


@pytest.mark.parametrize(
    ("family", "style", "kwargs", "code"),
    [
        ("", "Regular", {}, "NAME_FAMILY_EMPTY"),
        ("   ", "Regular", {}, "NAME_FAMILY_EMPTY"),
        ("Bad\x00Name", "Regular", {}, "NAME_FAMILY_INVALID"),
        ("Fine", "Bold/Italic", {}, "NAME_STYLE_INVALID"),
        ("Fine", "", {}, "NAME_STYLE_INVALID"),
        ("A" * 32, "Regular", {}, "NAME_TOO_LONG"),
        ("A" * 26, "Light", {}, "NAME_TOO_LONG"),
        ("ខ្មែរ", "Regular", {}, "NAME_POSTSCRIPT_INVALID"),
        ("Fine", "Regular", {"postscript_family": "Bad Name"}, "NAME_POSTSCRIPT_INVALID"),
        ("Fine", "Regular", {"postscript_family": "Bad(Name)"}, "NAME_POSTSCRIPT_INVALID"),
        ("A" * 31, "Regular", {"postscript_family": "P" * 60}, "NAME_TOO_LONG"),
    ],
)
def test_invalid_names_are_rejected(
    source: TTFont, family: str, style: str, kwargs: dict[str, Any], code: str
) -> None:
    with pytest.raises(BuildError) as exc_info:
        plan_names(source, family, style, **kwargs)
    assert exc_info.value.code == code


def test_khmer_family_with_explicit_postscript_family(source: TTFont) -> None:
    plan = plan_names(source, "ខ្មែរ ស៊ីស្ទីម", "Bold", postscript_family="KhmerSystem")
    assert plan.family == "ខ្មែរ ស៊ីស្ទីម"
    assert plan.postscript_name == "KhmerSystem-Bold"


def test_limit_of_31_characters_is_inclusive(source: TTFont) -> None:
    assert plan_names(source, "A" * 31, "Regular").family == "A" * 31


@pytest.mark.parametrize(
    "family",
    ["Leelawadee UI", "leelawadee  ui", "LeelawadeeUI", "Segoe UI Variable", "Khmer UI", "DaunPenh"],
)
def test_windows_family_names_are_refused(source: TTFont, family: str) -> None:
    plan = plan_names(source, family, "Regular")
    with pytest.raises(BuildError) as exc_info:
        check_collisions(plan, source)
    assert exc_info.value.code == "NAME_COLLISION"
    assert "Windows" in exc_info.value.message


def test_windows_family_with_style_is_refused(source: TTFont) -> None:
    # "Leelawadee UI Semilight" is a real family name (name ID 1 of LeelUIsl.ttf).
    plan = plan_names(source, "Leelawadee UI", "Semilight")
    with pytest.raises(BuildError):
        check_collisions(plan, source)


def test_source_and_inventory_names_are_refused(source: TTFont) -> None:
    with pytest.raises(BuildError) as same:
        check_collisions(plan_names(source, "Synthetic Khmer", "Regular"), source)
    assert "source font" in same.value.message

    plan = plan_names(source, "Installed Already", "Regular")
    check_collisions(plan, source)
    with pytest.raises(BuildError) as inventory:
        check_collisions(plan, source, reserved_family_names=["installed already"])
    assert inventory.value.code == "NAME_COLLISION"


def test_unique_family_is_accepted(source: TTFont) -> None:
    check_collisions(plan_names(source, FAMILY, "Regular"), source)


def test_postscript_name_equal_to_source_is_refused() -> None:
    font = build_synthetic_ttf(codepoints=[0x1780])
    font["name"].setName("Original-Regular", 6, 3, 1, 0x409)
    plan = plan_names(font, "Original", "Regular")
    with pytest.raises(BuildError):
        check_collisions(plan, font)


def test_renaming_is_reproducible() -> None:
    hashes = set()
    for _ in range(2):
        font = build_process_source(variable=False)
        apply_name_plan(font, plan_names(font, FAMILY, "Regular"))
        hashes.add(sha256_hex(serialize_font(font)))
    assert len(hashes) == 1


def test_layout_change_during_renaming_is_detected(
    source: TTFont, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = iter([{"x": 1}, {"x": 2}])
    monkeypatch.setattr(renaming, "layout_signature", lambda font: next(calls))
    with pytest.raises(BuildError) as exc_info:
        apply_name_plan(source, plan_names(source, FAMILY, "Regular"))
    assert exc_info.value.code == "RENAMING_LAYOUT_CHANGED"


def test_helpers() -> None:
    assert clean_family_name("  A   B ") == "A B"
    assert parse_style("light  italic") == ("light", "Italic")
    assert parse_style("OBLIQUE") == ("Regular", "Oblique")
    assert renaming.postscript_safe("A b-c(d)é") == "Abcd"
