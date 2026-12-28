# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A group's frame, which Numbers shows as the box around its members.

Each document here is one Numbers saved: `121r` to `121x` deleted D from a group of B,
C and D, whose stored frame then no longer fits, and `121y` grouped a rotated shape.
"""

import math
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath
from pybers import DrawableStyle
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers.drawable.drawables import DrawableGroup, horizontalFlip
from pybers.drawable.geometry import resolveGroupFrame

grouped, group = "121f-drawables-grouped", "Sheet 1::@group"
memberD = "Sheet 1::#907821"


def findGroup(document: pybers.Document) -> DrawableGroup:
    (found,) = (
        each for each in document.sheet().drawables if isinstance(each, DrawableGroup)
    )
    return found


def openWithoutD() -> pybers.Document:
    document = pybers.open(findDocumentPath(grouped))
    document.drawableRemove(memberD)
    return document


def readFrame(document: pybers.Document) -> tuple[object, ...]:
    style = findGroup(document).drawableStyle
    return style.left, style.top, style.width, style.height


def readStoredGroupArchive(path: Path) -> tsd.GroupArchive:
    return ArchiveIndex(readPackage(path)).identifierResolve(907823, tsd.GroupArchive)


def listCenters(held: DrawableGroup) -> list[tuple[float, float]]:
    """Return where each member's center is drawn, its group's flip and rotation."""
    style = held.drawableStyle
    left, top, width, height = (
        float(each) for each in (style.left, style.top, style.width, style.height)
        if isinstance(each, Decimal)
    )
    angle = math.radians(float(style.rotate or 0))
    found = []
    for member in held.drawables:
        frame = member.drawableStyle
        assert isinstance(frame.width, Decimal) and isinstance(frame.height, Decimal)
        assert frame.left is not None and frame.top is not None
        x = float(frame.left + frame.width / 2) - width / 2
        y = float(frame.top + frame.height / 2) - height / 2
        if style.scale is not None and style.scale[0] == -1:
            x = -x
        found.append((
            left + width / 2 + x * math.cos(angle) + y * math.sin(angle),
            top + height / 2 + y * math.cos(angle) - x * math.sin(angle),
        ))
    return found


@pytest.mark.parametrize(("name", "frame"), [
    (grouped, (580, 40, 360, 140)),
    ("121r-drawables-group-member-deleted", (580, 70, 160, 110)),
    ("121s-drawables-group-left-with-one", (580, 70, 120, 80)),
    ("121w-drawables-group-member-deleted-moved", (720, 360, 160, 110)),
])
def testAGroupReadsTheFrameNumbersShows(name: str, frame: tuple[int, ...]) -> None:
    assert readFrame(pybers.open(findDocumentPath(name))) == frame


def testAGroupHoldingARotatedShapeFitsItAsRotated() -> None:
    # The Arrange tab reads 2 by 3.68 inches at 11.22, 0.21.
    frame = readFrame(
        pybers.open(findDocumentPath("121y-drawables-rotated-member-grouped"))
    )
    shown = [round(each / 72, 2) for each in frame if isinstance(each, Decimal)]
    assert shown == [Decimal("11.22"), Decimal("0.21"), 2, Decimal("3.68")]


def testAScriptPlacesAGroupsRightEdgeAfterRemovingAMember(tmp_path: Path) -> None:
    document = openWithoutD()
    style = findGroup(document).drawableStyle
    assert isinstance(style.width, Decimal)
    document.drawableStyleUpdate(
        group, DrawableStyle(left=1000 - style.width, top=200)
    )
    document.save(tmp_path / "placed.numbers")
    for each in (document, pybers.open(tmp_path / "placed.numbers")):
        assert readFrame(each) == (840, 200, 160, 110)
        assert listCenters(findGroup(each)) == [(900, 240), (940, 270)]


def testAMovedGroupIsStoredAsNumbersStoresIt(tmp_path: Path) -> None:
    document = openWithoutD()
    document.drawableStyleUpdate(group, DrawableStyle(left=720, top=360))
    document.save(tmp_path / "moved.numbers")
    written, numbers = (readStoredGroupArchive(each) for each in (
        tmp_path / "moved.numbers",
        findDocumentPath("121w-drawables-group-member-deleted-moved"),
    ))
    assert written.super.geometry == numbers.super.geometry


@pytest.mark.parametrize("name", [
    "121r-drawables-group-member-deleted",
    "121u-drawables-rotated-group-member-deleted",
    "121v-drawables-flipped-group-member-deleted",
    "121x-drawables-group-flipped-rotated-member-deleted",
])
def testFittingAGroupMovesNoMember(name: str) -> None:
    fitted = findGroup(pybers.open(findDocumentPath(name)))
    index = ArchiveIndex(readPackage(findDocumentPath(name)))
    assert fitted.identifier is not None
    geometry = index.identifierResolve(
        fitted.identifier, tsd.GroupArchive
    ).super.geometry
    assert (geometry.size.width, geometry.size.height) == (360, 140)
    # B and C start at 0, 30 and 40, 60 in the frame stored at 580, 40.
    angle = math.radians(geometry.angle)
    flip = -1 if fitted.drawableStyle.scale == horizontalFlip else 1
    for (shownX, shownY), (x, y) in zip(
        listCenters(fitted), ((-120 * flip, 0), (-80 * flip, 30)), strict=True
    ):
        assert shownX == pytest.approx(
            760 + x * math.cos(angle) + y * math.sin(angle), abs=0.01
        )
        assert shownY == pytest.approx(
            110 + y * math.cos(angle) - x * math.sin(angle), abs=0.01
        )
    assert resolveGroupFrame(fitted) is fitted


@pytest.mark.parametrize("name", [
    "121u-drawables-rotated-group-member-deleted",
    "121x-drawables-group-flipped-rotated-member-deleted",
])
def testMovingARotatedGroupMovesItsMembersAsFar(name: str, tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath(name))
    before = findGroup(document)
    assert before.drawableStyle.left is not None
    document.drawableStyleUpdate(
        group, DrawableStyle(left=before.drawableStyle.left + 50)
    )
    document.save(tmp_path / "moved.numbers")
    moved = listCenters(findGroup(pybers.open(tmp_path / "moved.numbers")))
    for (x, y), (wasX, wasY) in zip(moved, listCenters(before), strict=True):
        assert (x, y) == pytest.approx((wasX + 50, wasY), abs=0.01)


def testMovingAMemberRefitsItsGroupAndMovesNoOther(tmp_path: Path) -> None:
    document = openWithoutD()
    (memberB, memberC) = findGroup(document).drawables
    document.drawableStyleUpdate(
        f"Sheet 1::#{memberB.identifier}", DrawableStyle(left=-60)
    )
    document.save(tmp_path / "member.numbers")
    for each in (document, pybers.open(tmp_path / "member.numbers")):
        assert readFrame(each) == (520, 70, 220, 110)
        assert listCenters(findGroup(each)) == [(580, 110), (680, 140)]
    assert memberC.identifier == findGroup(document).drawables[1].identifier


def testAnUntouchedGroupIsNotRewritten(tmp_path: Path) -> None:
    path = findDocumentPath("121x-drawables-group-flipped-rotated-member-deleted")
    document = pybers.open(path)
    document.drawableStyleUpdate(
        "Sheet 1::@shape:nth-of-type(1)", DrawableStyle(left=0)
    )
    document.save(tmp_path / "other.numbers")
    identifier = findGroup(document).identifier
    assert identifier is not None
    before, after = (
        ArchiveIndex(readPackage(each)).archive(identifier).messages[0].data
        for each in (path, tmp_path / "other.numbers")
    )
    assert before == after
