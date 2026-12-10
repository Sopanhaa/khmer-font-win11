"""Small helpers shared by the processing operations."""

from __future__ import annotations

import copy
import hashlib
import io
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont

from khmerfonts.fontengine.layout import inspect_layout
from khmerfonts.model import TableLayoutSummary


def clone_font(font: TTFont) -> TTFont:
    """Return an independent in-memory copy; the argument is never modified."""
    return copy.deepcopy(font)


def serialize_font(font: TTFont) -> bytes:
    """Compile a font to bytes.

    Set ``font.recalcTimestamp = False`` first, otherwise ``head.modified`` is
    refreshed on every call and the bytes are not reproducible.
    """
    buffer = io.BytesIO()
    font.save(buffer)
    return buffer.getvalue()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: str | Path) -> str:
    """SHA-256 of a file, read in binary mode only."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _table_signature(font: TTFont, tag: str, summary: TableLayoutSummary) -> dict[str, Any]:
    lookup_count = 0
    if summary.present:
        lookup_list = getattr(font[tag].table, "LookupList", None)
        lookup_count = len(lookup_list.Lookup) if lookup_list is not None else 0
    return {
        "present": summary.present,
        "scripts": {
            script: {lang: list(features) for lang, features in sorted(langs.items())}
            for script, langs in sorted(summary.scripts.items())
        },
        "features": list(summary.features),
        "lookup_types": list(summary.lookup_types),
        "lookup_count": lookup_count,
    }


def layout_signature(font: TTFont) -> dict[str, Any]:
    """Comparable summary of GSUB, GPOS, GDEF, glyph order and cmap.

    Operations that must not change shaping (instancing, renaming) are checked by
    comparing the signature before and after.
    """
    layout, _ = inspect_layout(font)
    return {
        "GSUB": _table_signature(font, "GSUB", layout.gsub),
        "GPOS": _table_signature(font, "GPOS", layout.gpos),
        "GDEF": layout.gdef.to_dict(),
        "glyph_order": list(font.getGlyphOrder()),
        "cmap": dict(font.getBestCmap() or {}),
    }
