# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Styling part of a cell's text at the command line, as a person types it."""

from pathlib import Path

import pytest

import pybers
from conftest import (
    copyDocument,
    findLines,
    listRichTextLines,
    listStyledSpans,
    runCommand,
    runShowCommand,
)

cell: str = "Sheet 1::Table 1::A1"


@pytest.fixture
def working(tmp_path: Path) -> Path:
    """Return a copy of the measurement whose cells hold Lorem ipsum and an emoji."""
    return copyDocument("117-rich-text-base", tmp_path)


def listStyledSpansOfA1(path: Path) -> list[tuple[int, int, str]]:
    """Return each styled span of A1, its start, end and the style's name."""
    return listStyledSpans(pybers.open(path).table("Table 1").cell("A1").richText)


def testUpdateBoldsAWordFoundByItsText(working: Path) -> None:
    result = runCommand(
        "update", working, f'{cell}:text("ipsum")', "--character-style",
        "font-weight: bold",
    )
    assert result.exit_code == 0
    assert listStyledSpansOfA1(working) == [(8, 13, "None")]


def testSetGivesASliceANamedCharacterStyle(working: Path) -> None:
    result = runCommand(
        "set", working, f"{cell}:slice(0:5)", "--character-style", "Emphasis"
    )
    assert result.exit_code == 0
    assert listStyledSpansOfA1(working) == [(0, 5, "Emphasis")]


def testRemovingTheOnlyStyledPropertyLeavesPlainText(working: Path) -> None:
    runCommand(
        "update", working, f'{cell}:text("ipsum")', "--character-style",
        "font-weight: bold",
    )
    result = runCommand(
        "remove", working, f'{cell}:text("ipsum")', "--character-style-property",
        "font-weight",
    )
    assert result.exit_code == 0
    assert pybers.open(working).table("Table 1").cell("A1").kind is (
        pybers.CellKind.TEXT
    )


def testAPreviewPrintsTheSpansAndWritesNothing(working: Path) -> None:
    before = working.read_bytes()
    result = runCommand(
        "set", working, f"{cell}:slice(0:5)", "--character-style", "Emphasis",
        "--preview",
    )
    assert 'Span: "Lorem"   Slice: Sheet 1::Table 1::A1:slice(0:5)' in result.stdout
    assert "Nothing written: previewing only" in result.stderr
    assert working.read_bytes() == before


def testAParagraphPropertyIsRejectedAsACharacterProperty(working: Path) -> None:
    result = runCommand(
        "remove", working, f"{cell}:slice(0:5)", "--character-style-property",
        "text-align",
    )
    assert result.exit_code == 2
    assert "a character style property" in result.output


def testSetGivesTheParagraphHoldingATextAParagraphStyle(working: Path) -> None:
    result = runCommand(
        "set", working, 'Sheet 1::Table 1::J1:text("second")', "--paragraph-style",
        "Heading",
    )
    assert result.exit_code == 0
    shown = runCommand("show", working, "Sheet 1::Table 1::J1").stdout
    heading = (
        'Paragraph: "second paragraph\\A"   Slice: Sheet 1::Table 1::J1:slice(14:31)   '
        "Paragraph style: Heading"
    )
    assert heading in shown


def testShowQuotesAValueHoldingALineBreakOnItsLine(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("T", rows=1, cols=1)
    document.cellSet("::T::A1", "Lorem\nipsum\u2028dolor")
    saved = tmp_path / "broken.numbers"
    document.save(saved)
    assert findLines(runShowCommand(saved, "::T::A1"), "Value") == [
        'Value: "Lorem\\Aipsum\\2028 dolor"'
    ]


def testShowPrintsAValueWithNoLineBreakAsItIs(working: Path) -> None:
    assert findLines(runShowCommand(working, cell), "Value")[0].startswith(
        "Value: Lorem "
    )


def testShowPrintsEachParagraphOverItsSpans(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("T", rows=1, cols=1)
    document.cellSet("::T::A1", "Lorem\nipsum")
    document.cellSet('::T::A1:text("ipsum")', paragraphStyle="pybers-heading")
    saved = tmp_path / "crossed.numbers"
    document.save(saved)
    assert [
        each for each in listRichTextLines(runShowCommand(saved, "::T::A1"))
        if each.startswith(("Rich text:", "Paragraph:", "Span:"))
    ] == [
        "Rich text: 2 paragraphs, 2 spans",
        'Paragraph: "Lorem\\A"   Slice: Sheet 1::T::A1:slice(0:6)   '
        "Paragraph style: pybers-base",
        'Paragraph: "ipsum"   Slice: Sheet 1::T::A1:slice(6:11)   '
        "Paragraph style: pybers-heading",
    ]


def testShowClosesWithTheNamedStylesItsCellsFollowAndNoDependents(
    working: Path,
) -> None:
    runCommand("set", working, f"{cell}:slice(0:5)", "--character-style", "Emphasis")
    lines = listRichTextLines(runShowCommand(working, cell))
    section = lines[lines.index("▌Named styles"):]
    assert [
        each.split("  ")[0] for each in section if "style: @" in each
    ] == [
        "Paragraph style: @paragraph-style::Table Style 2",
        "Character style: @character-style::Emphasis",
    ]
    assert not any(each.startswith("Dependents") for each in section)
