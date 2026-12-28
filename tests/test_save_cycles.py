# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every document reads the same after each of three saves, contents and style alike.

The JSON form is compared, which holds everything a caller can read from a document.
"""

from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import allDocuments

saveCount: int = 3


def findFirstDifference(before: str, after: str) -> str | None:
    """Return the first line that differs between two forms, or None when alike."""
    if before == after:
        return None
    return next((
        f"{first.strip()} became {second.strip()}"
        for first, second in zip(before.splitlines(), after.splitlines(), strict=False)
        if first != second
    ), "one form is longer")


@pytest.mark.parametrize("edited", [False, True], ids=["untouched", "edited"])
@pytest.mark.parametrize("path", allDocuments, ids=lambda path: path.stem)
def testADocumentReadsTheSameAfterEachSave(
    path: Path, edited: bool, tmp_path: Path
) -> None:
    document = pybers.open(path)
    if edited:
        table = document.sheet(document.sheets[0].name).tableAdd("Cycled", 3, 3)
        table.cell("A1").value = "Lorem ipsum"
        table.cell("B2").value = Decimal("1.5")
        table.cell("C3").formulaSet("=SUM(B2:B2)")
        # A first save settles what Numbers computes, such as a format left Automatic.
        document.save(tmp_path / "edited.numbers")
        document = pybers.open(tmp_path / "edited.numbers")
    form = pybers.formatJsonForm(document)
    for count in range(saveCount):
        saved = tmp_path / f"{count}.numbers"
        document.save(saved)
        assert findFirstDifference(form, pybers.formatJsonForm(document)) is None
        document = pybers.open(saved)
        assert findFirstDifference(form, pybers.formatJsonForm(document)) is None
