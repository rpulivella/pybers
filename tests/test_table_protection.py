# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table that something unsupported relies on keeps its rows, columns and headers.

pybers cannot write a filter, a category, a pivot or a chart, and a filter finds its
column by position, so removing one to its left would leave it filtering another.
"""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath

changes: dict[str, Callable[[pybers.Table], object]] = {
    "rows cannot be added": lambda table: table.rowAdd(2),
    "rows cannot be removed": lambda table: table.rowRemove(2),
    "columns cannot be added": lambda table: table.columnAdd("B"),
    "columns cannot be removed": lambda table: table.columnRemove("A"),
    "headers cannot change": lambda table: table.headersSet(
        headerRows=table.headers.headerRows + 1
    ),
}
relied: list[tuple[str, str, str]] = [
    ("129g-filter-hides-rows", "Sheet 1::Table 1", "has a filter"),
    ("131b-pivot-tracks-hidden", "Sheet 1::Table 1 Pivot", "is a pivot table"),
    ("131b-pivot-tracks-hidden", "Sheet 1::Table 1", "is the source of a pivot table"),
    ("131b-pivot-tracks-hidden", "Sheet 1::Table 1-1", "has categories"),
    ("70-retirement-template-15-4", "Data::Data", "is the source of a chart"),
]


@pytest.mark.parametrize("change", changes)
@pytest.mark.parametrize(("stem", "name", "cause"), relied)
def testAChangeToATableSomethingReliesOnIsRejected(
    stem: str, name: str, cause: str, change: str
) -> None:
    document = pybers.open(findDocumentPath(stem))
    before = pybers.formatJsonForm(document)
    with pytest.raises(pybers.PybersError) as caught:
        changes[change](document.table(name))
    assert f"`{name}` {cause}, which pybers does not support, so its {change}." in (
        str(caught.value)
    )
    assert pybers.formatJsonForm(document) == before


def testATableNothingReliesOnTakesEveryChange(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("70-retirement-template-15-4"))
    document.table("Retirement::Life Plans").rowAdd(3)
    document = pybers.open(findDocumentPath("129-tracks-base"))
    for name, change in changes.items():
        if name != "headers cannot change":
            change(document.table())
    document.save(tmp_path / "changed.numbers")


def testATableIsFreeOnceItsChartIsRemoved(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("70-retirement-template-15-4"))
    document.drawableRemove("Retirement::@chart")
    document.table("Data::Data").rowAdd(3)
    document.save(tmp_path / "freed.numbers")


def testAValueInAFilteredTableIsStillWritten(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("129g-filter-hides-rows"))
    document.table().cell("A1").value = Decimal(7)
    document.save(tmp_path / "written.numbers")
