"""End-to-end font build orchestration (architecture.md, sections 7.7 & 8)."""

from __future__ import annotations

import platform
from collections.abc import Collection, Sequence
from pathlib import Path

import fontTools

from khmerfonts import __version__
from khmerfonts.errors import ConfigError, KhmerFontsError
from khmerfonts.fontengine import analyze_font
from khmerfonts.fontengine.export import validate_and_export_font, write_json_atomic
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.fontengine.process.pipeline import (
    DEFAULT_OPERATIONS,
    ProcessResult,
    run_family_pipeline,
    run_pipeline,
    validate_operations,
)
from khmerfonts.fontengine.shaping import (
    CORPUS_FILE_PATH,
    ShapingCorpus,
    compare_shaping,
    load_shaping_corpus,
    uharfbuzz_version,
)
from khmerfonts.logging_setup import get_logger
from khmerfonts.model import (
    BuildArtifact,
    BuildReport,
    Config,
    FontInfo,
    InstanceConfig,
    ProcessSpec,
    ShapingReport,
)
from khmerfonts.unicodedata_khmer import KhmerCodepointSet

logger = get_logger(__name__)

BUILD_REPORT_FILENAME = "build-report.json"


def _tool_versions() -> dict[str, str]:
    try:
        hb_ver = uharfbuzz_version()
    except KhmerFontsError:
        hb_ver = "unavailable"
    return {
        "khmerfonts": __version__,
        "fonttools": fontTools.__version__,
        "uharfbuzz": hb_ver,
        "python": platform.python_version(),
    }


def _resolve_corpus(corpus: str | Path | ShapingCorpus) -> ShapingCorpus:
    if isinstance(corpus, ShapingCorpus):
        return corpus
    if isinstance(corpus, str) and corpus == "khmer-basic":
        return load_shaping_corpus(CORPUS_FILE_PATH)
    return load_shaping_corpus(Path(corpus))


def _resolve_specs(
    *,
    family_name: str,
    style_name: str,
    instances: Sequence[InstanceConfig],
    keep_scripts: Sequence[str] | None,
    license_files: Sequence[Path],
    reserved_family_names: Collection[str],
    postscript_family: str | None,
    font_number: int | None,
) -> list[ProcessSpec]:
    retained = tuple(keep_scripts) if keep_scripts is not None else None
    rfn_set = frozenset(reserved_family_names)
    lic_tuple = tuple(Path(p) for p in license_files)

    if instances:
        return [
            ProcessSpec(
                family_name=family_name,
                style_name=inst.name,
                axes=dict(inst.axes),
                keep_scripts=retained,
                license_files=lic_tuple,
                reserved_family_names=rfn_set,
                postscript_family=postscript_family,
                font_number=font_number,
            )
            for inst in instances
        ]

    return [
        ProcessSpec(
            family_name=family_name,
            style_name=style_name,
            axes=None,
            keep_scripts=retained,
            license_files=lic_tuple,
            reserved_family_names=rfn_set,
            postscript_family=postscript_family,
            font_number=font_number,
        )
    ]


def _rollback_exported(paths: Sequence[Path]) -> None:
    for path in paths:
        try:
            if path.exists():
                path.unlink()
        except OSError as exc:
            logger.warning("Failed to remove partial artifact %s: %s", path, exc)


