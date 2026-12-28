# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Selecting a sheet's drawables, by type, identifier, depth and condition.

Numbers made every document read here, since pybers creates only tables and text
boxes yet (PYB-271). `121f-drawables-grouped` holds `Table 1`, shapes A, E and their
neighbors on the sheet, and a group of B, C and D. Its identifiers are the file's own,
which no save by pybers or Numbers changes (findings-07-drawables.md).
"""

import pytest

import pybers
from conftest import findDocumentPath

group = 907823


def selectWritten(stem: str, selector: str) -> list[str]:
    """Return what a selector matches in a measurement, each as `show` prints it."""
    return [str(each) for each in pybers.open(findDocumentPath(stem)).select(selector)]


def testATypeSelectsTheSheetsTopLevelBackToFront() -> None:
    assert selectWritten("121f-drawables-grouped", "Sheet 1::@drawable") == [
        "Sheet 1::Table 1", "Sheet 1::#907404", f"Sheet 1::#{group}",
        "Sheet 1::#907476", "Sheet 1::#907494",
    ]


def testAPropertyThatIsOnMatchesByItsPresence() -> None:
    stem = "121m-drawables-locked"
    every = selectWritten(stem, "Sheet 1::@drawable")
    locked = selectWritten(stem, "Sheet 1::@drawable[lock]")
    unlocked = selectWritten(stem, "Sheet 1::@drawable:not([lock])")
    assert locked and unlocked
    assert sorted(locked + unlocked) == sorted(every)


@pytest.mark.parametrize(("selector", "name"), [
    ("Sheet 1::@drawable[lock=yes]", "lock"),
    ("Sheet 1::@drawable[aspect-ratio-lock=no]", "aspect-ratio-lock"),
    ("@paragraph-style::*[listed=no]", "listed"),
])
def testAPropertyMatchedByItsPresenceTakesNoValue(selector: str, name: str) -> None:
    with pytest.raises(pybers.SelectorError) as raised:
        pybers.Selector.parse(selector)
    assert str(raised.value).endswith(
        f"gives `[{name}]` a value. It takes none. Write it as `[{name}]`, or "
        f"`:not([{name}])` for its opposite."
    )


def testAStarSelectsEveryDrawableOnTheTopLevel() -> None:
    stem = "121f-drawables-grouped"
    assert selectWritten(stem, "Sheet 1::*") == selectWritten(
        stem, "Sheet 1::@drawable"
    )
    assert set(selectWritten(stem, "Sheet 1::*")) < set(
        selectWritten(stem, "Sheet 1::**")
    )


def testAStarWithoutATableLeavesTheOtherDrawables() -> None:
    assert selectWritten(
        "121f-drawables-grouped", "Sheet 1::*:not(Table 1)"
    ) == selectWritten("121f-drawables-grouped", "Sheet 1::@drawable")[1:]


def testAStarBeforeCellsReadsTablesAlone() -> None:
    stem = "121f-drawables-grouped"
    assert selectWritten(stem, "Sheet 1::*::A1") == ["Sheet 1::Table 1::A1"]


def testATableSelectedAsADrawableMatchesAsATable() -> None:
    assert pybers.open(findDocumentPath("121f-drawables-grouped")).select(
        "::@table"
    ) == (
        pybers.TableReference(sheet=pybers.SheetReference("Sheet 1"), name="Table 1"),
    )


def testAGroupsIdentifierExtendsThePathToItsMembers() -> None:
    assert selectWritten(
        "121f-drawables-grouped", f"Sheet 1::#{group}::@shape:nth-of-type(2)"
    ) == ["Sheet 1::#907817"]


def testAMemberIsReachedByItsIdentifierFromItsGroup() -> None:
    sheet = pybers.open(findDocumentPath("121f-drawables-grouped")).sheet()
    assert sheet.select("@group::#907817") == (
        pybers.DrawableReference("Sheet 1", 907817),
    )


def testTheTopLevelAloneMatchesWithoutAnyDepth() -> None:
    shapes = selectWritten("121f-drawables-grouped", "Sheet 1::@shape")
    assert "Sheet 1::#907817" not in shapes


def testAnyDepthReachesEveryGroupsMembers() -> None:
    assert selectWritten("121f-drawables-grouped", "Sheet 1::**::@shape") == [
        "Sheet 1::#907404", "Sheet 1::#907476", "Sheet 1::#907494",
        "Sheet 1::#907818", "Sheet 1::#907817", "Sheet 1::#907821",
    ]


def testHasKeepsEachDrawableWhoseTextHoldsAPhrase() -> None:
    assert selectWritten(
        "121f-drawables-grouped", 'Sheet 1::**::@shape:has(:text("SHAPE 4" i))'
    ) == ["Sheet 1::#907821"]


def testTextNarrowsADrawableToASliceOfItsText() -> None:
    assert selectWritten(
        "121-drawables-base", 'Sheet 1::@shape:has(:text("A,")):text("shape")'
    ) == ["Sheet 1::#907404:slice(12:17)"]


def testAShapeIsSelectedByItsLibraryItem() -> None:
    assert selectWritten(
        "122b-shapes-edited",
        "Sheet 1::@shape[shape=star], Sheet 1::@shape[shape=capsule]",
    ) == ["Sheet 1::#907553", "Sheet 1::#908779"]


def testOpacityComparesAsAPercent() -> None:
    assert selectWritten("34-shape", "Sheet 1::**[opacity<100%]") == [
        "Sheet 1::#924010"
    ]


def testOpacityComparesAsANumberAsCssWritesIt() -> None:
    assert selectWritten("34-shape", "Sheet 1::**[opacity<1]") == [
        "Sheet 1::#924010"
    ]


def testALockedDrawableIsSelectedByItsLock() -> None:
    locked = selectWritten("121m-drawables-locked", "Sheet 1::@drawable[lock]")
    assert locked == ["Sheet 1::#907476"]


def testAParagraphStyleSelectsTheDrawablesWhoseTextFollowsIt() -> None:
    labeled = selectWritten(
        "121-drawables-base", "Sheet 1::@shape[paragraph-style=Label]"
    )
    assert labeled == selectWritten("121-drawables-base", "Sheet 1::@shape")
    assert not selectWritten(
        "121-drawables-base", "Sheet 1::@shape[paragraph-style=Title]"
    )


def testAnExclusionRemovesATypeFromEveryDrawable() -> None:
    assert "Sheet 1::Table 1" not in selectWritten(
        "121f-drawables-grouped", "Sheet 1::@drawable:not(@table)"
    )


def testASelectorWithHasPrintsAsItWasWritten() -> None:
    written = 'Sheet 1::@text-box:not(:has(:text("Q3" i)))'
    assert str(pybers.Selector.parse(written)) == written


def testATableNamedWithAHashPrintsEscaped() -> None:
    assert pybers.escapeSelectorName("#1") == "\\#1"


@pytest.mark.parametrize(("selector", "cause"), [
    ("@shape", "places a drawable where a sheet is named"),
    ("Sheet 1::Table 1::@shape", "places a drawable after a table"),
    ("Sheet 1::#123", "'#123' selects no drawable in 'Sheet 1'"),
])
def testADrawableOutOfPlaceOrAbsentIsRejected(selector: str, cause: str) -> None:
    document = pybers.open(findDocumentPath("121f-drawables-grouped"))
    with pytest.raises(pybers.SelectionError, match=cause):
        document.select(selector)


@pytest.mark.parametrize(("selector", "cause"), [
    ("Sheet 1::#12a", "A drawable's identifier is a number"),
    ("Sheet 1::@shap", "is not a drawable's type"),
    ("Sheet 1::@group::B3", "follows a drawable"),
    ('Sheet 1::@shape:has("Q3")', "seeks no `:text\\(\\)`"),
    ("Sheet 1::@shape[opacity=72]", "a percentage from 0% to 100%"),
    ("Sheet 1::@shape[opacity=101%]", "a percentage from 0% to 100%"),
])
def testAMalformedDrawableSelectorIsRejected(selector: str, cause: str) -> None:
    with pytest.raises(pybers.SelectorError, match=cause):
        pybers.Selector.parse(selector)


def testATableHoldsNoDrawable() -> None:
    table = pybers.open(findDocumentPath("121f-drawables-grouped")).table()
    with pytest.raises(pybers.SelectionError, match="A table holds none"):
        table.select("@shape")


def testAnIdentifierReachesAMemberFromTheSheet() -> None:
    assert selectWritten("121f-drawables-grouped", "Sheet 1::#907817") == [
        "Sheet 1::#907817"
    ]


def testASheetLooksUpOneDrawableByItsReference() -> None:
    sheet = pybers.open(findDocumentPath("121f-drawables-grouped")).sheet()
    member = sheet.drawable(pybers.DrawableReference("Sheet 1", 907817))
    assert isinstance(member, pybers.DrawableShape)
    assert member.text.startswith("C,")


def testALookupMatchingSeveralDrawablesIsRejected() -> None:
    sheet = pybers.open(findDocumentPath("121f-drawables-grouped")).sheet()
    with pytest.raises(pybers.SelectionError, match="returns only one drawable"):
        sheet.drawable("@shape")


def testAnImageReadsItsInsertedFileName() -> None:
    images = pybers.open(findDocumentPath("124-images-described")).sheet().drawables
    assert [each.file for each in images if isinstance(each, pybers.DrawableImage)] == [
        "orientation-test.png", "tile-pattern.png",
    ]


def testAnImageGivenNoDescriptionReadsNone() -> None:
    images = pybers.open(findDocumentPath("124-images-described")).sheet().drawables
    assert [
        each.description for each in images if isinstance(each, pybers.DrawableImage)
    ] == ["Orientation test, described by recipe", None]


def testAnImageIsSelectedByItsFileWithoutRegardToCase() -> None:
    assert selectWritten(
        "124-images-described", 'Sheet 1::@image[file="TILE-pattern.png"]'
    ) == ["Sheet 1::#907260"]


def testADescriptionSelectsOnlyTheImageGivenOne() -> None:
    assert selectWritten("124-images-described", "Sheet 1::@image[description]") == [
        "Sheet 1::#907253"
    ]


def testASkippedDrawableIsCalledADrawable() -> None:
    document = pybers.open(findDocumentPath("121-drawables-base"))
    changes = document.cellSet("Sheet 1::@shape:nth-of-type(1)", 1)
    assert [each.reason for each in changes.skipped] == ["is a drawable, not a cell"]
