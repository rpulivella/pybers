# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How every golden is built: its source document and the mutation pybers writes into it.

A golden with no source starts from a document `pybers.create` made.

The one place a golden's construction is written down. `test_goldens.py` rebuilds each
from here and compares the whole archive, and `--golden-write` writes each from here,
so no golden is made any other way. A test asserting what a golden holds reads its
writes from here rather than keeping a second copy.
"""

import dataclasses
import datetime
import random
import tempfile
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pybers
from conftest import copyDocument, firaSansDirectory
from pybers import (
    CellValueFill,
    CurrencyAmount,
    Formula,
    FormulaReferenceRelocation,
)
from pybers.style.merging import updateStyles
from tools.local.lib.golden_expected import labelRow, measuredRow

relative = FormulaReferenceRelocation.PRESERVE_RELATIVE_POSITION
named = FormulaReferenceRelocation.PRESERVE_NAMED_CELL
repeat = CellValueFill.REPEAT_SOURCE_VALUE
series = CellValueFill.CONTINUE_SERIES
# The region a golden starting from a created document is created in.
createdLocale: str = "en_US"

@dataclass(frozen=True, slots=True)
class GoldenBuilder:
    """One golden: its name, the document it starts from, and what pybers writes.

    A source of None starts from a document created in `createdLocale`, and a golden
    starting from a fixture or measurement names in `sourceReason` the ticket enabling
    pybers to create its source, or why it does not. `labeled` marks a golden laid out
    as a measurement, and from a source, the label beneath each changed cell is
    rewritten.
    """

    name: str
    source: str | None
    updateDocument: Callable[[pybers.Document], None]
    labeled: bool = False
    sourceReason: str = ""


def buildPlace(left: float, top: float) -> pybers.DrawableStyle:
    """Return the style placing a table's top-left corner at a point."""
    return pybers.DrawableStyle(left=Decimal(str(left)), top=Decimal(str(top)))


@contextmanager
def holdSeededIdentities(name: str) -> Iterator[None]:
    """Make every identity pybers creates follow from a golden's name, while it builds.

    pybers gives a created line, sheet or table a random identity, as Numbers does, so
    without a seed no two builds of a golden would agree.
    """
    generator = random.Random(name)
    created = uuid.uuid4
    uuid.uuid4 = lambda: uuid.UUID(int=generator.getrandbits(128), version=4)
    try:
        yield
    finally:
        uuid.uuid4 = created


def findShownText(table: pybers.Table, address: pybers.CellAddress) -> str:
    """Return what a cell holds as text: its formula, value, or the merge over it."""
    merge = table.mergeFind(address)
    if merge is not None and merge.anchor != address:
        return f"covered by the merge {merge.extent}"
    cell = table.cell(address)
    if cell.formula is not None:
        return str(cell.formulaText or "")
    return pybers.formatCellValue(cell.value)


def formatGoldenLabel(shown: str, sourceLabel: str) -> str:
    """Return the label beneath a cell pybers changed: what it wrote, and over what."""
    return f"written by pybers as {shown} over {sourceLabel}"


@dataclass(frozen=True, slots=True)
class GoldenCase:
    """One case of a golden: the change it makes to one cell, and its label."""

    label: str
    apply: Callable[[pybers.Document, str], None]


def writeLabel(document: pybers.Document, reference: str, text: str) -> None:
    """Write a label describing a cell, wrapped so it reads in full in the sheet."""
    document.cellSet(reference, text)
    document.cellStyleUpdate(
        reference, pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP)
    )


def buildCaseTable(
    document: pybers.Document, tableName: str, cases: tuple[GoldenCase, ...],
    drawableStyle: pybers.DrawableStyle | None = None,
) -> None:
    """Lay out one case per column, its label beneath, then a column left empty.

    The one layout every golden declared as cases shares, as a measurement is laid
    out, so a change here reaches each such golden when it is regenerated.
    """
    columns = len(cases) + 1
    document.sheet().tableAdd(
        tableName, rows=labelRow, cols=columns, drawableStyle=drawableStyle
    )
    labels = [*(case.label for case in cases), "empty"]
    for column, case in enumerate(cases, start=1):
        measured = pybers.CellAddress(measuredRow, column)
        case.apply(document, f"::{tableName}::{measured}")
    for column, label in enumerate(labels, start=1):
        where = pybers.CellAddress(labelRow, column)
        writeLabel(document, f"::{tableName}::{where}", label)


@dataclass(frozen=True, slots=True)
class GoldenTableCase:
    """One case of a golden whose subject is a table: its change, and its label."""

    label: str
    apply: Callable[[pybers.Document, pybers.Table], None]


# Points between case tables, room for a row Numbers grows as it wraps.
tableCasePitch: float = 240.0
# Points from a case table's left edge to its label, past its three 72pt columns.
tableCaseLabelOffset: float = 252.0
# What each section of a case table holds, so its box shows on text of its own.
sectionTexts: tuple[tuple[str, str], ...] = (
    ("A1", "corner"), ("B1", "header"), ("C1", "header"),
    ("A2", "side"), ("B2", "body text long enough to wrap"), ("C2", "body"),
    ("A3", "side"), ("B3", "body"), ("C3", "body"),
    ("A4", "side"), ("B4", "footer"), ("C4", "footer"),
)


def buildTableCases(
    document: pybers.Document, cases: tuple[GoldenTableCase, ...]
) -> None:
    """Lay out one table per case, each section labeled, its label in a table beside.

    The one layout every golden declared as table cases shares: four rows by three
    columns, one header row, one header column and one footer row, so every section
    shows. The label sits in its own table, three columns merged so it wraps, since
    a case restyles every section of its own table. It stands in for a text box until
    pybers writes one (PYB-271). Each case sits a fixed pitch below the last, since
    Numbers grows a row that wraps.
    """
    for at, case in enumerate(cases):
        top = at * tableCasePitch
        table = document.sheet().tableAdd(
            case.label, rows=4, cols=3, drawableStyle=buildPlace(0.0, top)
        )
        table.headersSet(headerRows=1, headerColumns=1, footerRows=1)
        for address, text in sectionTexts:
            table.cell(address).value = text
        case.apply(document, table)
        label = document.sheet().tableAdd(
            f"{case.label} label", rows=1, cols=3,
            drawableStyle=buildPlace(tableCaseLabelOffset, top),
        )
        label.mergeAdd("A1:C1")
        writeLabel(
            document, f"::{pybers.escapeSelectorName(label.name)}::A1", case.label
        )


@dataclass(frozen=True, slots=True)
class MeasuredCell:
    """A measured cell's text, how it shows it, and the label beneath it."""

    shown: str
    presentation: str
    label: str


def findPresentationText(table: pybers.Table, address: pybers.CellAddress) -> str:
    """Return a cell's format and control as text, Automatic named without its pick.

    The pick is omitted because it is UNDETERMINED until a save, and a label is
    written before one. A merge's covered cell shows nothing of its own.
    """
    merge = table.mergeFind(address)
    if merge is not None and merge.anchor != address:
        return ""
    shown = table.cell(address).presentation
    cellFormat = (
        "none" if shown.format is None
        else "automatic" if isinstance(shown.format, pybers.CellFormatAutomatic)
        else pybers.formatCellFormat(shown.format)
    )
    if shown.control is None:
        return cellFormat
    return f"{cellFormat} through {pybers.formatCellControl(shown.control)}"


def findGoldenLabel(source: MeasuredCell, built: MeasuredCell) -> str:
    """Return the label a measured cell should carry once pybers has changed it.

    A changed value is named alone, and a format or control changed over the same
    value is named with it.
    """
    if built.shown != source.shown:
        return formatGoldenLabel(built.shown, source.label)
    if built.presentation != source.presentation:
        return formatGoldenLabel(
            f"{built.shown} in {built.presentation}", source.label
        )
    return source.label


def listMeasuredCells(table: pybers.Table) -> list[pybers.CellAddress]:
    """Return the address of every measured cell, the row its labels describe."""
    return [pybers.CellAddress(measuredRow, column)
            for column in range(1, table.colCount + 1)]


def readMeasuredCells(table: pybers.Table) -> dict[pybers.CellAddress, MeasuredCell]:
    """Return each measured cell's text, presentation and label, by its address."""
    return {
        address: MeasuredCell(
            findShownText(table, address),
            findPresentationText(table, address),
            str(table.cell(row=labelRow, col=address.col).value),
        )
        for address in listMeasuredCells(table)
    }


def writeGoldenLabels(
    table: pybers.Table, before: dict[pybers.CellAddress, MeasuredCell]
) -> None:
    """Rewrite the label beneath every measured cell the mutation changed."""
    for address, measured in readMeasuredCells(table).items():
        wanted = findGoldenLabel(before[address], measured)
        if wanted != before[address].label:
            table.cell(row=labelRow, col=address.col).value = wanted


def buildGolden(builder: GoldenBuilder, into: Path) -> Path:
    """Write a golden's mutation into its source or a created document, return it."""
    with holdSeededIdentities(builder.name):
        if builder.source is None:
            working = into / f"{builder.name}.numbers"
            document = pybers.create(createdLocale)
            builder.updateDocument(document)
            document.save(working)
            return working
        working = copyDocument(builder.source, into)
        document = pybers.open(working)
        if builder.labeled:
            table = findFirstTable(document)
            before = readMeasuredCells(table)
            builder.updateDocument(document)
            writeGoldenLabels(table, before)
        else:
            builder.updateDocument(document)
        document.save()
    return working


def findFirstTable(document: pybers.Document) -> pybers.Table:
    """Return the document's first table, which every measurement edits."""
    return document.sheets[0].tables[0]


def writeValues(
    writes: tuple[tuple[str, pybers.CellValue], ...],
) -> Callable[[pybers.Document], None]:
    """Return a mutation writing each value into the first table, in order."""

    def updateDocument(document: pybers.Document) -> None:
        table = findFirstTable(document)
        for address, value in writes:
            table.cell(address).value = value

    return updateDocument


def writeFormulaTexts(
    sheet: str, table: str, formulas: tuple[tuple[str, str], ...],
) -> Callable[[pybers.Document], None]:
    """Return a mutation writing each formula as text into one table, in order."""

    def updateDocument(document: pybers.Document) -> None:
        target = document.sheet(sheet).table(table)
        for address, text in formulas:
            target.cell(address).formulaText = text

    return updateDocument


# ── 11: values written over each kind ───────────────────────────────────────

# Each golden's writes into its measurement, every one of whose cells it changes.
kindWrites: dict[str, tuple[str, tuple[tuple[str, pybers.CellValue], ...]]] = {
    "11-booleans-written-by-pybers": ("90-values-for-booleans", (
        ("A1", True), ("B1", False), ("C1", False), ("D1", True), ("E1", True),
    )),
    "11-dates-written-by-pybers": ("90b-values-for-dates", (
        ("A1", datetime.datetime(2027, 1, 31)),
        ("B1", datetime.datetime(2026, 10, 20, 9, 30)),
        ("C1", datetime.datetime(2027, 6, 16)),
        ("D1", datetime.datetime(2026, 12, 25, 18, 45)),
    )),
    "11-durations-written-by-pybers": ("90c-values-for-durations", (
        ("A1", datetime.timedelta(minutes=90)),
        ("B1", datetime.timedelta(hours=2)),
        ("C1", datetime.timedelta(days=1, hours=2)),
    )),
    "11-controls-written-by-pybers": ("91-controls-for-values", (
        ("A1", False), ("B1", Decimal("7")), ("C1", Decimal("100")),
        ("D1", Decimal("500")), ("E1", "Banana"),
    )),
    "11-text-written-and-retyped": ("90e-values-for-text-and-retyping", (
        ("A1", "text over a number"),
        ("B1", "text over a number"),
        ("C1", "text over a control"),
        ("D1", Decimal("98765.4321")),
        ("E1", "into an empty cell"),
    )),
    "11-value-types-noformats-A1-edited": ("90f-number-for-an-edit", (
        ("A1", Decimal("98765.4321")),
    )),
}

# A number written into dollars stays dollars, so it reads back as an amount.
currencyWrites: tuple[tuple[str, Decimal | CurrencyAmount], ...] = (
    ("A1", CurrencyAmount(Decimal("99.5"), "CHF")),
    ("B1", Decimal("12.5")),
    ("C1", CurrencyAmount(Decimal("7"), "EUR")),
    ("D1", CurrencyAmount(Decimal("1000"), "GBP")),
)

# A literal retyping a number and one into an empty cell, beside plain text.
literalCells: tuple[tuple[str, str], ...] = (
    ("A1", "=SUM(B1:C1)"),
    ("C1", "=A1+1"),
)
plainCell: tuple[str, str] = ("B1", "=1+1")


def writeLiterals(document: pybers.Document) -> None:
    """Write the literal texts and the plain text beside them."""
    table = findFirstTable(document)
    for address, text in literalCells:
        table.cell(address).textLiteralSet(text)
    table.cell(plainCell[0]).value = plainCell[1]


# ── 18 and 19: formulas edited as nodes ─────────────────────────────────────


def updateLiteral(document: pybers.Document) -> None:
    """Change `A1`'s `=1+1` to `=1+5` by replacing one literal node."""
    cell = findFirstTable(document).cell("A1")
    assert cell.formula is not None
    nodes = list(cell.formula.nodes)
    nodes[1] = dataclasses.replace(nodes[1], content=Decimal(5))
    cell.formula = Formula(nodes=tuple(nodes))


def updateSharedRange(document: pybers.Document) -> None:
    """Narrow `F2`, one of two cells sharing an archive, to end at column 3."""
    table = findFirstTable(document)
    formula = table.cell("F2").formula
    assert formula is not None
    nodes = list(formula.nodes)
    extent = nodes[0].content
    assert isinstance(extent, pybers.FormulaRange) and extent.columns is not None
    nodes[0] = dataclasses.replace(
        nodes[0],
        content=dataclasses.replace(
            extent, columns=dataclasses.replace(extent.columns, end=3)
        ),
    )
    table.cell("F2").formula = Formula(nodes=tuple(nodes))


def setAndDetach(document: pybers.Document) -> None:
    """Attach `A1`'s formula to the text at `B1`, and detach `C1`'s."""
    table = findFirstTable(document)
    table.cell("B1").formula = table.cell("A1").formula
    table.cell("C1").formula = None


def createFormulaInEmptyCell(document: pybers.Document) -> None:
    """Write `=SUM(1,2,3)` into `A1`, which has no record."""
    findFirstTable(document).cell("A1").formulaText = "=SUM(1,2,3)"


# ── 20: formulas written into 20-formula-shapes ─────────────────────────────

authoredFormulas: tuple[tuple[str, str], ...] = (
    ("B1", "=Table 1::A11*2+1"),
    ("C1", '=IF(SUM(A1:A10)>10,"big","small")'),
    ("D1", '=$A$1&" units"'),
)

# One bracket per open question: redundant, required by precedence, around an
# atom, and required by associativity alone.
bracketedFormulas: tuple[tuple[str, str], ...] = (
    ("B1", "=22+(3/12)"),
    ("C1", "=(1+2)*3"),
    ("D1", "=(5)"),
    ("E1", "=1-(2-3)"),
)

createdRowFormulas: tuple[tuple[str, str], ...] = (
    ("A3", "=1+1"),
    ("C3", "=2*3"),
    ("B7", "=SUM(A1:A2)"),
    ("E10", "=A1*2"),
)

# One call to each function Numbers 15.4 added, `TRUE()` written as the function
# Numbers stores, and the two paired statistics reading `Table 1`'s first ten rows.
addedFunctionFormulas: tuple[tuple[str, str], ...] = (
    ("B1", "=ACOT(1)"), ("B2", "=ACOTH(2)"), ("B3", "=COT(1)"), ("B4", "=COTH(1)"),
    ("B5", "=CSC(1)"), ("B6", "=CSCH(1)"), ("B7", "=SEC(1)"), ("B8", "=SECH(1)"),
    ("B9", "=XOR(TRUE(),FALSE())"),
    ("C1", "=COMBINA(4,3)"), ("C2", "=GAMMA(5)"), ("C3", "=PHI(0)"),
    ("C4", "=FISHER(0.5)"), ("C5", "=FISHERINV(0.5)"), ("C6", "=PERMUTATIONA(3,2)"),
    ("C7", "=DAYS(DATE(2026,10,13),DATE(2026,1,1))"),
    ("C8", "=PEARSON(Table 1::A1:A5,Table 1::A6:A10)"),
    ("C9", "=RSQ(Table 1::A1:A5,Table 1::A6:A10)"),
)

# Every anchoring of a reference and a range, so each axis a retarget moves is seen.
anchoredFormulas: tuple[tuple[str, str], ...] = (
    ("E1", "=$A$3*10"),
    ("F1", "=$A$5*2"),
    ("G1", "=A$5*2"),
    ("H1", "=$A5*2"),
    ("I1", "=SUM($A$3:$A$7)"),
    ("J1", "=SUM(A$3:A$7)"),
    ("K1", "=SUM($A3:$A7)"),
    ("L1", "=$A$6"),
)


