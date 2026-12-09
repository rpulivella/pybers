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

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import ClassVar

from pybers.absence import WITHHELD
from pybers.addressing.ranges import CellRange
from pybers.addressing.reference import CellAddress
from pybers.errors import PybersError, composeRejection
from pybers.format.formats import CellFormatBase
from pybers.formula.nodes import Formula
from pybers.formula.parse import parseFormula
from pybers.interchange._leaves import JsonFormError, composeFormRejection
from pybers.interchange._tree import jsonFormReadOnly
from pybers.richtext.runs import RichText
from pybers.style.cells import CellStyle
from pybers.style.strokes import Stroke
from pybers.style.typography import ParagraphStyle, ParagraphStyleApplied
from pybers.table.borders import (
    BorderEdge,
    CellBorders,
    CellBorderSide,
    borderOrderInitial,
)
from pybers.table.cell import Cell, CellValue
from pybers.table.cells import Table
from pybers.table.headers import TableHeaders
from pybers.table.kinds import (
    CellKind,
    CellPresentation,
    CellStorage,
    kindValueTypes,
)
from pybers.table.merges import MergeRange
from pybers.table.tablestyle import TableStyle

# Kinds whose cell holds no value, so a value of None needs no formula to explain it.
valuelessKinds: frozenset[CellKind] = frozenset(
    {CellKind.EMPTY, CellKind.ERROR, CellKind.UNKNOWN}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class CellForm:
    """One cell as the JSON form holds it, in the order `pybers show` prints it."""

    address: CellAddress
    value: CellValue
    kind: CellKind
    formulaText: str | None
    valueCached: bool | None = field(default=None, metadata={jsonFormReadOnly: True})
    presentation: CellPresentation
    cellStyle: CellStyle | None = None
    cellStyleComputed: CellStyle | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    paragraphStyle: ParagraphStyleApplied | None = None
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
    identifier: str
    rowCount: int
    colCount: int
    headers: TableHeaders
    tableStyle: TableStyle
    mergeRanges: tuple[MergeRange, ...]
    cells: tuple[CellForm, ...]


def buildTableForm(table: Table, extent: CellRange | None = None) -> TableForm:
    """Return a table's form, holding only the cells within `extent` if one is given."""
    cells = sorted(table.cells.items(), key=lambda each: each[0].asRowColumn())
    return TableForm(
        name=table.name, identifier=table.identifier, rowCount=table.rowCount,
        colCount=table.colCount, headers=table.headers, tableStyle=table.tableStyle,
        mergeRanges=tuple(table.mergeRanges),
        cells=tuple(
            buildCellForm(cell) for address, cell in cells
            if extent is None or extent.covers(address)
        ),
    )


def buildCellForm(cell: Cell) -> CellForm:
    """Return a cell's form, its nodes carried only when its text would lose them."""
    text, stored = cell.formulaText, cell.formula
    formula: Formula | WITHHELD | None = stored
    if stored is not None and text is not None and isTextRoundTripped(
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
        paragraphStyleComputed=findModeledParagraphStyle(cell),
        richText=cell.richText,
        borders=cell.borders,
        unrecognizedTypeCode=cell.unrecognizedTypeCode, formula=formula,
    )


def findModeledParagraphStyle(cell: Cell) -> ParagraphStyle | None:
    """Return the modeled properties a cell's text shows, None outside a document."""
    table = cell.table
    if table is None or table.document is None:
        return None
    computed = table.cellParagraphStyleComputed(cell.address)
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


def buildTable(form: TableForm, path: str) -> Table:
    """Return the table a form describes, its formulas left for `setFormulas`."""
    table = Table(
        name=form.name, rowCount=form.rowCount, colCount=form.colCount,
        mergeRanges=list(form.mergeRanges), identifier=form.identifier,
        _headers=form.headers, _tableStyle=form.tableStyle,
    )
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
    if form.richText is not None and isinstance(form.value, str):
        length = len(form.value)
        for part in ("paragraphs", "runs"):
            ends = [(each.start, each.end) for each in getattr(form.richText, part)]
            starts = [0] + [end for _, end in ends[:-1]]
            if not ends or [start for start, _ in ends] != starts or (
                ends[-1][1] != length
            ):
                raise JsonFormError(composeRejection(
                    f"{path}.richText.{part}", f"do not cover its {length} "
                    "characters in order, each starting where the one before ends",
                ))
    try:
        cell = table.cell(form.address)
    except PybersError as exc:
        raise composeFormRejection(
            path, f"does not read: {str(exc).removesuffix('.')}"
        ) from exc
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
            if cell.formulaText != text:
                raise JsonFormError(composeRejection(
                    f"{where}.formulaText {text!r}", "differs from what its nodes "
                    f"show, {cell.formulaText!r}",
                ))
            continue
        try:
            cell.formulaSet(text)
        except PybersError as exc:
            raise composeFormRejection(
                f"{where}.formulaText", f"does not read: {str(exc).removesuffix('.')}"
            ) from exc


__all__ = [
    "CellForm",
    "TableForm",
    "buildCellForm",
    "buildTable",
    "buildTableForm",
    "setFormulas",
]
