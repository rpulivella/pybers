# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers show`, run the way a person or an agent at a command line runs it.

`20-formula-shapes` holds `Table 1` on each of its two sheets and `Table 2` on the
first alone, and its `A11` holds `=SUM(A1:A10)`. `81-control-formats` holds a cell
for each control, a slider in `A1` and a pop-up menu in `I1`.
"""

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from click.testing import CliRunner

import pybers
from conftest import (
    copyDocument,
    findDocumentPath,
    findLines,
    listShownFields,
    removeGutter,
    renderPlain,
    runShowCommand,
)
from pybers.cli._app import app
from pybers.cli.show import (
    formatCell,
    formatControl,
    formatFormat,
    formatSheet,
    formatTable,
)

runner: CliRunner = CliRunner()

shapesPath: Path = findDocumentPath("20-formula-shapes")
controlsPath: Path = findDocumentPath("81-control-formats")
# The closing section of the named styles the parts shown follow, printed once.
namedStylesMarker: str = "▌Named styles"
# A field printing under a short label beside the field it qualifies, only when set.
shortLabels: dict[str, str] = {"paragraphStyleInherited": "Inherits"}


def readFingerprint(path: Path) -> tuple[tuple[str, str, int], ...]:
    """Return every file of a document with its digest and modification time."""
    files = sorted(path.rglob("*")) if path.is_dir() else [path]
    return tuple(
        (str(each), hashlib.sha256(each.read_bytes()).hexdigest(),
         each.stat().st_mtime_ns)
        for each in files if each.is_file()
    )


def testADocumentShowsItsLocaleThenEachSheetInFullThenItsNamedStyles() -> None:
    result = runShowCommand(shapesPath)
    styles = pybers.open(shapesPath).styles
    assert result.exit_code == 0
    assert removeGutter(result.stdout).splitlines()[:6] == [
        "Locale: en_US", "", "▌Sheets", "Sheet: Sheet 1  2 tables", "",
        "  Table: Sheet 1::Table 1  z-index 1  12 rows × 8 columns  26 cells",
    ]
    assert "▌Named styles" in result.stdout.splitlines()
    named = [
        each for each in findLines(result, "Paragraph style")
        if each.startswith("Paragraph style: @paragraph-style::")
    ]
    assert len(named) == len(styles.paragraphStyles)
    assert len(findLines(result, "Character style")) == len(styles.characterStyles)
    assert findLines(result, "Sheet") == [
        "Sheet: Sheet 1  2 tables", "Sheet: Sheet 2  1 table",
    ]
    assert len(findLines(result, "Cell")) == sum(
        len(table.cells) for sheet in pybers.open(shapesPath).sheets
        for table in sheet.tables
    )


@pytest.mark.usefixtures("withoutFonts")
def testACellFoldsItsFieldsOntoLinesUnderIt() -> None:
    result = runShowCommand(shapesPath, "Sheet 1::Table 1::A11")
    assert result.exit_code == 0
    assert removeGutter(result.stdout).split("\n\n")[0].splitlines() == [
        "▌Cells",
        "Cell: Sheet 1::Table 1::A11",
        "  Value: 55   Kind: number   Formula text: =SUM(A1:A10)   Value cached: true",
        "  Format: number (automatic)   Control: none",
        "  Cell style: none",
        "  Cell style computed: background: none; padding: 4pt; vertical-align: top; "
        "text-wrap: wrap",
        "  Paragraph style: none   Inherits: Table Style 2",
        "  Rich text: none",
        "  Borders: none",
        "  Unrecognized type code: none",
        "  Drawable style computed: left-edge: 0pt; top-edge: unknown; "
        "right-edge: 98pt; bottom-edge: unknown; center-x: 49pt; "
        "center-y: unknown; content-width: 89.65pt; content-height: unknown",
    ]


def testACellFollowingItsNamedStyleExactlyPrintsNoComputedTextStyle() -> None:
    result = runShowCommand(shapesPath, "Sheet 1::Table 1::A11")
    assert findLines(result, "Paragraph style computed") == []
    assert "Paragraph style: @paragraph-style::Table Style 2" in result.stdout


def testACellOverridingItsNamedStylePrintsItsComputedTextStyle(
    tmp_path: Path,
) -> None:
    path = createOverriddenCell(tmp_path)
    result = runShowCommand(path, "Sheet 1::T::A1")
    assert "font-size: 14pt" in findLines(result, "Paragraph style computed")[0]


def createOverriddenCell(tmp_path: Path) -> Path:
    """Return a saved created document whose `T::A1` overrides its font size."""
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    document.cellSet(
        "Sheet 1::T::A1", "Lorem", paragraphStyle=pybers.ParagraphStyle(fontSize=14)
    )
    document.save(tmp_path / "overridden.numbers")
    return tmp_path / "overridden.numbers"


def testACellPrintsItsCellStyleAsItsTextForm() -> None:
    path = findDocumentPath("98b-cell-box-styles")
    result = runShowCommand(path, "Sheet 1::Table 1::B1")
    lines = removeGutter(result.stdout).splitlines()
    assert "  Cell style: background: #ffd60aff" in lines


def testACellsFieldsFollowTheNamesAndOrderOfItsJsonForm(tmp_path: Path) -> None:
    path = createOverriddenCell(tmp_path)
    form = json.loads(pybers.formatJsonForm(
        pybers.open(path).sheet("Sheet 1").table("T").cell("A1")
    ))["table"]["cells"][0]
    keys = [key for key in form if key not in ("address", "formula")]
    index = keys.index("presentation")
    keys[index:index + 1] = list(form["presentation"])
    expected = [
        shortLabels.get(key) or re.sub(r"(?<!^)(?=[A-Z])", " ", key).capitalize()
        for key in keys if key not in shortLabels or form[key] is not None
    ]
    shown = runShowCommand(path, "Sheet 1::T::A1").stdout.split("\n\n")[0]
    # Where the cell shows comes from its table's rows and columns, not the cell.
    assert [label for label, _ in listShownFields(shown)[1:]] == [
        *expected, "Drawable style computed"
    ]


@pytest.mark.parametrize(("address", "control"), [
    ("A1", "slider; minimum: 0; maximum: 200; increment: 5"),
    ("I1", 'pop-up-menu; items: "Item 1", "Item 2", "Item 3"; '
           "starts-with-first-item: false"),
    ("J1", "star-rating"),
])
def testAControlShowsEverySettingItHolds(address: str, control: str) -> None:
    result = runShowCommand(controlsPath, f"::Table 1::{address}")
    assert findLines(result, "Control") == [f"Control: {control}"]


def testAControlsSettingsAreNamedAndOrderedAsItsJsonForm() -> None:
    control = pybers.open(controlsPath).table("Table 1").cell("I1").presentation.control
    family, *keys = json.loads(pybers.formatJsonForm(control))
    line = findLines(runShowCommand(controlsPath, "::Table 1::I1"), "Control")[0]
    assert family == "controlType"
    found = [line.index(f"{re.sub(r'(?<!^)(?=[A-Z])', '-', key).lower()}: ")
             for key in keys]
    assert found == sorted(found)


formatStems: tuple[str, ...] = (
    "11-value-types-noformats", "12-number-currency", "13-number-percent",
    "14-number-date", "15-number-duration-formats",
    "16-number-scientific-numeralsystems", "17-number-custom",
    "54-format-star-rating", "81-control-formats",
)


def listPresentations() -> list[pybers.CellPresentation]:
    """Return how each cell of the format documents shows its value."""
    return [cell.presentation for stem in formatStems
            for _, _, cell in pybers.open(findDocumentPath(stem)).cellsIterate()]


def testEveryFormatShowsAsATextFormItReadsBack() -> None:
    for presentation in listPresentations():
        shown = presentation.format
        line = formatFormat(shown)
        if shown is None:
            assert line == "none"
        elif isinstance(shown, pybers.CellFormatUnknown):
            assert line.startswith("unknown; format-type: ")
        else:
            assert pybers.parseCellFormat(line) == shown, line


def testEveryControlShowsAsATextFormItReadsBack() -> None:
    for presentation in listPresentations():
        control = presentation.control
        line = formatControl(control)
        if isinstance(control, pybers.CellControlUnknown):
            assert line.startswith("unknown; interaction-type: ")
        else:
            assert pybers.parseCellControl(line) == control, line


def testATableShowsItsSizeAndCellCountOnOneLineThenEachCell() -> None:
    lines = removeGutter(runShowCommand(shapesPath, "*::Table 2").stdout).splitlines()
    assert lines[:2] == [
        "▌Tables", "Table: Sheet 1::Table 2  z-index 2  10 rows × 5 columns  1 cell"
    ]
    assert lines[lines.index("") + 1] == "  Cell: Sheet 1::Table 2::A1"


def testATablesBandsShowWhenItHasThem() -> None:
    table = pybers.create("en_US").sheet().tableAdd("Headers", 4, 3)
    table.headersSet(headerRows=1, footerRows=2)
    assert renderPlain(formatTable(table)).splitlines()[0] == (
        "Table: Sheet 1::Headers  z-index 1  4 rows × 3 columns  "
        "1 header row, 2 footer rows"
    )


def testATableShowsItsLinesUnderItsOwnLineEachPastingBack() -> None:
    document = pybers.create("en_US")
    table = document.sheet().tableAdd("Lines", 2, 2)
    document.trackStyleUpdate("Sheet 1::Lines::1:2", pybers.TrackStyle(height=24))
    lines = renderPlain(formatTable(table)).splitlines()
    assert lines[1:8] == [
        "  Drawable style: width: 144pt; height: 48pt",
        "  Drawable style computed: left-edge: 0pt; top-edge: 0pt; right-edge: 144pt; "
        "bottom-edge: 48pt;",
        "  center-x: 72pt; center-y: 24pt",
        "  Table style:",
        "    table-outline: hidden 0.35pt solid #000000ff",
        "    table-title: false",
        "    table-outline-title: false",
    ]
    declarations = "; ".join(line.strip() for line in lines[5:19])
    assert pybers.parseTableStyle(declarations, table.tableStyle) == table.tableStyle


def testATableListsEachOfItsMerges() -> None:
    result = runShowCommand(findDocumentPath("22-merge-2x2"), "*::Table 1")
    assert removeGutter(result.stdout).splitlines()[:2] == [
        "▌Tables", "Table: Sheet 1::Table 1  z-index 1  2 rows × 13 columns  "
        "merges A1:B1, C1:D1, E1:F1, G1:H1, I1:J1  18 cells"
    ]


def testASheetHoldingNoTablesShowsItsNameAlone() -> None:
    printed = renderPlain(formatSheet(pybers.Sheet(name="Empty")))
    assert printed.splitlines() == ["Sheet: Empty"]


def testAFormatASaveHasNotChosenReadsUnknown() -> None:
    cell = pybers.open(shapesPath).sheet("Sheet 1").table("Table 1").cell("A1")
    cell.value = "text"
    assert cell.presentation.format == pybers.CellFormatAutomatic()
    shown = listShownFields(renderPlain(formatCell(cell)))
    assert ("Format", "unknown (automatic)") in shown


def testASheetShowsEachOfItsTablesIndentedUnderIt() -> None:
    result = runShowCommand(shapesPath, "Sheet 1")
    lines = removeGutter(result.stdout).splitlines()
    assert lines[:4] == [
        "▌Sheets", "Sheet: Sheet 1  2 tables", "",
        "  Table: Sheet 1::Table 1  z-index 1  12 rows × 8 columns  26 cells",
    ]
    assert [line.split("  ")[1] for line in lines
            if line.startswith("  Table: ")] == [
        "Table: Sheet 1::Table 1", "Table: Sheet 1::Table 2",
    ]


def testARangeShowsOnlyTheCellsWithinIt() -> None:
    result = runShowCommand(shapesPath, "Sheet 1::Table 1::A1:C3")
    assert removeGutter(result.stdout).splitlines()[:2] == [
        "▌Ranges", "Range: Sheet 1::Table 1::A1:C3  3 cells"
    ]
    assert findLines(result, "Cell") == [
        "Cell: Sheet 1::Table 1::A1",
        "Cell: Sheet 1::Table 1::A2",
        "Cell: Sheet 1::Table 1::A3",
    ]


@pytest.mark.usefixtures("withoutFonts")
def testARangeHoldingNothingShowsItsNameAlone() -> None:
    result = runShowCommand(shapesPath, "::Table 2::B2:C4")
    assert removeGutter(result.stdout).splitlines() == [
        "▌Ranges", "Range: Sheet 1::Table 2::B2:C4",
        "  Drawable style computed: left-edge: 98pt; top-edge: unknown; "
        "right-edge: 294pt; bottom-edge: unknown; center-x: 196pt; "
        "center-y: unknown",
    ]


@pytest.mark.parametrize(("selector", "part"), [
    (None, lambda document: document),
    ("Sheet 1", lambda document: [document.sheet("Sheet 1")]),
    ("*::Table 2", lambda document: [document.table("Table 2")]),
    ("Sheet 1::Table 1::A11", lambda document: [
        document.sheet("Sheet 1").table("Table 1").cell("A11")
    ]),
    ("Sheet 1::Table 1::A1:C3, Sheet 2", lambda document: [
        (document.sheet("Sheet 1").table("Table 1"), pybers.CellRange.parse("A1:C3")),
        document.sheet("Sheet 2"),
    ]),
    ("Q*", lambda document: []),
])
def testJsonIsTheFormTheLibraryWritesForWhatIsSelected(
    selector: str | None, part: Callable[[pybers.Document], object]
) -> None:
    expected = pybers.formatJsonForm(part(pybers.open(shapesPath)))
    arguments = [shapesPath] if selector is None else [shapesPath, selector]
    result = runShowCommand(*arguments, "--output-format", "json")
    assert result.exit_code == 0
    assert result.stdout == expected + "\n"


def testJsonOfSeveralPartsReadsBackAsEachPart() -> None:
    result = runShowCommand(shapesPath, "::A1, Sheet 2", "--output-format", "json")
    parts = pybers.parseJsonForm(result.stdout)
    assert isinstance(parts, list)
    assert [type(each).__name__ for each in parts] == ["Cell", "Cell", "Cell", "Sheet"]


def testSeveralMatchesEachPrintAsTheyPrintAlone() -> None:
    together = runShowCommand(shapesPath, "*::Table 2, ::A11").stdout
    alone = [
        runShowCommand(shapesPath, each).stdout.split(namedStylesMarker)[0].rstrip()
        for each in ("*::Table 2", "::A11")
    ]
    assert together.split(namedStylesMarker)[0].rstrip() == "\n\n".join(alone)
    assert together.count(namedStylesMarker) == 1


def testAPatternMatchingNothingPrintsNothing() -> None:
    result = runShowCommand(shapesPath, "Q*")
    assert result.exit_code == 0
    assert result.stdout == ""


def testASelectorSelectingNothingIsRejectedWithWhatTheDocumentHolds() -> None:
    result = runShowCommand(shapesPath, "Ledger")
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.splitlines() == [
        "pybers show: 'Ledger' selects no sheet in this document. The sheets are "
        "'Sheet 1' and 'Sheet 2'.",
    ]


def testAMalformedSelectorIsRejectedAtTheColumnItGoesWrong() -> None:
    result = runShowCommand(shapesPath, "Sheet 1::Table 1[kind=nmber]")
    assert result.exit_code == 1
    assert result.stderr.startswith(
        "pybers show: 'nmber' is not a value of `[kind]`. The closest is number."
    )


def testACellOutsideItsTableIsRejectedWithTheTablesSize() -> None:
    result = runShowCommand(shapesPath, "::Table 2::F1")
    assert result.exit_code == 1
    assert result.stderr.splitlines() == [
        "pybers show: F1 is outside Table 2, which is 10 rows by 5 columns.",
    ]


def testAMissingDocumentIsRejected(tmp_path: Path) -> None:
    missing = tmp_path / "missing.numbers"
    result = runShowCommand(missing)
    assert result.exit_code == 1
    assert result.stderr.splitlines() == [
        f"pybers show: {missing} does not exist. Nothing was read."
    ]


@pytest.mark.parametrize("selector", [
    "Sheet 1", "*::Table 2", "::Table 2::B2:C4", "::Table 2::B3", "Ledger", "::A1",
])
def testShowNeverWritesTheDocument(tmp_path: Path, selector: str) -> None:
    working = copyDocument("20-formula-shapes", tmp_path)
    before = readFingerprint(working)
    runShowCommand(working, selector)
    runShowCommand(working, selector, "--output-format", "json")
    assert readFingerprint(working) == before
    assert sorted(tmp_path.iterdir()) == [working]


def testTheHelpShowsAConditionInItsExampleSelector() -> None:
    result = runner.invoke(app, ["show", "--help"], terminal_width=200)
    assert "[kind=number]" in result.stdout


def testARichTextCellPrintsNoComputedTextStyle(tmp_path: Path) -> None:
    path = createOverriddenCell(tmp_path)
    document = pybers.open(path)
    document.cellCharacterStyleUpdate(
        'Sheet 1::T::A1:text("Lor")', pybers.parseCharacterStyle("font-weight: bold")
    )
    document.save()
    result = runShowCommand(path, "Sheet 1::T::A1")
    assert findLines(result, "Paragraph style computed") == []


def readSheetLines(stem: str) -> list[str]:
    """Return the lines `show` prints for a measurement's one sheet section."""
    result = runShowCommand(findDocumentPath(stem))
    assert result.exit_code == 0
    lines = removeGutter(result.stdout).splitlines()
    return lines[lines.index("▌Sheets") + 1:lines.index("▌Named styles")]


