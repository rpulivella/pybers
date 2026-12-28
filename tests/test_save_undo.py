# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A document is whole after `validate` and after a failed save, whatever was edited.

The whole model is compared, each private field included, by walking it rather than by
naming what a save changes, so a field a save starts to change is covered as it stands.
"""

import dataclasses
from collections.abc import Callable
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any

import pytest

import pybers
from conftest import findDocumentPath
from pybers import CellBorderPosition, CellStyle, DrawableStyle, ParagraphStyle

place: str = "Sheet 1::Table 1"
relative: pybers.FormulaReferenceRelocation = (
    pybers.FormulaReferenceRelocation.PRESERVE_RELATIVE_POSITION
)


def readState(value: Any, seen: dict[int, int]) -> object:
    """Return everything a model object holds, an object met before by its order.

    The package is compared by its members' bytes elsewhere, and only as present here.
    """
    if value is None or isinstance(value, str | int | float | Decimal | bytes | Enum):
        return value
    if id(value) in seen:
        return ("seen", seen[id(value)])
    seen[id(value)] = len(seen)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return (type(value).__name__, [
            (each.name, getattr(value, each.name) is not None
             if each.name == "_package"
             else readState(getattr(value, each.name), seen))
            for each in dataclasses.fields(value)
        ])
    if isinstance(value, dict | frozendict):
        return [
            (readState(key, seen), readState(each, seen))
            for key, each in value.items()
        ]
    if isinstance(value, list | tuple):
        return [readState(each, seen) for each in value]
    if isinstance(value, set | frozenset):
        return sorted(str(each) for each in value)
    return str(type(value))


def addStyle(document: pybers.Document) -> None:
    document.paragraphStyleAdd(
        "Mine", ParagraphStyle(fontSize=Decimal(20)),
        source=document.styles.paragraphStyles[0].name,
    )
    document.cellSet(f"{place}::A1", paragraphStyle="Mine")


def addSheet(document: pybers.Document) -> None:
    document.sheetAdd("Another").tableAdd("New", 2, 2).cell("A1").value = "new"


def updateTracks(document: pybers.Document) -> None:
    document.trackStyleUpdate(
        f"{place}::2", pybers.TrackStyle(pybers.TrackVisibility.COLLAPSE)
    )
    document.table(place).rowAdd(1)


edits: dict[str, Callable[[pybers.Document], object]] = {
    "none": lambda document: None,
    "named style": addStyle,
    "sheet": addSheet,
    "table": lambda document: document.sheet().tableAdd("New", 2, 2),
    "text box": lambda document: document.sheet().textBoxAdd("Lorem ipsum"),
    "tracks": updateTracks,
    "value": lambda document: document.cellSet(f"{place}::A1", "edited"),
    "formula": lambda document: document.table(place).cell("E6").formulaSet("=1+1"),
    "cell style": lambda document: document.cellStyleUpdate(
        f"{place}::A1", CellStyle(padding=Decimal(9))
    ),
    "borders": lambda document: document.cellBordersSet(
        f"{place}::A1:B2", CellBorderPosition.ALL, width=2
    ),
    "merge": lambda document: document.table(place).mergeAdd("B3:C4"),
    "copy": lambda document: document.table(place).cellsCopy(
        "A1", "B3", references=relative
    ),
    "move": lambda document: document.table(place).cellsMove(
        "A3", "B3", references=relative
    ),
    "size": lambda document: document.drawableStyleUpdate(
        place, DrawableStyle(width=Decimal(600))
    ),
    "locale": lambda document: document.localeSet("de_DE"),
}


def openDocument(kind: str) -> pybers.Document:
    """Return a document read from a file, or one created and never saved."""
    if kind == "read":
        return pybers.open(findDocumentPath("129-tracks-base"))
    document = pybers.create("en_US")
    table = document.sheet().tableAdd("Table 1", 6, 5)
    table.cell("A1").value = "Item"
    table.cell("A3").value = Decimal(3)
    return document


@pytest.mark.parametrize("kind", ["read", "created"])
@pytest.mark.parametrize("edit", edits)
def testValidatingLeavesEveryFieldAsItWas(
    edit: str, kind: str, tmp_path: Path
) -> None:
    document = openDocument(kind)
    edits[edit](document)
    before = readState(document, {})
    document.validate()
    assert readState(document, {}) == before
    document.save(tmp_path / "saved.numbers")
    pybers.open(tmp_path / "saved.numbers")


@pytest.mark.parametrize("edit", edits)
def testAFailedSaveLeavesEveryFieldAsItWasAndCanBeRetried(
    edit: str, tmp_path: Path
) -> None:
    document = openDocument("created")
    edits[edit](document)
    before = readState(document, {})
    with pytest.raises(pybers.WriteError, match="is not a directory"):
        document.save(tmp_path / "missing" / "saved.numbers")
    assert readState(document, {}) == before
    document.save(tmp_path / "saved.numbers")
    pybers.open(tmp_path / "saved.numbers")


def testADocumentHoldsANewTablesTextStyleThroughoutItsSave(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("00-baseline"))
    document.sheet().tableAdd("New", 2, 2).cell("A1").value = "Lorem ipsum"
    before = document.styles
    assert pybers.formatJsonForm(document)
    document.save(tmp_path / "saved.numbers")
    assert document.styles == before
    assert pybers.open(tmp_path / "saved.numbers").styles == before
    document.paragraphStyleUpdate("pybers-base", ParagraphStyle(fontSize=Decimal(20)))
