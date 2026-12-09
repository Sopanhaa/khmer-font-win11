"""Authoritative Khmer Unicode character set definitions and loader."""

from __future__ import annotations

import json
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from khmerfonts.errors import ConfigError
from khmerfonts.model import CoverageSeverity

DATA_FILE_PATH = Path(__file__).resolve().parent.parent / "data" / "khmer-codepoints.json"

KHMER_BLOCK_START = 0x1780
KHMER_BLOCK_END = 0x17FF
KHMER_SYMBOLS_START = 0x19E0
KHMER_SYMBOLS_END = 0x19FF

_REQUIRED_KHMER_RANGES: tuple[tuple[int, int, str], ...] = (
    (0x1780, 0x17A2, "consonants"),
    (0x17B6, 0x17C5, "dependent_vowels"),
    (0x17C6, 0x17D3, "syllable_signs"),
    (0x17DD, 0x17DD, "syllable_signs"),
    (0x17E0, 0x17E9, "digits"),
)

_RECOMMENDED_KHMER_RANGES: tuple[tuple[int, int, str], ...] = (
    (0x17A5, 0x17B3, "independent_vowels"),
    (0x17D4, 0x17D7, "punctuation"),
    (0x17D9, 0x17DA, "punctuation"),
    (0x17DC, 0x17DC, "punctuation"),
    (0x17DB, 0x17DB, "currency"),
)

_OPTIONAL_KHMER_RANGES: tuple[tuple[int, int, str], ...] = (
    (0x17A3, 0x17A4, "deprecated_independent_vowels"),
    (0x17B4, 0x17B5, "discouraged_inherent_vowels"),
    (0x17D8, 0x17D8, "discouraged_punctuation"),
    (0x17F0, 0x17F9, "numeric_symbols"),
)

_AUXILIARY_SPECS: tuple[tuple[int, CoverageSeverity, str], ...] = (
    (0x200B, "recommended", "shaping_controls"),
    (0x200C, "required", "shaping_controls"),
    (0x200D, "recommended", "shaping_controls"),
    (0x25CC, "required", "shaping_controls"),
)


@dataclass(frozen=True)
class KhmerCodepoint:
    """Metadata and validation severity for a single Unicode code point."""

    codepoint: int
    hex: str
    name: str
    category: str
    block: str
    group: str
    severity: CoverageSeverity


@dataclass(frozen=True)
class KhmerCodepointSet:
    """Loaded Khmer code point definitions grouped by validation severity."""

    unicode_version: str
    entries: tuple[KhmerCodepoint, ...]

    @property
    def required(self) -> tuple[KhmerCodepoint, ...]:
        return tuple(e for e in self.entries if e.severity == "required")

    @property
    def recommended(self) -> tuple[KhmerCodepoint, ...]:
        return tuple(e for e in self.entries if e.severity == "recommended")

    @property
    def optional(self) -> tuple[KhmerCodepoint, ...]:
        return tuple(e for e in self.entries if e.severity == "optional")

    @property
    def khmer_block_codepoints(self) -> frozenset[int]:
        return frozenset(e.codepoint for e in self.entries if e.block == "Khmer")

    @property
    def khmer_symbols_codepoints(self) -> frozenset[int]:
        return frozenset(e.codepoint for e in self.entries if e.block == "Khmer Symbols")

    def codepoints_for_severity(self, severity: CoverageSeverity) -> tuple[int, ...]:
        return tuple(e.codepoint for e in self.entries if e.severity == severity)


def _classify_khmer_block_cp(cp: int) -> tuple[CoverageSeverity, str]:
    for start, end, group in _REQUIRED_KHMER_RANGES:
        if start <= cp <= end:
            return "required", group
    for start, end, group in _RECOMMENDED_KHMER_RANGES:
        if start <= cp <= end:
            return "recommended", group
    for start, end, group in _OPTIONAL_KHMER_RANGES:
        if start <= cp <= end:
            return "optional", group
    raise ValueError(f"Unclassified assigned code point in Khmer block: U+{cp:04X}")


