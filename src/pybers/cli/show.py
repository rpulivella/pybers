# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers show`: a whole document, or every part a selector matches, in full.

The command opens the document, makes at most one `select` call, and never saves.
Each match prints in full, consecutively with a blank line between: a range as its
table narrowed to it, as `formatJsonForm` writes one, and a cell the fields of its JSON
form, in that form's order and under its names, folded onto three lines, its computed
paragraph style only where it differs from its named style. A selector's
JSON is always an array of those forms, which `parseJsonForm` reads back.
`tests/test_cli_show.py` fails when the form gains a field this command does not print.
"""

import functools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields, replace
from itertools import groupby
from pathlib import Path

import click
from rich.console import Group, RenderableType

import pybers
from pybers.cli._common import listSelectorCompletions, showPybersErrors
from pybers.cli._console import showProgress
from pybers.cli._drawables import (
    drawableLabels,
    formatDrawableCounts,
    formatZIndex,
)
from pybers.cli._formats import (
    OutputFormat,
    outputFormatOption,
    showResult,
    showStatus,
)
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._report import (
    BadgeLevel,
    childIndent,
    formatBadge,
    formatCount,
    formatCountShown,
    formatDependentsListed,
    formatFields,
    formatLine,
    formatListed,
    formatParts,
    formatSections,
    formatSegments,
    formatSkip,
    listChildren,
)

type DocumentPart = pybers.Document | pybers.Sheet | pybers.Table | pybers.Cell

# The choices a font's `Numerals:` line reports, which `Features:` therefore omits.
numeralGroups: frozenset[str] = frozenset({"numeral-case", "numeral-spacing"})
# Where a font's `case` places punctuation, as `show typefaces` words it.
capitalForms: dict[bool, str] = {
    True: "raises punctuation", False: "leaves punctuation in place",
}
# The FILE showing the typefaces pybers knows, so a file of that name is `./typefaces`.
typefacesFile: str = "typefaces"


def formatControl(control: pybers.CellControl | None) -> str:
    """Return a control as its text form, which `pybers set --cell-control` reads."""
    return "none" if control is None else pybers.formatCellControl(control)


def formatCellStyle(cellStyle: pybers.CellStyle | None) -> str:
    """Return a cell style as its text form, which `pybers set --cell-style` reads."""
    shown = None if cellStyle is None else pybers.formatCellStyle(cellStyle)
    return shown or "none"


def formatParagraphStyle(applied: pybers.ParagraphStyleApplied | None) -> str:
    """Return a cell's paragraph style as `pybers set --paragraph-style` reads it."""
    if applied is None:
        return "none"
    # Read only for a font, since reading the typefaces takes a moment.
    font = applied.variation is not None and isinstance(applied.variation.font, str)
    return pybers.formatParagraphStyleApplied(
        applied, readShownTypefaces() if font else None
    )


def formatRichText(
    richText: pybers.RichText | None,
    part: pybers.CellReference | pybers.DrawableReference,
    indent: int, within: slice | None = None,
) -> Group:
    """Return a cell's or a drawable's rich text: its counts, then each paragraph.

    Each line opens with its node's label and text, then the slice it covers, which
    pastes back as a selector. Given `within`, only the paragraphs and spans
    overlapping that slice are listed.
    """
    if richText is None:
        return Group(formatFields(indent, ("Rich text", "none")))
    span = within or slice(0, len(richText.text))
    inner = indent + childIndent
    lines = []
    paragraphCount = spanCount = 0
    for paragraph, place in pybers.findParagraphSlices(richText):
        if not pybers.isPartReached(place, span):
            continue
        paragraphCount += 1
        lines.append(formatFields(
            inner, ("Paragraph", pybers.formatSliceText(paragraph.text)),
            ("Slice", str(pybers.TextSliceReference(part, place.start, place.stop))),
            ("Paragraph style", formatParagraphStyle(paragraph.paragraphStyle)),
        ))
        # A paragraph's one unstyled span would repeat the paragraph's line.
        repeated = [each.characterStyle for each in paragraph.spans] == [None]
        for each, where in pybers.findSpanSlices(paragraph, place.start):
            if not pybers.isPartReached(where, span):
                continue
            spanCount += 1
            if repeated:
                continue
            lines.append(formatFields(
                inner + childIndent, ("Span", pybers.formatSliceText(each.text)),
                ("Slice",
                 str(pybers.TextSliceReference(part, where.start, where.stop))),
                ("Character style", "none" if each.characterStyle is None
                 else pybers.formatCharacterStyleApplied(each.characterStyle)),
            ))
    return Group(
        formatFields(indent, ("Rich text", ", ".join((
            formatCount(paragraphCount, "paragraph"),
            formatCount(spanCount, "span"),
        )))),
        *lines,
    )


