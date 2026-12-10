"""Per-user font installation and removal orchestration (architecture.md, sections 9.2–9.3)."""

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from khmerfonts.errors import ConfigError, RollbackRequiredError, SystemOperationError
from khmerfonts.fontengine import analyze_font
from khmerfonts.fontengine.build import build_font
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.logging_setup import get_logger
from khmerfonts.model import InstanceConfig, JournalEntry, ManifestEntry, OperationResult
from khmerfonts.psbridge import CommandRunner, invoke_powershell
from khmerfonts.system.compatibility import check_compatibility
from khmerfonts.system.manifest import (
    add_manifest_entry,
    find_manifest_entries,
    load_manifest,
    pending_journal_entries,
    remove_manifest_entry,
    state_dir_for_scope,
    upsert_journal_entry,
)

logger = get_logger(__name__)

HKCU_FONTS_SUBKEY = r"Software\Microsoft\Windows NT\CurrentVersion\Fonts"
HKLM_FONTS_SUBKEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"

_PROTECTED_WINDOWS_FAMILIES: frozenset[str] = frozenset(
    {
        "leelawadee ui",
        "leelawadee",
        "khmer ui",
        "daunpenh",
        "moolboran",
        "segoe ui",
        "segoe ui variable",
        "arial",
        "tahoma",
        "times new roman",
        "calibri",
        "cambria",
        "consolas",
        "courier new",
        "verdana",
        "marlett",
    }
)

_PROTECTED_WINDOWS_FILE_STEMS: frozenset[str] = frozenset(
    {
        "leelawui",
        "leela",
        "khmerui",
        "daunpenh",
        "moolbor",
        "segoeui",
        "arial",
        "tahoma",
        "times",
        "calibri",
        "marlett",
    }
)


def _assert_not_protected_system_font(family_name: str, filename: str) -> None:
    clean_family = family_name.strip().casefold()
    for protected in _PROTECTED_WINDOWS_FAMILIES:
        if clean_family == protected or clean_family.startswith(f"{protected} "):
            raise SystemOperationError(
                f"Refusing to install or remove protected Windows system font family '{family_name}'",
                code="SYSTEM_FONT_PROTECTED",
                detail=family_name,
            )
    stem = Path(filename).stem.casefold()
    for protected_stem in _PROTECTED_WINDOWS_FILE_STEMS:
        if stem == protected_stem or stem.startswith(protected_stem):
            raise SystemOperationError(
                f"Refusing to install or remove protected Windows system font file '{filename}'",
                code="SYSTEM_FONT_PROTECTED",
                detail=filename,
            )


def _default_machine_fonts_dir() -> str:
    windir = os.environ.get("WINDIR") or r"C:\Windows"
    return str(Path(windir) / "Fonts")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_no_pending_journal(state_dir: Path | None) -> None:
    pending = pending_journal_entries(state_dir)
    if pending:
        first = pending[0]
        raise RollbackRequiredError(
            f"An interrupted or unresolved '{first.operation}' operation "
            f"({first.operation_id}, state={first.state}) must be resolved before making changes",
            code="INTERRUPTED_OPERATION_PENDING",
            detail=first.operation_id,
        )


