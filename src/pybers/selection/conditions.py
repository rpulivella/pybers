# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What a selector's conditions read, each name mapped once to the field it reads.

A condition selects by what pybers models, never by what a cell holds. An attribute,
`[kind=number]`, reads one field of a cell, and a pseudo-class, `:empty` or
`:nth-row(2n)`, reads its state or its place in its table. A position with no record
is read as an empty cell, so `:empty` reaches the cells a sparse table never stored.
"""

import functools
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import Flag, auto
from typing import TYPE_CHECKING

from pybers.absence import UNDETERMINED
from pybers.addressing.reference import CellAddress, firstColumn, firstRow
from pybers.drawable.drawables import (
    Drawable,
    DrawableImage,
    DrawableShape,
    DrawableShapeType,
    DrawableTextBox,
    DrawableType,
    findOpacityRejection,
)
from pybers.drawable.text import opacityForms, parseOpacity
from pybers.format.controls import CellControlType
from pybers.format.formats import CellFormatFamily, findFormatShown
from pybers.selection.scheme import (
    SelectorAttributeField,
    SelectorNameMatch,
    SelectorScheme,
)
from pybers.style.text import parseFill
from pybers.table.headers import TableSection
from pybers.table.kinds import CellKind

if TYPE_CHECKING:
    from pybers.selection.selector import SelectorPseudoClass
    from pybers.style.typography import CharacterStyleNamed, ParagraphStyleNamed
    from pybers.table.cell import Cell
    from pybers.table.cells import Table

# An+B, as `:nth-child` reads it, or one of its two names.
nthPattern: re.Pattern[str] = re.compile(
    r"(?P<odd>odd)|(?P<even>even)|(?P<a>[+-]?\d*)n(?P<b>[+-]\d+)?|(?P<only>[+-]?\d+)"
)
pseudoNegation: str = "not"
positionNames: tuple[str, ...] = ("sheet", "table", "cells")
# Each drawable type a selector writes after `@`, and `drawable` for every type.
drawableTypeNames: tuple[str, ...] = (
    *(each.value for each in DrawableType if each is not DrawableType.UNKNOWN),
    "drawable",
)
# The component matching a sheet's drawables and every group's members within them.
anyDepth: str = "**"
hasPseudo: str = "has"


def readKind(cell: Cell | None) -> object:
    return CellKind.EMPTY.value if cell is None else cell.kind.value


def readFormat(cell: Cell | None) -> object:
    found = None if cell is None else cell.presentation.format
    if found is None or found is UNDETERMINED:
        return found
    shown = findFormatShown(found)
    return shown if shown is UNDETERMINED else shown.formatFamily.value


def readControl(cell: Cell | None) -> object:
    control = None if cell is None else cell.presentation.control
    return None if control is None else control.controlType.value


def readCellParagraphStyles(cell: Cell | None) -> object:
    names = frozenset() if cell is None else frozenset(
        each.name for each in cell.paragraphStylesFind()
    )
    return names or None


# The one table mapping each attribute to the field it reads.
selectorAttributes: frozendict[str, SelectorAttributeField[Cell | None]] = frozendict(
    kind=SelectorAttributeField(readKind, tuple(each.value for each in CellKind)),
    format=SelectorAttributeField(
        readFormat, tuple(
            each.value for each in CellFormatFamily
            if each is not CellFormatFamily.AUTOMATIC
        ),
    ),
    control=SelectorAttributeField(
        readControl, tuple(each.value for each in CellControlType)
    ),
    **{"paragraph-style": SelectorAttributeField(
        readCellParagraphStyles, parse=str, text=True,
        takes="a paragraph style's name",
    )},
)

def readDrawableText(drawable: Drawable) -> str | None:
    """Return a drawable's text, or None for a drawable without text."""
    if isinstance(drawable, DrawableTextBox | DrawableShape):
        return drawable.text
    return None


def readShape(drawable: Drawable) -> object:
    return drawable.shape.value if isinstance(drawable, DrawableShape) else None


def readParagraphStyles(drawable: Drawable) -> object:
    if not isinstance(drawable, DrawableTextBox | DrawableShape):
        return None
    return frozenset(each.paragraphStyle.name for each in drawable.richText.paragraphs)


