"""Step 6: HarfBuzz Khmer shaping verification (architecture.md, section 7.6; ADR-007).

Uses ``uharfbuzz`` (``hb.Blob`` -> ``hb.Face`` -> ``hb.Font`` -> ``hb.Buffer`` ->
``hb.shape``) to shape Khmer Unicode strings and compare a produced font against its
source font. Original files and in-memory ``TTFont`` instances are never modified.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeAlias

from fontTools.ttLib import TTFont

from khmerfonts.errors import ConfigError, ShapingVerificationError
from khmerfonts.fontengine.load import VALID_SFNT_VERSIONS
from khmerfonts.fontengine.process.common import clone_font, serialize_font
from khmerfonts.logging_setup import get_logger
from khmerfonts.model import (
    ShapedGlyph,
    ShapedRun,
    ShapingCaseComparison,
    ShapingReport,
)

try:
    import uharfbuzz as _hb
except ImportError:  # pragma: no cover - exercised via monkeypatch in tests
    _hb = None

logger = get_logger(__name__)

CORPUS_FILE_PATH = (
    Path(__file__).resolve().parent.parent.parent / "data" / "khmer-shaping-corpus.json"
)

FontSource: TypeAlias = bytes | str | Path | TTFont


@dataclass(frozen=True)
class ShapingCase:
    """One test string in a shaping corpus."""

    case_id: str
    category: str
    text: str
    scripts: tuple[str, ...]
    notes: str = ""


@dataclass(frozen=True)
class ShapingCorpus:
    """Loaded Khmer shaping corpus."""

    name: str
    reviewed_by_native: bool
    cases: tuple[ShapingCase, ...]


def _require_uharfbuzz() -> Any:
    if _hb is None:
        raise ShapingVerificationError(
            "uharfbuzz is required for Khmer shaping verification; install with "
            "`pip install 'khmerfonts[shaping]'`",
            code="SHAPING_DEPENDENCY_MISSING",
        )
    return _hb


def uharfbuzz_version() -> str:
    """Return the installed uharfbuzz version string."""
    hb = _require_uharfbuzz()
    return str(getattr(hb, "__version__", "unknown"))


def load_shaping_corpus(path: str | Path | None = None) -> ShapingCorpus:
    """Load the Khmer shaping test corpus from JSON."""
    target = Path(path) if path is not None else CORPUS_FILE_PATH
    if not target.is_file():
        raise ConfigError(
            f"Khmer shaping corpus file not found: {target}",
            code="SHAPING_CORPUS_NOT_FOUND",
            detail=str(target),
        )
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(
            f"Invalid shaping corpus JSON '{target}': {exc}",
            code="SHAPING_CORPUS_INVALID",
            detail=str(target),
        ) from exc

    if not isinstance(raw, dict) or not isinstance(raw.get("cases"), list):
        raise ConfigError(
            f"Invalid shaping corpus structure in '{target}'",
            code="SHAPING_CORPUS_INVALID",
            detail=str(target),
        )

    cases: list[ShapingCase] = []
    for idx, item in enumerate(raw["cases"]):
        if not isinstance(item, dict) or not item.get("id") or not item.get("text"):
            raise ConfigError(
                f"Invalid shaping case at index {idx} in '{target}'",
                code="SHAPING_CORPUS_INVALID",
                detail=f"$.cases[{idx}]",
            )
        scripts = tuple(str(s) for s in item.get("scripts", ["Khmer"]))
        cases.append(
            ShapingCase(
                case_id=str(item["id"]),
                category=str(item.get("category", "general")),
                text=str(item["text"]),
                scripts=scripts,
                notes=str(item.get("notes", "")),
            )
        )

    return ShapingCorpus(
        name=str(raw.get("corpusName", target.stem)),
        reviewed_by_native=bool(raw.get("reviewedByNative", False)),
        cases=tuple(cases),
    )


def _read_font_bytes(source: FontSource) -> bytes:
    if isinstance(source, bytes):
        data = source
    elif isinstance(source, TTFont):
        copy_font = clone_font(source)
        try:
            copy_font.recalcTimestamp = False
            data = serialize_font(copy_font)
        finally:
            copy_font.close()
    elif isinstance(source, (str, Path)):
        font_path = Path(source)
        if not font_path.is_file():
            raise ShapingVerificationError(
                f"Font file not found for shaping: {font_path}",
                code="SHAPING_INVALID_FONT",
                detail=str(font_path),
            )
        try:
            data = font_path.read_bytes()
        except OSError as exc:
            raise ShapingVerificationError(
                f"Cannot read font file '{font_path}': {exc}",
                code="SHAPING_INVALID_FONT",
                detail=str(font_path),
            ) from exc
    else:
        raise ShapingVerificationError(
            f"Unsupported font source type: {type(source).__name__}",
            code="SHAPING_INVALID_FONT",
        )

    if len(data) < 4 or data[:4] not in VALID_SFNT_VERSIONS:
        raise ShapingVerificationError(
            "Font data does not have a valid SFNT header",
            code="SHAPING_INVALID_FONT",
        )
    return data


def load_hb_font(
    source: FontSource,
    *,
    variations: Mapping[str, float] | None = None,
    font_index: int = 0,
) -> tuple[Any, int]:
    """Create a HarfBuzz Font and return ``(hb_font, upem)`` without touching files."""
    hb = _require_uharfbuzz()
    data = _read_font_bytes(source)

    blob = hb.Blob(data)
    face = hb.Face(blob, index=font_index)
    if face.glyph_count <= 0 or face.upem <= 0 or not face.table_tags:
        raise ShapingVerificationError(
            "HarfBuzz could not load a valid font face (empty glyph set or invalid UPM)",
            code="SHAPING_INVALID_FONT",
        )

    hb_font = hb.Font(face)
    if variations:
        if not face.has_var_data:
            raise ShapingVerificationError(
                "Variation coordinates were supplied for a non-variable font",
                code="SHAPING_INVALID_VARIATIONS",
            )
        known_axes = {info.tag: info for info in face.axis_infos}
        clean_vars: dict[str, float] = {}
        for tag, raw in variations.items():
            if tag not in known_axes:
                raise ShapingVerificationError(
                    f"Unknown variation axis '{tag}' for HarfBuzz shaping",
                    code="SHAPING_INVALID_VARIATIONS",
                    detail=tag,
                )
            if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
                raise ShapingVerificationError(
                    f"Invalid variation value {raw!r} for axis '{tag}'",
                    code="SHAPING_INVALID_VARIATIONS",
                    detail=tag,
                )
            clean_vars[tag] = float(raw)
        hb_font.set_variations(clean_vars)

    return hb_font, int(face.upem)


def shape_with_hb_font(
    hb_font: Any,
    upem: int,
    text: str,
) -> ShapedRun:
    """Shape ``text`` using an already-initialized ``uharfbuzz.Font``."""
    hb = _require_uharfbuzz()
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if buf.script in ("Zyyy", "Zinh", ""):
        buf.script = "Khmr"
    if not buf.direction or buf.direction == "invalid":
        buf.direction = "ltr"

    hb.shape(hb_font, buf)

    glyphs: list[ShapedGlyph] = []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        gid = int(info.codepoint)
        try:
            gname = str(hb_font.get_glyph_name(gid))
        except Exception:
            gname = f"gid{gid}"
        glyphs.append(
            ShapedGlyph(
                glyph_id=gid,
                glyph_name=gname,
                cluster=int(info.cluster),
                x_advance=int(pos.x_advance),
                y_advance=int(pos.y_advance),
                x_offset=int(pos.x_offset),
                y_offset=int(pos.y_offset),
            )
        )

    return ShapedRun(
        text=text,
        upem=upem,
        glyphs=tuple(glyphs),
        has_notdef=any(g.glyph_id == 0 for g in glyphs),
    )


def shape_text(
    source: FontSource,
    text: str,
    *,
    variations: Mapping[str, float] | None = None,
    font_index: int = 0,
) -> ShapedRun:
    """Shape a single Unicode string against ``source`` and return a ``ShapedRun``."""
    hb_font, upem = load_hb_font(source, variations=variations, font_index=font_index)
    return shape_with_hb_font(hb_font, upem, text)


def _compare_runs(
    source_run: ShapedRun,
    target_run: ShapedRun,
    *,
    tolerance_units: int,
) -> tuple[bool, str | None, float]:
    if source_run.has_notdef:
        return False, "source font produced .notdef glyph", 0.0
    if target_run.has_notdef:
        return False, "target font produced .notdef glyph", 0.0

    if len(source_run.glyphs) != len(target_run.glyphs):
        return (
            False,
            f"glyph count mismatch: source={len(source_run.glyphs)}, "
            f"target={len(target_run.glyphs)}",
            0.0,
        )

    src_names = [g.glyph_name for g in source_run.glyphs]
    tgt_names = [g.glyph_name for g in target_run.glyphs]
    if src_names != tgt_names:
        return (
            False,
            f"glyph sequence mismatch: source={src_names}, target={tgt_names}",
            0.0,
        )

    src_clusters = [g.cluster for g in source_run.glyphs]
    tgt_clusters = [g.cluster for g in target_run.glyphs]
    if src_clusters != tgt_clusters:
        return (
            False,
            f"cluster mismatch: source={src_clusters}, target={tgt_clusters}",
            0.0,
        )

    scale = target_run.upem / source_run.upem
    max_delta = 0.0
    for src_g, tgt_g in zip(source_run.glyphs, target_run.glyphs):
        for s_val, t_val in (
            (src_g.x_advance, tgt_g.x_advance),
            (src_g.y_advance, tgt_g.y_advance),
            (src_g.x_offset, tgt_g.x_offset),
            (src_g.y_offset, tgt_g.y_offset),
        ):
            delta = abs(s_val * scale - t_val)
            if delta > max_delta:
                max_delta = delta

    if max_delta > tolerance_units:
        return (
            False,
            f"position delta {max_delta:.2f} exceeds tolerance {tolerance_units}",
            max_delta,
        )
    return True, None, max_delta


def _filter_corpus_cases(
    corpus: ShapingCorpus,
    keep_scripts: Sequence[str] | None,
) -> tuple[ShapingCase, ...]:
    if keep_scripts is None:
        return corpus.cases
    retained = {s.strip().lower() for s in keep_scripts}
    return tuple(
        case
        for case in corpus.cases
        if all(script.lower() in retained for script in case.scripts)
    )


def compare_shaping(
    source: FontSource,
    target: FontSource,
    *,
    corpus: ShapingCorpus | None = None,
    source_variations: Mapping[str, float] | None = None,
    position_tolerance_units: int | None = None,
    keep_scripts: Sequence[str] | None = None,
    strict: bool = True,
) -> ShapingReport:
    """Compare HarfBuzz Khmer shaping between ``source`` and ``target`` fonts."""
    version = uharfbuzz_version()
    active_corpus = corpus if corpus is not None else load_shaping_corpus()
    cases = _filter_corpus_cases(active_corpus, keep_scripts)
    if not cases:
        raise ShapingVerificationError(
            "No shaping corpus cases remain after script filtering",
            code="SHAPING_EMPTY_CORPUS",
        )

    tolerance = (
        position_tolerance_units
        if position_tolerance_units is not None
        else (2 if source_variations is not None else 0)
    )
    if tolerance < 0:
        raise ShapingVerificationError(
            f"position_tolerance_units must be non-negative, got {tolerance}",
            code="SHAPING_INVALID_TOLERANCE",
        )

    src_hb, src_upem = load_hb_font(source, variations=source_variations)
    tgt_hb, tgt_upem = load_hb_font(target)

    comparisons: list[ShapingCaseComparison] = []
    for case in cases:
        src_run = shape_with_hb_font(src_hb, src_upem, case.text)
        tgt_run = shape_with_hb_font(tgt_hb, tgt_upem, case.text)
        matched, reason, max_delta = _compare_runs(
            src_run, tgt_run, tolerance_units=tolerance
        )
        comparisons.append(
            ShapingCaseComparison(
                case_id=case.case_id,
                category=case.category,
                text=case.text,
                matched=matched,
                reason=reason,
                max_position_delta=max_delta,
                source_run=src_run,
                target_run=tgt_run,
            )
        )

    passed_count = sum(1 for c in comparisons if c.matched)
    failed_count = len(comparisons) - passed_count
    report = ShapingReport(
        uharfbuzz_version=version,
        corpus_name=active_corpus.name,
        corpus_reviewed=active_corpus.reviewed_by_native,
        position_tolerance_units=tolerance,
        total_cases=len(comparisons),
        passed_cases=passed_count,
        failed_cases=failed_count,
        passed=failed_count == 0,
        cases=tuple(comparisons),
    )

    logger.debug(
        "Shaping comparison (%s): %d/%d passed (tolerance=%d)",
        active_corpus.name,
        passed_count,
        len(comparisons),
        tolerance,
    )

    if strict and not report.passed:
        first_fail = next(c for c in comparisons if not c.matched)
        raise ShapingVerificationError(
            f"Shaping verification failed on {failed_count}/{len(comparisons)} case(s); "
            f"first failure '{first_fail.case_id}': {first_fail.reason}",
            code="SHAPING_MISMATCH",
            detail=first_fail.case_id,
        )

    return report
