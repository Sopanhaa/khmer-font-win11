"""Pure Python font inspection and validation modules."""

from __future__ import annotations

from pathlib import Path

from khmerfonts.fontengine.coverage import inspect_coverage
from khmerfonts.fontengine.inspect import inspect_font
from khmerfonts.fontengine.layout import inspect_layout
from khmerfonts.fontengine.load import load_font
from khmerfonts.model import InspectionReport, ValidationReport
from khmerfonts.unicodedata_khmer import KhmerCodepointSet

__all__ = [
    "analyze_font",
    "inspect_coverage",
    "inspect_font",
    "inspect_layout",
    "load_font",
]


def analyze_font(
    path: str | Path,
    *,
    font_number: int | None = None,
    codepoint_set: KhmerCodepointSet | None = None,
) -> InspectionReport:
    """Run steps 1-4 (load, metadata, coverage, layout) on a font file."""
    font = load_font(path, font_number=font_number)
    try:
        font_info, struct_report = inspect_font(
            font, path=path, font_index=font_number
        )
        coverage, cov_report = inspect_coverage(font, codepoint_set=codepoint_set)
        layout, layout_report = inspect_layout(font)
    finally:
        font.close()

    combined = ValidationReport()
    combined.extend(struct_report)
    combined.extend(cov_report)
    combined.extend(layout_report)

    return InspectionReport(
        font_info=font_info,
        coverage=coverage,
        layout=layout,
        validation=combined,
    )