def parseOpacityCondition(text: str) -> Decimal:
    """Return the opacity a condition compares, rejecting one no drawable can hold."""
    opacity = parseOpacity(text)
    if findOpacityRejection(opacity) is not None:
        raise ValueError(text)
    return opacity


def readOpacity(drawable: Drawable) -> object:
    opacity = drawable.drawableStyle.opacity
    return 1 if opacity is None else opacity


# The one table mapping each drawable's condition to the property it reads.
drawableAttributes: frozendict[str, SelectorAttributeField[Drawable]] = frozendict({
    "shape": SelectorAttributeField(
        readShape, tuple(each.value for each in DrawableShapeType)
    ),
    "background": SelectorAttributeField(
        lambda drawable: drawable.drawableStyle.background, parse=parseFill,
        takes="a color, such as `#3a7bd5ff`",
    ),
    "opacity": SelectorAttributeField(
        readOpacity, parse=parseOpacityCondition, ordered=True,
        takes=f"{opacityForms}, such as `0.72` or `72%`",
    ),
    "lock": SelectorAttributeField(
        lambda drawable: drawable.drawableStyle.lock or None
    ),
    "aspect-ratio-lock": SelectorAttributeField(
        lambda drawable: drawable.drawableStyle.aspectRatioLock or None
    ),
    "paragraph-style": SelectorAttributeField(
        readParagraphStyles, parse=str, text=True, takes="a paragraph style's name"
    ),
    "file": SelectorAttributeField(
        lambda drawable: drawable.file if isinstance(drawable, DrawableImage) else None,
        parse=str, text=True, takes="an image's file name, such as `logo.png`",
    ),
    "description": SelectorAttributeField(
        lambda drawable: (
            drawable.description if isinstance(drawable, DrawableImage) else None
        ),
        parse=str, text=True, takes="an image's description",
    ),
})

# The scheme drawable selectors read, matching a table's name without regard to case.
drawableScheme: SelectorScheme[Drawable] = SelectorScheme(
    positions=positionNames, attributes=drawableAttributes,
    pseudoClasses=frozendict({"empty": False, "nth-of-type": True, hasPseudo: True}),
    nameMatch=SelectorNameMatch.CASELESS, groupExample="Budget::@shape",
    conditionExamples=("[shape=oval]", ":empty"),
    exclusionExample="@shape:not(#907404)",
)

class SelectorAxis(Flag):
    """Which part of a cell's place a pseudo-class reads, its row, its column or both.

    One reading its row alone holds for the whole row, so it is asked once a row.
    """

    ROW = auto()
    COLUMN = auto()


@dataclass(frozen=True, slots=True)
class CellPseudoClass:
    """One pseudo-class of a cell, declared whole, so adding one is one entry.

    `matches` takes the table, the address, the cell and any pattern. `axes` is None for
    one reading what a cell holds rather than its place.
    """

    matches: Callable[[Table, CellAddress, Cell | None, str], bool]
    axes: SelectorAxis | None = None
    takesPattern: bool = False


def isMergeAnchor(table: Table, address: CellAddress) -> bool:
    """Report whether a cell anchors a merge."""
    merge = table.mergeFind(address)
    return merge is not None and merge.anchor == address


def isInSection(table: Table, address: CellAddress, *sections: TableSection) -> bool:
    """Report whether a cell is in any of a table's sections given."""
    return not table.headers.sectionsFind(address, table.rowCount).isdisjoint(sections)


