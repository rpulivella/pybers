# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Writing a cell's rich text: a storage built from nothing rereads unchanged."""

from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, listStyledSpans
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.types import archiveTypes, readArchiveTypeId


@pytest.mark.parametrize("stem", [
    "117b-rich-text-styled", "117c-rich-text-styles-chosen",
    "118b-rich-text-collapsed", "32-named-styles", "03-text-multiline",
])
def testRichTextBuiltFromItsJsonFormReadsBackAfterASave(
    stem: str, tmp_path: Path
) -> None:
    source = pybers.open(findDocumentPath(stem))
    built = pybers.parseJsonForm(pybers.formatJsonForm(source))
    assert isinstance(built, pybers.Document)
    saved = tmp_path / f"{stem}.numbers"
    built.save(saved)
    written = pybers.open(saved)
    assert [
        cell.richText for sheet in written.sheets for table in sheet.tables
        for cell in table.cells.values()
    ] == [
        cell.richText for sheet in source.sheets for table in sheet.tables
        for cell in table.cells.values()
    ]


bold: pybers.CharacterStyle = pybers.CharacterStyle(
    fontWeight=pybers.TypefaceWeight.BOLD
)
notBold: pybers.CharacterStyle = pybers.CharacterStyle(
    fontWeight=pybers.TypefaceWeight.NORMAL
)
italic: pybers.CharacterStyle = pybers.CharacterStyle(
    fontSlant=pybers.TypefaceSlant.ITALIC
)
table: str = "Sheet 1::Table 1::"


def applyStyling(document: pybers.Document, address: str) -> None:
    """Style one cell of `117-rich-text-base` as the `117b` and `117c` recipes did."""
    match address:
        case "A1" | "K1":
            document.cellCharacterStyleUpdate(f"{table}{address}:slice(6:13)", bold)
        case "B1":
            document.cellCharacterStyleUpdate(f"{table}B1:slice(6:13)", bold)
            document.cellCharacterStyleUpdate(f"{table}B1:slice(6:13)", notBold)
        case "C1":
            document.cellCharacterStyleUpdate(f"{table}C1:slice(6:13)", bold)
            document.cellCharacterStyleUpdate(f"{table}C1", bold)
        case "D1":
            document.cellCharacterStyleUpdate(f"{table}D1:slice(6:13)", bold)
            document.cellCharacterStyleUpdate(f"{table}D1", italic)
        case "E1":
            document.cellSet(f"{table}E1", paragraphStyle="Heading")
            document.cellCharacterStyleUpdate(f"{table}E1:slice(6:13)", notBold)
        case _:
            document.cellCharacterStyleSet(f"{table}{address}:slice(6:13)", "Emphasis")


@pytest.mark.parametrize(("address", "measured"), [
    ("A1", "117b-rich-text-styled"), ("B1", "117b-rich-text-styled"),
    ("C1", "117b-rich-text-styled"), ("D1", "117b-rich-text-styled"),
    ("E1", "117b-rich-text-styled"), ("K1", "117b-rich-text-styled"),
    ("G1", "117c-rich-text-styles-chosen"),
])
def testStylingASliceSavesWhatNumbersSaves(
    address: str, measured: str, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath("117-rich-text-base"))
    applyStyling(document, address)
    saved = tmp_path / "styled.numbers"
    document.save(saved)
    mine = pybers.open(saved).table("Table 1").cell(address)
    numbers = pybers.open(findDocumentPath(measured)).table("Table 1").cell(address)
    assert (mine.kind, mine.paragraphStyle, mine.richText) == (
        numbers.kind, numbers.paragraphStyle, numbers.richText
    )


def testStylingWhatASliceAlreadyShowsChangesNothing() -> None:
    document = pybers.open(findDocumentPath("117b-rich-text-styled"))
    changes = document.cellCharacterStyleUpdate(f"{table}A1:slice(6:13)", bold)
    assert not changes.changed


def testStylingAWholeCellMatchedByTextStylesEveryOccurrence() -> None:
    document = pybers.open(findDocumentPath("117-rich-text-base"))
    document.cellCharacterStyleSet(f"{table}J1:text(\"paragraph\")", "Emphasis")
    richText = document.table("Table 1").cell("J1").richText
    assert listStyledSpans(richText) == [(21, 30, "Emphasis"), (37, 46, "Emphasis")]


def testACellHoldingNoTextIsSkipped() -> None:
    document = pybers.open(findDocumentPath("117-rich-text-base"))
    changes = document.cellCharacterStyleUpdate(f"{table}M1", bold)
    assert [(each.place, each.reason) for each in changes.skipped] == [
        ("Sheet 1::Table 1::M1", "holds no text")
    ]


def testANamedCharacterStyleTheDocumentLacksIsRejected() -> None:
    document = pybers.open(findDocumentPath("117-rich-text-base"))
    with pytest.raises(pybers.WriteError, match="'Ipsum'"):
        document.cellCharacterStyleSet(f"{table}A1:slice(6:13)", "Ipsum")


