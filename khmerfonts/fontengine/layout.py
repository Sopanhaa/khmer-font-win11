"""Step 4: Inspect OpenType GSUB, GPOS, and GDEF tables for Khmer support."""

from __future__ import annotations

from typing import Any

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables, otConverters
from fontTools.ttLib.tables.otBase import BaseTable

from khmerfonts.logging_setup import get_logger
from khmerfonts.model import (
    GdefSummary,
    InvalidGlyphReference,
    LayoutReport,
    TableLayoutSummary,
    ValidationReport,
)

logger = get_logger(__name__)

REQUIRED_KHMER_GSUB_FEATURES: tuple[str, ...] = ("pref", "blwf", "abvf", "pstf")
RECOMMENDED_KHMER_GPOS_FEATURES: frozenset[str] = frozenset(
    {"abvm", "blwm", "mkmk", "mark"}
)
GDEF_CLASS_NAMES: dict[int, str] = {
    1: "base",
    2: "ligature",
    3: "mark",
    4: "component",
}
GDEF_MARK_CLASS = 3
GPOS_MARK_LOOKUP_TYPES = frozenset({4, 5, 6})


def inspect_layout(font: TTFont) -> tuple[LayoutReport, ValidationReport]:
    """Inspect GSUB, GPOS, and GDEF tables and check Khmer layout rules."""
    report = ValidationReport()
    valid_glyphs = _get_valid_glyphs(font)
    invalid_refs: list[InvalidGlyphReference] = []

    gsub_summary = _summarize_otl_table(font, "GSUB", invalid_refs, valid_glyphs)
    gpos_summary = _summarize_otl_table(font, "GPOS", invalid_refs, valid_glyphs)
    gdef_summary, mark_classes = _summarize_gdef(font, invalid_refs, valid_glyphs)

    unclassified_marks = _find_unclassified_mark_glyphs(
        font, mark_classes, valid_glyphs
    )

    layout = LayoutReport(
        gsub=gsub_summary,
        gpos=gpos_summary,
        gdef=gdef_summary,
        invalid_glyph_references=invalid_refs,
        unclassified_mark_glyphs=unclassified_marks,
    )

    _check_gsub_khmer(gsub_summary, report)
    _check_gpos_khmer(gpos_summary, report)
    _check_invalid_glyph_refs(invalid_refs, report)
    _check_gdef_mark_classes(gdef_summary, unclassified_marks, report)

    logger.debug(
        "Layout: GSUB=%s GPOS=%s GDEF=%s invalid_refs=%d unclassified_marks=%d",
        gsub_summary.present,
        gpos_summary.present,
        gdef_summary.present,
        len(invalid_refs),
        len(unclassified_marks),
    )
    return layout, report


def _get_valid_glyphs(font: TTFont) -> set[str]:
    try:
        return set(font.getGlyphOrder())
    except Exception:
        return set()


def _summarize_otl_table(
    font: TTFont,
    tag: str,
    invalid_refs: list[InvalidGlyphReference],
    valid_glyphs: set[str],
) -> TableLayoutSummary:
    if tag not in font:
        return TableLayoutSummary(
            present=False, scripts={}, features=[], lookup_types=[]
        )

    table = getattr(font[tag], "table", None)
    if table is None:
        return TableLayoutSummary(
            present=False, scripts={}, features=[], lookup_types=[]
        )

    feature_records = (
        getattr(table.FeatureList, "FeatureRecord", [])
        if getattr(table, "FeatureList", None) is not None
        else []
    )
    feature_tags_all = sorted({rec.FeatureTag for rec in feature_records})

    scripts_map: dict[str, dict[str, list[str]]] = {}
    script_list = getattr(table, "ScriptList", None)
    if script_list is not None:
        for script_rec in getattr(script_list, "ScriptRecord", []) or []:
            script_tag = script_rec.ScriptTag
            lang_map: dict[str, list[str]] = {}
            script_obj = script_rec.Script
            if getattr(script_obj, "DefaultLangSys", None) is not None:
                lang_map["dflt"] = _resolve_langsys_features(
                    script_obj.DefaultLangSys, feature_records
                )
            for lang_rec in getattr(script_obj, "LangSysRecord", []) or []:
                lang_map[lang_rec.LangSysTag] = _resolve_langsys_features(
                    lang_rec.LangSys, feature_records
                )
            scripts_map[script_tag] = lang_map

    lookup_types_set: set[int] = set()
    lookup_list = getattr(table, "LookupList", None)
    if lookup_list is not None:
        for lookup_idx, lookup in enumerate(getattr(lookup_list, "Lookup", []) or []):
            eff_type = _effective_lookup_type(tag, lookup)
            if eff_type is not None:
                lookup_types_set.add(eff_type)
            _collect_invalid_glyphs_in_object(
                lookup,
                table_name=tag,
                location=f"Lookup[{lookup_idx}]",
                valid_glyphs=valid_glyphs,
                out=invalid_refs,
            )

    return TableLayoutSummary(
        present=True,
        scripts=scripts_map,
        features=feature_tags_all,
        lookup_types=sorted(lookup_types_set),
    )


