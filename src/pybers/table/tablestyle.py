# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's style: its lines, its band, and each section's box and paragraph style.

Each section shows or hides one line drawn with one stroke, as the table's style
states them, and the outline also outlines the table's title. A cell's border
prevails over all of them at its edge. Banded rows paint every second body row
beneath any fill a cell states. See findings-06-styles.md. Each section's cells
follow its paragraph style unless they state their own (findings-03-structure.md).
"""

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from pybers.absence import MIXED
from pybers.addressing.reference import TableReference
from pybers.color.colors import Color, ColorSpace
from pybers.errors import (
    PybersError,
    composeChoiceRejection,
    composeRejection,
    nothingWritten,
)
from pybers.richtext.tree import findParagraphSlices, findSpanSlices, isPartReached
from pybers.style.cells import (
    CellStyle,
    CellStyleProperty,
    createdCellStyle,
    findCellStyleRejection,
    numbersCellStyle,
    updateCellStyles,
)
from pybers.style.fills import Fill, FillNone
from pybers.style.strokes import (
    Stroke,
    StrokeCap,
    StrokeDash,
    StrokeJoin,
    StrokePresets,
    StrokeSolid,
)
from pybers.style.typography import (
    CharacterStyle,
    ParagraphStyle,
    ParagraphStyleApplied,
    TextStyleError,
    findAppliedNamed,
    findStyleNamed,
    resolveParagraphStyle,
    resolveRunStyle,
    toCharacterStyle,
)
from pybers.table.headers import TableHeaders, TableSection, formatHeaderName

if TYPE_CHECKING:
    from pybers.addressing.reference import CellAddress
    from pybers.table.cells import Table


class TableStyleError(PybersError, ValueError):
    """A table style's text form specifies a line or a value a table lacks."""


# The Table Outline menu's lines, as `100b-lines` stores them: dotted has a miter join.
tableStrokePresets: StrokePresets = frozendict({
    "solid": (StrokeSolid(), StrokeCap.BUTT, StrokeJoin.MITER),
    "dashed": (
        StrokeDash(lengths=(Decimal(2), Decimal(2))), StrokeCap.BUTT, StrokeJoin.MITER,
    ),
    "dotted": (
        StrokeDash(lengths=(Decimal("0.001"), Decimal(2))), StrokeCap.ROUND,
        StrokeJoin.MITER,
    ),
})


@dataclass(frozen=True, slots=True)
class TableLine:
    """One line a table draws: whether it shows, and its stroke, kept while hidden.

    The outline reads `MIXED` where its five stored strokes differ.
    """

    visible: bool
    stroke: Stroke | MIXED


@dataclass(frozen=True, slots=True)
class TableBand:
    """Whether a table bands its rows, and the fill it bands with, kept while off."""

    visible: bool
    fill: Fill


@dataclass(frozen=True, slots=True)
class TableStyle:
    """A table's lines, its band, and the box and paragraph style each section's take.
    """

    bodyHorizontalGridlines: TableLine
    bodyVerticalGridlines: TableLine
    headerRowsVerticalGridlines: TableLine
    headerColumnsHorizontalGridlines: TableLine
    footerRowsVerticalGridlines: TableLine
    headerRowsHorizontalGridlines: TableLine
    headerColumnsVerticalGridlines: TableLine
    footerRowsHorizontalGridlines: TableLine
    headerRowsSeparator: TableLine
    headerColumnsSeparator: TableLine
    footerRowsSeparator: TableLine
    tableOutline: TableLine
    tableTitle: bool
    tableOutlineTitle: bool
    bandedRows: TableBand
    bodyCellStyle: CellStyle
    headerRowsCellStyle: CellStyle
    headerColumnsCellStyle: CellStyle
    footerRowsCellStyle: CellStyle
    bodyParagraphStyle: ParagraphStyleApplied
    headerRowsParagraphStyle: ParagraphStyleApplied
    headerColumnsParagraphStyle: ParagraphStyleApplied
    footerRowsParagraphStyle: ParagraphStyleApplied


@dataclass(frozen=True, slots=True)
class TableSectionFields:
    """The `TableStyle` fields a section's cells inherit: its box and its text."""

    cellStyle: str
    paragraphStyle: str


