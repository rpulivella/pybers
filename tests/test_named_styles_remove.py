# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Removing named styles, checked against Numbers' own deletes in 105e to 105i.
"""

import dataclasses
from pathlib import Path

import pytest
from test_named_styles_add import readPresetNames, readStylesheetKeys

import pybers
from conftest import copyDocument, findDocumentPath
from pybers._generated import TSSArchives_pb2 as tss
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.cells import findSlotValue, paragraphStyleSlot
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.style._read import readParagraphStyle
from pybers.table._read import iterateCellRecords


def openBase(tmp_path: Path, stem: str = "105-named-styles-base") -> tuple[
    pybers.Document, Path
]:
    """Return a working copy of a measurement, opened, and its path."""
    working = copyDocument(stem, tmp_path)
    return pybers.open(working), working


def readCellStyleNames(path: Path) -> dict[str, tuple[str, bool]]:
    """Return each cell's paragraph style in the first table, and whether a variation.

    A variation reports the name of the named style it varies.
    """
    index = ArchiveIndex(readPackage(path))
    modelType = findArchiveTypeId(tst.TableModelArchive)
    model = next(
        index.identifierResolve(identifier, tst.TableModelArchive)
        for identifier, archive in index.byIdentifier.items()
        if readArchiveTypeId(archive) == modelType
    )
    entries = index.resolve(model.base_data_store.styleTable, tst.TableDataList)
    styles = {int(each.key): int(each.reference.identifier) for each in entries.entries}
    named: dict[str, tuple[str, bool]] = {}
    for address, record in iterateCellRecords(index, model, None):
        key = findSlotValue(record, paragraphStyleSlot)
        if key is None or key not in styles:
            continue
        style = index.identifierResolve(styles[key], tswp.ParagraphStyleArchive)
        variation = style.super.is_variation
        if variation:
            style = index.identifierResolve(
                style.super.parent.identifier, tswp.ParagraphStyleArchive
            )
        named[str(address)] = (style.super.name, variation)
    return named


def readStylesheetIdentifiers(path: Path) -> list[int]:
    """Return each identifier the stylesheet lists, including any left dangling."""
    index = ArchiveIndex(readPackage(path))
    stylesheet = index.resolve(findRoot(index).stylesheet, tss.StylesheetArchive)
    return [int(each.identifier) for each in stylesheet.styles]


def testUnusedParagraphStyleLeavesWhatNumbersLeaves(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    removed = document.paragraphStyleRemove("Unused Para")
    document.save()
    assert "text-1-paragraphstyle" not in readStylesheetKeys(working)
    assert "Unused Para" not in readPresetNames(working)[0]
    assert removed._identifier in readStylesheetIdentifiers(working)
    with pytest.raises(pybers.ReadError):
        ArchiveIndex(readPackage(working)).archive(removed._identifier or 0)


def testUnusedCharacterStyleLeavesItsMenu(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    document.characterStyleRemove("Unused Char")
    document.save()
    assert "Unused Char" not in readPresetNames(working)[1]


def testUsedParagraphStyleIsRejectedNamingTheCell(tmp_path: Path) -> None:
    document, _ = openBase(tmp_path)
    before = document.styles
    with pytest.raises(pybers.WriteError, match="used by Sheet 1::Table 1::B1"):
        document.paragraphStyleRemove("Fixture Para")
    assert document.styles == before


def testUsedCharacterStyleIsRejectedNamingTheRunOfText(tmp_path: Path) -> None:
    document, _ = openBase(tmp_path)
    with pytest.raises(pybers.WriteError, match="span of text in Sheet 1::Table 1::C1"):
        document.characterStyleRemove("Fixture Char")


def testCellUsingTheStyleNamesItsReplacementAsNumbersDoes(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    document.paragraphStyleRemove("Fixture Para", replacement="Body")
    document.save()
    numbers = readCellStyleNames(findDocumentPath("105g-delete-used-para"))
    assert readCellStyleNames(working)["B1"] == numbers["B1"] == ("Body", False)


def testVariationOfTheStyleBecomesOneOfItsReplacement(tmp_path: Path) -> None:
    document, working = openBase(tmp_path, "32-named-styles")
    cell, (name, _) = next(
        (cell, named) for cell, named in readCellStyleNames(working).items()
        if named[1] and named[0] != "Title"
    )
    document.paragraphStyleRemove(name, replacement="Title")
    document.save()
    assert readCellStyleNames(working)[cell] == ("Title", True)


def testRemovedStylesReadBackAsTheModel(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    document.paragraphStyleRemove("Fixture Para", replacement="Body")
    document.characterStyleRemove("Fixture Char", replacement="Gray")
    document.save()
    assert pybers.open(working).styles == document.styles


def testStyleCreatedAndRemovedBeforeASaveIsNeverWritten(tmp_path: Path) -> None:
    document, working = openBase(tmp_path)
    document.characterStyleAdd("Passing", pybers.CharacterStyle(fontSize=9))
    document.characterStyleRemove("Passing")
    document.save()
    assert "Passing" not in [each.name for each in pybers.open(working)
                             .styles.characterStyles]


def testReplacementTheKindLacksIsRejectedListingThem(tmp_path: Path) -> None:
    document, _ = openBase(tmp_path)
    with pytest.raises(pybers.WriteError, match="'Nope' is not a paragraph"):
        document.paragraphStyleRemove("Fixture Para", replacement="Nope")


def testStyleCannotReplaceItself(tmp_path: Path) -> None:
    document, _ = openBase(tmp_path)
    with pytest.raises(pybers.WriteError, match="cannot replace itself"):
        document.paragraphStyleRemove("Body", replacement="Body")


def testThemeStyleOfADocumentNeverSavedIsRejected() -> None:
    with pytest.raises(pybers.WriteError, match="Save the document"):
        pybers.create("en_US").paragraphStyleRemove(
            "pybers-base", replacement="Default"
        )


def testPybersBaseUsedByATableIsRejectedNamingIt(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("Prices", rows=2, cols=2)
    document.save(tmp_path / "created.numbers")
    reopened = pybers.open(tmp_path / "created.numbers")
    with pytest.raises(pybers.WriteError, match=", Sheet 1::Prices and "):
        reopened.paragraphStyleRemove("pybers-base")


def testPartPybersDoesNotDescribeIsCountedAsAnotherPart(tmp_path: Path) -> None:
    document, _ = openBase(tmp_path, "00-baseline")
    with pytest.raises(pybers.WriteError, match="another part of the document"):
        document.paragraphStyleRemove("Label")


def testAStyleAPresetTakesIsRejectedNamingThePreset(tmp_path: Path) -> None:
    document, _ = openBase(tmp_path, "00-baseline")
    with pytest.raises(pybers.WriteError, match="the theme's text box preset"):
        document.paragraphStyleRemove("Body")


def testCellVariationReadsAsTheStyleTypeStatingOnlyItsOverride() -> None:
    measured = findDocumentPath("105i-delete-used-para-with-override")
    index = ArchiveIndex(readPackage(measured))
    variations = [
        index.identifierResolve(identifier, tswp.ParagraphStyleArchive)
        for identifier, archive in index.byIdentifier.items()
        if readArchiveTypeId(archive) == findArchiveTypeId(tswp.ParagraphStyleArchive)
        and index.identifierResolve(identifier, tswp.ParagraphStyleArchive)
        .super.is_variation
    ]
    red = [readParagraphStyle(each, lambda _: None) for each in variations
           if each.override_count == 1]
    assert [each.textColor is not None for each in red] == [True]
    assert dataclasses.replace(red[0], textColor=None) == pybers.ParagraphStyle()
