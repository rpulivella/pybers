#!/usr/bin/env python3
"""\
`pybers check`, run the way a person reporting a bug runs it.

UPDATES
2026-11-23  Run through Click, for PYB-304.
2026-11-23  Every message composed by its shape's composer, for PYB-307.
2026-11-03  Every check carries the sheets and tables, names withheld unless
            asked for, for PYB-223.
2026-10-27  A size of one row reads `1 row`, and `renderPlain` shared from
            `conftest`, for PYB-260.
2026-10-12  The JSON form and an uninstalled pybers's version, for PYB-187.
2026-10-12  Each reason a part is missing prints as the design says, for PYB-190.
2026-10-07  Written for PYB-169.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/10/07"

import json
import os
import runpy
import sys
import zipfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from click.testing import CliRunner

import pybers
from conftest import findDocumentPath, renderPlain
from pybers._persistence import readPackage, writePackage
from pybers.cli import main
from pybers.cli._app import app
from pybers.cli._logo import formatLogo
from pybers.cli.check import formatCheck

baselinePath: Path = findDocumentPath("00-baseline")
recordsPath: Path = findDocumentPath("22e-merge-imported")
runner: CliRunner = CliRunner()

reportLabels: tuple[str, ...] = (
    "pybers: ",
    "Python: ",
    "protobuf: ",
    "OS: ",
    "Saved with: ",
    "Readable: ",
    "Untested archive types: ",
    "Unrecognized cell types: ",
)


def listDocumentWords(path: Path) -> set[str]:
    """Return every sheet name, table name and text value a document holds."""
    document = pybers.open(path)
    words = {sheet.name for sheet in document.sheets}
    for sheet in document.sheets:
        for table in sheet.tables:
            words.add(table.name)
            words.update(
                cell.value for cell in table.cells.values()
                if isinstance(cell.value, str)
            )
    return words


def testCheckReportsEveryFactForADocumentPybersOpens() -> None:
    result = runner.invoke(app, ["check", str(baselinePath)])
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    labels = [line.split(": ")[0] + ": " for line in lines[:len(reportLabels)]]
    assert labels == list(reportLabels)
    assert "Readable: yes" in lines
    assert "Saved with: Numbers 15.3.1 (build 7050.1.1-2)" in lines


@pytest.mark.parametrize(
    "stem", ["57-structure-refusals-base", "42-table-titles-captions"]
)
@pytest.mark.parametrize("outputFormat", ["text", "json"])
def testCheckOutputHoldsNothingFromTheDocument(stem: str, outputFormat: str) -> None:
    path = findDocumentPath(stem)
    result = runner.invoke(app, ["check", "--output-format", outputFormat, str(path)])
    assert result.exit_code == 0
    # Two- and three-letter cell text such as "lo" occurs inside ordinary words.
    words = {word for word in listDocumentWords(path) if len(word.strip()) > 3}
    assert words
    assert not [word for word in words if word in result.output]
    assert stem not in result.output


def testCheckExitsNonzeroWhenPybersCannotOpenTheDocument(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failure = pybers.CheckFailure("ReadError", "Expected one archive.", ("x.py:1",))
    found = replace(pybers.checkDocument(baselinePath), failure=failure)
    monkeypatch.setattr(pybers, "checkDocument", lambda *_, **__: found)
    result = runner.invoke(app, ["check", str(baselinePath)])
    assert result.exit_code == 1
    assert "Readable: no, ReadError: Expected one archive." in result.stdout
    assert "  at x.py:1" in result.stdout


def testJsonHoldsTheSameFactsAsTheLibraryReturns() -> None:
    found = pybers.checkDocument(recordsPath, names=True)
    result = runner.invoke(
        app, ["check", "--names", "--output-format", "json", str(recordsPath)]
    )
    printed = json.loads(result.stdout)
    assert result.exit_code == 0
    assert printed["environment"]["pythonVersion"] == found.environment.pythonVersion
    assert printed["savedBy"] == {"version": "15.3.1", "build": "7050.1.1-2"}
    assert printed["failure"] is None
    assert printed["sheets"][0]["tables"][0] == {
        "name": "Table 1", "rowCount": 10, "colCount": 7, "unrecognizedCells": []
    }


def testJsonNamesWhyAPartIsMissing() -> None:
    result = runner.invoke(app, ["check", "--output-format", "json", str(baselinePath)])
    assert json.loads(result.stdout)["sheets"][0]["name"] == "WITHHELD"


@pytest.mark.parametrize("outputFormat", ["text", "json"])
def testEitherFormExitsOneWhenPybersCannotOpenTheDocument(
    monkeypatch: pytest.MonkeyPatch, outputFormat: str
) -> None:
    failure = pybers.CheckFailure("ReadError", "Expected one archive.", ("x.py:1",))
    found = replace(pybers.checkDocument(baselinePath), failure=failure)
    monkeypatch.setattr(pybers, "checkDocument", lambda *_, **__: found)
    result = runner.invoke(
        app, ["check", "--output-format", outputFormat, str(baselinePath)]
    )
    assert result.exit_code == 1


def testJsonForARefusedFilePrintsNothingOnStdout(tmp_path: Path) -> None:
    result = runner.invoke(
        app, ["check", "--output-format", "json", str(findAbsentPath(tmp_path))]
    )
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "does not exist" in result.stderr


def testAnUninstalledPybersVersionReadsUnknown() -> None:
    found = pybers.checkDocument(baselinePath)
    environment = replace(found.environment, pybersVersion=pybers.UNDETERMINED)
    printed = renderPlain(formatCheck(replace(found, environment=environment)))
    assert printed.startswith("pybers: unknown\n")


def findAbsentPath(tmp_path: Path) -> Path:
    """Return a path nothing exists at."""
    return tmp_path / "absent.numbers"


def findDirectoryPath(tmp_path: Path) -> Path:
    """Return a directory rather than a file."""
    return tmp_path


def writeTextFile(tmp_path: Path) -> Path:
    """Write a plain text file named as a document."""
    path = tmp_path / "notes.numbers"
    path.write_text("notes")
    return path


def writeZipWithoutDocument(tmp_path: Path) -> Path:
    """Write a zip holding no IWA member, as an exported spreadsheet would be."""
    path = tmp_path / "sheet.numbers"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", "<workbook/>")
    return path


@pytest.mark.parametrize(
    ("prepare", "reason"),
    [
        (findAbsentPath, "does not exist"),
        (findDirectoryPath, "is a directory"),
        (writeTextFile, "not a zip archive"),
        (writeZipWithoutDocument, "holds none of the archives every Numbers document"),
    ],
)
def testCheckRefusesAFileItCannotCheckByNameAndReason(
    tmp_path: Path, prepare: Callable[[Path], Path], reason: str
) -> None:
    path = prepare(tmp_path)
    result = runner.invoke(app, ["check", str(path)])
    assert result.exit_code == 1
    assert str(path) in result.stderr
    assert reason in result.stderr
    assert "Traceback" not in result.output
    assert isinstance(result.exception, SystemExit)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
def testCheckRefusesAnUnreadableFileByNameAndReason(tmp_path: Path) -> None:
    locked = tmp_path / "locked.numbers"
    locked.write_bytes(baselinePath.read_bytes())
    locked.chmod(0)
    try:
        result = runner.invoke(app, ["check", str(locked)])
    finally:
        locked.chmod(0o600)
    assert result.exit_code == 1
    assert f"{locked} cannot be read (Permission denied)." in result.stderr


def testPythonDashMPybersRunsTheSameCommand(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["pybers", "check", str(baselinePath)])
    with pytest.raises(SystemExit) as exited:
        runpy.run_module("pybers", run_name="__main__")
    assert exited.value.code == 0
    assert "Readable: yes" in capsys.readouterr().out


def testTheCommandWithoutClickSaysWhichExtraInstallsIt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "click", None)
    monkeypatch.delitem(sys.modules, "pybers.cli._app")
    monkeypatch.delitem(sys.modules, "pybers.cli.check")
    with pytest.raises(SystemExit) as exited:
        main()
    assert "pip install 'pybers[cli]'" in str(exited.value.code)


def testHelpListsCheck() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "check" in result.stdout


def testEveryCheckShowsTheSheetsAndTablesByKindAndSize() -> None:
    result = runner.invoke(app, ["check", str(recordsPath)])
    lines = result.stdout.splitlines()
    styles = next(
        index for index, line in enumerate(lines) if line.startswith("Paragraph styles")
    )
    assert lines[lines.index("Sheets:") + 1:styles] == [
        "Sheet", "└ Table: 10 rows × 7 columns"
    ]


def testNamesListTheDocumentsSheetsAndTables() -> None:
    result = runner.invoke(app, ["check", "--names", str(recordsPath)])
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    assert "Sheet1" in lines
    assert "└ Table 1: 10 rows × 7 columns" in lines


@pytest.mark.parametrize(
    ("arguments", "environment"),
    [(["--debug"], {}), ([], {"PYBERS_DEBUG": "1"})],
    ids=["option", "environment"],
)
def testDebugRaisesAPybersErrorWithItsTraceback(
    tmp_path: Path, arguments: list[str], environment: dict[str, str]
) -> None:
    result = runner.invoke(
        app, [*arguments, "check", str(tmp_path / "absent.numbers")], env=environment
    )
    assert result.exit_code == 1
    assert isinstance(result.exception, pybers.PybersError)


def testDebugRaisesTheFailureAReportDescribes(tmp_path: Path) -> None:
    package = readPackage(baselinePath)
    for iwaFile in package.iwaFiles:
        iwaFile.archives[:] = [
            archive for archive in iwaFile.archives if archive.identifier != 1
        ]
        iwaFile.modified = True
    broken = tmp_path / "broken.numbers"
    writePackage(package, broken)
    result = runner.invoke(app, ["--debug", "check", str(broken)])
    assert "Readable: no" in result.stdout
    assert isinstance(result.exception, pybers.ReadError)


@pytest.mark.parametrize("arguments", [["--help"], ["check", "--help"], ["check"]])
def testHelpAndUsageErrorsDrawNoBordersBesideTheLogo(arguments: list[str]) -> None:
    logo = {line.rstrip() for line in renderPlain(formatLogo()).splitlines()}
    output = runner.invoke(app, arguments).output
    assert output.strip()
    drawn = [line for line in output.splitlines() if line not in logo]
    assert not set("".join(drawn)) & set("╭╮╰╯│─━┃┏┓┗┛")


def testANameInBracketsPrintsAsWritten() -> None:
    found = pybers.checkDocument(baselinePath)
    table = pybers.CheckTable("[draft]", 1, 1)
    sheets = (pybers.CheckSheet("[bold]Q3", (table,)),)
    printed = renderPlain(formatCheck(replace(found, sheets=sheets)))
    assert "\n[bold]Q3\n" in printed
    assert "└ [draft]: 1 row × 1 column" in printed


@pytest.mark.parametrize(
    ("savedBy", "shown"), [(None, "none"), (pybers.UNDETERMINED, "unknown")]
)
def testASavedVersionPrintsNoneWhenAbsentAndUnknownWhenUnreadable(
    savedBy: pybers.UNDETERMINED | None, shown: str
) -> None:
    found = replace(pybers.checkDocument(baselinePath), savedBy=savedBy)
    assert f"Saved with: {shown}\n" in renderPlain(formatCheck(found))


def testAPartPybersCouldNotDetermineReadsUnknown() -> None:
    found = replace(
        pybers.checkDocument(baselinePath),
        unrecognizedCellTypes=pybers.UNDETERMINED,
        sheets=pybers.UNDETERMINED,
        paragraphStyles=pybers.UNDETERMINED,
        characterStyles=pybers.UNDETERMINED,
        fonts=pybers.UNDETERMINED,
    )
    printed = renderPlain(formatCheck(found))
    assert "Unrecognized cell types: unknown\n" in printed
    assert printed.endswith(
        "Sheets: unknown\nParagraph styles: unknown\nCharacter styles: unknown\n"
        "Fonts: unknown\n"
    )


def testAWithheldMessageLeavesOnlyTheErrorType() -> None:
    failure = pybers.CheckFailure("KeyError", pybers.WITHHELD, ())
    found = replace(pybers.checkDocument(baselinePath), failure=failure)
    assert "Readable: no, KeyError\n" in renderPlain(formatCheck(found))


def testUnrecognizedCellsHangUnderTheirTableBadged() -> None:
    found = pybers.checkDocument(baselinePath)
    cells = (pybers.CheckCell("B7", 4), pybers.CheckCell("C9", 4))
    table = pybers.CheckTable(pybers.WITHHELD, 10, 5, cells)
    sheets = (pybers.CheckSheet(pybers.WITHHELD, (table,)),)
    printed = renderPlain(formatCheck(replace(
        found, sheets=sheets, paragraphStyles=(), characterStyles=(), fonts=()
    )))
    assert printed.endswith(
        "Sheets:\nSheet\n└ Table: 10 rows × 5 columns\n"
        "  ├ B7  UNRECOGNIZED  cell type 4\n  └ C9  UNRECOGNIZED  cell type 4\n"
        "Paragraph styles: none\nCharacter styles: none\nFonts: none\n"
    )


def testStylesAreCountedWithTheUnlistedApartAndNoName() -> None:
    styles = (
        pybers.CheckStyle(pybers.WITHHELD, True),
        pybers.CheckStyle(pybers.WITHHELD, False),
    )
    printed = renderPlain(formatCheck(replace(
        pybers.checkDocument(baselinePath), paragraphStyles=styles,
        characterStyles=styles[:1], fonts=(),
    )))
    assert printed.endswith(
        "Paragraph styles: 2 (1 + 1 unlisted)\nCharacter styles: 1\nFonts: none\n"
    )


def testNamesListEachStyleUnderItsCountTheUnlistedBadgedLast() -> None:
    result = runner.invoke(
        app, ["check", "--names", str(findDocumentPath("105-named-styles-base"))]
    )
    lines = result.stdout.splitlines()
    start = lines.index("Paragraph styles: 27 (8 + 19 unlisted)")
    assert lines[start + 1:start + 10] == [
        "Title", "Subtitle", "Heading", "Heading Red", "Body", "Caption",
        "Fixture Para", "Unused Para", "Default  UNLISTED ",
    ]


def testStyleNamesAreWithheldWithoutNames() -> None:
    result = runner.invoke(
        app, ["check", str(findDocumentPath("105-named-styles-base"))]
    )
    assert "Fixture Para" not in result.stdout


def testEachFacePrintsItsNameAndSourceUnderTheHeading() -> None:
    fonts = (
        pybers.CheckFont("Helvetica-Bold", pybers.TypefaceSource.CATALOG),
        pybers.CheckFont("BrandSans-Bold", None),
    )
    printed = renderPlain(formatCheck(replace(
        pybers.checkDocument(baselinePath), fonts=fonts
    )))
    assert printed.endswith("Fonts:\nHelvetica-Bold: catalog\nBrandSans-Bold: none\n")


def testEveryBadgeLevelHasAStyleInTheTheme() -> None:
    from pybers.cli._console import themeStyles
    from pybers.cli._report import BadgeLevel, formatBadge

    for level in BadgeLevel:
        badge = formatBadge("noted", level)
        assert (badge.plain, badge.style) == (" NOTED ", f"badge.{level}")
        assert f"badge.{level}" in themeStyles