def testASheetCountsEachTypeOfDrawableItPlaces() -> None:
    assert readSheetLines("121p-drawables-grouped-apart")[0] == (
        "Sheet: Sheet 1  1 table  4 shapes  1 group"
    )


def findIdentifiers(stem: str) -> list[int | None]:
    """Return each drawable's identifier on a measurement's sheet, back to front."""
    return [
        each.identifier
        for each in pybers.open(findDocumentPath(stem)).sheet().drawables
    ]


def testASheetShowsItsDrawablesBackToFrontAmongItsTables() -> None:
    parts = [
        each.strip() for each in readSheetLines("121d-drawables-sent-to-back")
        if each.strip().startswith(("Table:", "Shape:"))
    ]
    sentBack, first = findIdentifiers("121d-drawables-sent-to-back")[:2]
    assert parts[:3] == [
        f"Shape: Sheet 1::#{sentBack}  z-index 1  rectangle",
        "Table: Sheet 1::Table 1  z-index 2  2 rows × 3 columns",
        f"Shape: Sheet 1::#{first}  z-index 3  rectangle",
    ]


def testAGroupShowsItsMembersBeneathItByTheirOwnReferences() -> None:
    sheet = pybers.open(findDocumentPath("121f-drawables-grouped")).sheet()
    group = sheet.drawables[1]
    assert isinstance(group, pybers.DrawableGroup)
    lines = readSheetLines("121f-drawables-grouped")
    shown = lines.index(f"  Group: Sheet 1::#{group.identifier}  z-index 3  3 members")
    assert lines[shown + 4] == (
        f"    Shape: Sheet 1::#{group.drawables[0].identifier}  z-index 1  rectangle"
    )


