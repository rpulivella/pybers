# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's paragraph style through a save, a fill, a copy, a move and a structural edit.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from test_cell_set_style import saveAndReopen

import pybers
from pybers import (
    CellValueFill,
    FormulaReferenceRelocation,
    ParagraphStyle,
    ParagraphStyleApplied,
    TextAlign,
)

styled: ParagraphStyleApplied = ParagraphStyleApplied(
    "Lorem", ParagraphStyle(textAlign=TextAlign.CENTER)
)
named: FormulaReferenceRelocation = FormulaReferenceRelocation.PRESERVE_NAMED_CELL


def createStyled(tmp_path: Path, saved: bool) -> tuple[pybers.Document, Path]:
    """Return a table `T` whose B2 is styled, saved and reopened first if `saved`."""
    path = tmp_path / "styled.numbers"
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=5, cols=5)
    document.paragraphStyleAdd(
        "Lorem", ParagraphStyle(fontSize=20), source="pybers-base"
    )
    document.cellSet("Sheet 1::T::B2", "Lorem ipsum", paragraphStyle=styled)
    if saved:
        document.save(path)
        document = pybers.open(path)
    return document, path


type TableEdit = Callable[[pybers.Table], object]

# Each edit, and where B2's style lands after it.
edits: dict[str, tuple[TableEdit, str]] = {
    "save": (lambda table: None, "B2"),
    "fill": (lambda table: table.cellsFill(
        "B2", "B2:B4", references=named,
        values=CellValueFill.REPEAT_SOURCE_VALUE,
    ), "B4"),
    "copy": (lambda table: table.cellsCopy("B2", "D4", references=named), "D4"),
    "move": (lambda table: table.cellsMove("B2", "D3", references=named), "D3"),
    "row added": (lambda table: table.rowAdd(1), "B3"),
    "row removed": (lambda table: table.rowRemove(1), "B1"),
    "column added": (lambda table: table.columnAdd(1), "C2"),
    "column removed": (lambda table: table.columnRemove(1), "A2"),
}


@pytest.mark.parametrize("saved", [False, True], ids=["unsaved", "saved"])
@pytest.mark.parametrize("edit", list(edits))
def testAParagraphStyleSurvivesEachEdit(
    tmp_path: Path, edit: str, saved: bool
) -> None:
    document, path = createStyled(tmp_path, saved)
    change, landed = edits[edit]
    change(document.sheets[0].tables[0])
    assert document.sheets[0].tables[0].cell(landed).paragraphStyle == styled
    assert saveAndReopen(document, path).cell(landed).paragraphStyle == styled
