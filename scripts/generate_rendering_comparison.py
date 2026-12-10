"""Phase 4.2 (I5) & 4.4 (I9): Generate a self-contained HTML DirectWrite vs. HarfBuzz comparison sheet.

Embeds the target font via base64 ``@font-face`` so it renders live in Microsoft Edge / Chrome
(DirectWrite) without installing anything to Windows or modifying the Registry.
"""

from __future__ import annotations

import argparse
import base64
import html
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


def _font_mime_and_format(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    if suffix == ".otf":
        return "font/otf", "opentype"
    return "font/ttf", "truetype"


def generate_comparison_html(
    font_path: str | Path,
    output_path: str | Path,
    *,
    corpus_path: str | Path | None = None,
    reference_fonts: tuple[str, ...] = ("Leelawadee UI", "Khmer UI"),
    variations: dict[str, float] | None = None,
) -> Path:
    """Generate a standalone HTML comparison report for DirectWrite/Uniscribe vs. HarfBuzz."""
    src = Path(font_path).resolve()
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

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

    mime, fmt = _font_mime_and_format(src)
    b64_font = base64.b64encode(font_bytes).decode("ascii")

    rows_html: list[str] = []
    structured_cases: list[dict[str, Any]] = []
    for case in corpus.cases:
        run = shape_with_hb_font(hb_font, upem, case.text)
        gids = [g.glyph_id for g in run.glyphs]
        clusters = [g.cluster for g in run.glyphs]
        total_adv = sum(g.x_advance for g in run.glyphs)
        codepoints_str = " ".join(f"U+{ord(ch):04X}" for ch in case.text)

        structured_cases.append(
            {
                "id": case.case_id,
                "category": case.category,
                "text": case.text,
                "codepoints": codepoints_str,
                "harfbuzz": {
                    "glyph_count": len(run.glyphs),
                    "glyph_ids": gids,
                    "clusters": clusters,
                    "total_x_advance": total_adv,
                    "has_notdef": run.has_notdef,
                },
            }
        )

        ref_cells = "".join(
            f'<td class="specimen" style="font-family: \'{html.escape(ref)}\', sans-serif;">'
            f'<div class="lg">{html.escape(case.text)}</div>'
            f'<div class="sm">{html.escape(case.text)}</div>'
            f"</td>"
            for ref in reference_fonts
        )

        notdef_badge = (
            '<span class="badge fail">.notdef</span>'
            if run.has_notdef
            else '<span class="badge ok">OK</span>'
        )
        rows_html.append(
            f'<tr data-case-id="{html.escape(case.case_id)}">'
            f"<td><strong>{html.escape(case.case_id)}</strong><br>"
            f'<span class="meta">{html.escape(case.category)}</span><br>'
            f'<code class="cp">{html.escape(codepoints_str)}</code><br>'
            f'<span class="notes">{html.escape(case.notes)}</span></td>'
            f'<td class="specimen target-font">'
            f'<div class="lg">{html.escape(case.text)}</div>'
            f'<div class="sm">{html.escape(case.text)}</div>'
            f"</td>"
            f"{ref_cells}"
            f"<td class=\"hb\">"
            f"{notdef_badge} <code>{len(run.glyphs)} glyphs</code><br>"
            f"<code>gids: {gids}</code><br>"
            f"<code>clusters: {clusters}</code><br>"
            f"<code>adv: {total_adv} (upem {upem})</code>"
            f"</td>"
            f'<td class="review">'
            f'<label><input type="checkbox" class="chk-dw"> DirectWrite OK</label><br>'
            f'<label><input type="checkbox" class="chk-uni"> Uniscribe/Notepad OK</label><br>'
            f'<label><input type="checkbox" class="chk-native"> Native Khmer OK</label><br>'
            f'<input type="text" class="note-input" placeholder="Reviewer note...">'
            f"</td>"
            f"</tr>"
        )

    ref_headers = "".join(
        f"<th>Windows Reference: {html.escape(ref)}</th>" for ref in reference_fonts
    )
    meta_json = json.dumps(
        {
            "fontFile": src.name,
            "familyName": family_name,
            "sha256": font_sha,
            "isVariable": is_variable,
            "variations": active_vars or {},
            "uharfbuzzVersion": uharfbuzz_version(),
            "corpusName": corpus.name,
            "reviewedByNative": corpus.reviewed_by_native,
            "cases": structured_cases,
        },
        ensure_ascii=False,
    )

    doc = f"""<!DOCTYPE html>
<html lang="km">
<head>
<meta charset="utf-8">
<title>Phase 4.2 Khmer Rendering Comparison — {html.escape(family_name)}</title>
<style>
@font-face {{
  font-family: 'KFS-Target-Font';
  src: url('data:{mime};base64,{b64_font}') format('{fmt}');
  font-weight: 100 900;
  font-style: normal;
}}
body {{ font-family: 'Segoe UI', system-ui, sans-serif; margin: 24px; color: #1f2937; background: #f9fafb; }}
h1 {{ margin-bottom: 4px; }}
.banner {{ background: #fef3c7; border: 1px solid #f59e0b; padding: 10px 14px; border-radius: 6px; margin: 12px 0 18px; font-size: 13px; }}
.meta-bar {{ font-size: 13px; color: #4b5563; margin-bottom: 16px; }}
table {{ width: 100%; border-collapse: collapse; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
th, td {{ border: 1px solid #e5e7eb; padding: 10px; vertical-align: top; text-align: left; }}
th {{ background: #f3f4f6; font-size: 13px; }}
.target-font {{ font-family: 'KFS-Target-Font', sans-serif; }}
.specimen .lg {{ font-size: 36px; line-height: 1.5; }}
.specimen .sm {{ font-size: 16px; line-height: 1.6; color: #374151; margin-top: 4px; }}
.meta {{ font-size: 12px; color: #6b7280; }}
.cp {{ font-size: 11px; color: #374151; }}
.notes {{ font-size: 12px; color: #4b5563; }}
.hb {{ font-size: 12px; font-family: Consolas, monospace; }}
.badge {{ display: inline-block; padding: 2px 6px; border-radius: 4px; font-weight: 600; font-size: 11px; }}
.badge.ok {{ background: #dcfce7; color: #166534; }}
.badge.fail {{ background: #fee2e2; color: #991b1b; }}
.review {{ font-size: 12px; min-width: 170px; }}
.note-input {{ width: 95%; margin-top: 6px; font-size: 12px; padding: 4px; }}
button {{ margin-top: 16px; padding: 8px 14px; background: #2563eb; color: #fff; border: none; border-radius: 6px; cursor: pointer; font-size: 13px; }}
</style>
</head>
<body>
<h1>Phase 4.2 — Windows DirectWrite vs. HarfBuzz Khmer Comparison</h1>
<div class="meta-bar">
  <strong>Target Font:</strong> {html.escape(family_name)} (<code>{html.escape(src.name)}</code>, SHA-256 <code>{font_sha[:16]}...</code>) ·
  <strong>Corpus:</strong> <code>{html.escape(corpus.name)}</code> (<code>reviewedByNative={str(corpus.reviewed_by_native).lower()}</code>) ·
  <strong>uharfbuzz:</strong> <code>{html.escape(uharfbuzz_version())}</code>
</div>
<div class="banner">
  <strong>Zero-Install Comparison:</strong> The target font is embedded via base64 <code>@font-face</code> so Microsoft Edge / Chrome renders it directly with <strong>Windows DirectWrite</strong> without installing or modifying system fonts. Corpus severity and linguistic validation remain provisional pending native Khmer reader review (I9).
</div>
<table>
  <thead>
    <tr>
      <th>Case &amp; Codepoints</th>
      <th>Target Font ({html.escape(family_name)})</th>
      {ref_headers}
      <th>HarfBuzz Telemetry</th>
      <th>Visual / Native Review</th>
    </tr>
  </thead>
  <tbody>
    {"".join(rows_html)}
  </tbody>
</table>
<button type="button" onclick="exportReview()">Export Review JSON</button>
<script>
const BASE_META = {meta_json};
function exportReview() {{
  const reviews = [];
  document.querySelectorAll('tbody tr').forEach(tr => {{
    reviews.push({{
      id: tr.dataset.caseId,
      directWriteOk: tr.querySelector('.chk-dw').checked,
      uniscribeNotepadOk: tr.querySelector('.chk-uni').checked,
      nativeKhmerOk: tr.querySelector('.chk-native').checked,
      note: tr.querySelector('.note-input').value
    }});
  }});
  const blob = new Blob([JSON.stringify({{ meta: BASE_META, reviews }}, null, 2)], {{ type: 'application/json' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'khmer-rendering-review.json';
  a.click();
}}
</script>
</body>
</html>
"""
    out.write_text(doc, encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a standalone HTML DirectWrite vs. HarfBuzz Khmer comparison sheet."
    )
    parser.add_argument("font_path", help="Path to a .ttf or .otf font file.")
    parser.add_argument(
        "--output",
        default="out/khmer-rendering-comparison.html",
        help="Output HTML file path (default: out/khmer-rendering-comparison.html).",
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

    out = generate_comparison_html(
        args.font_path,
        args.output,
        corpus_path=args.corpus,
        variations=variations or None,
    )
    print(f"Comparison report written to: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
