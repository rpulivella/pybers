#!/usr/bin/env python3
"""\
Updating and renaming named styles, against 105-named-styles-base and its renames.

UPDATES
2026-11-30  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/30"

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest
from test_named_styles_add import readPresetNames, readStylesheetKeys

import pybers
from conftest import copyDocument
from pybers import CharacterStyle, ParagraphStyle, TextAlign, TypefaceSlant
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex


def openBase(tmp_path: Path) -> tuple[pybers.Document, Path]:
    """Return a working copy of 105, opened, and its path."""
    working = copyDocument("105-named-styles-base", tmp_path)
    return pybers.open(working), working


def findParagraph(document: pybers.Document, name: str) -> pybers.ParagraphStyleNamed:
    """Return the document's named paragraph style with this name."""
    return next(each for each in document.styles.paragraphStyles if each.name == name)


def readArchiveBytes(path: Path, identifier: int) -> bytes:
    """Return one paragraph style archive's message as stored."""
    index = ArchiveIndex(readPackage(path))
    archive = index.identifierResolve(identifier, tswp.ParagraphStyleArchive)
    return archive.SerializeToString(deterministic=True)


def testUpdateChangesWhatItStatesAndKeepsTheRest(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    document.paragraphStyleUpdate(
        "Fixture Para", ParagraphStyle(fontSize=14, textAlign=TextAlign.RIGHT)
    )
    document.save()
    updated = findParagraph(pybers.open(working), "Fixture Para").properties
    assert (updated.fontSize, updated.textAlign, updated.font) == (
        Decimal(14), TextAlign.RIGHT, "HelveticaNeue-Bold",
    )


def testUpdateRewritesTheArchiveEveryUserAlreadySpecifies(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    before = findParagraph(document, "Fixture Para")._identifier
    document.paragraphStyleUpdate("Fixture Para", ParagraphStyle(fontSize=14))
    document.save()
    assert findParagraph(pybers.open(working), "Fixture Para")._identifier == before


def testUpdateStatingANewPropertyCountsOneMore(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    change = document.characterStyleUpdate("Italic", CharacterStyle(fontSize=20))
    assert (change.before._overrideCount, change.after._overrideCount) == (1, 2)
    document.save()
    italic = next(each for each in pybers.open(working).styles.characterStyles
                  if each.name == "Italic")
    assert (italic.properties.fontSlant, italic._overrideCount) == (
        TypefaceSlant.ITALIC, 2,
    )


def testUpdateChangingNothingReportsNoChangeAndWritesNothing(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    body = findParagraph(document, "Body")
    assert body._identifier is not None
    before = readArchiveBytes(working, body._identifier)
    change = document.paragraphStyleUpdate(
        "Body", ParagraphStyle(fontSize=body.properties.fontSize)
    )
    assert not change.changed
    document.save()
    assert readArchiveBytes(working, body._identifier) == before


def testSavedEditsReadBackAsTheModel(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    document.paragraphStyleUpdate("Body", ParagraphStyle(indentLeft=12))
    document.characterStyleRename("Gray", "Muted")
    document.save()
    assert pybers.open(working).styles == document.styles


def testRenameWritesTheNameAloneAsNumbersDoes(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    document.paragraphStyleRename("Body", "Body Renamed")
    document.save()
    assert readStylesheetKeys(working)["text-6-paragraphstyle-Body 1"] == "Body Renamed"
    assert readPresetNames(working)[0][4] == "Body Renamed"


def testRenameOfACharacterStyleKeepsItsPlaceInTheMenu(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    document.characterStyleRename("Fixture Char", "Fixture Char Renamed")
    document.save()
    assert readPresetNames(working)[1][2] == "Fixture Char Renamed"


def testRenameToTheSameNameReportsNoChange(tmp_path: Path) -> None:
    document, _ = openBase(tmp_path)
    assert not document.paragraphStyleRename("Body", "Body").changed


def testRenameToANameTheKindHoldsIsRefused(tmp_path: Path) -> None:
    document, _ = openBase(tmp_path)
    before = document.styles
    with pytest.raises(pybers.WriteError, match="'Title' is taken by another"):
        document.paragraphStyleRename("Body", "Title")
    assert document.styles == before


def testEditingAStyleTheDocumentLacksIsRefusedListingThem() -> None:
    with pytest.raises(pybers.WriteError, match="choices are Default and pybers-base"):
        pybers.create("en_US").paragraphStyleUpdate("Body", ParagraphStyle(fontSize=9))


def testCharacterStyleGivenToAParagraphUpdateIsRefused() -> None:
    with pytest.raises(pybers.WriteError, match="is not a paragraph style"):
        pybers.create("en_US").paragraphStyleUpdate(
            "pybers-base", CharacterStyle(fontSize=9)  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("edit", [
    lambda document: document.paragraphStyleUpdate(
        "Table Title 1", ParagraphStyle(fontSize=9)
    ),
    lambda document: document.paragraphStyleRename("Table Title 1", "Caption 2"),
    lambda document: document.paragraphStyleRemove("Table Title 1"),
    lambda document: document.paragraphStyleAdd(
        "Copy", ParagraphStyle(), source="Table Title 1"
    ),
])
def testNameSeveralStylesCarryIsRefusedWritingNothing(
    tmp_path: Path, edit: Callable[[pybers.Document], object]
) -> None:
    document, _ = openBase(tmp_path)
    before = document.styles
    with pytest.raises(pybers.WriteError, match="is carried by 6 paragraph styles"):
        edit(document)
    assert document.styles == before
