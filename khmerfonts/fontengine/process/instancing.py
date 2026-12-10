"""Operation 1: static instance of a variable font (architecture.md, section 7.5).

Uses the public ``fontTools.varLib.instancer.instantiateVariableFont``. Every design
axis must be pinned to an explicit value inside its range, so nothing is clamped or
defaulted silently. The input font is never modified.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

from khmerfonts.errors import BuildError
from khmerfonts.fontengine.process.common import layout_signature
from khmerfonts.logging_setup import get_logger

logger = get_logger(__name__)

VARIATION_TABLES: tuple[str, ...] = ("fvar", "gvar", "avar", "HVAR", "VVAR", "MVAR", "cvar")
PRESERVED_NAME_IDS: tuple[int, ...] = (0, 13, 14)


def is_variable(font: TTFont) -> bool:
    return "fvar" in font


def validate_axes(font: TTFont, axes: Mapping[str, float]) -> dict[str, float]:
    """Check ``axes`` against the font's ``fvar`` table and return clean float values."""
    if not is_variable(font):
        raise BuildError(
            "The font is not a variable font (no 'fvar' table); axis values cannot be applied",
            code="INSTANCING_NOT_VARIABLE",
        )
    if not axes:
        raise BuildError(
            "A variable font needs a value for every design axis; none were given",
            code="INSTANCING_AXES_MISSING",
        )
    fvar_axes = {axis.axisTag: axis for axis in font["fvar"].axes}

    unknown = sorted(set(axes) - set(fvar_axes))
    if unknown:
        raise BuildError(
            f"Unknown axis tag(s) {', '.join(unknown)}; the font defines: "
            f"{', '.join(sorted(fvar_axes))}",
            code="INSTANCING_UNKNOWN_AXIS",
            detail=", ".join(unknown),
        )
    missing = sorted(set(fvar_axes) - set(axes))
    if missing:
        raise BuildError(
            f"Axis value(s) missing for: {', '.join(missing)}; every axis must be pinned",
            code="INSTANCING_AXES_MISSING",
            detail=", ".join(missing),
        )

    clean: dict[str, float] = {}
    for tag, raw in axes.items():
        axis = fvar_axes[tag]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
            raise BuildError(
                f"Axis '{tag}' needs a finite number, got {raw!r}",
                code="INSTANCING_INVALID_AXIS_VALUE",
                detail=tag,
            )
        value = float(raw)
        if not axis.minValue <= value <= axis.maxValue:
            raise BuildError(
                f"Axis '{tag}' value {value:g} is outside the font's range "
                f"{axis.minValue:g}..{axis.maxValue:g}",
                code="INSTANCING_AXIS_OUT_OF_RANGE",
                detail=tag,
            )
        clean[tag] = value
    return clean


def _name_text(font: TTFont, name_id: int) -> list[str]:
    return sorted(
        record.toUnicode() for record in font["name"].names if record.nameID == name_id
    )


def instantiate_static(
    font: TTFont,
    axes: Mapping[str, float],
) -> tuple[TTFont, list[str]]:
    """Return ``(static_font, changes)``; the input font is left untouched."""
    values = validate_axes(font, axes)
    if "CFF2" in font:
        raise BuildError(
            "Variable fonts with CFF2 outlines are not supported; only 'glyf' variable "
            "fonts can be instanced",
            code="INSTANCING_UNSUPPORTED_OUTLINES",
        )

    before_layout = layout_signature(font)
    before_names = {name_id: _name_text(font, name_id) for name_id in PRESERVED_NAME_IDS}
    before_tables = set(font.keys())

    try:
        static_font = instancer.instantiateVariableFont(
            font,
            values,
            inplace=False,
            static=True,
            updateFontNames=False,
        )
    except Exception as exc:  # fontTools raises ValueError, NotImplementedError, ...
        raise BuildError(
            f"fontTools could not instantiate the font at {values}: {exc}",
            code="INSTANCING_FAILED",
            detail=str(exc),
        ) from exc

    leftover = [tag for tag in VARIATION_TABLES if tag in static_font]
    if leftover:
        raise BuildError(
            f"Instancing left variation table(s) in the font: {', '.join(leftover)}",
            code="INSTANCING_INCOMPLETE",
            detail=", ".join(leftover),
        )

    names_before_cleanup = len(static_font["name"].names)
    static_font["name"].removeUnusedNames(static_font)
    removed_names = names_before_cleanup - len(static_font["name"].names)

    after_layout = layout_signature(static_font)
    changed = sorted(key for key in before_layout if before_layout[key] != after_layout[key])
    if changed:
        raise BuildError(
            "Instancing changed shaping data that must stay identical: " + ", ".join(changed),
            code="INSTANCING_LAYOUT_CHANGED",
            detail=", ".join(changed),
        )
    for name_id, expected in before_names.items():
        if _name_text(static_font, name_id) != expected:
            raise BuildError(
                f"Instancing changed name ID {name_id} (copyright/licence records must be kept)",
                code="INSTANCING_METADATA_CHANGED",
                detail=str(name_id),
            )

    removed_tables = sorted(before_tables - set(static_font.keys()))
    pinned = ", ".join(f"{tag}={value:g}" for tag, value in sorted(values.items()))
    changes = [
        f"pinned axes: {pinned}",
        f"removed tables: {', '.join(removed_tables) or 'none'}",
        f"removed {removed_names} unused name record(s)",
        f"OS/2 usWeightClass={static_font['OS/2'].usWeightClass}, "
        f"usWidthClass={static_font['OS/2'].usWidthClass}",
        "GSUB, GPOS, GDEF, glyph order and cmap unchanged",
    ]
    logger.debug("Instanced font: %s", "; ".join(changes))
    return static_font, changes