def _registry_value_name(full_name: str, file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    fmt = "OpenType" if suffix == ".otf" else "TrueType"
    return f"{full_name} ({fmt})"


def _load_and_validate_build_report(report_path: Path) -> dict[str, Any]:
    if not report_path.is_file():
        raise ConfigError(
            f"Build report not found: {report_path}",
            code="BUILD_REPORT_NOT_FOUND",
            detail=str(report_path),
        )
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(
            f"Invalid build report '{report_path}': {exc}",
            code="BUILD_REPORT_INVALID",
            detail=str(report_path),
        ) from exc

    if not isinstance(payload, dict) or payload.get("status") != "ok":
        raise SystemOperationError(
            f"Refusing to install from a non-ok build report: {report_path}",
            code="BUILD_REPORT_NOT_OK",
            detail=str(report_path),
        )
    artifacts = payload.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        raise SystemOperationError(
            f"Build report contains no artifacts to install: {report_path}",
            code="BUILD_REPORT_EMPTY",
            detail=str(report_path),
        )
    return payload


def install_from_build_report(
    build_report_path: str | Path,
    *,
    dry_run: bool = True,
    confirmed: bool = False,
    scope: Literal["user", "machine"] = "user",
    state_dir: Path | None = None,
    user_font_dir: str | None = None,
    machine_font_dir: str | None = None,
    hkcu_fonts_key: str | None = None,
    hklm_fonts_key: str | None = None,
    skip_session_load: bool = False,
    runner: CommandRunner | None = None,
) -> OperationResult:
    """Plan, confirm, journal, and install built fonts (per-user or elevated machine scope) with rollback."""
    if scope not in ("user", "machine"):
        raise ConfigError(
            f"Unsupported install scope: {scope!r}",
            code="INVALID_SCOPE",
            detail=str(scope),
        )

    effective_state_dir = state_dir if state_dir is not None else state_dir_for_scope(scope)
    _ensure_no_pending_journal(effective_state_dir)

    report_path = Path(build_report_path)
    report = _load_and_validate_build_report(report_path)
    family_name = str(report.get("family_name", ""))
    artifacts = report["artifacts"]

    if scope == "machine":
        for art in artifacts:
            _assert_not_protected_system_font(family_name, Path(str(art["output_path"])).name)

    existing_manifest = load_manifest(effective_state_dir)
    existing_ids = {e.entry_id for e in existing_manifest}
    existing_values = {e.registry_value_name.casefold() for e in existing_manifest}

    compat = check_compatibility(
        family_name=family_name,
        build_report_path=report_path,
        read_metadata=False,
        runner=runner,
    )
    if scope == "machine" and not compat.environment.is_elevated:
        raise SystemOperationError(
            "All-users (--scope machine) installation requires an elevated Administrator session; "
            "re-run from an elevated PowerShell prompt or use default per-user scope",
            code="ELEVATION_REQUIRED",
            detail=family_name,
        )

    blocking = [f for f in compat.findings if f.blocking]
    if blocking:
        raise SystemOperationError(
            f"Compatibility check blocked installation: {blocking[0].message}",
            code=blocking[0].code,
            detail=blocking[0].detail,
        )

    if scope == "user":
        hkcu_warnings = [f for f in compat.findings if f.code == "COMPAT_FAMILY_IN_HKCU"]
        if hkcu_warnings:
            raise SystemOperationError(
                f"Family '{family_name}' is already registered in HKCU; refusing to overwrite",
                code="ALREADY_INSTALLED",
                detail=family_name,
            )

    install_items: list[dict[str, Any]] = []
    planned_changes: list[str] = []
    target_dir = (
        (machine_font_dir or _default_machine_fonts_dir())
        if scope == "machine"
        else (user_font_dir or compat.environment.user_fonts_dir)
    )

    for art in artifacts:
        art_path = Path(str(art["output_path"]))
        expected_sha = str(art["output_sha256"])
        style = str(art.get("style", "Regular"))

        if not art_path.is_file():
            raise SystemOperationError(
                f"Built font artifact is missing: {art_path}",
                code="ARTIFACT_NOT_FOUND",
                detail=str(art_path),
            )
        actual_sha = file_sha256(art_path)
        if actual_sha.lower() != expected_sha.lower():
            raise SystemOperationError(
                f"Artifact SHA-256 mismatch for '{art_path}'",
                code="ARTIFACT_HASH_MISMATCH",
                detail=str(art_path),
            )

        inspection = analyze_font(art_path)
        if not inspection.validation.is_valid:
            raise SystemOperationError(
                f"Artifact '{art_path}' failed font validation before install",
                code="ARTIFACT_INVALID",
                detail=str(art_path),
            )

        full_name = (
            inspection.font_info.names.get("full_name")
            or f"{family_name} {style}".strip()
        )
        reg_value_name = _registry_value_name(full_name, art_path)
        entry_id = f"{family_name.lower().replace(' ', '-')}-{style.lower().replace(' ', '-')}"

        if entry_id in existing_ids or reg_value_name.casefold() in existing_values:
            raise SystemOperationError(
                f"Font '{reg_value_name}' is already recorded in manifest; refusing duplicate install",
                code="ALREADY_INSTALLED",
                detail=reg_value_name,
            )

        dest_path = str(Path(target_dir) / art_path.name)
        planned_changes.append(f"install:{art_path.name} -> {dest_path} [{reg_value_name}]")
        install_items.append(
            {
                "entry_id": entry_id,
                "family": family_name,
                "style": style,
                "source_file": str(art_path),
                "target_file_name": art_path.name,
                "dest_path": dest_path,
                "sha256": expected_sha,
                "registry_value_name": reg_value_name,
            }
        )

    if dry_run:
        return OperationResult(
            status="what_if",
            operation="install",
            dry_run=True,
            planned_changes=tuple(planned_changes),
            completed_changes=(),
            issues=tuple(f.message for f in compat.findings if not f.blocking),
            manifest_entries=(),
            journal_entry=None,
        )

    if not confirmed:
        raise SystemOperationError(
            "Explicit confirmation (--yes) is required to install fonts",
            code="CONFIRMATION_REQUIRED",
        )

    op_id = f"install-{uuid.uuid4().hex[:12]}"
    planned_journal = JournalEntry(
        operation_id=op_id,
        operation="install",
        state="planned",
        timestamp=_utc_now_iso(),
        target_family=family_name,
        planned_changes=tuple(planned_changes),
        completed_changes=(),
        errors=(),
        target_entries=tuple(
            {
                "entry_id": item["entry_id"],
                "file_path": item["dest_path"],
                "registry_value_name": item["registry_value_name"],
            }
            for item in install_items
        ),
    )
    upsert_journal_entry(planned_journal, effective_state_dir)

    installed_entries: list[ManifestEntry] = []
    completed_changes: list[str] = []

    try:
        for item in install_items:
            ps_params: dict[str, Any] = {
                "sourceFile": item["source_file"],
                "targetFileName": item["target_file_name"],
                "registryValueName": item["registry_value_name"],
                "familyName": item["family"],
                "expectedSha256": item["sha256"],
                "scope": scope,
            }
            if user_font_dir is not None:
                ps_params["userFontDir"] = user_font_dir
            if machine_font_dir is not None:
                ps_params["machineFontDir"] = machine_font_dir
            if hkcu_fonts_key is not None:
                ps_params["hkcuFontsKey"] = hkcu_fonts_key
            if hklm_fonts_key is not None:
                ps_params["hklmFontsKey"] = hklm_fonts_key
            if skip_session_load:
                ps_params["skipSessionLoad"] = True

            ps_res = invoke_powershell("Install-Font", ps_params, runner=runner)
            installed_path = str(ps_res.get("targetPath", item["dest_path"]))
            completed_changes.extend(str(c) for c in ps_res.get("completedChanges") or ())

            entry = ManifestEntry(
                entry_id=item["entry_id"],
                family=item["family"],
                style=item["style"],
                file_path=installed_path,
                sha256=item["sha256"],
                registry_hive="HKLM" if scope == "machine" else "HKCU",
                registry_key=(
                    (hklm_fonts_key or HKLM_FONTS_SUBKEY)
                    if scope == "machine"
                    else (hkcu_fonts_key or HKCU_FONTS_SUBKEY)
                ),
                registry_value_name=item["registry_value_name"],
                install_time=_utc_now_iso(),
            )
            installed_entries.append(entry)

        for entry in installed_entries:
            add_manifest_entry(entry, effective_state_dir)

        completed_journal = JournalEntry(
            operation_id=op_id,
            operation="install",
            state="completed",
            timestamp=_utc_now_iso(),
            target_family=family_name,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            errors=(),
            target_entries=planned_journal.target_entries,
        )
        upsert_journal_entry(completed_journal, effective_state_dir)
        return OperationResult(
            status="ok",
            operation="install",
            dry_run=False,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            issues=(),
            manifest_entries=tuple(installed_entries),
            journal_entry=completed_journal,
        )

    except BaseException as exc:
        err_msg = (
            "Operation interrupted by user (KeyboardInterrupt)"
            if isinstance(exc, KeyboardInterrupt)
            else str(exc)
        )
        rollback_errors: list[str] = []
        for entry in reversed(installed_entries):
            try:
                rm_params: dict[str, Any] = {
                    "targetFilePath": entry.file_path,
                    "registryValueName": entry.registry_value_name,
                    "expectedSha256": entry.sha256,
                    "scope": scope,
                }
                if user_font_dir is not None:
                    rm_params["userFontDir"] = user_font_dir
                if machine_font_dir is not None:
                    rm_params["machineFontDir"] = machine_font_dir
                if hkcu_fonts_key is not None:
                    rm_params["hkcuFontsKey"] = hkcu_fonts_key
                if hklm_fonts_key is not None:
                    rm_params["hklmFontsKey"] = hklm_fonts_key
                if skip_session_load:
                    rm_params["skipSessionLoad"] = True
                invoke_powershell("Remove-Font", rm_params, runner=runner)
            except Exception as undo_exc:
                rollback_errors.append(f"{entry.registry_value_name}: {undo_exc}")

        if rollback_errors:
            needs_attn = JournalEntry(
                operation_id=op_id,
                operation="install",
                state="needs_attention",
                timestamp=_utc_now_iso(),
                target_family=family_name,
                planned_changes=tuple(planned_changes),
                completed_changes=tuple(completed_changes),
                errors=(err_msg, *rollback_errors),
                target_entries=planned_journal.target_entries,
            )
            upsert_journal_entry(needs_attn, effective_state_dir)
            raise RollbackRequiredError(
                f"Installation failed and rollback was incomplete: {'; '.join(rollback_errors)}",
                code="INSTALL_ROLLBACK_FAILED",
                detail=op_id,
            ) from exc

        rolled_back = JournalEntry(
            operation_id=op_id,
            operation="install",
            state="rolled_back",
            timestamp=_utc_now_iso(),
            target_family=family_name,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            errors=(err_msg,),
            target_entries=planned_journal.target_entries,
        )
        upsert_journal_entry(rolled_back, effective_state_dir)
        if isinstance(exc, SystemOperationError):
            raise
        raise SystemOperationError(
            f"Installation failed and was rolled back: {err_msg}",
            code="INSTALL_ROLLED_BACK",
            detail=op_id,
        ) from exc


def remove_installed_font(
    family_or_file: str,
    *,
    dry_run: bool = True,
    confirmed: bool = False,
    scope: Literal["user", "machine"] = "user",
    state_dir: Path | None = None,
    user_font_dir: str | None = None,
    machine_font_dir: str | None = None,
    hkcu_fonts_key: str | None = None,
    hklm_fonts_key: str | None = None,
    skip_session_load: bool = False,
    runner: CommandRunner | None = None,
) -> OperationResult:
    """Remove only fonts recorded in the khmerfonts manifest after hash verification."""
    if scope not in ("user", "machine"):
        raise ConfigError(
            f"Unsupported remove scope: {scope!r}",
            code="INVALID_SCOPE",
            detail=str(scope),
        )

    effective_state_dir = state_dir if state_dir is not None else state_dir_for_scope(scope)
    _ensure_no_pending_journal(effective_state_dir)

    if scope == "machine":
        env_raw = invoke_powershell("Get-Environment", runner=runner)
        if not bool(env_raw.get("isElevated")):
            raise SystemOperationError(
                "All-users (--scope machine) removal requires an elevated Administrator session",
                code="ELEVATION_REQUIRED",
                detail=family_or_file,
            )

    matches = find_manifest_entries(family_or_file, effective_state_dir)
    if not matches:
        raise SystemOperationError(
            f"No managed font matching '{family_or_file}' found in manifest; "
            "khmerfonts removes only fonts it installed",
            code="NOT_IN_MANIFEST",
            detail=family_or_file,
        )

    planned_changes: list[str] = []
    for entry in matches:
        file_path = Path(entry.file_path)
        if scope == "machine":
            _assert_not_protected_system_font(entry.family, file_path.name)
        if not file_path.is_file():
            raise SystemOperationError(
                f"Managed font file is missing on disk: {file_path}",
                code="MANIFEST_FILE_MISSING",
                detail=str(file_path),
            )
        actual_sha = file_sha256(file_path)
        if actual_sha.lower() != entry.sha256.lower():
            raise SystemOperationError(
                f"Font file '{file_path}' was modified outside khmerfonts (SHA-256 differs); "
                "refusing removal",
                code="MANIFEST_HASH_MISMATCH",
                detail=str(file_path),
            )
        planned_changes.append(
            f"remove:{entry.file_path} [{entry.registry_value_name}]"
        )

    if dry_run:
        return OperationResult(
            status="what_if",
            operation="remove",
            dry_run=True,
            planned_changes=tuple(planned_changes),
            completed_changes=(),
            issues=(),
            manifest_entries=tuple(matches),
            journal_entry=None,
        )

    if not confirmed:
        raise SystemOperationError(
            "Explicit confirmation (--yes) is required to remove fonts",
            code="CONFIRMATION_REQUIRED",
        )

    op_id = f"remove-{uuid.uuid4().hex[:12]}"
    family_label = matches[0].family
    planned_journal = JournalEntry(
        operation_id=op_id,
        operation="remove",
        state="planned",
        timestamp=_utc_now_iso(),
        target_family=family_label,
        planned_changes=tuple(planned_changes),
        completed_changes=(),
        errors=(),
        target_entries=tuple(
            {
                "entry_id": e.entry_id,
                "file_path": e.file_path,
                "registry_value_name": e.registry_value_name,
            }
            for e in matches
        ),
    )
    upsert_journal_entry(planned_journal, effective_state_dir)

    completed_changes: list[str] = []
    removed_entries: list[ManifestEntry] = []

    try:
        for entry in matches:
            rm_params: dict[str, Any] = {
                "targetFilePath": entry.file_path,
                "registryValueName": entry.registry_value_name,
                "expectedSha256": entry.sha256,
                "scope": scope,
            }
            if user_font_dir is not None:
                rm_params["userFontDir"] = user_font_dir
            if machine_font_dir is not None:
                rm_params["machineFontDir"] = machine_font_dir
            if hkcu_fonts_key is not None:
                rm_params["hkcuFontsKey"] = hkcu_fonts_key
            if hklm_fonts_key is not None:
                rm_params["hklmFontsKey"] = hklm_fonts_key
            if skip_session_load:
                rm_params["skipSessionLoad"] = True

            ps_res = invoke_powershell("Remove-Font", rm_params, runner=runner)
            completed_changes.extend(str(c) for c in ps_res.get("completedChanges") or ())
            remove_manifest_entry(entry.entry_id, effective_state_dir)
            removed_entries.append(entry)

        completed_journal = JournalEntry(
            operation_id=op_id,
            operation="remove",
            state="completed",
            timestamp=_utc_now_iso(),
            target_family=family_label,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            errors=(),
            target_entries=planned_journal.target_entries,
        )
        upsert_journal_entry(completed_journal, effective_state_dir)
        return OperationResult(
            status="ok",
            operation="remove",
            dry_run=False,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            issues=(),
            manifest_entries=tuple(removed_entries),
            journal_entry=completed_journal,
        )
    except BaseException as exc:
        err_msg = (
            "Operation interrupted by user (KeyboardInterrupt)"
            if isinstance(exc, KeyboardInterrupt)
            else str(exc)
        )
        needs_attn = JournalEntry(
            operation_id=op_id,
            operation="remove",
            state="needs_attention",
            timestamp=_utc_now_iso(),
            target_family=family_label,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            errors=(err_msg,),
            target_entries=planned_journal.target_entries,
        )
        upsert_journal_entry(needs_attn, effective_state_dir)
        raise RollbackRequiredError(
            f"Removal failed and left system needing attention: {err_msg}",
            code="REMOVE_NEEDS_ATTENTION",
            detail=op_id,
        ) from exc


def inspect_pending_journal(state_dir: Path | None = None) -> list[dict[str, Any]]:
    """Read-only diagnostic summary of interrupted/unresolved journal entries against disk & manifest."""
    manifest_ids = {entry.entry_id for entry in load_manifest(state_dir)}
    reports: list[dict[str, Any]] = []
    for pending in pending_journal_entries(state_dir):
        targets: list[dict[str, Any]] = []
        for target in pending.target_entries:
            fpath = str(target.get("file_path", ""))
            entry_id = str(target.get("entry_id", ""))
            targets.append(
                {
                    "entry_id": entry_id,
                    "file_path": fpath,
                    "registry_value_name": str(target.get("registry_value_name", "")),
                    "file_exists_on_disk": bool(fpath) and Path(fpath).is_file(),
                    "present_in_manifest": entry_id in manifest_ids,
                }
            )
        reports.append(
            {
                "operation_id": pending.operation_id,
                "operation": pending.operation,
                "state": pending.state,
                "target_family": pending.target_family,
                "timestamp": pending.timestamp,
                "errors": list(pending.errors),
                "targets": targets,
            }
        )
    return reports


def _auto_detect_license_files(source_font: Path) -> tuple[Path, ...]:
    found: list[Path] = []
    for candidate_name in ("OFL.txt", "LICENSE.txt", "LICENSE"):
        candidate = source_font.parent / candidate_name
        if candidate.is_file():
            found.append(candidate)
    return tuple(found)


def _derive_default_family_name(raw_family: str) -> str:
    clean = re.sub(r"\s+", " ", raw_family).strip() or "Custom"
    if clean.casefold().startswith("khmer system "):
        return clean
    return f"Khmer System {clean}"


def _slugify(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    return slug or "khmer-font"


def install_font_direct(
    source_font_path: str | Path,
    *,
    family_name: str | None = None,
    output_dir: str | Path | None = None,
    license_files: Sequence[str | Path] = (),
    dry_run: bool = True,
    confirmed: bool = False,
    scope: Literal["user", "machine"] = "user",
    state_dir: Path | None = None,
    user_font_dir: str | None = None,
    machine_font_dir: str | None = None,
    hkcu_fonts_key: str | None = None,
    hklm_fonts_key: str | None = None,
    skip_session_load: bool = False,
    runner: CommandRunner | None = None,
) -> OperationResult:
    """One-command workflow: inspect, build, HarfBuzz-verify, and install a .ttf/.otf font."""
    src = Path(source_font_path).resolve()
    if not src.is_file():
        raise ConfigError(
            f"Source font file not found: {src}",
            code="SOURCE_NOT_FOUND",
            detail=str(src),
        )

    effective_state_dir = state_dir if state_dir is not None else state_dir_for_scope(scope)
    _ensure_no_pending_journal(effective_state_dir)

    report = analyze_font(src)
    info = report.font_info
    source_family = (
        info.names.get("typographic_family")
        or info.names.get("family")
        or src.stem
    )
    target_family = (
        family_name.strip()
        if family_name and family_name.strip()
        else _derive_default_family_name(source_family)
    )

    axis_tags = {a.tag for a in info.axes}
    instances: tuple[InstanceConfig, ...] = ()
    if info.is_variable and "wght" in axis_tags:
        base_axes = {"wdth": 100.0} if "wdth" in axis_tags else {}
        instances = (
            InstanceConfig(name="Regular", axes={**base_axes, "wght": 400.0}),
            InstanceConfig(name="Bold", axes={**base_axes, "wght": 700.0}),
        )

    lic_paths = (
        tuple(Path(p) for p in license_files)
        if license_files
        else _auto_detect_license_files(src)
    )
    build_dir = (
        Path(output_dir)
        if output_dir is not None
        else (effective_state_dir / "builds" / _slugify(target_family))
    )

    build_report = build_font(
        src,
        build_dir,
        target_family,
        instances=instances,
        license_files=lic_paths,
    )

    return install_from_build_report(
        build_report.report_path,
        dry_run=dry_run,
        confirmed=confirmed,
        scope=scope,
        state_dir=effective_state_dir,
        user_font_dir=user_font_dir,
        machine_font_dir=machine_font_dir,
        hkcu_fonts_key=hkcu_fonts_key,
        hklm_fonts_key=hklm_fonts_key,
        skip_session_load=skip_session_load,
        runner=runner,
    )
