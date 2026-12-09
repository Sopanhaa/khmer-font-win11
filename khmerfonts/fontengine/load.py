"""Step 1: Load TrueType (.ttf) and OpenType (.otf) font files safely."""

from __future__ import annotations

from pathlib import Path

from fontTools.ttLib import TTFont, TTLibError

from khmerfonts.errors import FontLoadError
from khmerfonts.logging_setup import get_logger

logger = get_logger(__name__)

SUPPORTED_EXTENSIONS = frozenset({".ttf", ".otf"})
COLLECTION_EXTENSIONS = frozenset({".ttc", ".otc"})
WEB_FONT_EXTENSIONS = frozenset({".woff", ".woff2"})
VALID_SFNT_VERSIONS = frozenset(
    {
        b"\x00\x01\x00\x00",
        b"OTTO",
        b"true",
        b"typ1",
        b"ttcf",
    }
)


def load_font(
    path: str | Path,
    *,
    font_number: int | None = None,
) -> TTFont:
    """Load a TTF or OTF font completely and decode all tables."""
    font_path = Path(path)
    _validate_font_path(font_path, font_number=font_number)

    ttfont_number = font_number if font_number is not None else -1
    try:
        font = TTFont(font_path, lazy=False, fontNumber=ttfont_number)
    except TTLibError as exc:
        raise FontLoadError(
            f"Cannot parse font '{font_path}': {exc}",
            code="FONT_PARSE_ERROR",
            detail=str(font_path),
        ) from exc
    except OSError as exc:
        raise FontLoadError(
            f"Cannot read font '{font_path}': {exc}",
            code="FONT_READ_ERROR",
            detail=str(font_path),
        ) from exc
    except Exception as exc:
        raise FontLoadError(
            f"Unexpected error opening font '{font_path}': {exc}",
            code="FONT_OPEN_ERROR",
            detail=str(font_path),
        ) from exc

    if getattr(font, "flavor", None) is not None:
        flavor = font.flavor
        font.close()
        raise FontLoadError(
            f"Unsupported web font container '{flavor}' in '{font_path}'; only .ttf and .otf are supported",
            code="FONT_UNSUPPORTED_FORMAT",
            detail=str(flavor),
        )

    _decompile_all_tables(font, font_path)
    logger.debug("Loaded font %s (%d tables)", font_path, len(font.keys()))
    return font


def _validate_font_path(font_path: Path, *, font_number: int | None) -> None:
    if not font_path.exists():
        raise FontLoadError(
            f"Font file does not exist: {font_path}",
            code="FONT_NOT_FOUND",
            detail=str(font_path),
        )
    if not font_path.is_file():
        raise FontLoadError(
            f"Font path is not a file: {font_path}",
            code="FONT_NOT_FILE",
            detail=str(font_path),
        )

    suffix = font_path.suffix.lower()
    if suffix in WEB_FONT_EXTENSIONS:
        raise FontLoadError(
            f"Web font format '{suffix}' is not supported: {font_path}",
            code="FONT_UNSUPPORTED_FORMAT",
            detail=suffix,
        )

    if suffix in COLLECTION_EXTENSIONS:
        if font_number is None:
            raise FontLoadError(
                f"Font collection '{font_path}' requires a font_number index",
                code="FONT_COLLECTION_INDEX_REQUIRED",
                detail=str(font_path),
            )
    elif suffix not in SUPPORTED_EXTENSIONS:
        raise FontLoadError(
            f"Unsupported font file extension '{suffix or '<none>'}' for '{font_path}'; expected .ttf or .otf",
            code="FONT_UNSUPPORTED_FORMAT",
            detail=suffix or "<none>",
        )

    if font_number is not None and font_number < 0:
        raise FontLoadError(
            f"font_number must be non-negative, got {font_number}",
            code="FONT_INVALID_INDEX",
            detail=str(font_number),
        )

    try:
        with font_path.open("rb") as fh:
            header = fh.read(4)
    except OSError as exc:
        raise FontLoadError(
            f"Cannot read font '{font_path}': {exc}",
            code="FONT_READ_ERROR",
            detail=str(font_path),
        ) from exc

    if len(header) < 4:
        raise FontLoadError(
            f"Font file is truncated or empty: {font_path}",
            code="FONT_INVALID_HEADER",
            detail=str(font_path),
        )

    if header in (b"wOFF", b"wOF2"):
        raise FontLoadError(
            f"Web font container is not supported: {font_path}",
            code="FONT_UNSUPPORTED_FORMAT",
            detail=header.decode("ascii", errors="replace"),
        )

    if header == b"ttcf" and font_number is None:
        raise FontLoadError(
            f"Font collection '{font_path}' requires a font_number index",
            code="FONT_COLLECTION_INDEX_REQUIRED",
            detail=str(font_path),
        )

    if header not in VALID_SFNT_VERSIONS:
        raise FontLoadError(
            f"File is not a valid TrueType or OpenType font: {font_path}",
            code="FONT_INVALID_HEADER",
            detail=header.hex(),
        )


def _decompile_all_tables(font: TTFont, font_path: Path) -> None:
    table_tags = [tag for tag in font.keys() if tag != "GlyphOrder"]
    if not table_tags:
        font.close()
        raise FontLoadError(
            f"Font file contains no SFNT tables: {font_path}",
            code="FONT_NO_TABLES",
            detail=str(font_path),
        )
    for tag in table_tags:
        try:
            _ = font[tag]
        except Exception as exc:
            font.close()
            raise FontLoadError(
                f"Failed to decode font table '{tag}' in '{font_path}': {exc}",
                code="FONT_CORRUPT_TABLE",
                detail=tag,
            ) from exc
