# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What a golden should show in Numbers, generated from its JSON form on every run.

The golden is written as its JSON form and read back, and every filled cell of every
table of what reads back is expected: its kind, value, formula, format, control and
the fill its own style states. Every cell of every table, filled or not, is expected
at the alignment its paragraph style states.
What the JSON form loses therefore fails the check rather than passing unseen. Numbers
is the independent reader, so a check compares the two. A measurement labels each
value in row 1 with text in row 2, and such a label is shown beside the cell it
describes.
"""

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pybers
from pybers import (
    UNDETERMINED,
    CellControl,
    CellFormat,
    CellFormatAutomatic,
    CellKind,
    CurrencyAmount,
    Fill,
)
from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.cells import findSlotValue
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.types import findArchiveTypeId
from pybers.table._read import iterateCellRecords

# The slot naming a cell's own paragraph style, a `styleTable` key, measured in 98b.
textStyleSlot: tuple[int, int] = (8, 0x40)

# A paragraph style's alignment as Numbers' scripting names it, natural `auto align`.
alignmentNames: frozendict[int, str] = frozendict({
    0: "left", 1: "right", 2: "center", 3: "justify", 4: "auto align",
})

# A measurement's layout: each value in row 1, the text describing it in row 2.
measuredRow: int = 1
labelRow: int = 2


@dataclass(frozen=True, slots=True)
class ExpectedCell:
    """One filled cell as pybers reads it, and the cell beneath that describes it."""

    cell: str
    kind: CellKind
    value: pybers.CellValue
    formula: str | None
    format: CellFormat | None
    control: CellControl | None
    currencyMenu: str | None
    label: str | None
    background: Fill | None = None


@dataclass(frozen=True, slots=True)
class ExpectedTable:
    """One table's size, merges and filled cells, and every cell's stated alignment."""

    sheet: str
    table: str
    rows: int
    columns: int
    merges: tuple[str, ...]
    cells: tuple[ExpectedCell, ...]
    alignments: tuple[tuple[str, ...], ...]
    # Each visible row or column whose size is known, by its address, `3` or `B`.
    trackSizes: frozendict[str, Decimal] = frozendict()


@dataclass(frozen=True, slots=True)
class ExpectedValues:
    """Everything a golden should show, table by table, and its JSON form."""

    golden: Path
    tables: tuple[ExpectedTable, ...]
    jsonForm: str


def formatMenuCurrency(code: str, document: pybers.Document) -> str:
    """Return a currency as Numbers' Currency menu titles it, `Swiss Franc (CHF)`."""
    shown = document.currencySymbolFind(code) or code
    return f"{pybers.findCurrency(code).name} ({shown})"


def findLabels(table: pybers.Table) -> dict[pybers.CellAddress, pybers.CellAddress]:
    """Return each measured cell's label, when a table is laid out as a measurement.

    A label beneath an empty cell describes nothing, so it is left its own entry. The
    rows below the labels may hold what the measured cells read, but never text, which
    is how a table of text data is told from a measurement.
    """
    filled = {address: cell for address, cell in table.cells.items()
              if cell.value is not None or cell.formula is not None}
    labels = [address for address in filled if address.row == labelRow]
    textBelow = any(address.row > labelRow and isinstance(cell.value, str)
                    for address, cell in filled.items())
    if not labels or textBelow or not all(
        isinstance(filled[label].value, str) and filled[label].formula is None
        for label in labels
    ):
        return {}
    return {measured: label for label in labels
            if (measured := pybers.CellAddress(measuredRow, label.col)) in filled}


def readExpectedCell(
    cell: pybers.Cell, document: pybers.Document, label: pybers.CellAddress | None
) -> ExpectedCell:
    """Return one filled cell as pybers reads it."""
    presentation = cell.presentation
    if presentation.format is UNDETERMINED:
        raise RuntimeError(f"{cell.address} was read with an edit pending")
    value = cell.value
    menu = (formatMenuCurrency(value.currency, document)
            if isinstance(value, CurrencyAmount) else None)
    return ExpectedCell(
        cell=str(cell.address), kind=cell.kind, value=value,
        formula=None if cell.formulaText is None else str(cell.formulaText),
        format=presentation.format,
        control=presentation.control, currencyMenu=menu,
        label=None if label is None else str(label),
        background=None if cell.cellStyle is None else cell.cellStyle.background,
    )