def updateEveryNumber(document: pybers.Document) -> None:
    """Add 1000 to every number in rows 1 to 10 of every table on every sheet."""
    for _, _, cell in document.cellsIterate():
        # Rows 11 and 12 are the formula row and its labels, never numbers to edit.
        if isinstance(cell.value, Decimal) and cell.address.row <= 10:
            cell.value = cell.value + Decimal(1000)


def writeFirstText(document: pybers.Document) -> None:
    """Write the first text into a table holding none, at `B1` and an unstored row."""
    table = document.sheet("Sheet 1").table("Table 2")
    table.cell("B1").value = "first text here"
    table.cell("A3").value = "and a row with no storage"


def updatePrecedent(document: pybers.Document) -> None:
    """Give `Table 2` two inputs and a formula, save, then point it at the other."""
    table = document.sheet("Sheet 1").table("Table 2")
    table.cell("A1").value = Decimal(2)
    table.cell("A2").value = Decimal(7)
    table.cell("B1").formulaText = "=A1*3"
    document.save()
    table.cell("B1").formulaText = "=A2*3"


def moveTableReferences(document: pybers.Document) -> int:
    """Write the anchored formulas, move each reference into `Table 1`, and count."""
    target = document.sheet("Sheet 1").table("Table 1")
    for address, text in anchoredFormulas:
        target.cell(address).formulaText = text
    return sum(
        location.shift(rows=1, cols=7)
        for location in document.referencesIterate()
        if location.target is target
    )


def moveTable(document: pybers.Document) -> None:
    """Retarget `Table 1` as the golden does, the count being the test's to check."""
    moveTableReferences(document)


def addFormulaTables(document: pybers.Document) -> None:
    """Add two tables on `Sheet 1` and four formulas reading them and `Table 2`."""
    inputs = document.sheet("Sheet 1").tableAdd("Inputs", rows=2, cols=2)
    inputs.cell("A1").value = Decimal("5")
    calc = document.sheet("Sheet 1").tableAdd("Calc", rows=3, cols=3)
    calc.cell("A1").value = Decimal("2")
    calc.cell("B1").formulaText = "=A1*3"
    calc.cell("C1").formulaText = "=Table 2::A1"
    calc.cell("A2").formulaText = "=Inputs::A1+1"
    calc.cell("A3").formulaText = "=SUM(A1:B1)"


def addCreatedFormulaTables(document: pybers.Document) -> None:
    """Add two tables to a created document and formulas reading within and across."""
    inputs = document.sheet("Sheet 1").tableAdd("Inputs", rows=2, cols=2)
    inputs.cell("A1").value = Decimal("5")
    calc = document.sheet("Sheet 1").tableAdd("Calc", rows=3, cols=3)
    calc.cell("A1").value = Decimal("2")
    calc.cell("B1").formulaText = "=A1*3"
    calc.cell("C1").formulaText = "=Inputs::A1*2"
    calc.cell("A2").formulaText = "=Inputs::A1+1"
    calc.cell("A3").formulaText = "=SUM(A1:B1)"


def addSheets(document: pybers.Document) -> None:
    """Insert a sheet second and append another."""
    document.sheetAdd("Inserted", position=2)
    document.sheetAdd("Appended")


def addTables(document: pybers.Document) -> None:
    """Add three tables, two on `Sheet 1` and one on a new sheet, with values."""
    first = document.sheet("Sheet 1").tableAdd("Table 1", rows=3, cols=4)
    first.cell("A1").value = "text in a created table"
    first.cell("B2").value = Decimal("12.5")
    second = document.sheet("Sheet 1").tableAdd("table 2", rows=2, cols=3)
    second.cell("C2").value = "second created"
    output = document.sheetAdd("Fresh").tableAdd("Output", rows=5, cols=2)
    output.cell("A1").value = Decimal("1")
    output.cell("B5").value = "last cell"


def setHeaders(document: pybers.Document) -> None:
    """Set every header and footer count of one table, and grow another's header."""
    sheet = document.sheet()
    headers = sheet.tableAdd("Headers", rows=8, cols=4)
    headers.headersSet(headerRows=2, headerColumns=1, footerRows=1)
    for row, label in ((1, "header"), (3, "body"), (8, "footer")):
        headers.cell(f"B{row}").value = label
    headers.cell("A5").value = "side"
    grown = sheet.tableAdd("Grown", rows=4, cols=2)
    grown.headersSet(headerRows=1)
    grown.rowAdd(1)
    grown.cell("A1").value = "header"


def fillAcross(rule: FormulaReferenceRelocation) -> Callable[[pybers.Document], None]:
    """Return a mutation filling `A1` across `A1:D1` under a reference rule."""

    def updateDocument(document: pybers.Document) -> None:
        table = findFirstTable(document)
        table.cellsFill("A1", "A1:D1", references=rule, values=repeat)

    return updateDocument


# ── 20: whole-axis ranges and booleans, typed in Numbers in `70` ────────────

typedFormulas: tuple[tuple[str, str], ...] = (
    ("B1", "=SUM(C:D)"),
    ("B2", "=SUM(5:6)"),
    ("B3", "=SUM(Table 1::B:C)"),
    ("B4", "=SUM(Table 1::2:3)"),
    ("B5", "=TRUE"),
    ("B6", "=IF(FALSE,1,2)"),
    ("B7", "=SUM(Table 1::$B:$C)"),
    ("B8", "=SUM(Table 1::$2:$3)"),
)


# ── 22 and 45: merges ───────────────────────────────────────────────────────


def mergePairs(document: pybers.Document) -> None:
    """Merge `A1:B1`, `C1:D1`, `E1:F1`, `G1:H1` and `I1:J1`."""
    table = document.sheet(1).table(1)
    for start in "ACEGI":
        table.mergeAdd(f"{start}1:{chr(ord(start) + 1)}1")


def removeMerges(document: pybers.Document) -> None:
    """Remove every merge the first table holds."""
    table = document.sheet(1).table(1)
    for merge in list(table.mergeRanges):
        table.mergeRemove(merge.anchor)


def setLocale(identifier: str) -> Callable[[pybers.Document], None]:
    """Return a mutation changing the document's language and region."""

    def updateDocument(document: pybers.Document) -> None:
        document.localeSet(identifier)

    return updateDocument


def mergeRange(extent: str) -> Callable[[pybers.Document], None]:
    """Return a mutation merging one range of the first table."""

    def updateDocument(document: pybers.Document) -> None:
        findFirstTable(document).mergeAdd(extent)

    return updateDocument


# ── 56 and 61: lines added and removed ──────────────────────────────────────


def updateStructure(
    edit: Callable[[pybers.Table], object],
) -> Callable[[pybers.Document], None]:
    """Return a mutation applying one structural edit to `Sheet 1 / Table 1`."""

    def updateDocument(document: pybers.Document) -> None:
        edit(document.sheet(1).table("Table 1"))

    return updateDocument


def addLinesBesideNoBorder(document: pybers.Document) -> None:
    """Add a row and a column beside lines with no border."""
    table = document.sheet(1).table("Table 1")
    table.rowAdd(2)
    table.columnAdd(2)


# ── 60 to 68: moves, copies and fills ───────────────────────────────────────


def moveBlock(rule: FormulaReferenceRelocation) -> Callable[[pybers.Document], None]:
    """Return a mutation moving `B2:D5` to `F8` under a reference rule."""

    def updateDocument(document: pybers.Document) -> None:
        findFirstTable(document).cellsMove("B2:D5", "F8", references=rule)

    return updateDocument


def copyBlock(rule: FormulaReferenceRelocation) -> Callable[[pybers.Document], None]:
    """Return a mutation copying `B2:D5` to `F8` under a reference rule."""

    def updateDocument(document: pybers.Document) -> None:
        findFirstTable(document).cellsCopy("B2:D5", "F8", references=rule)

    return updateDocument


def fillBlock(source: str, through: str) -> Callable[[pybers.Document], None]:
    """Return a mutation filling a block of the first table, repeating its values."""

    def updateDocument(document: pybers.Document) -> None:
        findFirstTable(document).cellsFill(
            source, through, references=relative, values=repeat
        )

    return updateDocument


def findSeedCount(index: int) -> int:
    """Return how many seeds case `index` of the `66` bases holds."""
    return 3 if index == 2 else 1 if index >= 15 else 2


def fillCase(table: pybers.Table, direction: str, index: int) -> None:
    """Fill one case of a `66` base the way its drag was made."""
    count = findSeedCount(index)
    if direction in ("down", "up"):
        letter = chr(65 + index)
        source = f"{letter}10:{letter}{9 + count}"
        through = (
            f"{letter}{10 + count}:{letter}21" if direction == "down"
            else f"{letter}2:{letter}9"
        )
    else:
        row = index + 1
        source = f"J{row}:{chr(73 + count)}{row}"
        through = (
            f"{chr(74 + count)}{row}:U{row}" if direction == "right"
            else f"B{row}:I{row}"
        )
    table.cellsFill(source, through, references=relative, values=series)


def fillSeriesCases(direction: str) -> Callable[[pybers.Document], None]:
    """Return a mutation filling all twenty cases of a `66` base in one direction."""

    def updateDocument(document: pybers.Document) -> None:
        table = findFirstTable(document)
        for index in range(20):
            fillCase(table, direction, index)

    return updateDocument


seedCountsByColumn: dict[str, int] = {
    "A": 2, "B": 1, "C": 2, "D": 3, "E": 3, "F": 3, "G": 3, "H": 3,
}


def fillRichSeries(document: pybers.Document) -> None:
    """Continue each column of `67` from its seeds down to row 13."""
    table = findFirstTable(document)
    for letter, count in seedCountsByColumn.items():
        table.cellsFill(
            f"{letter}2:{letter}{1 + count}", f"{letter}{2 + count}:{letter}13",
            references=relative, values=series,
        )


def fillKindSeries(document: pybers.Document) -> None:
    """Continue each of the 21 columns of `68` from its seeds down to row 13."""
    table = findFirstTable(document)
    for index in range(21):
        letter = chr(65 + index)
        count = 1 if letter in "QRST" else 2
        table.cellsFill(
            f"{letter}2:{letter}{1 + count}", f"{letter}{2 + count}:{letter}13",
            references=relative, values=series,
        )


# The regions findings-12-language-and-region.md measures, besides the base's en_US.
measuredLocales: tuple[str, ...] = (
    "de_DE", "en_GB", "ja_JP", "en_ZA", "pt_BR", "en_AU", "en_IN",
)

def writeNothing(document: pybers.Document) -> None:
    """Write nothing, for a golden that is its starting document."""


# ── 145: formats and controls set by pybers ─────────────────────────────────

# Each row of a created table: a label, then a value in its family chosen by a person.
chosenFormats: tuple[tuple[str, object, pybers.CellFormat], ...] = (
    ("0.25 in a chosen number format", Decimal("0.25"), pybers.CellFormatNumber()),
    ("words in a chosen text format", "words", pybers.CellFormatText()),
    ("10 November 2026 in a chosen date format", datetime.datetime(2026, 11, 10),
     pybers.CellFormatDateTime()),
    ("90 minutes in a chosen duration format", datetime.timedelta(minutes=90),
     pybers.CellFormatDuration()),
)


def chooseFormats(document: pybers.Document) -> None:
    """Give a created table one value of each kind in its family, chosen by a person."""
    table = document.sheet().tableAdd("Formats", rows=len(chosenFormats), cols=2)
    for row, (label, value, chosen) in enumerate(chosenFormats, start=1):
        table.cell(f"A{row}").value = label
        document.cellSet(f"::Formats::B{row}", value, format=chosen)


def writeAutomaticFormats(document: pybers.Document) -> None:
    """Return every percent of `13-number-percent` to Numbers' Automatic format."""
    document.cellSet("::Table 1::B1:G1", format=pybers.CellFormatAutomatic())


# Each row of a created table: a label, a formula with no result yet, and its format.
formulaFormats: tuple[tuple[str, str, pybers.CellFormat], ...] = (
    ("the input, 5", "", pybers.CellFormatAutomatic()),
    ("a tenth of the input in a chosen number format", "=B1/10",
     pybers.CellFormatNumber()),
    ("10 November 2026 in a chosen date format", "=DATE(2026,11,10)",
     pybers.CellFormatDateTime()),
    ("90 minutes in a chosen duration format", "=DURATION(0,0,1,30)",
     pybers.CellFormatDuration()),
)


def chooseFormulaFormats(document: pybers.Document) -> None:
    """Give formulas pybers created, with no result yet, their formats."""
    table = document.sheet().tableAdd("Formulas", rows=len(formulaFormats), cols=2)
    table.cell("B1").value = Decimal(5)
    for row, (label, formula, chosen) in enumerate(formulaFormats, start=1):
        table.cell(f"A{row}").value = label
        if formula:
            table.cell(f"B{row}").formulaText = formula
            document.cellSet(f"::Formulas::B{row}", format=chosen)


# Each row of a created table: a label, and a blank cell given a chosen format.
emptyFormats: tuple[tuple[str, pybers.CellFormat], ...] = (
    ("blank, in a chosen number format", pybers.CellFormatNumber()),
    ("blank, in a chosen date format", pybers.CellFormatDateTime()),
    ("blank, in a chosen duration format", pybers.CellFormatDuration()),
    ("blank, in a chosen text format", pybers.CellFormatText()),
)


def chooseEmptyFormats(document: pybers.Document) -> None:
    """Give blank cells of a created table their formats, each labeled beside it."""
    table = document.sheet().tableAdd("Blanks", rows=len(emptyFormats), cols=2)
    for row, (label, chosen) in enumerate(emptyFormats, start=1):
        table.cell(f"A{row}").value = label
        document.cellSet(f"::Blanks::B{row}", format=chosen)


def chooseFormulaFormat(document: pybers.Document) -> None:
    """Give the sum Numbers calculated in `20-formula-shapes` a chosen number format."""
    document.cellSet("Sheet 1::Table 1::A11", format=pybers.CellFormatNumber())


def removeControls(document: pybers.Document) -> None:
    """Remove each of the five controls `11-value-types-noformats` holds."""
    document.cellSet("::Table 1::E1:I1", control=None)


# Each case of a cell's box: what its own style states, and the value it shows.
wrappingText: str = (
    "words enough to run past the edge of this column, so wrapping shows on a "
    "second line"
)
cellBoxes: tuple[tuple[pybers.CellStyle, str | Decimal], ...] = (
    (pybers.CellStyle(background=pybers.Color.parse("#ffd60aff")), Decimal(1)),
    (pybers.CellStyle(padding=Decimal(12)), Decimal(2)),
    (pybers.CellStyle(padding=Decimal(0)), Decimal(3)),
    (pybers.CellStyle(verticalAlign=pybers.CellStyleVerticalAlign.MIDDLE), "middle"),
    (pybers.CellStyle(verticalAlign=pybers.CellStyleVerticalAlign.BOTTOM), "bottom"),
    (pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP), wrappingText),
    (pybers.CellStyle(
        background=pybers.Color.parse("#ffd60aff"), padding=Decimal(8),
        verticalAlign=pybers.CellStyleVerticalAlign.MIDDLE,
        textWrap=pybers.CellStyleTextWrap.WRAP,
    ), wrappingText),
)


def setCellBoxes(document: pybers.Document) -> None:
    """Style one cell per case across row 1, its style as text beneath it.

    The wrapping cells make row 1 tall, so the aligned cells beside them show where
    their text sits.
    """
    columns = len(cellBoxes) + 1
    table = document.sheet().tableAdd("Boxes", rows=2, cols=columns)
    for column, (cellStyle, value) in enumerate(cellBoxes, start=1):
        document.cellSet(
            f"::Boxes::{pybers.CellAddress(1, column)}", value, cellStyle=cellStyle
        )
        table.cell(pybers.CellAddress(2, column)).value = (
            f"set by pybers to {pybers.formatCellStyle(cellStyle)}"
        )
    table.cell(pybers.CellAddress(2, columns)).value = "empty"



# The box every cell of the update golden starts from, all four properties stated.
updatedBase: pybers.CellStyle = pybers.CellStyle(
    background=pybers.Color.parse("#ffd60aff"), padding=Decimal(8),
    verticalAlign=pybers.CellStyleVerticalAlign.MIDDLE,
    textWrap=pybers.CellStyleTextWrap.WRAP,
)

