# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's paragraph style from the command line, and the scenario each consumer writes.
"""

from pathlib import Path

import pytest

import pybers
from conftest import copyDocument, removeGutter, runCommand, runShowCommand
from pybers import ParagraphStyle, ParagraphStyleApplied, TextAlign, TypefaceWeight

cells: str = "Sheet 1::T::A1:B1"


def createDocument(tmp_path: Path) -> Path:
    """Return a saved document with table `T` holding text and a style `Lorem`."""
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    document.cellSet(cells, "Lorem ipsum")
    document.paragraphStyleAdd(
        "Lorem", ParagraphStyle(fontSize=20), source="pybers-base"
    )
    document.save(tmp_path / "styled.numbers")
    return tmp_path / "styled.numbers"


def readShownStyles(path: Path, selector: str = cells) -> list[str]:
    """Return each cell's `Paragraph style:` line `pybers show` prints for a selector.

    It omits the named styles closing the report, which print as references.
    """
    shown = removeGutter(runShowCommand(path, selector).stdout).splitlines()
    return [
        line.strip() for line in shown
        if "Paragraph style:" in line and "@paragraph-style::" not in line
    ]


def testSetAppliesANamedStyleWithAVariationAndShowPrintsIt(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    result = runCommand(
        "set", path, cells, "--paragraph-style", "Lorem; text-align: center"
    )
    assert result.exit_code == 0
    assert readShownStyles(path) == [
        "Paragraph style: Lorem; text-align: center"
    ] * 2


def testSetGivenDeclarationsAloneOverridesTheSectionsStyle(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    runCommand("set", path, cells, "--paragraph-style", "font-weight: bold")
    assert readShownStyles(path) == [
        "Paragraph style: pybers-base; font-weight: bold"
    ] * 2


def testSetGivenNoneRemovesTheCellsOwnStyle(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    runCommand("set", path, cells, "--paragraph-style", "Lorem")
    runCommand("set", path, cells, "--paragraph-style", "none")
    assert readShownStyles(path) == [
        "Paragraph style: none   Inherits: pybers-base"
    ] * 2


def testSetNamingNoStyleTheDocumentHoldsWritesNothing(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    before = path.read_bytes()
    result = runCommand("set", path, cells, "--paragraph-style", "Ipsum")
    assert result.exit_code == 1
    assert result.stderr == (
        "pybers set: 'Ipsum' is not a named paragraph style. The choices are "
        "Default, pybers-base, pybers-prose, pybers-heading and Lorem. Nothing was "
        "written.\n"
    )
    assert path.read_bytes() == before


def testSetOnRichTextStylesEveryParagraphAndKeepsTheSpans(tmp_path: Path) -> None:
    working = copyDocument("02-text-rich", tmp_path)
    result = runCommand("set", working, "::Table 1::A1", "--paragraph-style", "Body")
    assert result.exit_code == 0
    assert "Slice: Sheet 1::Table 1::A1:slice(0:5)   Paragraph style: Body" in (
        result.stdout
    )
    assert result.stdout.count("Span: ") == 4


def testUpdateOverridesOnePropertyAndKeepsTheRest(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    runCommand("set", path, cells, "--paragraph-style", "Lorem; text-align: center")
    result = runCommand("update", path, cells, "--paragraph-style", "font-weight: bold")
    assert result.exit_code == 0
    assert readShownStyles(path) == [
        "Paragraph style: Lorem; font-weight: bold; text-align: center"
    ] * 2


def testUpdateReachesANamedStyleAndACellInOneSelector(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    runCommand("set", path, cells, "--paragraph-style", "Lorem")
    result = runCommand(
        "update", path, "@paragraph-style::Lorem, Sheet 1::T::A1",
        "--paragraph-style", "text-align: right",
    )
    assert result.exit_code == 0
    reread = pybers.open(path)
    named = next(each for each in reread.styles.paragraphStyles if each.name == "Lorem")
    assert named.properties.textAlign == TextAlign.RIGHT
    assert reread.table().cell("A1").paragraphStyle == ParagraphStyleApplied(
        "Lorem", ParagraphStyle(textAlign=TextAlign.RIGHT)
    )


def testRemoveClearsOnePropertyOfEachCellsVariation(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    runCommand(
        "set", path, cells, "--paragraph-style",
        "Lorem; font-weight: bold; text-align: center",
    )
    result = runCommand(
        "remove", path, cells, "--paragraph-style-property", "text-align"
    )
    assert result.exit_code == 0
    assert readShownStyles(path) == ["Paragraph style: Lorem; font-weight: bold"] * 2


def testRemoveGivenAPropertyNoStyleHasIsRejected(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    result = runCommand("remove", path, cells, "--paragraph-style-property", "colr")
    assert result.exit_code == 2
    assert "'colr' is not a paragraph style property" in result.stderr


@pytest.mark.parametrize(("verb", "option", "outcome"), [
    ("set", ("--paragraph-style", "pybers-base"), "already set"),
    ("remove", ("--paragraph-style-property", "font-size"), "already clear"),
])
def testACommandChangingNothingSavesNothing(
    tmp_path: Path, verb: str, option: tuple[str, str], outcome: str
) -> None:
    path = createDocument(tmp_path)
    before = path.read_bytes()
    result = runCommand(verb, path, cells, *option)
    assert result.exit_code == 0
    assert outcome in result.stderr
    assert path.read_bytes() == before


def testAScriptAuthorStylesACellsText(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    table = document.sheets[0].tableAdd("Report", rows=3, cols=2)
    table.cell("A1").value = "Quarterly report"
    document.paragraphStyleAdd(
        "Title", ParagraphStyle(fontSize=24), source="pybers-base"
    )
    document.cellSet("::Report::A1", paragraphStyle="Title")
    document.cellParagraphStyleUpdate(
        "::Report::A1", ParagraphStyle(fontWeight=TypefaceWeight.BOLD)
    )
    document.save(tmp_path / "report.numbers")
    reread = pybers.open(tmp_path / "report.numbers").table("Report")
    assert reread.cellParagraphStyleComputed("A1").fontSize == 24
    assert reread.cell("A1").paragraphStyle == ParagraphStyleApplied(
        "Title", ParagraphStyle(fontWeight=TypefaceWeight.BOLD)
    )


def testACommandStylesACellsText(tmp_path: Path) -> None:
    path = createDocument(tmp_path)
    runCommand("set", path, "Sheet 1::T::A1", "--paragraph-style", "Lorem")
    runCommand(
        "update", path, "Sheet 1::T::A1", "--paragraph-style", "font-weight: bold"
    )
    assert readShownStyles(path, "Sheet 1::T::A1") == [
        "Paragraph style: Lorem; font-weight: bold"
    ]