def readParagraphAlignment(index: ArchiveIndex, identifier: int) -> str:
    """Return the alignment a paragraph style states, or the first its parents state."""
    style = index.identifierResolve(identifier, tswp.ParagraphStyleArchive)
    while not style.para_properties.HasField("alignment") and style.super.HasField(
        "parent"
    ):
        style = index.resolve(style.super.parent, tswp.ParagraphStyleArchive)
    return alignmentNames[style.para_properties.alignment]


def readModelAlignments(
    index: ArchiveIndex, model: tst.TableModelArchive
) -> tuple[tuple[str, ...], ...]:
    """Return every cell's stated alignment, its own paragraph style over its section's.

    Where a header row meets a header column the row's style is taken, unmeasured.
    """
    styles = index.resolve(model.base_data_store.styleTable, tst.TableDataList)
    keyed = {entry.key: entry.reference.identifier for entry in styles.entries}
    own = {
        address.asRowColumn(): keyed[key]
        for address, record in iterateCellRecords(index, model, None)
        if (key := findSlotValue(record, textStyleSlot)) is not None
    }
    rows, columns = model.number_of_rows, model.number_of_columns
    grid = []
    for row in range(1, rows + 1):
        line = []
        for column in range(1, columns + 1):
            section = (
                model.header_row_text_style if row <= model.number_of_header_rows
                else model.footer_row_text_style
                if row > rows - model.number_of_footer_rows
                else model.header_column_text_style
                if column <= model.number_of_header_columns
                else model.body_text_style
            )
            styleId = own.get((row, column), section.identifier)
            line.append(readParagraphAlignment(index, styleId))
        grid.append(tuple(line))
    return tuple(grid)


def readStatedAlignments(
    golden: Path,
) -> dict[tuple[str, str], tuple[tuple[str, ...], ...]]:
    """Return each table's grid of stated alignments, by sheet and table name."""
    index = ArchiveIndex(readPackage(golden))
    tableInfo = findArchiveTypeId(tst.TableInfoArchive)
    grids = {}
    for reference in findRoot(index).sheets:
        sheet = index.resolve(reference, tn.SheetArchive)
        for drawable in sheet.drawable_infos:
            if index.referenceTypeFind(drawable) != tableInfo:
                continue
            info = index.resolve(drawable, tst.TableInfoArchive)
            model = index.resolve(info.tableModel, tst.TableModelArchive)
            grids[(sheet.name, model.table_name)] = readModelAlignments(index, model)
    return grids


def buildExpectedValues(golden: Path) -> ExpectedValues:
    """Return what every table of a golden should show, read through its JSON form."""
    document = pybers.open(golden)
    jsonForm = pybers.formatJsonForm(document)
    readBack = pybers.parseJsonForm(jsonForm)
    assert isinstance(readBack, pybers.Document)
    alignments = readStatedAlignments(golden)
    tables = []
    for sheet in readBack.sheets:
        for table in sheet.tables:
            labels = findLabels(table)
            cells = tuple(
                readExpectedCell(cell, document, labels.get(address))
                for address, cell in sorted(
                    table.cells.items(), key=lambda each: each[0].asRowColumn())
                if cell.value is not None or cell.formula is not None
            )
            tables.append(ExpectedTable(
                sheet=sheet.name, table=table.name, rows=table.rowCount,
                columns=table.colCount,
                merges=tuple(str(merge.extent) for merge in table.mergeRanges),
                cells=cells, alignments=alignments[(sheet.name, table.name)],
                trackSizes=readTrackSizes(table),
            ))
    return ExpectedValues(golden, tuple(tables), jsonForm)