type TextDrawable = pybers.DrawableTextBox | pybers.DrawableShape


def findSlicePart(
    document: pybers.Document, reference: pybers.TextSliceReference
) -> pybers.Cell | TextDrawable:
    """Return the cell or the drawable holding a slice a selector matched."""
    part = reference.part
    if isinstance(part, pybers.DrawableReference):
        drawable = document.sheet(pybers.SheetReference(part.sheetName)).drawable(part)
        assert isinstance(drawable, pybers.DrawableTextBox | pybers.DrawableShape)
        return drawable
    assert part.table is not None
    return document.table(part.table).cell(part)


def formatShownSlice(
    document: pybers.Document, reference: pybers.TextSliceReference
) -> Group:
    """Return a slice's text and reference, then each paragraph and span it overlaps."""
    holder = findSlicePart(document, reference)
    if isinstance(holder, pybers.Cell):
        text = holder.value if isinstance(holder.value, str) else ""
    else:
        text = holder.text
    within = reference.textSlice
    return Group(
        formatFields(
            0, ("Text", pybers.formatSliceText(text[within])),
            ("Slice", str(reference)),
        ),
        formatRichText(holder.richText, reference.part, childIndent, within),
    )


def formatComputedText(cell: pybers.Cell) -> str | None:
    """Return the properties a cell's text shows, None where another line shows them.

    A cell following its own or its section's named style with no variation shows that
    style exactly, which the closing `Named styles` section prints, and rich text
    prints each paragraph's style beneath it. The font prints by PostScript name, since
    reading the typefaces would slow every cell shown.
    """
    computed = cell.paragraphStyleComputed()
    if computed is None:
        return None
    applied = cell.paragraphStyle or cell.paragraphStyleInheritedFind()
    if applied is None or applied.variation is None:
        return None
    return "; ".join(pybers.formatTextStyle(computed)) or "none"


def formatParagraphStyleFields(cell: pybers.Cell) -> list[tuple[str, str]]:
    """Return a cell's paragraph style, and the section's it inherits where it has none.

    `Inherits:` is a field of its own, so the cell's own value still pastes back.
    """
    fields = [("Paragraph style", formatParagraphStyle(cell.paragraphStyle))]
    inherited = cell.paragraphStyleInheritedFind()
    if inherited is not None:
        fields.append(("Inherits", formatParagraphStyle(inherited)))
    return fields


def formatFormulaText(text: str | pybers.UNDETERMINED | None) -> str:
    """Return a formula's text, `unknown` for one that has none, or `none`."""
    if text is None:
        return "none"
    return text if isinstance(text, str) else "unknown"


def formatFormat(cellFormat: pybers.CellFormat | pybers.UNDETERMINED | None) -> str:
    """Return a format as its text form, which `pybers set --cell-format` reads."""
    return "none" if cellFormat is None else pybers.formatCellFormat(cellFormat)


def formatCell(cell: pybers.Cell, indent: int = 0) -> Group:
    """Return a cell's fields of its JSON form, in its order, folded onto lines."""
    presentation = cell.presentation
    text, typeCode = cell.formulaText, cell.unrecognizedTypeCode
    table = cell.table
    computed = None if table is None else table.cellStyleComputed(cell.address)
    computedText = formatComputedText(cell)
    inner = indent + childIndent
    return Group(
        formatSegments(indent, "Cell", str(cell.reference)),
        formatFields(
            inner,
            ("Value", pybers.formatTextField(pybers.formatCellValue(cell.value))),
            ("Kind", cell.kind.value),
            ("Formula text", formatFormulaText(text)),
            ("Value cached", pybers.formatBoolean(cell.valueCached)),
        ),
        formatFields(
            inner,
            ("Format", formatFormat(presentation.format)),
            ("Control", formatControl(presentation.control)),
        ),
        formatFields(inner, ("Cell style", formatCellStyle(cell.cellStyle))),
        formatFields(inner, ("Cell style computed", formatCellStyle(computed))),
        formatFields(inner, *formatParagraphStyleFields(cell)),
        *(() if computedText is None else (
            formatFields(inner, ("Paragraph style computed", computedText)),
        )),
        formatRichText(cell.richText, cell.reference, inner),
        formatFields(inner, ("Borders", pybers.formatCellBorders(cell) or "none")),
        formatFields(
            inner,
            ("Unrecognized type code", "none" if typeCode is None else str(typeCode)),
        ),
    )