def generate_khmer_codepoints_data() -> dict[str, Any]:
    """Generate Khmer code point metadata from Python's built-in Unicode database."""
    entries: list[KhmerCodepoint] = []

    for cp in range(KHMER_BLOCK_START, KHMER_BLOCK_END + 1):
        name = unicodedata.name(chr(cp), None)
        if name is None:
            continue
        severity, group = _classify_khmer_block_cp(cp)
        entries.append(
            KhmerCodepoint(
                codepoint=cp,
                hex=f"U+{cp:04X}",
                name=name,
                category=unicodedata.category(chr(cp)),
                block="Khmer",
                group=group,
                severity=severity,
            )
        )

    for cp in range(KHMER_SYMBOLS_START, KHMER_SYMBOLS_END + 1):
        name = unicodedata.name(chr(cp), None)
        if name is None:
            continue
        entries.append(
            KhmerCodepoint(
                codepoint=cp,
                hex=f"U+{cp:04X}",
                name=name,
                category=unicodedata.category(chr(cp)),
                block="Khmer Symbols",
                group="khmer_symbols",
                severity="optional",
            )
        )

    for cp, severity, group in _AUXILIARY_SPECS:
        name = unicodedata.name(chr(cp))
        entries.append(
            KhmerCodepoint(
                codepoint=cp,
                hex=f"U+{cp:04X}",
                name=name,
                category=unicodedata.category(chr(cp)),
                block="Auxiliary",
                group=group,
                severity=severity,
            )
        )

    entries.sort(key=lambda entry: entry.codepoint)

    return {
        "schemaVersion": 1,
        "unicodeVersion": unicodedata.unidata_version,
        "source": "Python standard library unicodedata (Unicode Character Database)",
        "counts": {
            "total": len(entries),
            "khmerBlock": sum(1 for e in entries if e.block == "Khmer"),
            "khmerSymbols": sum(1 for e in entries if e.block == "Khmer Symbols"),
            "auxiliary": sum(1 for e in entries if e.block == "Auxiliary"),
            "required": sum(1 for e in entries if e.severity == "required"),
            "recommended": sum(1 for e in entries if e.severity == "recommended"),
            "optional": sum(1 for e in entries if e.severity == "optional"),
        },
        "codepoints": [asdict(entry) for entry in entries],
    }


def write_khmer_codepoints_json(path: str | Path | None = None) -> Path:
    """Write generated Khmer code point data to JSON."""
    target = Path(path) if path is not None else DATA_FILE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = generate_khmer_codepoints_data()
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def load_khmer_codepoints(path: str | Path | None = None) -> KhmerCodepointSet:
    """Load Khmer code point sets from JSON data file."""
    target = Path(path) if path is not None else DATA_FILE_PATH
    if not target.is_file():
        raise ConfigError(
            f"Khmer codepoints data file not found: {target}",
            code="KHMER_DATA_NOT_FOUND",
        )
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(
            f"Failed to read Khmer codepoints data file '{target}': {exc}",
            code="KHMER_DATA_INVALID",
        ) from exc

    if not isinstance(raw, dict) or not isinstance(raw.get("codepoints"), list):
        raise ConfigError(
            f"Invalid structure in Khmer codepoints data file '{target}'",
            code="KHMER_DATA_INVALID",
        )

    entries: list[KhmerCodepoint] = []
    for item in raw["codepoints"]:
        severity = item.get("severity")
        if severity not in ("required", "recommended", "optional"):
            raise ConfigError(
                f"Invalid severity {severity!r} in '{target}'",
                code="KHMER_DATA_INVALID",
            )
        entries.append(
            KhmerCodepoint(
                codepoint=int(item["codepoint"]),
                hex=str(item["hex"]),
                name=str(item["name"]),
                category=str(item["category"]),
                block=str(item["block"]),
                group=str(item["group"]),
                severity=severity,
            )
        )

    return KhmerCodepointSet(
        unicode_version=str(raw.get("unicodeVersion", "")),
        entries=tuple(entries),
    )


def compare_with_unicodedata(codepoint_set: KhmerCodepointSet) -> list[str]:
    """Compare a loaded KhmerCodepointSet against Python's built-in unicodedata."""
    differences: list[str] = []
    expected = generate_khmer_codepoints_data()["codepoints"]
    expected_by_cp = {item["codepoint"]: item for item in expected}
    actual_by_cp = {entry.codepoint: entry for entry in codepoint_set.entries}

    for cp in sorted(set(expected_by_cp) - set(actual_by_cp)):
        differences.append(f"Missing codepoint U+{cp:04X} ({expected_by_cp[cp]['name']})")

    for cp in sorted(set(actual_by_cp) - set(expected_by_cp)):
        differences.append(f"Unexpected codepoint U+{cp:04X} ({actual_by_cp[cp].name})")

    for cp in sorted(set(expected_by_cp) & set(actual_by_cp)):
        exp = expected_by_cp[cp]
        act = actual_by_cp[cp]
        for field_name in ("hex", "name", "category", "block", "group", "severity"):
            if getattr(act, field_name) != exp[field_name]:
                differences.append(
                    f"Mismatch at U+{cp:04X} field '{field_name}': "
                    f"expected {exp[field_name]!r}, got {getattr(act, field_name)!r}"
                )

    return differences


if __name__ == "__main__":
    written = write_khmer_codepoints_json()
    print(f"Wrote {written}")