def readTrackSizes(table: pybers.Table) -> frozendict[str, Decimal]:
    """Return each visible track's size, a height pybers cannot compute omitted."""
    tracks = [
        *map(str, range(1, table.rowCount + 1)),
        *map(pybers.toColumnLetter, range(1, table.colCount + 1)),
    ]
    visible = pybers.TrackVisibility.VISIBLE
    return frozendict({
        track: size for track in tracks
        if table.trackStyleComputed(track).visibility is visible
        for style in (table.trackStyleComputed(track),)
        for size in (style.height if style.width is None else style.width,)
        if isinstance(size, Decimal)
    })


def readJsonTree(value: object) -> object:
    """Return a value as the JSON form writes it, each number a Decimal."""
    return json.loads(
        pybers.formatJsonForm(value), parse_float=Decimal, parse_int=Decimal
    )


def formatValue(value: pybers.CellValue) -> str:
    """Return a value as the JSON form writes it, a currency amount by its amount."""
    shown = value.amount if isinstance(value, CurrencyAmount) else value
    return pybers.formatJsonForm(shown)


def listControlFields(control: CellControl) -> list[tuple[str, str]]:
    """Return a control's type and settings, by the names its JSON form gives them."""
    tree = readJsonTree(control)
    assert isinstance(tree, dict)
    return [
        (name, ", ".join(map(str, setting)) if isinstance(setting, list)
         else str(setting).lower() if isinstance(setting, bool) else str(setting))
        for name, setting in tree.items()
    ]


def formatFormat(cell: ExpectedCell) -> str:
    """Return a cell's format and whether a person chose it, `currency, chosen`."""
    match cell.format:
        case None:
            return "none"
        case CellFormatAutomatic(computed=shown):
            family = "unknown" if shown is UNDETERMINED else shown.formatFamily.value
            return f"automatic, shown as {family}"
        case chosen:
            return f"{chosen.formatFamily.value}, chosen"


def writeExpectationsJson(expected: ExpectedValues, into: Path) -> Path:
    """Write the machine form of the expectations, which is the golden's JSON form."""
    path = into / "expectations.json"
    path.write_text(expected.jsonForm + "\n")
    return path


def listCellBullets(cell: ExpectedCell) -> list[str]:
    """Return a cell's JSON form flattened, one labeled bullet per leaf."""
    bullets = []
    if cell.value is not None:
        shown = formatValue(cell.value)
        bullets.append(f"- value: `{shown.strip(chr(34))}`")
    if cell.formula is not None:
        bullets.append(f"- formula: `{cell.formula}`")
    bullets.append(f"- kind: {cell.kind.value}")
    bullets.append(f"- format: {formatFormat(cell)}")
    if cell.currencyMenu is not None:
        bullets.append(f"- currency: {cell.currencyMenu}")
    if cell.control is not None:
        for name, setting in listControlFields(cell.control):
            bullets.append(f"- {name}: {setting}")
    return bullets


def writeExpectations(expected: ExpectedValues, into: Path) -> Path:
    """Write what Numbers should show, each measured cell followed by its label."""
    lines = [f"# {expected.golden.name}"]
    for table in expected.tables:
        merged = ", ".join(table.merges) or "nothing"
        lines += ["", f"## {table.sheet} › {table.table}", "",
                  f"{table.rows} rows × {table.columns} columns · merged {merged} · "
                  f"{len(table.cells)} filled, every other cell empty"]
        labels = {cell.label: cell.cell for cell in table.cells if cell.label}
        byName = {cell.cell: cell for cell in table.cells}
        for cell in table.cells:
            if cell.cell in labels:
                continue
            heading = f"### {cell.cell}" + (" · measured" if cell.label else "")
            lines += ["", heading, *listCellBullets(cell)]
            if cell.label is not None:
                label = byName[cell.label]
                lines += ["", f"### {label.cell} · describes {cell.cell}",
                          f"- value: {label.value}", f"- format: {formatFormat(label)}"]
    path = into / "expectations.md"
    path.write_text("\n".join(lines) + "\n")
    return path


__all__ = [
    "ExpectedCell",
    "labelRow",
    "measuredRow",
    "ExpectedTable",
    "ExpectedValues",
    "buildExpectedValues",
    "formatValue",
    "listControlFields",
    "writeExpectations",
    "writeExpectationsJson",
]