def listCells(
    table: pybers.Table, extent: pybers.CellRange | None = None
) -> list[pybers.Cell]:
    """Return the cells a table stores, within an extent when one is given, by row."""
    return [
        table.cells[address]
        for address in sorted(table.cells, key=lambda address: address.asRowColumn())
        if extent is None or extent.covers(address)
    ]


def formatTable(table: pybers.Table, indent: int = 0) -> Group:
    """Return a table's size, headers, merges and cell count, its lines, then cells."""
    headers = table.headers
    cells = listCells(table)
    merges = ", ".join(str(merge.extent) for merge in table.mergeRanges)
    return Group(
        formatSegments(
            indent, "Table", str(table.reference),
            formatZIndex(table.drawableStyle),
            f"{formatCount(table.rowCount, 'row')} × "
            f"{formatCount(table.colCount, 'column')}",
            ", ".join(each for each in (
                formatCountShown(headers.headerRows, "header row"),
                formatCountShown(headers.headerColumns, "header column"),
                formatCountShown(headers.footerRows, "footer row"),
            ) if each),
            f"merges {merges}" if merges else "",
            formatHiddenTracks(table, ":hidden-row", "row"),
            formatHiddenTracks(table, ":hidden-column", "column"),
            formatCountShown(len(cells), "cell"),
        ),
        formatFields(
            indent + childIndent,
            ("Drawable style", pybers.formatDrawableStyle(table.drawableStyle)),
        ),
        formatPosition(
            None if table.sheet is None
            else table.sheet.drawableStyleComputed(table.reference),
            indent + childIndent, table.drawableStyle,
        ),
        formatTableStyleLines(table.tableStyle, indent + childIndent),
        formatFilterLines(table.filter, indent + childIndent),
        *listChildren([formatCell(cell, indent + childIndent) for cell in cells]),
    )


def formatHiddenTracks(table: pybers.Table, selector: str, noun: str) -> str:
    """Return the rows or columns a table hides, `hidden rows 1:3, 7`, or nothing."""
    numbers = [
        each.startRow or each.startCol or 0 for each in table.select(selector)
        if isinstance(each, pybers.CellRange)
    ]
    if not numbers:
        return ""
    # A run of consecutive tracks shares its number's distance from its position.
    runs = [
        [number for _, number in run] for _, run in groupby(
            enumerate(numbers), key=lambda each: each[1] - each[0]
        )
    ]
    name = str if noun == "row" else pybers.toColumnLetter
    shown = ", ".join(
        name(run[0]) if len(run) == 1 else f"{name(run[0])}:{name(run[-1])}"
        for run in runs
    )
    return f"hidden {noun}{'' if len(numbers) == 1 else 's'} {shown}"


def formatTrackStyles(table: pybers.Table, extent: pybers.CellRange) -> Group:
    """Return a row's or a column's style, and what it computes where that differs.

    `visible` is every track's initial visibility, so it is omitted.
    """
    if not extent.isTrack:
        return Group()
    stated = table.trackStyleFind(extent)
    computed = table.trackStyleComputed(extent)
    initial = pybers.TrackStyle(pybers.TrackVisibility.VISIBLE)
    return Group(*(
        formatFields(childIndent, (label, pybers.formatTrackStyle(replace(
            style, **{
                each.name: None for each in fields(style)
                if getattr(style, each.name) == getattr(beneath, each.name)
            }
        ))))
        for label, style, beneath in (
            ("Track style", stated, initial),
            ("Track style computed", computed, stated),
        ) if style != beneath
    ))


def formatTableStyleLines(tableStyle: pybers.TableStyle, indent: int) -> Group:
    """Return a table's lines as CSS declarations, one per line under their label.

    Each line pastes back into `pybers update --table-style`.
    """
    return formatListed("Table style", pybers.formatTableStyle(tableStyle), indent)


def formatFilterLines(tableFilter: pybers.TableFilter | None, indent: int) -> Group:
    """Return a table's filter as declarations under their label, or nothing."""
    if tableFilter is None:
        return Group()
    summary, *columns = pybers.formatTableFilter(tableFilter)
    return formatListed("Filter", columns, indent, summary)


