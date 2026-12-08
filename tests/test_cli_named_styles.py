# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The few lines a person types to manage named styles at a shell, each verb in turn.
"""

from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from rich.text import Text

import pybers
from conftest import copyDocument, firaSansDirectory, removeGutter
from pybers.cli._app import app
from pybers.cli._report import formatDependentsListed


@pytest.fixture
def working(tmp_path: Path) -> Path:
    """Return a working copy of 105, the named styles measurement."""
    return copyDocument("105-named-styles-base", tmp_path)


def runPybers(*arguments: str | Path) -> Result:
    """Return the result of one pybers command."""
    return CliRunner().invoke(app, [str(each) for each in arguments])


def findParagraphNamed(path: Path, name: str) -> pybers.ParagraphStyleNamed:
    """Return the saved named paragraph style with this name."""
    return next(
        each for each in pybers.open(path).styles.paragraphStyles if each.name == name
    )


def testAddCreatesAStyleThatShowThenPrints(working: Path) -> None:
    added = runPybers(
        "add", working, "@paragraph-style::Heading Fira", "--paragraph-style",
        "font-family: Fira Sans; font-weight: 600; font-size: 18pt",
        "--source", "Body", "--typefaces", firaSansDirectory,
    )
    assert added.exit_code == 0, added.output
    assert f"Written: {working}" in added.stderr
    shown = runPybers("show", working, "@paragraph-style::Heading Fira").stdout
    assert "Paragraph style: @paragraph-style::Heading Fira" in shown
    assert "    font-size: 18pt" in shown


def testAddingAParagraphStyleWithoutASourceIsRejected(working: Path) -> None:
    result = runPybers("add", working, "@paragraph-style::X", "--paragraph-style",
                       "font-size: 9pt")
    assert result.exit_code == 2
    assert "Give --source NAME" in result.stderr


def testUpdateChangesEveryStyleAPatternMatchesSkippingAnAmbiguousName(
    working: Path,
) -> None:
    result = runPybers(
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
    result = runPybers(
        "update", working, "Sheet 1, @character-style::Gray", "--character-style",
        "font-size: 9pt",
    )
    assert "Skipped: Sheet 1  is a sheet, which no option given changes" in (
        result.stderr
    )


def testRenameKeepsTheStyleUnderItsNewName(working: Path) -> None:
    result = runPybers("rename", working, "@character-style::Gray", "Muted")
    assert result.exit_code == 0, result.output
    names = [each.name for each in pybers.open(working).styles.characterStyles]
    assert "Muted" in names and "Gray" not in names


def testRenamingASheetIsRejectedAsNotSupported(working: Path) -> None:
    result = runPybers("rename", working, "Sheet 1", "Q3")
    assert result.exit_code == 1
    assert "matches a sheet, and renaming one is not supported" in result.stderr


def testRemovingAStyleInUseIsRejectedUntilAReplacementIsGiven(working: Path) -> None:
    rejected = runPybers("remove", working, "@paragraph-style::Fixture Para")
    assert rejected.exit_code == 1
    assert "is used by Sheet 1::Table 1::B1" in rejected.stderr
    removed = runPybers(
        "remove", working, "@paragraph-style::Fixture Para", "--replacement", "Body"
    )
    assert removed.exit_code == 0, removed.output
    assert "Paragraph style: @paragraph-style::Fixture Para" in removed.stdout


def testPreviewPrintsTheChangeAndWritesNothing(working: Path) -> None:
    before = working.read_bytes()
    result = runPybers("rename", working, "@character-style::Gray", "Muted",
                       "--preview")
    assert "Character style: @character-style::Muted" in result.stdout
    assert "Nothing written: previewing only" in result.stderr
    assert working.read_bytes() == before


def testShowJsonOfStylesReadsBack(working: Path) -> None:
    result = runPybers("show", working, "@character-style::Italic",
                       "--output-format", "json")
    shown = pybers.parseJsonForm(result.stdout)
    assert isinstance(shown, list)
    assert [each.name for each in shown] == ["Italic"]  # type: ignore[union-attr]


def testShowPrintsAStylesDependents(working: Path) -> None:
    shown = runPybers("show", working, "@paragraph-style::Fixture Para").stdout
    assert "  Dependents:\n    Sheet 1::Table 1::B1" in removeGutter(shown)


def testShowPrintsAFontWithItsFieldsAndDependents(working: Path) -> None:
    shown = removeGutter(runPybers("show", working, "@font::HelveticaNeue-Bold").stdout)
    assert shown.startswith(
        "Font: @font::HelveticaNeue-Bold   Typeface: Helvetica Neue"
    )
    assert "    @paragraph-style::Fixture Para" in shown


def testShowJsonOfAFontReadsBack(working: Path) -> None:
    result = runPybers("show", working, "@font::HelveticaNeue-Bold",
                       "--output-format", "json")
    [shown] = pybers.parseJsonForm(result.stdout)  # type: ignore[misc]
    assert isinstance(shown, pybers.FontDependents)
    assert shown.font == "HelveticaNeue-Bold"


def testRemovePrintsTheDependentsTheStyleHad(working: Path) -> None:
    result = runPybers(
        "remove", working, "@paragraph-style::Fixture Para", "--replacement", "Body"
    )
    assert "  Dependents:\n    Sheet 1::Table 1::B1" in removeGutter(result.stdout)


def testShowSaysHowManyStylesCarryASharedName(working: Path) -> None:
    shown = runPybers("show", working, "@paragraph-style::Table Title 1").stdout
    assert "carried by 6 styles" in shown.splitlines()[0]


def testADependentAReferenceReachesPastesBackAndTheRestReadInWords(
    working: Path,
) -> None:
    shown = runPybers("show", working, "@paragraph-style::Table Title 1").stdout
    lines = removeGutter(shown).splitlines()
    start = lines.index("  Dependents:")
    assert lines[start + 1:start + 3] == [
        "    the theme's table preset", "    Sheet 1::Table 1",
    ]
    pasted = runPybers("show", working, lines[start + 2].strip())
    assert removeGutter(pasted.stdout).startswith("Table: Sheet 1::Table 1")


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
    assert [line.style for line in lines if isinstance(line, Text)] == [
        "label", "note", "reference", "note",
    ]
    assert [each.text for each in shown] == [
        "the theme's table preset", "Q3::Costs", "2 other parts of the document",
    ]
