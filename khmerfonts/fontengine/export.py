"""Step 7: Atomic validation and export of built font files and JSON reports."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from khmerfonts.errors import BuildError
from khmerfonts.fontengine.coverage import inspect_coverage
from khmerfonts.fontengine.inspect import inspect_font
from khmerfonts.fontengine.layout import inspect_layout
from khmerfonts.fontengine.load import load_font
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.logging_setup import get_logger
from khmerfonts.model import FontInfo, ShapingReport, ValidationReport
from khmerfonts.unicodedata_khmer import KhmerCodepointSet

logger = get_logger(__name__)


@dataclass(frozen=True)
class ExportResult:
    """Verified exported font file metadata."""

    output_path: Path
    output_sha256: str
    font_info: FontInfo
    validation: ValidationReport
    shaping: ShapingReport | None


def _ensure_safe_output_path(target: Path, source_path: str | Path | None) -> None:
    resolved_target = target.resolve()
    if source_path is not None:
        resolved_source = Path(source_path).resolve()
        if resolved_target == resolved_source:
            raise BuildError(
                f"Refusing to overwrite source font file: {resolved_target}",
                code="EXPORT_OVERWRITE_SOURCE",
                detail=str(resolved_target),
            )

    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if windir:
        win_fonts = (Path(windir) / "Fonts").resolve()
        if resolved_target == win_fonts or win_fonts in resolved_target.parents:
            raise BuildError(
                f"Refusing to export into protected Windows Fonts directory: {resolved_target}",
                code="EXPORT_FORBIDDEN_PATH",
                detail=str(resolved_target),
            )


def _cleanup_file(path: Path | None) -> None:
    if path is None:
        return
    try:
        if path.exists():
            path.unlink()
    except OSError as exc:
        logger.warning("Failed to remove temporary file %s: %s", path, exc)


def validate_and_export_font(
    font_bytes: bytes,
    output_path: str | Path,
    *,
    source_path: str | Path | None = None,
    codepoint_set: KhmerCodepointSet | None = None,
    shaping_check: Callable[[Path], ShapingReport] | None = None,
) -> ExportResult:
    """Write ``font_bytes`` to a temp file, validate & shape-check it, then atomically move."""
    target = Path(output_path)
    _ensure_safe_output_path(target, source_path)

    output_dir = target.parent
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise BuildError(
            f"Cannot create output directory '{output_dir}': {exc}",
            code="EXPORT_DIR_NOT_WRITABLE",
            detail=str(output_dir),
        ) from exc

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=output_dir,
            prefix=f".{target.stem}.tmp.",
            suffix=target.suffix,
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(font_bytes)
            handle.flush()

        reloaded = load_font(tmp_path)
        try:
            font_info, struct_report = inspect_font(reloaded, path=target)
            _, cov_report = inspect_coverage(reloaded, codepoint_set=codepoint_set)
            _, layout_report = inspect_layout(reloaded)
        finally:
            reloaded.close()

        validation = ValidationReport()
        validation.extend(struct_report)
        validation.extend(cov_report)
        validation.extend(layout_report)
        if not validation.is_valid:
            summary = "; ".join(f"{i.code}: {i.message}" for i in validation.errors)
            raise BuildError(
                f"Exported font failed reload validation: {summary}",
                code="EXPORT_VALIDATION_FAILED",
                detail=str(target),
            )

        shaping_report: ShapingReport | None = None
        if shaping_check is not None:
            shaping_report = shaping_check(tmp_path)

        output_sha256 = file_sha256(tmp_path)
        os.replace(tmp_path, target)
        tmp_path = None

        logger.info("Exported %s (sha256=%s)", target, output_sha256[:12])
        return ExportResult(
            output_path=target,
            output_sha256=output_sha256,
            font_info=font_info,
            validation=validation,
            shaping=shaping_report,
        )
    except OSError as exc:
        _cleanup_file(tmp_path)
        raise BuildError(
            f"Failed to write output font '{target}': {exc}",
            code="EXPORT_WRITE_ERROR",
            detail=str(target),
        ) from exc
    except Exception:
        _cleanup_file(tmp_path)
        raise


def write_json_atomic(payload: Mapping[str, Any], output_path: str | Path) -> Path:
    """Atomically write a JSON report file."""
    target = Path(output_path)
    output_dir = target.parent
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise BuildError(
            f"Cannot create report directory '{output_dir}': {exc}",
            code="EXPORT_DIR_NOT_WRITABLE",
            detail=str(output_dir),
        ) from exc

    tmp_path: Path | None = None
    try:
        text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output_dir,
            prefix=f".{target.stem}.",
            suffix=".json.tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(text)
            handle.flush()
        os.replace(tmp_path, target)
        tmp_path = None
        return target
    except OSError as exc:
        _cleanup_file(tmp_path)
        raise BuildError(
            f"Failed to write report '{target}': {exc}",
            code="EXPORT_WRITE_ERROR",
            detail=str(target),
        ) from exc
    except Exception:
        _cleanup_file(tmp_path)
        raise
