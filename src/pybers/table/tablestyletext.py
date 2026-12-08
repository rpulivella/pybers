# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table style as text: each line, flag, band and section style as a CSS declaration.

What `pybers show` prints and `pybers update --table-style` reads, so a table's style
pastes back. A line's longhand, such as `table-outline-color`, changes one part, and a
section's box is one declaration per property, such as `header-rows-padding`, each
value written as `--cell-style` writes it. A section's paragraph style is its named
style, `body-paragraph-style: Lorem`, then each override as `body-text-align`, written
as `--paragraph-style` writes it, and naming a style clears the section's overrides.
"""

import re
from dataclasses import replace
from decimal import Decimal
from typing import Any

from pybers.absence import MIXED
from pybers.color.colors import Color, ColorError
from pybers.errors import composeChoiceRejection, composeRejection
from pybers.format.text import splitDeclarations
from pybers.style.cells import CellStyle, CellStyleProperty, updateCellStyles
from pybers.style.fills import Fill
from pybers.style.strokes import (
    Stroke,
    StrokeError,
    StrokeSolid,
    formatStroke,
)
from pybers.style.text import (
    CellStyleError,
    formatCellStyle,
    formatFill,
    parseCellStyle,
    parseFill,
    parseLength,
)
from pybers.style.typography import (
    ParagraphStyle,
    ParagraphStyleApplied,
    TextStyleError,
    updateTextStyle,
)
from pybers.style.typographytext import (
    ParsingTypefaces,
    formatParagraphStyleApplied,
    formatTextStyle,
    parseParagraphStyle,
    parseParagraphStyleApplied,
    textProperties,
)
from pybers.table.headers import TableSection
from pybers.table.tablestyle import (
    TableBand,
    TableLine,
    TableStyle,
    TableStyleError,
    composeBandRejection,
    flagNames,
    sectionFields,
    tableStrokePresets,
)

# Each line's CSS name, in the order the text form writes them.
lineNames: frozendict[str, str] = frozendict({
    "table-outline": "tableOutline",
    "body-horizontal-gridlines": "bodyHorizontalGridlines",
    "body-vertical-gridlines": "bodyVerticalGridlines",
    "header-rows-vertical-gridlines": "headerRowsVerticalGridlines",
    "header-columns-horizontal-gridlines": "headerColumnsHorizontalGridlines",
    "footer-rows-vertical-gridlines": "footerRowsVerticalGridlines",
    "header-rows-horizontal-gridlines": "headerRowsHorizontalGridlines",
    "header-columns-vertical-gridlines": "headerColumnsVerticalGridlines",
    "footer-rows-horizontal-gridlines": "footerRowsHorizontalGridlines",
    "header-rows-separator": "headerRowsSeparator",
    "header-columns-separator": "headerColumnsSeparator",
    "footer-rows-separator": "footerRowsSeparator",
})


# The band's shorthand, a fill or none, and its longhand, the fill alone.
bandName: str = "banded-rows"


# Each section by the name its declarations open with, `header-rows-padding`.
sectionNames: frozendict[str, TableSection] = frozendict({
    "body": TableSection.BODY, "header-rows": TableSection.HEADER_ROW,
    "header-columns": TableSection.HEADER_COLUMN,
    "footer-rows": TableSection.FOOTER_ROW,
})


sectionDeclarations: frozendict[str, tuple[str, CellStyleProperty]] = frozendict({
    f"{name}-{styleProperty.value}": (sectionFields[section].cellStyle, styleProperty)
    for name, section in sectionNames.items() for styleProperty in CellStyleProperty
})
# Each section's named paragraph style, `body-paragraph-style`, by its field.
sectionParagraphDeclarations: frozendict[str, str] = frozendict({
    f"{name}-paragraph-style": sectionFields[section].paragraphStyle
    for name, section in sectionNames.items()
})
# Each override of a section's paragraph style, `body-text-align`, its field and name.
sectionTextDeclarations: frozendict[str, tuple[str, str]] = frozendict({
    f"{name}-{textProperty}": (sectionFields[section].paragraphStyle, textProperty)
    for name, section in sectionNames.items() for textProperty in textProperties
})


bandFillName: str = "banded-rows-background"


longhandPattern: re.Pattern[str] = re.compile(r"(.+)-(width|style|color)")


def formatTableLine(line: TableLine) -> str:
    """Return a line as CSS writes a border, `hidden` before one set to none."""
    stroke = "mixed" if line.stroke is MIXED else formatStroke(
        line.stroke, tableStrokePresets
    )
    return stroke if line.visible else f"hidden {stroke}"


def formatTableBand(band: TableBand) -> str:
    """Return a band as its fill, `hidden` before one banding is off but keeps."""
    fill = formatFill(band.fill)
    return fill if band.visible else f"hidden {fill}"


def parseBandFill(text: str, name: str) -> Fill:
    """Return the fill a band's text specifies, rejecting text that is not one."""
    try:
        return parseFill(text, name)
    except CellStyleError as exc:
        raise TableStyleError(str(exc)) from exc


