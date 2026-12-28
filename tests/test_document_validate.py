# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
When an edit fails: at once if never right, or on saving if a later edit may fix it.

`Document.validate` takes the path a save takes and stops before the file, so a long
session asks at any time what a save would say.
"""

from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath
from pybers import TrackStyle, TrackVisibility

hide: TrackStyle = TrackStyle(TrackVisibility.COLLAPSE)
bodyHidden: str = "cannot have every body row hidden"


def buildCosts() -> pybers.Document:
    """Return a created document whose table shows only its fourth row."""
    document = pybers.create("en_US")
    document.sheet().tableAdd("Costs", 4, 3).cell("A4").value = "Total"
    document.trackStyleUpdate("Sheet 1::Costs::1:3", hide)
    return document


def testAStateALaterEditPutsRightIsNoErrorUntilItIsSaved(tmp_path: Path) -> None:
    document = buildCosts()
    table = document.table()
    table.rowRemove(4)
    with pytest.raises(pybers.WriteError, match=bodyHidden):
        document.validate()
    with pytest.raises(pybers.WriteError, match=bodyHidden):
        document.save(tmp_path / "costs.numbers")
    assert not (tmp_path / "costs.numbers").exists()
    table.rowAdd(4)
    document.validate()
    document.save(tmp_path / "costs.numbers")
    assert pybers.open(tmp_path / "costs.numbers").table().rowCount == 4


def testAHeaderMadeOfTheLastVisibleRowIsJudgedOnSaving(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    table = document.sheet().tableAdd("Costs", 4, 3)
    document.trackStyleUpdate("Sheet 1::Costs::2:4", hide)
    table.headersSet(headerRows=1)
    with pytest.raises(pybers.WriteError, match=bodyHidden):
        document.save(tmp_path / "costs.numbers")


def testAFormHidingEveryRowIsJudgedOnSaving(tmp_path: Path) -> None:
    document = buildCosts()
    text = pybers.formatJsonForm(document).replace(
        '"trackStyles": {', '"trackStyles": {"4": {"visibility": "collapse"},'
    )
    rebuilt = pybers.parseJsonForm(text)
    assert isinstance(rebuilt, pybers.Document)
    with pytest.raises(pybers.WriteError, match=bodyHidden):
        rebuilt.save(tmp_path / "costs.numbers")


@pytest.mark.parametrize("stem", [
    "129h-filter-and-person-hide-a-row", "131b-pivot-tracks-hidden",
    "121f-drawables-grouped", "20-formula-shapes",
])
def testValidatingChangesNothing(stem: str, tmp_path: Path) -> None:
    path = findDocumentPath(stem)
    document = pybers.open(path)
    document.validate()
    document.validate()
    assert document == pybers.open(path)
    document.save(tmp_path / "validated.numbers")
    pybers.open(path).save(tmp_path / "plain.numbers")
    assert (tmp_path / "validated.numbers").read_bytes() == (
        tmp_path / "plain.numbers"
    ).read_bytes()


def testACreatedTableIsPlacedWhenItIsSavedNotWhenItIsValidated(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    first = document.sheet().tableAdd("First", 2, 2)
    document.sheet().tableAdd("Second", 2, 2)
    document.validate()
    assert document.table("Second").drawableStyle.top is None
    first.rowAdd(1, 10)
    document.save(tmp_path / "placed.numbers")
    saved = pybers.open(tmp_path / "placed.numbers")
    top = saved.table("Second").drawableStyle.top
    assert top is not None and top >= 12 * 24


def testALongSessionOfEditsSavesOnceItIsValid(tmp_path: Path) -> None:
    document = buildCosts()
    for count in range(3):
        document.sheet().tableAdd(f"More {count}", 3, 3)
        document.trackStyleUpdate(f"Sheet 1::More {count}::2", hide)
        document.validate()
        document.save(tmp_path / "session.numbers")
    reopened = pybers.open(tmp_path / "session.numbers")
    assert len(reopened.sheet().tables) == 4
    assert len(reopened.select("::*:hidden-row")) == 6
