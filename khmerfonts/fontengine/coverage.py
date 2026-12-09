"""Step 3: Inspect Unicode cmap coverage for Khmer character sets."""

from __future__ import annotations

from fontTools.ttLib import TTFont

from khmerfonts.logging_setup import get_logger
from khmerfonts.model import (
    CoverageGroupReport,
    CoverageReport,
    CoverageSeverity,
    ValidationReport,
)
from khmerfonts.unicodedata_khmer import (
    KhmerCodepoint,
    KhmerCodepointSet,
    load_khmer_codepoints,
)

logger = get_logger(__name__)


def inspect_coverage(
    font: TTFont,
    codepoint_set: KhmerCodepointSet | None = None,
) -> tuple[CoverageReport, ValidationReport]:
    """Check the font's Unicode cmap against Khmer required/recommended/optional sets."""
    cp_set = codepoint_set if codepoint_set is not None else load_khmer_codepoints()
    cmap = font.getBestCmap() or {}
    notdef_glyph_name = _resolve_notdef_name(font)

    required_group = _evaluate_group("required", cp_set.required, cmap, notdef_glyph_name)
    recommended_group = _evaluate_group(
        "recommended", cp_set.recommended, cmap, notdef_glyph_name
    )
    optional_group = _evaluate_group("optional", cp_set.optional, cmap, notdef_glyph_name)

    khmer_block_present = sum(
        1
        for cp in cp_set.khmer_block_codepoints
        if _is_mapped_to_glyph(cmap, cp, notdef_glyph_name)
    )
    khmer_symbols_present = sum(
        1
        for cp in cp_set.khmer_symbols_codepoints
        if _is_mapped_to_glyph(cmap, cp, notdef_glyph_name)
    )

    coverage = CoverageReport(
        required=required_group,
        recommended=recommended_group,
        optional=optional_group,
        khmer_block_present_count=khmer_block_present,
        khmer_symbols_present_count=khmer_symbols_present,
    )

    report = ValidationReport()
    _populate_coverage_issues(coverage, report)
    logger.debug(
        "Coverage: required=%d/%d recommended=%d/%d optional=%d/%d",
        len(required_group.present),
        required_group.expected_count,
        len(recommended_group.present),
        recommended_group.expected_count,
        len(optional_group.present),
        optional_group.expected_count,
    )
    return coverage, report


def _resolve_notdef_name(font: TTFont) -> str:
    try:
        glyph_order = font.getGlyphOrder()
    except Exception:
        return ".notdef"
    if glyph_order and glyph_order[0] == ".notdef":
        return ".notdef"
    return ".notdef"


def _is_mapped_to_glyph(
    cmap: dict[int, str],
    cp: int,
    notdef_glyph_name: str,
) -> bool:
    glyph_name = cmap.get(cp)
    return glyph_name is not None and glyph_name != notdef_glyph_name


def _evaluate_group(
    severity: CoverageSeverity,
    entries: tuple[KhmerCodepoint, ...],
    cmap: dict[int, str],
    notdef_glyph_name: str,
) -> CoverageGroupReport:
    present: list[int] = []
    missing: list[int] = []
    notdef_mapped: list[int] = []

    for entry in entries:
        cp = entry.codepoint
        glyph_name = cmap.get(cp)
        if glyph_name is None:
            missing.append(cp)
        elif glyph_name == notdef_glyph_name:
            notdef_mapped.append(cp)
            missing.append(cp)
        else:
            present.append(cp)

    return CoverageGroupReport(
        severity=severity,
        expected_count=len(entries),
        present=present,
        missing=missing,
        notdef_mapped=notdef_mapped,
    )


def _format_cp_sample(codepoints: list[int], *, limit: int = 12) -> str:
    items = [f"U+{cp:04X}" for cp in codepoints[:limit]]
    if len(codepoints) > limit:
        items.append(f"... (+{len(codepoints) - limit} more)")
    return ", ".join(items)


def _populate_coverage_issues(
    coverage: CoverageReport,
    report: ValidationReport,
) -> None:
    req = coverage.required
    notdef_set = set(req.notdef_mapped)
    unmapped_req = [cp for cp in req.missing if cp not in notdef_set]

    if req.notdef_mapped:
        report.add(
            "error",
            "COV_NOTDEF_REQUIRED",
            f"{len(req.notdef_mapped)} required Khmer code point(s) map to .notdef",
            detail=_format_cp_sample(req.notdef_mapped),
        )
    if unmapped_req:
        report.add(
            "error",
            "COV_MISSING_REQUIRED",
            f"Missing {len(unmapped_req)} required Khmer code point(s) in cmap",
            detail=_format_cp_sample(unmapped_req),
        )

    rec = coverage.recommended
    if rec.missing:
        report.add(
            "warning",
            "COV_MISSING_RECOMMENDED",
            f"Missing {len(rec.missing)} recommended Khmer code point(s) in cmap",
            detail=_format_cp_sample(rec.missing),
        )

    opt = coverage.optional
    if opt.missing:
        report.add(
            "info",
            "COV_MISSING_OPTIONAL",
            f"Missing {len(opt.missing)} optional Khmer/Khmer Symbols code point(s)",
            detail=_format_cp_sample(opt.missing),
        )
