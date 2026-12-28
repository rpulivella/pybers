# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What uses a style or a font is answered from the document as edited, saved or not.
"""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from pybers import ParagraphStyle
from pybers.addressing.reference import (
    FontReference,
    NamedStyleKind,
    NamedStyleReference,
)

mine: NamedStyleReference = NamedStyleReference(NamedStyleKind.PARAGRAPH, "Mine")
georgia: FontReference = FontReference("Georgia")
place: str = "Sheet 1::Costs::A1"


def openStyled(path: Path) -> pybers.Document:
    """Return a saved document whose cell and text box follow a style of its own."""
    document = pybers.create("en_US")
    document.paragraphStyleAdd(
        "Mine", ParagraphStyle(fontSize=Decimal(20)), source="pybers-base"
    )
    document.sheet().tableAdd("Costs", 2, 2).cell("A1").value = "Lorem ipsum"
    document.cellSet(place, paragraphStyle="Mine")
    document.save(path)
    return pybers.open(path)


def holdDocument(document: pybers.Document, path: Path) -> pybers.Document:
    return document


def saveDocument(document: pybers.Document, path: Path) -> pybers.Document:
    document.save(path)
    return document


def saveAndOpen(document: pybers.Document, path: Path) -> pybers.Document:
    return pybers.open(saveDocument(document, path)._sourcePath or path)


def listUsers(
    document: pybers.Document, reference: NamedStyleReference | FontReference
) -> list[str]:
    return [str(each.reference) for each in document.dependentsFind(reference)]


@pytest.mark.parametrize("settle", [holdDocument, saveDocument, saveAndOpen])
def testWhatUsesAStyleOrAFontFollowsEachEdit(
    settle: Callable[[pybers.Document, Path], pybers.Document], tmp_path: Path
) -> None:
    path = tmp_path / "styled.numbers"
    document = openStyled(path)
    assert listUsers(document, mine) == [place]
    document.cellSet(place, paragraphStyle="pybers-base")
    document.cellParagraphStyleUpdate(place, ParagraphStyle(font="Georgia"))
    document = settle(document, path)
    assert listUsers(document, mine) == []
    assert listUsers(document, georgia) == [place]
    assert georgia in document.select("@font")
    document.paragraphStyleRemove("Mine")