def build_font(
    source_path: str | Path,
    output_dir: str | Path,
    family_name: str,
    *,
    instances: Sequence[InstanceConfig] = (),
    keep_scripts: Sequence[str] | None = None,
    corpus: str | Path | ShapingCorpus = "khmer-basic",
    license_files: Sequence[Path] = (),
    operations: Sequence[str] = DEFAULT_OPERATIONS,
    style_name: str = "Regular",
    postscript_family: str | None = None,
    reserved_family_names: Collection[str] = (),
    font_number: int | None = None,
    codepoint_set: KhmerCodepointSet | None = None,
    write_report: bool = True,
) -> BuildReport:
    """Run full build: validate source, process, shape-verify, and export atomically."""
    ops = validate_operations(operations)
    src = Path(source_path)
    out_dir = Path(output_dir)
    report_path = out_dir / BUILD_REPORT_FILENAME

    source_sha = file_sha256(src) if src.is_file() else ""
    source_info: FontInfo | None = None
    exported_paths: list[Path] = []
    artifacts: list[BuildArtifact] = []
    process_results: list[ProcessResult] = []

    try:
        corpus_obj = _resolve_corpus(corpus)
        # Ensure uharfbuzz is available before building any artifacts (ADR-007).
        uharfbuzz_version()

        inspection = analyze_font(
            src, font_number=font_number, codepoint_set=codepoint_set
        )
        source_info = inspection.font_info

        specs = _resolve_specs(
            family_name=family_name,
            style_name=style_name,
            instances=instances,
            keep_scripts=keep_scripts,
            license_files=license_files,
            reserved_family_names=reserved_family_names,
            postscript_family=postscript_family,
            font_number=font_number,
        )

        if len(specs) > 1:
            process_results = run_family_pipeline(
                src, specs, operations=ops, codepoint_set=codepoint_set
            )
        else:
            process_results = [
                run_pipeline(
                    src, specs[0], operations=ops, codepoint_set=codepoint_set
                )
            ]

        ext = src.suffix.lower() or ".ttf"
        for spec, proc_res in zip(specs, process_results):
            ps_name = proc_res.report.names["nameID6_postscript"]
            target_path = out_dir / f"{ps_name}{ext}"

            def _verify_shaping(
                tmp_font: Path,
                bound_spec: ProcessSpec = spec,
            ) -> ShapingReport:
                return compare_shaping(
                    src,
                    tmp_font,
                    corpus=corpus_obj,
                    source_variations=bound_spec.axes,
                    keep_scripts=bound_spec.keep_scripts,
                    strict=True,
                )

            exported = validate_and_export_font(
                proc_res.font_bytes,
                target_path,
                source_path=src,
                codepoint_set=codepoint_set,
                shaping_check=_verify_shaping,
            )
            exported_paths.append(exported.output_path)
            assert exported.shaping is not None
            artifacts.append(
                BuildArtifact(
                    style=spec.style_name,
                    output_path=str(exported.output_path),
                    output_sha256=exported.output_sha256,
                    font_info=exported.font_info,
                    process=proc_res.report,
                    shaping=exported.shaping,
                )
            )

        report = BuildReport(
            status="ok",
            source_path=str(src),
            source_sha256=source_sha,
            source_info=source_info,
            family_name=family_name,
            output_directory=str(out_dir),
            operations=ops,
            artifacts=tuple(artifacts),
            report_path=str(report_path),
            tool_versions=_tool_versions(),
            error=None,
        )
        if write_report:
            write_json_atomic(report.to_dict(), report_path)
        return report

    except KhmerFontsError as exc:
        _rollback_exported(exported_paths)
        if write_report:
            failed_report = BuildReport(
                status="failed",
                source_path=str(src),
                source_sha256=source_sha,
                source_info=source_info,
                family_name=family_name,
                output_directory=str(out_dir),
                operations=ops,
                artifacts=(),
                report_path=str(report_path),
                tool_versions=_tool_versions(),
                error={
                    "code": exc.code,
                    "message": exc.message,
                    "detail": exc.detail,
                },
            )
            try:
                write_json_atomic(failed_report.to_dict(), report_path)
            except KhmerFontsError as report_exc:
                logger.warning("Could not write failed build report: %s", report_exc)
        raise
    finally:
        for proc_res in process_results:
            try:
                proc_res.font.close()
            except Exception:
                pass


def build_from_config(
    config: Config,
    *,
    output_dir: str | Path | None = None,
    subset: bool = False,
    license_files: Sequence[Path] = (),
    operations: Sequence[str] = DEFAULT_OPERATIONS,
    reserved_family_names: Collection[str] = (),
    font_number: int | None = None,
    corpus: str | Path | ShapingCorpus | None = None,
    write_report: bool = True,
) -> BuildReport:
    """Execute a build from a validated :class:`~khmerfonts.model.Config`."""
    if not config.source:
        raise ConfigError(
            "Configuration is missing required 'source' font path",
            code="CONFIG_MISSING_KEY",
            detail="$.source",
        )
    if not config.family_name:
        raise ConfigError(
            "Configuration is missing required 'familyName'",
            code="CONFIG_MISSING_KEY",
            detail="$.familyName",
        )

    target_dir = Path(output_dir) if output_dir is not None else Path(config.output_directory)
    keep_scripts = config.keep_scripts if subset else None
    active_corpus: str | Path | ShapingCorpus = (
        corpus if corpus is not None else config.verification.corpus
    )

    return build_font(
        source_path=config.source,
        output_dir=target_dir,
        family_name=config.family_name,
        instances=config.instances,
        keep_scripts=keep_scripts,
        corpus=active_corpus,
        license_files=license_files,
        operations=operations,
        reserved_family_names=reserved_family_names,
        font_number=font_number,
        write_report=write_report,
    )
