# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Writing a cell's rich text: a storage built from nothing reads back as it was."""

from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath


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
    runs = document.table("Table 1").cell("J1").richText
    assert runs is not None
    assert [
        (run.start, run.end) for run in runs.runs if run.characterStyle is not None
    ] == [(21, 30), (37, 46)]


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
    assert [run.characterStyle is not None for run in richText.runs] == [
        False, True, False
    ]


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