def buildBoxCase(change: pybers.CellStyle | pybers.CellStyleProperty) -> GoldenCase:
    """Return a case boxing a cell as the base, then updating or clearing part of it."""
    if isinstance(change, pybers.CellStyle):
        left = updateStyles(change, updatedBase)
        how = f"updated with {pybers.formatCellStyle(change)}"
    else:
        left = dataclasses.replace(updatedBase, **{change.fieldName: None})
        how = f"{change.value} removed"

    def applyCellStyle(document: pybers.Document, reference: str) -> None:
        document.cellSet(reference, wrappingText, cellStyle=updatedBase)
        if isinstance(change, pybers.CellStyle):
            document.cellStyleUpdate(reference, change)
        else:
            document.cellStylePropertyRemove(reference, change)

    return GoldenCase(f"{how}, leaving {pybers.formatCellStyle(left)}", applyCellStyle)


def setUpdatedBase(document: pybers.Document, reference: str) -> None:
    """Box a cell as the base and change nothing more."""
    document.cellSet(reference, wrappingText, cellStyle=updatedBase)


# Each change to the base, one per column, then the base untouched.
boxUpdateCases: tuple[GoldenCase, ...] = (
    buildBoxCase(pybers.CellStyle(background=pybers.Color.parse("#0a84ffff"))),
    buildBoxCase(pybers.CellStyle(padding=Decimal(16))),
    buildBoxCase(pybers.CellStyle(verticalAlign=pybers.CellStyleVerticalAlign.BOTTOM)),
    *(buildBoxCase(each) for each in pybers.CellStyleProperty),
    GoldenCase(
        f"set by pybers to {pybers.formatCellStyle(updatedBase)}", setUpdatedBase
    ),
)


def updateCellBoxes(document: pybers.Document) -> None:
    """Box every case's cell alike, then change or clear one property per case."""
    buildCaseTable(document, "Updated", boxUpdateCases)


def buildSectionCase(label: str, declarations: str) -> GoldenTableCase:
    """Return a case setting a table's section boxes by their declarations."""

    def applyTableStyle(document: pybers.Document, table: pybers.Table) -> None:
        if declarations:
            table.tableStyleSet(
                pybers.parseTableStyle(declarations, table.tableStyle)
            )

    return GoldenTableCase(label, applyTableStyle)


def setOwnPadding(document: pybers.Document, table: pybers.Table) -> None:
    """Pad one header cell 12pt of its own, then fill the header rows yellow."""
    document.cellStyleUpdate(
        f"::{table.name}::B1", pybers.CellStyle(padding=Decimal(12))
    )
    table.tableStyleSet(pybers.parseTableStyle(
        "header-rows-background: #ffd60aff", table.tableStyle
    ))


# Each section's box changed alone, then a header cell keeping its own style.
sectionBoxCases: tuple[GoldenTableCase, ...] = (
    buildSectionCase("The reset unchanged", ""),
    buildSectionCase(
        "Header rows yellow and middle",
        "header-rows-background: #ffd60aff; header-rows-vertical-align: middle",
    ),
    buildSectionCase(
        "Header columns blue and bottom",
        "header-columns-background: #0a84ffff; header-columns-vertical-align: bottom",
    ),
    buildSectionCase(
        "Body padded 12pt and wrapping",
        "body-padding: 12pt; body-text-wrap: wrap",
    ),
    buildSectionCase("Footer rows green", "footer-rows-background: #34c759ff"),
    GoldenTableCase("Header rows yellow over B1 padded 12pt", setOwnPadding),
)


def setSectionBoxes(document: pybers.Document) -> None:
    """Change each section's box of its own table, its change as the table's title."""
    buildTableCases(document, sectionBoxCases)


# Each color case of a fill, the text describing it, in a column of its own.
fillColors: tuple[tuple[pybers.Color, str], ...] = (
    (pybers.Color.parse("#ff8000ff"), "sRGB 255 128 0, #ff8000ff"),
    (pybers.Color.parse("color(display-p3 1 0.5019608 0 / 1)"),
     "Display P3 255 128 0, color(display-p3 1 0.5019608 0 / 1)"),
    (pybers.Color.parse("color(srgb 1 0.5 0 / 0.5)"),
     "translucent sRGB 1 0.5 0 at opacity 50%, color(srgb 1 0.5 0 / 0.5)"),
    (pybers.Color.gray(Decimal("0.5"), 1),
     "Color.gray 0.5, color(srgb 0.5 0.5 0.5 / 1)"),
    (pybers.Color.black, "Color.black, #000000ff"),
    (pybers.Color.white, "Color.white, #ffffffff"),
)


def setCellFills(document: pybers.Document) -> None:
    """Fill one cell per color case across row 1, its color as text beneath it."""
    columns = len(fillColors) + 1
    table = document.sheet().tableAdd("Fills", rows=2, cols=columns)
    for column, (color, label) in enumerate(fillColors, start=1):
        above = pybers.CellAddress(1, column)
        document.cellSet(
            f"::Fills::{above}", Decimal(column),
            cellStyle=pybers.CellStyle(background=color),
        )
        table.cell(pybers.CellAddress(2, column)).value = f"filled with {label}"
    table.cell(pybers.CellAddress(2, columns)).value = "empty"


# ── PYB-266: a table's lines ────────────────────────────────────────────────

red: pybers.Color = pybers.Color(pybers.ColorSpace.SRGB, (1, 0, 0), 1)
borderStyleCases: tuple[tuple[str, dict[str, object]], ...] = (
    ("outer, solid, width and color left as offered", {}),
    ("outer, dashed, 1pt", {"style": pybers.CellBorderStyle.DASHED, "width": 1}),
    ("outer, dashed, 5pt", {"style": pybers.CellBorderStyle.DASHED, "width": 5}),
    ("outer, dotted, 1pt", {"style": pybers.CellBorderStyle.DOTTED, "width": 1}),
    ("outer, dotted, 5pt", {"style": pybers.CellBorderStyle.DOTTED, "width": 5}),
    ("outer, solid, 1pt, red at 50% opacity", {
        "style": pybers.CellBorderStyle.SOLID, "width": 1,
        "color": pybers.Color(pybers.ColorSpace.SRGB, (1, 0, 0), Decimal("0.5")),
    }),
    ("outer, hidden, the gridlines hidden around it", {
        "style": pybers.CellBorderStyle.HIDDEN,
    }),
)
positionRows: tuple[tuple[str, tuple[pybers.CellBorderPosition, ...]], ...] = (
    ("Positions Top", (pybers.CellBorderPosition.OUTER,
                       pybers.CellBorderPosition.BETWEEN,
                       pybers.CellBorderPosition.ALL)),
    ("Positions Middle", (pybers.CellBorderPosition.OUTER_LEFT,
                          pybers.CellBorderPosition.BETWEEN_COLUMNS,
                          pybers.CellBorderPosition.OUTER_RIGHT)),
    ("Positions Bottom", (pybers.CellBorderPosition.OUTER_TOP,
                          pybers.CellBorderPosition.BETWEEN_ROWS,
                          pybers.CellBorderPosition.OUTER_BOTTOM)),
)


def applyCellBorders(document: pybers.Document) -> None:
    """Draw each line style, each position, a later border over an earlier, a merge."""
    sheet = document.sheet()
    styles = sheet.tableAdd("Styles", rows=2, cols=2 * len(borderStyleCases) + 1)
    styles.tableStyleSet(
        bodyHorizontalGridlines=pybers.TableLine(
            True, styles.tableStyle.bodyHorizontalGridlines.stroke
        ),
        bodyVerticalGridlines=pybers.TableLine(
            True, styles.tableStyle.bodyVerticalGridlines.stroke
        ),
    )
    for at, (label, arguments) in enumerate(borderStyleCases):
        column = 2 * at + 1
        above = pybers.CellAddress(1, column)
        styles.cell(above).value = Decimal(1)
        document.cellBordersSet(
            f"::Styles::{above}", pybers.CellBorderPosition.OUTER,
            **arguments,  # type: ignore[arg-type]
        )
        styles.cell(pybers.CellAddress(2, column)).value = f"drawn {label}"
    for name, positions in positionRows:
        table = sheet.tableAdd(name, rows=3, cols=3 * len(positions))
        for at, position in enumerate(positions):
            left = 3 * at + 1
            block = pybers.CellRange.fromReferences(
                pybers.CellAddress(1, left), pybers.CellAddress(2, left + 1)
            )
            for address in block:
                table.cell(address).value = Decimal(1)
            document.cellBordersSet(f"::{name}::{block}", position)
            table.cell(pybers.CellAddress(3, left)).value = (
                f"{block} drawn {position}, solid"
            )
    order = sheet.tableAdd("Order", rows=3, cols=3)
    document.cellBordersSet("::Order::A1", pybers.CellBorderPosition.OUTER,
                            width=3, color=red)
    document.cellBordersSet("::Order::B1", pybers.CellBorderPosition.OUTER,
                            width=5, color=pybers.Color.black)
    order.cell("A2").value = "A1 red 3pt, then B1 black 5pt: their edge black"
    merged = sheet.tableAdd("Merged", rows=3, cols=4)
    merged.mergeAdd("B1:C2")
    document.cellBordersSet("::Merged::B1", pybers.CellBorderPosition.ALL,
                            style=pybers.CellBorderStyle.DASHED, width=2)
    merged.cell("A3").value = "B1:C2 merged, all borders dashed 2pt: its outline only"


tableLineCases: tuple[tuple[str, str], ...] = (
    ("Reset", ""),
    ("Body horizontal", "body-horizontal-gridlines: 1pt solid #ff0000ff"),
    ("Body vertical", "body-vertical-gridlines: 1pt solid #ff0000ff"),
    ("Header rows vertical", "header-rows-vertical-gridlines: 1pt solid #ff0000ff"),
    ("Header columns horizontal",
     "header-columns-horizontal-gridlines: 1pt solid #ff0000ff"),
    ("Footer rows vertical", "footer-rows-vertical-gridlines: 1pt solid #ff0000ff"),
    ("Header rows separator", "header-rows-separator: 2pt solid #ff0000ff"),
    ("Header columns separator", "header-columns-separator: 2pt solid #ff0000ff"),
    ("Footer rows separator", "footer-rows-separator: 2pt solid #ff0000ff"),
    ("Outline dashed", "table-outline: 2pt dashed #ff0000ff"),
    ("Outline dotted", "table-outline: 2pt dotted #ff0000ff"),
    ("Outline title", "table-title: true; table-outline: 1pt solid #ff0000ff; "
                      "table-outline-title: true"),
)


def setTableLines(document: pybers.Document) -> None:
    """Give each table one line in red, its declaration as text in B2."""
    for name, declarations in tableLineCases:
        table = document.sheet().tableAdd(name, rows=4, cols=3)
        table.headersSet(headerRows=1, headerColumns=1, footerRows=1)
        if declarations:
            table.tableStyleSet(pybers.parseTableStyle(declarations, table.tableStyle))
        table.cell("B1").value = Decimal(1)
        table.cell("B2").value = declarations or "the reset, unchanged"


deepBandLineCases: tuple[tuple[str, str], ...] = (
    ("Header rows horizontal",
     "header-rows-horizontal-gridlines: 1pt solid #ff0000ff"),
    ("Header columns vertical",
     "header-columns-vertical-gridlines: 1pt solid #ff0000ff"),
    ("Footer rows horizontal",
     "footer-rows-horizontal-gridlines: 1pt solid #ff0000ff"),
)


def setDeepBandLines(document: pybers.Document) -> None:
    """Give each table of two header rows, columns and footer rows one red line."""
    for name, declarations in (*tableLineCases[:9], *deepBandLineCases):
        table = document.sheet().tableAdd(name, rows=7, cols=5)
        table.headersSet(headerRows=2, headerColumns=2, footerRows=2)
        if declarations:
            table.tableStyleSet(pybers.parseTableStyle(declarations, table.tableStyle))
        table.cell("C1").value = Decimal(1)
        table.cell("C2").value = declarations or "the reset, unchanged"


# ── PYB-267: a table's banded rows ──────────────────────────────────────────

bandCases: tuple[tuple[str, str], ...] = (
    ("Reset", ""),
    ("Gray", "banded-rows: color(srgb 0.9601849 0.9601849 0.9601849 / 1)"),
    ("Yellow", "banded-rows: #ffd60aff"),
    ("Translucent", "banded-rows: color(srgb 1 0.23137255 0.1882353 / 0.5)"),
    ("Off keeping yellow", "banded-rows: hidden #ffd60aff"),
)


def setBandedRows(document: pybers.Document) -> None:
    """Band each table as the declaration in B2 states, and one with headers and fills.

    `Headers` has one header row, one header column and a footer row on a banded
    position, none of them filled, and C3 on a banded row filled red.
    """
    for name, declarations in bandCases:
        table = document.sheet().tableAdd(name, rows=7, cols=3)
        table.headersSet(headerRows=1)
        if declarations:
            table.tableStyleSet(pybers.parseTableStyle(declarations, table.tableStyle))
        table.cell("B1").value = Decimal(1)
        table.cell("B2").value = declarations or "the reset, unchanged"
    table = document.sheet().tableAdd("Headers", rows=7, cols=4)
    table.headersSet(headerRows=1, headerColumns=1, footerRows=1)
    table.tableStyleSet(pybers.parseTableStyle(
        "banded-rows: #ffd60aff", table.tableStyle
    ))
    document.cellSet("::Headers::C3", cellStyle=pybers.CellStyle(background=red))
    table.cell("B2").value = "banded-rows: #ffd60aff"
    table.cell("C2").value = "C3 background: #ff0000ff"
    table.cell("A3").value = "header column, banded row"
    table.cell("A7").value = "footer, banded position"


def updateBorderedLines(document: pybers.Document) -> None:
    """Add and remove a row inside a red line, and move an empty bordered cell."""
    sheet = document.sheet()
    edits: tuple[tuple[str, Callable[[pybers.Table], object], str], ...] = (
        ("Row added", lambda table: table.rowAdd(4),
         "B2:B5 outer-left red, then a row added at 4: the line unbroken over B2:B6"),
        ("Row removed", lambda table: table.rowRemove(4),
         "B2:B5 outer-left red, then row 4 removed: the line unbroken over B2:B4"),
    )
    for name, edit, label in edits:
        table = sheet.tableAdd(name, rows=7, cols=3)
        document.cellBordersSet(
            f"::{name}::B2:B5", pybers.CellBorderPosition.OUTER_LEFT, width=2,
            color=red,
        )
        edit(table)
        table.cell("C1").value = Decimal(1)
        table.cell("C2").value = label
    moved = sheet.tableAdd("Moved", rows=6, cols=6)
    document.cellBordersSet("::Moved::B2", pybers.CellBorderPosition.OUTER,
                            width=2, color=red)
    moved.cellsMove("B2", "D4", references=named)
    moved.cell("A1").value = Decimal(1)
    moved.cell("A2").value = "B2, empty and bordered red, moved to D4: the border at D4"


def moveCreatedTable(document: pybers.Document) -> None:
    """Place one table right of and below another, stating where in its first cell."""
    sheet = document.sheet()
    sheet.tableAdd("Kept", rows=3, cols=2).cell("A1").value = "left 0pt, top 0pt"
    moved = sheet.tableAdd("Moved", rows=3, cols=2)
    moved.cell("A1").value = "left 360pt, top 180pt"
    document.drawableStyleUpdate(
        "Sheet 1::Moved", pybers.parseDrawableStyle("left: 360pt; top: 180pt")
    )


def addTextBoxes(document: pybers.Document) -> None:
    """Add text boxes of each width and look, each stating its own, and one unplaced."""
    sheet = document.sheet()
    for text, style, paragraphStyle in (
        ("Automatic width, left 20pt, top 20pt", "left: 20pt; top: 20pt", None),
        (
            "Width 160pt, left 20pt, top 80pt. Lorem ipsum dolor sit amet, consectetur "
            "adipiscing elit.", "left: 20pt; top: 80pt; width: 160pt", None,
        ),
        (
            "pybers-heading, two paragraphs\nLorem ipsum 1234567890",
            "left: 320pt; top: 20pt", "pybers-heading",
        ),
        (
            "Yellow, padding 12pt, width 200pt",
            "left: 320pt; top: 80pt; width: 200pt; background: #ffd60aff; "
            "padding: 12pt", None,
        ),
        ("Rotated 30deg counterclockwise", "left: 320pt; top: 200pt; rotate: 30deg",
         None),
    ):
        sheet.textBoxAdd(text, pybers.parseDrawableStyle(style), paragraphStyle)
    table = sheet.tableAdd("Below", rows=2, cols=2, drawableStyle=buildPlace(20, 260))
    table.cell("A1").value = "top 260pt"
    sheet.textBoxAdd("No place given, so below the table")


def updateTextBoxWidths(document: pybers.Document) -> None:
    """Switch text boxes between automatic and fixed widths, each stating its edit."""
    sheet = document.sheet()
    for top, width, edit in (
        (20, "auto", "width: 160pt"), (100, "160pt", "width: auto"),
        (180, "160pt", "text-wrap: nowrap"), (260, "160pt", "width: 240pt"),
    ):
        box = sheet.textBoxAdd(
            f"Added with width {width}, then {edit}. Lorem ipsum dolor sit amet",
            pybers.parseDrawableStyle(f"left: 20pt; top: {top}pt; width: {width}"),
        )
        document.drawableStyleUpdate(
            f"Sheet 1::#{box.identifier}", pybers.parseDrawableStyle(edit)
        )


