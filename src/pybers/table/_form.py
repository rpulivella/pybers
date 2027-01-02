# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table and its cells as the JSON form holds them, and the form built back into both.

The table feature owns which fields a cell shows, so `CellForm` holds exactly the
public names of `Cell`, and rebuilding a cell sets the same private state the archive
reader sets. A formula is written as its text, and as its nodes too when the text
would not parse back to them, such as one holding typed whitespace. A formula whose
text suffices carries `WITHHELD` there. The reader rebuilds a cell among the same
table names it was written with, so the cell's own names decide.

Private. The JSON form's half of the table feature, beside `_read` and `_write`.
"""

import warnings
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import ClassVar

from pybers.absence import UNDETERMINED, WITHHELD
from pybers.addressing.ranges import CellRange
from pybers.addressing.reference import CellAddress
from pybers.drawable.drawables import DrawableStyle, positionFields
from pybers.drawable.placing import findPlacedStyle
from pybers.errors import PybersError, composeRejection, formatChoiceList
from pybers.format.formats import CellFormatBase
from pybers.formula.nodes import Formula
from pybers.formula.parse import parseFormula
from pybers.interchange._leaves import JsonFormError, composeFormRejection
from pybers.interchange._tree import jsonFormReadOnly
from pybers.richtext.tree import RichText
from pybers.style.cells import CellStyle
from pybers.style.strokes import Stroke
from pybers.style.typography import ParagraphStyle, ParagraphStyleApplied
from pybers.table.borders import (
    BorderEdge,
    CellBorders,
    CellBorderSide,
    borderOrderInitial,
)
from pybers.table.bounds import findGridSizeRejection
from pybers.table.cell import Cell
from pybers.table.cells import Table
from pybers.table.filters import TableFilter
from pybers.table.headers import TableHeaders
from pybers.table.kinds import (
    CellKind,
    CellPresentation,
    CellStorage,
    kindValueTypes,
)
from pybers.table.merges import MergeRange
from pybers.table.placement import TablePlacement, resetColumnWidth, resetRowHeight
from pybers.table.tablestyle import TableStyle
from pybers.table.tracks import (
    TrackStyle,
    findTrackStyles,
    findTrackStylesComputed,
    setDefaultTrackSizes,
    setTrackStyle,
)
from pybers.table.values import CellValue

# Kinds whose cell holds no value, so a value of None needs no formula to explain it.
valuelessKinds: frozenset[CellKind] = frozenset(
    {CellKind.EMPTY, CellKind.ERROR, CellKind.UNKNOWN}
)


# A warning points at the script reading a form rather than at pybers.
packageFolder: str = str(Path(__file__).parents[1])


@dataclass(frozen=True, slots=True, kw_only=True)
class CellForm:
    """One cell as the JSON form holds it, in the order `pybers show` prints it."""

    address: CellAddress
    value: CellValue
    kind: CellKind
    formulaText: str | UNDETERMINED | None
    valueCached: bool | None = field(default=None, metadata={jsonFormReadOnly: True})
    presentation: CellPresentation
    cellStyle: CellStyle | None = None
    cellStyleComputed: CellStyle | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    paragraphStyle: ParagraphStyleApplied | None = None
    # The section's paragraph style, where the cell's plain text states none of its own.
    paragraphStyleInherited: ParagraphStyleApplied | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    # Its modeled properties alone: a named root's archive fields add 2.6 KB a cell.
    paragraphStyleComputed: ParagraphStyle | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    richText: RichText | None = None
    borders: CellBorders = CellBorders()
    unrecognizedTypeCode: int | None = None
    formula: Formula | WITHHELD | None = WITHHELD

    # The value is read as the type its kind holds, or as null where a formula
    # backs it, since a formula given no value is held uncalculated.
    jsonFormChoices: ClassVar[frozendict[str, tuple[str, Mapping[CellKind, type]]]] = (
        frozendict(value=("kind", kindValueTypes))
    )


@dataclass(frozen=True, slots=True)
class TableForm:
    """One table as the JSON form holds it, its cells in row order."""

    name: str
    # Omitted for a table to create, which is given a new one.
    identifier: str = field(default="", kw_only=True)
    rowCount: int
    colCount: int
    headers: TableHeaders
    tableStyle: TableStyle
    mergeRanges: tuple[MergeRange, ...]
    cells: tuple[CellForm, ...]
    defaultRowHeight: Decimal = Decimal(resetRowHeight)
    defaultColumnWidth: Decimal = Decimal(resetColumnWidth)
    # Each row or column a person hid or sized, by its address.
    trackStyles: frozendict[CellRange, TrackStyle] = frozendict()
    # Each row or column that does not show, by what hides it.
    trackStylesComputed: frozendict[CellRange, TrackStyle] = field(
        default=frozendict(), metadata={jsonFormReadOnly: True}
    )
    # Which rows its rules show, and how, kept for reading since a save cannot write it.
    filter: TableFilter | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    # What a rebuilt table lacks, since pybers cannot write it.
    unsupported: tuple[str, ...] = ()
    # Its width and height are its visible tracks' sums, computed on writing.
    drawableStyle: DrawableStyle | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )


def buildTableForm(table: Table, extent: CellRange | None = None) -> TableForm:
    """Return a table's form, holding only the cells within `extent` if one is given."""
    cells = sorted(table.cells.items(), key=lambda each: each[0].asRowColumn())
    placement = table._placement
    return TableForm(
        name=table.name, identifier=table.identifier, rowCount=table.rowCount,
        colCount=table.colCount, headers=table.headers, tableStyle=table.tableStyle,
        mergeRanges=tuple(table.mergeRanges),
        cells=tuple(
            buildCellForm(cell) for address, cell in cells
            if extent is None or extent.covers(address)
        ),
        defaultRowHeight=placement.defaultRowHeight,
        defaultColumnWidth=placement.defaultColumnWidth,
        trackStyles=findTrackStyles(table),
        trackStylesComputed=findTrackStylesComputed(table),
        filter=table.filter,
        # A part of a table is read back as that part, which holds none of these.
        unsupported=table.unsupported if extent is None else (),
        drawableStyle=findPlacedStyle(table.sheet, table),
    )


