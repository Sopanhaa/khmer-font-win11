"""Task 3.6: font processing pipeline (instancing, optional subsetting, renaming, RFN guard)."""

from __future__ import annotations

from khmerfonts.fontengine.process.pipeline import (
    ALLOWED_OPERATIONS,
    DEFAULT_OPERATIONS,
    ProcessResult,
    run_family_pipeline,
    run_pipeline,
    run_pipeline_on_font,
    validate_operations,
)

__all__ = [
    "ALLOWED_OPERATIONS",
    "DEFAULT_OPERATIONS",
    "ProcessResult",
    "run_family_pipeline",
    "run_pipeline",
    "run_pipeline_on_font",
    "validate_operations",
]
