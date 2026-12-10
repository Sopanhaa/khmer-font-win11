"""Tests for fontengine/process/rfn_guard.py (licence and Reserved Font Name guard)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fontTools.ttLib import TTFont

from khmerfonts.errors import BuildError
from khmerfonts.fontengine.process.rfn_guard import (
    APPROVED_LICENSE,
    contains_reserved_name,
    detect_license_ids,
    find_reserved_font_names,
    guard_names,
    inspect_licensing,
)
from tests.conftest import build_synthetic_ttf

OFL_13 = (
    "This Font Software is licensed under the SIL Open Font License, Version 1.1. "
    "This license is available with a FAQ at: https://scripts.sil.org/OFL"
)

# Boilerplate wording of the OFL 1.1 that mentions "Reserved Font Name" without declaring one.
OFL_BODY = """-----------------------------------------------------------
SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007
-----------------------------------------------------------

DEFINITIONS
"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

PERMISSION & CONDITIONS
3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the corresponding
Copyright Holder. This restriction only applies to the primary font name as
presented to the users.
"""


def make_font(
    *,
    copyright_text: str | None = "Copyright 2022 The Example Authors",
    description: str | None = OFL_13,
    url: str | None = None,
) -> TTFont:
    font = build_synthetic_ttf(codepoints=[0x1780])
    for name_id, value in ((0, copyright_text), (13, description), (14, url)):
        if value is not None:
            font["name"].setName(value, name_id, 3, 1, 0x409)
    return font


def write_license(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_ofl_without_reserved_name_is_approved() -> None:
    font = make_font()
    result = guard_names(font, ["Khmer System Noto", "KhmerSystemNoto-Regular"])
    assert result.license_id == APPROVED_LICENSE
    assert result.reserved_font_names == ()
    assert "font:nameID13" in result.sources


def test_ofl_file_only_is_approved(tmp_path: Path) -> None:
    font = make_font(description=None, copyright_text=None)
    license_file = write_license(tmp_path, "OFL.txt", OFL_BODY)
    result = guard_names(font, ["My Khmer"], [license_file])
    assert result.license_id == APPROVED_LICENSE
    assert result.reserved_font_names == ()


def test_boilerplate_wording_is_not_reported_as_reserved_name() -> None:
    names, unresolved = find_reserved_font_names(OFL_BODY)
    assert names == []
    assert unresolved is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Copyright (c) 2010, A (a.org), with Reserved Font Name Khmer.", ["Khmer"]),
        ('with Reserved Font Name "Foo Sans".', ["Foo Sans"]),
        ('with Reserved Font Names "Alpha" and "Beta".', ["Alpha", "Beta"]),
        ("(with Reserved Font Names Alpha, Beta and Gamma)", ["Alpha", "Beta", "Gamma"]),
        ("with RESERVED FONT NAME Khmer", ["Khmer"]),
        ("Copyright 2022 X. Font is released without Reserved Font Name.", []),
    ],
)
def test_reserved_name_parsing(text: str, expected: list[str]) -> None:
    names, unresolved = find_reserved_font_names(text)
    assert names == expected
    assert unresolved is False


def test_unfilled_placeholder_is_unresolved() -> None:
    names, unresolved = find_reserved_font_names(
        "Copyright (c) <dates>, <Copyright Holder>, with Reserved Font Name <Reserved Font Name>."
    )
    assert names == []
    assert unresolved is True


def test_rfn_in_copyright_blocks_matching_name_only() -> None:
    font = make_font(copyright_text="Copyright (c) 2010, Danh Hong, with Reserved Font Name Khmer.")
    result = guard_names(font, ["Angkor Test", "AngkorTest-Regular"])
    assert result.reserved_font_names == ("Khmer",)

    for blocked in ("Khmer System", "My KHMER-Font", "KhmerSystem-Regular", "ខ្មែរ Khmer"):
        with pytest.raises(BuildError) as exc_info:
            guard_names(font, [blocked])
        assert exc_info.value.code == "RFN_VIOLATION"


def test_rfn_in_supplied_license_file_blocks(tmp_path: Path) -> None:
    font = make_font()
    license_file = write_license(
        tmp_path,
        "OFL.txt",
        'Copyright (c) 2020 X, with Reserved Font Names "Orbit" and "Orbital".\n\n' + OFL_BODY,
    )
    with pytest.raises(BuildError) as exc_info:
        guard_names(font, ["Orbital Khmer"], [license_file])
    assert exc_info.value.code == "RFN_VIOLATION"
    assert guard_names(font, ["Angkor"], [license_file]).reserved_font_names == ("Orbit", "Orbital")


def test_unresolved_rfn_blocks_everything(tmp_path: Path) -> None:
    font = make_font()
    license_file = write_license(
        tmp_path, "LICENSE", "Copyright (c) <dates>, with Reserved Font Name <Name>.\n" + OFL_BODY
    )
    with pytest.raises(BuildError) as exc_info:
        guard_names(font, ["Anything"], [license_file])
    assert exc_info.value.code == "RFN_UNRESOLVED"


def test_missing_license_metadata_is_not_permission() -> None:
    font = make_font(copyright_text=None, description=None, url=None)
    with pytest.raises(BuildError) as exc_info:
        guard_names(font, ["Anything"])
    assert exc_info.value.code == "LICENSE_UNKNOWN"


def test_copyright_only_without_license_is_not_permission() -> None:
    font = make_font(description=None)
    with pytest.raises(BuildError) as exc_info:
        guard_names(font, ["Anything"])
    assert exc_info.value.code == "LICENSE_UNKNOWN"


def test_unapproved_licenses_are_blocked() -> None:
    apache = make_font(description="Licensed under the Apache License, Version 2.0")
    with pytest.raises(BuildError) as exc_info:
        guard_names(apache, ["Anything"])
    assert exc_info.value.code == "LICENSE_NOT_APPROVED"

    microsoft = make_font(
        description="Microsoft supplied font. You may use this font to create, display, "
        "and print content as permitted by the license terms."
    )
    with pytest.raises(BuildError) as exc_info:
        guard_names(microsoft, ["Anything"])
    assert exc_info.value.code == "LICENSE_NOT_APPROVED"


def test_unversioned_ofl_is_blocked() -> None:
    font = make_font(description="Licensed under the SIL Open Font License", url="https://scripts.sil.org/OFL")
    with pytest.raises(BuildError) as exc_info:
        guard_names(font, ["Anything"])
    assert exc_info.value.code == "LICENSE_VERSION_UNVERIFIED"


def test_url_record_does_not_downgrade_versioned_license() -> None:
    font = make_font(url="https://scripts.sil.org/OFL")
    assert inspect_licensing(font).license_ids == (APPROVED_LICENSE,)


def test_contradicting_sources_are_blocked(tmp_path: Path) -> None:
    # The situation found in Khmer-Regular.ttf: OFL.txt next to an Apache-2.0 name record.
    font = make_font(description="Licensed under the Apache License, Version 2.0")
    license_file = write_license(
        tmp_path, "OFL.txt", 'Copyright 2010 X, with Reserved Font Name Khmer.\n' + OFL_BODY
    )
    with pytest.raises(BuildError) as exc_info:
        guard_names(font, ["Angkor"], [license_file])
    assert exc_info.value.code == "LICENSE_CONFLICT"


def test_missing_and_oversized_license_files(tmp_path: Path) -> None:
    font = make_font()
    with pytest.raises(BuildError) as missing:
        guard_names(font, ["Angkor"], [tmp_path / "nope.txt"])
    assert missing.value.code == "LICENSE_FILE_NOT_FOUND"

    big = tmp_path / "big.txt"
    big.write_bytes(b"x" * (1_048_576 + 1))
    with pytest.raises(BuildError) as oversized:
        guard_names(font, ["Angkor"], [big])
    assert oversized.value.code == "LICENSE_FILE_INVALID"


def test_detect_license_ids_and_name_matching() -> None:
    assert detect_license_ids(OFL_13) == {"OFL-1.1"}
    assert detect_license_ids("nothing relevant") == set()
    assert contains_reserved_name("Noto Sans Khmer", "noto")
    assert contains_reserved_name("N-o-t-o", "Noto")
    assert not contains_reserved_name("Angkor", "Khmer")
    assert not contains_reserved_name("Anything", "")
