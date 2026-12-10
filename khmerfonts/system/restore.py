"""Per-user managed font restore from backup (architecture.md, section 9.5)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from khmerfonts.errors import ConfigError, RollbackRequiredError, SystemOperationError
from khmerfonts.fontengine import analyze_font
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.logging_setup import get_logger
from khmerfonts.model import (
    BackupEntry,
    BackupManifest,
    JournalEntry,
    ManifestEntry,
    OperationResult,
)
from khmerfonts.psbridge import CommandRunner, invoke_powershell
from khmerfonts.system.backup import BACKUP_MANIFEST_FILENAME
from khmerfonts.system.compatibility import check_compatibility
from khmerfonts.system.manifest import (
    add_manifest_entry,
    load_manifest,
    pending_journal_entries,
    upsert_journal_entry,
)
from khmerfonts.system.operations import HKCU_FONTS_SUBKEY

logger = get_logger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _resolve_backup_manifest_path(backup_path: str | Path) -> tuple[Path, Path]:
    path = Path(backup_path)
    if path.is_dir():
        return path.resolve(), (path / BACKUP_MANIFEST_FILENAME).resolve()
    if path.is_file() and path.name == BACKUP_MANIFEST_FILENAME:
        return path.parent.resolve(), path.resolve()
    raise ConfigError(
        f"Backup path must be a backup directory or manifest.json file: {backup_path}",
        code="BACKUP_NOT_FOUND",
        detail=str(backup_path),
    )


def load_and_verify_backup_manifest(backup_path: str | Path) -> BackupManifest:
    """Load and validate backup manifest and verify every backup file's SHA-256."""
    backup_dir, manifest_path = _resolve_backup_manifest_path(backup_path)
    if not manifest_path.is_file():
        raise ConfigError(
            f"Backup manifest not found: {manifest_path}",
            code="BACKUP_MANIFEST_MISSING",
            detail=str(manifest_path),
        )
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(
            f"Invalid backup manifest JSON '{manifest_path}': {exc}",
            code="BACKUP_MANIFEST_CORRUPT",
            detail=str(manifest_path),
        ) from exc

    if (
        not isinstance(raw, dict)
        or raw.get("schemaVersion") != 1
        or not isinstance(raw.get("entries"), list)
        or not raw["entries"]
    ):
        raise ConfigError(
            f"Invalid or empty backup manifest in '{manifest_path}'",
            code="BACKUP_MANIFEST_INVALID",
            detail=str(manifest_path),
        )

    entries: list[BackupEntry] = []
    for idx, item in enumerate(raw["entries"]):
        if not isinstance(item, dict):
            raise ConfigError(
                f"Invalid backup entry at index {idx}",
                code="BACKUP_MANIFEST_INVALID",
            )
        try:
            bfile_name = str(item["backup_file"])
            entry = BackupEntry(
                entry_id=str(item["entry_id"]),
                family=str(item["family"]),
                style=str(item["style"]),
                backup_file=bfile_name,
                original_path=str(item["original_path"]),
                sha256=str(item["sha256"]),
                registry_hive=str(item["registry_hive"]),
                registry_key=str(item["registry_key"]),
                registry_value_name=str(item["registry_value_name"]),
            )
        except KeyError as exc:
            raise ConfigError(
                f"Backup entry {idx} missing required key {exc}",
                code="BACKUP_MANIFEST_INVALID",
            ) from exc

        if entry.registry_hive.upper() != "HKCU":
            raise SystemOperationError(
                f"Backup entry '{entry.registry_value_name}' is not a per-user HKCU entry "
                f"(hive={entry.registry_hive}); automatic restore is per-user only",
                code="RESTORE_NON_HKCU_FORBIDDEN",
                detail=entry.registry_hive,
            )

        if (
            not bfile_name
            or ".." in bfile_name
            or "/" in bfile_name
            or "\\" in bfile_name
        ):
            raise SystemOperationError(
                f"Unsafe backup_file path in manifest: {bfile_name!r}",
                code="BACKUP_PATH_TRAVERSAL",
                detail=bfile_name,
            )

        resolved_file = (backup_dir / bfile_name).resolve()
        if resolved_file.parent != backup_dir:
            raise SystemOperationError(
                f"Backup file escapes backup directory: {resolved_file}",
                code="BACKUP_PATH_TRAVERSAL",
                detail=bfile_name,
            )
        if not resolved_file.is_file():
            raise SystemOperationError(
                f"Backup file missing: {resolved_file}",
                code="BACKUP_FILE_MISSING",
                detail=str(resolved_file),
            )

        actual_sha = file_sha256(resolved_file)
        if actual_sha.lower() != entry.sha256.lower():
            raise SystemOperationError(
                f"Backup file '{resolved_file}' failed SHA-256 integrity check",
                code="BACKUP_HASH_MISMATCH",
                detail=str(resolved_file),
            )

        inspection = analyze_font(resolved_file)
        if not inspection.validation.is_valid:
            raise SystemOperationError(
                f"Backup font file '{resolved_file}' failed validation",
                code="BACKUP_FONT_INVALID",
                detail=str(resolved_file),
            )

        entries.append(entry)

    return BackupManifest(
        schema_version=1,
        backup_id=str(raw.get("backup_id", backup_dir.name)),
        created_at=str(raw.get("created_at", "")),
        backup_dir=str(backup_dir),
        entries=tuple(entries),
    )


