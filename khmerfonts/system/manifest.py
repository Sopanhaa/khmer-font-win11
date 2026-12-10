"""Installation manifest and operation journal persistence (ADR-011)."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, cast

from khmerfonts.errors import ConfigError
from khmerfonts.fontengine.export import write_json_atomic
from khmerfonts.model import JournalEntry, ManifestEntry

MANIFEST_FILENAME = "manifest.json"
JOURNAL_FILENAME = "journal.json"
APP_DATA_FOLDER_NAME = "KhmerSystemFonts"


def default_state_dir() -> Path:
    """Return the per-user state directory under %LOCALAPPDATA%."""
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return Path(local_appdata) / APP_DATA_FOLDER_NAME
    return Path.home() / ".local" / "share" / APP_DATA_FOLDER_NAME


def default_machine_state_dir() -> Path:
    """Return the machine-scope state directory under %PROGRAMDATA% (ADR-014)."""
    program_data = os.environ.get("PROGRAMDATA")
    if program_data:
        return Path(program_data) / APP_DATA_FOLDER_NAME
    return Path("/var/lib") / APP_DATA_FOLDER_NAME


def state_dir_for_scope(scope: Literal["user", "machine"] = "user") -> Path:
    """Return the default state directory for the requested installation scope."""
    if scope == "machine":
        return default_machine_state_dir()
    return default_state_dir()


def _read_state_list(path: Path, *, label: str) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    if not path.is_file():
        raise ConfigError(
            f"{label} path is not a file: {path}",
            code="STATE_INVALID",
            detail=str(path),
        )
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(
            f"Cannot parse {label} '{path}': {exc}",
            code="STATE_CORRUPT",
            detail=str(path),
        ) from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("entries"), list):
        raise ConfigError(
            f"Invalid {label} structure in '{path}'",
            code="STATE_INVALID",
            detail=str(path),
        )
    return [item for item in raw["entries"] if isinstance(item, dict)]


def load_manifest(state_dir: Path | None = None) -> list[ManifestEntry]:
    """Load installed font manifest entries."""
    root = state_dir if state_dir is not None else default_state_dir()
    items = _read_state_list(root / MANIFEST_FILENAME, label="manifest")
    entries: list[ManifestEntry] = []
    for item in items:
        try:
            entries.append(
                ManifestEntry(
                    entry_id=str(item["entry_id"]),
                    family=str(item["family"]),
                    style=str(item["style"]),
                    file_path=str(item["file_path"]),
                    sha256=str(item["sha256"]),
                    registry_hive=str(item["registry_hive"]),
                    registry_key=str(item["registry_key"]),
                    registry_value_name=str(item["registry_value_name"]),
                    install_time=str(item["install_time"]),
                    backup_path=(
                        str(item["backup_path"])
                        if item.get("backup_path") is not None
                        else None
                    ),
                )
            )
        except KeyError as exc:
            raise ConfigError(
                f"Manifest entry missing required key {exc}",
                code="STATE_INVALID",
                detail=str(root / MANIFEST_FILENAME),
            ) from exc
    return entries


def save_manifest(
    entries: Sequence[ManifestEntry],
    state_dir: Path | None = None,
) -> Path:
    """Atomically save the installed font manifest."""
    root = state_dir if state_dir is not None else default_state_dir()
    payload = {
        "schemaVersion": 1,
        "entries": [entry.to_dict() for entry in entries],
    }
    return write_json_atomic(payload, root / MANIFEST_FILENAME)


def add_manifest_entry(
    entry: ManifestEntry,
    state_dir: Path | None = None,
) -> list[ManifestEntry]:
    """Append or replace a manifest entry by entry_id and persist."""
    entries = [e for e in load_manifest(state_dir) if e.entry_id != entry.entry_id]
    entries.append(entry)
    save_manifest(entries, state_dir)
    return entries


def remove_manifest_entry(
    entry_id: str,
    state_dir: Path | None = None,
) -> list[ManifestEntry]:
    """Remove a manifest entry by entry_id and persist."""
    entries = [e for e in load_manifest(state_dir) if e.entry_id != entry_id]
    save_manifest(entries, state_dir)
    return entries


def find_manifest_entries(
    family_or_file: str,
    state_dir: Path | None = None,
) -> list[ManifestEntry]:
    """Find manifest entries matching a family name, registry value, or filename."""
    needle = family_or_file.strip().casefold()
    if not needle:
        return []
    matches: list[ManifestEntry] = []
    for entry in load_manifest(state_dir):
        if (
            entry.family.strip().casefold() == needle
            or entry.registry_value_name.strip().casefold() == needle
            or Path(entry.file_path).name.casefold() == needle
            or entry.entry_id.casefold() == needle
        ):
            matches.append(entry)
    return matches


def load_journal(state_dir: Path | None = None) -> list[JournalEntry]:
    """Load operation journal entries."""
    root = state_dir if state_dir is not None else default_state_dir()
    items = _read_state_list(root / JOURNAL_FILENAME, label="journal")
    entries: list[JournalEntry] = []
    for item in items:
        try:
            op_raw = str(item["operation"])
            state_raw = str(item["state"])
            if op_raw not in ("install", "remove", "backup", "restore") or state_raw not in (
                "planned",
                "completed",
                "rolled_back",
                "needs_attention",
            ):
                raise ConfigError(
                    f"Invalid journal operation/state: {op_raw!r}/{state_raw!r}",
                    code="STATE_INVALID",
                )
            entries.append(
                JournalEntry(
                    operation_id=str(item["operation_id"]),
                    operation=cast(
                        Literal["install", "remove", "backup", "restore"], op_raw
                    ),
                    state=cast(
                        Literal["planned", "completed", "rolled_back", "needs_attention"],
                        state_raw,
                    ),
                    timestamp=str(item["timestamp"]),
                    target_family=str(item["target_family"]),
                    planned_changes=tuple(str(x) for x in item.get("planned_changes") or ()),
                    completed_changes=tuple(
                        str(x) for x in item.get("completed_changes") or ()
                    ),
                    errors=tuple(str(x) for x in item.get("errors") or ()),
                    target_entries=tuple(
                        dict(x)
                        for x in item.get("target_entries") or ()
                        if isinstance(x, dict)
                    ),
                )
            )
        except KeyError as exc:
            raise ConfigError(
                f"Journal entry missing required key {exc}",
                code="STATE_INVALID",
                detail=str(root / JOURNAL_FILENAME),
            ) from exc
    return entries


def save_journal(
    entries: Sequence[JournalEntry],
    state_dir: Path | None = None,
) -> Path:
    """Atomically save the operation journal."""
    root = state_dir if state_dir is not None else default_state_dir()
    payload = {
        "schemaVersion": 1,
        "entries": [entry.to_dict() for entry in entries],
    }
    return write_json_atomic(payload, root / JOURNAL_FILENAME)


def upsert_journal_entry(
    entry: JournalEntry,
    state_dir: Path | None = None,
) -> list[JournalEntry]:
    """Insert or update a journal entry by operation_id."""
    entries = load_journal(state_dir)
    updated: list[JournalEntry] = []
    replaced = False
    for existing in entries:
        if existing.operation_id == entry.operation_id:
            updated.append(entry)
            replaced = True
        else:
            updated.append(existing)
    if not replaced:
        updated.append(entry)
    save_journal(updated, state_dir)
    return updated


def pending_journal_entries(state_dir: Path | None = None) -> list[JournalEntry]:
    """Return journal entries that represent interrupted or unresolved operations."""
    return [
        entry
        for entry in load_journal(state_dir)
        if entry.state in ("planned", "needs_attention")
    ]
