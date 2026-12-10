"""Licence and Reserved Font Name (RFN) guard (ADR-002).

The guard reads the licence metadata embedded in the font (``name`` IDs 0, 13 and
14) and every licence file the caller supplies. It only approves a font when

* exactly one licence is identified and it is the SIL Open Font License 1.1,
* no source contradicts another (for example OFL text next to an Apache-2.0 name
  record), and
* no name the pipeline is about to write contains a Reserved Font Name.

Missing or unreadable metadata is never treated as permission: a font without any
recognisable licence is refused. For a font that is positively identified as OFL 1.1,
the absence of a "Reserved Font Name" statement means that no name is reserved,
because the OFL defines reserved names as those declared after the copyright notice.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont

from khmerfonts.errors import BuildError
from khmerfonts.logging_setup import get_logger

logger = get_logger(__name__)

APPROVED_LICENSE = "OFL-1.1"
MAX_LICENSE_FILE_BYTES = 1_048_576
FONT_LICENSE_NAME_IDS: tuple[int, ...] = (0, 13, 14)

_UNVERSIONED = {"OFL-unversioned": "OFL-", "Apache-unversioned": "Apache-"}
_QUOTES = "\"'\u2018\u2019\u201c\u201d"
_RFN_RE = re.compile(r"reserved\s+font\s+names?(?![\w(])", re.IGNORECASE)
_SENTENCE_END_RE = re.compile(r"\.(?:\s|$)|[\r\n]")
_QUOTED_RE = re.compile(rf"[{_QUOTES}]([^{_QUOTES}]+)[{_QUOTES}]")
_LIST_SPLIT_RE = re.compile(r"\s*(?:,|;|&|\band\b)\s*", re.IGNORECASE)


@dataclass(frozen=True)
class SourceFinding:
    """What one piece of licence text (a name record or a file) says."""

    source: str
    license_ids: tuple[str, ...]
    reserved_font_names: tuple[str, ...]
    unresolved_reserved_font_name: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "license_ids": list(self.license_ids),
            "reserved_font_names": list(self.reserved_font_names),
            "unresolved_reserved_font_name": self.unresolved_reserved_font_name,
        }


@dataclass(frozen=True)
class LicenseInspection:
    """Combined, non-raising result of reading every licence source."""

    findings: tuple[SourceFinding, ...]
    license_ids: tuple[str, ...]
    reserved_font_names: tuple[str, ...]
    unresolved_reserved_font_name: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "findings": [finding.to_dict() for finding in self.findings],
            "license_ids": list(self.license_ids),
            "reserved_font_names": list(self.reserved_font_names),
            "unresolved_reserved_font_name": self.unresolved_reserved_font_name,
        }


@dataclass(frozen=True)
class RfnGuardResult:
    """Outcome of an approved guard check."""

    license_id: str
    reserved_font_names: tuple[str, ...]
    checked_names: tuple[str, ...]
    sources: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "license_id": self.license_id,
            "reserved_font_names": list(self.reserved_font_names),
            "checked_names": list(self.checked_names),
            "sources": list(self.sources),
        }


def read_license_file(path: str | Path) -> str:
    """Read a licence text file; every problem is an error, never a silent skip."""
    license_path = Path(path)
    if not license_path.is_file():
        raise BuildError(
            f"Licence file not found: {license_path}",
            code="LICENSE_FILE_NOT_FOUND",
            detail=str(license_path),
        )
    try:
        size = license_path.stat().st_size
        if size > MAX_LICENSE_FILE_BYTES:
            raise BuildError(
                f"Licence file is larger than {MAX_LICENSE_FILE_BYTES} bytes: {license_path}",
                code="LICENSE_FILE_INVALID",
                detail=str(license_path),
            )
        return license_path.read_bytes().decode("utf-8", errors="replace")
    except OSError as exc:
        raise BuildError(
            f"Cannot read licence file '{license_path}': {exc}",
            code="LICENSE_FILE_INVALID",
            detail=str(license_path),
        ) from exc


def detect_license_ids(text: str) -> set[str]:
    """Identify the licences a text refers to (only licences the project knows)."""
    low = text.lower()
    found: set[str] = set()
    if (
        "open font license" in low
        or "openfontlicense.org" in low
        or "scripts.sil.org/ofl" in low
        or "sil ofl" in low
    ):
        if re.search(r"(?:version|ofl[-\s]?)\s*1\.1", low):
            found.add("OFL-1.1")
        elif re.search(r"(?:version|ofl[-\s]?)\s*1\.0", low):
            found.add("OFL-1.0")
        else:
            found.add("OFL-unversioned")
    if "apache license" in low or "apache.org/licenses" in low:
        found.add("Apache-2.0" if "2.0" in low else "Apache-unversioned")
    if "microsoft supplied font" in low:
        found.add("Proprietary-Microsoft")
    return found


def _normalize_ids(ids: Iterable[str]) -> set[str]:
    result = set(ids)
    for unversioned, prefix in _UNVERSIONED.items():
        if unversioned in result and any(
            item.startswith(prefix) and item != unversioned for item in result
        ):
            result.discard(unversioned)
    return result


def _parse_reserved_names(segment: str) -> tuple[list[str], bool]:
    """Return (names, unresolved) for the text that follows 'Reserved Font Name'."""
    segment = segment.strip().lstrip(":=-").strip()
    quoted = [item.strip() for item in _QUOTED_RE.findall(segment) if item.strip()]
    if quoted:
        names = quoted
    else:
        cleaned = segment.rstrip(");, ").strip()
        names = [part.strip(_QUOTES + " ") for part in _LIST_SPLIT_RE.split(cleaned)]
        names = [part for part in names if part]
    unresolved = not names or any("<" in name or ">" in name for name in names)
    return [name for name in names if "<" not in name and ">" not in name], unresolved


def find_reserved_font_names(text: str) -> tuple[list[str], bool]:
    """Find declared Reserved Font Names; ignore the OFL's own boilerplate wording.

    Returns ``(names, unresolved)``. ``unresolved`` is true when an RFN statement was
    found whose name could not be read (empty or an unfilled ``<placeholder>``).
    """
    names: list[str] = []
    unresolved = False
    for match in _RFN_RE.finditer(text):
        if match.end() < len(text) and text[match.end()] in _QUOTES:
            continue  # the definition: "Reserved Font Name" refers to any names ...
        before = text[max(0, match.start() - 12) : match.start()].lower().rstrip()
        if before.endswith(("without", " no", "(no")) or before == "no":
            continue
        tail = text[match.end() :]
        end = _SENTENCE_END_RE.search(tail)
        segment = tail[: end.start()] if end else tail
        found, bad = _parse_reserved_names(segment)
        names.extend(found)
        unresolved = unresolved or bad
    return names, unresolved


def analyze_text(source: str, text: str) -> SourceFinding:
    names, unresolved = find_reserved_font_names(text)
    return SourceFinding(
        source=source,
        license_ids=tuple(sorted(detect_license_ids(text))),
        reserved_font_names=tuple(dict.fromkeys(names)),
        unresolved_reserved_font_name=unresolved,
    )


def font_license_texts(font: TTFont) -> list[tuple[str, str]]:
    """Text of every copyright (0), licence description (13) and licence URL (14) record."""
    seen: set[tuple[int, str]] = set()
    texts: list[tuple[str, str]] = []
    for record in font["name"].names:
        if record.nameID not in FONT_LICENSE_NAME_IDS:
            continue
        value = record.toUnicode().strip()
        if not value or (record.nameID, value) in seen:
            continue
        seen.add((record.nameID, value))
        texts.append((f"font:nameID{record.nameID}", value))
    return texts


def inspect_licensing(
    font: TTFont,
    license_files: Sequence[str | Path] = (),
) -> LicenseInspection:
    """Collect licence evidence from the font and the supplied files."""
    findings: list[SourceFinding] = []
    groups: dict[str, set[str]] = {}

    for source, text in font_license_texts(font):
        finding = analyze_text(source, text)
        findings.append(finding)
        groups.setdefault("font", set()).update(finding.license_ids)

    for path in license_files:
        label = f"file:{Path(path).name}"
        finding = analyze_text(label, read_license_file(path))
        findings.append(finding)
        groups.setdefault(label, set()).update(finding.license_ids)

    license_ids: set[str] = set()
    for ids in groups.values():
        license_ids |= _normalize_ids(ids)
    license_ids = _normalize_ids(license_ids)

    reserved = tuple(dict.fromkeys(name for f in findings for name in f.reserved_font_names))
    return LicenseInspection(
        findings=tuple(findings),
        license_ids=tuple(sorted(license_ids)),
        reserved_font_names=reserved,
        unresolved_reserved_font_name=any(f.unresolved_reserved_font_name for f in findings),
    )


def normalize_name(value: str) -> str:
    """Case-fold and keep letters, marks and numbers only (punctuation, spaces dropped)."""
    folded = unicodedata.normalize("NFKC", value).casefold()
    return "".join(ch for ch in folded if unicodedata.category(ch)[0] in "LMN")


def contains_reserved_name(candidate: str, reserved: str) -> bool:
    """True when ``reserved`` appears inside ``candidate`` (conservative containment)."""
    needle = normalize_name(reserved)
    return bool(needle) and needle in normalize_name(candidate)


def evaluate_inspection(
    inspection: LicenseInspection,
    candidate_names: Sequence[str],
) -> RfnGuardResult:
    """Apply the guard rules to an inspection; raise ``BuildError`` when blocked."""
    ids = inspection.license_ids
    sources = tuple(finding.source for finding in inspection.findings)

    if not ids:
        raise BuildError(
            "No recognisable licence was found in the font's name table or in the supplied "
            "licence files; missing licence metadata is not treated as permission",
            code="LICENSE_UNKNOWN",
            detail=", ".join(sources) or "no licence sources",
        )
    if len(ids) > 1:
        raise BuildError(
            f"Licence sources contradict each other: {', '.join(ids)}",
            code="LICENSE_CONFLICT",
            detail=", ".join(sources),
        )
    license_id = ids[0]
    if license_id == "OFL-unversioned":
        raise BuildError(
            "The font refers to the SIL Open Font License without a version; "
            f"only {APPROVED_LICENSE} is approved",
            code="LICENSE_VERSION_UNVERIFIED",
            detail=license_id,
        )
    if license_id != APPROVED_LICENSE:
        raise BuildError(
            f"Licence {license_id} is not approved for modification and renaming; "
            f"only {APPROVED_LICENSE} is approved",
            code="LICENSE_NOT_APPROVED",
            detail=license_id,
        )
    if inspection.unresolved_reserved_font_name:
        raise BuildError(
            "A Reserved Font Name statement was found but the reserved name could not be "
            "read (empty or an unfilled placeholder); renaming is blocked",
            code="RFN_UNRESOLVED",
            detail=", ".join(sources),
        )

    for candidate in candidate_names:
        for reserved in inspection.reserved_font_names:
            if contains_reserved_name(candidate, reserved):
                raise BuildError(
                    f"The name '{candidate}' contains the Reserved Font Name '{reserved}'; "
                    "a Modified Version must not use it (OFL 1.1, clause 3)",
                    code="RFN_VIOLATION",
                    detail=f"{reserved} in {candidate}",
                )

    return RfnGuardResult(
        license_id=license_id,
        reserved_font_names=inspection.reserved_font_names,
        checked_names=tuple(candidate_names),
        sources=sources,
    )


def guard_names(
    font: TTFont,
    candidate_names: Sequence[str],
    license_files: Sequence[str | Path] = (),
) -> RfnGuardResult:
    """Inspect licensing evidence and check that none of the names is prohibited."""
    inspection = inspect_licensing(font, license_files)
    result = evaluate_inspection(inspection, candidate_names)
    logger.debug(
        "RFN guard approved %s (reserved: %s)", result.license_id, result.reserved_font_names
    )
    return result