def testAParagraphPropertyIsRejectedAsACharacterProperty() -> None:
    document = pybers.open(findDocumentPath("117-rich-text-base"))
    with pytest.raises(pybers.WriteError, match="a character style property"):
        document.cellCharacterStylePropertyRemove(
            f"{table}A1:slice(6:13)", pybers.ParagraphStyleProperty.TEXT_ALIGN
        )


def testANamedParagraphStyleReachesEveryParagraphOfRichText(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("117c-rich-text-styles-chosen"))
    document.cellSet(f"{table}G1", paragraphStyle="Heading")
    saved = tmp_path / "styled.numbers"
    document.save(saved)
    richText = pybers.open(saved).table("Table 1").cell("G1").richText
    assert richText is not None
    assert [each.paragraphStyle.name for each in richText.paragraphs] == ["Heading"]
    assert [
        span.characterStyle is not None
        for paragraph in richText.paragraphs for span in paragraph.spans
    ] == [False, True, False]


def testParagraphsLeftInOneStyleWithNoStyledRunAreSavedAsPlainText(
    tmp_path: Path,
) -> None:
    document = pybers.open(findDocumentPath("117c-rich-text-styles-chosen"))
    document.cellSet(f"{table}J1", paragraphStyle="Heading")
    saved = tmp_path / "plain.numbers"
    document.save(saved)
    cell = pybers.open(saved).table("Table 1").cell("J1")
    assert (cell.kind, cell.richText, cell.paragraphStyle) == (
        pybers.CellKind.TEXT, None, pybers.ParagraphStyleApplied("Heading")
    )


def testStylingOneParagraphMakesPlainTextRichAsNumbersDoes(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("117-rich-text-base"))
    document.cellSet(f'{table}J1:text("second")', paragraphStyle="Heading")
    saved = tmp_path / "paragraph.numbers"
    document.save(saved)
    mine = pybers.open(saved).table("Table 1").cell("J1")
    numbers = pybers.open(
        findDocumentPath("117c-rich-text-styles-chosen")
    ).table("Table 1").cell("J1")
    assert (mine.kind, mine.richText) == (numbers.kind, numbers.richText)


def listOtherRunTables(path: Path) -> list[tuple[tuple[str, bytes], ...]]:
    """Return each cell storage's run tables, its paragraph and character styles aside.

    No public call shows them, so they are read from the saved package directly.
    """
    index = ArchiveIndex(readPackage(path))
    tables = []
    for identifier in index.byIdentifier:
        if readArchiveTypeId(index.archive(identifier)) != storageTypeId:
            continue
        storage = index.identifierResolve(identifier, tswp.StorageArchive)
        if storage.kind == tswp.StorageArchive.CELL:
            tables.append(tuple(
                (field.name, value.SerializeToString())
                for field, value in storage.ListFields()
                if field.name.startswith("table_")
                and field.name not in ("table_para_style", "table_char_style")
            ))
    return tables


storageTypeId: int = next(
    key for key, value in archiveTypes.items() if value is tswp.StorageArchive
)
def listRunStarts(path: Path) -> list[tuple[tuple[int, ...], ...]]:
    """Return each cell storage's paragraph starts and character run starts, sorted.

    No public call shows the runs Numbers stores, so they are read from the package.
    """
    index = ArchiveIndex(readPackage(path))
    starts = []
    for identifier in index.byIdentifier:
        if readArchiveTypeId(index.archive(identifier)) != storageTypeId:
            continue
        storage = index.identifierResolve(identifier, tswp.StorageArchive)
        if storage.kind == tswp.StorageArchive.CELL:
            starts.append(tuple(
                tuple(each.character_index for each in table.entries)
                for table in (storage.table_para_style, storage.table_char_style)
            ))
    return sorted(starts)


@pytest.mark.parametrize("stem", ["05-opentype", "117b-rich-text-styled"])
def testSpansCutAtBreaksAreWrittenAsTheRunsNumbersStored(
    stem: str, tmp_path: Path
) -> None:
    source = pybers.open(findDocumentPath(stem))
    built = pybers.parseJsonForm(pybers.formatJsonForm(source))
    assert isinstance(built, pybers.Document)
    saved = tmp_path / f"{stem}.numbers"
    built.save(saved)
    assert listRunStarts(saved) == listRunStarts(findDocumentPath(stem))


relocation: pybers.FormulaReferenceRelocation = (
    pybers.FormulaReferenceRelocation.PRESERVE_RELATIVE_POSITION
)


def applyRichCellEdit(document: pybers.Document, edit: str) -> None:
    """Apply one kind of edit to `03-text-multiline`'s rich cell, A1, or none."""
    found = document.sheets[0].tables[0]
    match edit:
        case "slice":
            document.cellCharacterStyleUpdate(f"{table}A1:slice(6:10)", bold)
        case "paragraph":
            document.cellSet(f"{table}A1", paragraphStyle="Heading")
        case "structure":
            found.rowAdd(1)
            found.columnAdd(1)
        case "move":
            found.columnAdd(2)
            found.cellsMove("A1", "B1", references=relocation)
        case "copy":
            found.columnAdd(2)
            found.cellsCopy("A1", "B1", references=relocation)
        case "remove":
            found.rowAdd(1)
            found.rowRemove(1)
        case "fill":
            found.columnAdd(2, 2)
            found.cellsFill(
                "A1", "B1:C1", references=relocation,
                values=pybers.CellValueFill.REPEAT_SOURCE_VALUE,
            )
        case _:
            pass


