# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A sheet's drawables read into the model, asserted against measurements labeling them.

Each shape in the `121` measurements holds text stating where it was input, and each
derived measurement records the one change a person made, so every expectation here
is what the label or the change states rather than what the reader produced.
"""

from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath


def readDrawables(stem: str) -> tuple[pybers.DrawableOther, ...]:
    document = pybers.open(findDocumentPath(stem))
    return tuple(each for sheet in document.sheets for each in sheet.drawables)


def testASheetReadsItsDrawablesBackToFrontCountingItsTable() -> None:
    drawables = readDrawables("121-drawables-base")
    assert [each.drawableStyle.zIndex for each in drawables] == [2, 3, 4, 5, 6, 7]
    assert [
        (each.drawableStyle.left, each.drawableStyle.top) for each in drawables
    ] == [
        (Decimal(540), Decimal(40)), (Decimal(580), Decimal(70)),
        (Decimal(620), Decimal(100)), (Decimal(820), Decimal(40)),
        (Decimal(820), Decimal(200)), (Decimal(440), Decimal(180)),
    ]


def testEachDrawableReadsItsSizeInPoints() -> None:
    style = readDrawables("121-drawables-base")[0].drawableStyle
    assert (style.width, style.height) == (Decimal(120), Decimal(80))


@pytest.mark.parametrize(("stem", "counts"), [
    ("33-textbox", {pybers.DrawableTextBox: 15}),
    ("34-shape", {pybers.DrawableShape: 19, pybers.DrawableLine: 14}),
    ("35-image", {pybers.DrawableImage: 13}),
    ("70-retirement-template-15-4", {
        pybers.DrawableTextBox: 3, pybers.DrawableShape: 2, pybers.DrawableChart: 1,
    }),
])
def testEachDrawableReadsAsItsType(stem: str, counts: dict[type, int]) -> None:
    assert Counter(type(each) for each in readDrawables(stem)) == counts


def testALineIsAShapeWhosePathNeverClosesOrAConnectionLine() -> None:
    lines = [
        each for each in readDrawables("34-shape")
        if isinstance(each, pybers.DrawableLine)
    ]
    assert len(lines) == 14


def testATextBoxSizedToItsTextReadsItsWidthAndHeightAsAuto() -> None:
    styles = [each.drawableStyle for each in readDrawables("33-textbox")]
    assert (styles[0].width, styles[0].height) == (pybers.AUTO, pybers.AUTO)
    assert styles[3].width == Decimal("89.47969")
    assert styles[3].height is pybers.AUTO


def testAGroupHoldsItsMembersInOrderEachRelativeToTheGroup() -> None:
    group = readDrawables("121f-drawables-grouped")[1]
    assert isinstance(group, pybers.DrawableGroup)
    assert (group.drawableStyle.left, group.drawableStyle.top) == (
        Decimal(580), Decimal(40)
    )
    assert [
        (each.drawableStyle.left, each.drawableStyle.top, each.drawableStyle.zIndex)
        for each in group.drawables
    ] == [
        (Decimal(0), Decimal(30), 1), (Decimal(40), Decimal(60), 2),
        (Decimal(240), Decimal(0), 3),
    ]


def testAGroupTakesItsFrontmostMembersPlace() -> None:
    drawables = readDrawables("121p-drawables-grouped-apart")
    assert [type(each) for each in drawables].index(pybers.DrawableGroup) == 3
    assert drawables[3].drawableStyle.zIndex == 5


def testARotationRotatesTheFrameAndKeepsItsPosition() -> None:
    style = readDrawables("121l-drawables-rotated")[3].drawableStyle
    assert (style.left, style.top, style.rotate) == (
        Decimal(820), Decimal(40), Decimal(30)
    )


def testAHorizontalFlipReadsAsAScaleOfMinusOne() -> None:
    group = readDrawables("121i-drawables-group-flipped")[1]
    assert group.drawableStyle.scale == (Decimal(-1), Decimal(1))
    assert readDrawables("121-drawables-base")[0].drawableStyle.scale == (
        Decimal(1), Decimal(1)
    )


def testAVerticalFlipReadsAsAHorizontalFlipRotatedHalfway() -> None:
    flipped = {
        each.text.removeprefix("I am a text box and my width is specified and I am "): (
            each.drawableStyle.scale, each.drawableStyle.rotate
        )
        for each in readDrawables("33-textbox")
        if isinstance(each, pybers.DrawableTextBox) and "flipped" in each.text
    }
    horizontal = (Decimal(-1), Decimal(1))
    assert flipped == {
        "flipped horizontally": (horizontal, Decimal(0)),
        "flipped vertically": (horizontal, Decimal(180)),
    }


def testALockReadsOnTheDrawableItLocks() -> None:
    locks = [each.drawableStyle.lock for each in readDrawables("121m-drawables-locked")]
    assert locks == [False, False, False, False, True, False]


def testALockedGroupLeavesItsMembersUnlocked() -> None:
    group = readDrawables("121k-drawables-group-locked")[1]
    assert isinstance(group, pybers.DrawableGroup)
    assert group.drawableStyle.lock is True
    assert {each.drawableStyle.lock for each in group.drawables} == {False}


def testAnArchiveTypePybersDoesNotReadKeepsItsPlaceThroughTheJsonForm() -> None:
    document = pybers.create("en_US")
    document.sheet().drawables = (
        pybers.DrawableUnknown(pybers.DrawableStyle(zIndex=4), archiveType=3007),
    )
    readBack = pybers.parseJsonForm(pybers.formatJsonForm(document))
    assert isinstance(readBack, pybers.Document)
    assert readBack.sheet().drawables == document.sheet().drawables


@pytest.mark.parametrize(("stem", "width"), [
    ("121-drawables-base", Decimal(294)),
    ("121n-drawables-table-resized", Decimal(600)),
    ("121o-drawables-table-dragged", Decimal("511.403132")),
])
def testATableIsAsWideAsItsColumnsNotItsStoredFrame(stem: str, width: Decimal) -> None:
    style = pybers.open(findDocumentPath(stem)).sheet().table().drawableStyle
    assert style.width == width
    assert (style.left, style.top) == (Decimal(0), Decimal(0))


def testATableCountsInTheOrderAmongTheOtherDrawables() -> None:
    sheet = pybers.open(findDocumentPath("121d-drawables-sent-to-back")).sheet()
    assert sheet.table().drawableStyle.zIndex == 2
    assert sheet.drawables[0].drawableStyle.zIndex == 1


def testACreatedTableTakesTheResetSizeAndStacksBelowTheSavedOnes(
    tmp_path: Path,
) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("First", 3, 2)
    document.sheet().tableAdd("Second", 2, 2)
    document.save(tmp_path / "stacked.numbers")
    styles = [
        each.drawableStyle
        for each in pybers.open(tmp_path / "stacked.numbers").sheet().tables
    ]
    assert [(each.top, each.width, each.height, each.zIndex) for each in styles] == [
        (Decimal(0), Decimal(144), Decimal(72), 1),
        (Decimal(96), Decimal(144), Decimal(48), 2),
    ]


def testATablesLineSizesReadBackFromItsJsonForm() -> None:
    document = pybers.open(findDocumentPath("121o-drawables-table-dragged"))
    readBack = pybers.parseJsonForm(pybers.formatJsonForm(document))
    assert isinstance(readBack, pybers.Document)
    table = document.sheet().table()
    assert readBack.sheet().table().drawableStyle == table.drawableStyle


def testAShapeReadsTheOpacityItsStyleStates() -> None:
    opacities = Counter(
        each.drawableStyle.opacity for each in readDrawables("34-shape")
    )
    assert opacities == Counter({Decimal(1): 32, Decimal("0.72"): 1})


def testAShapeReadsItsBoxUnderACellsBoxNames() -> None:
    style = readDrawables("121-drawables-base")[0].drawableStyle
    assert style.background == pybers.Color.parse("#000000ff")
    assert style.padding == Decimal(4)
    assert style.verticalAlign is pybers.CellStyleVerticalAlign.MIDDLE
    assert style.textWrap is pybers.CellStyleTextWrap.WRAP


def testAShapeWithNoBorderReadsAnEmptyStroke() -> None:
    border = readDrawables("121-drawables-base")[0].drawableStyle.border
    assert border is not None
    assert border.pattern == pybers.StrokeEmpty()


def testATextBoxWrapsOnlyOnceItHasAWidth() -> None:
    styles = [each.drawableStyle for each in readDrawables("33-textbox")]
    assert styles[0].textWrap is pybers.CellStyleTextWrap.NOWRAP
    assert styles[3].textWrap is pybers.CellStyleTextWrap.WRAP
    assert styles[0].background == pybers.FillNone()


def testAnImageReadsItsOpacityAndBorderAndNoBox() -> None:
    style = readDrawables("35-image")[0].drawableStyle
    assert style.opacity == Decimal(1)
    assert (style.background, style.padding, style.textWrap) == (None, None, None)


def testATextBoxReadsItsTextAsARichCellDoes() -> None:
    textBox = readDrawables("33-textbox")[1]
    assert isinstance(textBox, pybers.DrawableTextBox)
    assert textBox.text == "I am a text box with negative position and no size"
    assert textBox.richText.text == textBox.text


def testAShapeReadsTheTextItHolds() -> None:
    shape = readDrawables("121-drawables-base")[0]
    assert isinstance(shape, pybers.DrawableShape)
    assert shape.text == "A, input as shape 1 at 540,40, 120 by 80"


def testATextBoxDependsOnItsStyleByItsReference() -> None:
    document = pybers.open(findDocumentPath("33-textbox"))
    dependents = document.dependentsFind(
        pybers.NamedStyleReference(pybers.NamedStyleKind.PARAGRAPH, "Body")
    )
    first = document.sheet().drawables[0].identifier
    assert first is not None
    assert pybers.PartDependent(
        pybers.PartDependentKind.DRAWABLE, pybers.DrawableReference("Sheet 1", first)
    ) in dependents


def testASheetsHeadersAndFootersDependOnTheirStyleAsTheSheets(
    tmp_path: Path,
) -> None:
    document = pybers.create("en_US")
    document.save(tmp_path / "created.numbers")
    reopened = pybers.open(tmp_path / "created.numbers")
    dependents = reopened.dependentsFind(
        pybers.NamedStyleReference(pybers.NamedStyleKind.PARAGRAPH, "pybers-base")
    )
    shown = [each.text for each in pybers.formatPartDependents(dependents)]
    assert "a header or footer of Sheet 1" in shown
    assert not any("text box" in each for each in shown)


def testALineReadsItsArrowheadsAsMarkersAndNoBox() -> None:
    styles = [each.drawableStyle for each in readDrawables("123-lines-inserted")]
    assert [(each.markerStart, each.markerEnd) for each in styles[:3]] == [
        (None, None), ("none", "simple-arrow"), ("simple-arrow", "simple-arrow"),
    ]
    assert {(each.background, each.padding, each.textWrap) for each in styles} == {
        (None, None, None)
    }


@pytest.mark.parametrize(("stem", "counts"), [
    ("122-shapes-inserted", {pybers.DrawableShape: 12}),
    ("123-lines-inserted", {pybers.DrawableLine: 6}),
])
def testEveryShapeAndLineNumbersInsertsReadsAsItsType(
    stem: str, counts: dict[type, int]
) -> None:
    assert Counter(type(each) for each in readDrawables(stem)) == counts


def testEachShapeReadsAsTheLibraryItemNumbersInserted() -> None:
    shapes = [
        each.shape.value for each in readDrawables("122-shapes-inserted")
        if isinstance(each, pybers.DrawableShape)
    ]
    assert shapes == [
        "rectangle", "rounded-rectangle", "oval", "triangle", "right-triangle", "arrow",
        "double-arrow", "diamond", "quote-bubble", "callout", "polygon", "star",
    ]


def testAShapeAPersonEditedReadsAsCustom() -> None:
    shapes = [
        each.shape for each in readDrawables("43-stroke-dashes")
        if isinstance(each, pybers.DrawableShape)
    ]
    assert set(shapes) == {pybers.DrawableShapeType.CUSTOM}


def testAShapeKeepsItsTypeWhenItsHandlesChangeIt() -> None:
    shapes = [
        each.shape.value for each in readDrawables("122b-shapes-edited")
        if isinstance(each, pybers.DrawableShape)
    ]
    assert shapes == [
        "rectangle", "rounded-rectangle", "oval", "triangle", "right-triangle", "arrow",
        "double-arrow", "diamond", "quote-bubble", "callout", "polygon", "star",
        "parallelogram", "capsule",
    ]


def testEveryPrintedDrawableStyleReadsBackUnchanged() -> None:
    for stem in ("34-shape", "43-stroke-dashes", "121l-drawables-rotated", "35-image"):
        for each in readDrawables(stem):
            printed = pybers.formatDrawableStyle(each.drawableStyle)
            assert pybers.formatDrawableStyle(
                pybers.parseDrawableStyle(printed)
            ) == printed


def testADrawableStyleReadsEachFrameAndFlagDeclaration() -> None:
    style = pybers.parseDrawableStyle(
        "left: -12pt; top: 72pt; width: auto; rotate: 15deg; scale: 1 -1; "
        "z-index: 2; opacity: 72%; lock: true; aspect-ratio-lock: false"
    )
    assert style == pybers.DrawableStyle(
        left=Decimal(-12), top=Decimal(72), width=pybers.AUTO, rotate=Decimal(15),
        scale=(Decimal(1), Decimal(-1)), zIndex=2, opacity=Decimal("0.72"), lock=True,
        aspectRatioLock=False,
    )


@pytest.mark.parametrize("opacity", ["0.72", "72%", ".72"])
def testAnOpacityReadsAsANumberOrAPercentage(opacity: str) -> None:
    style = pybers.parseDrawableStyle(f"opacity: {opacity}")
    assert style.opacity == Decimal("0.72")


def testABoxPropertyReadsAsACellStyleDoes() -> None:
    declarations = "background: #3a7bd5ff; padding: 6pt; vertical-align: middle"
    box = pybers.parseCellStyle(declarations)
    assert box is not None
    style = pybers.parseDrawableStyle(declarations)
    assert (style.background, style.padding, style.verticalAlign) == (
        box.background, box.padding, box.verticalAlign
    )


@pytest.mark.parametrize(("text", "cause"), [
    ("rotate: 15", "is not an angle in degrees"),
    ("opacity: half", "is not a number from 0 to 1 or a percentage"),
    ("opacity: %", "is not a number from 0 to 1 or a percentage"),
    ("z-index: first", "is not a whole number"),
    ("lock: maybe", "is not a lock value"),
    ("left: auto", "is not a length in points"),
    ("colour: red", "is not a drawable style property"),
    ("left: 1pt; left: 2pt", "is stated twice"),
])
def testAMalformedDrawableStyleIsRejected(text: str, cause: str) -> None:
    with pytest.raises(pybers.PybersError, match=cause):
        pybers.parseDrawableStyle(text)


def testNumbersStoresATextBoxInsertedInACreatedDocumentAsOne() -> None:
    assert [each.drawableType.value for each in readDrawables(
        "126-drawables-in-a-created-document"
    )] == ["text-box", "text-box", "shape", "line"]


def testABooleanIsTrueOrFalseAndNoOtherWord() -> None:
    assert [pybers.formatBoolean(each) for each in (True, False)] == ["true", "false"]
    assert pybers.parseDrawableStyle("lock: true").lock is True
    assert pybers.parseDrawableStyle("lock: false").lock is False
    with pytest.raises(pybers.PybersError, match="The choices are true and false"):
        pybers.parseDrawableStyle("lock: yes")