def buildCellForm(cell: Cell) -> CellForm:
    """Return a cell's form, its nodes carried only when its text would lose them."""
    text, stored = cell.formulaText, cell.formula
    formula: Formula | WITHHELD | None = stored
    if stored is not None and isinstance(text, str) and isTextRoundTripped(
        text, cell.address, cell.tableNames, stored
    ):
        formula = WITHHELD
    return CellForm(
        address=cell.address, value=cell.value, kind=cell.kind, formulaText=text,
        valueCached=cell.valueCached, presentation=cell.presentation,
        cellStyle=cell.cellStyle,
        cellStyleComputed=(
            None if cell.table is None else cell.table.cellStyleComputed(cell.address)
        ),
        paragraphStyle=cell.paragraphStyle,
        paragraphStyleInherited=cell.paragraphStyleInheritedFind(),
        paragraphStyleComputed=findModeledParagraphStyle(cell),
        richText=cell.richText,
        borders=cell.borders,
        unrecognizedTypeCode=cell.unrecognizedTypeCode, formula=formula,
    )


def findModeledParagraphStyle(cell: Cell) -> ParagraphStyle | None:
    """Return the modeled properties a cell's text shows, omitting `archiveFields`."""
    computed = cell.paragraphStyleComputed()
    if computed is None:
        return None
    return replace(
        computed, archiveFields=frozendict(), archiveParagraphFields=frozendict()
    )


def isTextRoundTripped(
    text: str, address: CellAddress, names: Mapping[str, str], formula: Formula
) -> bool:
    """Report whether a formula's text parses back to its nodes, given these names."""
    try:
        return parseFormula(text, address, tables=names) == formula
    except PybersError:
        return False


