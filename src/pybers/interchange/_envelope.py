# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The top of the JSON form: its version, and which part or color it holds.

Ten shapes, each writing keys no other writes, so a reader knows which it holds
from its keys alone. A table, a range and a cell carry the name of their sheet, or
null for a table on none, and every part carries the directory of its document's
tables, against which its formulas' text is read.

Private. Part of the JSON form's mechanism.
"""

from dataclasses import dataclass, field
from typing import Final

from pybers.addressing.ranges import CellRange
from pybers.addressing.reference import CellAddress
from pybers.color.colors import Color
from pybers.document._form import DocumentForm, SheetForm, TableEntry
from pybers.interchange._tree import jsonFormConst
from pybers.style.dependents import FontDependents
from pybers.style.typography import CharacterStyleNamed, ParagraphStyleNamed
from pybers.table._form import TableForm
from pybers.typeface.typefaces import Typefaces

# Any change to the form's shape is a new version, recorded in `docs/decisions.md`.
jsonFormVersion: Final[int] = 20


@dataclass(frozen=True, slots=True)
class DocumentJsonForm:
    """A whole document."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    document: DocumentForm


@dataclass(frozen=True, slots=True)
class SheetJsonForm:
    """One sheet and its tables."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    sheet: SheetForm
    documentTables: tuple[TableEntry, ...]


@dataclass(frozen=True, slots=True)
class TableJsonForm:
    """One table, and the sheet it sits on."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    sheetName: str | None
    table: TableForm
    documentTables: tuple[TableEntry, ...]


@dataclass(frozen=True, slots=True)
class RangeJsonForm:
    """The cells of one range, inside the table holding them."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    sheetName: str | None
    extent: CellRange
    table: TableForm
    documentTables: tuple[TableEntry, ...]


@dataclass(frozen=True, slots=True)
class CellJsonForm:
    """One cell, inside the table holding it."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    sheetName: str | None
    cell: CellAddress
    table: TableForm
    documentTables: tuple[TableEntry, ...]


@dataclass(frozen=True, slots=True)
class ColorJsonForm:
    """One color, its fields rather than its text."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    color: Color


@dataclass(frozen=True, slots=True)
class TypefacesJsonForm:
    """Fonts of fonts, and each font file that could not be read."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    typefaces: Typefaces


@dataclass(frozen=True, slots=True)
class ParagraphStyleJsonForm:
    """One named paragraph style, as a selector of named styles matches one."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    paragraphStyle: ParagraphStyleNamed


@dataclass(frozen=True, slots=True)
class CharacterStyleJsonForm:
    """One named character style, as a selector of named styles matches one."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    characterStyle: CharacterStyleNamed


@dataclass(frozen=True, slots=True)
class FontDependentsJsonForm:
    """One font a document's styles state, and the parts relying on it."""

    jsonFormVersion: int = field(metadata={jsonFormConst: jsonFormVersion})
    fontDependents: FontDependents


type JsonForm = (
    DocumentJsonForm | SheetJsonForm | TableJsonForm | RangeJsonForm | CellJsonForm
    | ColorJsonForm | TypefacesJsonForm | ParagraphStyleJsonForm
    | CharacterStyleJsonForm | FontDependentsJsonForm
)

__all__ = [
    "CellJsonForm",
    "CharacterStyleJsonForm",
    "ColorJsonForm",
    "DocumentJsonForm",
    "FontDependentsJsonForm",
    "TypefacesJsonForm",
    "JsonForm",
    "ParagraphStyleJsonForm",
    "RangeJsonForm",
    "SheetJsonForm",
    "TableJsonForm",
    "jsonFormVersion",
]