def setTextBoxBorders(document: pybers.Document) -> None:
    """Set, change and hide the borders of text boxes, each stating its edit."""
    sheet = document.sheet()
    for top, first, then in (
        (20, "1pt solid #000000ff", None), (80, "2pt dashed #ff0000ff", None),
        (140, "4pt dotted #0000ffff", None),
        (200, "1pt solid #000000ff", "5pt solid #34c759ff"),
        (260, "5pt solid #ff0000ff", "hidden"),
    ):
        box = sheet.textBoxAdd(
            f"border: {first}" + ("" if then is None else f", then {then}"),
            pybers.parseDrawableStyle(f"left: 20pt; top: {top}pt; border: {first}"),
        )
        if then is not None:
            document.drawableStyleUpdate(
                f"Sheet 1::#{box.identifier}",
                pybers.parseDrawableStyle(f"border: {then}"),
            )


def buildBorderEdit(
    drawableType: str, borders: tuple[str, ...]
) -> Callable[[pybers.Document], None]:
    """Build the edit giving the drawables of one type a border each, back to front."""
    def setBorders(document: pybers.Document) -> None:
        for position, border in enumerate(borders, start=1):
            document.drawableStyleUpdate(
                f"Sheet 1::@{drawableType}:nth-of-type({position})",
                pybers.parseDrawableStyle(f"border: {border}"),
            )

    return setBorders


def removeTextBoxes(document: pybers.Document) -> None:
    """Add four text boxes and a table, then remove two of the text boxes."""
    sheet = document.sheet()
    for top, text in (
        (20, "Kept, the first of four"), (60, "Removed, so never shown"),
        (100, "Kept, with an empty place above"), (140, "Removed, so never shown"),
    ):
        sheet.textBoxAdd(text, buildPlace(20, top))
    table = sheet.tableAdd("Kept", rows=2, cols=2, drawableStyle=buildPlace(20, 200))
    table.cell("A1").value = "top 200pt"
    document.drawableRemove('Sheet 1::@text-box:has(:text("Removed"))')


def buildRemoval(selector: str) -> Callable[[pybers.Document], None]:
    """Build the edit removing every drawable a selector matches."""
    def removeMatches(document: pybers.Document) -> None:
        document.drawableRemove(selector)

    return removeMatches


def setTableSizes(document: pybers.Document) -> None:
    """Add a table at a width, then heighten one and shrink another below the floor."""
    sheet = document.sheet("Sheet 1")
    widened = sheet.tableAdd(
        "Widened", rows=3, cols=3, drawableStyle=pybers.DrawableStyle(
            left=Decimal(0), top=Decimal(200), width=Decimal(600),
        ),
    )
    widened.cell("A1").value = "each column 200pt"
    heightened = sheet.tableAdd(
        "Heightened", rows=4, cols=3, drawableStyle=buildPlace(0, 320)
    )
    heightened.cell("A1").value = "each row 50pt"
    shrunk = sheet.tableAdd("Shrunk", rows=4, cols=3, drawableStyle=buildPlace(0, 560))
    shrunk.cell("A1").value = "each row 8.35pt"
    document.drawableStyleUpdate(
        "Sheet 1::Heightened", pybers.DrawableStyle(height=Decimal(200))
    )
    document.drawableStyleUpdate(
        "Sheet 1::Shrunk", pybers.DrawableStyle(height=Decimal(10))
    )


def setPositions(document: pybers.Document) -> None:
    """Place a table and three text boxes by where the sheet shows them."""
    sheet = document.sheet()
    table = sheet.tableAdd("Placed", rows=3, cols=3, drawableStyle=buildPlace(0, 0))
    table.cell("A1").value = "right edge 600pt"
    document.drawableStyleUpdate("Sheet 1::Placed", pybers.DrawableStyle(rightEdge=600))
    # Stated, so the row's edge is the same with or without the text's font.
    document.trackStyleUpdate("Sheet 1::Placed::1:3", pybers.TrackStyle(height=24))
    row = table.rangePositionComputed("2")
    for text, style in (
        ("left edge 20pt, top at the bottom of row 2",
         pybers.DrawableStyle(width=160, leftEdge=20, topEdge=row.bottomEdge)),
        ("right edge 600pt, as the table's",
         pybers.DrawableStyle(width=160, rightEdge=600, topEdge=120)),
        ("center 300pt", pybers.DrawableStyle(width=160, centerX=300, topEdge=200)),
    ):
        sheet.textBoxAdd(text, style)


def setShapePositions(document: pybers.Document) -> None:
    """Place D, rotated 30 degrees, and A by their edges, and double D."""
    document.drawableStyleUpdate(
        "Sheet 1::@shape:nth-of-type(4)",
        pybers.DrawableStyle(width=240, height=160, rightEdge=1000, bottomEdge=500),
    )
    document.drawableStyleUpdate(
        "Sheet 1::@shape:nth-of-type(1)",
        pybers.DrawableStyle(rotate=45, centerX=300, centerY=300),
    )


def buildUpdate(selector: str, style: str) -> Callable[[pybers.Document], None]:
    """Build the edit giving every drawable a selector matches one style."""
    def updateMatches(document: pybers.Document) -> None:
        document.drawableStyleUpdate(selector, pybers.parseDrawableStyle(style))

    return updateMatches


def updateShapeSizes(document: pybers.Document) -> None:
    """Set each of the twelve library shapes to 150 by 60 points."""
    document.drawableStyleUpdate(
        "Sheet 1::@shape", pybers.DrawableStyle(width=150, height=60)
    )


def moveGroupWithoutMember(document: pybers.Document) -> None:
    """Remove D from its group, then place the group's right edge at 1000 points."""
    document.drawableRemove("Sheet 1::#907821")
    width = document.sheet().drawable("#907823").drawableStyle.width
    assert isinstance(width, Decimal)
    document.drawableStyleUpdate(
        "Sheet 1::@group", pybers.DrawableStyle(left=1000 - width, top=360)
    )


def setShapeWraps(document: pybers.Document) -> None:
    """Fill all six shapes yellow, stating the wrap each already has."""
    document.drawableStyleUpdate(
        "Sheet 1::@shape",
        pybers.parseDrawableStyle("text-wrap: wrap; background: #ffd60aff"),
    )


def setTextBoxTexts(document: pybers.Document) -> None:
    """Replace and style the text of three text boxes, each stating its own edit."""
    sheet = document.sheet()
    replaced, styled, whole = (
        f"Sheet 1::#{sheet.textBoxAdd(
            'Lorem ipsum', buildPlace(20, top)
        ).identifier}" for top in (20, 80, 160)
    )
    document.drawableSet(replaced, "Replaced by drawableSet")
    document.drawableSet(
        styled, "\U0001f600 small caps, red and 18pt\nThis paragraph is a heading"
    )
    document.drawableCharacterStyleSet(
        f'{styled}:text("small caps")', "pybers-small-caps"
    )
    for text, style in (("red", "text-color: #ff0000ff"), ("18pt", "font-size: 18pt")):
        document.drawableCharacterStyleUpdate(
            f'{styled}:text("{text}")', pybers.parseCharacterStyle(style)
        )
    document.drawableSet(f'{styled}:text("This")', paragraphStyle="pybers-heading")
    document.drawableSet(whole, "The whole box is 16pt and blue")
    document.drawableParagraphStyleUpdate(
        whole, pybers.parseParagraphStyle("font-size: 16pt; text-color: #0a84ffff")
    )


def setShapeTexts(document: pybers.Document) -> None:
    """Replace one shape's text and style part of another's in `121-drawables-base`."""
    document.drawableSet("Sheet 1::@shape:nth-of-type(4)", "Replaced by drawableSet")
    document.drawableCharacterStyleUpdate(
        'Sheet 1::@shape:nth-of-type(5):slice(0:1)',
        pybers.parseCharacterStyle("font-size: 24pt; text-color: #ff0000ff"),
    )


def moveTableToFront(document: pybers.Document) -> None:
    """Overlap three filled tables and bring the backmost to the front."""
    sheet = document.sheet()
    for name, color, left, top in (
        ("Red", "#ff3b30ff", 0, 0), ("Green", "#34c759ff", 60, 30),
        ("Blue", "#0a84ffff", 120, 60),
    ):
        sheet.tableAdd(name, rows=4, cols=2, drawableStyle=buildPlace(left, top))
        document.cellSet(
            f"Sheet 1::{name}::A1:B4", name,
            cellStyle=pybers.parseCellStyle(f"background: {color}"),
        )
    document.drawableStyleUpdate("Sheet 1::Red", pybers.DrawableStyle(zIndex=3))


def updateDrawableStyles(document: pybers.Document) -> None:
    """Make one edit to each of `121-drawables-base`'s six shapes, back to front."""
    for position, style in enumerate((
        "opacity: 50%",
        "background: #3a7bd5ff",
        "padding: 20pt; vertical-align: top",
        "rotate: 30deg",
        "scale: 1 -1",
        "left: 440pt; top: 320pt; lock: true",
    ), start=1):
        document.drawableStyleUpdate(
            f"Sheet 1::@shape:nth-of-type({position})", pybers.parseDrawableStyle(style)
        )


def updateImageOpacity(document: pybers.Document) -> None:
    """Fade the first of two images, whose style archive the other also follows."""
    document.drawableStyleUpdate(
        "Sheet 1::@image:nth-of-type(1)", pybers.parseDrawableStyle("opacity: 40%")
    )


def setImageCrops(document: pybers.Document) -> None:
    """Crop the uncropped corner image, uncrop another, and widen one cropped inside."""
    for selector, declarations in (
        ("Sheet 1::#933602", "object-view-box: xywh(100pt 50pt 400pt 200pt)"),
        ("Sheet 1::#939464", "object-view-box: none"),
        ("Sheet 1::#938794", "width: 400pt"),
    ):
        document.drawableStyleUpdate(selector, pybers.parseDrawableStyle(declarations))


def addGroupedTextBoxes(document: pybers.Document) -> None:
    """Add three text boxes, and group the first two, one auto-sized and one fixed."""
    sheet = document.sheet("Sheet 1")
    for text, style in (
        ("grouped, auto-sized", "left: 100pt; top: 60pt"),
        ("grouped, 200pt wide", "left: 100pt; top: 140pt; width: 200pt"),
        ("not grouped", "left: 400pt; top: 60pt"),
    ):
        sheet.textBoxAdd(text, pybers.parseDrawableStyle(style))
    sheet.groupAdd("Sheet 1::@text-box:nth-of-type(-n+2)")


def addRotatedTextBoxGroups(document: pybers.Document) -> None:
    """Add two like pairs of text boxes, each pair holding one rotated, group one."""
    sheet = document.sheet("Sheet 1")
    for left in (100, 400):
        for text, style in (
            ("rotated 30deg, auto-sized", f"left: {left}pt; top: 80pt; rotate: 30deg"),
            ("not rotated, 200pt wide", f"left: {left}pt; top: 200pt; width: 200pt"),
        ):
            sheet.textBoxAdd(text, pybers.parseDrawableStyle(style))
    sheet.groupAdd("Sheet 1::@text-box:nth-of-type(n+3)")


def moveIntoRotatedGroup(document: pybers.Document) -> None:
    """Move F into the group rotated 30 degrees, and C out of it."""
    document.drawablesMove("Sheet 1::#907494", "Sheet 1::@group")
    document.drawablesMove("Sheet 1::@group::#907619", "Sheet 1")


def setDrawableOrder(document: pybers.Document) -> None:
    """Send F behind A on the sheet, and bring B to the front of its group."""
    for selector, declarations in (
        ("Sheet 1::#907494", "z-index: 2"),
        ("Sheet 1::#907818", "z-index: 3"),
    ):
        document.drawableStyleUpdate(selector, pybers.parseDrawableStyle(declarations))


def removeChart(document: pybers.Document) -> None:
    """Remove the one chart, and the formulas it registered."""
    document.drawableRemove("Sheet 1::@chart")


def addGroups(document: pybers.Document) -> None:
    """Group B, C and D, nest that group with F, and group A with E apart from them."""
    sheet = document.sheet("Sheet 1")
    grouped = sheet.groupAdd("Sheet 1::#907422, Sheet 1::#907440, Sheet 1::#907458")
    sheet.groupAdd(f"{grouped.changes[0].reference}, Sheet 1::#907494")
    sheet.groupAdd("Sheet 1::#907404, Sheet 1::#907476")


def moveGroupedShapes(document: pybers.Document) -> None:
    """Ungroup the group rotated 30 degrees by moving every shape to the sheet."""
    document.drawablesMove("Sheet 1::@group::@drawable", "Sheet 1")


def setGroupWidth(document: pybers.Document) -> None:
    """Widen the group holding D, rotated 30 degrees, and E to 288 points."""
    document.drawableStyleUpdate(
        "Sheet 1::@group", pybers.parseDrawableStyle("width: 288pt")
    )


