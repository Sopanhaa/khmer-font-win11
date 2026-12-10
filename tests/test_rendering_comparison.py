"""Tests for Phase 4.2 Markdown + JSON Khmer shaping comparison generator."""

from __future__ import annotations

import json
from pathlib import Path

from khmerfonts.fontengine.process.common import file_sha256
from scripts.generate_rendering_comparison import generate_comparison_reports


def test_generate_rendering_comparison_md_and_json(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    before_sha = file_sha256(valid_khmer_ttf_path)
    out_md = tmp_path / "comparison.md"

    md_path, json_path = generate_comparison_reports(valid_khmer_ttf_path, out_md)

    assert md_path == out_md.resolve()
    assert json_path == out_md.with_suffix(".json").resolve()
    assert md_path.is_file()
    assert json_path.is_file()

    md_text = md_path.read_text(encoding="utf-8")
    assert "pre_base_coeng_ro" in md_text
    assert "double_subscript" in md_text
    assert "reviewedByNative=false" in md_text
    assert "Copy-Paste Block for Notepad / Word" in md_text

    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["reviewedByNative"] is False
    assert data["sha256"] == before_sha
    assert len(data["cases"]) == 12
    assert all("harfbuzz" in c and "review" in c for c in data["cases"])
    assert file_sha256(valid_khmer_ttf_path) == before_sha