def formatPosition(
    computed: pybers.DrawableStyle | None, indent: int,
    stated: pybers.DrawableStyle | None = None,
) -> Group:
    """Return the line saying where a part shows on its sheet, each edge by name.

    An automatic size `stated` leaves to its text comes first, as it is drawn.
    """
    if computed is None or computed.leftEdge is None:
        return Group()
    return Group(formatFields(indent, ("Drawable style computed", (
        pybers.formatDrawableStyle(pybers.DrawableStyle(
            width=None if stated is None or stated.width is not pybers.AUTO
            else computed.width,
            height=None if stated is None or stated.height is not pybers.AUTO
            else computed.height,
            leftEdge=computed.leftEdge, topEdge=computed.topEdge,
            rightEdge=computed.rightEdge, bottomEdge=computed.bottomEdge,
            centerX=computed.centerX, centerY=computed.centerY,
            contentWidth=computed.contentWidth, contentHeight=computed.contentHeight,
        ))
    ))))


def formatRange(table: pybers.Table, extent: pybers.CellRange) -> Group:
    """Return a range, qualified by its table, then each cell stored within it."""
    cells = listCells(table, extent)
    return Group(
        formatSegments(0, "Range", str(extent), formatCountShown(len(cells), "cell")),
        formatTrackStyles(table, extent),
        formatPosition(table.rangePositionComputed(extent), childIndent),
        *listChildren([formatCell(cell, childIndent) for cell in cells]),
    )


def formatDrawable(
    sheetName: str, drawable: pybers.DrawableOther, indent: int,
    computed: Mapping[int, pybers.DrawableStyle],
) -> Group:
    """Return one drawable as a part, its style, its text, and a group's members."""
    assert drawable.identifier is not None
    reference = pybers.DrawableReference(sheetName, drawable.identifier)
    label, _ = drawableLabels[drawable.drawableType]
    members = drawable.drawables if isinstance(drawable, pybers.DrawableGroup) else ()
    inner = indent + childIndent
    text = (
        (formatRichText(drawable.richText, reference, inner),)
        if isinstance(drawable, pybers.DrawableTextBox | pybers.DrawableShape) else ()
    )
    described = isinstance(drawable, pybers.DrawableImage) and drawable.description
    description = (
        (formatFields(inner, ("Description", pybers.formatSliceText(described))),)
        if described else ()
    )
    return Group(
        formatSegments(
            indent, label, str(reference), formatZIndex(drawable.drawableStyle),
            drawable.shape.value if isinstance(drawable, pybers.DrawableShape) else "",
            (drawable.file or "") if isinstance(drawable, pybers.DrawableImage) else "",
            formatCountShown(len(members), "member"),
            (f"archive type {drawable.archiveType}"
             if isinstance(drawable, pybers.DrawableUnknown) else ""),
        ),
        formatFields(
            inner,
            ("Drawable style", pybers.formatDrawableStyle(drawable.drawableStyle)),
        ),
        formatPosition(
            computed.get(drawable.identifier), inner, drawable.drawableStyle
        ),
        *description,
        *text,
        *listChildren([
            formatDrawable(sheetName, each, inner, computed) for each in members
        ]),
    )


def readPositions(
    sheet: pybers.Sheet, drawable: pybers.DrawableOther
) -> dict[int, pybers.DrawableStyle]:
    """Return where a drawable and each of its members show, by identifier."""
    members = (
        drawable.drawablesIterate()
        if isinstance(drawable, pybers.DrawableGroup) else ()
    )
    return {
        each.identifier: sheet.drawableStyleComputed(f"#{each.identifier}")
        for each in (drawable, *members) if each.identifier is not None
    }


def applyPositions(
    drawable: pybers.DrawableOther, computed: Mapping[int, pybers.DrawableStyle]
) -> pybers.DrawableOther:
    """Return a drawable and its members with where each shows in its style."""
    if drawable.identifier is not None and drawable.identifier in computed:
        drawable = replace(drawable, drawableStyle=computed[drawable.identifier])
    if isinstance(drawable, pybers.DrawableGroup):
        return replace(drawable, drawables=tuple(
            applyPositions(each, computed) for each in drawable.drawables
        ))
    return drawable