cellPseudoClasses: frozendict[str, CellPseudoClass] = frozendict({
    "empty": CellPseudoClass(
        lambda table, address, cell, _: cell is None or cell.kind is CellKind.EMPTY
    ),
    "formula": CellPseudoClass(
        lambda table, address, cell, _: cell is not None and cell.formula is not None
    ),
    "merged": CellPseudoClass(
        lambda table, address, cell, _: isMergeAnchor(table, address)
    ),
    "conditional": CellPseudoClass(
        lambda table, address, cell, _: cell is not None and bool(cell._conditions)
    ),
    "header": CellPseudoClass(
        lambda table, address, cell, _: isInSection(
            table, address, TableSection.HEADER_ROW, TableSection.HEADER_COLUMN
        ),
        SelectorAxis.ROW | SelectorAxis.COLUMN,
    ),
    "footer": CellPseudoClass(
        lambda table, address, cell, _: isInSection(
            table, address, TableSection.FOOTER_ROW
        ),
        SelectorAxis.ROW,
    ),
    "nth-row": CellPseudoClass(
        lambda table, address, cell, pattern: matchNth(pattern, address.row),
        SelectorAxis.ROW, takesPattern=True,
    ),
    "nth-column": CellPseudoClass(
        lambda table, address, cell, pattern: matchNth(pattern, address.col),
        SelectorAxis.COLUMN, takesPattern=True,
    ),
    "hidden-row": CellPseudoClass(
        lambda table, address, cell, _: table._rowIdentities[address.row - firstRow]
        in table._placement.hiddenRows,
        SelectorAxis.ROW,
    ),
    "hidden-column": CellPseudoClass(
        lambda table, address, cell, _: table._columnIdentities[
            address.col - firstColumn
        ] in table._placement.hiddenColumns,
        SelectorAxis.COLUMN,
    ),
})
# Each pseudo-class, and whether it takes a position pattern.
pseudoClasses: frozendict[str, bool] = frozendict({
    name: each.takesPattern for name, each in cellPseudoClasses.items()
})

# What a document's selector selects from: its sheets, tables and cells.
documentScheme: SelectorScheme[Cell | None] = SelectorScheme(
    positions=positionNames, attributes=selectorAttributes,
    pseudoClasses=pseudoClasses, nameMatch=SelectorNameMatch.EXACT,
    groupExample="Q3::B3", conditionExamples=("[kind=number]", ":empty"),
    exclusionExample="Q*:not(Q4)",
)

# What a selector selects named styles by: each style's name, and whether Numbers'
# menu lists it. A name matches with its case, as Numbers holds `Body` and `body` as
# two styles (findings-06-styles.md).
namedStyleScheme: SelectorScheme[ParagraphStyleNamed | CharacterStyleNamed] = (
    SelectorScheme(
        positions=("name",),
        attributes=frozendict(listed=SelectorAttributeField(
            lambda named: named.listed or None
        )),
        pseudoClasses=frozendict(), nameMatch=SelectorNameMatch.EXACT,
        groupExample="@paragraph-style::Body", conditionExamples=("[listed]",),
        exclusionExample="Heading*:not(Heading 1)",
    )
)

# What a selector selects a document's fonts by: each PostScript name, exactly.
fontScheme: SelectorScheme[str] = SelectorScheme(
    positions=("font",), attributes=frozendict(), pseudoClasses=frozendict(),
    nameMatch=SelectorNameMatch.EXACT, groupExample="@font::AvenirNext-DemiBold",
    conditionExamples=("@font::Avenir*",), exclusionExample="Avenir*:not(Avenir-Book)",
)


@functools.cache
def readNthPattern(argument: str) -> tuple[int, int]:
    """Return the step and offset of an An+B pattern, read once per pattern."""
    found = nthPattern.fullmatch(argument)
    assert found is not None
    if found["odd"]:
        step, offset = 2, 1
    elif found["even"]:
        step, offset = 2, 0
    elif found["only"] is not None:
        step, offset = 0, int(found["only"])
    else:
        written = found["a"]
        step = int(written + "1") if written in ("", "+", "-") else int(written)
        offset = int(found["b"] or 0)
    return step, offset


def matchNth(argument: str, position: int) -> bool:
    """Report whether a position counted from one fits an An+B pattern."""
    step, offset = readNthPattern(argument)
    if step == 0:
        return position == offset
    count, remainder = divmod(position - offset, step)
    return remainder == 0 and count >= 0


def matchPseudoClass(
    pseudoClass: SelectorPseudoClass, table: Table, address: CellAddress,
    cell: Cell | None,
) -> bool:
    """Report whether a cell at an address meets one pseudo-class."""
    return cellPseudoClasses[pseudoClass.name].matches(
        table, address, cell, pseudoClass.argument or ""
    )


__all__ = [
    "SelectorAxis",
    "anyDepth",
    "cellPseudoClasses",
    "documentScheme",
    "drawableScheme",
    "drawableTypeNames",
    "hasPseudo",
    "readDrawableText",
    "fontScheme",
    "namedStyleScheme",
    "matchPseudoClass",
    "matchNth",
    "nthPattern",
    "positionNames",
    "pseudoClasses",
    "pseudoNegation",
    "selectorAttributes",
]
