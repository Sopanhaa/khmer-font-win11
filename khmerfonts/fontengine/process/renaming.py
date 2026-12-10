"""Operation 3: new family and style names (architecture.md, section 7.5; ADR-002).

Only name data is touched. The module follows the OpenType ``name`` table rules for
Windows:

* IDs 1 and 2 form a style-linked family of at most Regular, Italic, Bold and
  Bold Italic. Every other style (Light, SemiBold, ...) becomes its own ID 1
  ("<Family> <Style>") with ID 2 "Regular" or "Italic".
* IDs 16 and 17 always carry the typographic family and style.
* ID 6 is a PostScript name: at most 63 printable ASCII characters (33..126) without
  ``[](){}<>/%``.
* ID 1 is limited to 31 characters because GDI's ``LOGFONT.lfFaceName`` holds 32
  (``LF_FACESIZE``) including the terminating null.

IDs 0 (copyright), 13 (licence) and 14 (licence URL) are never modified. Records of the
replaced IDs are removed for every platform and language so that no localized name of
the source font survives; the new records are written for Windows/English only.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any

from fontTools.ttLib import TTFont

from khmerfonts import __version__
from khmerfonts.errors import BuildError
from khmerfonts.fontengine.process.common import layout_signature
from khmerfonts.fontengine.process.rfn_guard import normalize_name
from khmerfonts.logging_setup import get_logger

logger = get_logger(__name__)

WINDOWS_PLATFORM, WINDOWS_UNICODE_ENCODING, ENGLISH_US = 3, 1, 0x409
REPLACED_NAME_IDS: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 16, 17, 21, 22, 25)
PRESERVED_NAME_IDS: tuple[int, ...] = (0, 13, 14)
MAX_FAMILY_ID1_LENGTH = 31
MAX_POSTSCRIPT_LENGTH = 63
POSTSCRIPT_FORBIDDEN = frozenset("[](){}<>/%")

# Family names that are documented in docs/research.md and docs/windows-font-architecture.md.
# The list of fonts that are really installed is only known at run time; Task 3.9 feeds it in
# through ``reserved_family_names``.
WINDOWS_FAMILY_NAMES: frozenset[str] = frozenset(
    {
        "Leelawadee UI",
        "Leelawadee UI Semilight",
        "Leelawadee",
        "Khmer UI",
        "DaunPenh",
        "MoolBoran",
        "Segoe UI",
        "Segoe UI Variable",
        "Segoe Fluent Icons",
        "Segoe MDL2 Assets",
    }
)

_STYLE_RE = re.compile(r"^[A-Za-z0-9]+(?: [A-Za-z0-9]+)*$")
_ITALIC_WORDS = {"italic": "Italic", "oblique": "Oblique"}

FS_SELECTION_ITALIC = 1 << 0
FS_SELECTION_BOLD = 1 << 5
FS_SELECTION_REGULAR = 1 << 6
MAC_STYLE_BOLD = 1 << 0
MAC_STYLE_ITALIC = 1 << 1


@dataclass(frozen=True)
class NamePlan:
    """Every name string that renaming writes (computed before anything is changed)."""

    family: str  # ID 1
    subfamily: str  # ID 2
    unique_id: str  # ID 3
    full_name: str  # ID 4
    version_string: str  # ID 5
    postscript_name: str  # ID 6
    typographic_family: str  # ID 16
    typographic_subfamily: str  # ID 17
    bold: bool
    italic: bool

    def candidate_names(self) -> tuple[str, ...]:
        """Names shown to users or used for lookup; the RFN guard checks all of them."""
        return tuple(
            dict.fromkeys(
                (self.typographic_family, self.family, self.full_name, self.postscript_name)
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "nameID1_family": self.family,
            "nameID2_subfamily": self.subfamily,
            "nameID3_unique_id": self.unique_id,
            "nameID4_full_name": self.full_name,
            "nameID5_version": self.version_string,
            "nameID6_postscript": self.postscript_name,
            "nameID16_typographic_family": self.typographic_family,
            "nameID17_typographic_subfamily": self.typographic_subfamily,
            "bold": self.bold,
            "italic": self.italic,
        }


def _bad_name(message: str, code: str, detail: str | None = None) -> BuildError:
    return BuildError(message, code=code, detail=detail)


def clean_family_name(family_name: str) -> str:
    family = " ".join(family_name.split())
    if not family:
        raise _bad_name("The family name must not be empty", "NAME_FAMILY_EMPTY")
    if any(unicodedata.category(ch).startswith("C") for ch in family):
        raise _bad_name(
            "The family name must not contain control or format characters",
            "NAME_FAMILY_INVALID",
            repr(family_name),
        )
    return family


def parse_style(style_name: str) -> tuple[str, str | None]:
    """Split a style such as 'Light Italic' into ('Light', 'Italic')."""
    style = " ".join(style_name.split())
    if not style or not _STYLE_RE.match(style):
        raise _bad_name(
            f"Invalid style name {style_name!r}: use letters and digits separated by spaces",
            "NAME_STYLE_INVALID",
            style_name,
        )
    tokens = style.split()
    italic_word = next(
        (_ITALIC_WORDS[t.lower()] for t in tokens if t.lower() in _ITALIC_WORDS), None
    )
    rest = [t for t in tokens if t.lower() not in _ITALIC_WORDS]
    label = " ".join(rest) or "Regular"
    if label.lower() in ("regular", "bold"):
        label = label.title()
    return label, italic_word


def postscript_safe(text: str) -> str:
    """Keep only characters that are legal in a PostScript name (and no hyphen)."""
    return "".join(
        ch for ch in text if 33 <= ord(ch) <= 126 and ch not in POSTSCRIPT_FORBIDDEN and ch != "-"
    )


def _source_version_string(font: TTFont) -> str:
    name = font["name"]
    record = name.getName(5, WINDOWS_PLATFORM, WINDOWS_UNICODE_ENCODING, ENGLISH_US)
    text = record.toUnicode().strip() if record is not None else ""
    if not text:
        text = (name.getDebugName(5) or "").strip()
    if not text:
        text = f"Version {font['head'].fontRevision:.3f}"
    return text


def plan_names(
    font: TTFont,
    family_name: str,
    style_name: str = "Regular",
    *,
    postscript_family: str | None = None,
    tool_version: str = __version__,
) -> NamePlan:
    """Compute the names of one font of the new family (no font data is changed)."""
    family = clean_family_name(family_name)
    label, italic_word = parse_style(style_name)
    ribbi = label in ("Regular", "Bold")
    bold = label == "Bold"
    italic = italic_word is not None

    if ribbi:
        subfamily = " ".join((["Bold"] if bold else []) + (["Italic"] if italic else [])) or "Regular"
    else:
        subfamily = "Italic" if italic else "Regular"
    name1 = family if ribbi else f"{family} {label}"

    typographic_parts = ([label] if label != "Regular" else []) + (
        [italic_word] if italic_word else []
    )
    typographic_subfamily = " ".join(typographic_parts) or "Regular"
    full_name = family if typographic_subfamily == "Regular" else f"{family} {typographic_subfamily}"

    if len(name1) > MAX_FAMILY_ID1_LENGTH:
        raise _bad_name(
            f"Name ID 1 '{name1}' is {len(name1)} characters; Windows GDI allows at most "
            f"{MAX_FAMILY_ID1_LENGTH}. Use a shorter family name",
            "NAME_TOO_LONG",
            name1,
        )

    ps_family_source = postscript_family if postscript_family is not None else family
    ps_family = postscript_safe(ps_family_source)
    if postscript_family is not None and ps_family != postscript_family:
        raise _bad_name(
            f"postscript_family {postscript_family!r} contains characters that are not allowed "
            "in a PostScript name (printable ASCII 33..126 without []{}()<>/% or '-')",
            "NAME_POSTSCRIPT_INVALID",
            postscript_family,
        )
    if not ps_family:
        raise _bad_name(
            f"No PostScript-safe characters can be derived from family name {family!r}; "
            "supply postscript_family",
            "NAME_POSTSCRIPT_INVALID",
            family,
        )
    postscript_name = f"{ps_family}-{postscript_safe(typographic_subfamily)}"
    if len(postscript_name) > MAX_POSTSCRIPT_LENGTH:
        raise _bad_name(
            f"PostScript name '{postscript_name}' is {len(postscript_name)} characters; "
            f"the limit is {MAX_POSTSCRIPT_LENGTH}",
            "NAME_TOO_LONG",
            postscript_name,
        )

    os2 = font["OS/2"] if "OS/2" in font else None
    vendor = postscript_safe(os2.achVendID.strip()) if os2 is not None else ""
    unique_id = f"{font['head'].fontRevision:.3f};{vendor or 'NONE'};{postscript_name}"

    base_version = _source_version_string(font)
    marker = f"khmerfonts {tool_version}"
    version_string = base_version if marker in base_version else f"{base_version};{marker}"

    return NamePlan(
        family=name1,
        subfamily=subfamily,
        unique_id=unique_id,
        full_name=full_name,
        version_string=version_string,
        postscript_name=postscript_name,
        typographic_family=family,
        typographic_subfamily=typographic_subfamily,
        bold=bold,
        italic=italic,
    )


def _source_names(font: TTFont, name_ids: Collection[int]) -> list[str]:
    return [r.toUnicode() for r in font["name"].names if r.nameID in name_ids]


def check_collisions(
    plan: NamePlan,
    source_font: TTFont,
    reserved_family_names: Collection[str] = (),
) -> None:
    """Refuse names that equal a Windows family, an extra reserved family or the source."""
    forbidden: dict[str, tuple[str, str]] = {}
    for text in WINDOWS_FAMILY_NAMES:
        forbidden[normalize_name(text)] = ("a Windows font family", text)
    for text in reserved_family_names:
        forbidden[normalize_name(text)] = ("an installed or reserved font family", text)
    for text in _source_names(source_font, (1, 16)):
        forbidden[normalize_name(text)] = ("the family name of the source font", text)

    for candidate in (plan.typographic_family, plan.family):
        hit = forbidden.get(normalize_name(candidate))
        if hit is not None:
            raise _bad_name(
                f"The family name '{candidate}' is the same as {hit[0]} ('{hit[1]}'); "
                "choose a unique family name",
                "NAME_COLLISION",
                candidate,
            )

    source_ps = {normalize_name(t) for t in _source_names(source_font, (6,))}
    if normalize_name(plan.postscript_name) in source_ps:
        raise _bad_name(
            f"The PostScript name '{plan.postscript_name}' equals the source font's name",
            "NAME_COLLISION",
            plan.postscript_name,
        )


def ensure_distinct_styles(plans: Sequence[NamePlan]) -> None:
    """The members of one family must not share a style slot, full name or PostScript name."""
    seen_slots: dict[tuple[str, str], NamePlan] = {}
    seen_full: set[str] = set()
    seen_ps: set[str] = set()
    for plan in plans:
        slot = (normalize_name(plan.family), normalize_name(plan.subfamily))
        if slot in seen_slots:
            raise _bad_name(
                f"Two fonts would both be '{plan.family}' / '{plan.subfamily}' (name IDs 1 and 2); "
                "Windows can show only one of them",
                "NAME_STYLE_DUPLICATE",
                f"{plan.family}/{plan.subfamily}",
            )
        seen_slots[slot] = plan
        full = normalize_name(plan.full_name)
        ps = normalize_name(plan.postscript_name)
        if full in seen_full or ps in seen_ps:
            raise _bad_name(
                f"Duplicate full name or PostScript name in one family: '{plan.full_name}'",
                "NAME_STYLE_DUPLICATE",
                plan.postscript_name,
            )
        seen_full.add(full)
        seen_ps.add(ps)


def _set_style_bits(font: TTFont, plan: NamePlan) -> list[str]:
    warnings: list[str] = []
    os2, head = font["OS/2"], font["head"]
    selection = os2.fsSelection & ~(FS_SELECTION_ITALIC | FS_SELECTION_BOLD | FS_SELECTION_REGULAR)
    if plan.italic:
        selection |= FS_SELECTION_ITALIC
    if plan.bold:
        selection |= FS_SELECTION_BOLD
    if not plan.italic and not plan.bold:
        selection |= FS_SELECTION_REGULAR
    os2.fsSelection = selection
    mac = head.macStyle & ~(MAC_STYLE_BOLD | MAC_STYLE_ITALIC)
    head.macStyle = mac | (MAC_STYLE_BOLD if plan.bold else 0) | (MAC_STYLE_ITALIC if plan.italic else 0)

    expected_weight = 700 if plan.bold else 400 if plan.subfamily in ("Regular", "Italic") else None
    ribbi = plan.family == plan.typographic_family
    if ribbi and expected_weight is not None and os2.usWeightClass != expected_weight:
        warnings.append(
            f"warning: usWeightClass is {os2.usWeightClass} but style "
            f"'{plan.typographic_subfamily}' is normally {expected_weight}"
        )
    return warnings


def apply_name_plan(font: TTFont, plan: NamePlan) -> list[str]:
    """Write the plan into ``font`` (in place) and return a list of changes."""
    before_layout = layout_signature(font)
    preserved = {n: _source_names(font, (n,)) for n in PRESERVED_NAME_IDS}

    name = font["name"]
    removed = sum(1 for record in name.names if record.nameID in REPLACED_NAME_IDS)
    for name_id in REPLACED_NAME_IDS:
        name.removeNames(nameID=name_id)
    records = (
        (1, plan.family),
        (2, plan.subfamily),
        (3, plan.unique_id),
        (4, plan.full_name),
        (5, plan.version_string),
        (6, plan.postscript_name),
        (16, plan.typographic_family),
        (17, plan.typographic_subfamily),
    )
    for name_id, text in records:
        name.setName(text, name_id, WINDOWS_PLATFORM, WINDOWS_UNICODE_ENCODING, ENGLISH_US)

    changes = [
        f"replaced {removed} existing name record(s) for IDs "
        f"{', '.join(str(i) for i in REPLACED_NAME_IDS)}",
        f"family '{plan.family}' / '{plan.subfamily}', typographic "
        f"'{plan.typographic_family}' / '{plan.typographic_subfamily}'",
        f"full name '{plan.full_name}', PostScript name '{plan.postscript_name}'",
    ]
    changes.extend(_set_style_bits(font, plan))

    if "CFF " in font:
        cff = font["CFF "].cff
        cff.fontNames[0] = plan.postscript_name
        top_dict = cff.topDictIndex[0]
        top_dict.FullName = plan.full_name
        top_dict.FamilyName = plan.typographic_family
        changes.append("updated CFF font name, FullName and FamilyName")

    if layout_signature(font) != before_layout:
        raise BuildError(
            "Renaming changed shaping data; only name data may change",
            code="RENAMING_LAYOUT_CHANGED",
        )
    for name_id, expected in preserved.items():
        if _source_names(font, (name_id,)) != expected:
            raise BuildError(
                f"Renaming changed name ID {name_id}; copyright and licence records must be kept",
                code="RENAMING_METADATA_CHANGED",
                detail=str(name_id),
            )
    logger.debug("Renamed font to %s", plan.postscript_name)
    return changes
