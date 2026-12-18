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
shapesBCD = "Sheet 1::#907422, Sheet 1::#907440, Sheet 1::#907458"


def readLayout(document: pybers.Document) -> list[object]:
    """Return each drawable's type and style, and a group's members beneath it."""
    def readLevel(drawables: tuple[pybers.DrawableOther, ...]) -> list[object]:
        return [
            (type(each).__name__, pybers.formatDrawableStyle(each.drawableStyle),
             readLevel(each.members) if isinstance(each, pybers.DrawableGroup) else [])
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
    (grouped, lambda document: document.groupRemove("Sheet 1::@group"),
     "127a-drawables-ungrouped"),
    ("121h-drawables-group-rotated",
     lambda document: document.groupRemove("Sheet 1::@group"),
     "127b-drawables-rotated-group-ungrouped"),
    ("121i-drawables-group-flipped",
     lambda document: document.groupRemove("Sheet 1::@group"),
     "127c-drawables-flipped-group-ungrouped"),
    (grouped, lambda document: document.sheet().groupAdd(
        "Sheet 1::@group, Sheet 1::#907494"
    ), "127d-drawables-group-nested"),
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
    reopened.groupRemove("Sheet 1::@group")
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


def testUngroupingAShapeIsRejected() -> None:
    document = pybers.open(findDocumentPath(base))
    with pytest.raises(pybers.WriteError) as caught:
        document.groupRemove("Sheet 1::#907404")
    assert str(caught.value) == (
        "`Sheet 1::#907404` is a shape, not a group. Nothing was written."
    )


def testTheCommandGroupsAndUngroups(tmp_path: Path) -> None:
    path = Path(shutil.copyfile(findDocumentPath(base), tmp_path / "b.numbers"))
    added = runCommand("add", path, "Sheet 1::@group", shapesBCD)
    assert added.exit_code == 0, added.output
    assert readLayout(pybers.open(path)) == readLayout(
        pybers.open(findDocumentPath(grouped))
    )
    removed = runCommand("remove", path, "Sheet 1::@group", "--keep-members")
    assert removed.exit_code == 0, removed.output
    assert readLayout(pybers.open(path)) == readLayout(
        pybers.open(findDocumentPath("127a-drawables-ungrouped"))
    )


def testAGroupNeedsMembersOnTheCommandLine(tmp_path: Path) -> None:
    path = Path(shutil.copyfile(findDocumentPath(base), tmp_path / "b.numbers"))
    result = runCommand("add", path, "Sheet 1::@group")
    assert result.exit_code != 0
    assert "A group requires members. Provide them after the selector." in result.output
