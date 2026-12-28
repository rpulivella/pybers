# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Grouping drawables, ungrouping a group, and resizing one, each as Numbers stores it.

In `121-drawables-base`, A to F are shapes `#907404`, `#907422`, `#907440`, `#907458`,
`#907476` and `#907494`. `121f` groups B, C and D, and each measurement beside it is one
group edit made in Numbers.
"""

import shutil
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, runCommand
from pybers import DrawableStyle

base, grouped = "121-drawables-base", "121f-drawables-grouped"


def moveDrawablesOutside(document: pybers.Document) -> None:
    document.drawablesMove("Sheet 1::@group::@drawable", "Sheet 1")
shapesBCD = "Sheet 1::#907422, Sheet 1::#907440, Sheet 1::#907458"


def readLayout(document: pybers.Document) -> list[object]:
    """Return each drawable's type and style, and a group's members beneath it."""
    def readLevel(drawables: tuple[pybers.DrawableOther, ...]) -> list[object]:
        return [
            (type(each).__name__, pybers.formatDrawableStyle(each.drawableStyle),
             readLevel(each.drawables)
             if isinstance(each, pybers.DrawableGroup) else [])
            for each in drawables
        ]
    return readLevel(document.sheet().drawables)


def readDrawn(document: pybers.Document) -> list[tuple[float, ...]]:
    """Return where each shape in a group shows on the sheet, its center and size."""
    sheet = document.sheet()
    drawn: list[tuple[float, ...]] = []
    for each in document.select("Sheet 1::@group::@shape"):
        assert isinstance(each, pybers.DrawableReference)
        style = sheet.drawableStyleComputed(each)
        values = [
            value for value in (style.centerX, style.centerY, style.width, style.height)
            if isinstance(value, Decimal)
        ]
        assert len(values) == 4
        drawn.append(tuple(round(float(value), 3) for value in values))
    return drawn


@pytest.mark.parametrize(("source", "edit", "measurement"), [
    (base, lambda document: document.sheet().groupAdd(shapesBCD), grouped),
    (grouped, moveDrawablesOutside,
     "127a-drawables-ungrouped"),
    ("121h-drawables-group-rotated",
     moveDrawablesOutside,
     "127b-drawables-rotated-group-ungrouped"),
    ("121i-drawables-group-flipped",
     moveDrawablesOutside,
     "127c-drawables-flipped-group-ungrouped"),
    (grouped, lambda document: document.sheet().groupAdd(
        "Sheet 1::@group, Sheet 1::#907494"
    ), "127d-drawables-group-nested"),
    ("125-text-boxes-inserted", lambda document: document.sheet().groupAdd(
        "Sheet 1::#907253, Sheet 1::#907268"
    ), "127f-drawables-text-boxes-grouped"),
])
def testGroupingAndUngroupingStoreWhatNumbersStores(
    source: str, edit: Callable[[pybers.Document], object], measurement: str,
    tmp_path: Path,
) -> None:
    document = pybers.open(findDocumentPath(source))
    edit(document)
    document.save(tmp_path / "grouped.numbers")
    assert readLayout(pybers.open(tmp_path / "grouped.numbers")) == readLayout(
        pybers.open(findDocumentPath(measurement))
    )


def testAGroupTakesItsFrontmostMembersPlace() -> None:
    document = pybers.open(findDocumentPath(base))
    document.sheet().groupAdd("Sheet 1::#907404, Sheet 1::#907476")
    assert readLayout(document) == readLayout(
        pybers.open(findDocumentPath("121p-drawables-grouped-apart"))
    )


@pytest.mark.parametrize(("source", "width", "measurement"), [
    (grouped, 720, "121j-drawables-group-resized"),
    ("121y-drawables-rotated-member-grouped", 288,
     "127e-drawables-rotated-member-group-resized"),
])
def testAResizedGroupScalesItsMembersAsNumbersDoes(
    source: str, width: int, measurement: str, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath(source))
    document.drawableStyleUpdate("Sheet 1::@group", DrawableStyle(width=width))
    document.save(tmp_path / "resized.numbers")
    assert readDrawn(pybers.open(tmp_path / "resized.numbers")) == readDrawn(
        pybers.open(findDocumentPath(measurement))
    )


def testAMemberKeepsItsReferenceThroughGroupingAndUngrouping(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath(base))
    document.sheet().groupAdd(shapesBCD)
    document.save(tmp_path / "grouped.numbers")
    reopened = pybers.open(tmp_path / "grouped.numbers")
    reopened.drawablesMove("Sheet 1::@group::@drawable", "Sheet 1")
    assert reopened.sheet().drawable("#907440").drawableStyle.left == 620


@pytest.mark.parametrize(("selector", "rejection"), [
    ("Sheet 1::Table 1, Sheet 1::#907404",
     "`Sheet 1::Table 1` is a table, which Numbers does not group."),
    ("Sheet 1::#907404",
     "`Sheet 1::#907404` matches one drawable, and a group needs two or more."),
])
def testASelectionNumbersWouldNotGroupIsRejected(selector: str, rejection: str) -> None:
    document = pybers.open(findDocumentPath(base))
    with pytest.raises(pybers.WriteError) as caught:
        document.sheet().groupAdd(selector)
    assert str(caught.value) == f"{rejection} Nothing was written."


def testALockedDrawableIsNotGrouped() -> None:
    document = pybers.open(findDocumentPath(base))
    document.drawableStyleUpdate("Sheet 1::#907494", DrawableStyle(lock=True))
    with pytest.raises(pybers.WriteError, match="`Sheet 1::#907494` is locked"):
        document.sheet().groupAdd("Sheet 1::#907404, Sheet 1::#907494")


def testMembersOfDifferentGroupsAreNotGrouped() -> None:
    document = pybers.open(findDocumentPath(grouped))
    with pytest.raises(pybers.WriteError) as caught:
        document.sheet().groupAdd("Sheet 1::@group::#907817, Sheet 1::#907404")
    assert "a group's members must all be on the same sheet" in str(caught.value)


def testARotatedAutoSizedTextBoxKeepsItsPlaceWhenGrouped(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("125-text-boxes-inserted"))
    document.drawableStyleUpdate("Sheet 1::#907253", DrawableStyle(rotate=30))
    document.sheet().groupAdd("Sheet 1::#907253, Sheet 1::#907268")
    document.save(tmp_path / "grouped.numbers")
    group = pybers.open(tmp_path / "grouped.numbers").sheet().drawables[0]
    assert isinstance(group, pybers.DrawableGroup)
    left, top = group.drawableStyle.left, group.drawableStyle.top
    assert left is not None and top is not None
    assert [
        (left + (each.drawableStyle.left or 0), top + (each.drawableStyle.top or 0),
         each.drawableStyle.rotate)
        for each in group.drawables
    ] == [
        (Decimal(300), Decimal(40), Decimal(30)),
        (Decimal(300), Decimal(120), Decimal(0)),
    ]


def testMovingIntoAShapeIsRejected() -> None:
    document = pybers.open(findDocumentPath(base))
    with pytest.raises(pybers.WriteError) as caught:
        document.drawablesMove("Sheet 1::#907422", "Sheet 1::#907404")
    assert str(caught.value) == (
        "`Sheet 1::#907404` is neither a sheet nor a group. Nothing was written."
    )


def readPlaces(document: pybers.Document) -> list[float]:
    """Return where each shape's center shows on the sheet, in identifier order."""
    sheet = document.sheet()
    places: dict[int, list[float]] = {}
    for each in document.select("Sheet 1::**::@shape"):
        assert isinstance(each, pybers.DrawableReference)
        style = sheet.drawableStyleComputed(each)
        places[each.identifier] = [
            float(value) for value in (style.centerX, style.centerY)
            if isinstance(value, Decimal)
        ]
    return [value for identifier in sorted(places) for value in places[identifier]]


