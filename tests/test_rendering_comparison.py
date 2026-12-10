"""Tests for Phase 4.2 DirectWrite vs. HarfBuzz HTML rendering comparison generator."""

from __future__ import annotations

from pathlib import Path

from khmerfonts.fontengine.process.common import file_sha256
from scripts.generate_rendering_comparison import generate_comparison_html


def test_generate_rendering_comparison_html(
    valid_khmer_ttf_path: Path, tmp_path: Path
) -> None:
    before_sha = file_sha256(valid_khmer_ttf_path)
    out_html = tmp_path / "comparison.html"

    written = generate_comparison_html(valid_khmer_ttf_path, out_html)

    assert written == out_html.resolve()
    assert out_html.is_file()
    content = out_html.read_text(encoding="utf-8")
    assert "@font-face" in content
    assert "data:font/ttf;base64," in content
    assert "pre_base_coeng_ro" in content
    assert "double_subscript" in content
    assert "reviewedByNative=false" in content
    assert "Leelawadee UI" in content
    assert file_sha256(valid_khmer_ttf_path) == before_sha
