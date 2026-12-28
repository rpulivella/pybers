# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A JSON form builds a table through the calls a script makes, and reaches nothing else.

Each malformed form here is one valid form with a single part changed.
"""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import pybers


def buildFormTree() -> dict[str, Any]:
    """Return the form of a table of four rows by three columns holding a merge."""
    document = pybers.create("en_US")
    table = document.sheet().tableAdd("Costs", 4, 3)
    table.cell("A1").value = "Item"
    table.mergeAdd("B2:C2")
    tree: dict[str, Any] = json.loads(pybers.formatJsonForm(document))
    return tree


def setPart(key: str, value: object) -> Callable[[dict[str, Any]], None]:
    """Return a change giving a table's form one part."""
    def applyPart(table: dict[str, Any]) -> None:
        table[key] = value

    return applyPart


def addCellTwice(table: dict[str, Any]) -> None:
    table["cells"].append(copy.deepcopy(table["cells"][0]))


def moveCellOutside(table: dict[str, Any]) -> None:
    table["cells"][0]["address"] = "Z99"


hide: dict[str, str] = {"visibility": "collapse"}


@pytest.mark.parametrize(("change", "place"), [
    (setPart("trackSizes", {"0": 50}), "trackSizes.0"),
    (setPart("trackSizes", {"99": 50}), "trackSizes.99"),
    (setPart("trackSizes", {"D": 50}), "trackSizes.D"),
    (setPart("trackSizes", {"2:3": 50}), "trackSizes.2:3"),
    (setPart("trackSizes", {"2": -5}), "trackSizes.2"),
    (setPart("trackStyles", {"0": hide}), "trackStyles.0"),
    (setPart("trackStyles", {"99": hide}), "trackStyles.99"),
    (setPart("trackStyles", {"A1": hide}), "trackStyles.A1"),
    (setPart("trackStyles", {"2": {"visibility": "filter"}}), "trackStyles.2"),
    (setPart("mergeRanges", [{"extent": "B9:C9"}]), "mergeRanges[0]"),
    (setPart("mergeRanges", [{"extent": "B2:C2"}, {"extent": "B2:B3"}]),
     "mergeRanges[1]"),
    (setPart("headers", {"headerRows": 4, "headerColumns": 0, "footerRows": 0}),
     "headers"),
    (setPart("rowCount", 0), "tables[0]"), (setPart("colCount", 1001), "tables[0]"),
    (moveCellOutside, "cells[0]"), (addCellTwice, "cells[1]"),
])
def testAPartNoScriptCouldMakeIsRejectedWhereItSits(
    change: Callable[[dict[str, Any]], None], place: str
) -> None:
    tree = buildFormTree()
    change(tree["document"]["sheets"][0]["tables"][0])
    with pytest.raises(pybers.JsonFormError) as raised:
        pybers.parseJsonForm(json.dumps(tree))
    assert place in str(raised.value)


def testAValueNumbersCouldHoldIsJudgedWhenItIsSaved(tmp_path: Path) -> None:
    tree = buildFormTree()
    tree["document"]["sheets"][0]["tables"][0]["cells"][0]["cellStyle"] = {
        "background": None, "padding": -5, "verticalAlign": None, "textWrap": None
    }
    document = pybers.parseJsonForm(json.dumps(tree))
    assert isinstance(document, pybers.Document)
    with pytest.raises(pybers.WriteError, match="A padding cannot be negative"):
        document.save(tmp_path / "costs.numbers")
    assert not (tmp_path / "costs.numbers").exists()
