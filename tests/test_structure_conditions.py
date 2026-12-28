# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Conditional highlighting rewritten through a structural edit, as Numbers rewrites it.

Ten edits across `57-conditions-*` and `59-conditions-relative-*`, each rule
compared by content and each cell by the rule it names.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from structurefacts import (
    readConditionalRules,
)

import pybers
from conftest import findDocumentPath

conditionalMeasurements: dict[
    str, tuple[str, str, Callable[[pybers.Table], object]]
] = {
    "57-conditions-row-inserted": (
        "57-structure-rejections-base", "Conditions", lambda table: table.rowAdd(3)
    ),
    "57-conditions-row-deleted": (
        "57-structure-rejections-base", "Conditions", lambda table: table.rowRemove(3)
    ),
    "57-conditions-column-inserted": (
        "57-structure-rejections-base", "Conditions", lambda table: table.columnAdd(2)
    ),
    "57-conditions-column-deleted": (
        "57-structure-rejections-base", "Conditions",
        lambda table: table.columnRemove(3),
    ),
    "59-conditions-relative-row-inserted": (
        "59-conditions-relative-base", "Relative", lambda table: table.rowAdd(3)
    ),
    "59-conditions-relative-row-deleted": (
        "59-conditions-relative-base", "Relative", lambda table: table.rowRemove(3)
    ),
    "59-conditions-relative-column-inserted": (
        "59-conditions-relative-base", "Relative", lambda table: table.columnAdd(2)
    ),
    "59-conditions-relative-column-b-deleted": (
        "59-conditions-relative-base", "Relative",
        lambda table: table.columnRemove(2),
    ),
    "59-conditions-relative-column-a-deleted": (
        "59-conditions-relative-base", "Relative",
        lambda table: table.columnRemove(1),
    ),
    "59-conditions-relative-column-c-deleted": (
        "59-conditions-relative-base", "Relative",
        lambda table: table.columnRemove(3),
    ),
}


@pytest.mark.parametrize("name", sorted(conditionalMeasurements))
def testConditionalHighlightingIsRewrittenAsNumbersRewritesIt(
    name: str, tmp_path: Path
) -> None:
    """A moved rule is renewed, a broken one copied per cell, an added line inherits."""
    source, tableName, edit = conditionalMeasurements[name]
    document = pybers.open(findDocumentPath(source))
    edit(document.sheet(1).table(tableName))
    target = tmp_path / f"{name}.numbers"
    document.save(target)
    assert readConditionalRules(target, tableName) == readConditionalRules(
        findDocumentPath(name), tableName
    )


@pytest.mark.parametrize("insert", [
    lambda table: table.rowAdd(2), lambda table: table.rowAdd(3, 2),
    lambda table: table.columnAdd("B"), lambda table: table.columnAdd("A", 2),
], ids=["row", "rows", "column", "columns"])
def testAnAddedCellsHighlightingIsKnownBeforeTheSave(
    insert: Callable[[pybers.Table], None], tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath("59-conditions-relative-base"))
    table = document.table()
    held = len(table.select(":conditional"))
    insert(table)
    highlighted = table.select(":conditional")
    assert len(highlighted) > held
    document.save(tmp_path / "inserted.numbers")
    saved = pybers.open(tmp_path / "inserted.numbers").table()
    assert saved.select(":conditional") == highlighted
    assert {
        address: cell._conditions for address, cell in saved.cells.items()
        if cell._conditions
    } == {
        address: cell._conditions for address, cell in table.cells.items()
        if cell._conditions
    }