def formatSheet(sheet: pybers.Sheet) -> Group:
    """Return a sheet's line, then each drawable it places in order, tables included."""
    parts = [
        *((table.drawableStyle.zIndex or 0, formatTable(table, childIndent))
          for table in sheet.tables),
        *((drawable.drawableStyle.zIndex or 0,
           formatDrawable(
               sheet.name, drawable, childIndent, readPositions(sheet, drawable)
           ))
          for drawable in sheet.drawables if drawable.identifier is not None),
    ]
    return Group(
        formatSegments(
            0, "Sheet", sheet.name, formatCountShown(len(sheet.tables), "table"),
            *formatDrawableCounts(sheet.drawables),
        ),
        *listChildren([shown for _, shown in sorted(parts, key=lambda each: each[0])]),
    )


type NamedStyle = pybers.ParagraphStyleNamed | pybers.CharacterStyleNamed


@functools.cache
def readShownTypefaces() -> pybers.Typefaces:
    """Return the typefaces a style's font prints among, read once per command."""
    with showProgress() as onProgress:
        return pybers.openTypefaces(onProgress=onProgress)


def findStyleReference(named: NamedStyle) -> pybers.NamedStyleReference:
    """Return the reference a named style prints as, so it pastes back."""
    kind = (
        pybers.NamedStyleKind.PARAGRAPH if isinstance(named, pybers.ParagraphStyleNamed)
        else pybers.NamedStyleKind.CHARACTER
    )
    return pybers.NamedStyleReference(kind, named.name)


def formatDependents(dependents: Sequence[pybers.PartDependent]) -> RenderableType:
    """Return a part's dependents under `Dependents:`, one per line, or none."""
    if not dependents:
        return formatFields(childIndent, ("Dependents", "none"))
    return formatDependentsListed(pybers.formatPartDependents(dependents), childIndent)


def findDependentsShown(
    document: pybers.Document,
    reference: pybers.NamedStyleReference | pybers.FontReference,
) -> tuple[pybers.PartDependent, ...]:
    """Return a part's dependents, a spinner showing while the document is walked."""
    with showProgress() as onProgress:
        return document.dependentsFind(reference, onProgress=onProgress)


def formatNamedStyle(
    named: NamedStyle, document: pybers.Document,
    dependents: Sequence[pybers.PartDependent] | None = None,
) -> Group:
    """Return a named style's line, its declarations and its dependents.

    `dependents` are the ones it had, for a style just removed, which has none now.
    """
    return Group(
        formatNamedStyleProperties(named, document),
        formatDependents(
            findDependentsShown(document, findStyleReference(named))
            if dependents is None else dependents
        ),
    )


def formatNamedStyleProperties(named: NamedStyle, document: pybers.Document) -> Group:
    """Return a named style's line, then each property it states."""
    declarations = pybers.formatTextStyle(named.properties, readShownTypefaces())
    badge = None if named.listed else formatBadge("unlisted", BadgeLevel.INFO)
    label = (
        "Paragraph style" if isinstance(named, pybers.ParagraphStyleNamed)
        else "Character style"
    )
    kindStyles = (
        document.styles.paragraphStyles
        if isinstance(named, pybers.ParagraphStyleNamed)
        else document.styles.characterStyles
    )
    carrying = sum(each.name == named.name for each in kindStyles)
    # A name several styles carry specifies none of them, so the line says how many.
    shared = f"carried by {formatCount(carrying, 'style')}" if carrying > 1 else ""
    return Group(
        formatSegments(
            0, label, str(findStyleReference(named)), shared, badge=badge
        ),
        formatListed("Properties", declarations, childIndent) if declarations
        else formatFields(childIndent, ("Properties", "none")),
    )


def formatFontDependents(shown: pybers.FontDependents) -> Group:
    """Return a font's line and what it includes, then the parts relying on it.

    The line shows its typeface, and what the font includes prints as `show typefaces`
    prints it, where pybers knows the font.
    """
    font = readShownTypefaces().font(postScriptName=shown.font)
    reference = str(pybers.FontReference(shown.font))
    if font is None:
        return Group(formatSegments(
            0, "Font", reference, badge=formatBadge("unknown", BadgeLevel.WARNING)
        ), formatDependents(shown.dependents))
    return Group(
        formatSegments(0, "Font", reference, fields=(
            ("Typeface", font.typeface), *listFontFields(font)
        )),
        *formatFontFeatures(pybers.findTypefaceFeatures(font), childIndent),
        formatDependents(shown.dependents),
    )


def listFontFields(font: pybers.TypefaceFont) -> list[tuple[str, str]]:
    """Return a font's weight, slant and source, which every font line shows."""
    return [
        ("Weight", str(font.weight)), ("Slant", font.slant.value),
        ("Source", font.source.value),
    ]


