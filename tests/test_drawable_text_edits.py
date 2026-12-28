# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Setting and styling the text of a text box and a shape, and what the save writes.

A text box starts in a document pybers created, and a shape in `121-drawables-base`,
since pybers creates no shape. Each edit styles text by the rules a cell's follows.
"""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, readArchiveBodies, removeGutter, runCommand
from pybers import CharacterStyle, DrawableStyle, ParagraphStyle
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex

shape = "Sheet 1::@shape:nth-of-type(1)"
boxes = "Sheet 1::@text-box"


def createBox(text: str = "Lorem ipsum dolor") -> pybers.Document:
    document = pybers.create("en_US")
    document.sheet().textBoxAdd(text, DrawableStyle(left=20, top=20))
    return document


def openShapes() -> pybers.Document:
    return pybers.open(findDocumentPath("121-drawables-base"))


def saveAndOpen(document: pybers.Document, tmp_path: Path) -> pybers.Document:
    path = tmp_path / "text.numbers"
    document.save(path)
    return pybers.open(path)


def readText(document: pybers.Document, position: int = 0) -> pybers.RichText:
    drawable = document.sheet().drawables[position]
    assert isinstance(drawable, pybers.DrawableTextBox | pybers.DrawableShape)
    return drawable.richText


def listSpans(document: pybers.Document) -> list[tuple[str, str | None]]:
    return [
        (span.text, None if span.characterStyle is None else span.characterStyle.name)
        for paragraph in readText(document).paragraphs for span in paragraph.spans
    ]


@pytest.mark.parametrize(("build", "selector", "style"), [
    (createBox, boxes, "pybers-prose"), (openShapes, shape, "Label"),
])
def testNewTextTakesTheStyleOfTheTextItReplaces(
    tmp_path: Path, build: Callable[[], pybers.Document], selector: str, style: str
) -> None:
    document = build()
    changes = document.drawableSet(selector, "Dolor\nsit 😀 amet")
    read = readText(saveAndOpen(document, tmp_path))
    assert changes.changed
    assert read == readText(document)
    assert read.text == "Dolor\nsit 😀 amet"
    assert [each.paragraphStyle.name for each in read.paragraphs] == [style, style]


def testReplacedTextKeepsNoTableCountingTheOld(tmp_path: Path) -> None:
    path = tmp_path / "text.numbers"
    document = openShapes()
    document.drawableSet(shape, "A")
    document.save(path)
    index = ArchiveIndex(readPackage(path))
    identifier = document.sheet().drawables[0].identifier
    assert identifier is not None
    info = index.identifierResolve(identifier, tswp.ShapeInfoArchive)
    storage = index.resolve(info.owned_storage, tswp.StorageArchive)
    assert list(storage.text) == ["A"]
    assert all(
        entry.character_index == 0
        for field, table in storage.ListFields() if field.name.startswith("table_")
        for entry in table.entries
    )


def testASliceTakesACharacterStylePastAnAstralCharacter(tmp_path: Path) -> None:
    document = createBox("😀 ipsum dolor")
    document.drawableCharacterStyleSet(f'{boxes}:text("ipsum")', "pybers-small-caps")
    assert listSpans(saveAndOpen(document, tmp_path)) == [
        ("😀 ", None), ("ipsum", "pybers-small-caps"), (" dolor", None),
    ]


def testAPropertyOverTheWholeTextIsTheParagraphsAndOverASliceTheSpans(
    tmp_path: Path,
) -> None:
    document = createBox()
    document.drawableCharacterStyleUpdate(boxes, CharacterStyle(fontSize=14))
    document.drawableCharacterStyleUpdate(
        f"{boxes}:slice(0:5)", CharacterStyle(fontSize=18)
    )
    read = saveAndOpen(document, tmp_path)
    (paragraph,) = readText(read).paragraphs
    assert paragraph.paragraphStyle.variation == ParagraphStyle(fontSize=14)
    sheet = read.sheet()
    assert [
        sheet.drawableCharacterStyleComputed(f"@text-box:slice({each})").fontSize
        for each in ("0:5", "5:9")
    ] == [Decimal(18), Decimal(14)]


def testAParagraphStyleReachesOnlyTheParagraphItsSliceDoes(tmp_path: Path) -> None:
    document = createBox("Lorem\nipsum")
    document.drawableSet(f'{boxes}:text("Lorem")', paragraphStyle="pybers-heading")
    read = saveAndOpen(document, tmp_path)
    assert [each.paragraphStyle.name for each in readText(read).paragraphs] == [
        "pybers-heading", "pybers-prose",
    ]
    with pytest.raises(pybers.PybersError, match="more than one paragraph style"):
        read.sheet().drawableParagraphStyleComputed("@text-box:slice(0:11)")


def testClearingAPropertyReturnsTheNamedStyles(tmp_path: Path) -> None:
    document = createBox()
    before = readText(document)
    document.drawableParagraphStyleUpdate(boxes, ParagraphStyle(fontSize=18))
    document.drawableParagraphStylePropertyRemove(
        boxes, pybers.ParagraphStyleProperty.FONT_SIZE
    )
    document.drawableCharacterStyleUpdate(
        f"{boxes}:slice(0:5)", CharacterStyle(fontSize=18)
    )
    document.drawableCharacterStylePropertyRemove(
        boxes, pybers.ParagraphStyleProperty.FONT_SIZE
    )
    assert readText(saveAndOpen(document, tmp_path)) == before


def testAnEmptyTextBoxTakesAParagraphStyleAndReportsItsMissingText() -> None:
    document = createBox("")
    assert document.drawableSet(boxes, paragraphStyle="pybers-heading").changed
    assert readText(document).paragraphs[0].paragraphStyle.name == "pybers-heading"
    changes = document.drawableCharacterStyleSet(boxes, "pybers-small-caps")
    assert [each.reason for each in changes.skipped] == ["holds no text"]


@pytest.mark.parametrize("edit", [
    lambda document: document.drawableSet(boxes, "Lorem ipsum dolor"),
    lambda document: document.drawableSet(boxes, paragraphStyle="pybers-prose"),
    lambda document: document.drawableCharacterStyleSet(boxes, None),
    lambda document: document.drawableParagraphStyleUpdate(
        boxes, ParagraphStyle(fontSize=11)),
])
def testSettingWhatTheTextShowsChangesAndWritesNothing(
    tmp_path: Path, edit: Callable[[pybers.Document], pybers.DrawableChanges]
) -> None:
    document = saveAndOpen(createBox(), tmp_path)
    before = readArchiveBodies(readPackage(tmp_path / "text.numbers"))
    assert not edit(document).changed
    saveAndOpen(document, tmp_path)
    assert readArchiveBodies(readPackage(tmp_path / "text.numbers")) == before


def testAnotherShapesTextAndStyleSurviveAnEdit(tmp_path: Path) -> None:
    document = openShapes()
    before = document.sheet().drawables
    document.drawableSet(shape, "Dolor")
    after = saveAndOpen(document, tmp_path).sheet().drawables
    assert after[1:] == before[1:]
    assert after[0].drawableStyle == before[0].drawableStyle


@pytest.mark.parametrize("edit", [
    lambda document: document.drawableSet(boxes, "Dolor"),
    lambda document: document.drawableCharacterStyleSet(boxes, "pybers-small-caps"),
    lambda document: document.drawableParagraphStyleUpdate(
        boxes, ParagraphStyle(fontSize=18)),
])
def testALockedDrawablesTextRejectsEveryEdit(
    edit: Callable[[pybers.Document], object]
) -> None:
    document = createBox()
    document.drawableStyleUpdate(boxes, DrawableStyle(lock=True))
    before = readText(document)
    with pytest.raises(pybers.WriteError) as raised:
        edit(document)
    assert str(raised.value) == (
        "`Sheet 1::#1000` is locked. Unlock it first with `lock: false`. Nothing was "
        "written."
    )
    assert readText(document) == before


@pytest.mark.parametrize(("edit", "cause"), [
    (lambda document: document.drawableSet(boxes),
     "No text or paragraph style was given"),
    (lambda document: document.drawableSet(boxes, 5), "A int is not text"),
    (lambda document: document.drawableSet(boxes, paragraphStyle=None),
     "always follows a named paragraph style"),
    (lambda document: document.drawableSet(boxes, "New", paragraphStyle="Absent"),
     "'Absent' is not a named paragraph style"),
    (lambda document: document.drawableCharacterStyleSet(boxes, "Absent"),
     "'Absent' is not a named character style"),
    (lambda document: document.drawableParagraphStyleUpdate(
        boxes, ParagraphStyle(fontSize=-5)), "must be greater than 0"),
])
def testARejectedTextEditChangesNothing(
    edit: Callable[[pybers.Document], object], cause: str
) -> None:
    document = createBox()
    before = readText(document)
    with pytest.raises(pybers.WriteError, match=cause):
        edit(document)
    assert readText(document) == before


def testACommandSetsAndStylesATextBoxsText(tmp_path: Path) -> None:
    path = tmp_path / "text.numbers"
    createBox().save(path)
    result = runCommand("set", path, boxes, "Dolor sit amet")
    assert 'Paragraph: "Dolor sit amet"' in removeGutter(result.stdout)
    runCommand("set", path, f'{boxes}:text("sit")', "--character-style",
               "pybers-small-caps")
    runCommand("update", path, boxes, "--paragraph-style", "font-size: 14pt")
    read = pybers.open(path)
    assert listSpans(read) == [
        ("Dolor ", None), ("sit", "pybers-small-caps"), (" amet", None),
    ]
    size = read.sheet().drawableParagraphStyleComputed("@text-box").fontSize
    assert size == Decimal(14)
    runCommand("remove", path, boxes, "--paragraph-style-property", "font-size")
    read = pybers.open(path)
    size = read.sheet().drawableParagraphStyleComputed("@text-box").fontSize
    assert size == Decimal(11)


def testACommandSetsACellAndATextBoxTogether(tmp_path: Path) -> None:
    path = tmp_path / "text.numbers"
    document = createBox()
    document.sheet().tableAdd("T", rows=1, cols=1)
    document.save(path)
    result = runCommand("set", path, f"Sheet 1::T::A1, {boxes}", "Both")
    read = pybers.open(path)
    assert (read.table().cell("A1").value, readText(read).text) == ("Both", "Both")
    assert "Skipped" not in result.stderr


def testACommandSkipsWhatATextBoxCannotTake(tmp_path: Path) -> None:
    path = tmp_path / "text.numbers"
    createBox().save(path)
    before = path.read_bytes()
    for arguments, reason in (
        ((boxes, "--cell-style", "padding: 2pt"), "is a drawable, which no option"),
        ((f"{boxes}:slice(0:5)", "New"), "is a slice of a drawable's text"),
    ):
        assert reason in runCommand("set", path, *arguments).stderr
    assert path.read_bytes() == before