# Each section's fields, the one table every section lookup reads.
sectionFields: frozendict[TableSection, TableSectionFields] = frozendict({
    TableSection.BODY: TableSectionFields("bodyCellStyle", "bodyParagraphStyle"),
    TableSection.HEADER_ROW: TableSectionFields(
        "headerRowsCellStyle", "headerRowsParagraphStyle"
    ),
    TableSection.HEADER_COLUMN: TableSectionFields(
        "headerColumnsCellStyle", "headerColumnsParagraphStyle"
    ),
    TableSection.FOOTER_ROW: TableSectionFields(
        "footerRowsCellStyle", "footerRowsParagraphStyle"
    ),
})
# The named paragraph style every section of a table pybers adds follows.
resetParagraphStyleName: str = "pybers-base"


@dataclass(frozen=True, slots=True)
class TableStyleChange:
    """What setting a table's style did: the style it held before and after."""

    reference: TableReference
    before: TableStyle
    after: TableStyle

    @property
    def changed(self) -> bool:
        """Report whether any line, flag, band or section style differs."""
        return self.before != self.after


def buildTableStyle(
    base: TableStyle, parts: Mapping[str, object], held: TableStyle
) -> TableStyle:
    """Return a table style with the parts given by field replaced, rejecting any other.

    The one place a requested table style is checked, so nothing invalid is held.
    `held` is the style the table holds, whose band may be one pybers only carries.
    """
    if not isinstance(base, TableStyle):
        raise TableStyleError(composeRejection(
            f"The table style {type(base).__name__}", "is not a TableStyle",
            notDone=nothingWritten,
        ))
    names = [each.name for each in fields(TableStyle)]
    for name, value in parts.items():
        if name not in names:
            raise composeChoiceRejection(
                TableStyleError, name, "a table style field", names, nothingWritten
            )
        if name == "bandedRows" or name in [
            each.cellStyle for each in sectionFields.values()
        ]:
            continue
        if name in [each.paragraphStyle for each in sectionFields.values()]:
            validateSectionParagraphStyle(name, value)
            continue
        if name in flagNames.values():
            if not isinstance(value, bool):
                raise TableStyleError(composeRejection(
                    f"The {name} {value!r}", "is not a bool", notDone=nothingWritten
                ))
            continue
        if not isinstance(value, TableLine) or not isinstance(value.visible, bool) or (
            not isinstance(value.stroke, Stroke)
            and value.stroke is not getattr(base, name).stroke
        ):
            raise TableStyleError(composeRejection(
                f"The {name} {value!r}", "is not a TableLine of a visibility and a "
                "Stroke", notDone=nothingWritten,
            ))
    update: dict[str, Any] = dict(parts)
    built = replace(base, **update)
    validateBand(built.bandedRows, held.bandedRows)
    validateSectionBoxes(built, held)
    hidden = sorted(name for name in alwaysShown if not getattr(built, name).visible)
    if hidden:
        raise TableStyleError(composeRejection(
            f"The {formatHeaderName(hidden[0])}", "cannot be hidden, since they show "
            "wherever their band has two lines and no Numbers control hides them",
            "Give them a stroke", nothingWritten,
        ))
    return built


def validateSectionParagraphStyle(name: str, value: object) -> None:
    """Reject a section paragraph style that is not a named style and its variation."""
    if not isinstance(value, ParagraphStyleApplied) or not isinstance(
        value.name, str
    ) or not isinstance(value.variation, ParagraphStyle | None):
        raise TableStyleError(composeRejection(
            f"The {name} {value!r}", "is not a ParagraphStyleApplied of a name and "
            "an optional ParagraphStyle", notDone=nothingWritten,
        ))


def validateSectionBoxes(built: TableStyle, held: TableStyle) -> None:
    """Reject a section box that states less than every property or cannot be written.

    A box the table already holds is carried as it is, a fill pybers only reads
    included.
    """
    for field in (each.cellStyle for each in sectionFields.values()):
        box = getattr(built, field)
        if box == getattr(held, field):
            continue
        if not isinstance(box, CellStyle) or None in (
            getattr(box, each.fieldName) for each in CellStyleProperty
        ):
            raise TableStyleError(composeRejection(
                f"The {field} {box!r}", "is not a CellStyle stating every property",
                notDone=nothingWritten,
            ))
        rejection = findCellStyleRejection(box, nothingWritten)
        if rejection is not None:
            raise TableStyleError(rejection)


