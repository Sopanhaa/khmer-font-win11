"""Tests for khmerfonts/system/manifest.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from khmerfonts.errors import ConfigError
from khmerfonts.model import JournalEntry, ManifestEntry
from khmerfonts.system.manifest import (
    add_manifest_entry,
    find_manifest_entries,
    load_journal,
    load_manifest,
    pending_journal_entries,
    remove_manifest_entry,
    upsert_journal_entry,
)


def _sample_entry(entry_id: str = "khmer-noto-regular") -> ManifestEntry:
    return ManifestEntry(
        entry_id=entry_id,
        family="Khmer System Noto",
        style="Regular",
        file_path=r"C:\Users\Test\AppData\Local\Microsoft\Windows\Fonts\KhmerSystemNoto-Regular.ttf",
        sha256="a" * 64,
        registry_hive="HKCU",
        registry_key=r"Software\Microsoft\Windows NT\CurrentVersion\Fonts",
        registry_value_name="Khmer System Noto (TrueType)",
        install_time="2026-12-10T00:00:00Z",
    )


def test_manifest_crud_and_lookup(tmp_path: Path) -> None:
    assert load_manifest(tmp_path) == []

    entry = _sample_entry()
    add_manifest_entry(entry, tmp_path)
    loaded = load_manifest(tmp_path)
    assert loaded == [entry]

    assert find_manifest_entries("khmer system noto", tmp_path) == [entry]
    assert find_manifest_entries("KhmerSystemNoto-Regular.ttf", tmp_path) == [entry]
    assert find_manifest_entries("not-installed", tmp_path) == []

    remove_manifest_entry(entry.entry_id, tmp_path)
    assert load_manifest(tmp_path) == []


def test_journal_upsert_and_pending_detection(tmp_path: Path) -> None:
    planned = JournalEntry(
        operation_id="op-1",
        operation="install",
        state="planned",
        timestamp="2026-12-10T00:00:00Z",
        target_family="Khmer System Noto",
        planned_changes=("copy", "register"),
        completed_changes=(),
        errors=(),
    )
    upsert_journal_entry(planned, tmp_path)
    assert len(pending_journal_entries(tmp_path)) == 1

    completed = JournalEntry(
        operation_id="op-1",
        operation="install",
        state="completed",
        timestamp="2026-12-10T00:00:01Z",
        target_family="Khmer System Noto",
        planned_changes=("copy", "register"),
        completed_changes=("copy", "register"),
        errors=(),
    )
    upsert_journal_entry(completed, tmp_path)
    assert pending_journal_entries(tmp_path) == []
    assert load_journal(tmp_path) == [completed]


def test_corrupt_manifest_raises_config_error(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{corrupt", encoding="utf-8")
    with pytest.raises(ConfigError) as exc_info:
        load_manifest(tmp_path)
    assert exc_info.value.code == "STATE_CORRUPT"