@contextmanager
def qualifyFaults(path: str) -> Iterator[None]:
    """Turn what a model call rejects into a rejection of the form's part at a path."""
    try:
        yield
    except JsonFormError:
        raise
    except PybersError as exc:
        raise composeFormRejection(
            path, f"does not read: {str(exc).removesuffix('.')}"
        ) from exc


def buildTable(form: TableForm, path: str) -> Table:
    """Return the table a form describes, its formulas left for `setFormulas`.

    Built by the calls a script makes, so each judges its own part and no form reaches
    a state a script could not. A table's style and a cell's hold whatever Numbers
    stored, and the save judges them.
    """
    rejection = findGridSizeRejection(form.rowCount, form.colCount)
    if rejection is not None:
        raise composeFormRejection(
            path, f"does not read: {rejection.removesuffix('.')}"
        )
    if form.unsupported:
        warnings.warn(
            f"The table {form.name!r} is built without its "
            f"{formatChoiceList(form.unsupported)}, which pybers does not support.",
            skip_file_prefixes=(packageFolder,),
        )
    with qualifyFaults(path):
        table = Table(
            name=form.name, rowCount=form.rowCount, colCount=form.colCount,
            identifier=form.identifier, _tableStyle=form.tableStyle,
        )
    table._placement = TablePlacement(
        DrawableStyle() if form.drawableStyle is None
        else replace(
            form.drawableStyle, width=None, height=None, **dict.fromkeys(positionFields)
        ),
    )
    with qualifyFaults(path):
        setDefaultTrackSizes(table, form.defaultRowHeight, form.defaultColumnWidth)
    with qualifyFaults(f"{path}.headers"):
        if form.headers != table.headers:
            table.headersSet(
                headerRows=form.headers.headerRows,
                headerColumns=form.headers.headerColumns,
                footerRows=form.headers.footerRows,
            )
    for index, merge in enumerate(form.mergeRanges):
        with qualifyFaults(f"{path}.mergeRanges[{index}]"):
            table.mergeAdd(merge.extent)
    for track, trackStyle in form.trackStyles.items():
        with qualifyFaults(f"{path}.trackStyles.{track}"):
            setTrackStyle(table, track, trackStyle)
    for index, cellForm in enumerate(form.cells):
        addCell(table, cellForm, f"{path}.cells[{index}]")
        addBorders(table, cellForm)
    return table


def addBorders(table: Table, form: CellForm) -> None:
    """Store each side of a cell's borders, along a merge's whole side for a merge.

    A form holds no order, so a stroke that prevails takes one more than one that
    does not, which is all that decides the line drawn. A side `MIXED` along a merge
    holds no one stroke to store.
    """
    merge = table.mergeFind(form.address)
    extent = merge.extent if merge is not None else CellRange.fromReferences(
        form.address, form.address
    )
    top, left, bottom, right = (
        extent.startRow, extent.startCol, extent.endRow, extent.endCol,
    )
    assert top is not None and left is not None
    assert bottom is not None and right is not None
    spans = {
        CellBorderSide.TOP: [(top, column) for column in range(left, right + 1)],
        CellBorderSide.BOTTOM: [(bottom, column) for column in range(left, right + 1)],
        CellBorderSide.LEFT: [(row, left) for row in range(top, bottom + 1)],
        CellBorderSide.RIGHT: [(row, right) for row in range(top, bottom + 1)],
    }
    for side, positions in spans.items():
        border = getattr(form.borders, side.value)
        if border is None or not isinstance(border.stroke, Stroke):
            continue
        order = borderOrderInitial + (2 if border.prevails else 1)
        for row, column in positions:
            key = (
                table._rowIdentities[row - 1], table._columnIdentities[column - 1],
                side,
            )
            table._borders.edges[key] = BorderEdge(border.stroke, order)
        table._borders.maxOrder = max(table._borders.maxOrder, order)