def validateBand(value: object, held: TableBand) -> None:
    """Reject a band that is not a visibility and a color, unless the table holds it.

    Numbers' Alternating Row Color offers only a color, so a band of another fill is
    carried where a document holds one and rejected anywhere else.
    """
    if not isinstance(value, TableBand) or not isinstance(value.visible, bool):
        raise TableStyleError(composeRejection(
            f"The bandedRows {value!r}", "is not a TableBand of a visibility and a "
            "fill", notDone=nothingWritten,
        ))
    if isinstance(value.fill, Color) or value.fill == held.fill:
        return
    raise TableStyleError(composeBandRejection(value.fill, nothingWritten))


def composeBandRejection(fill: Fill, notDone: str | None = None) -> str:
    """Return the rejection of a band of a fill other than a color.

    The one place it is worded, for a script and a command alike.
    """
    place = {
        "gradient": "A gradient band", "image": "An image band",
        "none": "A band with no fill",
    }
    kind = str(getattr(fill, "fillType", ""))
    return composeRejection(
        place.get(kind, f"A band of {kind}"), "is not one Numbers draws, since it "
        "bands rows with a color alone", "Give the band a color", notDone,
    )


def findShownAddress(table: Table, where: CellAddress) -> CellAddress:
    """Return the cell whose style a position shows: itself, or its merge's anchor."""
    merge = table.mergeFind(where)
    return where if merge is None else merge.anchor


def findComputedCellStyle(table: Table, where: CellAddress) -> CellStyle:
    """Return the box a cell displays, its own style over its section's.

    The fill is the one `findComputedFill` decides, so a band shows, and a merge shows
    what its anchor shows.
    """
    where = findShownAddress(table, where)
    cell = table.cells.get(where)
    inherited = table._cellStyleInheritedFind(where)
    own = None if cell is None else cell.cellStyle
    resolved = inherited if own is None else updateCellStyles(own, inherited)
    return replace(resolved, background=findComputedFill(table, where))


def listShownTextStyles(
    table: Table, where: CellAddress, within: slice | None
) -> list[tuple[ParagraphStyle, CharacterStyle]]:
    """Return the paragraph and character styles each stretch a slice reaches shows.

    Every property is resolved. With no slice, the cell's first character is reported.
    A cell stating no paragraph style follows its section's, and a merge shows what
    its anchor shows. A span resolves through its variation, its named character
    style, then its paragraph, as `117b` and `117c` measure (findings-04-text.md).
    The table's document supplies the named styles, so a table outside one is
    rejected.
    """
    document = table.document
    if document is None:
        raise TextStyleError(composeRejection(
            f"The table {table.name!r}", "belongs to no document, so the named "
            "styles its text follows are unknown",
        ))
    styles = document.styles

    def resolveParagraph(applied: ParagraphStyleApplied) -> ParagraphStyle:
        return resolveParagraphStyle(
            findAppliedNamed(styles, applied).properties, applied.variation
        )

    where = findShownAddress(table, where)
    cell = table.cells.get(where)
    richText = None if cell is None else cell.richText
    if cell is None or richText is None or not isinstance(cell.value, str):
        paragraph = resolveParagraph(
            (None if cell is None else cell.paragraphStyle)
            or table._paragraphStyleInheritedFind(where)
        )
        return [(paragraph, toCharacterStyle(paragraph))]
    span = within or slice(0, 1)
    shown = []
    for node, place in zip(
        richText.paragraphs, findParagraphSlices(richText), strict=True
    ):
        if not isPartReached(place, span):
            continue
        paragraphShown = resolveParagraph(node.paragraphStyle)
        for each, spanPlace in zip(
            node.spans, findSpanSlices(node, place.start), strict=True
        ):
            if not isPartReached(spanPlace, span):
                continue
            style = each.characterStyle
            named = None if style is None else findStyleNamed(
                styles.characterStyles, style.name, "character"
            )[1].properties
            shown.append((paragraphShown, resolveRunStyle(
                paragraphShown, named, None if style is None else style.variation
            )))
    return shown


def findOneShownStyle[StyleT: (ParagraphStyle, CharacterStyle)](
    styles: list[StyleT], place: str, kind: str, part: str
) -> StyleT:
    """Return the one style every stretch shows, or reject a slice showing several."""
    if not styles:
        raise TextStyleError(composeRejection(
            place, "reaches no character of its cell's text",
            "Give a slice holding a character",
        ))
    if any(each != styles[0] for each in styles):
        raise TextStyleError(composeRejection(
            place, f"shows text in more than one {kind} style",
            f"Give a slice within one {part}",
        ))
    return styles[0]