def parseTableBand(text: str, band: TableBand, name: str) -> TableBand:
    """Return a band from `none`, a fill, or `hidden` and a fill, as `show` prints."""
    if text == "none":
        return replace(band, visible=False)
    hidden, _, rest = text.partition(" ")
    if hidden == "hidden":
        return TableBand(False, parseBandColor(rest.strip(), band, name))
    return TableBand(True, parseBandColor(text, band, name))


def parseBandColor(text: str, band: TableBand, name: str) -> Fill:
    """Return a band's color, or the other fill the table already holds, as written."""
    fill = parseBandFill(text, name)
    if isinstance(fill, Color) or fill == band.fill:
        return fill
    raise TableStyleError(composeBandRejection(fill))


def formatTableStyle(tableStyle: TableStyle) -> list[str]:
    """Return each line a table draws as one CSS declaration, the outline first."""
    declarations = [
        f"{name}: {formatTableLine(getattr(tableStyle, field))}"
        for name, field in lineNames.items()
    ]
    flags = [
        f"{name}: {'yes' if getattr(tableStyle, field) else 'no'}"
        for name, field in flagNames.items()
    ]
    band = f"{bandName}: {formatTableBand(tableStyle.bandedRows)}"
    boxes = [
        f"{name}-{styleProperty.value}: {formatSectionProperty(box, styleProperty)}"
        for name, section in sectionNames.items()
        for box in (getattr(tableStyle, sectionFields[section].cellStyle),)
        for styleProperty in CellStyleProperty
    ]
    texts = [
        declaration for name, section in sectionNames.items()
        for declaration in formatSectionText(
            name, getattr(tableStyle, sectionFields[section].paragraphStyle)
        )
    ]
    return [declarations[0], *flags, *declarations[1:], band, *boxes, *texts]


def formatSectionText(name: str, applied: ParagraphStyleApplied) -> list[str]:
    """Return a section's paragraph style: its named style, then each override."""
    named = formatParagraphStyleApplied(replace(applied, variation=None))
    overrides = [] if applied.variation is None else formatTextStyle(applied.variation)
    return [
        f"{name}-paragraph-style: {named}",
        *(f"{name}-{declaration}" for declaration in overrides),
    ]


def formatSectionProperty(box: CellStyle, styleProperty: CellStyleProperty) -> str:
    """Return one property of a section's box as `--cell-style` writes its value."""
    field = styleProperty.fieldName
    stated = CellStyle(**{field: getattr(box, field)})
    return formatCellStyle(stated).partition(": ")[2]


def parseLineStyle(text: str, line: TableLine, name: str) -> TableLine:
    """Return a line given a style keyword, `none` hiding it and keeping its stroke."""
    if text == "none":
        return replace(line, visible=False)
    if text not in tableStrokePresets:
        raise composeChoiceRejection(
            TableStyleError, text, "a line style", [*tableStrokePresets, "none"]
        )
    if line.stroke is MIXED:
        raise TableStyleError(composeRejection(
            f"The {name}", "stores a different stroke in each band",
            "Give its width, style and color together",
        ))
    pattern, cap, join = tableStrokePresets[text]
    return TableLine(True, replace(line.stroke, pattern=pattern, cap=cap, join=join))


def parseLineShorthand(text: str, line: TableLine, name: str) -> TableLine:
    """Return a line from `none`, or `width style color` as CSS writes a border.

    `hidden` before a stroke hides the line keeping that stroke, and `mixed` keeps
    an outline's differing strokes, so whatever `pybers show` prints reads back.
    """
    words = text.split()
    visible = not (words and words[0] == "hidden")
    stroke = words[1:] if not visible else words
    if words == ["none"]:
        return replace(line, visible=False)
    if stroke == ["mixed"] and line.stroke is MIXED:
        return TableLine(visible, MIXED)
    if len(stroke) != 3:
        raise TableStyleError(composeRejection(
            f"The {name} {text!r}", "is not none, or a width, a style and a color",
            "Write it as `1pt solid black`",
        ))
    width, style, color = stroke
    shown = parseLineStyle(style, TableLine(True, Stroke(
        width=parseLineWidth(width, name), color=parseLineColor(color, name),
        pattern=StrokeSolid(),
    )), name)
    return replace(shown, visible=visible)


def parseLineWidth(text: str, name: str) -> Decimal:
    """Return a line's width in points, rejecting anything else."""
    try:
        return parseLength(text, name)
    except CellStyleError as exc:
        raise TableStyleError(str(exc)) from exc


def parseLineColor(text: str, name: str) -> Color:
    """Return a line's color, rejecting text that is not one."""
    try:
        return Color.parse(text)
    except ColorError as exc:
        raise TableStyleError(str(exc)) from exc


