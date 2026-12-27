# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Changing a drawable's style through `document.drawableStyleUpdate`, then saving it.

Numbers made every document edited here, since pybers creates only tables and text
boxes yet. `121f-drawables-grouped` holds `Table 1`, shapes A, E and F on the sheet,
and a group of B, C and D, each by the identifier its file gives it.
"""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from google.protobuf.message import Message

import pybers
from conftest import findDocumentPath
from pybers import DrawableStyle
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import PackageRegistry, readPackage
from pybers._persistence.index import ArchiveIndex

shapeA, group, memberC, shapeE = "#907404", "#907823", "#907817", "#907476"
target = f"Sheet 1::{shapeA}"


def openGrouped() -> pybers.Document:
    return pybers.open(findDocumentPath("121f-drawables-grouped"))


def saveAndReopen(document: pybers.Document, tmp_path: Path) -> pybers.Sheet:
    """Return the one sheet of a document after saving it and reading it back."""
    document.save(tmp_path / "updated.numbers")
    return pybers.open(tmp_path / "updated.numbers").sheet()


def testAMovedAndRotatedShapeReadsBackAsSet(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeA}",
        pybers.DrawableStyle(left=Decimal(500), rotate=Decimal(30)),
    )
    style = saveAndReopen(document, tmp_path).drawable(shapeA).drawableStyle
    assert (style.left, style.top, style.rotate) == (
        Decimal(500), Decimal(40), Decimal(30)
    )


def testAVerticalFlipIsWrittenAsAHorizontalFlipRotatedHalfway(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeE}", pybers.DrawableStyle(scale=(Decimal(1), Decimal(-1)))
    )
    style = saveAndReopen(document, tmp_path).drawable(shapeE).drawableStyle
    assert (style.scale, style.rotate) == ((Decimal(-1), Decimal(1)), Decimal(180))


def testAGroupAndItsMemberChangeTogether(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeA}, Sheet 1::{group}, Sheet 1::{memberC}",
        pybers.DrawableStyle(rotate=Decimal(15)),
    )
    sheet = saveAndReopen(document, tmp_path)
    assert [
        sheet.drawable(each).drawableStyle.rotate for each in (shapeA, group, memberC)
    ] == [Decimal(15)] * 3


def testATableMovesAndReportsTheRotationItLacks(tmp_path: Path) -> None:
    document = openGrouped()
    changes = document.drawableStyleUpdate(
        "Sheet 1::Table 1", pybers.DrawableStyle(left=Decimal(36), rotate=Decimal(15))
    )
    assert [(each.place, each.reason) for each in changes.skipped] == [
        ("Sheet 1::Table 1", "offers no rotate")
    ]
    assert saveAndReopen(document, tmp_path).table().drawableStyle.left == Decimal(36)


def testAnUpdateStatingWhatADrawableShowsChangesNothing() -> None:
    document = openGrouped()
    changes = document.drawableStyleUpdate(
        f"Sheet 1::{shapeE}", pybers.DrawableStyle(left=Decimal(820))
    )
    assert not changes.changed


def testAnUnchangedDrawableKeepsItsArchive(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeA}", pybers.DrawableStyle(left=Decimal(500))
    )
    sheet = saveAndReopen(document, tmp_path)
    assert sheet.drawable(shapeE) == openGrouped().sheet().drawable(shapeE)


def testALockedDrawableRejectsAChangeButItsUnlocking(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("121m-drawables-locked"))
    with pytest.raises(pybers.WriteError, match="is locked"):
        document.drawableStyleUpdate(
            f"Sheet 1::{shapeE}", pybers.DrawableStyle(left=Decimal(0))
        )
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeE}", pybers.DrawableStyle(lock=False)
    )
    unlocked = saveAndReopen(document, tmp_path).drawable(shapeE)
    assert unlocked.drawableStyle.lock is False


def testAMemberOfALockedGroupRejectsAChange() -> None:
    document = pybers.open(findDocumentPath("121k-drawables-group-locked"))
    member = document.sheet().drawables[1]
    assert isinstance(member, pybers.DrawableGroup)
    with pytest.raises(pybers.WriteError, match="sits in a locked group"):
        document.drawableStyleUpdate(
            f"Sheet 1::#{member.drawables[0].identifier}",
            pybers.DrawableStyle(left=Decimal(100)),
        )


def testAnOpacityFinerThanAWholePercentIsRejectedWithTheNearest() -> None:
    with pytest.raises(pybers.WriteError, match="Provide 72%, the nearest valid value"):
        openGrouped().drawableStyleUpdate(
            f"Sheet 1::{shapeA}", pybers.DrawableStyle(opacity=Decimal("0.721"))
        )


def testARejectedUpdateChangesNoDrawable() -> None:
    document = openGrouped()
    with pytest.raises(pybers.WriteError, match="is not supported"):
        document.drawableStyleUpdate(
            f"Sheet 1::{shapeA}, Sheet 1::{shapeE}",
            pybers.parseDrawableStyle(
                "left: 0pt; border: 6pt brush(Chalk2) cap(round) join(miter) #000000ff"
            ),
        )
    assert document.sheet().drawable(shapeA) == openGrouped().sheet().drawable(shapeA)


def testASelectorReachingCellsIsRejected() -> None:
    with pytest.raises(pybers.SelectionError, match="selects no drawable"):
        openGrouped().drawableStyleUpdate(
            "Sheet 1::Table 1::A1", pybers.DrawableStyle(left=Decimal(0))
        )


def testDrawablesOfferingNoPropertyGivenAreRejected() -> None:
    with pytest.raises(pybers.WriteError, match="offers no opacity"):
        openGrouped().drawableStyleUpdate(
            f"Sheet 1::{group}", pybers.DrawableStyle(opacity=Decimal("0.5"))
        )


def testADrawableTheFileLacksIsRejectedOnSave(tmp_path: Path) -> None:
    document = pybers.parseJsonForm(pybers.formatJsonForm(openGrouped()))
    assert isinstance(document, pybers.Document)
    with pytest.raises(pybers.WriteError, match="other than tables and text boxes"):
        document.save(tmp_path / "rebuilt.numbers")
    assert not (tmp_path / "rebuilt.numbers").exists()


look = "opacity: 72%; background: #3a7bd5ff; padding: 10pt; vertical-align: top"


def testAnOpacityAndABoxReadBackAsSet(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeA}", pybers.parseDrawableStyle(look)
    )
    style = saveAndReopen(document, tmp_path).drawable(shapeA).drawableStyle
    wanted = pybers.parseDrawableStyle(look)
    assert (style.opacity, style.background, style.padding, style.verticalAlign) == (
        wanted.opacity, wanted.background, wanted.padding, wanted.verticalAlign
    )


def testAShapeSharingTheEditedStyleKeepsItsOwnLook(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeA}", pybers.parseDrawableStyle(look)
    )
    sheet = saveAndReopen(document, tmp_path)
    assert sheet.drawable(shapeE) == openGrouped().sheet().drawable(shapeE)


def testALaterEditKeepsTheEarlierOnes(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeA}", pybers.parseDrawableStyle(look)
    )
    document.save(tmp_path / "first.numbers")
    later = pybers.open(tmp_path / "first.numbers")
    later.drawableStyleUpdate(
        f"Sheet 1::{shapeA}", pybers.DrawableStyle(opacity=Decimal("0.5"))
    )
    style = saveAndReopen(later, tmp_path).drawable(shapeA).drawableStyle
    assert (style.opacity, style.padding) == (Decimal("0.5"), Decimal(10))


def testAReplacedVariationLeavesTheFileAsNumbersLeavesIt(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("34-shape"))
    document.drawableStyleUpdate(
        "Sheet 1::#924010", pybers.DrawableStyle(opacity=Decimal("0.3"))
    )
    document.save(tmp_path / "changed.numbers")
    replaced = 933401
    for path in (
        tmp_path / "changed.numbers", findDocumentPath("34b-shape-opacity-changed")
    ):
        registry = PackageRegistry(ArchiveIndex(readPackage(path)))
        assert replaced not in registry.index.byIdentifier
        assert replaced not in {
            entry.identifier for component in registry.components.values()
            for entry in component.object_uuid_map_entries
        }


def testAVariationAnotherDrawableUsesSurvivesAnEdit(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("123-lines-inserted"))
    before = {each.identifier: each for each in document.sheet().drawables}
    edited = document.sheet().drawables[1]
    document.drawableStyleUpdate(
        f"Sheet 1::#{edited.identifier}", pybers.DrawableStyle(opacity=Decimal("0.5"))
    )
    sheet = saveAndReopen(document, tmp_path)
    for each in sheet.drawables:
        if each.identifier != edited.identifier:
            assert each == before[each.identifier]


def testSavingAgainCreatesNoFurtherStyle(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeA}", pybers.parseDrawableStyle(look)
    )
    counts = []
    for name in ("first.numbers", "second.numbers"):
        document.save(tmp_path / name)
        counts.append(len(ArchiveIndex(readPackage(tmp_path / name)).byIdentifier))
        document = pybers.open(tmp_path / name)
    assert counts[0] == counts[1]


def testAnImageTakesAnOpacityAndReportsTheBoxItLacks(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("124-images-described"))
    changes = document.drawableStyleUpdate(
        "Sheet 1::#907253", pybers.parseDrawableStyle("opacity: 40%; padding: 4pt")
    )
    assert [each.reason for each in changes.skipped] == ["offers no padding"]
    images = saveAndReopen(document, tmp_path).drawables
    assert [each.drawableStyle.opacity for each in images] == [Decimal("0.4"), 1]


def testASelectorMatchingNothingChangesNothing() -> None:
    changes = openGrouped().drawableStyleUpdate(
        "Sheet 1::@shape[opacity=1%]", pybers.DrawableStyle(left=Decimal(0))
    )
    assert (changes.changes, changes.skipped) == ((), ())


def testACellAmongDrawablesIsReportedAsSkipped() -> None:
    changes = openGrouped().drawableStyleUpdate(
        f"Sheet 1::Table 1::A1, Sheet 1::{shapeA}",
        pybers.DrawableStyle(left=Decimal(0)),
    )
    assert [(each.place, each.reason) for each in changes.skipped] == [
        ("Sheet 1::Table 1::A1", "is not a drawable")
    ]
    assert changes.changed


@pytest.mark.parametrize("value", [72.5, "72pt", True, Decimal("NaN")])
def testALengthThatIsNoFiniteNumberIsRejected(value: object) -> None:
    style = DrawableStyle(width=value)  # type: ignore[arg-type]
    with pytest.raises(pybers.WriteError, match="is not a finite number"):
        openGrouped().drawableStyleUpdate(target, style)


def testATextBoxRejectsAHeightSinceNumbersFitsItToItsText() -> None:
    document = pybers.create("en_US")
    box = document.sheet().textBoxAdd("Lorem")
    with pytest.raises(pybers.WriteError, match="Its height is always automatic"):
        document.drawableStyleUpdate(
            f"Sheet 1::#{box.identifier}", DrawableStyle(height=Decimal(50))
        )


def testANegativePlaceSurvivesASave(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    style = pybers.parseDrawableStyle("left: -20pt; top: -8pt")
    document.sheet().textBoxAdd("Lorem", style)
    document.save(tmp_path / "negative.numbers")
    read = pybers.open(tmp_path / "negative.numbers").sheet().drawables[0].drawableStyle
    assert (read.left, read.top) == (style.left, style.top)


def testAWholeNumberIsALength(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(target, DrawableStyle(left=72, top=-8))
    read = saveAndReopen(document, tmp_path).drawable(shapeA).drawableStyle
    assert (read.left, read.top) == (Decimal(72), Decimal(-8))


laidOut = "125-text-boxes-inserted"


@pytest.mark.parametrize(("given", "shown"), [
    ("width: 90pt", "width: 90pt; text-wrap: wrap"),
    ("width: 90pt; text-wrap: wrap", "width: 90pt; text-wrap: wrap"),
    ("text-wrap: nowrap", "width: auto; text-wrap: nowrap"),
])
def testAnAutomaticTextBoxKeepsItsWidthAndWrapInAgreement(
    tmp_path: Path, given: str, shown: str
) -> None:
    document = pybers.open(findDocumentPath(laidOut))
    before = document.sheet().drawable("#907253").drawableStyle
    document.drawableStyleUpdate("Sheet 1::#907253", pybers.parseDrawableStyle(given))
    style = saveAndReopen(document, tmp_path).drawable("#907253").drawableStyle
    wanted = pybers.parseDrawableStyle(shown)
    assert style.textWrap is wanted.textWrap
    assert style.width == wanted.width
    assert replace(style, width=before.width, textWrap=before.textWrap) == before


@pytest.mark.parametrize("given", ["width: auto", "text-wrap: nowrap"])
def testAFixedTextBoxMadeAutomaticIsStoredAsNumbersStoresOne(
    tmp_path: Path, given: str
) -> None:
    document = pybers.open(findDocumentPath(laidOut))
    document.drawableStyleUpdate("Sheet 1::#907268", pybers.parseDrawableStyle(given))
    style = saveAndReopen(document, tmp_path).drawable("#907268").drawableStyle
    assert (style.width, style.textWrap) == (
        pybers.AUTO, pybers.CellStyleTextWrap.NOWRAP
    )
    index = ArchiveIndex(readPackage(tmp_path / "updated.numbers"))
    geometry = index.identifierResolve(
        907268, tswp.ShapeInfoArchive
    ).super.super.geometry
    assert (geometry.flags, geometry.size.width, geometry.size.height) == (0, 0, 0)


@pytest.mark.parametrize("given", ["width: auto; text-wrap: wrap",
                                   "width: 90pt; text-wrap: nowrap"])
def testAWidthAndAWrapThatDisagreeAreRejected(given: str) -> None:
    document = pybers.open(findDocumentPath(laidOut))
    with pytest.raises(pybers.WriteError, match="text wraps only at a fixed width"):
        document.drawableStyleUpdate(
            "Sheet 1::#907253", pybers.parseDrawableStyle(given)
        )


def testAWrapWithNoWidthIsRejectedOnAnAutomaticTextBox() -> None:
    document = pybers.open(findDocumentPath(laidOut))
    with pytest.raises(pybers.WriteError, match="Provide `width` instead"):
        document.drawableStyleUpdate(
            "Sheet 1::#907253", pybers.parseDrawableStyle("text-wrap: wrap")
        )


def testAShapeRejectsNowrapAndTakesWrapAsNoChange() -> None:
    document = openGrouped()
    with pytest.raises(pybers.WriteError, match="Its text always wraps"):
        document.drawableStyleUpdate(
            target, pybers.parseDrawableStyle("text-wrap: nowrap")
        )
    assert not document.drawableStyleUpdate(
        target, pybers.parseDrawableStyle("text-wrap: wrap")
    ).changed


def testAWrapGivenWithAnotherEditKeepsAShapesGeometryAndPath(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        target, pybers.parseDrawableStyle("text-wrap: wrap; background: #ffd60aff")
    )
    document.save(tmp_path / "wrapped.numbers")
    written, stored = (
        ArchiveIndex(readPackage(path)).identifierResolve(
            907404, tswp.ShapeInfoArchive
        ).super for path in (
            tmp_path / "wrapped.numbers", findDocumentPath("121f-drawables-grouped")
        )
    )
    assert (written.super.geometry, written.pathsource) == (
        stored.super.geometry, stored.pathsource
    )


@pytest.mark.parametrize(("name", "reference"), [
    ("121f-drawables-grouped", shapeA), ("125-text-boxes-inserted", "#907268"),
    ("124-images-described", "#907253"), ("123-lines-inserted", "@line:nth-of-type(2)"),
])
def testABorderIsSetChangedAndHiddenOnOneDrawableAlone(
    tmp_path: Path, name: str, reference: str
) -> None:
    document = pybers.open(findDocumentPath(name))
    before = {each.identifier: each for each in document.sheet().drawables}
    for border in ("2pt dashed #ff0000ff", "5pt solid #0000ffff", "hidden"):
        changes = document.drawableStyleUpdate(
            f"Sheet 1::{reference}", pybers.parseDrawableStyle(f"border: {border}")
        )
        (edited,) = (each.reference for each in changes.changes)
        assert isinstance(edited, pybers.DrawableReference)
        sheet = saveAndReopen(document, tmp_path)
        style = sheet.drawable(edited).drawableStyle
        assert style.border is not None
        assert pybers.formatStroke(style.border) == border
        assert replace(style, border=None) == replace(
            before[edited.identifier].drawableStyle, border=None
        )
        for each in sheet.drawables:
            if each.identifier != edited.identifier:
                assert each == before[each.identifier]
        document = pybers.open(tmp_path / "updated.numbers")


def testAHiddenBorderIsStoredAtTheWidthNumbersStatesOnADrawable(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    box = document.sheet().textBoxAdd(
        "Lorem", pybers.parseDrawableStyle("border: 2pt solid #ff0000ff")
    )
    document.save(tmp_path / "shown.numbers")
    document.drawableStyleUpdate(
        f"Sheet 1::#{box.identifier}", pybers.parseDrawableStyle("border: hidden")
    )
    stroke = saveAndReopen(document, tmp_path).drawables[0].drawableStyle.border
    assert stroke is not None
    assert (stroke.width, stroke.pattern) == (Decimal(1), pybers.StrokeEmpty())


def testSavingABorderTwiceCreatesNoFurtherStyle(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().textBoxAdd(
        "Lorem", pybers.parseDrawableStyle("border: 0.35pt dotted #3a7bd5ff")
    )
    held = []
    for name in ("first.numbers", "second.numbers"):
        document.save(tmp_path / name)
        held.append(set(ArchiveIndex(readPackage(tmp_path / name)).byIdentifier))
    assert held[0] == held[1]


def listNumbers(message: Message) -> list[float]:
    """Return every number a message holds, at any depth, in the order of its fields."""
    found: list[float] = []
    for field, value in message.ListFields():
        for each in value if field.is_repeated else (value,):
            found += listNumbers(each) if isinstance(each, Message) else [float(each)]
    return found


def testAResizedShapeIsStoredAsNumbersStoresIt(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("122-shapes-inserted"))
    document.drawableStyleUpdate("Sheet 1::@shape", DrawableStyle(width=150, height=60))
    document.save(tmp_path / "resized.numbers")
    written, numbers = (ArchiveIndex(readPackage(each)) for each in (
        tmp_path / "resized.numbers", findDocumentPath("122c-shapes-resized")
    ))
    shapes = [
        each for each in document.sheet().drawables
        if isinstance(each, pybers.DrawableShape)
    ]
    assert len(shapes) == 12
    for shape in shapes:
        assert shape.identifier is not None
        ours, theirs = (
            each.identifierResolve(shape.identifier, tswp.ShapeInfoArchive).super
            for each in (written, numbers)
        )
        assert ours.super.geometry == theirs.super.geometry
        assert listNumbers(ours.pathsource) == pytest.approx(
            listNumbers(theirs.pathsource), abs=0.001
        )


def testANewTextBoxSitsBelowARotatedShapeAsDrawn(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("121l-drawables-rotated"))
    document.drawableStyleUpdate(
        "Sheet 1::@shape:nth-of-type(4)", DrawableStyle(top=400, rotate=90)
    )
    document.sheet().textBoxAdd("Lorem")
    added = saveAndReopen(document, tmp_path).drawables[-1].drawableStyle
    # Rotated, the 120 by 80 shape at 400 reaches 500 rather than 480.
    assert added.top is not None and added.top > 500
