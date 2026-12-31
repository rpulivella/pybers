# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The space a paragraph states before and after it, and the box a cell leaves for text.

`141` holds each pair of spaces as Numbers drew them, which `test_row_heights` compares.
"""

from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import bundledFont, readKnownSize, runCommand
from pybers import ParagraphStyle

cell: str = "Sheet 1::Notes::A1"


@pytest.fixture
def document() -> pybers.Document:
    created = pybers.create("en_US")
    created.paragraphStyleUpdate("pybers-base", ParagraphStyle(font=bundledFont))
    table = created.sheet().tableAdd("Notes", 2, 2)
    table.cell("A1").value = "First\nSecond\nThird"
    return created


@pytest.fixture
def path(document: pybers.Document, tmp_path: Path) -> Path:
    document.save(tmp_path / "notes.numbers")
    return tmp_path / "notes.numbers"


def readSpaces(document: pybers.Document) -> list[Decimal | None]:
    style = document.sheet().table("Notes").cellParagraphStyleComputed("A1")
    return [style.spaceBefore, style.spaceAfter]


def readHeight(document: pybers.Document) -> Decimal:
    table = document.sheet().table("Notes")
    return readKnownSize(table.trackStyleComputed("1").height)


def testAScriptSpacesParagraphsAndReopensThem(
    document: pybers.Document, tmp_path: Path
) -> None:
    document.cellParagraphStyleUpdate(cell, ParagraphStyle(spaceBefore=4, spaceAfter=9))
    document.save(tmp_path / "spaced.numbers")
    assert readSpaces(pybers.open(tmp_path / "spaced.numbers")) == [4, 9]


def testRemovingASpaceShowsTheNamedStylesAgain(document: pybers.Document) -> None:
    before = readSpaces(document)
    document.cellParagraphStyleUpdate(cell, ParagraphStyle(spaceAfter=9))
    document.cellParagraphStylePropertyRemove(
        cell, pybers.ParagraphStyleProperty.SPACE_AFTER
    )
    assert readSpaces(document) == before


@pytest.mark.parametrize(("before", "after", "gap"), [
    (0, 12, 12), (12, 0, 12), (20, 20, 20), (8, 30, 30),
])
def testTheLargerSpaceAppliesBetweenParagraphsAndNoneAtTheEnds(
    before: int, after: int, gap: int, document: pybers.Document
) -> None:
    plain = readHeight(document)
    document.cellParagraphStyleUpdate(
        cell, ParagraphStyle(spaceBefore=before, spaceAfter=after)
    )
    assert readHeight(document) == pytest.approx(plain + 2 * gap, abs=Decimal("0.001"))


def testTheCommandSpacesAParagraphAndPrintsWhatPastesBack(path: Path) -> None:
    style = "space-before: 4pt; space-after: 9pt"
    result = runCommand("update", path, cell, "--paragraph-style", style)
    assert result.exit_code == 0, result.output
    assert style in " ".join(result.stdout.split())
    assert readSpaces(pybers.open(path)) == [4, 9]
    again = runCommand("update", path, cell, "--paragraph-style", style)
    assert "Nothing written: already set" in again.stderr
    removed = runCommand(
        "remove", path, cell, "--paragraph-style-property", "space-after"
    )
    assert removed.exit_code == 0, removed.output
    assert readSpaces(pybers.open(path))[1] == 0


def testARightIndentWidensNoAutomaticTextBox(document: pybers.Document) -> None:
    sheet = document.sheet()
    box = sheet.textBoxAdd("Indented", pybers.DrawableStyle(left=0, top=400))
    place = f"#{box.identifier}"
    document.drawableParagraphStyleUpdate(
        f"{sheet.name}::{place}", ParagraphStyle(font=bundledFont)
    )

    def readWidth(style: str) -> Decimal:
        document.drawableParagraphStyleUpdate(
            f"{sheet.name}::{place}", pybers.parseParagraphStyle(style)
        )
        return readKnownSize(sheet.drawableStyleComputed(place).width)

    first = readWidth("indent-first-line: 18pt")
    assert readWidth("indent-first-line: 18pt; indent-right: 24pt") == first
    wider = readWidth("indent-first-line: 28pt")
    assert wider == pytest.approx(first + 10, abs=Decimal("0.001"))


def testACellReportsTheBoxItLeavesForText(document: pybers.Document) -> None:
    document.trackStyleUpdate("Sheet 1::Notes::1", pybers.TrackStyle(height=50))
    document.trackStyleUpdate("Sheet 1::Notes::A", pybers.TrackStyle(width=100))
    document.cellStyleUpdate(cell, pybers.CellStyle(padding=6))
    table = document.sheet().table("Notes")
    frame = table.rangePositionComputed("A1")
    assert [frame.width, frame.height] == [100, 50]
    assert [frame.contentWidth, frame.contentHeight] == [88, 38]
    assert table.rangePositionComputed("A1:B1").contentWidth is None


def testHalfOfEachBorderNarrowsTheBoxForText(document: pybers.Document) -> None:
    document.trackStyleUpdate("Sheet 1::Notes::1", pybers.TrackStyle(height=50))
    table = document.sheet().table("Notes")
    document.cellBordersSet(
        cell, pybers.CellBorderPosition.OUTER_BOTTOM,
        style=pybers.CellBorderStyle.SOLID, width=3,
    )
    frame = table.rangePositionComputed("A1")
    assert frame.contentHeight == 50 - 8 - Decimal("1.5")


def testAMergeLeavesTheBoxOfEveryCellItCovers(document: pybers.Document) -> None:
    table = document.sheet().table("Notes")
    table.mergeAdd("A1:B1")
    assert table.rangePositionComputed("A1").contentWidth == 2 * 72 - 8