def findComputedParagraphStyle(
    table: Table, where: CellAddress, within: slice | None, place: str
) -> ParagraphStyle:
    """Return the paragraph style a cell's text, or a slice of it, shows."""
    return findOneShownStyle([
        paragraph for paragraph, _ in listShownTextStyles(table, where, within)
    ], place, "paragraph", "paragraph")


def findComputedCharacterStyle(
    table: Table, where: CellAddress, within: slice | None, place: str
) -> CharacterStyle:
    """Return the character style a cell's text, or a slice of it, shows."""
    return findOneShownStyle([
        character for _, character in listShownTextStyles(table, where, within)
    ], place, "character", "run")


def findComputedFill(table: Table, where: CellAddress) -> Fill:
    """Return the fill a cell displays, the one place a band meets a cell's own fill.

    A fill the cell states prevails. Every second body row, counted from the first,
    shows the band beneath a cell stating No Fill, and a header, a header column or
    a footer takes no band, as `102b-bands-on` and `103b-bands-one-header-on` show.
    Else the section's fill shows. A merge shows what its anchor shows, across every
    row it spans, as `104b-bands-merged-on` shows.
    """
    where = findShownAddress(table, where)
    cell = table.cells.get(where)
    stated = None if cell is None else cell.cellStyle
    own = None if stated is None else stated.background
    if own is not None and not isinstance(own, FillNone):
        return own
    band = table.tableStyle.bandedRows
    headers = table.headers
    banded = band.visible and (where.row - headers.headerRows) % 2 == 0 and (
        headers.sectionFind(where, table.rowCount) is TableSection.BODY
    )
    if banded:
        return band.fill
    return own or table._cellStyleInheritedFind(where).background or FillNone()


def findTableLine(
    tableStyle: TableStyle, headers: TableHeaders, rowCount: int, colCount: int,
    row: int, column: int, horizontal: bool,
) -> TableLine:
    """Return the table line governing an edge, by the rows or columns it divides.

    `row` and `column` count from one and name the line before the edge, 0 for the
    table's top or left. A horizontal line follows the column it runs through and a
    vertical one its row, as each Gridlines tooltip labels it, and a separator takes
    the edge where a header or footer meets the body, as
    `00-created-table-lines-set-by-pybers` and `-deep-bands-` show in Numbers 15.4.
    """
    if horizontal:
        if row in (0, rowCount):
            return tableStyle.tableOutline
        if headers.headerRows and row == headers.headerRows:
            return tableStyle.headerRowsSeparator
        if headers.footerRows and row == rowCount - headers.footerRows:
            return tableStyle.footerRowsSeparator
        # A header or footer row's own gridlines cross the header columns.
        if row < headers.headerRows:
            return tableStyle.headerRowsHorizontalGridlines
        if row > rowCount - headers.footerRows:
            return tableStyle.footerRowsHorizontalGridlines
        if column <= headers.headerColumns:
            return tableStyle.headerColumnsHorizontalGridlines
        return tableStyle.bodyHorizontalGridlines
    if column in (0, colCount):
        return tableStyle.tableOutline
    # A header or footer row's own gridlines cross the header columns' separator.
    if row <= headers.headerRows:
        return tableStyle.headerRowsVerticalGridlines
    if row > rowCount - headers.footerRows:
        return tableStyle.footerRowsVerticalGridlines
    if headers.headerColumns and column == headers.headerColumns:
        return tableStyle.headerColumnsSeparator
    if column < headers.headerColumns:
        return tableStyle.headerColumnsVerticalGridlines
    return tableStyle.bodyVerticalGridlines