def testADrawableShowsItsStyleAsCssDeclarations() -> None:
    lines = readSheetLines("121l-drawables-rotated")
    rotated = findIdentifiers("121l-drawables-rotated")[3]
    shape = lines.index(f"  Shape: Sheet 1::#{rotated}  z-index 5  rectangle")
    assert lines[shape + 1] == (
        "    Drawable style: left: 820pt; top: 40pt; width: 120pt; height: 80pt; "
        "rotate: 30deg; background: #000000ff; padding: 4pt; vertical-align: middle; "
        "text-wrap: wrap; border: hidden"
    )


def testADrawablesTextShowsWithASliceUnderItsOwnReference() -> None:
    lines = readSheetLines("121-drawables-base")
    shape = findIdentifiers("121-drawables-base")[0]
    assert (
        '      Paragraph: "A, input as shape 1 at 540,40, 120 by 80"   '
        f"Slice: Sheet 1::#{shape}:slice(0:40)   Paragraph style: Label"
    ) in lines


def readSelectedLines(stem: str, selector: str) -> list[str]:
    """Return the lines `show` prints for what a selector matches in a measurement."""
    result = runShowCommand(findDocumentPath(stem), selector)
    assert result.exit_code == 0, result.output
    return removeGutter(result.stdout).splitlines()


