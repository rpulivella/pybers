# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What every edit to a drawable keeps, over each type and document Numbers made.

PYB-271 AC 8, 9 and 17: an edit keeps every property it does not state, stating a
drawable's current properties writes nothing, and a lock rejects every edit but its
unlocking.
"""

from collections.abc import Callable
from dataclasses import fields, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import pybers
from conftest import findDocumentPath
from pybers import DrawableStyle
from pybers._persistence import readPackage
from pybers._persistence.difference import listPackageDifferences
from pybers.drawable.drawables import iterateDrawables

# Shapes of every kind, lines, text boxes, images cropped and not, groups and a chart.
documents = (
    "34-shape", "35-image", "33-textbox", "43-stroke-dashes", "44-line-ends",
    "121h-drawables-group-rotated", "121r-drawables-group-member-deleted",
    "121x-drawables-group-flipped-rotated-member-deleted",
    "122-shapes-inserted", "123-lines-inserted", "124-images-described",
    "70-retirement-template-15-4",
)


def listUnlocked(
    document: pybers.Document
) -> list[tuple[pybers.DrawableReference, pybers.DrawableOther]]:
    return [
        (pybers.DrawableReference(sheet.name, each.identifier), each)
        for sheet in document.sheets
        for each, groups in iterateDrawables(sheet.drawables)
        if each.identifier is not None and not any(
            held.drawableStyle.lock for held in (each, *groups)
        )
    ]


@pytest.mark.parametrize("name", documents)
def testStatingWhatEachDrawableShowsWritesNothing(name: str, tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath(name))
    stated = 0
    for reference, drawable in listUnlocked(document):
        for field in fields(DrawableStyle):
            value = getattr(drawable.drawableStyle, field.name)
            if value is None:
                continue
            style: Any = DrawableStyle(**{field.name: value})
            try:
                changes = document.drawableStyleUpdate(str(reference), style)
            except pybers.WriteError as exc:
                # A property its type does not take is rejected, never written.
                assert "offers no" in str(exc)
                continue
            assert not changes.changed, f"{reference} {field.name}"
            stated += 1
    assert stated
    document.save(tmp_path / "same.numbers")
    assert listPackageDifferences(
        readPackage(findDocumentPath(name)), readPackage(tmp_path / "same.numbers")
    ) == []


@pytest.mark.parametrize("name", documents)
def testMovingEachDrawableKeepsEverythingElseAboutThemAll(
    name: str, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath(name))
    before = {
        str(reference): drawable for reference, drawable in listUnlocked(document)
        if reference.identifier in {
            each.identifier for sheet in document.sheets for each in sheet.drawables
        } and not isinstance(drawable, pybers.DrawableUnknown)
    }
    for reference, drawable in before.items():
        left = drawable.drawableStyle.left
        assert left is not None
        document.drawableStyleUpdate(reference, DrawableStyle(left=left + 10))
    document.save(tmp_path / "moved.numbers")
    after = {
        str(reference): drawable for reference, drawable
        in listUnlocked(pybers.open(tmp_path / "moved.numbers"))
    }
    for reference, drawable in before.items():
        moved, left = after[reference], drawable.drawableStyle.left
        assert moved.drawableStyle.left is not None and left is not None
        assert float(moved.drawableStyle.left - left) == pytest.approx(10, abs=0.001)
        assert replace(moved, drawableStyle=drawable.drawableStyle) == drawable
        assert replace(moved.drawableStyle, left=left) == drawable.drawableStyle


locked, shape = "121m-drawables-locked", "Sheet 1::#907476"
red = pybers.CharacterStyle(textColor=pybers.Color.parse("#ff0000ff"))
edits: dict[str, Callable[[pybers.Document, str], object]] = {
    "place": lambda d, s: d.drawableStyleUpdate(s, DrawableStyle(left=0)),
    "edge": lambda d, s: d.drawableStyleUpdate(s, DrawableStyle(rightEdge=0)),
    "size": lambda d, s: d.drawableStyleUpdate(s, DrawableStyle(width=9)),
    "rotation": lambda d, s: d.drawableStyleUpdate(s, DrawableStyle(rotate=9)),
    "order": lambda d, s: d.drawableStyleUpdate(s, DrawableStyle(zIndex=1)),
    "opacity": lambda d, s: d.drawableStyleUpdate(
        s, DrawableStyle(opacity=Decimal("0.5"))
    ),
    "border": lambda d, s: d.drawableStyleUpdate(
        s, pybers.parseDrawableStyle("border: 2pt solid #ff0000ff")
    ),
    "unlocking with another change": lambda d, s: d.drawableStyleUpdate(
        s, DrawableStyle(lock=False, left=0)
    ),
    "text": lambda d, s: d.drawableSet(s, "Lorem"),
    "paragraph style": lambda d, s: d.drawableParagraphStyleUpdate(
        s, pybers.ParagraphStyle(fontSize=9)
    ),
    "character style": lambda d, s: d.drawableCharacterStyleUpdate(s, red),
    "removal": lambda d, s: d.drawableRemove(s),
}


@pytest.mark.parametrize("edit", edits)
@pytest.mark.parametrize(("name", "selector"), [
    (locked, shape), ("121k-drawables-group-locked", "Sheet 1::@group::@shape"),
])
def testALockRejectsEveryEditAndNamesItsUnlocking(
    name: str, selector: str, edit: str
) -> None:
    document = pybers.open(findDocumentPath(name))
    before = document.sheet().drawables
    with pytest.raises(pybers.WriteError, match="lock: false"):
        edits[edit](document, selector)
    assert document.sheet().drawables == before


@pytest.mark.parametrize("edit", [each for each in edits if "unlocking" not in each])
def testAnUnlockedDrawableTakesEachEdit(edit: str) -> None:
    document = pybers.open(findDocumentPath(locked))
    document.drawableStyleUpdate(shape, DrawableStyle(lock=False))
    before = document.sheet().drawables
    edits[edit](document, shape)
    assert document.sheet().drawables != before