# The Blank theme's lines, 0.35pt black and 0.75pt where a header or footer meets
# the body, as `00-baseline` and a created document both state them.
gridlineStroke: Stroke = Stroke(
    width=Decimal("0.35"), color=Color.black, pattern=StrokeSolid()
)
separatorStroke: Stroke = Stroke(
    width=Decimal("0.75"), color=Color.black, pattern=StrokeSolid()
)
# The Blank theme's band, off and gray, as `00-baseline` and every fixture state it.
bandGray: Color = Color(ColorSpace.SRGB, (Decimal("0.9601849"),) * 3, 1)
# The Blank theme's header fills, as `00-baseline` states them.
headerRowsGray: Color = Color(
    ColorSpace.SRGB,
    (Decimal("0.74361324"), Decimal("0.7537804"), Decimal("0.7506917")), 1,
)
headerColumnsGray: Color = Color(ColorSpace.SRGB, (Decimal("0.8624049"),) * 3, 1)
# The Blank theme's table style, every line shown, as `00-baseline` states it.
blankTableStyle: TableStyle = TableStyle(
    bodyHorizontalGridlines=TableLine(True, gridlineStroke),
    bodyVerticalGridlines=TableLine(True, gridlineStroke),
    headerRowsVerticalGridlines=TableLine(True, gridlineStroke),
    headerColumnsHorizontalGridlines=TableLine(True, gridlineStroke),
    footerRowsVerticalGridlines=TableLine(True, gridlineStroke),
    headerRowsHorizontalGridlines=TableLine(True, gridlineStroke),
    headerColumnsVerticalGridlines=TableLine(True, gridlineStroke),
    footerRowsHorizontalGridlines=TableLine(True, gridlineStroke),
    headerRowsSeparator=TableLine(True, separatorStroke),
    headerColumnsSeparator=TableLine(True, separatorStroke),
    footerRowsSeparator=TableLine(True, separatorStroke),
    tableOutline=TableLine(True, gridlineStroke),
    tableTitle=False,
    tableOutlineTitle=False,
    bandedRows=TableBand(False, bandGray),
    bodyCellStyle=numbersCellStyle,
    headerRowsCellStyle=replace(numbersCellStyle, background=headerRowsGray),
    headerColumnsCellStyle=replace(numbersCellStyle, background=headerColumnsGray),
    footerRowsCellStyle=numbersCellStyle,
    bodyParagraphStyle=ParagraphStyleApplied("Table Style 2"),
    headerRowsParagraphStyle=ParagraphStyleApplied("Table Style 1"),
    headerColumnsParagraphStyle=ParagraphStyleApplied("Table Style 1"),
    footerRowsParagraphStyle=ParagraphStyleApplied("Table Style 1"),
)


def applyTableReset(theme: TableStyle) -> TableStyle:
    """Return a theme's table style with the reset: no body gridlines, outline or wrap.

    As `52-table-reset-styled` encodes it, keeping the theme's own strokes, and every
    section's text in `pybers-base`.
    """
    base = ParagraphStyleApplied(resetParagraphStyleName)
    return replace(
        theme,
        bodyParagraphStyle=base,
        headerRowsParagraphStyle=base,
        headerColumnsParagraphStyle=base,
        footerRowsParagraphStyle=base,
        bodyCellStyle=createdCellStyle,
        headerRowsCellStyle=createdCellStyle,
        headerColumnsCellStyle=createdCellStyle,
        footerRowsCellStyle=createdCellStyle,
        bodyHorizontalGridlines=replace(theme.bodyHorizontalGridlines, visible=False),
        bodyVerticalGridlines=replace(theme.bodyVerticalGridlines, visible=False),
        tableOutline=replace(theme.tableOutline, visible=False),
        tableOutlineTitle=False,
    )


resetTableStyle: TableStyle = applyTableReset(blankTableStyle)

# The lines no Numbers control hides, measured in `-deep-bands-`, so each shows.
alwaysShown: frozenset[str] = frozenset({
    "headerRowsHorizontalGridlines", "headerColumnsVerticalGridlines",
    "footerRowsHorizontalGridlines",
})
# Each setting that is yes or no rather than a line, by its CSS name.
flagNames: frozendict[str, str] = frozendict({
    "table-title": "tableTitle", "table-outline-title": "tableOutlineTitle",
})


__all__ = [
    "TableBand", "TableLine", "TableStyle", "TableStyleChange", "TableStyleError",
    "alwaysShown", "applyTableReset", "bandGray", "blankTableStyle", "buildTableStyle",
    "composeBandRejection", "findComputedCellStyle", "findComputedFill",
    "findComputedCharacterStyle", "findComputedParagraphStyle", "findTableLine",
    "flagNames", "gridlineStroke", "resetParagraphStyleName", "resetTableStyle",
    "sectionFields", "TableSectionFields",
    "separatorStroke", "tableStrokePresets",
]