@pytest.mark.parametrize(("source", "selector", "destination"), [
    (grouped, "Sheet 1::#907494", "Sheet 1::@group"),
    (grouped, "Sheet 1::@group::#907817", "Sheet 1"),
    ("121h-drawables-group-rotated", "Sheet 1::#907494", "Sheet 1::@group"),
    ("121h-drawables-group-rotated", "Sheet 1::@group::#907619", "Sheet 1"),
    ("121i-drawables-group-flipped", "Sheet 1::#907476", "Sheet 1::@group"),
])
def testAMovedDrawableKeepsItsPosition(
    source: str, selector: str, destination: str, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath(source))
    before = readPlaces(document)
    document.drawablesMove(selector, destination)
    document.save(tmp_path / "moved.numbers")
    after = readPlaces(pybers.open(tmp_path / "moved.numbers"))
    assert after == pytest.approx(before, abs=0.01)


def testTheCommandGroupsAndUngroups(tmp_path: Path) -> None:
    path = Path(shutil.copyfile(findDocumentPath(base), tmp_path / "b.numbers"))
    added = runCommand("add", path, "Sheet 1::@group", shapesBCD)
    assert added.exit_code == 0, added.output
    assert readLayout(pybers.open(path)) == readLayout(
        pybers.open(findDocumentPath(grouped))
    )
    removed = runCommand("move", path, "Sheet 1::@group::@drawable", "Sheet 1")
    assert removed.exit_code == 0, removed.output
    assert readLayout(pybers.open(path)) == readLayout(
        pybers.open(findDocumentPath("127a-drawables-ungrouped"))
    )


def testAGroupNeedsMembersOnTheCommandLine(tmp_path: Path) -> None:
    path = Path(shutil.copyfile(findDocumentPath(base), tmp_path / "b.numbers"))
    result = runCommand("add", path, "Sheet 1::@group")
    assert result.exit_code != 0
    assert (
        "A group requires drawables. Provide them after the selector." in result.output
    )
