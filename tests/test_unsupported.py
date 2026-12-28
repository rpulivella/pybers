# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What pybers cannot write is kept by a save, and stated wherever JSON does not hold it.
"""

import json
import warnings
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, runShowCommand

held: list[tuple[str, str, tuple[str, ...]]] = [
    ("129g-filter-hides-rows", "Sheet 1::Table 1", ("filter",)),
    ("131b-pivot-tracks-hidden", "Sheet 1::Table 1 Pivot", ("pivot table",)),
    ("131b-pivot-tracks-hidden", "Sheet 1::Table 1-1", ("categories",)),
    ("131b-pivot-tracks-hidden", "Sheet 1::Table 1", ()),
    ("59-conditions-relative-base", "Sheet 1::Relative", ("conditional highlighting",)),
    ("129-tracks-base", "Sheet 1::Table 1", ()),
]


@pytest.mark.parametrize(("stem", "name", "unsupported"), held)
def testATableStatesWhatPybersCannotWrite(
    stem: str, name: str, unsupported: tuple[str, ...], tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath(stem))
    assert document.table(name).unsupported == unsupported
    form = json.loads(pybers.formatJsonForm(document.table(name)))
    assert form["table"]["unsupported"] == list(unsupported)
    document.save(tmp_path / "kept.numbers")
    kept = pybers.open(tmp_path / "kept.numbers")
    assert kept.table(name).unsupported == unsupported


def testRebuildingADocumentWarnsOfWhatItLacks() -> None:
    form = pybers.formatJsonForm(
        pybers.open(findDocumentPath("59-conditions-relative-base"))
    )
    with pytest.warns(UserWarning) as caught:
        rebuilt = pybers.parseJsonForm(form)
    assert [str(each.message) for each in caught] == [
        "The table 'Relative' is built without its conditional highlighting, which "
        "pybers does not support."
    ]
    assert caught[0].filename == __file__
    assert isinstance(rebuilt, pybers.Document)
    assert rebuilt.table().unsupported == ()


def testRebuildingADocumentThatLacksNothingWarnsOfNothing() -> None:
    form = pybers.formatJsonForm(pybers.open(findDocumentPath("129-tracks-base")))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        pybers.parseJsonForm(form)


@pytest.mark.parametrize("selector", [(), ("*::Table 1",)])
def testShowStatesBesideItsJsonWhatThatDoesNotHold(selector: tuple[str, ...]) -> None:
    path = findDocumentPath("129g-filter-hides-rows")
    result = runShowCommand(path, *selector, "--output-format", "json")
    assert "Unsupported: Sheet 1::Table 1  filter" in result.stderr
    assert json.loads(result.stdout)
    assert "Unsupported" not in runShowCommand(path, *selector).stderr