def _resolve_langsys_features(
    lang_sys: Any,
    feature_records: list[Any],
) -> list[str]:
    tags: list[str] = []
    req_idx = getattr(lang_sys, "ReqFeatureIndex", 0xFFFF)
    if isinstance(req_idx, int) and req_idx != 0xFFFF and 0 <= req_idx < len(feature_records):
        tags.append(feature_records[req_idx].FeatureTag)
    for idx in getattr(lang_sys, "FeatureIndex", []) or []:
        if 0 <= idx < len(feature_records):
            tags.append(feature_records[idx].FeatureTag)
    return sorted(set(tags))


def _effective_lookup_type(table_tag: str, lookup: Any) -> int | None:
    ltype = getattr(lookup, "LookupType", None)
    if not isinstance(ltype, int):
        return None
    ext_type = 7 if table_tag == "GSUB" else 9
    if ltype == ext_type:
        subtables = getattr(lookup, "SubTable", None) or []
        if subtables:
            inner = getattr(subtables[0], "ExtensionLookupType", None)
            if isinstance(inner, int):
                return inner
    return ltype


def _summarize_gdef(
    font: TTFont,
    invalid_refs: list[InvalidGlyphReference],
    valid_glyphs: set[str],
) -> tuple[GdefSummary, dict[str, int]]:
    if "GDEF" not in font:
        return (
            GdefSummary(
                present=False,
                glyph_class_counts={},
                has_mark_attach_class_def=False,
                mark_glyph_set_count=0,
            ),
            {},
        )

    table = getattr(font["GDEF"], "table", None)
    if table is None:
        return (
            GdefSummary(
                present=False,
                glyph_class_counts={},
                has_mark_attach_class_def=False,
                mark_glyph_set_count=0,
            ),
            {},
        )

    _collect_invalid_glyphs_in_object(
        table,
        table_name="GDEF",
        location="GDEF",
        valid_glyphs=valid_glyphs,
        out=invalid_refs,
    )

    class_counts: dict[str, int] = {}
    class_defs: dict[str, int] = {}
    glyph_class_def = getattr(table, "GlyphClassDef", None)
    if glyph_class_def is not None and getattr(glyph_class_def, "classDefs", None):
        class_defs = dict(glyph_class_def.classDefs)
        for cls_id in class_defs.values():
            label = GDEF_CLASS_NAMES.get(cls_id, f"class_{cls_id}")
            class_counts[label] = class_counts.get(label, 0) + 1

    has_mark_attach = getattr(table, "MarkAttachClassDef", None) is not None
    mark_sets = getattr(table, "MarkGlyphSetsDef", None)
    mark_set_count = (
        len(getattr(mark_sets, "Coverage", []) or []) if mark_sets is not None else 0
    )

    return (
        GdefSummary(
            present=True,
            glyph_class_counts=class_counts,
            has_mark_attach_class_def=has_mark_attach,
            mark_glyph_set_count=mark_set_count,
        ),
        class_defs,
    )


def _find_unclassified_mark_glyphs(
    font: TTFont,
    gdef_class_defs: dict[str, int],
    valid_glyphs: set[str],
) -> list[str]:
    if "GPOS" not in font:
        return []
    table = getattr(font["GPOS"], "table", None)
    lookup_list = getattr(table, "LookupList", None) if table is not None else None
    if lookup_list is None:
        return []

    mark_glyphs: set[str] = set()
    for lookup in getattr(lookup_list, "Lookup", []) or []:
        eff_type = _effective_lookup_type("GPOS", lookup)
        if eff_type not in GPOS_MARK_LOOKUP_TYPES:
            continue
        for subtable in getattr(lookup, "SubTable", []) or []:
            actual = getattr(subtable, "ExtSubTable", subtable)
            for cov_attr in ("MarkCoverage", "Mark1Coverage", "Mark2Coverage"):
                cov = getattr(actual, cov_attr, None)
                if cov is not None:
                    for glyph in getattr(cov, "glyphs", []) or []:
                        if glyph in valid_glyphs:
                            mark_glyphs.add(glyph)

    return sorted(
        glyph
        for glyph in mark_glyphs
        if gdef_class_defs.get(glyph) != GDEF_MARK_CLASS
    )


