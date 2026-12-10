"""Operation 2: optional script subsetting with layout closure (architecture.md, section 7.5).

Uses only the public ``fontTools.subset.Subsetter`` API (``populate`` + ``subset``).
OpenType layout closure is always enabled (``layout_closure=True``) so subscript and
ligature glyphs stay in the font, and Khmer is always kept. If any required Khmer code
point or layout feature cannot be guaranteed to survive, the operation raises
``BuildError`` instead of dropping Khmer support silently.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence

from fontTools import subset
from fontTools.ttLib import TTFont

from khmerfonts.errors import BuildError
from khmerfonts.fontengine.coverage import inspect_coverage
from khmerfonts.fontengine.layout import inspect_layout
from khmerfonts.fontengine.process.common import clone_font
from khmerfonts.logging_setup import get_logger
from khmerfonts.unicodedata_khmer import KhmerCodepointSet, load_khmer_codepoints

logger = get_logger(__name__)

# Script names (as used in configuration, e.g. config/project.defaults.json) mapped to the
# Unicode code point ranges to retain and their OpenType script tags.
SCRIPT_DEFINITIONS: dict[str, tuple[tuple[tuple[int, int], ...], tuple[str, ...]]] = {
    "latin": (((0x0020, 0x007E), (0x00A0, 0x024F), (0x2010, 0x2027)), ("latn",)),
    "cyrillic": (((0x0400, 0x04FF),), ("cyrl",)),
    "greek": (((0x0370, 0x03FF),), ("grek",)),
    "thai": (((0x0E00, 0x0E7F),), ("thai",)),
    "lao": (((0x0E80, 0x0EFF),), ("lao ",)),
}

KHMER_SCRIPT_TAGS: tuple[str, ...] = ("khmr", "DFLT")
COMMON_CONTROL_CODEPOINTS: tuple[int, ...] = (0x0020, 0x00A0, 0x200B, 0x200C, 0x200D, 0x25CC)


def _resolve_scripts(
    keep_scripts: Sequence[str],
    codepoints: KhmerCodepointSet,
) -> tuple[list[str], set[int], list[str]]:
    if not keep_scripts:
        raise BuildError(
            "keep_scripts must name at least one script (Khmer)",
            code="SUBSET_SCRIPTS_EMPTY",
        )

    normalized: list[str] = []
    seen: set[str] = set()
    for raw in keep_scripts:
        key = raw.strip().lower()
        if not key:
            raise BuildError("keep_scripts contains an empty script name", code="SUBSET_UNKNOWN_SCRIPT")
        if key != "khmer" and key not in SCRIPT_DEFINITIONS:
            known = ", ".join(["Khmer", *(name.title() for name in sorted(SCRIPT_DEFINITIONS))])
            raise BuildError(
                f"Unknown script {raw!r} in keep_scripts; supported scripts are: {known}",
                code="SUBSET_UNKNOWN_SCRIPT",
                detail=raw,
            )
        if key not in seen:
            seen.add(key)
            normalized.append(key)

    if "khmer" not in seen:
        raise BuildError(
            "keep_scripts must include 'Khmer'; Khmer characters are never dropped",
            code="SUBSET_KHMER_REQUIRED",
        )

    kept_cps: set[int] = {entry.codepoint for entry in codepoints.entries}
    kept_cps.update(COMMON_CONTROL_CODEPOINTS)
    ot_scripts: list[str] = list(KHMER_SCRIPT_TAGS)

    for key in normalized:
        if key == "khmer":
            continue
        ranges, tags = SCRIPT_DEFINITIONS[key]
        for start, end in ranges:
            for cp in range(start, end + 1):
                if unicodedata.name(chr(cp), None) is not None:
                    kept_cps.add(cp)
        ot_scripts.extend(tags)

    labels = ["Khmer" if key == "khmer" else key.title() for key in normalized]
    return labels, kept_cps, list(dict.fromkeys(ot_scripts))


def _subset_options(ot_scripts: Sequence[str]) -> subset.Options:
    options = subset.Options()
    options.layout_closure = True
    options.layout_features = ["*"]
    options.layout_scripts = list(ot_scripts)
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.name_legacy = True
    options.notdef_glyph = True
    options.notdef_outline = True
    options.glyph_names = True
    options.hinting = True
    options.recalc_timestamp = False
    options.prune_unicode_ranges = False
    options.canonical_order = True
    return options


def _verify_safety(
    before: TTFont,
    after: TTFont,
    codepoints: KhmerCodepointSet,
) -> None:
    """Confirm that subsetting dropped no Khmer code point or layout support."""
    before_cmap = before.getBestCmap() or {}
    after_cmap = after.getBestCmap() or {}

    lost_khmer = [
        f"U+{entry.codepoint:04X}"
        for entry in codepoints.entries
        if entry.codepoint in before_cmap and entry.codepoint not in after_cmap
    ]
    if lost_khmer:
        raise BuildError(
            f"Subsetting lost {len(lost_khmer)} Khmer code point(s): {', '.join(lost_khmer[:8])}",
            code="SUBSET_LOST_KHMER",
            detail=", ".join(lost_khmer[:8]),
        )

    _, coverage_report = inspect_coverage(after, codepoint_set=codepoints)
    if not coverage_report.is_valid:
        messages = "; ".join(issue.message for issue in coverage_report.errors)
        raise BuildError(
            f"Subsetting broke Khmer coverage requirements: {messages}",
            code="SUBSET_COVERAGE_FAILED",
            detail=messages,
        )

    layout_after, layout_report = inspect_layout(after)
    if not layout_report.is_valid:
        messages = "; ".join(issue.message for issue in layout_report.errors)
        raise BuildError(
            f"Subsetting broke OpenType layout validity: {messages}",
            code="SUBSET_LAYOUT_FAILED",
            detail=messages,
        )

    layout_before, _ = inspect_layout(before)
    for table_name, pre, post in (
        ("GSUB", layout_before.gsub, layout_after.gsub),
        ("GPOS", layout_before.gpos, layout_after.gpos),
    ):
        for script_tag in KHMER_SCRIPT_TAGS:
            if script_tag not in pre.scripts:
                continue
            if script_tag not in post.scripts:
                raise BuildError(
                    f"Subsetting removed '{script_tag}' script from {table_name}",
                    code="SUBSET_LAYOUT_FAILED",
                    detail=f"{table_name}:{script_tag}",
                )
            lost_feats = set(pre.scripts[script_tag].get("dflt", ())) - set(
                post.scripts[script_tag].get("dflt", ())
            )
            if lost_feats:
                raise BuildError(
                    f"Subsetting dropped {table_name} '{script_tag}' feature(s): "
                    + ", ".join(sorted(lost_feats)),
                    code="SUBSET_LAYOUT_FAILED",
                    detail=", ".join(sorted(lost_feats)),
                )


def subset_scripts(
    font: TTFont,
    keep_scripts: Sequence[str],
    *,
    codepoint_set: KhmerCodepointSet | None = None,
) -> tuple[TTFont, list[str]]:
    """Return ``(subset_font, changes)`` keeping Khmer and ``keep_scripts``."""
    if "fvar" in font:
        raise BuildError(
            "Variable fonts cannot be subsetted before instancing; instantiate first",
            code="SUBSET_VARIABLE_UNSUPPORTED",
        )

    cp_set = codepoint_set if codepoint_set is not None else load_khmer_codepoints()
    labels, candidate_cps, ot_scripts = _resolve_scripts(keep_scripts, cp_set)

    source_cmap = font.getBestCmap() or {}
    _, pre_coverage = inspect_coverage(font, codepoint_set=cp_set)
    _, pre_layout = inspect_layout(font)
    if not pre_coverage.is_valid or not pre_layout.is_valid:
        raise BuildError(
            "Source font already fails Khmer coverage or layout validation; refusing to subset",
            code="SUBSET_SOURCE_INVALID",
        )

    # Intersect with what the source actually maps so Subsetter does not need ignore_missing_unicodes.
    present_cps = sorted(cp for cp in candidate_cps if cp in source_cmap)
    before_glyphs = len(font.getGlyphOrder())

    result = clone_font(font)
    subsetter = subset.Subsetter(_subset_options(ot_scripts))
    try:
        subsetter.populate(unicodes=present_cps)
        subsetter.subset(result)
    except Exception as exc:
        raise BuildError(
            f"fontTools subsetter failed: {exc}",
            code="SUBSET_FAILED",
            detail=str(exc),
        ) from exc

    _verify_safety(font, result, cp_set)
    after_glyphs = len(result.getGlyphOrder())
    changes = [
        f"kept scripts: {', '.join(labels)}",
        f"OpenType scripts: {', '.join(ot_scripts)}",
        f"glyphs: {before_glyphs} -> {after_glyphs} (layout_closure=True)",
    ]
    logger.debug("Subsetted font: %s", "; ".join(changes))
    return result, changes
