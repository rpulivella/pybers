# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Where a drawable shows on its sheet, read and set by its edges and its center.

In `121l-drawables-rotated`, D is 120 by 80 points, placed at 820, 40 and rotated 30
degrees, and `121z` is the same document after Numbers doubled it.
"""

import shutil
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import (
    bundledFont,
    findDocumentPath,
    readKnownSize,
    removeGutter,
    runCommand,
)
from pybers import DrawableStyle

rotated, shapeD = "121l-drawables-rotated", "Sheet 1::@shape:nth-of-type(4)"


def openRotated(name: str = rotated) -> pybers.Document:
    return pybers.open(findDocumentPath(name))


def readComputed(document: pybers.Document, selector: str = shapeD) -> DrawableStyle:
    (found,) = document.select(selector)
    assert isinstance(found, pybers.DrawableReference)
    return document.sheets[0].drawableStyleComputed(found)


def readNumbers(style: DrawableStyle, *fields: str) -> list[float]:
    """Return fields that must be known, as numbers to compare."""
    values = [getattr(style, each) for each in fields]
    assert all(isinstance(each, Decimal) for each in values)
    return [float(each) for each in values]


def readRounded(*values: object) -> list[Decimal]:
    return [round(each, 2) for each in values if isinstance(each, Decimal)]


def testARotatedShapeReportsWhereItShows() -> None:
    style = readComputed(openRotated())
    assert readNumbers(style, "left", "width", "centerX", "centerY") == [
        820, 120, 880, 80
    ]
    assert readRounded(
        style.leftEdge, style.topEdge, style.rightEdge, style.bottomEdge
    ) == [Decimal(each) for each in ("808.04", "15.36", "951.96", "144.64")]


@pytest.mark.parametrize(("field", "given"), [
    ("leftEdge", 100), ("rightEdge", 1000), ("centerX", 300),
    ("topEdge", -50), ("bottomEdge", 700), ("centerY", 300),
])
def testAPositionGivenIsThePositionReportedAfterASave(
    field: str, given: int, tmp_path: Path
) -> None:
    document = openRotated()
    before = readComputed(document)
    document.drawableStyleUpdate(
        shapeD, DrawableStyle(**{field: given})  # type: ignore[arg-type]
    )
    document.save(tmp_path / "placed.numbers")
    after = readComputed(pybers.open(tmp_path / "placed.numbers"))
    assert float(getattr(after, field)) == pytest.approx(given, abs=0.001)
    other = "centerY" if field in ("leftEdge", "rightEdge", "centerX") else "centerX"
    assert getattr(after, other) == getattr(before, other)
    assert readNumbers(after, "width", "height", "rotate") == [120, 80, 30]


@pytest.mark.parametrize(
    "field", ["leftEdge", "topEdge", "rightEdge", "bottomEdge", "centerX", "centerY"]
)
def testAReportedPositionGivenBackMovesNothing(field: str) -> None:
    document = openRotated()
    printed = pybers.formatDrawableStyle(
        DrawableStyle(**{field: getattr(readComputed(document), field)})
    )
    assert not document.drawableStyleUpdate(
        shapeD, pybers.parseDrawableStyle(printed)
    ).changed


def testAResizeHoldsTheCornerNumbersHolds() -> None:
    document = openRotated()
    document.drawableStyleUpdate(shapeD, DrawableStyle(width=240, height=160))
    ours, numbers = readComputed(document), readComputed(
        openRotated("121z-drawables-rotated-shape-resized")
    )
    for field in ("left", "top", "leftEdge", "bottomEdge", "centerX"):
        assert float(getattr(ours, field)) == pytest.approx(
            float(getattr(numbers, field)), abs=0.001
        )


def testAResizeHoldsAPositionGivenWithIt() -> None:
    document = openRotated()
    document.drawableStyleUpdate(
        shapeD, DrawableStyle(width=240, height=160, centerX=880, centerY=80)
    )
    style = readComputed(document)
    assert readNumbers(style, "centerX", "centerY", "width") == [880, 80, 240]


def testAPlainResizeKeepsLeftAndTop() -> None:
    document = openRotated()
    document.drawableStyleUpdate(
        "Sheet 1::@shape:nth-of-type(1)", DrawableStyle(width=500)
    )
    style = readComputed(document, "Sheet 1::@shape:nth-of-type(1)")
    assert readNumbers(style, "left", "top", "rightEdge") == [540, 40, 1040]


@pytest.mark.parametrize("name", [
    "121f-drawables-grouped", "121h-drawables-group-rotated",
    "121i-drawables-group-flipped",
    "121x-drawables-group-flipped-rotated-member-deleted",
])
def testAMemberIsPlacedOnItsSheetThroughItsGroup(name: str, tmp_path: Path) -> None:
    document = openRotated(name)
    member = "Sheet 1::@group::@shape:nth-of-type(1)"
    document.drawableStyleUpdate(member, DrawableStyle(centerX=300, centerY=500))
    document.save(tmp_path / "member.numbers")
    style = readComputed(pybers.open(tmp_path / "member.numbers"), member)
    assert readNumbers(style, "centerX", "centerY") == pytest.approx(
        [300, 500], abs=0.01
    )


@pytest.mark.parametrize(("name", "selector", "style", "cause"), [
    (rotated, shapeD, "left: 1pt; left-edge: 2pt", "`left` and `left-edge` together"),
    (rotated, shapeD, "top-edge: 1pt; center-y: 2pt", "since each sets the same axis"),
    ("121h-drawables-group-rotated", "Sheet 1::@group::@shape:nth-of-type(1)",
     "left: 1pt; top-edge: 2pt", "sits in a rotated group"),
    ("125-text-boxes-inserted", "Sheet 1::#907253", "right-edge: 500pt",
     "Its width is automatic, so its `right-edge` is unknown"),
    ("125-text-boxes-inserted", "Sheet 1::#907268", "bottom-edge: 500pt",
     "Its height is automatic, so its `bottom-edge` is unknown"),
])
@pytest.mark.usefixtures("withoutFonts")
def testAPositionThatCannotBeMetIsRejected(
    name: str, selector: str, style: str, cause: str
) -> None:
    with pytest.raises(pybers.WriteError, match=cause):
        openRotated(name).drawableStyleUpdate(
            selector, pybers.parseDrawableStyle(style)
        )


@pytest.mark.usefixtures("withoutFonts")
def testATextBoxReportsOnlyThePositionsItsFileHolds() -> None:
    document = openRotated("125-text-boxes-inserted")
    sized, fixed = (
        readComputed(document, f"Sheet 1::{each}") for each in ("#907253", "#907268")
    )
    assert readNumbers(sized, "leftEdge", "topEdge") == [300, 40]
    assert sized.rightEdge is sized.centerX is pybers.UNDETERMINED
    assert readNumbers(fixed, "rightEdge", "centerX") == [460, 380]
    assert fixed.bottomEdge is fixed.centerY is pybers.UNDETERMINED


def testACroppedImageReportsThePartItShowsAndRotatesAsNumbersRotatesIt(
    tmp_path: Path
) -> None:
    selector = "Sheet 1::#939464"
    document = openRotated("35-image")
    style = readComputed(document, selector)
    assert readRounded(style.width, style.height, style.leftEdge) == [
        Decimal(each) for each in ("293.34", "294.76", "536.62")
    ]
    document.drawableStyleUpdate(selector, DrawableStyle(rotate=30))
    document.save(tmp_path / "rotated.numbers")
    ours, numbers = (
        pybers.open(each).sheets[0].drawable("#939464").drawableStyle
        for each in (
            tmp_path / "rotated.numbers", findDocumentPath("35d-cropped-image-rotated")
        )
    )
    for field in ("left", "top", "width", "height", "rotate"):
        assert float(getattr(ours, field)) == pytest.approx(
            float(getattr(numbers, field)), abs=0.01
        )


def testAChartMovesToWhereNumbersMovesIt(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("70-retirement-template-15-4"))
    document.drawableStyleUpdate(
        "Retirement::@chart", DrawableStyle(leftEdge=100, topEdge=900)
    )
    document.save(tmp_path / "chart.numbers")
    ours, numbers = (
        next(each.drawableStyle for each in
             pybers.open(path).sheet("Retirement").drawables
             if isinstance(each, pybers.DrawableChart))
        for path in (tmp_path / "chart.numbers", findDocumentPath("70d-chart-moved"))
    )
    assert ours == numbers


def setBundledFont(document: pybers.Document) -> None:
    """Set two of the text boxes in a bundled font, one sized to its text."""
    for box in ("#907253", "#907268"):
        document.drawableParagraphStyleUpdate(
            f"Sheet 1::{box}", pybers.ParagraphStyle(font=bundledFont)
        )


def testATextBoxReportsWhereItsTextEnds() -> None:
    document = openRotated("125-text-boxes-inserted")
    setBundledFont(document)
    sized, fixed = (
        readComputed(document, f"Sheet 1::{each}") for each in ("#907253", "#907268")
    )
    readKnownSize(fixed.height)
    left, right, width = readNumbers(sized, "leftEdge", "rightEdge", "width")
    assert right == left + width
    top, bottom, height = readNumbers(fixed, "topEdge", "bottomEdge", "height")
    # Two lines, as `125` labels it, where Numbers stored the height of one.
    assert bottom == top + height and height > Decimal("19.692")


def testATextBoxIsPlacedByItsBottomEdge() -> None:
    document = openRotated("125-text-boxes-inserted")
    setBundledFont(document)
    readKnownSize(readComputed(document, "Sheet 1::#907268").height)
    document.drawableStyleUpdate("Sheet 1::#907268", DrawableStyle(bottomEdge=500))
    moved = readComputed(document, "Sheet 1::#907268")
    assert readNumbers(moved, "bottomEdge") == [500]


def testARangeReportsWhereItShows() -> None:
    document = openRotated()
    document.trackStyleUpdate("Sheet 1::Table 1::1:2", pybers.TrackStyle(height=30))
    table = document.sheet().table("Table 1")
    row, cell = (
        table.rangePositionComputed(each) for each in ("2", "B1")
    )
    width, height = readNumbers(table.drawableStyle, "width", "height")
    (top,) = readNumbers(row, "topEdge")
    assert readNumbers(row, "leftEdge", "rightEdge", "bottomEdge") == pytest.approx(
        [0, width, height], abs=0.0001
    )
    assert readNumbers(cell, "topEdge", "bottomEdge") == [0, top]


def testAScriptPutsARotatedShapeUnderATablesRow(tmp_path: Path) -> None:
    document = openRotated()
    document.trackStyleUpdate("Sheet 1::Table 1::1:2", pybers.TrackStyle(height=30))
    row = document.sheet().table("Table 1").rangePositionComputed("A2:C2")
    document.drawableStyleUpdate(
        shapeD, DrawableStyle(topEdge=row.bottomEdge, centerX=row.centerX)
    )
    document.save(tmp_path / "under.numbers")
    style = readComputed(pybers.open(tmp_path / "under.numbers"))
    assert readRounded(style.topEdge, style.centerX) == readRounded(
        row.bottomEdge, row.centerX
    )


def testACommandPutsARotatedShapeWhereShowSaysARowEnds(tmp_path: Path) -> None:
    path = Path(shutil.copyfile(findDocumentPath(rotated), tmp_path / "under.numbers"))
    runCommand("update", path, "Sheet 1::Table 1::1:2", "--track-style", "height: 30pt")
    shown = removeGutter(runCommand("show", path, "Sheet 1::Table 1::A2:C2").stdout)
    (line,) = (each for each in shown.splitlines() if "style computed" in each)
    bottom = line.partition("bottom-edge: ")[2].partition(";")[0]
    result = runCommand(
        "update", path, shapeD, "--drawable-style", f"top-edge: {bottom}"
    )
    assert result.exit_code == 0
    assert readNumbers(readComputed(pybers.open(path)), "topEdge") == pytest.approx(
        [float(bottom.removesuffix("pt"))], abs=0.001
    )


def testAnEdgeHeldAsADrawablesOwnIsRejectedOnSave(tmp_path: Path) -> None:
    document = openRotated()
    sheet = document.sheet()
    sheet.drawables = tuple(
        pybers.DrawableShape(
            DrawableStyle(left=0, top=0, width=9, height=9, leftEdge=5),
            each.richText, each.shape, identifier=each.identifier,
        ) if isinstance(each, pybers.DrawableShape) else each
        for each in sheet.drawables
    )
    with pytest.raises(pybers.WriteError, match="which a document cannot store"):
        document.save(tmp_path / "held.numbers")
