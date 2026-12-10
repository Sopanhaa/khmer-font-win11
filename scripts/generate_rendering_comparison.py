"""Phase 4.2 (I5) & 4.4 (I9): Generate Markdown (.md) + JSON (.json) Khmer shaping comparison reports.

Produces a GitHub/Notepad-friendly Markdown comparison table and structured JSON telemetry
from ``data/khmer-shaping-corpus.json`` using ``uharfbuzz`` without installing or modifying fonts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from khmerfonts.fontengine.load import load_font
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.fontengine.shaping import (
    load_hb_font,
    load_shaping_corpus,
    shape_with_hb_font,
    uharfbuzz_version,
)


def _escape_md_cell(value: str) -> str:
    return value.replace("|", r"\|").replace("\n", " ")


def generate_comparison_reports(
    font_path: str | Path,
    output_md_path: str | Path,
    *,
    output_json_path: str | Path | None = None,
    corpus_path: str | Path | None = None,
    variations: dict[str, float] | None = None,
) -> tuple[Path, Path]:
    """Generate Markdown (.md) and JSON (.json) shaping comparison reports."""
    src = Path(font_path).resolve()
    md_out = Path(output_md_path).resolve()
    json_out = (
        Path(output_json_path).resolve()
        if output_json_path is not None
        else md_out.with_suffix(".json")
    )
    md_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.parent.mkdir(parents=True, exist_ok=True)

    font_bytes = src.read_bytes()
    font_sha = file_sha256(src)
    with load_font(src) as tt:
        name_table = tt["name"] if "name" in tt else None
        family_name = (
            name_table.getDebugName(1) if name_table is not None else None
        ) or src.stem
        is_variable = "fvar" in tt

    active_vars = variations if (variations and is_variable) else None
    hb_font, upem = load_hb_font(font_bytes, variations=active_vars)
    corpus = load_shaping_corpus(corpus_path)

    structured_cases: list[dict[str, Any]] = []
    md_rows: list[str] = []
    notepad_lines: list[str] = []

    for case in corpus.cases:
        run = shape_with_hb_font(hb_font, upem, case.text)
        gids = [g.glyph_id for g in run.glyphs]
        clusters = [g.cluster for g in run.glyphs]
        total_adv = sum(g.x_advance for g in run.glyphs)
        codepoints_str = " ".join(f"U+{ord(ch):04X}" for ch in case.text)
        status_label = "FAIL (.notdef)" if run.has_notdef else "OK"

        structured_cases.append(
            {
                "id": case.case_id,
                "category": case.category,
                "text": case.text,
                "codepoints": codepoints_str,
                "notes": case.notes,
                "harfbuzz": {
                    "glyph_count": len(run.glyphs),
                    "glyph_ids": gids,
                    "clusters": clusters,
                    "total_x_advance": total_adv,
                    "has_notdef": run.has_notdef,
                },
                "review": {
                    "directWriteOk": None,
                    "uniscribeNotepadOk": None,
                    "nativeKhmerOk": None,
                    "reviewerNote": "",
                },
            }
        )

        md_rows.append(
            f"| `{_escape_md_cell(case.case_id)}` "
            f"| `{_escape_md_cell(case.category)}` "
            f"| {_escape_md_cell(case.text)} "
            f"| `{codepoints_str}` "
            f"| {status_label} ({len(run.glyphs)} glyphs, adv `{total_adv}`) "
            f"| `{gids}` "
            f"| `{clusters}` "
            f"| [ ] DW / [ ] Notepad / [ ] Native |"
        )
        notepad_lines.append(f"{case.case_id}: {case.text}  ({codepoints_str})")

    payload = {
        "schemaVersion": 1,
        "fontFile": src.name,
        "familyName": family_name,
        "sha256": font_sha,
        "isVariable": is_variable,
        "variations": active_vars or {},
        "unitsPerEm": upem,
        "uharfbuzzVersion": uharfbuzz_version(),
        "corpusName": corpus.name,
        "reviewedByNative": corpus.reviewed_by_native,
        "cases": structured_cases,
    }
    json_out.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    vars_text = ", ".join(f"{k}={v:g}" for k, v in (active_vars or {}).items()) or "default"
    md_lines = [
        f"# Phase 4.2 — Khmer Shaping Comparison ({family_name})",
        "",
        f"- **Font file:** `{src.name}` (SHA-256: `{font_sha}`)",
        f"- **Variable:** `{is_variable}` (axes: `{vars_text}`) · **UPM:** `{upem}`",
        f"- **HarfBuzz (`uharfbuzz`):** `{uharfbuzz_version()}`",
        f"- **Corpus:** `{corpus.name}` (`reviewedByNative={str(corpus.reviewed_by_native).lower()}`)",
        f"- **Structured JSON:** `{json_out.name}`",
        "",
        "> **Note:** Corpus classifications and linguistic validation remain provisional pending native Khmer reader review (I9).",
        "",
        "## Shaping Table (HarfBuzz Telemetry & Visual Checklist)",
        "",
        "| Case ID | Category | Khmer Text | Codepoints | HarfBuzz Status | Glyph IDs | Clusters | Visual / Native Check |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        *md_rows,
        "",
        "## Copy-Paste Block for Notepad / Word (Uniscribe & DirectWrite Check)",
        "",
        "```text",
        *notepad_lines,
        "```",
        "",
    ]
    md_out.write_text("\n".join(md_lines), encoding="utf-8")
    return md_out, json_out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate Markdown (.md) + JSON (.json) Khmer shaping comparison reports."
    )
    parser.add_argument("font_path", help="Path to a .ttf or .otf font file.")
    parser.add_argument(
        "--output",
        default="out/khmer-rendering-comparison.md",
        help="Output Markdown file path (default: out/khmer-rendering-comparison.md).",
    )
    parser.add_argument(
        "--json-output",
        default=None,
        help="Optional JSON output path (defaults to replacing .md with .json).",
    )
    parser.add_argument("--corpus", default=None, help="Optional custom shaping corpus JSON path.")
    parser.add_argument("--wght", type=float, default=None, help="Optional wght axis for variable fonts.")
    parser.add_argument("--wdth", type=float, default=None, help="Optional wdth axis for variable fonts.")
    args = parser.parse_args(argv)

    variations: dict[str, float] = {}
    if args.wght is not None:
        variations["wght"] = args.wght
    if args.wdth is not None:
        variations["wdth"] = args.wdth

    md_path, json_path = generate_comparison_reports(
        args.font_path,
        args.output,
        output_json_path=args.json_output,
        corpus_path=args.corpus,
        variations=variations or None,
    )
    print(f"Markdown report written to: {md_path}")
    print(f"JSON report written to    : {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
