"""Command-line interface for khmerfonts (read-only inspect and validate)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn, TextIO

from khmerfonts import __version__
from khmerfonts.config import load_config
from khmerfonts.errors import KhmerFontsError, ValidationError
from khmerfonts.fontengine import analyze_font
from khmerfonts.fontengine.build import build_from_config
from khmerfonts.logging_setup import get_logger, setup_logging
from khmerfonts.model import (
    BackupManifest,
    BuildReport,
    InspectionReport,
    OperationResult,
    SystemStatusReport,
)
from khmerfonts.system.backup import create_backup
from khmerfonts.system.compatibility import get_system_status
from khmerfonts.system.operations import (
    install_font_direct,
    install_from_build_report,
    remove_installed_font,
)
from khmerfonts.system.restore import restore_backup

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

    build_sub = subparsers.add_parser(
        "build",
        help="Build, shape-verify, and export Khmer fonts from a JSON profile.",
    )
    build_sub.add_argument("profile_path", help="Path to a build profile JSON file.")
    build_sub.add_argument(
        "--output-dir",
        default=None,
        help="Override outputDirectory from the profile.",
    )
    build_sub.add_argument(
        "--subset",
        action="store_true",
        help="Enable optional script subsetting using profile keepScripts.",
    )
    build_sub.add_argument(
        "--license",
        action="append",
        default=[],
        help="Accompanying licence file(s) for RFN verification.",
    )
    build_sub.add_argument(
        "--font-number",
        type=int,
        default=None,
        help="0-based font index when building from a .ttc/.otc collection.",
    )
    build_sub.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output to stdout.",
    )

    status_sub = subparsers.add_parser(
        "status",
        help="Show Windows font environment, Khmer font inventory, and compatibility status.",
    )
    status_sub.add_argument(
        "--family",
        default=None,
        help="Optional target family name to check for HKLM/HKCU collisions.",
    )
    status_sub.add_argument(
        "--no-metadata",
        action="store_true",
        help="Skip reading font name tables from disk during inventory.",
    )
    status_sub.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output to stdout.",
    )

    install_sub = subparsers.add_parser(
        "install",
        help="Plan or install fonts from a build-report.json OR directly from a .ttf/.otf source font.",
    )
    install_sub.add_argument(
        "build_report_path",
        help="Path to build-report.json or directly to a .ttf/.otf font file (1-command build + install).",
    )
    install_sub.add_argument(
        "--family",
        default=None,
        help="Target family name when installing directly from a .ttf/.otf font (auto-generated if omitted).",
    )
    install_sub.add_argument(
        "--output-dir",
        default=None,
        help="Optional build output directory when installing directly from a .ttf/.otf font.",
    )
    install_sub.add_argument(
        "--license",
        action="append",
        default=[],
        help="Accompanying licence file(s) for RFN verification (auto-detects sibling OFL.txt if omitted).",
    )
    install_sub.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned changes without installing (default unless --yes is given).",
    )
    install_sub.add_argument(
        "--yes",
        action="store_true",
        help="Confirm and execute installation.",
    )
    install_sub.add_argument(
        "--scope",
        choices=("user", "machine"),
        default="user",
        help="Installation scope: 'user' (default, HKCU) or 'machine' (all-users, requires elevation, ADR-014).",
    )
    install_sub.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output to stdout.",
    )

    remove_sub = subparsers.add_parser(
        "remove",
        help="Plan or remove a per-user font previously installed by khmerfonts.",
    )
    remove_sub.add_argument(
        "family_or_file",
        help="Family name, registry value name, or filename recorded in the manifest.",
    )
    remove_sub.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned changes without removing (default unless --yes is given).",
    )
    remove_sub.add_argument(
        "--yes",
        action="store_true",
        help="Confirm and execute removal.",
    )
    remove_sub.add_argument(
        "--scope",
        choices=("user", "machine"),
        default="user",
        help="Removal scope: 'user' (default, HKCU) or 'machine' (all-users, requires elevation, ADR-014).",
    )
    remove_sub.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output to stdout.",
    )

    backup_sub = subparsers.add_parser(
        "backup",
        help="Back up managed per-user fonts without modifying system state.",
    )
    backup_sub.add_argument(
        "--family",
        default=None,
        help="Optional family name or filename to back up (defaults to all managed fonts).",
    )
    backup_sub.add_argument(
        "--backup-id",
        default=None,
        help="Optional backup folder identifier.",
    )
    backup_sub.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output to stdout.",
    )

    restore_sub = subparsers.add_parser(
        "restore",
        help="Plan or restore per-user fonts from a verified backup directory.",
    )
    restore_sub.add_argument(
        "backup_path",
        help="Path to a backup directory or its manifest.json.",
    )
    restore_sub.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned changes without restoring (default unless --yes is given).",
    )
    restore_sub.add_argument(
        "--yes",
        action="store_true",
        help="Confirm and execute per-user restore.",
    )
    restore_sub.add_argument(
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
        if args.command == "status":
            status_report = get_system_status(
                family_name=args.family,
                read_metadata=not args.no_metadata,
            )
            if args.as_json:
                print(json.dumps(status_report.to_dict(), indent=2), file=out)
            else:
                print(_format_status_report(status_report), file=out)
            return EXIT_SUCCESS

        if args.command == "install":
            dry_run = bool(args.dry_run or not args.yes)
            target_path = Path(args.build_report_path)
            if target_path.suffix.lower() in (".ttf", ".otf"):
                op_result = install_font_direct(
                    target_path,
                    family_name=args.family,
                    output_dir=args.output_dir,
                    license_files=args.license,
                    dry_run=dry_run,
                    confirmed=bool(args.yes and not dry_run),
                    scope=args.scope,
                )
            else:
                op_result = install_from_build_report(
                    target_path,
                    dry_run=dry_run,
                    confirmed=bool(args.yes and not dry_run),
                    scope=args.scope,
                )
            if args.as_json:
                print(json.dumps(op_result.to_dict(), indent=2), file=out)
            else:
                print(_format_operation_result(op_result), file=out)
            return EXIT_SUCCESS

        if args.command == "remove":
            dry_run = bool(args.dry_run or not args.yes)
            op_result = remove_installed_font(
                args.family_or_file,
                dry_run=dry_run,
                confirmed=bool(args.yes and not dry_run),
                scope=args.scope,
            )
            if args.as_json:
                print(json.dumps(op_result.to_dict(), indent=2), file=out)
            else:
                print(_format_operation_result(op_result), file=out)
            return EXIT_SUCCESS

        if args.command == "backup":
            bkp_manifest = create_backup(
                args.family,
                backup_id=args.backup_id,
            )
            if args.as_json:
                print(json.dumps(bkp_manifest.to_dict(), indent=2), file=out)
            else:
                print(_format_backup_manifest(bkp_manifest), file=out)
            return EXIT_SUCCESS

        if args.command == "restore":
            dry_run = bool(args.dry_run or not args.yes)
            op_result = restore_backup(
                args.backup_path,
                dry_run=dry_run,
                confirmed=bool(args.yes and not dry_run),
            )
            if args.as_json:
                print(json.dumps(op_result.to_dict(), indent=2), file=out)
            else:
                print(_format_operation_result(op_result), file=out)
            return EXIT_SUCCESS

        if args.command == "build":
            cfg = load_config(args.profile_path)
            build_report = build_from_config(
                cfg,
                output_dir=args.output_dir,
                subset=args.subset,
                license_files=tuple(Path(p) for p in args.license),
                font_number=args.font_number,
            )
            if args.as_json:
                print(json.dumps(build_report.to_dict(), indent=2), file=out)
            else:
                print(_format_build_report(build_report), file=out)
            return EXIT_SUCCESS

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


def _format_build_report(report: BuildReport) -> str:
    lines: list[str] = [
        f"Build Status: {report.status.upper()}",
        f"Source: {report.source_path} (sha256={report.source_sha256[:12]})",
        f"Family: {report.family_name}",
        f"Output Directory: {report.output_directory}",
        f"Operations: {', '.join(report.operations)}",
        f"Artifacts ({len(report.artifacts)}):",
    ]
    for art in report.artifacts:
        lines.append(
            f"  - {art.style}: {art.output_path} "
            f"(sha256={art.output_sha256[:12]}, "
            f"shaping={art.shaping.passed_cases}/{art.shaping.total_cases})"
        )
    lines.append(f"Report: {report.report_path}")
    return "\n".join(lines)


def _format_status_report(report: SystemStatusReport) -> str:
    env = report.environment
    inv = report.inventory
    compat = report.compatibility

    lines: list[str] = [
        f"OS: {env.os_name or 'Windows'} {env.display_version} (build {env.build_number})",
        f"PowerShell: {env.powershell_version} (ExecutionPolicy: {env.execution_policy}, Elevated: {env.is_elevated})",
        f"System Fonts Dir: {inv.system_font_dir} ({len(inv.system_font_files)} files)",
        f"User Fonts Dir:   {inv.user_font_dir} ({len(inv.user_font_files)} files, exists={env.user_fonts_dir_exists})",
        f"Registrations:    {len(inv.registrations)} total, {len(inv.khmer_fonts)} Khmer-related",
    ]
    if inv.khmer_fonts:
        lines.append("Khmer Fonts:")
        for rec in inv.khmer_fonts:
            lines.append(
                f"  - [{rec.scope}] {rec.registry_name} -> {rec.file_path} (exists={rec.file_exists})"
            )
    if inv.duplicate_families:
        lines.append(f"Duplicate Families ({len(inv.duplicate_families)}):")
        for fam, entries in inv.duplicate_families.items():
            lines.append(f"  - {fam}: {', '.join(entries)}")

    lines.append(
        f"Compatibility: {'OK' if compat.compatible else 'BLOCKED'} "
        f"({len(compat.findings)} finding(s))"
    )
    for finding in compat.findings:
        tag = "BLOCKING" if finding.blocking else "WARNING"
        lines.append(f"  [{tag}] {finding.code}: {finding.message}")

    return "\n".join(lines)


def _format_operation_result(result: OperationResult) -> str:
    lines: list[str] = [
        f"Operation: {result.operation} | Status: {result.status} | Dry-Run: {result.dry_run}",
        f"Planned Changes ({len(result.planned_changes)}):",
    ]
    for item in result.planned_changes:
        lines.append(f"  - {item}")
    if result.completed_changes:
        lines.append(f"Completed Changes ({len(result.completed_changes)}):")
        for item in result.completed_changes:
            lines.append(f"  - {item}")
    if result.issues:
        lines.append("Issues:")
        for issue in result.issues:
            lines.append(f"  - {issue}")
    if result.journal_entry is not None:
        lines.append(
            f"Journal: {result.journal_entry.operation_id} ({result.journal_entry.state})"
        )
    return "\n".join(lines)


def _format_backup_manifest(manifest: BackupManifest) -> str:
    lines: list[str] = [
        f"Backup ID: {manifest.backup_id}",
        f"Directory: {manifest.backup_dir}",
        f"Created:   {manifest.created_at}",
        f"Entries ({len(manifest.entries)}):",
    ]
    for entry in manifest.entries:
        lines.append(
            f"  - {entry.family} ({entry.style}): {entry.backup_file} "
            f"(sha256={entry.sha256[:12]})"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