def addCell(table: Table, form: CellForm, path: str) -> None:
    """Give a table the cell a form describes, as the archive reader gives one."""
    backed = form.formulaText is not None
    if form.valueCached is not None and form.valueCached is not backed:
        raise JsonFormError(composeRejection(
            f"{path}.valueCached", f"is {str(form.valueCached).lower()}, and the "
            f"cell {'holds' if backed else 'holds no'} formula",
        ))
    if form.value is None and not backed and form.kind not in valuelessKinds:
        raise JsonFormError(
            composeRejection(path, f"is a {form.kind} cell holding no value")
        )
    if form.unrecognizedTypeCode is not None and form.kind is not CellKind.UNKNOWN:
        raise JsonFormError(composeRejection(
            path, "holds an unrecognized type code, and its kind is "
            f"{form.kind}, not unknown",
        ))
    if (form.richText is not None) is not (form.kind is CellKind.RICH_TEXT):
        raise JsonFormError(composeRejection(
            path, f"is a {form.kind} cell and holds "
            f"{'no ' if form.richText is None else ''}richText",
        ))
    if form.richText is not None and form.richText.text != form.value:
        raise JsonFormError(composeRejection(
            f"{path}.richText", "does not hold the text its value holds",
        ))
    if form.address in table.cells:
        raise JsonFormError(composeRejection(
            path, f"is a second cell at {form.address}", "Provide each cell once"
        ))
    with qualifyFaults(path):
        cell = table.cell(form.address)
    cell._stored = CellStorage(
        form.kind, form.presentation, form.unrecognizedTypeCode, form.cellStyle,
        form.paragraphStyle, form.richText,
    )
    cell._value = form.value
    cell._storedValue = form.value
    # The form's cell has no record yet, so its format is one the save must write.
    stated = form.presentation.format
    cell._formatAsked = stated if isinstance(stated, CellFormatBase) else None
    if form.cellStyle is not None:
        cell._cellStyleAsked = form.cellStyle
    if form.paragraphStyle is not None:
        cell._paragraphStyleAsked = form.paragraphStyle
    if form.richText is not None:
        cell._richTextAsked = form.richText


def setFormulas(table: Table, form: TableForm, path: str) -> None:
    """Give each cell its formula, once the table can name every table it reaches.

    Nodes the form carries are used when they render as its text, and text alone
    is parsed against the cell, so a form never holds a formula it does not show.
    """
    for index, cellForm in enumerate(form.cells):
        where = f"{path}.cells[{index}]"
        cell = table.cells[cellForm.address]
        text, formula = cellForm.formulaText, cellForm.formula
        if text is None:
            if isinstance(formula, Formula):
                raise JsonFormError(composeRejection(
                    where, "carries formula nodes and no formulaText",
                    "Give the formulaText the nodes show",
                ))
            continue
        if formula is None:
            raise JsonFormError(
                composeRejection(where, "has formulaText and a formula of null")
            )
        if isinstance(formula, Formula):
            cell.formula = formula
            cell._storedFormula = formula if cell.value is not None else None
            if cell.formulaText != text:
                raise JsonFormError(composeRejection(
                    f"{where}.formulaText {text!r}", "differs from what its nodes "
                    f"show, {cell.formulaText!r}",
                ))
            continue
        if text is UNDETERMINED:
            raise JsonFormError(composeRejection(
                f"{where}.formulaText", "is UNDETERMINED with no formula nodes",
                "Provide the nodes in `formula`",
            ))
        with qualifyFaults(f"{where}.formulaText"):
            cell.formulaSet(text)
        cell._storedFormula = cell.formula if cell.value is not None else None


__all__ = [
    "CellForm",
    "TableForm",
    "buildCellForm",
    "buildTable",
    "buildTableForm",
    "setFormulas",
]
