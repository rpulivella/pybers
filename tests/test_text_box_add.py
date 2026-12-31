# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Adding a text box: its archives, its look and text style, its place, and its name."""

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import pybers
from conftest import bundledFont, findDocumentPath, readArchiveBodies, readKnownSize
from pybers import DrawableStyle
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers.drawable import AUTO


def saveAndOpen(document: pybers.Document, tmp_path: Path) -> pybers.Document:
    path = tmp_path / "text-box.numbers"
    document.save(path)
    return pybers.open(path)


def readTextBox(
    path: Path, identifier: int | None
) -> tuple[tswp.ShapeInfoArchive, tswp.StorageArchive]:
    """Return a text box's shape and its text, as its file stores them."""
    assert identifier is not None
    index = ArchiveIndex(readPackage(path))
    info = index.identifierResolve(identifier, tswp.ShapeInfoArchive)
    return info, index.resolve(info.owned_storage, tswp.StorageArchive)


def readTextStyle(drawable: pybers.DrawableOther) -> str:
    assert isinstance(drawable, pybers.DrawableTextBox)
    return drawable.richText.paragraphs[0].paragraphStyle.name


def testAScriptAddsATextBoxAndEditsItBeforeSaving(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    box = document.sheet().textBoxAdd(
        "Lorem ipsum", DrawableStyle(left=Decimal(72), top=Decimal(72))
    )
    document.drawableStyleUpdate(
        f"Sheet 1::#{box.identifier}", DrawableStyle(opacity=Decimal("0.5"))
    )
    (read,) = saveAndOpen(document, tmp_path).sheet().drawables
    assert isinstance(read, pybers.DrawableTextBox)
    style = read.drawableStyle
    assert (read.identifier, read.text) == (box.identifier, "Lorem ipsum")
    assert (style.left, style.top, style.opacity) == (
        Decimal(72), Decimal(72), Decimal("0.5")
    )
    assert style.width is style.height is AUTO


def testATextBoxReadsTheSameBeforeAndAfterItsSave(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().textBoxAdd("Lorem\nipsum", DrawableStyle(width=Decimal(160)))
    read = saveAndOpen(document, tmp_path)
    assert read.sheet().drawables == document.sheet().drawables


def testATextBoxStatesWhatNumbersStatesOnOne(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    box = document.sheet().textBoxAdd("made through scripting", DrawableStyle(
        left=Decimal(400), top=Decimal(40)
    ))
    document.save(tmp_path / "text-box.numbers")
    written, text = readTextBox(tmp_path / "text-box.numbers", box.identifier)
    numbers, numbersText = readTextBox(
        findDocumentPath("126-drawables-in-a-created-document"), 323
    )
    for each in (written, numbers):
        drawable = each.super.super
        natural = each.super.pathsource.bezier_path_source.naturalSize
        # Identifiers differ by document, and Numbers caches the laid-out size.
        for holder, name in (
            (drawable.parent, "identifier"), (drawable.title, "identifier"),
            (drawable.caption, "identifier"), (each.super.style, "identifier"),
            (each.owned_storage, "identifier"),
            (natural, "width"), (natural, "height"),
        ):
            cleared: Any = holder
            setattr(cleared, name, 0)
        each.ClearField("deprecated_storage")
    assert written == numbers
    assert text == numbersText


def testATextBoxTakesTheStyleItsDocumentsPresetTakes(tmp_path: Path) -> None:
    numbers = pybers.open(findDocumentPath("00-baseline"))
    for document, expected in (
        (pybers.create("en_US"), "pybers-prose"), (numbers, "Body"),
    ):
        document.sheets[0].textBoxAdd("Lorem")
        read = saveAndOpen(document, tmp_path).sheets[0].drawables[-1]
        assert readTextStyle(read) == expected


def testATextBoxFollowsItsStyleThroughARename(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().textBoxAdd("Lorem")
    document.paragraphStyleRename("pybers-prose", "Prose")
    assert readTextStyle(document.sheet().drawables[0]) == "Prose"
    assert readTextStyle(saveAndOpen(document, tmp_path).sheet().drawables[0]) == (
        "Prose"
    )


def testATextBoxTakesAStyleAddedInTheSameSave(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.paragraphStyleAdd(
        "Note", pybers.ParagraphStyle(fontSize=Decimal(9)), source="pybers-prose"
    )
    document.sheet().textBoxAdd("Lorem", paragraphStyle="Note")
    assert readTextStyle(saveAndOpen(document, tmp_path).sheet().drawables[0]) == "Note"


def testAnUnsavedTextBoxIsADependentOfItsStyle() -> None:
    document = pybers.create("en_US")
    box = document.sheet().textBoxAdd("Lorem", paragraphStyle="pybers-heading")
    assert box.identifier is not None
    assert document.dependentsFind(pybers.NamedStyleReference(
        pybers.NamedStyleKind.PARAGRAPH, "pybers-heading"
    )) == (pybers.PartDependent(
        pybers.PartDependentKind.DRAWABLE,
        pybers.DrawableReference("Sheet 1", box.identifier),
    ),)


def testDrawablesGivenNoPlaceNeverOverlap(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.paragraphStyleUpdate(
        "pybers-base", pybers.ParagraphStyle(font=bundledFont)
    )
    sheet = document.sheet()
    sheet.textBoxAdd("First\nof two lines")
    sheet.tableAdd("Second", rows=3, cols=2)
    sheet.textBoxAdd("Third")
    read = saveAndOpen(document, tmp_path).sheet()
    first, third = (each.drawableStyle.top for each in read.drawables)
    second = read.drawableStyleComputed(read.tables[0].reference)
    readKnownSize(second.height)
    assert second.top is not None and isinstance(second.height, Decimal)
    assert first is not None and third is not None
    placed = sorted([
        (first, Decimal(40)), (second.top, second.height), (third, Decimal(24)),
    ])
    for (top, height), (following, _) in zip(placed, placed[1:], strict=False):
        assert top + height <= following


def testAFailedSaveLeavesATextBoxUnplacedAndSavesNext(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().textBoxAdd("Lorem")
    before = document.sheet().drawables
    with pytest.raises(pybers.WriteError, match="is not a directory"):
        document.save(tmp_path / "absent" / "text-box.numbers")
    assert document.sheet().drawables == before
    assert len(saveAndOpen(document, tmp_path).sheet().drawables) == 1


def testASecondSaveWritesNoFurtherArchive(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().textBoxAdd("Lorem")
    first, second = tmp_path / "first.numbers", tmp_path / "second.numbers"
    document.save(first)
    document.save(second)
    assert readArchiveBodies(readPackage(second)) == readArchiveBodies(
        readPackage(first)
    )


@pytest.mark.parametrize(("style", "paragraphStyle", "cause"), [
    (DrawableStyle(width=Decimal(0)), None, "Its width cannot be zero"),
    (DrawableStyle(width=Decimal(-5)), None, "cannot be negative"),
    (DrawableStyle(), None, "states no property"),
    (None, "Absent", "is not a named paragraph style"),
])
def testARejectedTextBoxLeavesTheSheetAsItWas(
    style: DrawableStyle | None, paragraphStyle: str | None, cause: str
) -> None:
    sheet = pybers.create("en_US").sheet()
    with pytest.raises(pybers.WriteError, match=cause):
        sheet.textBoxAdd("Lorem", style, paragraphStyle)
    assert sheet.drawables == ()


def testAJsonFormHoldingATextBoxSavesIt(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().textBoxAdd("Lorem", pybers.parseDrawableStyle(
        "left: 10pt; top: 20pt; rotate: 30deg; background: #ffd60aff"
    ))
    saved = saveAndOpen(document, tmp_path)
    rebuilt = pybers.parseJsonForm(pybers.formatJsonForm(saved))
    assert isinstance(rebuilt, pybers.Document)
    assert saveAndOpen(rebuilt, tmp_path).sheet().drawables == saved.sheet().drawables
