"""Step 2: Extract font metadata and validate required SFNT tables."""

from __future__ import annotations

from pathlib import Path

from fontTools.ttLib import TTFont

from khmerfonts.logging_setup import get_logger
from khmerfonts.model import AxisInfo, FontInfo, ValidationReport

logger = get_logger(__name__)

REQUIRED_COMMON_TABLES: tuple[str, ...] = (
    "head",
    "hhea",
    "hmtx",
    "maxp",
    "cmap",
    "name",
    "OS/2",
    "post",
)

NAME_ID_LABELS: dict[int, str] = {
    0: "copyright",
    1: "family",
    2: "subfamily",
    3: "unique_id",
    4: "full_name",
    5: "version",
    6: "postscript_name",
    13: "license",
    14: "license_url",
    16: "typographic_family",
    17: "typographic_subfamily",
}


def inspect_font(
    font: TTFont,
    *,
    path: str | Path = "",
    font_index: int | None = None,
) -> tuple[FontInfo, ValidationReport]:
    """Extract FontInfo metadata and collect structural table issues."""
    report = ValidationReport()
    tables = sorted(tag for tag in font.keys() if tag != "GlyphOrder")
    table_set = set(tables)

    _check_required_tables(table_set, report)
    outline_format = _detect_outline_format(table_set)

    units_per_em = _extract_units_per_em(font, table_set, report)
    glyph_count = _extract_glyph_count(font, table_set, report)
    axes = _extract_axes(font, table_set)
    names = _extract_names(font, table_set, report)
    weight_class, width_class, selection_flags, embedding_permissions = _extract_os2(
        font, table_set
    )
    _check_unicode_cmap(font, table_set, report)

    info = FontInfo(
        path=str(path),
        font_index=font_index,
        tables=tables,
        outline_format=outline_format,
        units_per_em=units_per_em,
        glyph_count=glyph_count,
        axes=axes,
        names=names,
        weight_class=weight_class,
        width_class=width_class,
        selection_flags=selection_flags,
        embedding_permissions=embedding_permissions,
    )
    logger.debug(
        "Inspected font %s: format=%s glyphs=%s upem=%s issues=%d",
        path,
        outline_format,
        glyph_count,
        units_per_em,
        len(report.issues),
    )
    return info, report


def _check_required_tables(table_set: set[str], report: ValidationReport) -> None:
    for tag in REQUIRED_COMMON_TABLES:
        if tag not in table_set:
            report.add(
                "error",
                "STRUCT_MISSING_TABLE",
                f"Required font table '{tag}' is missing",
                detail=tag,
            )

    has_glyf = "glyf" in table_set
    has_loca = "loca" in table_set
    has_cff = "CFF " in table_set or "CFF2" in table_set

    if has_glyf and not has_loca:
        report.add(
            "error",
            "STRUCT_MISSING_LOCA",
            "TrueType 'glyf' table is present without required 'loca' table",
            detail="loca",
        )
    if has_loca and not has_glyf:
        report.add(
            "error",
            "STRUCT_MISSING_GLYF",
            "TrueType 'loca' table is present without required 'glyf' table",
            detail="glyf",
        )
    if not ((has_glyf and has_loca) or has_cff):
        report.add(
            "error",
            "STRUCT_MISSING_OUTLINES",
            "Font has neither TrueType ('glyf'+'loca') nor CFF ('CFF ') outline tables",
        )


def _detect_outline_format(table_set: set[str]) -> str:
    if "CFF " in table_set:
        return "CFF"
    if "CFF2" in table_set:
        return "CFF2"
    if "glyf" in table_set:
        return "glyf"
    return "unknown"


def _extract_units_per_em(
    font: TTFont,
    table_set: set[str],
    report: ValidationReport,
) -> int | None:
    if "head" not in table_set:
        return None
    upem = getattr(font["head"], "unitsPerEm", None)
    if not isinstance(upem, int) or upem <= 0:
        report.add(
            "error",
            "STRUCT_INVALID_UPEM",
            f"Invalid head.unitsPerEm value: {upem!r}",
            detail="head.unitsPerEm",
        )
        return None
    return upem


def _extract_glyph_count(
    font: TTFont,
    table_set: set[str],
    report: ValidationReport,
) -> int | None:
    if "maxp" not in table_set:
        return None
    num_glyphs = getattr(font["maxp"], "numGlyphs", None)
    if not isinstance(num_glyphs, int) or num_glyphs <= 0:
        report.add(
            "error",
            "STRUCT_INVALID_GLYPH_COUNT",
            f"Invalid maxp.numGlyphs value: {num_glyphs!r}",
            detail="maxp.numGlyphs",
        )
        return None
    try:
        glyph_order = font.getGlyphOrder()
    except Exception:
        glyph_order = []
    if glyph_order and len(glyph_order) != num_glyphs:
        report.add(
            "error",
            "STRUCT_GLYPH_COUNT_MISMATCH",
            f"maxp.numGlyphs ({num_glyphs}) does not match glyph order length ({len(glyph_order)})",
        )
    return num_glyphs


def _extract_axes(font: TTFont, table_set: set[str]) -> list[AxisInfo]:
    if "fvar" not in table_set:
        return []
    fvar = font["fvar"]
    name_table = font["name"] if "name" in table_set else None
    axes: list[AxisInfo] = []
    for axis in getattr(fvar, "axes", []):
        axis_name = axis.axisTag
        if name_table is not None:
            resolved = name_table.getDebugName(axis.axisNameID)
            if resolved:
                axis_name = resolved
        axes.append(
            AxisInfo(
                tag=axis.axisTag,
                name=axis_name,
                min_value=float(axis.minValue),
                default_value=float(axis.defaultValue),
                max_value=float(axis.maxValue),
            )
        )
    return axes


def _extract_names(
    font: TTFont,
    table_set: set[str],
    report: ValidationReport,
) -> dict[str, str]:
    if "name" not in table_set:
        return {}
    name_table = font["name"]
    names: dict[str, str] = {}
    for name_id, key in NAME_ID_LABELS.items():
        value = name_table.getDebugName(name_id)
        if value is not None:
            names[key] = value
    if not names.get("family"):
        report.add(
            "warning",
            "STRUCT_MISSING_FAMILY_NAME",
            "Font 'name' table has no readable family name (nameID 1)",
            detail="nameID 1",
        )
    return names


def _extract_os2(
    font: TTFont,
    table_set: set[str],
) -> tuple[int | None, int | None, int | None, int | None]:
    if "OS/2" not in table_set:
        return None, None, None, None
    os2 = font["OS/2"]
    return (
        getattr(os2, "usWeightClass", None),
        getattr(os2, "usWidthClass", None),
        getattr(os2, "fsSelection", None),
        getattr(os2, "fsType", None),
    )


def _check_unicode_cmap(
    font: TTFont,
    table_set: set[str],
    report: ValidationReport,
) -> None:
    if "cmap" not in table_set:
        return
    best_cmap = font.getBestCmap()
    if not best_cmap:
        report.add(
            "error",
            "STRUCT_NO_UNICODE_CMAP",
            "Font 'cmap' table contains no usable Unicode subtable",
            detail="cmap",
        )
