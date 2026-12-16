# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""`pybers create`, and `pybers add` for a sheet or a table, starting from nothing."""

from decimal import Decimal
from pathlib import Path

import pytest
from click.testing import Result

import pybers
from conftest import removeGutter, runCommand


@pytest.fixture
def budget(tmp_path: Path) -> Path:
    """Return a document the command line made, holding the empty sheet `Budget`."""
    path = tmp_path / "budget.numbers"
    assert runCommand("create", path).exit_code == 0
    assert runCommand("add", path, "@sheet::Budget").exit_code == 0
    return path


def runTableAdd(path: Path, selector: str, *options: str) -> Result:
    return runCommand("add", path, selector, "--rows", "4", "--columns", "3", *options)


def testACreatedDocumentHoldsOneEmptySheetInItsLocale(tmp_path: Path) -> None:
    path = tmp_path / "neu.numbers"
    runCommand("create", path, "--locale", "de_DE")
    document = pybers.open(path)
    assert document.localeIdentifier == "de_DE"
    assert [(each.name, each.tables) for each in document.sheets] == [("Sheet 1", [])]


def testCreateNeverReplacesAFile(budget: Path) -> None:
    before = budget.read_bytes()
    result = runCommand("create", budget)
    assert result.exit_code != 0
    assert "already exists" in result.stderr
    assert budget.read_bytes() == before


def testATableIsAddedWhereItsStylePlacesIt(budget: Path) -> None:
    result = runTableAdd(
        budget, "Budget::@table::Q3", "--drawable-style", "left: 360pt; top: 180pt"
    )
    assert removeGutter(result.stdout).splitlines()[:2] == [
        "▌Tables", "Table: Budget::Q3  z-index 1  4 rows × 3 columns",
    ]
    style = pybers.open(budget).table("Budget::Q3").drawableStyle
    assert (style.left, style.top) == (Decimal(360), Decimal(180))


def testATableGivenNoPlaceLandsBelowTheLast(budget: Path) -> None:
    runTableAdd(budget, "Budget::@table::First")
    runTableAdd(budget, "Budget::@table::Second")
    first, second = (each.drawableStyle for each in pybers.open(budget).sheet(2).tables)
    assert first.top == 0
    assert isinstance(first.height, Decimal)
    assert second.top is not None and second.top > first.height


def testANameHoldingASeparatorIsReadEscaped(budget: Path) -> None:
    runCommand("add", budget, "@sheet::a\\:\\:b")
    runTableAdd(budget, "a\\:\\:b::@table::c\\:\\:d")
    sheet = pybers.open(budget).sheet(pybers.SheetReference("a::b"))
    assert [each.name for each in sheet.tables] == ["c::d"]
    assert "Sheet: a::b" in runCommand("show", budget, "@sheet::a\\:\\:b").stdout


def testATextBoxIsAddedWithItsTextPlaceAndStyle(budget: Path) -> None:
    result = runCommand(
        "add", budget, "Budget::@text-box", "Lorem ipsum", "--drawable-style",
        "left: 72pt; top: 72pt; width: 160pt", "--paragraph-style", "pybers-heading",
    )
    (box,) = pybers.open(budget).sheet(2).drawables
    assert isinstance(box, pybers.DrawableTextBox)
    assert removeGutter(result.stdout).splitlines()[:2] == [
        "▌Drawables", f"Text box: Budget::#{box.identifier}  z-index 1",
    ]
    style = box.drawableStyle
    assert box.text == "Lorem ipsum"
    assert (style.left, style.top, style.width) == (
        Decimal(72), Decimal(72), Decimal(160)
    )
    assert box.richText.paragraphs[0].paragraphStyle.name == "pybers-heading"


def testATextBoxGivenNoPlacePrintsTheOneItTook(budget: Path) -> None:
    result = runCommand("add", budget, "Budget::@text-box", "Lorem ipsum")
    assert "left: 0pt; top: 0pt; width: auto" in result.stdout


@pytest.mark.parametrize(("arguments", "cause"), [
    (("Budget::@text-box",), "A text box requires text"),
    (("Budget::@text-box", "Lorem", "--rows", "1"), "--rows applies only to a table"),
    (("@sheet::New", "Lorem"), "TEXT applies only to a text box"),
    (("Budget::@image", "Lorem"), "type `image` is not supported"),
    (("Budget::@oval", "Lorem"), "The choices are @table, @text-box"),
    (("Budget::@table::Q3",), "Provide --rows and --columns"),
    (("Budget::Q3", "--rows", "1", "--columns", "1"), "states no kind of part"),
    (("Budget::@table::Q*", "--rows", "1", "--columns", "1"), "states no kind of part"),
    (("Budget::@table::Q3::A1",), "states no kind of part"),
    (("@sheet::Budget",), "already exists"),
    (("@sheet::New", "--rows", "1"), "--rows applies only to a table"),
    (("@sheet::New", "--source", "Body"), "--source applies only to a named style"),
    (("No::@table::Q3", "--rows", "1", "--columns", "1"), "No"),
    (("Budget::@table::Q3", "--rows", "0", "--columns", "1"), "--rows"),
    (("Budget::@table::Q3", "--rows", "1", "--columns", "1", "--drawable-style",
      "width: 300pt"), "is not supported"),
])
def testAPartThatCannotBeAddedIsRejected(
    budget: Path, arguments: tuple[str, ...], cause: str
) -> None:
    before = budget.read_bytes()
    result = runCommand("add", budget, *arguments)
    assert result.exit_code != 0
    assert cause in " ".join(result.stderr.split())
    assert budget.read_bytes() == before


def testAPreviewCreatesAndAddsNothing(budget: Path, tmp_path: Path) -> None:
    before = budget.read_bytes()
    assert runTableAdd(budget, "Budget::@table::Q3", "--preview").exit_code == 0
    assert budget.read_bytes() == before
    runCommand("create", tmp_path / "never.numbers", "--preview")
    assert not (tmp_path / "never.numbers").exists()


@pytest.mark.parametrize("command", ["create", "set"])
def testAnUnknownRegionIsRejectedWithAnExample(
    budget: Path, tmp_path: Path, command: str
) -> None:
    path = tmp_path / "new.numbers" if command == "create" else budget
    result = runCommand(command, path, "--locale", "xx")
    assert result.exit_code == 1
    assert "such as `de_DE`" in result.stderr
    assert "--help" not in result.stderr


@pytest.mark.parametrize(("environment", "locale"), [
    ({"LANG": "de_DE.UTF-8"}, "de_DE"),
    ({"LANG": "de_DE.UTF-8", "LC_NUMERIC": "fr_CA.UTF-8"}, "fr_CA"),
    ({"LANG": "de_DE.UTF-8", "LC_ALL": "ja_JP"}, "ja_JP"),
    ({"LANG": "C.UTF-8"}, "en_US"),
    ({}, "en_US"),
])
def testACreatedDocumentTakesTheMachinesLocale(
    environment: dict[str, str], locale: str, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("LC_ALL", "LC_NUMERIC", "LANG"):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    result = runCommand("create", tmp_path / "new.numbers")
    assert f"Locale: {locale}" in result.stdout
    assert pybers.open(tmp_path / "new.numbers").localeIdentifier == locale


def testCreatePrintsWhatCheckNamesWithoutTheBugReport(tmp_path: Path) -> None:
    path = tmp_path / "new.numbers"
    created = removeGutter(runCommand("create", path).stdout)
    checked = removeGutter(runCommand("check", path, "--names").stdout)
    start = checked.index("▌Sheets")
    assert created.partition("\n")[2].strip() == checked[start:].strip()
    assert "protobuf" not in created
