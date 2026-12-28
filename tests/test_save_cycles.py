# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every document holds the same contents however many times it is opened and saved.

A save that writes exactly what it opened proves every later one, since each starts from
the same contents. An edited document is saved once first, which settles its edit.
"""

from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import allDocuments, readArchiveBodies
from pybers._persistence import readPackage


@pytest.mark.parametrize("path", allDocuments, ids=lambda path: path.stem)
def testADocumentIsSavedAsItWasOpened(path: Path, tmp_path: Path) -> None:
    first, second = tmp_path / "first.numbers", tmp_path / "second.numbers"
    document = pybers.open(path)
    document.save(first)
    assert readArchiveBodies(readPackage(first)) == readArchiveBodies(readPackage(path))
    table = document.sheets[0].tableAdd("Cycled", 3, 3)
    table.cell("A1").value = "Lorem ipsum"
    table.cell("B2").value = Decimal("1.5")
    table.cell("C3").formulaSet("=SUM(B2:B2)")
    document.save(first)
    pybers.open(first).save(second)
    assert readArchiveBodies(readPackage(second)) == (
        readArchiveBodies(readPackage(first))
    )