# Goldens of what pybers cannot create yet, each naming the ticket that enables it.
enabledLaterGoldens: tuple[GoldenBuilder, ...] = (
    GoldenBuilder("13-formats-made-automatic-by-pybers", "13-number-percent",
                  writeAutomaticFormats, labeled=True,
                  sourceReason="PYB-233 enables pybers to create a percent format."),
    GoldenBuilder("20-formula-format-chosen-by-pybers", "20-formula-shapes",
                  chooseFormulaFormat,
                  sourceReason="PYB-198 enables pybers to calculate a created "
                  "formula's result, which its format must fit."),
    GoldenBuilder("11-controls-removed-by-pybers", "11-value-types-noformats",
                  removeControls, labeled=True,
                  sourceReason="PYB-240 to PYB-244 enable pybers to create controls."),
    GoldenBuilder("121-drawables-styled-by-pybers", "121-drawables-base",
                  updateDrawableStyles,
                  sourceReason="PYB-271 enables pybers to create a text box."),
    GoldenBuilder("121-shape-texts-by-pybers", "121-drawables-base", setShapeTexts,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("35-images-removed-by-pybers", "35-image",
                  buildRemoval("Sheet 1::#937444, Sheet 1::#933694"),
                  sourceReason="No ticket yet enables pybers to create an image."),
    GoldenBuilder("44-connected-shape-removed-by-pybers", "44-line-ends",
                  buildRemoval("Sheet 1::#907539"),
                  sourceReason="No ticket yet enables pybers to create a line."),
    GoldenBuilder("121-group-member-removed-by-pybers", "121f-drawables-grouped",
                  buildRemoval("Sheet 1::#907821"),
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("35-cropped-image-rotated-by-pybers", "35-image",
                  buildUpdate("Sheet 1::#939464", "rotate: 30deg"),
                  sourceReason="No ticket yet enables pybers to create an image."),
    GoldenBuilder("121-shapes-placed-by-edges-by-pybers", "121l-drawables-rotated",
                  setShapePositions,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("122-shapes-resized-by-pybers", "122-shapes-inserted",
                  updateShapeSizes,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("121-group-placed-by-pybers", "121f-drawables-grouped",
                  moveGroupWithoutMember,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("121-shape-borders-by-pybers", "121-drawables-base",
                  buildBorderEdit("shape", (
                      "1pt solid #ff0000ff", "3pt dashed #ff0000ff",
                      "5pt dotted #ff0000ff",
                  )),
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("123-line-strokes-by-pybers", "123-lines-inserted",
                  buildBorderEdit("line", (
                      "5pt solid #ff0000ff", "3pt dashed #0000ffff",
                      "4pt dotted #34c759ff",
                  )),
                  sourceReason="No ticket yet enables pybers to create a line."),
    GoldenBuilder("124-image-bordered-by-pybers", "124-images-described",
                  buildBorderEdit("image", ("5pt dashed #ff0000ff",)),
                  sourceReason="No ticket yet enables pybers to create an image."),
    GoldenBuilder("121-shapes-wrapped-by-pybers", "121-drawables-base", setShapeWraps,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("124-image-faded-by-pybers", "124-images-described",
                  updateImageOpacity,
                  sourceReason="No ticket yet enables pybers to create an image."),
    GoldenBuilder("35-image-crops-by-pybers", "35-image", setImageCrops,
                  sourceReason="No ticket yet enables pybers to create an image."),
    GoldenBuilder("121-drawables-grouped-by-pybers", "121-drawables-base", addGroups,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("121-drawables-reordered-by-pybers", "121f-drawables-grouped",
                  setDrawableOrder,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("128-chart-removed-by-pybers", "128-chart-inserted", removeChart,
                  sourceReason="No ticket yet enables pybers to create a chart."),
    GoldenBuilder("121-rotated-group-ungrouped-by-pybers",
                  "121h-drawables-group-rotated", moveGroupedShapes,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("121-rotated-group-moved-by-pybers", "121h-drawables-group-rotated",
                  moveIntoRotatedGroup,
                  sourceReason="No ticket yet enables pybers to create a shape."),
    GoldenBuilder("121-group-resized-by-pybers",
                  "121y-drawables-rotated-member-grouped", setGroupWidth,
                  sourceReason="No ticket yet enables pybers to create a shape."),
)


# The reason every golden confirmed before pybers could create a document gives.
confirmedBeforeCreation: str = (
    "Edits a document Numbers made, confirmed before pybers could create one."
)

# ── 268: named paragraph and character styles ──────────────────────────────

# Each named style the golden creates, with the declarations it states.
namedStyleCases: tuple[tuple[str, str, str], ...] = (
    ("paragraph", "Heading Fira",
     "font-family: Fira Sans; font-weight: 600; font-size: 18pt; text-align: center; "
     "line-height: 1.2"),
    ("character", "Book Title", "font-slant: italic"),
)


def addNamedStyles(document: pybers.Document) -> None:
    """Create a paragraph and a character style, each labeled by what it states.

    The paragraph style copies `pybers-base`, so each of Numbers' style menus lists
    one new style.
    """
    typefaces = pybers.openTypefaces(firaSansDirectory)
    table = document.sheet().tableAdd("Styles", rows=2, cols=len(namedStyleCases) + 1)
    for column, (kind, name, declarations) in enumerate(namedStyleCases, start=1):
        if kind == "paragraph":
            document.paragraphStyleAdd(
                name, pybers.parseParagraphStyle(declarations, typefaces),
                source="pybers-base",
            )
        else:
            document.characterStyleAdd(
                name, pybers.parseCharacterStyle(declarations, typefaces)
            )
        table.cell(pybers.CellAddress(1, column)).value = name
        writeLabel(
            document, f"::Styles::{pybers.CellAddress(2, column)}",
            f"{kind} style {name} created by pybers as {declarations}",
        )
    table.cell(pybers.CellAddress(1, len(namedStyleCases) + 1)).value = "empty"


# Each edit the golden makes to a named style, with what Numbers should show.
namedStyleEdits: tuple[tuple[str, str], ...] = (
    ("pybers-base updated", "text-color: #c0392bff; font-size: 13pt, so every cell "
     "of this table draws red at 13pt"),
    ("Heading Fira renamed", "the paragraph style created as Heading Fira, renamed "
     "Heading, its place in the menu kept"),
    ("Book Title renamed", "the character style created as Book Title, renamed "
     "Title Italic, its place in the menu kept"),
)


def updateCreatedNamedStyles(document: pybers.Document) -> None:
    """Update the style every created table's text uses, and rename two created ones.

    Numbers should restyle every cell, though no cell is written.
    """
    typefaces = pybers.openTypefaces(firaSansDirectory)
    columns = len(namedStyleEdits) + 1
    table = document.sheet().tableAdd("Edited", rows=2, cols=columns)
    for column, (edit, outcome) in enumerate(namedStyleEdits, start=1):
        table.cell(pybers.CellAddress(1, column)).value = edit
        writeLabel(
            document, f"::Edited::{pybers.CellAddress(2, column)}",
            f"{edit} by pybers: {outcome}",
        )
    table.cell(pybers.CellAddress(1, columns)).value = "empty"
    document.paragraphStyleUpdate("pybers-base", pybers.parseParagraphStyle(
        "text-color: #c0392bff; font-size: 13pt"
    ))
    document.paragraphStyleAdd("Heading Fira", pybers.parseParagraphStyle(
        "font-family: Fira Sans; font-weight: 600; font-size: 18pt", typefaces
    ), source="pybers-base")
    document.paragraphStyleRename("Heading Fira", "Heading")
    document.characterStyleAdd(
        "Book Title", pybers.parseCharacterStyle("font-slant: italic")
    )
    document.characterStyleRename("Book Title", "Title Italic")


# A character style case: name, properties, label, expected drawing and base style.
type CharacterStyleCase = tuple[str, pybers.CharacterStyle, str, str, str]

# The text a character style case is applied over, unless the case states another.
plainBeneath: str = "pybers-base"

# Its archive's text for one color in each field Numbers stores a text color in.
fontColorRed: str = (
    "font_color { model: rgb r: 0.7529412 g: 0.22352941 b: 0.16862746 a: 1.0 "
    "rgbspace: srgb headroom: 1.0 }"
)
fillBlue: str = (
    "tsd_fill { color { model: rgb r: 0.16078432 g: 0.5019608 b: 0.7254902 a: 1.0 "
    "rgbspace: srgb headroom: 1.0 } }"
)

namedStyleFlags: tuple[CharacterStyleCase, ...] = (
    ("Strong", pybers.parseCharacterStyle("font-weight: bold"), "font-weight: bold",
     "the typeface's own Bold, Seravek Bold on this table's text", plainBeneath),
    ("No Shadow", pybers.CharacterStyle(
        archiveFields=frozendict({"shadow_null": "shadow_null: true"})
    ), "shadow_null: true", "no shadow, canceling any shadow the text beneath "
     "carries", plainBeneath),
)
colorFieldStyles: tuple[CharacterStyleCase, ...] = (
    ("Font Color Only", pybers.CharacterStyle(
        archiveFields=frozendict({"font_color": fontColorRed})
    ), "font_color red alone", "the text in whichever color Numbers reads, red "
     "if font_color", plainBeneath),
    ("Fill Only", pybers.CharacterStyle(
        archiveFields=frozendict({"tsd_fill": fillBlue})
    ), "tsd_fill blue alone", "the text in whichever color Numbers reads, blue "
     "if tsd_fill", plainBeneath),
)
# A style naming a font no Mac carries and a feature, which pybers cannot validate.
missingFontFeatureStyles: tuple[CharacterStyleCase, ...] = (
    ("Missing Small Caps", pybers.CharacterStyle(
        font="PybersMissing-Regular",
        fontVariant=[pybers.FontVariantValue.SMALL_CAPS],
    ), "font: PybersMissing-Regular; font-variant-caps: small-caps, a font pybers "
     "cannot find, its feature kept unvalidated",
     "whatever Numbers does with a font it cannot find, small-caps still stated",
     plainBeneath),
)
missingFontStyles: tuple[CharacterStyleCase, ...] = (
    ("Missing Font", pybers.CharacterStyle(font="PybersMissing-Regular"),
     "font: PybersMissing-Regular, a font no Mac carries",
     "whatever Numbers does with a font it cannot find", plainBeneath),
)
postScriptAloneStyles: tuple[CharacterStyleCase, ...] = (
    ("Demi Alone", pybers.CharacterStyle(font="AvenirNext-DemiBold"),
     "font: AvenirNext-DemiBold, pybers stating bold beside it",
     "Avenir Next Demi Bold", plainBeneath),
    ("Regular Alone", pybers.CharacterStyle(font="AvenirNext-Regular"),
     "font: AvenirNext-Regular, pybers stating bold false",
     "Avenir Next Regular", "pybers-base; font-weight: bold"),
)


def addLabeledCharacterStyles(
    document: pybers.Document, tableName: str, cases: tuple[CharacterStyleCase, ...]
) -> None:
    """Create each character style and apply it to its own name in row 1.

    Each name is written over the case's paragraph style, and a label beneath states
    the style created, the paragraph style beneath it, and Numbers' expected drawing.
    """
    columns = len(cases) + 1
    table = document.sheet().tableAdd(tableName, rows=2, cols=columns)
    for column, (name, style, stated, drawn, beneath) in enumerate(cases, start=1):
        document.characterStyleAdd(name, style)
        reference = f"::{tableName}::{pybers.CellAddress(1, column)}"
        document.cellSet(
            reference, name, paragraphStyle=pybers.parseParagraphStyleApplied(beneath)
        )
        document.cellCharacterStyleSet(reference, name)
        writeLabel(
            document, f"::{tableName}::{pybers.CellAddress(2, column)}",
            f"character style {name} created by pybers as {stated}, applied by "
            f"pybers over {beneath}, drawing {drawn}",
        )
    table.cell(pybers.CellAddress(1, columns)).value = "empty"


def addFlagStyles(document: pybers.Document) -> None:
    """Create character styles stating a bold flag alone and an explicit none."""
    addLabeledCharacterStyles(document, "Flags", namedStyleFlags)


def addColorFieldStyles(document: pybers.Document) -> None:
    """Create a character style stating each field a text color is stored in, alone."""
    addLabeledCharacterStyles(document, "Color Fields", colorFieldStyles)


def addMissingFontStyle(document: pybers.Document) -> None:
    """Create a character style naming a font no Mac carries."""
    addLabeledCharacterStyles(document, "Missing Font", missingFontStyles)


def addMissingFontFeatureStyle(document: pybers.Document) -> None:
    """Create a character style naming a font no Mac carries, and small capitals."""
    addLabeledCharacterStyles(
        document, "Missing Font Features", missingFontFeatureStyles
    )


def addPostScriptAloneStyle(document: pybers.Document) -> None:
    """Create a character style naming a font by its PostScript name and no flag."""
    addLabeledCharacterStyles(document, "PostScript Alone", postScriptAloneStyles)


# Each removal the golden makes, with what Numbers should then show.
namedStyleRemovals: tuple[tuple[str, str], ...] = (
    ("pybers-base removed", "replaced by Body Fira, Fira Sans 400 in green, so every "
     "cell of this table draws in it and the paragraph menu lists Body Fira alone"),
    ("Unused Para removed", "a paragraph style created and saved, then removed with "
     "no replacement, so the paragraph menu no longer lists it"),
    ("Unused Char removed", "a character style created and saved, then removed with "
     "no replacement, so the character menu lists None alone"),
)


def removeNamedStyles(document: pybers.Document) -> None:
    """Remove a used paragraph style with a replacement, and two unused styles.

    A removal needs the styles saved first, so the document is saved once before it.
    """
    typefaces = pybers.openTypefaces(firaSansDirectory)
    columns = len(namedStyleRemovals) + 1
    table = document.sheet().tableAdd("Removed", rows=2, cols=columns)
    for column, (removal, outcome) in enumerate(namedStyleRemovals, start=1):
        table.cell(pybers.CellAddress(1, column)).value = removal
        writeLabel(
            document, f"::Removed::{pybers.CellAddress(2, column)}",
            f"{removal} by pybers: {outcome}",
        )
    table.cell(pybers.CellAddress(1, columns)).value = "empty"
    document.paragraphStyleAdd("Body Fira", pybers.parseParagraphStyle(
        "font-family: Fira Sans; font-weight: 400; text-color: #1e8449ff", typefaces
    ), source="pybers-base")
    document.paragraphStyleAdd(
        "Unused Para", pybers.ParagraphStyle(), source="pybers-base"
    )
    document.characterStyleAdd("Unused Char", pybers.CharacterStyle(fontSize=9))
    with tempfile.TemporaryDirectory() as directory:
        document.save(Path(directory) / "first.numbers")
    document.paragraphStyleRemove("pybers-base", replacement="Body Fira")
    document.paragraphStyleRemove("Unused Para")
    document.characterStyleRemove("Unused Char")


# The named style the paragraph goldens apply: 20pt blue, copied from `pybers-base`.
loremStyle: pybers.ParagraphStyle = pybers.ParagraphStyle(
    fontSize=20, textColor=pybers.Color.parse("#0a84ffff")
)
# Short enough that its alignment shows within a column, even at 20pt.
loremText: str = "Lorem"


def addLoremStyle(document: pybers.Document) -> None:
    """Create the named style `Lorem` every paragraph golden's cells may follow."""
    document.paragraphStyleAdd("Lorem", loremStyle, source="pybers-base")


def buildParagraphCase(
    shown: str, given: pybers.ParagraphStyleApplied | None = None,
    text: str = loremText,
) -> GoldenCase:
    """Return a case setting a cell's text and paragraph style, labeled by its form.

    `given` is the style when its text form would choose a font among typefaces.
    """
    paragraphStyle = given or pybers.parseParagraphStyleApplied(shown)

    def applyParagraphStyle(document: pybers.Document, reference: str) -> None:
        document.cellSet(reference, text, paragraphStyle=paragraphStyle)

    return GoldenCase(f"set by pybers to {shown}", applyParagraphStyle)


def setThenRemoveParagraphStyle(document: pybers.Document, reference: str) -> None:
    """Set a cell's paragraph style to `Lorem`, then remove it."""
    document.cellSet(reference, loremText, paragraphStyle="Lorem")
    document.cellSet(reference, paragraphStyle=None)


# Each way to set a cell's paragraph style, one per column.
paragraphSetCases: tuple[GoldenCase, ...] = (
    *(
        buildParagraphCase(text) for text in (
            "Lorem", "Lorem; text-align: center", "text-align: right",
            "font-weight: bold; text-color: #ff3b30ff", "Default",
        )
    ),
    buildParagraphCase(
        "Lorem; font: AvenirNext-DemiBold",
        pybers.ParagraphStyleApplied(
            "Lorem", pybers.ParagraphStyle(font="AvenirNext-DemiBold")
        ),
    ),
    GoldenCase("set by pybers to Lorem, then to none", setThenRemoveParagraphStyle),
)


# Text every feature case changes: ft and ffi ligatures, parentheses, numerals, a
# fraction and the minor words Title Case leaves lowercase.
featureText: str = "loft (office) 0123 1/2 a tale of the sea"
# The named style the feature golden's cells follow, its numerals oldstyle.
featureStyleName: str = "Fira Features"


# Each feature or letter case set over `Fira Features`, one per column.
featureCases: tuple[GoldenCase, ...] = tuple(
    buildParagraphCase(shown, text=featureText) for shown in (
        featureStyleName,
        f"{featureStyleName}; font-variant: all-small-caps",
        f"{featureStyleName}; font-variant: oldstyle-nums styleset(3)",
        f"{featureStyleName}; font-variant: diagonal-fractions slashed-zero",
        f"{featureStyleName}; font-variant: no-common-ligatures",
        f"{featureStyleName}; font-variant: discretionary-ligatures",
        f"{featureStyleName}; text-transform: uppercase",
        f"{featureStyleName}; text-transform: capitalize",
        f"{featureStyleName}; text-transform: title-case",
    )
)


def setFontVariants(document: pybers.Document) -> None:
    """Give one cell per case a feature or letter case over Fira oldstyle numerals."""
    typefaces = pybers.openTypefaces(firaSansDirectory)
    document.paragraphStyleAdd(featureStyleName, pybers.ParagraphStyle(
        font=typefaces.font("Fira Sans", weight=400),
        fontVariant=[
            pybers.FontVariantValue.OLDSTYLE_NUMS,
            pybers.FontVariantValue.PROPORTIONAL_NUMS,
        ],
    ), source="pybers-base")
    buildCaseTable(document, "Features", featureCases)
    # The case text wraps, so each feature shows across a narrow column.
    document.cellStyleUpdate(
        f"::Features::A1:{pybers.toColumnLetter(len(featureCases))}1",
        pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
    )


# The named styles the feature check golden's cells follow: Fira Sans Regular stating
# its single-story a and g, and a copy in Fira Sans Italic, which carries neither set.
alternatesStyleName: str = "Fira Alternates"
italicStyleName: str = "Fira Italic"


def buildSpanFeatureCase(word: str, declarations: str) -> GoldenCase:
    """Return a case writing the feature text in Fira Alternates, one word styled."""
    def applySpanFeature(document: pybers.Document, reference: str) -> None:
        document.cellSet(reference, featureText, paragraphStyle=alternatesStyleName)
        document.cellCharacterStyleUpdate(
            f'{reference}:text("{word}")', pybers.parseCharacterStyle(declarations)
        )
    return GoldenCase(
        f"set by pybers to {alternatesStyleName}, then {word} alone to {declarations}",
        applySpanFeature,
    )


def buildItalicVariationCase(italic: pybers.TypefaceFont) -> GoldenCase:
    """Return a case moving a cell over Fira Alternates to Fira Sans Italic."""
    def applyItalicVariation(document: pybers.Document, reference: str) -> None:
        document.cellSet(reference, featureText, paragraphStyle=(
            pybers.ParagraphStyleApplied(
                alternatesStyleName, pybers.ParagraphStyle(font=italic)
            )
        ))
    return GoldenCase(
        f"set by pybers to {alternatesStyleName}; font-family: Fira Sans; "
        "font-slant: italic, which lacks styleset(4) and styleset(5), so the cell "
        "states only lining-nums tabular-nums",
        applyItalicVariation,
    )


def checkFontFeatures(document: pybers.Document) -> None:
    """Give one cell per case features checked against the Fira Sans font drawing it."""
    typefaces = pybers.openTypefaces(firaSansDirectory)
    italic = typefaces.font("Fira Sans", weight=400, slant=pybers.TypefaceSlant.ITALIC)
    document.paragraphStyleAdd(alternatesStyleName, pybers.ParagraphStyle(
        font=typefaces.font("Fira Sans", weight=400),
        fontVariant=[
            pybers.FontVariantValue.STYLESET_4, pybers.FontVariantValue.STYLESET_5,
        ],
    ), source="pybers-base")
    document.paragraphStyleAdd(
        italicStyleName, pybers.ParagraphStyle(font=italic), source=alternatesStyleName
    )
    cases = (
        buildParagraphCase(
            f"{alternatesStyleName}, styleset(4) styleset(5) drawing a and g "
            "single-story", pybers.ParagraphStyleApplied(alternatesStyleName),
            featureText,
        ),
        buildParagraphCase(
            f"{italicStyleName}, copied from {alternatesStyleName} in Fira Sans "
            "Italic, which lacks both sets, so they were dropped",
            pybers.ParagraphStyleApplied(italicStyleName), featureText,
        ),
        buildItalicVariationCase(italic),
        buildSpanFeatureCase("tale", "font-variant-caps: small-caps"),
        buildSpanFeatureCase("0123", "font-variant-numeric: oldstyle-nums"),
    )
    buildCaseTable(document, "Checked", cases)
    document.cellStyleUpdate(
        f"::Checked::A1:{pybers.toColumnLetter(len(cases))}1",
        pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
    )


# Numerals in both widths, parentheses and brackets beside capitals, and ligatures,
# so each created style and each character style applied over it shows.
createdStyleText: str = "Office (Lorem) [IPSUM] 0123456789 1111 fjord — Dolor"
# Each paragraph style a created theme offers, one per column.
createdStyleCases: tuple[GoldenCase, ...] = tuple(
    buildParagraphCase(shown, text=createdStyleText)
    for shown in ("pybers-base", "pybers-prose", "pybers-heading")
)


def setCreatedStyles(document: pybers.Document) -> None:
    """Give one cell per case a paragraph style the created theme offers."""
    buildCaseTable(document, "Created", createdStyleCases)
    # The case text wraps, so each style shows across a narrow column.
    document.cellStyleUpdate(
        f"::Created::A1:{pybers.toColumnLetter(len(createdStyleCases))}1",
        pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
    )

# Ones beside oldstyle descenders, so both the figures' widths and their forms show.
numeralWrites: tuple[tuple[str, pybers.CellValue], ...] = (
    ("number", Decimal("1111.37")),
    ("currency", CurrencyAmount(Decimal("1111.37"), "USD")),
    ("date", datetime.datetime(2019, 11, 11)),
    ("duration", datetime.timedelta(hours=11, minutes=37)),
    ("text", "1111.37"),
)
# A formula reading the number cell, so Numbers draws a value it calculated.
numeralFormula: str = "=A1*3"
numeralStyle: str = "pybers-base; font-variant-numeric: oldstyle-nums proportional-nums"


def buildNumeralCases(styled: str) -> tuple[GoldenCase, ...]:
    """Return one case per kind of cell, each labeled with its kind and its numerals."""

    def writeValue(value: pybers.CellValue) -> Callable[[pybers.Document, str], None]:
        def applyValue(document: pybers.Document, reference: str) -> None:
            document.cellSet(reference, value)

        return applyValue

    def writeFormula(document: pybers.Document, reference: str) -> None:
        (cell,) = document.select(reference)
        assert isinstance(cell, pybers.CellReference) and cell.table is not None
        document.sheet().table(cell.table.name).cell(cell.address).formulaText = (
            numeralFormula
        )

    return (
        *(GoldenCase(f"{kind} {pybers.formatCellValue(value)} in {styled}",
                     writeValue(value)) for kind, value in numeralWrites),
        GoldenCase(f"formula {numeralFormula} in {styled}", writeFormula),
    )


def setNumeralRanges(document: pybers.Document) -> None:
    """Set oldstyle numerals on a range of every kind of cell in one call."""
    buildCaseTable(document, "Oldstyle", buildNumeralCases(numeralStyle))
    buildCaseTable(document, "Base", buildNumeralCases("pybers-base"),
                   drawableStyle=buildPlace(0.0, tableCasePitch))
    last = pybers.toColumnLetter(len(numeralWrites) + 1)
    document.cellSet(
        f"::Oldstyle::A{measuredRow}:{last}{measuredRow}",
        paragraphStyle=pybers.parseParagraphStyleApplied(numeralStyle),
    )


# Lorem ipsum in letter spacing and baseline shift, each as `pybers show` prints it.
spacingText: str = "Lorem ipsum"
spacingStyleName: str = "Spaced"


def buildSpanSpacingCase(declarations: str) -> GoldenCase:
    """Return a case writing Lorem ipsum in pybers-base, ipsum alone styled."""
    def applySpanSpacing(document: pybers.Document, reference: str) -> None:
        document.cellSet(reference, spacingText, paragraphStyle="pybers-base")
        document.cellCharacterStyleUpdate(
            f'{reference}:text("ipsum")', pybers.parseCharacterStyle(declarations)
        )
    return GoldenCase(
        f"set by pybers to pybers-base, then ipsum alone to {declarations}",
        applySpanSpacing,
    )


def setSpacingShifts(document: pybers.Document) -> None:
    """Set letter spacing and baseline shift on cells, a named style and a span."""
    document.paragraphStyleAdd(
        spacingStyleName, pybers.ParagraphStyle(letterSpacing=10), source="pybers-base"
    )
    buildCaseTable(document, "Spacing", (
        *(buildParagraphCase(shown, text=spacingText) for shown in (
            "pybers-base", "pybers-base; letter-spacing: 10%",
            "pybers-base; letter-spacing: -10%", "pybers-base; letter-spacing: 2.5%",
            "pybers-base; font-size: 22pt; letter-spacing: 10%", spacingStyleName,
            "pybers-base; baseline-shift: 3pt", "pybers-base; baseline-shift: -3pt",
            "pybers-base; baseline-shift: 1.5pt",
        )),
        buildSpanSpacingCase("baseline-shift: 3pt"),
        buildSpanSpacingCase("letter-spacing: 20%"),
    ))


def setCellParagraphStyles(document: pybers.Document) -> None:
    """Give one cell per case its paragraph style, its text form labeled beneath."""
    addLoremStyle(document)
    buildCaseTable(document, "Paragraphs", paragraphSetCases)


# The paragraph style every cell of the update golden starts from.
paragraphBase: str = "Lorem; text-align: center"


def buildParagraphUpdateCase(
    change: pybers.ParagraphStyle | pybers.ParagraphStyleProperty, how: str
) -> GoldenCase:
    """Return a case setting a cell to the base, then changing or clearing part."""

    def applyParagraphStyle(document: pybers.Document, reference: str) -> None:
        document.cellSet(
            reference, loremText,
            paragraphStyle=pybers.parseParagraphStyleApplied(paragraphBase),
        )
        if isinstance(change, pybers.ParagraphStyle):
            document.cellParagraphStyleUpdate(reference, change)
        else:
            document.cellParagraphStylePropertyRemove(reference, change)

    return GoldenCase(
        f"set by pybers to {paragraphBase}, then {how}", applyParagraphStyle
    )


def updateSectionText(document: pybers.Document, reference: str) -> None:
    """Make a cell with no paragraph style of its own bold, over its section's."""
    document.cellSet(reference, loremText)
    document.cellParagraphStyleUpdate(
        reference, pybers.ParagraphStyle(fontWeight=pybers.TypefaceWeight.BOLD)
    )


# Each change to the base, one per column, then a cell of no style of its own.
paragraphUpdateCases: tuple[GoldenCase, ...] = (
    buildParagraphUpdateCase(
        pybers.parseParagraphStyle("font-weight: bold"),
        "updated with font-weight: bold",
    ),
    buildParagraphUpdateCase(
        pybers.parseParagraphStyle("font-size: 14pt"), "updated with font-size: 14pt"
    ),
    buildParagraphUpdateCase(
        pybers.parseParagraphStyle("text-align: right"),
        "updated with text-align: right",
    ),
    buildParagraphUpdateCase(
        pybers.ParagraphStyleProperty.TEXT_ALIGN, "text-align removed"
    ),
    GoldenCase(
        "holding no paragraph style, then updated by pybers with font-weight: bold",
        updateSectionText,
    ),
)


def updateCellParagraphStyles(document: pybers.Document) -> None:
    """Set every case's cell to the base, then change or clear one property per case."""
    addLoremStyle(document)
    buildCaseTable(document, "Updated", paragraphUpdateCases)


def setBodyParagraphStyle(document: pybers.Document, table: pybers.Table) -> None:
    """Make a table's body follow `Lorem`."""
    table.tableStyleSet(bodyParagraphStyle=pybers.ParagraphStyleApplied("Lorem"))


def setHeaderParagraphStyle(document: pybers.Document, table: pybers.Table) -> None:
    """Make a table's header rows follow `Lorem`, centered."""
    table.tableStyleSet(headerRowsParagraphStyle=pybers.ParagraphStyleApplied(
        "Lorem", pybers.ParagraphStyle(textAlign=pybers.TextAlign.CENTER)
    ))


def writeNoSectionStyle(document: pybers.Document, table: pybers.Table) -> None:
    """Leave a table's sections as created."""


# Each section's paragraph style set, one table each, then a table left as created.
sectionParagraphCases: tuple[GoldenTableCase, ...] = (
    GoldenTableCase("body set by pybers to Lorem", setBodyParagraphStyle),
    GoldenTableCase(
        "header rows set by pybers to Lorem; text-align: center",
        setHeaderParagraphStyle,
    ),
    GoldenTableCase("every section left as created", writeNoSectionStyle),
)


def setSectionParagraphStyles(document: pybers.Document) -> None:
    """Give one table per case its sections' paragraph styles, its label its title."""
    addLoremStyle(document)
    buildTableCases(document, sectionParagraphCases)


# Holds an emoji, a paragraph break and a line break, which every case must handle.
richText: str = "Lorem \U0001F600 ipsum\ndolor sit\u2028amet"


def buildRichTextCase(*steps: tuple[str, str, str]) -> GoldenCase:
    """Return a case writing `richText`, then taking each step on part of it.

    A step is a selector suffix, a verb and its argument: declarations for
    `updated with`, a style name for `set to`, a property for `removed`, or a
    paragraph style for `paragraph style set to`.
    """

    def applyRichText(document: pybers.Document, reference: str) -> None:
        document.cellSet(reference, richText)
        for suffix, verb, given in steps:
            target = f"{reference}{suffix}"
            match verb:
                case "updated with":
                    document.cellCharacterStyleUpdate(
                        target, pybers.parseCharacterStyle(given)
                    )
                case "set to":
                    document.cellCharacterStyleSet(target, given)
                case "removed":
                    document.cellCharacterStylePropertyRemove(
                        target, pybers.ParagraphStyleProperty(given)
                    )
                case _:
                    document.cellSet(target, paragraphStyle=given)

    described = ", then ".join(
        f"{suffix or 'the cell'} {verb} {given}" for suffix, verb, given in steps
    )
    return GoldenCase(
        f"set by pybers to {pybers.formatSliceText(richText)}, then {described}",
        applyRichText,
    )


# Each way to style part of a cell's text, one per column.
richTextCases: tuple[GoldenCase, ...] = (
    buildRichTextCase((":slice(6:13)", "updated with", "font-weight: bold")),
    buildRichTextCase((':text("ipsum")', "set to", "pybers-small-caps")),
    buildRichTextCase(
        (':text("dolor")', "updated with", "font-weight: bold; text-color: #ff3b30ff")
    ),
    buildRichTextCase(
        (":slice(6:13)", "updated with", "font-weight: bold"),
        ("", "updated with", "font-slant: italic"),
    ),
    buildRichTextCase(
        (":slice(6:13)", "updated with", "font-weight: bold"),
        (":slice(6:13)", "updated with", "font-weight: normal"),
    ),
    buildRichTextCase(
        (":slice(6:13)", "updated with", "font-weight: bold"),
        (":slice(6:13)", "removed", "font-weight"),
    ),
    buildRichTextCase((':text("dolor")', "paragraph style set to", "Lorem")),
    buildRichTextCase(
        (":slice(6:13)", "updated with", "font-weight: bold"),
        ("", "paragraph style set to", "Lorem"),
    ),
)


def setCellRichText(document: pybers.Document) -> None:
    """Style part of one cell's text per case, and label its steps beneath."""
    addLoremStyle(document)
    buildCaseTable(document, "Rich Text", richTextCases)
    # The text wraps, so its paragraphs and lines show in a narrow column.
    document.cellStyleUpdate(
        f"::Rich Text::A1:{pybers.toColumnLetter(len(richTextCases))}1",
        pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
    )


# Each table, what its first cell says to look for, and the tracks hidden in it.
hiddenTrackCases: tuple[tuple[str, str, str], ...] = (
    ("Rows and columns", "rows 3, 5 and 6 and column C are hidden",
     "{0}::3, {0}::5:6, {0}::C"),
    ("Headers", "header row 2, header column B and footer row 8 are hidden",
     "{0}::2, {0}::B, {0}::8"),
    ("Shown again", "nothing is hidden, since row 4 and column B were shown again",
     "{0}::4, {0}::B"),
    ("Row added above", "row 5 is hidden, which was row 4 until a row was added at 2",
     "{0}::4"),
)


def setTrackStyles(document: pybers.Document) -> None:
    """Hide rows and columns in tables whose every other cell holds its address."""
    hide = pybers.TrackStyle(pybers.TrackVisibility.COLLAPSE)
    show = pybers.TrackStyle(pybers.TrackVisibility.VISIBLE)
    for name, label, tracks in hiddenTrackCases:
        table = document.sheet().tableAdd(name, rows=8, cols=5)
        table.tableStyleSet(tableTitle=True)
        if name == "Headers":
            table.headersSet(headerRows=2, headerColumns=2, footerRows=1)
        for row in range(2, 9):
            for col in range(1, 6):
                address = pybers.CellAddress(row, col)
                table.cell(address).value = str(address)
        table.cell("A1").value = label
        selector = tracks.format(table.reference)
        document.trackStyleUpdate(selector, hide)
        if name == "Shown again":
            document.trackStyleUpdate(selector, show)
        if name == "Row added above":
            table.rowAdd(2)
            table.cell("A2").value = "added"
    total = document.sheet().table("Rows and columns")
    for row in range(2, 9):
        total.cell(f"E{row}").value = Decimal(row)
    total.cell("E1").formulaSet("=SUM(E2:E8)")


# Each row or column sized in the golden's first table, and the style that sizes it.
sizedTrackCases: tuple[tuple[str, pybers.TrackStyle], ...] = (
    ("2", pybers.TrackStyle(height=40)),
    ("3", pybers.TrackStyle(height=5)),
    ("4", pybers.TrackStyle(height=Decimal("30.5"))),
    ("B", pybers.TrackStyle(width=144)),
    ("C", pybers.TrackStyle(width=5)),
)


def setTrackSizes(document: pybers.Document) -> None:
    """Size rows and columns beside a merge and a sum, and return one row to its own."""
    table = document.sheet().tableAdd("Sized", rows=7, cols=4)
    table.tableStyleSet(tableTitle=True)
    for address, label in (
        ("A2", "40pt high"), ("A4", "30.5pt high"), ("A5", "height auto"),
        ("B1", "144pt wide"), ("D1", "72pt wide"), ("A6", "merged"),
    ):
        table.cell(address).value = label
    for row in range(2, 6):
        table.cell(f"D{row}").value = Decimal(row)
    table.cell("D7").formulaSet("=SUM(D2:D5)")
    table.mergeAdd("A6:B6")
    for track, style in sizedTrackCases:
        document.trackStyleUpdate(f"{table.reference}::{track}", style)
    returned = document.sheet().tableAdd("Returned", rows=3, cols=2)
    returned.tableStyleSet(tableTitle=True)
    returned.cell("A1").value = "row 2 was 60pt"
    returned.cell("A2").value = "auto again"
    returned.cell("A3").value = "never sized"
    for height in (60, pybers.AUTO):
        document.trackStyleUpdate(
            f"{returned.reference}::2", pybers.TrackStyle(height=height)
        )


def parseFontStyle(
    style: str, typefaces: pybers.Typefaces
) -> pybers.ParagraphStyle:
    """Return a paragraph style that leaves its font's own features unless it says.

    pybers drops a feature a new font lacks, which only that font's file can tell it.
    """
    if "font: " in style and "font-variant:" not in style:
        style = f"{style}; font-variant: normal"
    return pybers.parseParagraphStyle(style, typefaces)


# The text each font sets in the dimensions golden, a sentence per type size.
dimensionTexts: tuple[tuple[int, str], ...] = (
    (9, "Quarterly revenue rose slightly, though shipping costs (fuel, tolls and "
        "insurance) absorbed most of the gain before December."),
    (14, "Wavy AV kerning: To Yield, Type or Vault? A well-known co-operative "
         "sold 1,250 units on 2026-03-14."),
    (24, "Jumping foxes quickly vex lazy, half-asleep dogs."),
)
dimensionFonts: tuple[str, ...] = (
    "HelveticaNeue", "AvenirNext-Regular", "TimesNewRomanPSMT", "Georgia",
    "Verdana", "Bitter-Bold",
)
# Each case: its text, its paragraph style, and any span with a style of its own.
dimensionCases: frozendict[str, tuple[tuple[str, str, tuple[str, str] | None], ...]] = (
    frozendict({
        "Languages": (
            ("Die Donaudampfschifffahrtsgesellschaft prüft Überweisungen täglich.",
             "font: HelveticaNeue; font-size: 12pt", None),
            ("L'élève a-t-il reçu la fenêtre « ouverte » où dort le garçon ?",
             "font: Georgia; font-size: 12pt", None),
            ("四半期の売上は前年より増加しました。詳細は次の表をご覧ください。",
             "font: HiraginoSans-W3; font-size: 12pt", None),
            ("ارتفعت المبيعات في الربع الأخير من العام بشكل ملحوظ",
             "font: GeezaPro; font-size: 12pt", None),
            ("Snow ☃ and 😀 smiles fell on the garden all morning",
             "font: HelveticaNeue; font-size: 12pt", None),
        ),
        "Mixed": (
            ("Small words with one LARGE word among them here",
             "font: HelveticaNeue; font-size: 10pt", ("LARGE", "font-size: 24pt")),
            ("Plain words with one serif phrase among them here",
             "font: HelveticaNeue; font-size: 14pt",
             ("serif phrase", "font: TimesNewRomanPSMT")),
            ("Plain words with one monospaced phrase of code",
             "font: Georgia; font-size: 12pt",
             ("monospaced phrase", "font: Menlo-Regular; font-size: 15pt")),
        ),
        "Styles": (
            ("Every letter of this sentence is spaced apart",
             "font: HelveticaNeue; font-size: 12pt; letter-spacing: 10%", None),
            ("Every letter of this sentence is drawn closer",
             "font: HelveticaNeue; font-size: 12pt; letter-spacing: -5%", None),
            ("Every letter of this sentence is a capital",
             "font: HelveticaNeue; font-size: 12pt; text-transform: uppercase", None),
            ("Every line of this sentence is indented on both of its sides",
             "font: HelveticaNeue; font-size: 12pt; indent-first-line: 12pt; "
             "indent-left: 12pt; indent-right: 12pt", None),
            ("The first line of this sentence alone is indented further",
             "font: HelveticaNeue; font-size: 12pt; indent-first-line: 40pt", None),
            ("Several words of this one are raised above their line",
             "font: HelveticaNeue; font-size: 12pt", ("raised", "baseline-shift: 6pt")),
        ),
        "Spacing": (
            ("Harbor pilots guided seven freighters past the breakwater before the "
             "evening tide turned",
             'font: AvenirNext-Regular; font-size: 17pt; line-height: 1.25',
             None),
            ("Invoices dated after Friday are payable within thirty days (net) unless"
             " agreed otherwise",
             'font: Verdana; font-size: 11pt; line-height: 1.8',
             None),
            ("Harbor pilots guided seven freighters past the breakwater before the "
             "evening tide turned",
             'font: TimesNewRomanPSMT; font-size: 13pt; line-height: 0.9',
             None),
            ('One line',
             'font: HelveticaNeue; font-size: 16pt; line-height: 2',
             None),
            ('One line',
             'font: Georgia; font-size: 20pt; line-height: 30pt',
             None),
            ("Invoices dated after Friday are payable within thirty days (net) unless"
             " agreed otherwise",
             'font: AvenirNext-Regular; font-size: 12pt; line-height: 18pt',
             None),
            ("Harbor pilots guided seven freighters past the breakwater before the "
             "evening tide turned",
             'font: TimesNewRomanPSMT; font-size: 15pt; line-height: 13.5pt',
             None),
            ("Invoices dated after Friday are payable within thirty days (net) unless"
             " agreed otherwise",
             'font: Verdana; font-size: 10pt; line-height: at-least 25pt',
             None),
            ("Harbor pilots guided seven freighters past the breakwater before the "
             "evening tide turned",
             'font: AvenirNext-Regular; font-size: 13pt; line-height: between 7.5pt',
             None),
            ("Harbor pilots guided seven freighters past the breakwater before the "
             "evening tide turned",
             'font: HelveticaNeue; font-size: 13pt; line-height: 1',
             ('seven', 'font-size: 26pt')),
            ("Invoices dated after Friday are payable within thirty days (net) unless"
             " agreed otherwise",
             'font: Georgia; font-size: 12pt; line-height: 1',
             ('otherwise', 'font-size: 30pt')),
            ("Harbor pilots guided seven freighters past the breakwater before the "
             "evening tide turned",
             'font: Verdana; font-size: 11pt; line-height: 1',
             ('breakwater', 'font: AvenirNext-Regular; font-size: 18pt')),
            ("Invoices dated after Friday are payable within thirty days (net) unless"
             " agreed otherwise",
             'font: AvenirNext-Regular; font-size: 12pt; line-height: 1.4',
             ('Friday', 'font-size: 22pt')),
        ),
        "Breaking": (
            ("Harbor pilots guided seven freighters past the breakwater before the "
             "evening tide turned",
             'font: Georgia; font-size: 13pt; line-height: 1; letter-spacing: 4%',
             None),
            ("Invoices dated after Friday are payable within thirty days (net) unless"
             " agreed otherwise",
             "font: AvenirNext-Regular; font-size: 12pt; line-height: 1; "
             "letter-spacing: -3%",
             None),
            ("Harbor pilots guided seven freighters past the breakwater before the "
             "evening tide turned",
             "font: TimesNewRomanPSMT; font-size: 12pt; line-height: 1; "
             "text-transform: uppercase",
             None),
            ("Invoices dated after Friday are payable within thirty days (net) unless"
             " agreed otherwise",
             "font: Verdana; font-size: 11pt; line-height: 1; indent-first-line: 0pt;"
             " indent-left: 25pt; indent-right: 10pt",
             None),
            ('Lorem Kraftfahrzeughaftpflichtversicherungsgesellschaft ipsum',
             'font: HelveticaNeue; font-size: 14pt; line-height: 1',
             None),
            ('See https://www.example.com/reports/2026/annual-summary.html for all',
             'font: HelveticaNeue; font-size: 12pt; line-height: 1',
             None),
            ("First paragraph here\nSecond one, which is long enough to wrap\n\nAfter"
             " a blank",
             'font: HelveticaNeue; font-size: 12pt; line-height: 1',
             None),
            ('First paragraph here\nSecond one, which is long enough to wrap',
             'font: Georgia; font-size: 12pt; line-height: 1.5',
             None),
            ('A line\u2028and a second line in the same paragraph',
             'font: AvenirNext-Regular; font-size: 12pt; line-height: 1',
             None),
            ('東京本社の会議は「来週」火曜日、午後三時から行われます（予定）。',
             'font: HiraginoSans-W3; font-size: 13pt; line-height: 1',
             None),
            ('Los niños comieron piñas; ¿cuántas quedan? Ninguna, según Íñigo',
             'font: Verdana; font-size: 12pt; line-height: 1',
             None),
            ('A star ★ and a 🎉 party on one line of text here',
             'font: HelveticaNeue; font-size: 13pt; line-height: 1',
             None),
            ('Bold words set wider than regular ones in most faces',
             'font: HelveticaNeue-Bold; font-size: 13pt; line-height: 1',
             None),
            ('Office fluff: affix, waffle, final fjord and official efforts',
             'font: TimesNewRomanPSMT; font-size: 18pt; line-height: 1',
             None),
        ),
        "Line heights": tuple(
            ("Each line of this sentence is spaced by its paragraph style",
             f"font: {font}; font-size: 12pt; line-height: {lineHeight}", None)
            for font in ("HelveticaNeue", "Georgia")
            for lineHeight in (
                "1.5", "2", "0.8", "20pt", "10pt", "at-least 10pt", "at-least 22pt",
                "between 4pt",
            )
        ),
    })
)


def setTextDimensions(document: pybers.Document) -> None:
    """Wrap text of many fonts, sizes and styles in rows that fit it, one per row."""
    typefaces = pybers.openTypefaces()
    natural = {
        width: tuple(
            (text, f"font: {font}; font-size: {size}pt; line-height: 1", None)
            for font in dimensionFonts for size, text in dimensionTexts
        ) for width in (90, 150, 270)
    }
    tables: dict[str, tuple[int, tuple[tuple[str, str, tuple[str, str] | None], ...]]]
    tables = {
        **{f"{width} points wide": (width, cases) for width, cases in natural.items()},
        **{name: (150, cases) for name, cases in dimensionCases.items()},
    }
    left = 24
    for name, (width, cases) in tables.items():
        # Side by side, since rows grow once Numbers fits them.
        table = document.sheet().tableAdd(
            name, len(cases), 2, pybers.DrawableStyle(left=left, top=48)
        )
        left += width + 424
        table.tableStyleSet(tableTitle=True)
        for track, size in (("A", width), ("B", 400)):
            document.trackStyleUpdate(
                f"{table.reference}::{track}", pybers.TrackStyle(width=size)
            )
        document.cellStyleUpdate(
            f"{table.reference}::A",
            pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
        )
        for row, (text, style, span) in enumerate(cases, start=1):
            place = f"{table.reference}::A{row}"
            table.cell(f"A{row}").value = text
            table.cell(f"B{row}").value = style if span is None else (
                f"{style}, {span[0]} at {span[1]}"
            )
            document.cellParagraphStyleUpdate(
                place, parseFontStyle(style, typefaces)
            )
            if span is not None:
                document.cellCharacterStyleUpdate(
                    f'{place}:text("{span[0]}")',
                    pybers.parseCharacterStyle(span[1], typefaces),
                )


shownFeatureText: str = (
    "Office fjord 1/2 of 0123456789 (first) Quick waffles, THE 3rd Act"
)
# Each kind of value a cell shows other than text, long enough to pass its column.
valueCases: tuple[tuple[str, pybers.CellValue], ...] = (
    ("number", Decimal("1234567890123.75")),
    ("currency", pybers.CurrencyAmount(Decimal("1234567890.75"), "EUR")),
    ("date", datetime.datetime(2026, 9, 24, 13, 45)),
    ("duration", datetime.timedelta(weeks=3, days=2, hours=5, minutes=9)),
    ("boolean", True),
    ("empty", None),
)


def listOfferedFeatures(typefaces: pybers.Typefaces, font: str) -> list[str]:
    """Return each feature a font's file offers, then each combination of numerals."""
    known = typefaces.font(postScriptName=font)
    assert known is not None
    features = pybers.Typefaces((known,)).featuresFind().fonts[0].features
    assert isinstance(features, pybers.TypefaceFeatures)
    # Numerals come in combinations, since a font may draw one only with another.
    numerals = () if features.numerals is pybers.UNDETERMINED else features.numerals
    combined = {each for drawn in numerals for each in drawn}
    return [
        *(str(each) for each in features.fontVariant if each not in combined),
        *(" ".join(drawn) for drawn in numerals if drawn),
    ]


def setCellDimensions(document: pybers.Document) -> None:
    """Give rows every feature a font offers, every kind of value, and hidden parts."""
    typefaces = pybers.openTypefaces()
    wrap = pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP)
    left = 24

    def addTable(name: str, rows: int, widths: tuple[int, ...]) -> pybers.Table:
        nonlocal left
        table = document.sheet().tableAdd(
            name, rows, len(widths), pybers.DrawableStyle(left=left, top=48)
        )
        table.tableStyleSet(tableTitle=True)
        for column, width in enumerate(widths, start=1):
            document.trackStyleUpdate(
                f"{table.reference}::{pybers.toColumnLetter(column)}",
                pybers.TrackStyle(width=width),
            )
        document.cellStyleUpdate(f"{table.reference}::A", wrap)
        left += sum(widths) + 24
        return table

    def setStyle(table: pybers.Table, address: str, style: str) -> None:
        document.cellParagraphStyleUpdate(
            f"{table.reference}::{address}",
            parseFontStyle(f"line-height: 1; {style}", typefaces),
        )

    for font in ("FiraSans-Regular", "SourceSansPro-Regular"):
        offered = ["", *listOfferedFeatures(typefaces, font)]
        table = addTable(f"{font} features", len(offered), (120, 260))
        for row, feature in enumerate(offered, start=1):
            table.cell(f"A{row}").value = shownFeatureText
            table.cell(f"B{row}").value = feature or "no feature"
            setStyle(table, f"A{row}", f"font: {font}; font-size: 13pt" + (
                f"; font-variant: {feature}" if feature else ""
            ))
    for size in (8, 26):
        table = addTable(f"Values at {size}pt", len(valueCases), (70, 160))
        for row, (label, value) in enumerate(valueCases, start=1):
            table.cell(f"A{row}").value = value
            table.cell(f"B{row}").value = label
            setStyle(table, f"A{row}", f"font: HelveticaNeue; font-size: {size}pt")
    tall = "font: HelveticaNeue; font-size: 30pt"
    table = addTable("Merged and hidden", 9, (90, 90, 90))
    document.cellStyleUpdate(f"{table.reference}::B:C", wrap)
    for address, text in (
        ("A1", "Merged across two columns and wrapped there"),
        ("A3", "Merged down two rows and wrapped within them both"),
        ("C6", "In a hidden column"), ("B8", "In a hidden row"), ("A9", "Plain"),
    ):
        table.cell(address).value = text
        setStyle(table, address, tall if address in ("C6", "B8") else
                 "font: HelveticaNeue; font-size: 14pt")
    table.mergeAdd("A1:B1")
    table.mergeAdd("A3:A4")
    document.trackStyleUpdate(
        f"{table.reference}::C, {table.reference}::8",
        pybers.TrackStyle(pybers.TrackVisibility.COLLAPSE),
    )


# Each case of two spaces, the space its three paragraphs state before and after them.
spacingCases: tuple[tuple[int, int], ...] = (
    (0, 0), (0, 12), (12, 0), (20, 20), (8, 30),
)
legacyFonts: tuple[str, ...] = (
    "Helvetica", "Times-Roman", "Courier", "Palatino-Roman",
)
boxTexts: tuple[str, ...] = (
    "One automatic line", "Two automatic\nparagraphs of text",
    "Wider, in 20 point type",
)


def setParagraphSpaces(document: pybers.Document) -> None:
    """Space paragraphs in cells and text boxes, and set fonts Apple treats apart."""
    typefaces = pybers.openTypefaces()
    wrap = pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP)

    def addTable(
        name: str, left: int, cases: list[tuple[str, str]]
    ) -> None:
        table = document.sheet().tableAdd(
            name, len(cases), 2, pybers.DrawableStyle(left=left, top=48)
        )
        table.tableStyleSet(tableTitle=True)
        for track, size in (("A", 160), ("B", 240)):
            document.trackStyleUpdate(
                f"{table.reference}::{track}", pybers.TrackStyle(width=size)
            )
        document.cellStyleUpdate(f"{table.reference}::A", wrap)
        for row, (text, style) in enumerate(cases, start=1):
            table.cell(f"A{row}").value = text
            table.cell(f"B{row}").value = style.partition("; ")[2]
            document.cellParagraphStyleUpdate(
                f"{table.reference}::A{row}", parseFontStyle(style, typefaces),
            )

    paragraphs = "First paragraph\nSecond, which is long enough to wrap\nThird"
    addTable("Spaces", 24, [
        (paragraphs, "font: HelveticaNeue; font-size: 12pt; "
                     f"line-height: {lineHeight}; space-before: {before}pt; "
                     f"space-after: {after}pt")
        for lineHeight in ("1", "18pt", "1.5") for before, after in spacingCases
    ])
    addTable("Legacy fonts", 448, [
        ("Quick waffles jumped over", f"font: {font}; font-size: {size}pt; "
                                      f"line-height: {lineHeight}")
        for font in legacyFonts for size, lineHeight in (
            (10, "1"), (12, "1"), (24, "1"), (12, "1.5"), (12, "20pt"),
        )
    ])
    styles = (
        "line-height: 1; space-after: 10pt", "line-height: 1; space-after: 10pt",
        "font-size: 20pt; line-height: 1",
    )
    for number, (text, style) in enumerate(zip(boxTexts, styles, strict=True)):
        for column, wide in enumerate((None, 130)):
            sheet = document.sheet()
            sheet.textBoxAdd(text, pybers.DrawableStyle(
                left=900 + 300 * column, top=48 + 130 * number,
                width=pybers.AUTO if wide is None else wide,
            ))
            added = sheet.drawables[-1]
            document.drawableParagraphStyleUpdate(
                f"{sheet.name}::#{added.identifier}",
                parseFontStyle(f"font: HelveticaNeue; {style}", typefaces),
            )


# Each text whose paragraphs differ in style, its paragraphs in order.
mixedParagraphCases: tuple[tuple[tuple[str, str], ...], ...] = (
    (("Heading set larger", "font: AvenirNext-Bold; font-size: 20pt"),
     ("Body text that is long enough to wrap", "font: Georgia; font-size: 10pt")),
    (("Small first", "font: HelveticaNeue; font-size: 9pt"),
     ("Middle in Times", "font: TimesNewRomanPSMT; font-size: 16pt"),
     ("Last in Palatino at 24", "font: Palatino-Roman; font-size: 24pt")),
    (("Followed by 20 points", "font-size: 12pt; space-after: 20pt"),
     ("Preceded by 8, followed by 4", "font-size: 12pt; space-before: 8pt; "
                                      "space-after: 4pt"),
     ("Preceded by 14", "font-size: 12pt; space-before: 14pt")),
    (("Lines at one and a half, wrapped", "font-size: 12pt; line-height: 1.5"),
     ("Every line exactly 20 points tall", "font-size: 12pt; line-height: 20pt"),
     ("Lines at their natural height", "font-size: 12pt; line-height: 1")),
    (("Indented by 18 at first, then 36", "font-size: 12pt; indent-first-line: 18pt; "
                                          "indent-left: 36pt"),
     ("Centered between two indents", "font-size: 12pt; text-align: center; "
      "indent-first-line: 12pt; indent-left: 12pt; indent-right: 24pt"),
     ("Not indented and aligned right", "font-size: 12pt; text-align: right")),
    (("Capitals spaced wider", "font: Verdana; font-size: 11pt; letter-spacing: 6%; "
                               "text-transform: uppercase"),
     ("Tight lines beneath", "font: Verdana; font-size: 14pt; letter-spacing: -4%")),
)
# One paragraph's indents and alignment, each in a text box as wide as its text.
indentCases: tuple[str, ...] = (
    "indent-first-line: 0pt", "indent-first-line: 18pt", "indent-left: 36pt",
    "indent-right: 24pt", "indent-first-line: 18pt; indent-left: 36pt",
    "indent-first-line: 18pt; indent-right: 24pt",
    "indent-first-line: 12pt; indent-left: 12pt; indent-right: 24pt",
    "text-align: center; indent-first-line: 12pt; indent-left: 12pt; "
    "indent-right: 24pt",
    "text-align: right; indent-first-line: 18pt; indent-right: 24pt",
)


def setMixedParagraphs(document: pybers.Document) -> None:
    """Style each paragraph of a text apart, in cells and in text boxes."""
    typefaces = pybers.openTypefaces()
    sheet = document.sheet()
    table = sheet.tableAdd(
        "Mixed paragraphs", len(mixedParagraphCases), 2,
        pybers.DrawableStyle(left=24, top=48),
    )
    table.tableStyleSet(tableTitle=True)
    for track, size in (("A", 170), ("B", 330)):
        document.trackStyleUpdate(
            f"{table.reference}::{track}", pybers.TrackStyle(width=size)
        )
    document.cellStyleUpdate(
        f"{table.reference}::A:B",
        pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
    )
    for row, case in enumerate(mixedParagraphCases, start=1):
        text = "\n".join(paragraph for paragraph, _ in case)
        cell = f"{table.reference}::A{row}"
        document.cellSet(cell, text)
        table.cell(f"B{row}").value = "\n".join(style for _, style in case)
        boxes = [
            f"{sheet.name}::#{sheet.textBoxAdd(text, pybers.DrawableStyle(
                left=left, top=48 + 170 * (row - 1), width=width,
            )).identifier}" for left, width in ((580, pybers.AUTO), (900, 150))
        ]
        # The base style fixes a line's height, which would hide each font's own.
        natural = pybers.parseParagraphStyle("line-height: 1")
        document.cellParagraphStyleUpdate(cell, natural)
        for box in boxes:
            document.drawableParagraphStyleUpdate(box, natural)
        for paragraph, declarations in case:
            style = parseFontStyle(declarations, typefaces)
            document.cellParagraphStyleUpdate(f'{cell}:text("{paragraph}")', style)
            for box in boxes:
                document.drawableParagraphStyleUpdate(
                    f'{box}:text("{paragraph}")', style
                )
    for number, declarations in enumerate(indentCases):
        indented = sheet.textBoxAdd(
            f"Indented {number + 1}",
            pybers.DrawableStyle(left=1100, top=48 + 40 * number),
        )
        document.drawableParagraphStyleUpdate(
            f"{sheet.name}::#{indented.identifier}",
            pybers.parseParagraphStyle(
                f"font-size: 12pt; line-height: 1; {declarations}"
            ),
        )


createdGoldens: tuple[GoldenBuilder, ...] = (
    GoldenBuilder("00-created-blank-by-pybers", None, writeNothing),
    GoldenBuilder("00-created-sheets-added-by-pybers", None, addSheets),
    GoldenBuilder("00-created-tables-added-by-pybers", None, addTables),
    GoldenBuilder("00-created-formulas-in-tables-by-pybers", None,
                  addCreatedFormulaTables),
    GoldenBuilder("00-created-headers-set-by-pybers", None, setHeaders),
    GoldenBuilder("00-created-tracks-hidden-by-pybers", None, setTrackStyles),
    GoldenBuilder("00-created-tracks-sized-by-pybers", None, setTrackSizes),
    GoldenBuilder("00-created-text-dimensions-by-pybers", None, setTextDimensions),
    GoldenBuilder("00-created-cell-dimensions-by-pybers", None, setCellDimensions),
    GoldenBuilder("00-created-paragraph-spaces-by-pybers", None, setParagraphSpaces),
    GoldenBuilder("00-created-mixed-paragraphs-by-pybers", None, setMixedParagraphs),
    GoldenBuilder("00-created-formats-chosen-by-pybers", None, chooseFormats),
    GoldenBuilder("00-created-formula-formats-chosen-by-pybers", None,
                  chooseFormulaFormats),
    GoldenBuilder("00-created-empty-formats-chosen-by-pybers", None,
                  chooseEmptyFormats),
    GoldenBuilder("00-created-cell-boxes-styled-by-pybers", None, setCellBoxes,
                  labeled=True),
    GoldenBuilder("00-created-cell-fills-colored-by-pybers", None, setCellFills,
                  labeled=True),
    GoldenBuilder("00-created-section-boxes-set-by-pybers", None, setSectionBoxes),
    GoldenBuilder("00-created-cell-boxes-updated-by-pybers", None, updateCellBoxes,
                  labeled=True),
    GoldenBuilder("00-created-cell-borders-drawn-by-pybers", None, applyCellBorders,
                  labeled=True),
    GoldenBuilder("00-created-table-lines-set-by-pybers", None, setTableLines,
                  labeled=True),
    GoldenBuilder("00-created-borders-edited-by-pybers", None, updateBorderedLines,
                  labeled=True),
    GoldenBuilder("00-created-table-lines-deep-bands-by-pybers", None,
                  setDeepBandLines, labeled=True),
    GoldenBuilder("00-created-rows-banded-by-pybers", None, setBandedRows,
                  labeled=True),
    GoldenBuilder("00-created-named-styles-by-pybers", None, addNamedStyles,
                  labeled=True),
    GoldenBuilder("00-created-named-styles-edited-by-pybers", None,
                  updateCreatedNamedStyles, labeled=True),
    GoldenBuilder("00-created-named-styles-removed-by-pybers", None, removeNamedStyles,
                  labeled=True),
    GoldenBuilder("00-created-named-styles-flags-by-pybers", None, addFlagStyles,
                  labeled=True),
    GoldenBuilder("00-created-style-color-fields-by-pybers", None,
                  addColorFieldStyles, labeled=True),
    GoldenBuilder("00-created-style-missing-font-by-pybers", None,
                  addMissingFontStyle, labeled=True),
    GoldenBuilder("00-created-style-postscript-alone-by-pybers", None,
                  addPostScriptAloneStyle, labeled=True),
    GoldenBuilder("00-created-cell-paragraph-styles-set-by-pybers", None,
                  setCellParagraphStyles, labeled=True),
    GoldenBuilder("00-created-font-variants-set-by-pybers", None, setFontVariants,
                  labeled=True),
    GoldenBuilder("00-created-font-features-checked-by-pybers", None,
                  checkFontFeatures, labeled=True),
    GoldenBuilder("00-created-missing-font-features-by-pybers", None,
                  addMissingFontFeatureStyle, labeled=True),
    GoldenBuilder("00-created-text-styles-set-by-pybers", None, setCreatedStyles,
                  labeled=True),
    GoldenBuilder("00-created-numerals-set-on-a-range-by-pybers", None,
                  setNumeralRanges, labeled=True),
    GoldenBuilder("00-created-letter-spacing-baseline-shift-set-by-pybers", None,
                  setSpacingShifts, labeled=True),
    GoldenBuilder("00-created-cell-paragraph-styles-updated-by-pybers", None,
                  updateCellParagraphStyles, labeled=True),
    GoldenBuilder("00-created-section-paragraph-styles-set-by-pybers", None,
                  setSectionParagraphStyles),
    GoldenBuilder("00-created-cell-rich-text-styled-by-pybers", None, setCellRichText,
                  labeled=True),
    GoldenBuilder("00-created-table-moved-by-pybers", None, moveCreatedTable),
    GoldenBuilder("00-created-tables-reordered-by-pybers", None, moveTableToFront),
    GoldenBuilder("00-created-text-boxes-by-pybers", None, addTextBoxes),
    GoldenBuilder("00-created-text-box-texts-by-pybers", None, setTextBoxTexts),
    GoldenBuilder("00-created-text-box-widths-by-pybers", None, updateTextBoxWidths),
    GoldenBuilder("00-created-text-box-borders-by-pybers", None, setTextBoxBorders),
    GoldenBuilder("00-created-text-boxes-removed-by-pybers", None, removeTextBoxes),
    GoldenBuilder("00-created-drawables-placed-by-edges-by-pybers", None, setPositions),
    GoldenBuilder("00-created-text-boxes-grouped-by-pybers", None, addGroupedTextBoxes),
    GoldenBuilder("00-created-rotated-text-boxes-grouped-by-pybers", None,
                  addRotatedTextBoxGroups),
    GoldenBuilder("00-created-tables-resized-by-pybers", None, setTableSizes),
)

# No golden joins this tuple, since one added from a measurement states its own reason.
confirmedOnNumbersDocuments: tuple[GoldenBuilder, ...] = (
    *(GoldenBuilder(f"95-region-{identifier.lower().replace('_', '-')}-by-pybers",
                    "95-region-base", setLocale(identifier), labeled=True)
      for identifier in measuredLocales),
    *(GoldenBuilder(name, source, writeValues(writes), labeled=True)
      for name, (source, writes) in kindWrites.items()),
    GoldenBuilder("12-currency-written-by-pybers", "92-values-for-currency",
                  writeValues(currencyWrites), labeled=True),
    GoldenBuilder("11-text-literal-written", "90d-values-for-literal-text",
                  writeLiterals, labeled=True),
    GoldenBuilder("18-formula-attached-and-detached", "93-formulas-for-attaching",
                  setAndDetach, labeled=True),
    GoldenBuilder("18-formula-created-in-empty-cell", "93b-empty-for-a-formula",
                  createFormulaInEmptyCell, labeled=True),
    GoldenBuilder("18-formula-literals-A1-changed", "93c-formula-for-a-literal-change",
                  updateLiteral, labeled=True),
    GoldenBuilder("18-merged-over-a-formula", "93d-formulas-for-a-merge",
                  mergeRange("A1:B1"), labeled=True),
    GoldenBuilder("19-formula-dragged-F2-narrowed", "19-formula-dragged",
                  updateSharedRange),
    GoldenBuilder("20-cells-filled-named-by-pybers", "94-values-for-a-named-fill",
                  fillAcross(named), labeled=True),
    GoldenBuilder("20-cells-filled-relative-by-pybers",
                  "94b-values-for-a-relative-fill",
                  fillAcross(relative), labeled=True),
    GoldenBuilder("20-first-text-in-a-table", "20-formula-shapes", writeFirstText),
    GoldenBuilder("20-formula-authored-as-text", "20-formula-shapes",
                  writeFormulaTexts("Sheet 1", "Table 2", authoredFormulas)),
    GoldenBuilder("20-formula-brackets", "20-formula-shapes",
                  writeFormulaTexts("Sheet 1", "Table 2", bracketedFormulas)),
    GoldenBuilder("20-formula-precedent-replaced", "20-formula-shapes",
                  updatePrecedent),
    GoldenBuilder("20-formula-retargeted", "94c-references-for-a-retarget",
                  moveTable, labeled=True),
    GoldenBuilder("20-formula-rows-created", "20-formula-shapes",
                  writeFormulaTexts("Sheet 1", "Table 2", createdRowFormulas)),
    GoldenBuilder("20-formula-shapes-multisheet-edited", "20-formula-shapes",
                  updateEveryNumber),
    GoldenBuilder("20-formulas-in-created-tables", "20-formula-shapes",
                  addFormulaTables),
    GoldenBuilder("20-functions-added-in-15-4-by-pybers", "20-formula-shapes",
                  writeFormulaTexts("Sheet 1", "Table 2", addedFunctionFormulas)),
    GoldenBuilder("20-sheets-added", "20-formula-shapes", addSheets),
    GoldenBuilder("20-tables-added", "20-formula-shapes", addTables),
    GoldenBuilder("20-whole-axis-ranges-and-booleans-by-pybers", "20-formula-shapes",
                  writeFormulaTexts("Sheet 1", "Table 2", typedFormulas)),
    GoldenBuilder("22-unmerged-by-pybers", "22-merge-2x2", removeMerges),
    GoldenBuilder("22b-merged-by-pybers", "22b-merge-2x2-unmerged", mergePairs),
    GoldenBuilder("22c-merged-by-pybers", "22c-merge-overpaints", mergeRange("L3:M3")),
    GoldenBuilder("45-merged-by-pybers", "45-columns-over-255", mergeRange("KI7:KJ7")),
    GoldenBuilder("56-column-added-by-pybers", "56-structure-base",
                  updateStructure(lambda table: table.columnAdd("E"))),
    GoldenBuilder("56-column-removed-by-pybers", "56-structure-base",
                  updateStructure(lambda table: table.columnRemove("E"))),
    GoldenBuilder("56-row-added-by-pybers", "56-structure-base",
                  updateStructure(lambda table: table.rowAdd(3))),
    GoldenBuilder("56-row-removed-by-pybers", "56-structure-base",
                  updateStructure(lambda table: table.rowRemove(8))),
    GoldenBuilder("60-move-cut-pasted-by-pybers", "60-move-base", moveBlock(relative)),
    GoldenBuilder("60-move-dragged-by-pybers", "60-move-base", moveBlock(named)),
    GoldenBuilder("61-cells-filled-by-pybers", "61-move-styles-base",
                  fillBlock("B2:D3", "B2:H7")),
    GoldenBuilder("61-lines-added-beside-no-border-by-pybers", "61-move-styles-base",
                  addLinesBesideNoBorder),
    GoldenBuilder("63-cells-filled-by-pybers", "63d-fill-border-base",
                  fillBlock("B2:D3", "B2:D7")),
    GoldenBuilder("64-cells-copied-named-by-pybers", "60-move-base", copyBlock(named)),
    GoldenBuilder("64-cells-copied-relative-by-pybers", "60-move-base",
                  copyBlock(relative)),
    *(GoldenBuilder(f"66-series-filled-{direction}-by-pybers",
                    "66-series-vertical-base" if direction in ("down", "up")
                    else "66-series-horizontal-base", fillSeriesCases(direction))
      for direction in ("down", "left", "right", "up")),
    GoldenBuilder("67-series-filled-by-pybers", "67-series-rich-base", fillRichSeries),
    GoldenBuilder("68-series-filled-by-pybers", "68-series-kinds-base", fillKindSeries),
)

goldens: tuple[GoldenBuilder, ...] = (
    *createdGoldens,
    *enabledLaterGoldens,
    *(dataclasses.replace(builder, sourceReason=confirmedBeforeCreation)
      for builder in confirmedOnNumbersDocuments),
)


def findBuilder(name: str) -> GoldenBuilder:
    """Return the builder of one golden, named without its extension."""
    return next(builder for builder in goldens if builder.name == name)


__all__ = [
    "GoldenBuilder", "buildGolden", "currencyWrites", "findBuilder", "findFirstTable",
    "findShownText",
    "findGoldenLabel", "formatGoldenLabel", "goldens", "labelRow", "listMeasuredCells",
    "measuredRow", "readMeasuredCells",
]
