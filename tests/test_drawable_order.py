# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Reordering a sheet's drawables and a group's members by `z-index`, against Numbers.

`121b` to `121e` each move one shape of `121-drawables-base` with an Arrange button, and
`121g` moves a member within its group, so pybers must leave the same order.
"""

from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath


def listOrder(sheet: pybers.Sheet) -> list[str]:
    """Return a sheet's tables and drawables as references, back to front."""
    return [str(each) for each in sheet.select("@drawable")]


def moveDrawable(document: pybers.Document, selector: str, zIndex: int) -> None:
    document.drawableStyleUpdate(selector, pybers.DrawableStyle(zIndex=zIndex))


def saveAndReopen(document: pybers.Document, tmp_path: Path) -> pybers.Sheet:
    document.save(tmp_path / "ordered.numbers")
    return pybers.open(tmp_path / "ordered.numbers").sheet()


@pytest.mark.parametrize(("measured", "position", "zIndex"), [
    ("121b-drawables-sent-backward", 3, 3),
    ("121c-drawables-brought-forward", 1, 3),
    ("121d-drawables-sent-to-back", 5, 1),
    ("121e-drawables-brought-to-front", 1, 7),
])
def testAZIndexLeavesTheOrderNumbersLeaves(
    measured: str, position: int, zIndex: int, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath("121-drawables-base"))
    moveDrawable(document, f"Sheet 1::@shape:nth-of-type({position})", zIndex)
    wanted = listOrder(pybers.open(findDocumentPath(measured)).sheet())
    assert listOrder(document.sheet()) == wanted
    assert listOrder(saveAndReopen(document, tmp_path)) == wanted


def testAMemberMovesWithinItsGroupAsNumbersMovesIt(tmp_path: Path) -> None:
    def listMembers(sheet: pybers.Sheet) -> list[str]:
        found = sheet.drawables[1]
        assert isinstance(found, pybers.DrawableGroup)
        return [
            each.text[0] for each in found.drawables
            if isinstance(each, pybers.DrawableShape)
        ]

    document = pybers.open(findDocumentPath("121f-drawables-grouped"))
    moveDrawable(document, "Sheet 1::@group::@shape:nth-of-type(2)", 1)
    wanted = listMembers(
        pybers.open(findDocumentPath("121g-drawables-group-reordered")).sheet()
    )
    assert listMembers(saveAndReopen(document, tmp_path)) == wanted


def testReorderedTablesKeepTheirCellsAcrossSaves(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    sheet = document.sheet()
    for name in ("A", "B", "C"):
        sheet.tableAdd(name, 2, 2).cell("A1").value = name
    moveDrawable(document, "Sheet 1::C", 1)
    saveAndReopen(document, tmp_path)
    sheet.tableAdd("D", 2, 2).cell("A1").value = "D"
    sheet.table("B").cell("A1").value = "B again"
    moveDrawable(document, "Sheet 1::D", 2)
    saved = saveAndReopen(document, tmp_path)
    assert [(each.name, each.cell("A1").value) for each in saved.tables] == [
        ("C", "C"), ("D", "D"), ("A", "A"), ("B", "B again"),
    ]


def testANewTableJoinsTheFront() -> None:
    sheet = pybers.open(findDocumentPath("121-drawables-base")).sheet()
    sheet.tableAdd("New", 2, 2)
    assert listOrder(sheet)[-1] == "Sheet 1::New"


def testANewTableKeepsTheOneSideItIsGiven(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("Placed", 2, 2)
    document.drawableStyleUpdate(
        "Sheet 1::Placed", pybers.DrawableStyle(left=Decimal(99))
    )
    style = saveAndReopen(document, tmp_path).table().drawableStyle
    assert (style.left, style.top) == (Decimal(99), Decimal(0))


@pytest.mark.parametrize(("selector", "zIndex", "cause"), [
    ("Sheet 1::@shape:nth-of-type(1)", 8, "Specify z-index 1 to 7 instead"),
    ("Sheet 1::@shape:nth-of-type(1)", 0, "Z-index 1 is the back limit"),
    ("Sheet 1::@shape", 1, "Only one can take z-index 1"),
])
def testAPlaceTheOrderLacksIsRejected(
    selector: str, zIndex: int, cause: str
) -> None:
    document = pybers.open(findDocumentPath("121-drawables-base"))
    before = listOrder(document.sheet())
    with pytest.raises(pybers.WriteError, match=cause):
        moveDrawable(document, selector, zIndex)
    assert listOrder(document.sheet()) == before
