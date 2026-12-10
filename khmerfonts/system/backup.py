"""Per-user managed font backup (architecture.md, section 9.4)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from khmerfonts.errors import SystemOperationError
from khmerfonts.fontengine import analyze_font
from khmerfonts.fontengine.export import write_json_atomic
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.logging_setup import get_logger
from khmerfonts.model import BackupEntry, BackupManifest, ManifestEntry
from khmerfonts.psbridge import CommandRunner, invoke_powershell
from khmerfonts.system.manifest import (
    default_state_dir,
    find_manifest_entries,
    load_manifest,
)

logger = get_logger(__name__)

BACKUP_MANIFEST_FILENAME = "manifest.json"
BACKUPS_SUBDIR = "backups"


def _utc_backup_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _validate_backup_id(backup_id: str) -> str:
    cleaned = backup_id.strip()
    if (
        not cleaned
        or ".." in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ":" in cleaned
    ):
        raise SystemOperationError(
            f"Invalid backup identifier (path traversal rejected): {backup_id!r}",
            code="BACKUP_INVALID_ID",
            detail=backup_id,
        )
    return cleaned


def _safe_backup_filename(entry: ManifestEntry, used_names: set[str]) -> str:
    name = Path(entry.file_path).name
    if not name or ".." in name or "/" in name or "\\" in name:
        raise SystemOperationError(
            f"Invalid font filename for backup: {entry.file_path!r}",
            code="BACKUP_PATH_TRAVERSAL",
            detail=entry.file_path,
        )
    candidate = name
    if candidate.casefold() in used_names:
        stem = Path(name).stem
        suffix = Path(name).suffix
        candidate = f"{stem}_{entry.entry_id}{suffix}"
    used_names.add(candidate.casefold())
    return candidate


def create_backup(
    family_or_file: str | None = None,
    *,
    backup_id: str | None = None,
    created_at: str | None = None,
    state_dir: Path | None = None,
    backup_root: Path | None = None,
    runner: CommandRunner | None = None,
) -> BackupManifest:
    """Back up managed per-user fonts atomically without modifying the system."""
    root_state = state_dir if state_dir is not None else default_state_dir()
    if family_or_file is not None:
        selected = find_manifest_entries(family_or_file, root_state)
        if not selected:
            raise SystemOperationError(
                f"No managed font matching '{family_or_file}' found in manifest; "
                "backup only supports application-managed fonts",
                code="NOT_IN_MANIFEST",
                detail=family_or_file,
            )
    else:
        selected = load_manifest(root_state)
        if not selected:
            raise SystemOperationError(
                "No application-managed fonts are currently installed in the manifest",
                code="NO_MANAGED_FONTS",
            )

    resolved_id = _validate_backup_id(backup_id if backup_id is not None else _utc_backup_id())
    backups_base = (
        backup_root if backup_root is not None else root_state / BACKUPS_SUBDIR
    ).resolve()
    backup_dir = (backups_base / resolved_id).resolve()
    if backups_base not in backup_dir.parents:
        raise SystemOperationError(
            f"Backup path escapes backup root: {backup_dir}",
            code="BACKUP_PATH_TRAVERSAL",
            detail=str(backup_dir),
        )
    if backup_dir.exists():
        raise SystemOperationError(
            f"Backup directory already exists: {backup_dir}",
            code="BACKUP_ALREADY_EXISTS",
            detail=str(backup_dir),
        )

    used_names: set[str] = set()
    ps_items: list[dict[str, Any]] = []
    backup_entries: list[BackupEntry] = []

    for entry in selected:
        if entry.registry_hive.upper() != "HKCU":
            raise SystemOperationError(
                f"Refusing to back up non-HKCU entry '{entry.registry_value_name}'",
                code="BACKUP_UNSUPPORTED_HIVE",
                detail=entry.registry_hive,
            )
        src_path = Path(entry.file_path)
        if not src_path.is_file():
            raise SystemOperationError(
                f"Managed font file missing on disk: {src_path}",
                code="MANIFEST_FILE_MISSING",
                detail=str(src_path),
            )
        actual_sha = file_sha256(src_path)
        if actual_sha.lower() != entry.sha256.lower():
            raise SystemOperationError(
                f"Managed font file '{src_path}' SHA-256 differs from manifest; "
                "refusing to back up corrupted/modified file",
                code="MANIFEST_HASH_MISMATCH",
                detail=str(src_path),
            )
        inspection = analyze_font(src_path)
        if not inspection.validation.is_valid:
            raise SystemOperationError(
                f"Managed font file '{src_path}' failed validation",
                code="BACKUP_FONT_INVALID",
                detail=str(src_path),
            )

        backup_filename = _safe_backup_filename(entry, used_names)
        ps_items.append(
            {
                "sourceFile": str(src_path),
                "backupFile": backup_filename,
                "expectedSha256": entry.sha256,
            }
        )
        backup_entries.append(
            BackupEntry(
                entry_id=entry.entry_id,
                family=entry.family,
                style=entry.style,
                backup_file=backup_filename,
                original_path=entry.file_path,
                sha256=entry.sha256,
                registry_hive=entry.registry_hive,
                registry_key=entry.registry_key,
                registry_value_name=entry.registry_value_name,
            )
        )

    invoke_powershell(
        "New-Backup",
        {
            "backupDir": str(backup_dir),
            "items": ps_items,
        },
        runner=runner,
    )

    manifest = BackupManifest(
        schema_version=1,
        backup_id=resolved_id,
        created_at=created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        backup_dir=str(backup_dir),
        entries=tuple(backup_entries),
    )
    write_json_atomic(manifest.to_dict(), backup_dir / BACKUP_MANIFEST_FILENAME)
    logger.info("Created backup '%s' (%d font(s))", backup_dir, len(backup_entries))
    return manifest
