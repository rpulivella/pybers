# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Changing a drawable's style through `document.drawableStyleUpdate`, then saving it.

Numbers made every document edited here, since pybers creates no drawable but a table
yet (PYB-271 AC 5). `121f-drawables-grouped` holds `Table 1`, shapes A, E and F on the
sheet, and a group of B, C and D, each by the identifier its file gives it.
"""

from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath

shapeA, group, memberC, shapeE = "#907404", "#907823", "#907817", "#907476"


def openGrouped() -> pybers.Document:
    return pybers.open(findDocumentPath("121f-drawables-grouped"))


def saveAndReopen(document: pybers.Document, tmp_path: Path) -> pybers.Sheet:
    """Return the one sheet of a document after saving it and reading it back."""
    document.save(tmp_path / "updated.numbers")
    return pybers.open(tmp_path / "updated.numbers").sheet()


def testAMovedAndTurnedShapeReadsBackAsSet(tmp_path: Path) -> None:
    document = openGrouped()
    document.drawableStyleUpdate(
        f"Sheet 1::{shapeA}",
        pybers.DrawableStyle(left=Decimal(500), rotate=Decimal(30)),
    )
    style = saveAndReopen(document, tmp_path).drawable(shapeA).drawableStyle
    assert (style.left, style.top, style.rotate) == (
        Decimal(500), Decimal(40), Decimal(30)
    )


def testAVerticalFlipIsWrittenAsAHorizontalFlipTurnedHalfway(tmp_path: Path) -> None:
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
            f"Sheet 1::#{member.members[0].identifier}",
            pybers.DrawableStyle(left=Decimal(100)),
        )


def testAnOpacityFinerThanAWholePercentIsRejectedWithTheNearest() -> None:
    with pytest.raises(pybers.WriteError, match="Give 72%, the nearest it stores"):
        openGrouped().drawableStyleUpdate(
            f"Sheet 1::{shapeA}", pybers.DrawableStyle(opacity=Decimal("0.721"))
        )


def testARejectedUpdateChangesNoDrawable() -> None:
    document = openGrouped()
    with pytest.raises(pybers.WriteError, match="does not write yet"):
        document.drawableStyleUpdate(
            f"Sheet 1::{shapeA}, Sheet 1::{shapeE}",
            pybers.DrawableStyle(left=Decimal(0), opacity=Decimal("0.5")),
        )
    assert document.sheet().drawable(shapeA) == openGrouped().sheet().drawable(shapeA)


def testASelectorReachingCellsIsRejected() -> None:
    with pytest.raises(pybers.SelectionError, match="applies to drawables alone"):
        openGrouped().drawableStyleUpdate(
            "Sheet 1::Table 1::A1", pybers.DrawableStyle(left=Decimal(0))
        )


def testDrawablesOfferingNoPropertyGivenAreRejected() -> None:
    with pytest.raises(pybers.WriteError, match="offering none of the properties"):
        openGrouped().drawableStyleUpdate(
            f"Sheet 1::{group}", pybers.DrawableStyle(opacity=Decimal("0.5"))
        )


def testADrawableTheFileLacksIsRejectedOnSave(tmp_path: Path) -> None:
    document = pybers.parseJsonForm(pybers.formatJsonForm(openGrouped()))
    assert isinstance(document, pybers.Document)
    with pytest.raises(pybers.WriteError, match="creates no drawable but a table yet"):
        document.save(tmp_path / "rebuilt.numbers")
    assert not (tmp_path / "rebuilt.numbers").exists()