def testASelectorsDrawablesPrintUnderOneDrawablesSection() -> None:
    lines = readSelectedLines("121f-drawables-grouped", "Sheet 1::@drawable")
    assert [each for each in lines if each.startswith("▌")] == [
        "▌Tables", "▌Drawables", "▌Named styles",
    ]
    assert "Group: Sheet 1::#907823  z-index 3  3 members" in lines


def testAMembersPrintedReferencePastesBackAsASelector() -> None:
    lines = readSelectedLines("121f-drawables-grouped", "Sheet 1::#907817")
    assert lines[1] == "Shape: Sheet 1::#907817  z-index 2  rectangle"


def testADrawablesSliceShowsItsTextUnderSlices() -> None:
    lines = readSelectedLines(
        "121f-drawables-grouped", 'Sheet 1::#907817:text("shape")'
    )
    assert lines[:2] == [
        "▌Slices", 'Text: "shape"   Slice: Sheet 1::#907817:slice(12:17)',
    ]


def testADrawablesJsonFormIsWrittenWhole() -> None:
    result = runShowCommand(
        findDocumentPath("121f-drawables-grouped"), "Sheet 1::#907817:slice(0:1)",
        "--output-format", "json",
    )
    assert json.loads(result.stdout)[0]["identifier"] == 907817


def testAnImagePrintsItsFileAndItsDescription() -> None:
    lines = readSelectedLines("124-images-described", "Sheet 1::#907253")
    assert lines[1] == "Image: Sheet 1::#907253  z-index 2  orientation-test.png"
    assert '  Description: "Orientation test, described by recipe"' in lines