def _collect_invalid_glyphs_in_object(
    obj: Any,
    *,
    table_name: str,
    location: str,
    valid_glyphs: set[str],
    out: list[InvalidGlyphReference],
    seen: set[int] | None = None,
) -> None:
    if obj is None:
        return
    if seen is None:
        seen = set()

    obj_id = id(obj)
    if obj_id in seen:
        return
    seen.add(obj_id)

    if isinstance(obj, otTables.Coverage):
        for glyph in getattr(obj, "glyphs", []) or []:
            _check_glyph(glyph, table_name, f"{location}.Coverage", valid_glyphs, out)
        return

    if isinstance(obj, otTables.ClassDef):
        for glyph in (getattr(obj, "classDefs", None) or {}).keys():
            _check_glyph(glyph, table_name, f"{location}.ClassDef", valid_glyphs, out)
        return

    if isinstance(obj, otTables.SingleSubst):
        for src, dst in (getattr(obj, "mapping", None) or {}).items():
            _check_glyph(src, table_name, f"{location}.SingleSubst", valid_glyphs, out)
            _check_glyph(dst, table_name, f"{location}.SingleSubst", valid_glyphs, out)
        return

    if isinstance(obj, otTables.MultipleSubst):
        for src, dst_list in (getattr(obj, "mapping", None) or {}).items():
            _check_glyph(src, table_name, f"{location}.MultipleSubst", valid_glyphs, out)
            for dst in dst_list or []:
                _check_glyph(dst, table_name, f"{location}.MultipleSubst", valid_glyphs, out)
        return

    if isinstance(obj, otTables.AlternateSubst):
        for src, alt_list in (getattr(obj, "alternates", None) or {}).items():
            _check_glyph(src, table_name, f"{location}.AlternateSubst", valid_glyphs, out)
            for alt in alt_list or []:
                _check_glyph(alt, table_name, f"{location}.AlternateSubst", valid_glyphs, out)
        return

    if isinstance(obj, otTables.LigatureSubst):
        for first, lig_list in (getattr(obj, "ligatures", None) or {}).items():
            _check_glyph(first, table_name, f"{location}.LigatureSubst", valid_glyphs, out)
            for lig in lig_list or []:
                _check_glyph(
                    getattr(lig, "LigGlyph", None),
                    table_name,
                    f"{location}.Ligature",
                    valid_glyphs,
                    out,
                )
                for comp in getattr(lig, "Component", []) or []:
                    _check_glyph(comp, table_name, f"{location}.Ligature", valid_glyphs, out)
        return

    if isinstance(obj, BaseTable):
        for conv in obj.getConverters():
            val = getattr(obj, conv.name, None)
            if val is None:
                continue
            if isinstance(conv, otConverters.GlyphID):
                if isinstance(val, list):
                    for item in val:
                        _check_glyph(
                            item, table_name, f"{location}.{conv.name}", valid_glyphs, out
                        )
                else:
                    _check_glyph(
                        val, table_name, f"{location}.{conv.name}", valid_glyphs, out
                    )
            elif isinstance(val, BaseTable):
                _collect_invalid_glyphs_in_object(
                    val,
                    table_name=table_name,
                    location=f"{location}.{conv.name}",
                    valid_glyphs=valid_glyphs,
                    out=out,
                    seen=seen,
                )
            elif isinstance(val, list):
                for idx, item in enumerate(val):
                    if isinstance(item, BaseTable):
                        _collect_invalid_glyphs_in_object(
                            item,
                            table_name=table_name,
                            location=f"{location}.{conv.name}[{idx}]",
                            valid_glyphs=valid_glyphs,
                            out=out,
                            seen=seen,
                        )
        # Also inspect ExtSubTable / SubTable if exposed outside converters
        for attr in ("SubTable", "ExtSubTable"):
            extra = getattr(obj, attr, None)
            if isinstance(extra, BaseTable):
                _collect_invalid_glyphs_in_object(
                    extra,
                    table_name=table_name,
                    location=f"{location}.{attr}",
                    valid_glyphs=valid_glyphs,
                    out=out,
                    seen=seen,
                )
            elif isinstance(extra, list):
                for idx, item in enumerate(extra):
                    if isinstance(item, BaseTable):
                        _collect_invalid_glyphs_in_object(
                            item,
                            table_name=table_name,
                            location=f"{location}.{attr}[{idx}]",
                            valid_glyphs=valid_glyphs,
                            out=out,
                            seen=seen,
                        )