def restore_backup(
    backup_path: str | Path,
    *,
    dry_run: bool = True,
    confirmed: bool = False,
    state_dir: Path | None = None,
    user_font_dir: str | None = None,
    hkcu_fonts_key: str | None = None,
    hklm_fonts_key: str | None = None,
    skip_session_load: bool = False,
    runner: CommandRunner | None = None,
) -> OperationResult:
    """Verify backup integrity and restore per-user fonts with rollback."""
    pending = pending_journal_entries(state_dir)
    if pending:
        first = pending[0]
        raise RollbackRequiredError(
            f"An interrupted or unresolved '{first.operation}' operation "
            f"({first.operation_id}, state={first.state}) must be resolved before restoring",
            code="INTERRUPTED_OPERATION_PENDING",
            detail=first.operation_id,
        )

    backup_manifest = load_and_verify_backup_manifest(backup_path)
    backup_dir = Path(backup_manifest.backup_dir)

    existing_manifest = load_manifest(state_dir)
    existing_ids = {e.entry_id for e in existing_manifest}
    existing_values = {e.registry_value_name.casefold() for e in existing_manifest}

    checked_families: set[str] = set()
    target_dir_override = user_font_dir
    resolved_user_dir = ""

    planned_changes: list[str] = []
    restore_items: list[dict[str, Any]] = []

    for entry in backup_manifest.entries:
        if entry.family.casefold() not in checked_families:
            compat = check_compatibility(
                family_name=entry.family,
                read_metadata=False,
                runner=runner,
            )
            blocking = [f for f in compat.findings if f.blocking]
            if blocking:
                raise SystemOperationError(
                    f"Compatibility check blocked restore: {blocking[0].message}",
                    code=blocking[0].code,
                    detail=blocking[0].detail,
                )
            if any(f.code == "COMPAT_FAMILY_IN_HKCU" for f in compat.findings):
                raise SystemOperationError(
                    f"Family '{entry.family}' is already registered in HKCU; "
                    "refusing to overwrite existing font",
                    code="TARGET_ALREADY_EXISTS",
                    detail=entry.family,
                )
            checked_families.add(entry.family.casefold())
            if not resolved_user_dir:
                resolved_user_dir = target_dir_override or compat.environment.user_fonts_dir

        if entry.entry_id in existing_ids or entry.registry_value_name.casefold() in existing_values:
            raise SystemOperationError(
                f"Font '{entry.registry_value_name}' is already in manifest; refusing overwrite",
                code="TARGET_ALREADY_EXISTS",
                detail=entry.registry_value_name,
            )

        target_name = Path(entry.original_path).name
        dest_path = Path(resolved_user_dir) / target_name
        if dest_path.exists():
            raise SystemOperationError(
                f"Target file already exists on disk (refusing overwrite): {dest_path}",
                code="TARGET_ALREADY_EXISTS",
                detail=str(dest_path),
            )

        src_backup_file = str(backup_dir / entry.backup_file)
        planned_changes.append(
            f"restore:{entry.backup_file} -> {dest_path} [{entry.registry_value_name}]"
        )
        restore_items.append(
            {
                "entry": entry,
                "backup_file_path": src_backup_file,
                "target_file_name": target_name,
                "dest_path": str(dest_path),
            }
        )

    if dry_run:
        return OperationResult(
            status="what_if",
            operation="restore",
            dry_run=True,
            planned_changes=tuple(planned_changes),
            completed_changes=(),
            issues=(),
            manifest_entries=(),
            journal_entry=None,
        )

    if not confirmed:
        raise SystemOperationError(
            "Explicit confirmation (--yes) is required to restore fonts",
            code="CONFIRMATION_REQUIRED",
        )

    op_id = f"restore-{uuid.uuid4().hex[:12]}"
    family_label = backup_manifest.entries[0].family
    planned_journal = JournalEntry(
        operation_id=op_id,
        operation="restore",
        state="planned",
        timestamp=_utc_now_iso(),
        target_family=family_label,
        planned_changes=tuple(planned_changes),
        completed_changes=(),
        errors=(),
        target_entries=tuple(
            {
                "entry_id": item["entry"].entry_id,
                "file_path": item["dest_path"],
                "registry_value_name": item["entry"].registry_value_name,
            }
            for item in restore_items
        ),
    )
    upsert_journal_entry(planned_journal, state_dir)

    restored_entries: list[ManifestEntry] = []
    completed_changes: list[str] = []

    try:
        for item in restore_items:
            b_entry: BackupEntry = item["entry"]
            ps_params: dict[str, Any] = {
                "backupFile": item["backup_file_path"],
                "targetFileName": item["target_file_name"],
                "registryValueName": b_entry.registry_value_name,
                "familyName": b_entry.family,
                "expectedSha256": b_entry.sha256,
            }
            if user_font_dir is not None:
                ps_params["userFontDir"] = user_font_dir
            if hkcu_fonts_key is not None:
                ps_params["hkcuFontsKey"] = hkcu_fonts_key
            if hklm_fonts_key is not None:
                ps_params["hklmFontsKey"] = hklm_fonts_key
            if skip_session_load:
                ps_params["skipSessionLoad"] = True

            ps_res = invoke_powershell("Restore-Backup", ps_params, runner=runner)
            restored_path = str(ps_res.get("targetPath", item["dest_path"]))
            completed_changes.extend(str(c) for c in ps_res.get("completedChanges") or ())

            restored_entries.append(
                ManifestEntry(
                    entry_id=b_entry.entry_id,
                    family=b_entry.family,
                    style=b_entry.style,
                    file_path=restored_path,
                    sha256=b_entry.sha256,
                    registry_hive="HKCU",
                    registry_key=hkcu_fonts_key or HKCU_FONTS_SUBKEY,
                    registry_value_name=b_entry.registry_value_name,
                    install_time=_utc_now_iso(),
                    backup_path=str(backup_dir),
                )
            )

        for m_entry in restored_entries:
            add_manifest_entry(m_entry, state_dir)

        completed_journal = JournalEntry(
            operation_id=op_id,
            operation="restore",
            state="completed",
            timestamp=_utc_now_iso(),
            target_family=family_label,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            errors=(),
            target_entries=planned_journal.target_entries,
        )
        upsert_journal_entry(completed_journal, state_dir)
        return OperationResult(
            status="ok",
            operation="restore",
            dry_run=False,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            issues=(),
            manifest_entries=tuple(restored_entries),
            journal_entry=completed_journal,
        )
    except Exception as exc:
        rollback_errors: list[str] = []
        for m_entry in reversed(restored_entries):
            try:
                rm_params: dict[str, Any] = {
                    "targetFilePath": m_entry.file_path,
                    "registryValueName": m_entry.registry_value_name,
                    "expectedSha256": m_entry.sha256,
                }
                if user_font_dir is not None:
                    rm_params["userFontDir"] = user_font_dir
                if hkcu_fonts_key is not None:
                    rm_params["hkcuFontsKey"] = hkcu_fonts_key
                if skip_session_load:
                    rm_params["skipSessionLoad"] = True
                invoke_powershell("Remove-Font", rm_params, runner=runner)
            except Exception as undo_exc:
                rollback_errors.append(f"{m_entry.registry_value_name}: {undo_exc}")

        if rollback_errors:
            needs_attn = JournalEntry(
                operation_id=op_id,
                operation="restore",
                state="needs_attention",
                timestamp=_utc_now_iso(),
                target_family=family_label,
                planned_changes=tuple(planned_changes),
                completed_changes=tuple(completed_changes),
                errors=(str(exc), *rollback_errors),
                target_entries=planned_journal.target_entries,
            )
            upsert_journal_entry(needs_attn, state_dir)
            raise RollbackRequiredError(
                f"Restore failed and rollback was incomplete: {'; '.join(rollback_errors)}",
                code="RESTORE_ROLLBACK_FAILED",
                detail=op_id,
            ) from exc

        rolled_back = JournalEntry(
            operation_id=op_id,
            operation="restore",
            state="rolled_back",
            timestamp=_utc_now_iso(),
            target_family=family_label,
            planned_changes=tuple(planned_changes),
            completed_changes=tuple(completed_changes),
            errors=(str(exc),),
            target_entries=planned_journal.target_entries,
        )
        upsert_journal_entry(rolled_back, state_dir)
        if isinstance(exc, SystemOperationError):
            raise
        raise SystemOperationError(
            f"Restore failed and was rolled back: {exc}",
            code="RESTORE_ROLLED_BACK",
            detail=op_id,
        ) from exc