def parseLonghand(
    part: str, text: str, line: TableLine, name: str
) -> TableLine:
    """Return a line with one part changed: its width, style or color."""
    if part == "style":
        return parseLineStyle(text, line, name)
    if line.stroke is MIXED:
        raise TableStyleError(composeRejection(
            f"The {name}", "stores a different stroke in each band",
            "Give its width, style and color together",
        ))
    try:
        stroke = (
            replace(line.stroke, width=parseLineWidth(text, name)) if part == "width"
            else replace(line.stroke, color=parseLineColor(text, name))
        )
    except StrokeError as exc:
        raise TableStyleError(str(exc)) from exc
    return TableLine(line.visible, stroke)


def parseSectionName(text: str, name: str) -> str:
    """Return the named style a `body-paragraph-style` value specifies, quoted or not.
    """
    parsed = parseParagraphStyleApplied(text)
    if not isinstance(parsed, ParagraphStyleApplied) or parsed.variation is not None:
        raise TableStyleError(composeRejection(
            f"The {name} {text!r}", "is not one named style",
            "Give each override as its own declaration, such as "
            f"{name.removesuffix('paragraph-style')}text-align",
        ))
    return parsed.name


def parseTableStyle(
    text: str, tableStyle: TableStyle, typefaces: ParsingTypefaces = None
) -> TableStyle:
    """Return a table style with CSS declarations applied to it.

    `table-outline: 1pt dashed black; body-vertical-gridlines: none`. A longhand such
    as `table-outline-color` changes one part, and the rest stays as it is. A font a
    section's paragraph style names is chosen among `typefaces`.
    """
    head, declarations = splitDeclarations(text)
    firstName, _, firstValue = head.partition(":")
    changed = tableStyle
    seen: set[str] = set()
    # Parsed together, since a font-family and a font-weight choose one font.
    overrides: dict[str, list[str]] = {}
    for name, value in [(firstName.strip(), firstValue.strip()), *declarations]:
        if name in seen:
            raise TableStyleError(composeRejection(
                f"The property {name}", "is stated twice", "State it once"
            ))
        seen.add(name)
        if name in flagNames:
            if value not in ("yes", "no"):
                raise composeChoiceRejection(
                    TableStyleError, value, f"a {name} value", ["yes", "no"]
                )
            flag: dict[str, Any] = {flagNames[name]: value == "yes"}
            changed = replace(changed, **flag)
            continue
        if name in (bandName, bandFillName):
            band = changed.bandedRows
            changed = replace(changed, bandedRows=(
                parseTableBand(value, band, name) if name == bandName
                else replace(band, fill=parseBandColor(value, band, name))
            ))
            continue
        if name in sectionParagraphDeclarations:
            field = sectionParagraphDeclarations[name]
            held: ParagraphStyleApplied = getattr(changed, field)
            styleName = parseSectionName(value, name)
            named: dict[str, Any] = {field: (
                replace(held, variation=None) if styleName == held.name
                else ParagraphStyleApplied(styleName)
            )}
            changed = replace(changed, **named)
            continue
        if name in sectionTextDeclarations:
            field, textProperty = sectionTextDeclarations[name]
            overrides.setdefault(field, []).append(f"{textProperty}: {value}")
            continue
        if name in sectionDeclarations:
            field, styleProperty = sectionDeclarations[name]
            try:
                stated = parseCellStyle(f"{styleProperty.value}: {value}")
            except CellStyleError as exc:
                raise TableStyleError(str(exc)) from exc
            box = updateCellStyles(stated or CellStyle(), getattr(changed, field))
            section: dict[str, Any] = {field: box}
            changed = replace(changed, **section)
            continue
        longhand = longhandPattern.fullmatch(name)
        if name in lineNames:
            field = lineNames[name]
            line = parseLineShorthand(value, getattr(changed, field), name)
        elif longhand is not None and longhand[1] in lineNames:
            field = lineNames[longhand[1]]
            line = parseLonghand(longhand[2], value, getattr(changed, field), name)
        else:
            raise composeChoiceRejection(
                TableStyleError, name, "a table style property", [
                    *lineNames, *flagNames, bandName, bandFillName,
                    *sectionDeclarations, *sectionParagraphDeclarations,
                    *sectionTextDeclarations,
                    *(f"{line}-{part}" for line in lineNames
                      for part in ("width", "style", "color")),
                ],
            )
        update: dict[str, Any] = {field: line}
        changed = replace(changed, **update)
    for field, given in overrides.items():
        held = getattr(changed, field)
        try:
            parsed = parseParagraphStyle("; ".join(given), typefaces)
        except TextStyleError as exc:
            raise TableStyleError(str(exc)) from exc
        overridden: dict[str, Any] = {field: replace(held, variation=updateTextStyle(
            held.variation or ParagraphStyle(), parsed
        ))}
        changed = replace(changed, **overridden)
    return changed


__all__ = [
    "bandFillName", "bandName", "formatTableBand", "formatTableLine",
    "formatTableStyle", "lineNames", "parseTableStyle", "sectionDeclarations",
    "sectionNames", "sectionParagraphDeclarations", "sectionTextDeclarations",
]
