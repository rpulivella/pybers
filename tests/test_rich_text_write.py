# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Writing a cell's rich text: a storage built from nothing reads back as it was."""

from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath


@pytest.mark.parametrize("stem", [
    "117b-rich-text-styled", "117c-rich-text-styles-chosen",
    "118b-rich-text-collapsed", "32-named-styles", "03-text-multiline",
])
def testRichTextBuiltFromItsJsonFormReadsBackAfterASave(
    stem: str, tmp_path: Path
) -> None:
    source = pybers.open(findDocumentPath(stem))
    built = pybers.parseJsonForm(pybers.formatJsonForm(source))
    assert isinstance(built, pybers.Document)
    saved = tmp_path / f"{stem}.numbers"
    built.save(saved)
    written = pybers.open(saved)
    assert [
        cell.richText for sheet in written.sheets for table in sheet.tables
        for cell in table.cells.values()
    ] == [
        cell.richText for sheet in source.sheets for table in sheet.tables
        for cell in table.cells.values()
    ]
