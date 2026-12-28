# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What a type annotation or an archive states a second time agrees with its declaration.

Every other list of drawable properties or table lines is computed from its declaration.
"""

import dataclasses

from pybers.drawable.drawables import (
    DrawableStyle,
    drawableStyleProperties,
    positionFields,
    readOnlyFields,
)
from pybers.interchange._tree import jsonFormReadOnly
from pybers.table._tablestyle import lineFields
from pybers.table.tablestyle import TableLine, TableStyle, tableLines


def testEveryDrawablePropertyIsDeclared() -> None:
    fields = dataclasses.fields(DrawableStyle)
    assert {each.name for each in fields} == set(drawableStyleProperties)
    assert {
        each.name for each in fields if each.metadata.get(jsonFormReadOnly)
    } == {*positionFields, *readOnlyFields}


def testEveryTableLineIsDeclaredAndStored() -> None:
    assert set(tableLines) == set(lineFields) == {
        each.name for each in dataclasses.fields(TableStyle) if each.type is TableLine
    }
    assert {name: visible is not None for name, (visible, _) in lineFields.items()} == (
        dict(tableLines)
    )
