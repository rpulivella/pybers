# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The one check a model value passes: as an edit takes it, and again as a save writes it.

An edit's own check is a convenience, since a script can reach the model around it. The
save is the only way into a file, so each value here goes around the edits.
"""

import dataclasses
import inspect
import re
from annotationlib import Format
from collections.abc import Callable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import ClassVar, TypeAliasType

import pytest

import pybers
from pybers import (
    CellStyle,
    DrawableStyle,
    ParagraphStyle,
    ParagraphStyleApplied,
)
from pybers._family import listFamilyMembers
from pybers.validation import (
    SupportsValidate,
    Validated,
    ValueRule,
    buildNumberRule,
    findNoRejection,
)


def createDocument() -> pybers.Document:
    document = pybers.create("en_US")
    document.sheet().tableAdd("Lorem", rows=2, cols=2).cell("A1").value = "Lorem"
    document.sheet().textBoxAdd("Lorem", DrawableStyle(left=200, top=0))
    return document


def setDrawable(document: pybers.Document, style: DrawableStyle) -> None:
    """Assign a drawable to its sheet, which no edit call sees."""
    sheet = document.sheet()
    stated = {
        each.name: getattr(style, each.name) for each in dataclasses.fields(style)
        if getattr(style, each.name) is not None
    }
    (held,) = sheet.drawables
    sheet.drawables = (dataclasses.replace(
        held, drawableStyle=dataclasses.replace(held.drawableStyle, **stated)
    ),)


def setNamedStyle(document: pybers.Document, style: ParagraphStyle) -> None:
    """Replace a named style's properties in the document's own styles."""
    styles = document.styles
    document.styles = dataclasses.replace(styles, paragraphStyles=tuple(
        dataclasses.replace(each, properties=style) if each.name == "pybers-prose"
        else each for each in styles.paragraphStyles
    ))


@pytest.mark.parametrize(("bypass", "place", "cause"), [
    (lambda document: setDrawable(document, DrawableStyle(opacity=5)),
     "Sheet 1::#1000", "An opacity of 500%"),
    (lambda document: setDrawable(document, DrawableStyle(width=-5)),
     "Sheet 1::#1000", "width cannot be negative"),
    (lambda document: setNamedStyle(document, ParagraphStyle(fontSize=0)),
     "@paragraph-style::pybers-prose", "font size must be greater than 0"),
    (lambda document: document.table().cell("A1")._cellStyleRequest(
        CellStyle(padding=-4)), "Sheet 1::Lorem::A1", "padding cannot be negative"),
    (lambda document: document.table().cell("A1")._paragraphStyleRequest(
        ParagraphStyleApplied("pybers-prose", ParagraphStyle(indentLeft=-5))),
     "Sheet 1::Lorem::A1", "left indent cannot be negative"),
    (lambda document: setattr(document.table(), "_tableStyle", dataclasses.replace(
        document.table().tableStyle, tableTitle="yes")),
     "Sheet 1::Lorem", "is not a `bool`"),
])
def testASaveRejectsAnInvalidValueNoEditSaw(
    tmp_path: Path, bypass: Callable[[pybers.Document], object], place: str, cause: str
) -> None:
    document = createDocument()
    bypass(document)
    path = tmp_path / "invalid.numbers"
    with pytest.raises(pybers.WriteError, match=cause) as raised:
        document.save(path)
    assert str(raised.value).startswith(f"`{place}` cannot be saved. ")
    assert not path.exists()


@dataclasses.dataclass(frozen=True, slots=True)
class Shadow(Validated):
    """A type with rules, as a later feature would write one."""

    blur: Decimal | None = None
    angle: Decimal | None = None

    rules: ClassVar[Mapping[str, ValueRule]] = {
        "blur": buildNumberRule("blur", Decimal(0)), "angle": findNoRejection,
    }


def testAValueTheDocumentHoldsIsKeptWhileAnotherChanges() -> None:
    held = Shadow(blur=Decimal(-5))
    Shadow(blur=Decimal(-5), angle=Decimal(30)).validate(held)
    with pytest.raises(pybers.WriteError, match="A blur cannot be negative"):
        Shadow(blur=Decimal(-6)).validate(held)


def testATypeWithAFieldAndNoRuleFailsAsItIsDefined() -> None:
    with pytest.raises(TypeError, match="these differ: color"):
        class Glow(Shadow):
            color: str


def testEveryValidatedTypeIsWhatTheProtocolAsks() -> None:
    value: SupportsValidate = Shadow()
    value.validate()


def testATypeThatStatesNoRulesFailsAsItIsDefined() -> None:
    with pytest.raises(TypeError, match="these differ: color"):
        class Glow(Validated):
            color: str


def listEditTypes() -> set[type]:
    """Return every pybers dataclass a public edit takes, from its annotations."""
    found: set[type] = set()
    for owner in (pybers.Document, pybers.Sheet, pybers.Table):
        for name, method in inspect.getmembers(owner, inspect.isfunction):
            if name.startswith("_") or not name.endswith(("Add", "Set", "Update")):
                continue
            annotations = inspect.get_annotations(method, format=Format.STRING)
            annotations.pop("return", None)
            for each in re.findall(r"[A-Z]\w+", " ".join(annotations.values())):
                named = getattr(pybers, each, None)
                # A family such as `CellFormat` is an alias over each of its members.
                kinds = listFamilyMembers(named) if isinstance(
                    named, TypeAliasType
                ) else (named,)
                found.update(
                    kind for kind in kinds
                    if isinstance(kind, type) and dataclasses.is_dataclass(kind)
                )
    return found


def testEveryTypeAnEditTakesChecksItsOwnValues() -> None:
    unchecked = {
        each.__name__ for each in listEditTypes()
        if not issubclass(each, Validated) and "__post_init__" not in vars(each)
    }
    # A color checks its components in its own `__init__`.
    assert unchecked == {"Color"}