# The section closing a document's report, and any report whose cells follow a style.
namedStylesTitle: str = "Named styles"


def formatDocument(document: pybers.Document) -> Group:
    """Return a document's locale, then its sheets and its named styles as sections.

    Each follows its JSON form's order, and listed paragraph styles print first, then
    listed character styles, then every unlisted style.
    """
    styles = document.styles
    named: list[NamedStyle] = [*styles.paragraphStyles, *styles.characterStyles]
    ordered = sorted(named, key=lambda each: not each.listed)
    sections = [
        ("Sheets", [formatSheet(each) for each in document.sheets]),
        (namedStylesTitle, [formatNamedStyle(each, document) for each in ordered]),
    ]
    locale = document.localeIdentifier
    return Group(
        formatLine("Locale", locale or "none"), *listChildren(formatSections(sections))
    )


def formatPart(part: DocumentPart) -> RenderableType:
    """Return a document, sheet, table or cell as the lines a person reads."""
    match part:
        case pybers.Document():
            return formatDocument(part)
        case pybers.Sheet():
            return formatSheet(part)
        case pybers.Table():
            return formatTable(part)
        case pybers.Cell():
            return formatCell(part)


@dataclass(frozen=True, slots=True)
class ShownDrawable:
    """A drawable a selector matched, its sheet's name, and where it shows.

    Its position is read as it is found, since a removed drawable is on no sheet.
    """

    sheetName: str
    drawable: pybers.DrawableOther
    computed: Mapping[int, pybers.DrawableStyle]


def findShownDrawable(
    sheet: pybers.Sheet, reference: str | pybers.DrawableReference
) -> ShownDrawable:
    """Return the drawable a reference selects on a sheet, ready to print."""
    drawable = sheet.drawable(reference)
    return ShownDrawable(sheet.name, drawable, readPositions(sheet, drawable))


type ShownPart = (
    DocumentPart | NamedStyle | pybers.FontDependents | pybers.TextSliceReference
    | ShownDrawable | tuple[pybers.Table, pybers.CellRange]
)


def findPart(document: pybers.Document, match: pybers.SelectionMatch) -> ShownPart:
    """Return the part a match identifies, a range as its table and that range.

    A slice of a cell's text stays its reference, since its cell is found when printed.
    """
    match match:
        case pybers.SheetReference():
            return document.sheet(match)
        case pybers.TableReference():
            return document.table(match)
        case pybers.CellReference(table=table) if table is not None:
            return document.table(table).cell(match)
        case pybers.CellRange(table=table) if table is not None:
            return (document.table(table), match)
        case pybers.NamedStyleReference(kind=kind, name=name):
            styles = (
                document.styles.paragraphStyles
                if kind is pybers.NamedStyleKind.PARAGRAPH
                else document.styles.characterStyles
            )
            return next(each for each in styles if each.name == name)
        case pybers.FontReference(postScriptName=font):
            return pybers.FontDependents(font, findDependentsShown(document, match))
        case pybers.TextSliceReference():
            return match
        case pybers.DrawableReference(sheetName=sheetName):
            return findShownDrawable(
                document.sheet(pybers.SheetReference(sheetName)), match
            )
        case _:
            pass
    raise AssertionError(f"The match {match!r} belongs to no table.")


def formatShownPart(
    part: ShownPart, document: pybers.Document,
    removed: Mapping[str, Sequence[pybers.PartDependent]],
) -> RenderableType:
    """Return one part as `show` prints it alone, a range as its narrowed table."""
    if isinstance(part, tuple):
        return formatRange(*part)
    if isinstance(part, pybers.ParagraphStyleNamed | pybers.CharacterStyleNamed):
        return formatNamedStyle(
            part, document, removed.get(str(findStyleReference(part)))
        )
    if isinstance(part, pybers.FontDependents):
        return formatFontDependents(part)
    if isinstance(part, pybers.TextSliceReference):
        return formatShownSlice(document, part)
    if isinstance(part, ShownDrawable):
        return formatDrawable(part.sheetName, part.drawable, 0, part.computed)
    if isinstance(part, pybers.Cell) and part.table is not None:
        return Group(formatPart(part), formatPosition(
            part.table.rangePositionComputed(str(part.address)), childIndent
        ))
    return formatPart(part)


