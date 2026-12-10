# Khmer Character Set Review (Phase 2b — I9 / Q12)

**Project:** Khmer-System-Fonts-Win11
**Date:** 2026-12-09
**Reviewed File:** `data/khmer-codepoints.json` (generated from Python `unicodedata`, UCD `16.0.0`)

---

## 1. Inventory Verification

| Block / Group | Count in `data/khmer-codepoints.json` | Verified Against UCD `16.0.0` |
| --- | --- | --- |
| Khmer (`U+1780..U+17FF`) | 114 assigned characters | Matches (`114` assigned) |
| Khmer Symbols (`U+19E0..U+19FF`) | 32 assigned characters | Matches (`32` assigned) |
| Auxiliary shaping controls (`U+200B`, `U+200C`, `U+200D`, `U+25CC`) | 4 characters | Matches Microsoft Khmer OpenType guide |
| **Total** | **150** | **0 discrepancies** |

---

## 2. Classification Breakdown & Technical Assessment

### 2.1 Currently `required` (78 code points)

| Range | Group | Count | Technical Assessment |
| --- | --- | --- | --- |
| `U+1780..U+17A2` | Consonants (`KA`..`QA`) | 35 | Essential; all 35 consonants form base & coeng clusters. |
| `U+17B6..U+17C5` | Dependent vowel signs | 16 | Essential; includes 5 split vowels (`U+17BE..U+17C0`, `U+17C4..U+17C5`). |
| `U+17C6..U+17D3`, `U+17DD` | Syllable signs | 15 | **Verified (Unicode Ch. 16) + Needs native review:** `U+17C6..U+17D0`, `U+17D2` (`COENG`) are core modern signs. By contrast, Unicode Chapter 16 defines `U+17DD` (`ATTHACAN`) as a *"rarely used, mostly obsolete diacritic sign"*, `U+17D3` (`BATHAMASAT`) as an *"obsolete/historic lunar date sign"* discouraged for modern text processing, and `U+17D1` (`VIRIAM`) as vowel-suppression for Indic/Pali usage. Legacy `Khmer-Regular.ttf` omits `U+17DD`, while `Leelawadee UI` and `Noto Sans Khmer` include all 15. |
| `U+17E0..U+17E9` | Khmer digits (`0`..`9`) | 10 | Essential for Khmer numerals. |
| `U+200C`, `U+25CC` | ZWNJ & Dotted Circle | 2 | Essential for Khmer OpenType shaping (`U+200C` suppresses register-shifter ligatures/lowering; `U+25CC` renders invalid clusters). |

### 2.2 Currently `recommended` (25 code points)

| Range | Group | Count | Technical Assessment |
| --- | --- | --- | --- |
| `U+17A5..U+17B3` | Independent vowels | 15 | **Needs native review (see §3):** Several independent vowels (e.g., `U+17A5` ឥ, `U+17A6` ឦ, `U+17A7` ឧ, `U+17AB` ឫ, `U+17AC` ឬ, `U+17AF` ឯ, `U+17B1` ឱ, `U+17B3` ឪ) appear in everyday modern Khmer words, while others (`U+17A8`, `U+17AD`, `U+17AE`, `U+17B2`) are rarer. |
| `U+17D4..U+17D7`, `U+17D9..U+17DA`, `U+17DC` | Punctuation & signs | 7 | **Verified (Unicode Ch. 16) + Needs native review:** Unicode classifies `U+17D7` (`LEK TOO`, `Lm`) as the standard Khmer repetition sign (*maiyamok* equivalent), and `U+17D4` (`KHAN`), `U+17D5` (`BARIYOOSAN`), `U+17D6` (`CAMNUC PII KUUH`) are standard Khmer punctuation; `U+17D9`, `U+17DA`, `U+17DC` are specialized/rare. |
| `U+17DB` | Currency symbol (`RIEL` ៛) | 1 | **Needs native review:** Common in financial/everyday Khmer text; missing in neither `Leelawadee UI` nor `Noto Sans Khmer`, and even present in `segoeui.ttf`. |
| `U+200B`, `U+200D` | ZWSP & ZWJ | 2 | `U+200B` is widespread in legacy Khmer documents for word-boundary hints; `U+200D` is documented in the Microsoft guide. Appropriately `recommended`. |

### 2.3 Currently `optional` (47 code points)

| Range | Group | Count | Technical Assessment |
| --- | --- | --- | --- |
| `U+17A3..U+17A4` | Deprecated independent vowels (`QAQ`, `QAA`) | 2 | Confirmed deprecated in Unicode; `optional` is correct. |
| `U+17B4..U+17B5` | Inherent vowels (`AQ`, `AA`) | 2 | Confirmed discouraged in Unicode & shaping guide; `optional` is correct. |
| `U+17D8` | `BEYYAL` | 1 | Confirmed discouraged in Unicode; `optional` is correct. |
| `U+17F0..U+17F9` | Numeric symbols (`LEK ATTAK`) | 10 | Specialized divination/astrological numerals; `optional` is correct. |
| `U+19E0..U+19FF` | Khmer Symbols | 32 | Lunar-calendar date symbols; `optional` is correct. |

---

## 3. Items Requiring Native Khmer Reader Review (Open under I9 / Q12)

Because character requirements must not be invented without linguistic verification, the following questions are formally flagged for a native Khmer reader before any change is made to `data/khmer-codepoints.json`:

1. **Promotions from `recommended` to `required`:**
   - Should standard punctuation `U+17D4` (។), `U+17D5` (៕), `U+17D6` (៖), and `U+17D7` (ៗ, repetition mark) be `required` rather than `recommended`?
   - Should everyday independent vowels (e.g., `U+17A5`–`U+17A7`, `U+17AA`–`U+17AC`, `U+17AF`–`U+17B1`, `U+17B3` — or all 15 non-deprecated `U+17A5..U+17B3`) be `required`?
   - Should `U+17DB` (៛, Riel currency symbol) be `required`?
2. **Demotions from `required` to `recommended`:**
   - Should rare/Pali-Sanskrit/calendar signs `U+17D1` (`VIRIAM`), `U+17D3` (`BATHAMASAT`), and `U+17DD` (`ATTHACAN`) remain `required` (enforcing full modern font support like `Leelawadee UI` and `Noto Sans Khmer`), or move to `recommended`?
3. **Shaping test corpus review (for Task 3.7):**
   - Native confirmation is still needed for the Khmer shaping corpus strings covering all three coeng placement types (below-base, left-arm coeng RO, right-arm), all five split vowels (`U+17BE..U+17C0`, `U+17C4..U+17C5`), double subscripts, register shifters with and without `U+200C`, and dotted-circle (`U+25CC`) invalid clusters.

---

## 4. Impact on Phase 3.6–3.8

- **No blocking defect for Phase 3.6 (Inferred):** Modern recommended source fonts (`Noto Sans Khmer`) pass all `150/150` entries as-is, so `data/khmer-codepoints.json` does not block pipeline implementation (Tasks 3.6–3.8). Any adjustments from native Khmer review can be applied directly to `data/khmer-codepoints.json` without changing validator logic.

## 5. Primary References

- The Unicode Consortium, *The Unicode Standard — Southeast Asia (Khmer, U+1780–U+17FF)*, Chapter 16 — <https://www.unicode.org/versions/Unicode16.0.0/core-spec/chapter-16/>
- Python `unicodedata` (UCD `16.0.0`) and [`data/khmer-codepoints.json`](../data/khmer-codepoints.json)