def _check_glyph(
    glyph: Any,
    table_name: str,
    location: str,
    valid_glyphs: set[str],
    out: list[InvalidGlyphReference],
) -> None:
    if isinstance(glyph, str) and glyph not in valid_glyphs:
        out.append(
            InvalidGlyphReference(table=table_name, location=location, glyph=glyph)
        )


def _select_khmer_script_features(summary: TableLayoutSummary) -> tuple[str | None, set[str]]:
    if "khmr" in summary.scripts:
        feats: set[str] = set()
        for lang_feats in summary.scripts["khmr"].values():
            feats.update(lang_feats)
        return "khmr", feats
    if "DFLT" in summary.scripts:
        feats = set()
        for lang_feats in summary.scripts["DFLT"].values():
            feats.update(lang_feats)
        return "DFLT", feats
    return None, set()


def _check_gsub_khmer(gsub: TableLayoutSummary, report: ValidationReport) -> None:
    if not gsub.present:
        report.add(
            "error",
            "LAYOUT_MISSING_GSUB",
            "Font has no GSUB table; Khmer shaping requires GSUB substitutions",
            detail="GSUB",
        )
        return

    script_used, script_features = _select_khmer_script_features(gsub)
    if script_used is None:
        report.add(
            "error",
            "LAYOUT_GSUB_NO_KHMR_SCRIPT",
            "GSUB does not define a 'khmr' or 'DFLT' script record",
            detail=", ".join(sorted(gsub.scripts.keys())) or "<none>",
        )
        return

    if script_used == "DFLT":
        report.add(
            "info",
            "LAYOUT_GSUB_USING_DFLT",
            "GSUB lacks explicit 'khmr' script record; evaluating 'DFLT' fallback",
        )

    missing_required = [
        feat for feat in REQUIRED_KHMER_GSUB_FEATURES if feat not in script_features
    ]
    if missing_required:
        report.add(
            "error",
            "LAYOUT_GSUB_MISSING_REQUIRED_FEATURES",
            f"GSUB '{script_used}' script is missing required Khmer features: {', '.join(missing_required)}",
            detail=", ".join(missing_required),
        )


def _check_gpos_khmer(gpos: TableLayoutSummary, report: ValidationReport) -> None:
    if not gpos.present:
        report.add(
            "warning",
            "LAYOUT_MISSING_GPOS",
            "Font has no GPOS table; Khmer marks may be misplaced",
            detail="GPOS",
        )
        return

    script_used, script_features = _select_khmer_script_features(gpos)
    if script_used is None:
        report.add(
            "warning",
            "LAYOUT_GPOS_NO_KHMR_SCRIPT",
            "GPOS has no 'khmr' or 'DFLT' script record; Khmer marks may be misplaced",
        )
        return

    if not (script_features & RECOMMENDED_KHMER_GPOS_FEATURES):
        report.add(
            "warning",
            "LAYOUT_GPOS_MISSING_MARK_FEATURES",
            f"GPOS '{script_used}' script lacks mark positioning features (abvm, blwm, mkmk, or mark); marks may be misplaced",
            detail=", ".join(sorted(script_features)) or "<none>",
        )


def _check_invalid_glyph_refs(
    invalid_refs: list[InvalidGlyphReference],
    report: ValidationReport,
) -> None:
    if not invalid_refs:
        return
    sample = ", ".join(
        f"{ref.table}:{ref.location}->{ref.glyph}" for ref in invalid_refs[:10]
    )
    if len(invalid_refs) > 10:
        sample += f" (+{len(invalid_refs) - 10} more)"
    report.add(
        "error",
        "LAYOUT_INVALID_GLYPH_REF",
        f"Found {len(invalid_refs)} invalid glyph reference(s) in OpenType layout tables",
        detail=sample,
    )


def _check_gdef_mark_classes(
    gdef: GdefSummary,
    unclassified_marks: list[str],
    report: ValidationReport,
) -> None:
    if not unclassified_marks:
        return
    sample = ", ".join(unclassified_marks[:10])
    if len(unclassified_marks) > 10:
        sample += f" (+{len(unclassified_marks) - 10} more)"
    if not gdef.present:
        report.add(
            "warning",
            "LAYOUT_MISSING_GDEF",
            f"Font has GPOS mark attachment lookups but no GDEF table ({len(unclassified_marks)} mark glyph(s) unclassified)",
            detail=sample,
        )
    else:
        report.add(
            "warning",
            "LAYOUT_UNCLASSIFIED_MARK_GLYPHS",
            f"{len(unclassified_marks)} mark glyph(s) used in GPOS lack Mark class (3) in GDEF",
            detail=sample,
        )