def listShownTexts(
    part: ShownPart, document: pybers.Document
) -> Sequence[pybers.Cell | TextDrawable]:
    """Return each cell and drawable a part prints, for the closing named styles."""
    match part:
        case pybers.Cell():
            return [part]
        case pybers.Table():
            return listCells(part)
        case pybers.Sheet():
            return [cell for table in part.tables for cell in listCells(table)]
        case (pybers.Table() as table, pybers.CellRange() as extent):
            return listCells(table, extent)
        case pybers.TextSliceReference():
            return [findSlicePart(document, part)]
        case ShownDrawable(drawable=drawable):
            return listDrawableTexts(drawable)
        case _:
            return []


def listDrawableTexts(drawable: pybers.DrawableOther) -> list[TextDrawable]:
    """Return a text box or shape, or each one a group holds at any depth."""
    held = (
        drawable.drawablesIterate() if isinstance(drawable, pybers.DrawableGroup)
        else (drawable,)
    )
    return [
        each for each in held
        if isinstance(each, pybers.DrawableTextBox | pybers.DrawableShape)
    ]


def listFollowedStyles(
    document: pybers.Document, texts: Sequence[pybers.Cell | TextDrawable]
) -> list[NamedStyle]:
    """Return each named style the cells' and drawables' text follows, in order.

    A cell with no paragraph style of its own follows its table section's.
    """
    paragraphs: set[str] = set()
    characters: set[str] = set()
    for holder in texts:
        if isinstance(holder, pybers.Cell):
            paragraphs.update(each.name for each in holder.paragraphStylesFind())
        richText = holder.richText
        for paragraph in richText.paragraphs if richText else ():
            paragraphs.add(paragraph.paragraphStyle.name)
            characters.update(
                each.characterStyle.name for each in paragraph.spans
                if each.characterStyle is not None
            )
    styles = document.styles
    return [
        *(each for each in styles.paragraphStyles if each.name in paragraphs),
        *(each for each in styles.characterStyles if each.name in characters),
    ]


def findPartSectionTitle(part: ShownPart) -> str:
    """Return the title of the section a part prints under: its kind, in the plural."""
    match part:
        case pybers.Sheet():
            return "Sheets"
        case pybers.Table():
            return "Tables"
        case (pybers.Table(), pybers.CellRange()):
            return "Ranges"
        case pybers.Cell():
            return "Cells"
        case pybers.TextSliceReference():
            return "Slices"
        case ShownDrawable():
            return "Drawables"
        case pybers.ParagraphStyleNamed() | pybers.CharacterStyleNamed():
            return namedStylesTitle
        case pybers.FontDependents():
            return "Fonts"
        case _:
            pass
    raise AssertionError(f"The part {part!r} prints under no section.")


def formatShownParts(
    parts: list[ShownPart], document: pybers.Document,
    removed: Mapping[str, Sequence[pybers.PartDependent]] | None = None,
) -> Group:
    """Return each part as it prints alone, under a section for its kind.

    Each kind gets one section, in the order the kinds first match. The named styles
    the shown cells follow close the report, beside any named style matched itself.
    `removed` maps each style a call removed, by reference, to the dependents it had.
    """
    sections: dict[str, list[RenderableType]] = {}
    for part in parts:
        sections.setdefault(findPartSectionTitle(part), []).append(
            formatShownPart(part, document, removed or {})
        )
    matched = {id(part) for part in parts}
    followed = [
        formatNamedStyleProperties(each, document)
        for each in listFollowedStyles(document, [
            holder for part in parts for holder in listShownTexts(part, document)
        ])
        if id(each) not in matched
    ]
    if followed:
        # Each part prints the styles it follows; this section prints their properties.
        sections.setdefault(namedStylesTitle, []).extend(followed)
    return formatParts(formatSections(sections.items()))


def showParts(
    parts: list[ShownPart], document: pybers.Document, outputFormat: OutputFormat,
    removed: Mapping[str, Sequence[pybers.PartDependent]] | None = None,
) -> None:
    """Print parts as text or as JSON, which writes a slice as its whole part."""
    written: Sequence[object] = parts if outputFormat is not OutputFormat.JSON else [
        findSlicePart(document, each) if isinstance(each, pybers.TextSliceReference)
        else applyPositions(each.drawable, each.computed)
        if isinstance(each, ShownDrawable) else each
        for each in parts
    ]
    showResult(
        written, outputFormat, lambda _: formatShownParts(parts, document, removed)
    )


def formatFont(font: pybers.TypefaceFont) -> Group:
    """Return a font's line in `show typefaces`, which shows its name, not its typeface.

    The typeface already heads the group of fonts containing the line, and the
    features the font includes follow it, where they were read.
    """
    return Group(
        formatSegments(childIndent, "Font", font.postScriptName, fields=(
            ("Name", font.name), *listFontFields(font)
        )),
        *formatFontFeatures(font.features, childIndent * 2),
    )


