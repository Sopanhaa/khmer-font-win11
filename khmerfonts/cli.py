"""Command-line interface for khmerfonts (read-only inspect and validate)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import NoReturn, TextIO

from khmerfonts import __version__
from khmerfonts.config import load_config
from khmerfonts.errors import KhmerFontsError, ValidationError
from khmerfonts.fontengine import analyze_font
from khmerfonts.logging_setup import get_logger, setup_logging
from khmerfonts.model import InspectionReport

logger = get_logger(__name__)

EXIT_SUCCESS = 0
EXIT_INVALID_ARG_OR_CONFIG = 1
EXIT_VALIDATION_FAILED = 2


class _KhmerArgumentParser(argparse.ArgumentParser):
    """ArgumentParser returning exit code 1 on CLI syntax errors per architecture."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_INVALID_ARG_OR_CONFIG, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = _KhmerArgumentParser(
        prog="khmerfonts",
        description="Inspect and validate Khmer OpenType fonts (read-only).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        help="Logging verbosity sent to stderr (default: WARNING).",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Optional profile JSON configuration file to validate.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    for cmd_name, help_text in (
        ("inspect", "Show font metadata, Khmer coverage, and OpenType layout summary."),
        ("validate", "Run structural, coverage, and layout validation gates."),
    ):
        sub = subparsers.add_parser(cmd_name, help=help_text)
        sub.add_argument("font_path", help="Path to a .ttf or .otf font file.")
        sub.add_argument(
            "--font-number",
            type=int,
            default=None,
            help="0-based font index when inspecting a .ttc/.otc collection.",
        )
        sub.add_argument(
            "--json",
            action="store_true",
            dest="as_json",
            help="Emit structured JSON output to stdout.",
        )

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """CLI entry point returning an architecture-defined exit code."""
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    setup_logging(level=args.log_level)

    try:
        if args.config is not None:
            load_config(args.config)

        report = analyze_font(args.font_path, font_number=args.font_number)

        if args.command == "inspect":
            _emit_output(report, as_json=args.as_json, stream=out)
            return EXIT_SUCCESS

        if args.command == "validate":
            _emit_output(report, as_json=args.as_json, stream=out)
            if not report.validation.is_valid:
                raise ValidationError(
                    f"Font validation failed with {len(report.validation.errors)} error(s)",
                    code="VALIDATION_FAILED",
                    detail=args.font_path,
                )
            return EXIT_SUCCESS

        return EXIT_INVALID_ARG_OR_CONFIG

    except ValidationError as exc:
        logger.debug("Validation error: %s", exc)
        if not args.as_json:
            print(f"ERROR: {exc}", file=err)
        return exc.exit_code
    except KhmerFontsError as exc:
        logger.debug("Application error: %s", exc)
        if args.as_json:
            payload = {
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "detail": exc.detail,
                }
            }
            print(json.dumps(payload, indent=2), file=out)
        else:
            print(f"ERROR: {exc}", file=err)
        return exc.exit_code


def _emit_output(report: InspectionReport, *, as_json: bool, stream: TextIO) -> None:
    if as_json:
        print(json.dumps(report.to_dict(), indent=2), file=stream)
        return
    print(_format_text_report(report), file=stream)


def _format_text_report(report: InspectionReport) -> str:
    info = report.font_info
    cov = report.coverage
    layout = report.layout
    val = report.validation

    lines: list[str] = [
        f"Font: {info.path}",
        f"Family: {info.names.get('family', '<unknown>')} ({info.names.get('subfamily', '<unknown>')})",
        f"Format: {info.outline_format} | UPM: {info.units_per_em} | Glyphs: {info.glyph_count} | Variable: {info.is_variable}",
        f"Tables ({len(info.tables)}): {', '.join(info.tables)}",
    ]
    if info.axes:
        axes_str = ", ".join(
            f"{a.tag} [{a.min_value:g}..{a.default_value:g}..{a.max_value:g}]"
            for a in info.axes
        )
        lines.append(f"Axes: {axes_str}")

    lines.extend(
        [
            "",
            "Khmer Coverage:",
            f"  Khmer block (U+1780..U+17FF): {cov.khmer_block_present_count}/114",
            f"  Khmer Symbols (U+19E0..U+19FF): {cov.khmer_symbols_present_count}/32",
            f"  Required:    {len(cov.required.present)}/{cov.required.expected_count} "
            f"(missing: {len(cov.required.missing)}, notdef: {len(cov.required.notdef_mapped)})",
            f"  Recommended: {len(cov.recommended.present)}/{cov.recommended.expected_count} "
            f"(missing: {len(cov.recommended.missing)})",
            f"  Optional:    {len(cov.optional.present)}/{cov.optional.expected_count} "
            f"(missing: {len(cov.optional.missing)})",
            "",
            "OpenType Layout:",
            f"  GSUB: {'present' if layout.gsub.present else 'missing'} | "
            f"scripts: {', '.join(sorted(layout.gsub.scripts)) or '<none>'} | "
            f"features: {', '.join(layout.gsub.features) or '<none>'}",
            f"  GPOS: {'present' if layout.gpos.present else 'missing'} | "
            f"scripts: {', '.join(sorted(layout.gpos.scripts)) or '<none>'} | "
            f"features: {', '.join(layout.gpos.features) or '<none>'}",
            f"  GDEF: {'present' if layout.gdef.present else 'missing'} | "
            f"classes: {layout.gdef.glyph_class_counts or '{}'}",
            "",
            f"Validation: {'PASS' if val.is_valid else 'FAIL'} "
            f"(errors={len(val.errors)}, warnings={len(val.warnings)}, info={len(val.infos)})",
        ]
    )

    for issue in val.issues:
        detail = f" ({issue.detail})" if issue.detail else ""
        lines.append(
            f"  [{issue.severity.upper()}] {issue.code}: {issue.message}{detail}"
        )

    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
