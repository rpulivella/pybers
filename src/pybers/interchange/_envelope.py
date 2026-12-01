#!/usr/bin/env python3
"""\
The top of the JSON form: its version, and which part or color it holds.

Ten shapes, each writing keys no other writes, so a reader knows which it holds
from its keys alone. A table, a range and a cell carry the name of their sheet, or
null for a table on none, and every part carries the directory of its document's
tables, against which its formulas' text is read.

Private. Part of the JSON form's mechanism.

UPDATES
2026-12-01  Version 15, a font's dependents as a form of its own, for PYB-268.
2026-12-01  Version 14, a named paragraph or character style's own form, for
            PYB-268.
2026-11-26  Version 13: a document holds its named styles after its sheets, and a
            check holds one entry per named style, for PYB-268.
2026-11-24  Version 12, the typefaces' `skipped`, each font file a `PartSkip`, for
            PYB-319.
2026-11-20  Version 9: Automatic's format is `computed`, and a cell carries its
            computed style, for PYB-291.
2026-11-18  Version 8: a reference escapes each name it writes, for PYB-267.
2026-11-17  Version 7, a cell's borders, for PYB-266.
2026-11-12  Version 6, a cell carrying `cellStyle`, for PYB-265.
2026-11-09  Version 5, a format a member of its family, Automatic holding the one
            it chose in place of `formatChosen`, for PYB-145.
2026-11-24  Version 11, the form of typefaces, its fonts' `typeface` naming the
            design, for PYB-318.
2026-11-24  Version 10, the form of fonts, for PYB-315.
2026-11-06  Version 4, a color carrying its fields, for PYB-264.
2026-11-03  Version 3, a table carrying its headers, for PYB-223.
2026-10-28  Version 2, a document carrying its locale identifier, for PYB-272.
2026-10-24  Written for PYB-259.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/10/24"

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
jsonFormVersion: Final[int] = 15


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