@pytest.mark.parametrize(
    "edit", ["slice", "paragraph", "structure", "move", "copy", "fill"]
)
def testEveryOtherRunTableOfRichTextSurvivesAnEdit(edit: str, tmp_path: Path) -> None:
    path = findDocumentPath("03-text-multiline")
    before = listOtherRunTables(path)
    document = pybers.open(path)
    applyRichCellEdit(document, edit)
    saved = tmp_path / "edited.numbers"
    document.save(saved)
    after = listOtherRunTables(saved)
    assert any(name == "table_language" for name, _ in before[0])
    assert after and set(after) == set(before)


@pytest.mark.parametrize(("edit", "addresses"), [
    ("none", ["A1"]), ("structure", ["B2"]), ("remove", ["A1"]), ("move", ["B1"]),
    ("copy", ["A1", "B1"]), ("fill", ["A1", "B1", "C1"]),
])
def testRichTextSurvivesAnEditAndASave(
    edit: str, addresses: list[str], tmp_path: Path
) -> None:
    path = findDocumentPath("03-text-multiline")
    original = pybers.open(path).sheets[0].tables[0].cell("A1")
    document = pybers.open(path)
    applyRichCellEdit(document, edit)
    saved = tmp_path / "edited.numbers"
    document.save(saved)
    written = pybers.open(saved).sheets[0].tables[0]
    assert sorted(
        str(address) for address, each in written.cells.items() if each.richText
    ) == addresses
    assert {
        (written.cell(each).value, written.cell(each).richText) for each in addresses
    } == {(original.value, original.richText)}


def buildStressedDocument() -> pybers.Document:
    """Return a created document whose A1 holds a run in a new style, `Stress`."""
    document = pybers.create("en_US")
    document.sheet().tableAdd("T", rows=1, cols=1)
    document.cellSet("::T::A1", "Lorem\nipsum")
    document.characterStyleAdd("Stress", bold)
    document.paragraphStyleAdd(
        "Stress", pybers.ParagraphStyle(fontSize=20), source="pybers-base"
    )
    document.cellCharacterStyleSet("::T::A1:slice(0:5)", "Stress")
    return document


def listCellStyleNames(document: pybers.Document) -> tuple[list[str], list[str]]:
    """Return A1's paragraph style names and its styled spans' character style names."""
    richText = document.sheet().table("T").cell("A1").richText
    assert richText is not None
    return (
        [each.paragraphStyle.name for each in richText.paragraphs],
        [name for _, _, name in listStyledSpans(richText)],
    )


def testStylesCreatedInASessionStyleRichTextAndSave(tmp_path: Path) -> None:
    document = buildStressedDocument()
    document.cellSet('::T::A1:text("ipsum")', paragraphStyle="Stress")
    saved = tmp_path / "created.numbers"
    document.save(saved)
    assert listCellStyleNames(pybers.open(saved)) == (
        ["pybers-base", "Stress"], ["Stress"]
    )


def testRemovingACharacterStyleARunFollowsIsRejectedNamingTheRun() -> None:
    with pytest.raises(pybers.WriteError, match="a span of text in Sheet 1::T::A1"):
        buildStressedDocument().characterStyleRemove("Stress")


def testRenamingACharacterStyleMovesOnlyRunsToTheNewName() -> None:
    document = buildStressedDocument()
    document.cellSet('::T::A1:text("ipsum")', paragraphStyle="Stress")
    document.characterStyleRename("Stress", "Strong")
    document.cellCharacterStyleUpdate("::T::A1:slice(0:5)", italic)
    assert listCellStyleNames(document) == (["pybers-base", "Stress"], ["Strong"])


def testRemovingAParagraphStyleMovesEachParagraphToItsReplacement() -> None:
    document = buildStressedDocument()
    document.cellSet('::T::A1:text("ipsum")', paragraphStyle="Stress")
    document.paragraphStyleRemove("Stress", "pybers-heading")
    assert listCellStyleNames(document) == (
        ["pybers-base", "pybers-heading"], ["Stress"]
    )


@pytest.mark.parametrize(("address", "length"), [("B1", 19), ("G1", 46)])
def testBoldOverAWholeTextSavesWhatNumbersSaves(
    address: str, length: int, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath("118-rich-text-collapse-base"))
    document.cellCharacterStyleUpdate(f"{table}{address}:slice(0:{length})", bold)
    saved = tmp_path / "bold.numbers"
    document.save(saved)
    mine = pybers.open(saved).table("Table 1").cell(address)
    numbers = pybers.open(findDocumentPath("118b-rich-text-collapsed")).table(
        "Table 1"
    ).cell(address)
    assert (mine.kind, mine.paragraphStyle, mine.richText) == (
        numbers.kind, numbers.paragraphStyle, numbers.richText
    )
