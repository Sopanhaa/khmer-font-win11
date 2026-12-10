# Phase 4.2 — Khmer Shaping Comparison (Noto Sans Khmer)

- **Font file:** `NotoSansKhmer-VariableFont_wdth,wght.ttf` (SHA-256: `11bf134a57ea20eabcc00150c7d59c056266b45e92f6401f4558d7af6869f8fe`)
- **Variable:** `True` (axes: `wght=400, wdth=100`) · **UPM:** `1000`
- **HarfBuzz (`uharfbuzz`):** `0.57.0`
- **Corpus:** `khmer-basic` (`reviewedByNative=false`)
- **Structured JSON:** `noto-rendering-comparison.json`

> **Note:** Corpus classifications and linguistic validation remain provisional pending native Khmer reader review (I9).

## Shaping Table (HarfBuzz Telemetry & Visual Checklist)

| Case ID | Category | Khmer Text | Codepoints | HarfBuzz Status | Glyph IDs | Clusters | Visual / Native Check |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `single_consonant` | `base` | ក | `U+1780` | OK (1 glyphs, adv `636`) | `[49]` | `[0]` | [ ] DW / [ ] Notepad / [ ] Native |
| `pre_base_coeng_ro` | `pref` | ត្រី | `U+178F U+17D2 U+179A U+17B8` | OK (3 glyphs, adv `922`) | `[220, 65, 109]` | `[0, 0, 0]` | [ ] DW / [ ] Notepad / [ ] Native |
| `below_base_coeng` | `blwf` | ខ្មែរ | `U+1781 U+17D2 U+1798 U+17C2 U+179A` | OK (4 glyphs, adv `1211`) | `[132, 50, 216, 78]` | `[0, 0, 0, 4]` | [ ] DW / [ ] Notepad / [ ] Native |
| `post_base_coeng` | `pstf` | ស្យ | `U+179F U+17D2 U+1799` | OK (2 glyphs, adv `1226`) | `[83, 218]` | `[0, 0]` | [ ] DW / [ ] Notepad / [ ] Native |
| `above_base_robat` | `abvf` | ព័ន្ធ | `U+1796 U+17D0 U+1793 U+17D2 U+1792` | OK (4 glyphs, adv `1270`) | `[74, 156, 69, 208]` | `[0, 0, 2, 2]` | [ ] DW / [ ] Notepad / [ ] Native |
| `above_base_robat_sign` | `abvf` | ក៌ | `U+1780 U+17CC` | OK (2 glyphs, adv `636`) | `[49, 148]` | `[0, 0]` | [ ] DW / [ ] Notepad / [ ] Native |
| `split_vowel_oe` | `split_vowel` | សើ | `U+179F U+17BE` | OK (3 glyphs, adv `1216`) | `[131, 83, 109]` | `[0, 0, 0]` | [ ] DW / [ ] Notepad / [ ] Native |
| `split_vowel_au` | `split_vowel` | សៅ | `U+179F U+17C5` | OK (2 glyphs, adv `1504`) | `[131, 303]` | `[0, 0]` | [ ] DW / [ ] Notepad / [ ] Native |
| `gpos_above_below_marks` | `gpos_mark` | សួស្តី | `U+179F U+17BD U+179F U+17D2 U+178F U+17B8` | OK (5 glyphs, adv `1856`) | `[83, 119, 83, 204, 109]` | `[0, 0, 2, 2, 2]` | [ ] DW / [ ] Notepad / [ ] Native |
| `register_shifter_zwnj` | `zwnj` | ប៉‌ី | `U+1794 U+17C9 U+200C U+17B8` | OK (4 glyphs, adv `635`) | `[70, 141, 3, 109]` | `[0, 0, 2, 2]` | [ ] DW / [ ] Notepad / [ ] Native |
| `double_subscript` | `blwf` | ស្ត្រី | `U+179F U+17D2 U+178F U+17D2 U+179A U+17B8` | OK (4 glyphs, adv `1215`) | `[220, 83, 204, 109]` | `[0, 0, 0, 0]` | [ ] DW / [ ] Notepad / [ ] Native |
| `dotted_circle_invalid` | `invalid_cluster` | ◌ុ | `U+25CC U+17BB` | OK (2 glyphs, adv `635`) | `[384, 115]` | `[0, 0]` | [ ] DW / [ ] Notepad / [ ] Native |

## Copy-Paste Block for Notepad / Word (Uniscribe & DirectWrite Check)

```text
single_consonant: ក  (U+1780)
pre_base_coeng_ro: ត្រី  (U+178F U+17D2 U+179A U+17B8)
below_base_coeng: ខ្មែរ  (U+1781 U+17D2 U+1798 U+17C2 U+179A)
post_base_coeng: ស្យ  (U+179F U+17D2 U+1799)
above_base_robat: ព័ន្ធ  (U+1796 U+17D0 U+1793 U+17D2 U+1792)
above_base_robat_sign: ក៌  (U+1780 U+17CC)
split_vowel_oe: សើ  (U+179F U+17BE)
split_vowel_au: សៅ  (U+179F U+17C5)
gpos_above_below_marks: សួស្តី  (U+179F U+17BD U+179F U+17D2 U+178F U+17B8)
register_shifter_zwnj: ប៉‌ី  (U+1794 U+17C9 U+200C U+17B8)
double_subscript: ស្ត្រី  (U+179F U+17D2 U+178F U+17D2 U+179A U+17B8)
dotted_circle_invalid: ◌ុ  (U+25CC U+17BB)
```
