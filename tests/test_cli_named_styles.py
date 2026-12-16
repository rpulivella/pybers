# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The few lines a person types to manage named styles at a shell, each verb in turn.
"""

from pathlib import Path

import pytest
from rich.text import Text

import pybers
from conftest import (
    copyDocument,
    firaSansDirectory,
    removeGutter,
    runCommand,
)
from pybers.cli._report import IndentedLine, formatDependentsListed


@pytest.fixture
def working(tmp_path: Path) -> Path:
    """Return a working copy of 105, the named styles measurement."""
    return copyDocument("105-named-styles-base", tmp_path)


def findParagraphNamed(path: Path, name: str) -> pybers.ParagraphStyleNamed:
    """Return the saved named paragraph style with this name."""
    return next(
        each for each in pybers.open(path).styles.paragraphStyles if each.name == name
    )


def testAddCreatesAStyleThatShowThenPrints(working: Path) -> None:
    added = runCommand(
        "add", working, "@paragraph-style::Heading Fira", "--paragraph-style",
        "font-family: Fira Sans; font-weight: 600; font-size: 18pt",
        "--source", "Body", "--typefaces", firaSansDirectory,
    )
    assert added.exit_code == 0, added.output
    assert f"Written: {working}" in added.stderr
    shown = runCommand("show", working, "@paragraph-style::Heading Fira").stdout
    assert "Paragraph style: @paragraph-style::Heading Fira" in shown
    assert "    font-size: 18pt" in shown


def testAddingAParagraphStyleWithoutASourceIsRejected(working: Path) -> None:
    result = runCommand("add", working, "@paragraph-style::X", "--paragraph-style",
                       "font-size: 9pt")
    assert result.exit_code == 2
    assert "Provide --source NAME" in result.stderr


def testUpdateChangesEveryStyleAPatternMatchesSkippingAnAmbiguousName(
    working: Path,
) -> None:
    result = runCommand(
        "update", working,
        "@paragraph-style::Heading*, @paragraph-style::Table Title 1",
        "--paragraph-style", "font-size: 20pt",
    )
    assert result.exit_code == 0, result.output
    assert findParagraphNamed(working, "Heading Red").properties.fontSize == 20
    assert (
        "Skipped: @paragraph-style::Table Title 1  is carried by 6 paragraph styles"
    ) in result.stderr


def testUpdateSkipsAPartNoOptionGivenChanges(working: Path) -> None:
    result = runCommand(
        "update", working, "Sheet 1, @character-style::Gray", "--character-style",
        "font-size: 9pt",
    )
    assert "Skipped: Sheet 1  is a sheet, which no option given changes" in (
        result.stderr
    )


def testRenameKeepsTheStyleUnderItsNewName(working: Path) -> None:
    result = runCommand("rename", working, "@character-style::Gray", "Muted")
    assert result.exit_code == 0, result.output
    names = [each.name for each in pybers.open(working).styles.characterStyles]
    assert "Muted" in names and "Gray" not in names


def testRenamingASheetIsRejectedAsNotSupported(working: Path) -> None:
    result = runCommand("rename", working, "Sheet 1", "Q3")
    assert result.exit_code == 1
    assert "matches a sheet, and renaming one is not supported" in result.stderr


def testRemovingAStyleInUseIsRejectedUntilAReplacementIsGiven(working: Path) -> None:
    rejected = runCommand("remove", working, "@paragraph-style::Fixture Para")
    assert rejected.exit_code == 1
    assert "is used by Sheet 1::Table 1::B1" in rejected.stderr
    removed = runCommand(
        "remove", working, "@paragraph-style::Fixture Para", "--replacement", "Body"
    )
    assert removed.exit_code == 0, removed.output
    assert "Paragraph style: @paragraph-style::Fixture Para" in removed.stdout


def testPreviewPrintsTheChangeAndWritesNothing(working: Path) -> None:
    before = working.read_bytes()
    result = runCommand("rename", working, "@character-style::Gray", "Muted",
                       "--preview")
    assert "Character style: @character-style::Muted" in result.stdout
    assert "Nothing written: previewing only" in result.stderr
    assert working.read_bytes() == before


def testShowJsonOfStylesReadsBack(working: Path) -> None:
    result = runCommand("show", working, "@character-style::Italic",
                       "--output-format", "json")
    shown = pybers.parseJsonForm(result.stdout)
    assert isinstance(shown, list)
    assert [each.name for each in shown] == ["Italic"]  # type: ignore[union-attr]


def testShowPrintsAStylesDependents(working: Path) -> None:
    shown = runCommand("show", working, "@paragraph-style::Fixture Para").stdout
    assert "  Dependents:\n    Sheet 1::Table 1::B1" in removeGutter(shown)


def testShowPrintsAFontWithItsFieldsAndDependents(working: Path) -> None:
    shown = removeGutter(
        runCommand("show", working, "@font::HelveticaNeue-Bold").stdout
    )
    assert shown.startswith(
        "▌Fonts\nFont: @font::HelveticaNeue-Bold   Typeface: Helvetica Neue"
    )
    assert "    @paragraph-style::Fixture Para" in shown


def testShowJsonOfAFontReadsBack(working: Path) -> None:
    result = runCommand("show", working, "@font::HelveticaNeue-Bold",
                       "--output-format", "json")
    [shown] = pybers.parseJsonForm(result.stdout)  # type: ignore[misc]
    assert isinstance(shown, pybers.FontDependents)
    assert shown.font == "HelveticaNeue-Bold"


def testRemovePrintsTheDependentsTheStyleHad(working: Path) -> None:
    result = runCommand(
        "remove", working, "@paragraph-style::Fixture Para", "--replacement", "Body"
    )
    assert "  Dependents:\n    Sheet 1::Table 1::B1" in removeGutter(result.stdout)


def testShowSaysHowManyStylesCarryASharedName(working: Path) -> None:
    shown = runCommand("show", working, "@paragraph-style::Table Title 1").stdout
    assert "carried by 6 styles" in shown.splitlines()[1]


def testADependentAReferenceReachesPastesBackAndTheRestReadInWords(
    working: Path,
) -> None:
    shown = runCommand("show", working, "@paragraph-style::Table Title 1").stdout
    lines = removeGutter(shown).splitlines()
    start = lines.index("  Dependents:")
    assert lines[start + 1:start + 3] == [
        "    the theme's table preset", "    Sheet 1::Table 1",
    ]
    pasted = runCommand("show", working, lines[start + 2].strip())
    assert removeGutter(pasted.stdout).startswith("▌Tables\nTable: Sheet 1::Table 1")


def testADependentPrintsAsAReferenceOrANote() -> None:
    shown = pybers.formatPartDependents([
        pybers.PartDependent(pybers.PartDependentKind.TABLE_PRESET),
        pybers.PartDependent(
            pybers.PartDependentKind.TABLE, pybers.TableReference.parse("Q3::Costs")
        ),
        pybers.PartDependent(pybers.PartDependentKind.UNREADABLE),
        pybers.PartDependent(pybers.PartDependentKind.UNREADABLE),
    ])
    lines = formatDependentsListed(shown).renderables
    texts = [
        line.shown if isinstance(line, IndentedLine) else line for line in lines
    ]
    assert [each.style for each in texts if isinstance(each, Text)] == [
        "label", "note", "reference", "note",
    ]
    assert [each.text for each in shown] == [
        "the theme's table preset", "Q3::Costs", "2 other parts of the document",
    ]
