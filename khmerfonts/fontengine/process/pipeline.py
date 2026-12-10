"""Processing pipeline runner (architecture.md, section 7.5; ADR-004, ADR-005).

The pipeline enforces the layout-safety contract by running only an allow-listed
sequence of operations in fixed order:

1. ``instancing`` — required for variable fonts, skipped for static fonts.
2. ``subsetting`` — optional, off unless ``spec.keep_scripts`` is provided.
3. ``renaming``   — always runs; writes the new family and style names.

Any other operation name passed to :func:`run_pipeline` is rejected. Neither
source files on disk nor the caller's ``TTFont`` is ever modified.
"""

from __future__ import annotations

import platform
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import fontTools
from fontTools.ttLib import TTFont

from khmerfonts import __version__
from khmerfonts.errors import BuildError
from khmerfonts.fontengine.coverage import inspect_coverage
from khmerfonts.fontengine.inspect import inspect_font
from khmerfonts.fontengine.layout import inspect_layout
from khmerfonts.fontengine.load import load_font
from khmerfonts.fontengine.process.common import (
    clone_font,
    file_sha256,
    serialize_font,
    sha256_hex,
)
from khmerfonts.fontengine.process.instancing import instantiate_static, is_variable
from khmerfonts.fontengine.process.renaming import (
    apply_name_plan,
    check_collisions,
    ensure_distinct_styles,
    plan_names,
)
from khmerfonts.fontengine.process.rfn_guard import guard_names
from khmerfonts.fontengine.process.subsetting import subset_scripts
from khmerfonts.logging_setup import get_logger
from khmerfonts.model import ProcessReport, ProcessSpec, StepRecord, ValidationReport
from khmerfonts.unicodedata_khmer import KhmerCodepointSet, load_khmer_codepoints

logger = get_logger(__name__)

ALLOWED_OPERATIONS: tuple[str, ...] = ("instancing", "subsetting", "renaming")
DEFAULT_OPERATIONS: tuple[str, ...] = ALLOWED_OPERATIONS


@dataclass(frozen=True)
class ProcessResult:
    """In-memory output of :func:`run_pipeline` (before Task 3.8 shaping/export)."""

    font: TTFont
    font_bytes: bytes
    report: ProcessReport


def validate_operations(operations: Sequence[str]) -> tuple[str, ...]:
    """Enforce the layout-safety allow-list and canonical pipeline order (ADR-004)."""
    if not operations:
        raise BuildError(
            "Pipeline operations list must not be empty",
            code="PIPELINE_EMPTY",
        )
    disallowed = [op for op in operations if op not in ALLOWED_OPERATIONS]
    if disallowed:
        raise BuildError(
            f"Operation(s) not allowed by the layout-safety contract: {', '.join(disallowed)}. "
            f"Allowed operations are: {', '.join(ALLOWED_OPERATIONS)}",
            code="PIPELINE_DISALLOWED_OPERATION",
            detail=", ".join(disallowed),
        )
    if "renaming" not in operations:
        raise BuildError(
            "Pipeline must include 'renaming' so the output font uses a new family name (ADR-002)",
            code="PIPELINE_RENAMING_REQUIRED",
        )
    indices = [ALLOWED_OPERATIONS.index(op) for op in operations]
    if len(set(indices)) != len(indices) or indices != sorted(indices):
        raise BuildError(
            f"Pipeline operations must be unique and in order {ALLOWED_OPERATIONS}; "
            f"got {tuple(operations)}",
            code="PIPELINE_INVALID_ORDER",
        )
    return tuple(operations)


def _validate_font_gates(
    font: TTFont,
    *,
    path: str | Path,
    font_index: int | None,
    codepoint_set: KhmerCodepointSet,
) -> ValidationReport:
    report = ValidationReport()
    _, struct_report = inspect_font(font, path=path, font_index=font_index)
    _, cov_report = inspect_coverage(font, codepoint_set=codepoint_set)
    _, layout_report = inspect_layout(font)
    report.extend(struct_report)
    report.extend(cov_report)
    report.extend(layout_report)
    return report


def run_pipeline(
    source_path: str | Path,
    spec: ProcessSpec,
    *,
    operations: Sequence[str] = DEFAULT_OPERATIONS,
    codepoint_set: KhmerCodepointSet | None = None,
) -> ProcessResult:
    """Load ``source_path``, run the validated processing pipeline, and return the result."""
    ops = validate_operations(operations)
    src_path = Path(source_path)
    src_sha = file_sha256(src_path) if src_path.is_file() else ""

    source_font = load_font(src_path, font_number=spec.font_number)
    try:
        return _execute_on_loaded(
            source_font,
            source_path=str(src_path),
            source_sha256=src_sha,
            spec=spec,
            ops=ops,
            codepoint_set=codepoint_set,
        )
    finally:
        source_font.close()


def run_pipeline_on_font(
    source_font: TTFont,
    spec: ProcessSpec,
    *,
    source_path: str = "<in-memory>",
    operations: Sequence[str] = DEFAULT_OPERATIONS,
    codepoint_set: KhmerCodepointSet | None = None,
) -> ProcessResult:
    """Same pipeline as :func:`run_pipeline` on an already loaded ``TTFont`` (never mutated)."""
    ops = validate_operations(operations)
    src_copy = clone_font(source_font)
    try:
        src_copy.recalcTimestamp = False
        src_bytes = serialize_font(src_copy)
    finally:
        src_copy.close()
    compiled_source = _reload_bytes(src_bytes)
    try:
        return _execute_on_loaded(
            compiled_source,
            source_path=source_path,
            source_sha256=sha256_hex(src_bytes),
            spec=spec,
            ops=ops,
            codepoint_set=codepoint_set,
        )
    finally:
        compiled_source.close()


