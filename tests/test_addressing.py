# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A1-style addressing: one cell, a rectangle, a list of rectangles.

The round trips here are the point. This format's characteristic failure is a
plausible wrong answer rather than an exception, and an off-by-one in the base-26
conversion or a dropped locking marker both produce a real address that selects the
wrong cell. Parsing what each type emits and comparing is what catches that.
"""

import inspect
from pathlib import Path

import pytest

import pybers
from conftest import allDocuments, openSharedDocument
from pybers.addressing import (
    CellAddress,
    CellRange,
    CellRangeList,
    CellReference,
    ReferenceError,
    toColumnLetter,
    toColumnNumber,
)
from pybers.addressing import reference as referenceModule
from pybers.addressing.reference import (
    firstColumn,
    firstRow,
    lastColumn,
    lastRow,
)
from pybers.table import MergeRange, Table
from pybers.table import cells as tableModule

# Either side of every base-26 boundary this library can reach, plus the two the
# conversion is most likely to get wrong: Z to AA, and ZZ to AAA.
boundaryColumns: list[int] = [1, 25, 26, 27, 28, 51, 52, 53, 701, 702, 703, 704]


def buildSampleTable() -> Table:
    """Return a three-by-three table, built through the public addressing only.

    The size is declared rather than grown into, because a Numbers table has a
    fixed row and column count and touching a far cell does not extend it.
    """
    table = Table(name="Table 1", rowCount=3, colCount=3)
    for address in CellRange.parse("A1:C3"):
        table.cell(address).value = str(address)
    return table


def listSelectedAddresses(table: Table, selector: str) -> list[str]:
    """Return the address of each cell a selector picks from a table."""
    addresses = []
    for each in table.select(selector):
        assert isinstance(each, CellReference)
        addresses.append(str(each.address))
    return addresses


# ── AC 1: one cell, addressed either way and reported both ways ──────────────

def testAReferenceIsBuiltFromAStringOrFromARowAndColumn() -> None:
    assert CellReference.parse("B2") == CellReference(2, 2)
    assert CellReference(2, 2).asReference() == "B2"
    assert CellReference(2, 2).asRowColumn() == (2, 2)


# AC 1.a
@pytest.mark.parametrize("col", boundaryColumns)
def testAColumnSurvivesTheBase26Boundary(col: int) -> None:
    """Z is 26 and AA is 27, so a plain base conversion is off by one here."""
    assert toColumnNumber(toColumnLetter(col)) == col


def testTheBase26BoundaryIsWhereItIsClaimedToBe() -> None:
    """Pin the boundary itself, since the round trip above would survive a
    conversion that was self-consistently wrong in both directions."""
    assert toColumnLetter(1) == "A"
    assert toColumnLetter(26) == "Z"
    assert toColumnLetter(27) == "AA"
    assert toColumnLetter(702) == "ZZ"
    assert toColumnLetter(703) == "AAA"
    assert toColumnNumber("AA") == 27


@pytest.mark.parametrize("path", allDocuments, ids=lambda path: path.stem)
def testEveryAddressInEveryDocumentSurvivesTheRoundTrip(path: Path) -> None:
    """Every cell in every document re-parses to the address it came from."""
    document = openSharedDocument(path)
    for sheet in document.sheets:
        for table in sheet.tables:
            for cell in table.cells.values():
                assert CellAddress.parse(str(cell.address)) == cell.address


# AC 1.b
@pytest.mark.parametrize("row,col", [(0, 1), (1, 0), (0, 0), (-1, 5)])
def testACoordinateBelowOneIsRejectedAtConstruction(row: int, col: int) -> None:
    """The zero-based instinct fails here rather than in every method downstream."""
    with pytest.raises(ReferenceError):
        CellReference(row, col)


# ── AC 2: locking is two independent facts, and it survives ──────────────────

@pytest.mark.parametrize(
    "written,colAbsolute,rowAbsolute",
    [("A1", False, False), ("$A1", True, False), ("A$1", False, True),
     ("$A$1", True, True)],
)
def testEachLockingMarkerParsesToItsOwnAxis(
    written: str, colAbsolute: bool, rowAbsolute: bool
) -> None:
    parsed = CellReference.parse(written)
    assert parsed.colAbsolute is colAbsolute
    assert parsed.rowAbsolute is rowAbsolute
    assert parsed.asReference() == written


def testTheFourLockingsOfOneCellAreFourDifferentReferences() -> None:
    """One flag per reference cannot represent `$A1`, and a formula holds an
    absolute column beside a relative row, so the four are genuinely distinct."""
    written = ["A1", "$A1", "A$1", "$A$1"]
    assert len({CellReference.parse(text) for text in written}) == len(written)
    assert all(
        CellReference.parse(text).asRowColumn() == (1, 1) for text in written
    )


# ── AC 3: a rectangle ────────────────────────────────────────────────────────

def testARangeIsBuiltFromAStringOrFromTwoReferences() -> None:
    assert CellRange.parse("A1:C3") == CellRange(1, 1, 3, 3)
    assert CellRange.fromReferences(
        CellReference(1, 1), CellReference(3, 3)
    ) == CellRange(1, 1, 3, 3)


def testTwoOppositeCornersBoundTheSameRectangleEitherWayRound() -> None:
    """The corners a caller holds are as often bottom-left and top-right."""
    assert CellRange.fromReferences(
        CellReference(3, 1), CellReference(1, 3)
    ) == CellRange(1, 1, 3, 3)


# AC 3.a
def testARangeReportsItsSpansAndWhatItCovers() -> None:
    block = CellRange.parse("B2:D5")
    assert block.rowSpan == 4
    assert block.colSpan == 3
    assert block.covers("B2") is True
    assert block.covers("D5") is True
    assert block.covers("A2") is False
    assert block.covers("B6") is False


# AC 3.b
def testArangeYieldsEveryCellItCoversInRowMajorOrder() -> None:
    walked = [str(address) for address in CellRange.parse("A1:B2")]
    assert walked == ["A1", "B1", "A2", "B2"]


def testARangeRoundTripsThroughItsWrittenForm() -> None:
    for written in ("A1", "A1:C3", "$A$1:$C$3", "B2:D5"):
        assert CellRange.parse(written).asReference() == written


@pytest.mark.parametrize(("written", "table"), [
    ("Q3::B2:D5", "Q3"),
    ("Budget::Q3::B", "Budget::Q3"),
    ("B2:D5", None),
])
def testARangeNamesItsTableAsFarAsItsTextDoes(written: str, table: str | None) -> None:
    found = CellRange.parse(written)
    assert (None if found.table is None else str(found.table)) == table
    assert str(found) == written
    assert CellRange.parse(str(found)) == found


def testARangeNamingATableDiffersFromOneNamingNone() -> None:
    assert CellRange.parse("Q3::B2:D5") != CellRange.parse("B2:D5")


# ── AC 4: unbounded on one axis, and distinguishable ─────────────────────────

def testAWholeColumnAndAWholeRowAreUnboundedOnTheOtherAxis() -> None:
    column = CellRange.parse("A")
    assert column.rowsUnbounded is True
    assert column.colsUnbounded is False
    assert column.rowSpan is None
    assert column.colSpan == 1

    row = CellRange.parse("1")
    assert row.colsUnbounded is True
    assert row.rowsUnbounded is False
    assert row.colSpan is None
    assert row.rowSpan == 1


def testAnUnboundedRangeIsNotABoundedOneOverTheSameCells() -> None:
    """`A` follows the table as it grows and `A1:A3` does not, so a sentinel
    standing in for the missing bound would make two different things compare
    equal."""
    assert CellRange.parse("A") != CellRange.parse("A1:A3")
    assert CellRange.parse("A").start is None


def testAnUnboundedRangeCannotBeWalkedUntilItIsBounded() -> None:
    with pytest.raises(ReferenceError):
        list(CellRange.parse("A"))
    bounded = CellRange.parse("A").resolve(CellRange(1, 1, 3, 3))
    assert [str(address) for address in bounded] == ["A1", "A2", "A3"]


def testASpanOfWholeColumnsOrWholeRowsParsesAndReEmits() -> None:
    for written in ("A", "1", "A:C", "1:3", "$A:$C"):
        assert CellRange.parse(written).asReference() == written


def testARangeUnboundedOnBothAxesIsRejected() -> None:
    with pytest.raises(ReferenceError):
        CellRange(None, None, None, None)


# ── AC 5: several rectangles at once ─────────────────────────────────────────

def testACommaSeparatedListParsesInTheOrderWritten() -> None:
    written = "A1:B2,D4:E5"
    parsed = CellRangeList.parse(written)
    assert len(parsed) == 2
    assert [item.asReference() for item in parsed] == ["A1:B2", "D4:E5"]
    assert parsed.asReference() == written


def testAListKeepsAnOrderThatIsNotSorted() -> None:
    """A multi-range function argument is positional, so re-emitting it sorted
    would change what it says."""
    written = "D4:E5,A1:B2"
    assert CellRangeList.parse(written).asReference() == written


# ── AC 6: a table addresses cells through these types and nothing else ───────

def testATableTakesAnAddressAndNotARowAndColumnPair() -> None:
    """The retired path is gone rather than deprecated: `cellAt` does not exist,
    and `cell` takes one address or its axes by name (PYB-62), so a bare pair is a
    type error at the call site before it is anything at runtime."""
    assert not hasattr(Table, "cellAt")
    parameters = inspect.signature(Table.cell).parameters
    assert list(parameters) == ["self", "address", "row", "col"]
    assert parameters["row"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["col"].kind is inspect.Parameter.KEYWORD_ONLY


def testATableAcceptsBothFormsOfAnAddress() -> None:
    table = buildSampleTable()
    assert table.cell("B2") is table.cell(CellReference(2, 2))


# AC 6.a
def testATableSelectsARangeAsOneRangeNamingIt() -> None:
    table = buildSampleTable()
    assert table.select("A1:B2") == (
        CellRange.parse("Table 1::A1:B2"),
    )


def testAConditionSelectsEachCellARangeCovers() -> None:
    table = buildSampleTable()
    covered = listSelectedAddresses(table, "A1:B2[kind]")
    assert covered == ["A1", "B1", "A2", "B2"]


def testASelectorGivenToATableNamesItsCellsAlone() -> None:
    table = buildSampleTable()
    with pytest.raises(pybers.SelectorError, match="fills at most 1, cells"):
        table.select("Table 1::A1:B1")


def testATableSelectsEveryGroupOfAList() -> None:
    table = buildSampleTable()
    assert [str(each) for each in table.select("A1, C3")] == [
        "Table 1::A1", "Table 1::C3"
    ]


def testAnUnboundedRangeIsBoundedByTheTablesOwnExtent() -> None:
    """A range knows nothing about the table it is used against, so the extent is
    the only thing that can answer what `A` covers."""
    table = buildSampleTable()
    covered = listSelectedAddresses(table, "A[kind]")
    assert covered == ["A1", "A2", "A3"]
    assert listSelectedAddresses(table, "1[kind]") == [
        "A1", "B1", "C1"
    ]


def testARangeReachingPastTheGridIsRejectedByItsOwnName() -> None:
    """The rejection states the range the caller wrote, rather than the first cell
    past the edge, which is an interior address nobody asked for."""
    table = buildSampleTable()
    with pytest.raises(pybers.ReferenceError) as raised:
        table.select("A1:Z99")
    assert str(raised.value).startswith("A1:Z99 reaches outside")


def testATableWithNoDeclaredGridHasNoExtentAndHoldsNoCells() -> None:
    empty = Table(name="Table 1")
    assert empty.extent is None
    assert len(empty.select("*")) == 0
    with pytest.raises(ReferenceError):
        empty.cell("A1")


def testAnExtentIsTheDeclaredGridAndNotWhatTheCellsReach() -> None:
    """Seven of the documents' 74 tables declare more rows or columns than their
    populated cells reach, so a derived extent is a real rectangle that is too
    small and nothing about it looks wrong."""
    table = Table(name="Table 1", rowCount=10, colCount=5)
    table.cell("A1").value = "only this one"
    assert table.extent == CellRange(1, 1, 10, 5)
    assert len(table.select("A[kind]")) == 10


# ── AC 7: a merge carries a range, and covering is unchanged ─────────────────

def testAMergeExpressesItsExtentAsARange() -> None:
    merge = MergeRange(CellRange.parse("A1:B1"))
    assert merge.extent == CellRange(1, 1, 1, 2)
    assert merge.anchor == CellAddress(1, 1)
    assert merge.covers("B1") is True
    assert merge.covers("C1") is False


def testAMergeCannotBeUnbounded() -> None:
    """A merge covers a fixed block, which a whole-column range does not."""
    with pytest.raises(ReferenceError):
        MergeRange(CellRange.parse("A"))


def buildMergedTable() -> Table:
    """Return a one-by-three table whose first two cells are merged."""
    table = Table(name="Table 1", rowCount=1, colCount=3)
    table.mergeRanges.append(MergeRange(CellRange.parse("A1:B1")))
    table.cell("A1").value = "Hello"
    return table


def testACellSwallowedByAMergeIsNotAddressable() -> None:
    """A covered cell has NO record in the tile, so handing back an empty one on
    access files a record the archive never had, and a save would then emit it.
    That is the phantom merge anchor CLAUDE.md lists among the defects this
    project exists to avoid."""
    table = buildMergedTable()
    stored = len(table.cells)
    with pytest.raises(ReferenceError):
        table.cell("B1")
    assert len(table.cells) == stored
    assert table.cell("A1").value == "Hello"


def testARangeAcrossAMergeYieldsItsAnchorOnce() -> None:
    """A merge is one cell, so a range over it returns one cell."""
    table = buildMergedTable()
    assert listSelectedAddresses(table, "A1:C1[kind]") == [
        "A1", "C1"
    ]
    with pytest.raises(pybers.ReferenceError, match="covered by the merge A1:B1"):
        table.select("B1")
    assert table.isAddressable("A1") is True
    assert table.isAddressable("B1") is False


def testMergeFindStillTellsACoveredCellFromAnEmptyOne() -> None:
    table = buildSampleTable()
    table.mergeRanges.append(MergeRange(CellRange.parse("A1:B1")))
    assert table.mergeFind("B1") is not None
    assert table.mergeFind("C2") is None


# ── AC 8: rejections name what was rejected, and one conversion exists ─────────

@pytest.mark.parametrize(
    "written", ["", "1A", "A1:C", "A:1", "$", "A1:B2:C3", "AB!", "A0"]
)
def testAnInvalidAddressIsRejectedByName(written: str) -> None:
    with pytest.raises(ReferenceError) as raised:
        CellRange.parse(written)
    assert written in str(raised.value) or repr(written) in str(raised.value)


def testAnEmptyRangeInAListIsRejected() -> None:
    with pytest.raises(ReferenceError):
        CellRangeList.parse("A1:B2,,D4")


def testThereIsOneConversionBetweenAColumnLetterAndAColumnNumber() -> None:
    """The loose helpers `table.py` carried are retired, so the conversion has one
    home and a base-26 correction lands once."""
    assert pybers.toColumnLetter is referenceModule.toColumnLetter
    assert pybers.toColumnNumber is referenceModule.toColumnNumber
    for name in ("toColumnLetter", "toColumnNumber", "parseReference"):
        assert name not in vars(tableModule)


# ── PYB-67: an address outside a real table is rejected, not converted ────────


@pytest.mark.parametrize(
    ("letters", "column"),
    [("A", 1), ("ZZ", 702), ("AAA", 703), ("ALL", 1000)],
)
def testAColumnLabelInsideTheLimitStillConverts(letters: str, column: int) -> None:
    """The last column a table can hold is `ALL`, and it is not the one rejected."""
    assert toColumnNumber(letters) == column


@pytest.mark.parametrize("letters", ["ALM", "AMJ", "Ledger", "ZZZZ"])
def testAColumnLabelPastTheLimitIsRejectedRatherThanConverted(letters: str) -> None:
    """Every letter is a valid base-26 digit, so a word converts without complaint.

    `Ledger` read as column 144,936,576, which a formula then stored as an offset
    with nothing raising. Found reviewing #67.
    """
    with pytest.raises(ReferenceError, match="Column 1000 is the last column"):
        toColumnNumber(letters)


def testAnAddressPastEitherLimitIsRejectedAtConstruction() -> None:
    """The far end is checked where the near end already was, on both axes."""
    with pytest.raises(ReferenceError, match="Column 1000 is the last column"):
        CellReference(1, 1001)
    with pytest.raises(ReferenceError, match="Row 1000000 is the last row"):
        CellReference(1000001, 1)


def testTheLastAddressATableCanHoldIsStillAccepted() -> None:
    """The bound is inclusive, so the corner cell is an address and not an error."""
    assert CellReference(1000000, 1000).asReference() == "ALL1000000"


def testARangeEndpointPastTheRowLimitIsRejectedNamingWhatWasWritten() -> None:
    """The range parser reports the whole range, as it already does for row zero."""
    with pytest.raises(ReferenceError, match="Row 1000000 is the last row"):
        CellRange.parse("A1:A99999999999")


def testTheTwoColumnConversionsAgreeOnWhichColumnsExist() -> None:
    """A bound on one and not the other leaves them disagreeing above it.

    `toColumnLetter(1001)` produced `ALM`, which `toColumnNumber` then rejected, so the
    pair stopped being inverses exactly where the bound was added.
    """
    with pytest.raises(ReferenceError, match="Column 1000 is the last column"):
        toColumnLetter(lastColumn + 1)
    assert all(
        toColumnNumber(toColumnLetter(col)) == col
        for col in range(firstColumn, lastColumn + 1)
    )


def testARangeBuiltFromAxesIsBoundedLikeOneParsedFromText() -> None:
    """`fromAxes` skips the text, and it is the path `FormulaRange.resolve` takes."""
    with pytest.raises(ReferenceError, match="Row 1000000 is the last row"):
        CellRange.fromAxes(
            ((firstRow, False), (lastRow + 1, False)),
            ((firstColumn, False), (firstColumn, False)),
        )
    with pytest.raises(ReferenceError, match="Column 1000 is the last column"):
        CellRange.fromAxes(
            ((firstRow, False), (firstRow, False)),
            ((firstColumn, False), (lastColumn + 1, False)),
        )
