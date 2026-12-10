"""Read-only Windows font inventory (architecture.md, section 9.1)."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

from fontTools.ttLib import TTFont

from khmerfonts.logging_setup import get_logger
from khmerfonts.model import InstalledFontRecord, InventoryReport
from khmerfonts.psbridge import CommandRunner, invoke_powershell

logger = get_logger(__name__)

_REG_SUFFIX_RE = re.compile(r"\s*\((?:TrueType|OpenType|All Res)\)\s*$", re.IGNORECASE)
_KNOWN_KHMER_FAMILIES: frozenset[str] = frozenset(
    {
        "leelawadee ui",
        "leelawadee ui semilight",
        "khmer ui",
        "daunpenh",
        "moolboran",
    }
)


def strip_registry_suffix(registry_name: str) -> str:
    """Remove Windows registry font type suffixes such as '(TrueType)'."""
    return _REG_SUFFIX_RE.sub("", registry_name).strip()


def _normalize_family_key(name: str) -> str:
    return " ".join(name.strip().casefold().split())


def read_font_family_names(path: str | Path) -> tuple[str | None, str | None]:
    """Safely read (family, subfamily) from a font file without modifying it."""
    font_path = Path(path)
    if not font_path.is_file():
        return None, None
    suffix = font_path.suffix.lower()
    if suffix not in (".ttf", ".otf", ".ttc", ".otc"):
        return None, None

    font_number = 0 if suffix in (".ttc", ".otc") else -1
    try:
        with TTFont(font_path, lazy=True, fontNumber=font_number) as font:
            if "name" not in font:
                return None, None
            name_table = font["name"]
            family = name_table.getDebugName(16) or name_table.getDebugName(1)
            subfamily = name_table.getDebugName(17) or name_table.getDebugName(2)
            return family, subfamily
    except Exception as exc:
        logger.debug("Could not read metadata from '%s': %s", font_path, exc)
        return None, None


def _is_khmer_record(record: InstalledFontRecord) -> bool:
    candidates = [
        record.family_name,
        record.registry_name,
        Path(record.file_path).name,
        record.extracted_family or "",
    ]
    for item in candidates:
        low = item.casefold()
        if "khmer" in low:
            return True
    return _normalize_family_key(record.family_name) in _KNOWN_KHMER_FAMILIES or (
        record.extracted_family is not None
        and _normalize_family_key(record.extracted_family) in _KNOWN_KHMER_FAMILIES
    )


def _find_duplicate_families(
    records: tuple[InstalledFontRecord, ...],
) -> dict[str, tuple[str, ...]]:
    """Detect cross-scope family shadowing (HKLM + HKCU) or duplicate style slots."""
    by_family: dict[str, list[InstalledFontRecord]] = defaultdict(list)
    for rec in records:
        key = _normalize_family_key(rec.extracted_family or rec.family_name)
        if key:
            by_family[key].append(rec)

    duplicates: dict[str, tuple[str, ...]] = {}
    for key, group in sorted(by_family.items()):
        scopes = {r.scope for r in group}
        style_slots = [
            _normalize_family_key(r.extracted_subfamily or r.registry_name)
            for r in group
        ]
        if len(scopes) > 1 or len(style_slots) != len(set(style_slots)):
            duplicates[key] = tuple(f"{r.scope}:{r.registry_name}" for r in group)
    return duplicates


def _file_names_from_items(items: Any) -> tuple[str, ...]:
    names: list[str] = []
    for item in items or ():
        if isinstance(item, dict) and item.get("name"):
            names.append(str(item["name"]))
        elif isinstance(item, str):
            names.append(item)
    return tuple(sorted(names, key=str.casefold))


def parse_inventory_data(
    raw: dict[str, Any],
    *,
    read_metadata: bool = True,
) -> InventoryReport:
    """Convert raw PowerShell Get-Inventory JSON data into an InventoryReport."""
    records: list[InstalledFontRecord] = []
    for item in raw.get("registrations") or ():
        if not isinstance(item, dict):
            continue
        scope_raw = str(item.get("scope", "machine"))
        scope: Literal["machine", "user"] = (
            "user" if scope_raw == "user" else "machine"
        )
        reg_name = str(item.get("registryName", ""))
        file_path = str(item.get("filePath", ""))
        file_exists = bool(item.get("fileExists", False))
        family_name = strip_registry_suffix(reg_name)

        ext_family: str | None = None
        ext_subfamily: str | None = None
        if read_metadata and file_exists and file_path:
            ext_family, ext_subfamily = read_font_family_names(file_path)

        records.append(
            InstalledFontRecord(
                scope=scope,
                registry_name=reg_name,
                family_name=family_name,
                file_path=file_path,
                file_exists=file_exists,
                extracted_family=ext_family,
                extracted_subfamily=ext_subfamily,
            )
        )

    reg_tuple = tuple(
        sorted(records, key=lambda r: (r.scope, r.family_name.casefold(), r.registry_name.casefold()))
    )
    khmer_tuple = tuple(rec for rec in reg_tuple if _is_khmer_record(rec))
    duplicates = _find_duplicate_families(reg_tuple)

    return InventoryReport(
        system_font_dir=str(raw.get("systemFontDir", "")),
        user_font_dir=str(raw.get("userFontDir", "")),
        system_font_files=_file_names_from_items(raw.get("systemFiles")),
        user_font_files=_file_names_from_items(raw.get("userFiles")),
        registrations=reg_tuple,
        khmer_fonts=khmer_tuple,
        duplicate_families=duplicates,
    )


def get_inventory(
    *,
    read_metadata: bool = True,
    system_font_dir: str | None = None,
    user_font_dir: str | None = None,
    hklm_fonts_key: str | None = None,
    hkcu_fonts_key: str | None = None,
    runner: CommandRunner | None = None,
) -> InventoryReport:
    """Query installed system and per-user fonts via the PowerShell bridge."""
    params: dict[str, Any] = {}
    if system_font_dir is not None:
        params["systemFontDir"] = system_font_dir
    if user_font_dir is not None:
        params["userFontDir"] = user_font_dir
    if hklm_fonts_key is not None:
        params["hklmFontsKey"] = hklm_fonts_key
    if hkcu_fonts_key is not None:
        params["hkcuFontsKey"] = hkcu_fonts_key

    data = invoke_powershell("Get-Inventory", params, runner=runner)
    return parse_inventory_data(data, read_metadata=read_metadata)


def find_family_collisions(
    inventory: InventoryReport,
    family_name: str,
) -> list[InstalledFontRecord]:
    """Return installed font records whose family matches ``family_name`` case-insensitively."""
    needle = _normalize_family_key(family_name)
    if not needle:
        return []
    matches: list[InstalledFontRecord] = []
    for rec in inventory.registrations:
        if _normalize_family_key(rec.family_name) == needle or (
            rec.extracted_family is not None
            and _normalize_family_key(rec.extracted_family) == needle
        ):
            matches.append(rec)
    return matches


def all_registered_family_names(inventory: InventoryReport) -> frozenset[str]:
    """Return all normalized-preserving family names observed in HKLM and HKCU."""
    names: set[str] = set()
    for rec in inventory.registrations:
        if rec.family_name:
            names.add(rec.family_name)
        if rec.extracted_family:
            names.add(rec.extracted_family)
    return frozenset(names)