def _execute_on_loaded(
    source_font: TTFont,
    *,
    source_path: str,
    source_sha256: str,
    spec: ProcessSpec,
    ops: tuple[str, ...],
    codepoint_set: KhmerCodepointSet | None,
) -> ProcessResult:
    cp_set = codepoint_set if codepoint_set is not None else load_khmer_codepoints()

    source_validation = _validate_font_gates(
        source_font, path=source_path, font_index=spec.font_number, codepoint_set=cp_set
    )
    if not source_validation.is_valid:
        summary = "; ".join(f"{i.code}: {i.message}" for i in source_validation.errors)
        raise BuildError(
            f"Source font failed pre-processing validation: {summary}",
            code="PIPELINE_SOURCE_INVALID",
            detail=source_path,
        )

    # Plan names, check collisions and verify licensing/RFN before modifying any font data.
    name_plan = plan_names(
        source_font,
        spec.family_name,
        spec.style_name,
        postscript_family=spec.postscript_family,
    )
    check_collisions(name_plan, source_font, reserved_family_names=spec.reserved_family_names)
    rfn_result = guard_names(
        source_font,
        name_plan.candidate_names(),
        license_files=spec.license_files,
    )

    working = clone_font(source_font)
    working.recalcTimestamp = False
    steps: list[StepRecord] = []

    if "instancing" in ops:
        if is_variable(working):
            if spec.axes is None:
                raise BuildError(
                    "Source font is variable ('fvar' present), but no axis values were supplied",
                    code="INSTANCING_AXES_MISSING",
                )
            instanced, inst_changes = instantiate_static(working, spec.axes)
            working.close()
            working = instanced
            working.recalcTimestamp = False
            steps.append(StepRecord(operation="instancing", changes=tuple(inst_changes)))
        else:
            if spec.axes is not None:
                raise BuildError(
                    "Axis values were supplied, but the source font is static (no 'fvar' table)",
                    code="INSTANCING_NOT_VARIABLE",
                )
            steps.append(
                StepRecord(operation="instancing", changes=("skipped: source font is static",))
            )

    if "subsetting" in ops:
        if spec.keep_scripts is not None:
            subsetted, sub_changes = subset_scripts(
                working, spec.keep_scripts, codepoint_set=cp_set
            )
            working.close()
            working = subsetted
            working.recalcTimestamp = False
            steps.append(StepRecord(operation="subsetting", changes=tuple(sub_changes)))
        else:
            steps.append(
                StepRecord(operation="subsetting", changes=("skipped: keep_scripts not set",))
            )

    if "renaming" in ops:
        rename_changes = apply_name_plan(working, name_plan)
        steps.append(StepRecord(operation="renaming", changes=tuple(rename_changes)))

    # Serialize and reload so output validation sees the exact bytes that will be exported.
    out_bytes = serialize_font(working)
    out_sha = sha256_hex(out_bytes)
    reloaded = _reload_bytes(out_bytes)
    try:
        output_validation = _validate_font_gates(
            reloaded, path="<output>", font_index=None, codepoint_set=cp_set
        )
        if not output_validation.is_valid:
            summary = "; ".join(f"{i.code}: {i.message}" for i in output_validation.errors)
            raise BuildError(
                f"Processed font failed output validation: {summary}",
                code="PIPELINE_OUTPUT_INVALID",
            )
        glyph_count = len(reloaded.getGlyphOrder())
    finally:
        reloaded.close()

    report = ProcessReport(
        source_path=source_path,
        source_sha256=source_sha256,
        operations=ops,
        steps=tuple(steps),
        license=rfn_result.to_dict(),
        names=name_plan.to_dict(),
        source_validation=source_validation,
        output_validation=output_validation,
        output_sha256=out_sha,
        output_glyph_count=glyph_count,
        tool_versions={
            "khmerfonts": __version__,
            "fonttools": fontTools.__version__,
            "python": platform.python_version(),
        },
    )
    logger.info(
        "Processed '%s' -> '%s' (%s) sha256=%s",
        source_path,
        name_plan.full_name,
        name_plan.postscript_name,
        out_sha[:12],
    )
    return ProcessResult(font=working, font_bytes=out_bytes, report=report)


def run_family_pipeline(
    source_path: str | Path,
    specs: Sequence[ProcessSpec],
    *,
    operations: Sequence[str] = DEFAULT_OPERATIONS,
    codepoint_set: KhmerCodepointSet | None = None,
) -> list[ProcessResult]:
    """Process every style of one family, verifying their names do not collide."""
    if not specs:
        raise BuildError("At least one ProcessSpec is required", code="PIPELINE_EMPTY")
    source_font = load_font(source_path, font_number=specs[0].font_number)
    try:
        plans = [
            plan_names(
                source_font,
                s.family_name,
                s.style_name,
                postscript_family=s.postscript_family,
            )
            for s in specs
        ]
        ensure_distinct_styles(plans)
    finally:
        source_font.close()

    return [
        run_pipeline(
            source_path,
            s,
            operations=operations,
            codepoint_set=codepoint_set,
        )
        for s in specs
    ]


def _reload_bytes(data: bytes) -> TTFont:
    import io

    try:
        font = TTFont(io.BytesIO(data), lazy=False)
        font.recalcTimestamp = False
        for tag in list(font.keys()):
            if tag != "GlyphOrder":
                _ = font[tag]
        return font
    except Exception as exc:
        raise BuildError(
            f"Processed font bytes could not be reloaded: {exc}",
            code="PIPELINE_OUTPUT_CORRUPT",
            detail=str(exc),
        ) from exc