def formatFontFeatures(
    features: pybers.TypefaceFeatures | pybers.UNDETERMINED | pybers.WITHHELD,
    indent: int,
) -> list[RenderableType]:
    """Return the lines listing what a font includes, none where they were not read.

    Numerals print first and stylistic sets last, by name, so `Features:` between them
    omits both, and an off value, which its on value implies.
    """
    if features is pybers.WITHHELD:
        return []
    if features is pybers.UNDETERMINED:
        return [formatFields(indent, ("Features", "undetermined"))]
    sets = {
        pybers.FontVariantValue(f"styleset({each.number})")
        for each in features.stylesets
    }
    listed = [
        str(each) for each in features.fontVariant
        if each not in sets and each not in pybers.fontVariantOffValues and not (
            isinstance(each, pybers.FontVariantValue) and each.group in numeralGroups
        )
    ]
    numerals = "undetermined" if features.numerals is pybers.UNDETERMINED else (
        ", ".join(" ".join(str(each) for each in drawn) for drawn in features.numerals)
    )
    fields = [("Numerals", numerals or "none")]
    raised = features.casePunctuationRaised
    if raised is not None:
        fields.append(("Capital forms", "undetermined" if raised is pybers.UNDETERMINED
                       else capitalForms[raised]))
    lines = [
        formatFields(indent, *fields),
        formatFields(indent, ("Features", " ".join(listed) or "none")),
    ]
    if features.stylesets:
        lines.append(formatFields(indent, ("Stylesets", "; ".join(
            str(each.number) if each.name is None
            else f"{each.number} '{each.name}'"
            for each in features.stylesets
        ))))
    return lines


def formatFonts(fonts: Sequence[pybers.TypefaceFont]) -> Group:
    """Return each typeface and its font count, its fonts one line each beneath."""
    grouped = [
        (typeface, list(each))
        for typeface, each in groupby(fonts, key=lambda font: font.typeface)
    ]
    families = [
        Group(
            formatSegments(
                0, "Typeface", typeface, formatCount(len(each), "font")
            ),
            *(formatFont(font) for font in each),
        )
        for typeface, each in grouped
    ]
    return formatParts(families)


def isFontPath(path: Path) -> bool:
    """Return whether FILE is a font file, or a folder that is no `.numbers` package."""
    suffix = path.suffix.lower()
    return suffix in pybers.fontSuffixes or (
        path.is_dir() and suffix != pybers.documentSuffix
    )


def showTypefaces(file: str, selector: str | None, outputFormat: OutputFormat) -> None:
    """Print the fonts a selector matches, and each font file skipped on stderr."""
    with showProgress() as onProgress:
        typefaces = pybers.openTypefaces(
            None if file == typefacesFile else file, onProgress=onProgress
        )
        if selector is not None:
            typefaces = pybers.Typefaces(
                typefaces.select(selector), typefaces.skipped
            )
        typefaces = typefaces.featuresFind(onProgress=onProgress)
    for skip in typefaces.skipped:
        showStatus(formatSkip(skip))
    showResult(typefaces, outputFormat, lambda shown: formatFonts(shown.fonts))


@click.command("show", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(),
    help=(
        "The .numbers document, `typefaces` for the typefaces pybers knows, or a "
        "font file or folder."
    ),
)
@click.argument(
    "selector", cls=PybersArgument, required=False,
    shell_complete=listSelectorCompletions,
    help=(
        "Parts to show, such as `Budget::Q3` or `Budget::Q*[kind=number]`, or "
        "typefaces, such as `*[weight>=600]` (default: the whole document)."
    ),
)
@outputFormatOption
@click.pass_context
def runShow(
    context: click.Context, file: str, selector: str | None, outputFormat: OutputFormat
) -> None:
    """Show a document or its parts, or the typefaces pybers knows."""
    with showPybersErrors(context):
        if file == typefacesFile or isFontPath(Path(file)):
            showTypefaces(file, selector, outputFormat)
            return
        with showProgress() as onProgress:
            document = pybers.open(Path(file), onProgress=onProgress)
        if selector is None:
            showResult(document, outputFormat, formatPart)
            return
        parts = [findPart(document, each) for each in document.select(selector)]
    showParts(parts, document, outputFormat)

__all__ = ["runShow"]
