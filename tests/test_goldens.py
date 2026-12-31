# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every golden rebuilt from its builder and compared, archive by archive, with its file.

`--golden-write` writes each selected golden from its builder instead, the one way a
golden is made. Narrow it with `-k`.
"""

import dataclasses
import shutil
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest
from golden.builders import (
    GoldenBuilder,
    GoldenCase,
    GoldenTableCase,
    buildCaseTable,
    buildGolden,
    buildTableCases,
    findBuilder,
    findFirstTable,
    findGoldenLabel,
    goldens,
    readMeasuredCells,
)
from test_writer import listArchiveDifferences

import pybers
from conftest import findDocumentPath, goldenDirectory
from pybers._persistence import readPackage
from tools.local.lib.golden_expected import buildExpectedValues


def testEveryGoldenHasExactlyOneBuilder() -> None:
    names = [builder.name for builder in goldens]
    assert len(names) == len(set(names))
    assert sorted(names) == sorted(
        path.stem for path in goldenDirectory.glob("*.numbers")
    )


# No builder sees this machine's fonts, so no golden can depend on them.
@pytest.mark.usefixtures("withoutFonts")
@pytest.mark.parametrize("builder", goldens, ids=lambda builder: builder.name)
def testEachGoldenIsWhatItsBuilderWrites(
    builder: GoldenBuilder, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    built = buildGolden(builder, tmp_path)
    if request.config.getoption("--golden-write"):
        shutil.copyfile(built, goldenDirectory / f"{builder.name}.numbers")
        pytest.skip(f"wrote {builder.name}.numbers")
    golden = readPackage(goldenDirectory / f"{builder.name}.numbers")
    differences = listArchiveDifferences(golden, readPackage(built))
    assert not differences, "\n  ".join(differences)


def listUnexplainedGoldens(builders: tuple[GoldenBuilder, ...]) -> list[str]:
    """Return each golden whose start and stated reason disagree.

    One from a fixture or measurement names a ticket or a reason, and a created one
    names neither.
    """
    return [
        builder.name for builder in builders
        if (builder.source is None) == bool(builder.sourceReason)
    ]


def testEveryGoldenFromANumbersDocumentStatesWhy() -> None:
    assert listUnexplainedGoldens(goldens) == []


def testAGoldenFromAMeasurementNamingNoReasonIsCaught() -> None:
    unexplained = GoldenBuilder("99-unexplained", "00-baseline", lambda document: None)
    explained = dataclasses.replace(
        unexplained, name="99-explained", sourceReason="PYB-1"
    )

    assert listUnexplainedGoldens((unexplained, explained)) == ["99-unexplained"]


def testACreatedGoldenNamingAReasonIsCaught() -> None:
    created = GoldenBuilder(
        "99-created", None, lambda document: None, sourceReason="PYB-1"
    )

    assert listUnexplainedGoldens((created,)) == ["99-created"]


def listStaleLabels(builder: GoldenBuilder, golden: Path) -> list[str]:
    """Return each measured cell whose label no longer says what it holds."""
    assert builder.source is not None, f"{builder.name} is labeled but has no source"
    sourceTable = findFirstTable(pybers.open(findDocumentPath(builder.source)))
    source = readMeasuredCells(sourceTable)
    built = readMeasuredCells(findFirstTable(pybers.open(golden)))
    return [str(address) for address, measured in built.items()
            if measured.label != findGoldenLabel(source[address], measured)]


@pytest.mark.parametrize(
    "builder", [
        builder for builder in goldens
        if builder.labeled and builder.source is not None
    ],
    ids=lambda builder: builder.name,
)
def testEveryLabelDescribesItsCell(builder: GoldenBuilder) -> None:
    golden = goldenDirectory / f"{builder.name}.numbers"
    assert listStaleLabels(builder, golden) == []


def testALabelLeftBehindByAnEditIsCaught(tmp_path: Path) -> None:
    builder = findBuilder("12-currency-written-by-pybers")
    working = tmp_path / "stale.numbers"
    shutil.copyfile(goldenDirectory / f"{builder.name}.numbers", working)
    document = pybers.open(working)
    findFirstTable(document).cell("A1").value = Decimal(5)
    document.save()
    assert listStaleLabels(builder, working) == ["A1"]


def testTheExpectationsFindLabelsInExactlyTheLabeledGoldens() -> None:
    found = {
        builder.name for builder in goldens
        if any(cell.label for table in buildExpectedValues(
            goldenDirectory / f"{builder.name}.numbers").tables for cell in table.cells)
    }
    assert found == {builder.name for builder in goldens if builder.labeled}


def testACaseTableWrapsEachLabelBeneathItsCaseThenAnEmptyColumn() -> None:
    document = pybers.create("en_US")
    def buildValueSetter(value: Decimal) -> Callable[[pybers.Document, str], None]:
        def applyValue(doc: pybers.Document, at: str) -> None:
            doc.cellSet(at, value)

        return applyValue

    cases = tuple(
        GoldenCase(f"set to {value}", buildValueSetter(value))
        for value in (Decimal(1), Decimal(2))
    )
    buildCaseTable(document, "Cases", cases)
    table = document.sheet().table("Cases")
    row1 = [table.cell(row=1, col=col).value for col in (1, 2, 3)]
    labels = [table.cell(row=2, col=col) for col in (1, 2, 3)]
    assert row1 == [Decimal(1), Decimal(2), None]
    assert [label.value for label in labels] == ["set to 1", "set to 2", "empty"]
    assert {label.cellStyle for label in labels} == {
        pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP)
    }


def testATableCaseShowsEverySectionAndItsLabelInATableBeside() -> None:
    document = pybers.create("en_US")
    case = GoldenTableCase("Untouched: lorem", lambda doc, table: None)
    buildTableCases(document, (case,))
    table = document.sheet().table(pybers.escapeSelectorName("Untouched: lorem"))
    label = document.sheet().table(
        pybers.escapeSelectorName("Untouched: lorem label")
    ).cell("A1")
    assert table.headers == pybers.TableHeaders(1, 1, 1)
    assert not table.tableStyle.tableTitle
    assert [table.cell(each).value for each in ("B1", "A2", "B4")] == [
        "header", "side", "footer"
    ]
    assert label.value == "Untouched: lorem"
    assert label.mergeAnchored is not None
    assert str(label.mergeAnchored.extent) == "A1:C1"
