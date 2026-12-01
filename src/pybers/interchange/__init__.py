#!/usr/bin/env python3
"""\
The JSON form: one structure for a document and its parts that every tool agrees on.

One serializer. `formatJsonForm` writes a document, a sheet, a table, a range, a
cell or a color under the form's version, and any other value pybers returns, a
`Check` or a `CellChange`, by the same rules without one, so `--output-format json`
and a script never disagree. `parseJsonForm` reads the form back into a model equal to
the one written. The rules each value follows, and what change requires a new version,
are in `docs/decisions.md`, and `schema.json` beside this module describes the form.

A feature owns its own part of the form, `table/_form.py` and `document/_form.py`,
and this package owns only the mechanism, so a feature adding a field adds no code
here.

UPDATES
2026-12-01  A font's dependents write their own form and read back, for PYB-268.
2026-12-01  A named style writes its own form and reads back, for PYB-268.
2026-11-24  Typefaces write their form and read back, for PYB-318.
2026-11-24  Typefaces write their form, the version once, and read back, for PYB-315.
2026-11-23  Every message composed by its shape's composer, for PYB-307.
2026-11-06  A color writes its form and reads back, for PYB-264.
2026-11-03  A list of parts writes an array of their forms, and an array reads
            back as each part, for PYB-223.
2026-10-27  A range narrowing a table may name it, and one naming another is
            refused, for PYB-260.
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

# Lazy, because `formula.nodes` reaches `_tree` while the model is still loading.
lazy from pybers.addressing.ranges import CellRange, CellRangeLike, toCellRanges
lazy from pybers.color.colors import Color
lazy from pybers.document._form import (
    buildDocument,
    buildDocumentForm,
    buildPart,
    buildSheet,
    buildSheetForm,
    listTableEntries,
)
lazy from pybers.document.sheets import Document, Sheet
lazy from pybers.errors import composeRefusal
lazy from pybers.interchange._envelope import (
    CellJsonForm,
    CharacterStyleJsonForm,
    ColorJsonForm,
    DocumentJsonForm,
    FontDependentsJsonForm,
    JsonForm,
    ParagraphStyleJsonForm,
    RangeJsonForm,
    SheetJsonForm,
    TableJsonForm,
    TypefacesJsonForm,
    jsonFormVersion,
)
lazy from pybers.interchange._jsontext import readJsonText, writeJsonText
lazy from pybers.interchange._leaves import JsonFormError, Tree, composeFormRefusal
lazy from pybers.interchange._tree import decodeTree, encodeTree
lazy from pybers.style.dependents import FontDependents
lazy from pybers.style.typography import CharacterStyleNamed, ParagraphStyleNamed
lazy from pybers.table._form import buildTableForm
lazy from pybers.table.cell import Cell
lazy from pybers.table.cells import Table
lazy from pybers.typeface.typefaces import Typefaces


def formatJsonForm(subject: object, extent: CellRangeLike | None = None) -> str:
    """Return the JSON form of a document, sheet, table or cell, or any pybers value.

    `extent` narrows a table to the cells of one range. A list writes an array of
    each item's form, a `(table, range)` pair being that table narrowed.
    """
    return writeJsonText(encodeTree(buildJsonForm(subject, extent)))


type JsonFormPart = (
    Document | Sheet | Table | tuple[Cell, ...] | Cell | Color | Typefaces
    | ParagraphStyleNamed | CharacterStyleNamed | FontDependents
)


def parseJsonForm(text: str) -> JsonFormPart | list[JsonFormPart]:
    """Return the part, value or named style one form, or an array of them, holds.

    An array returns each of its forms, as `pybers show` writes several parts.
    """
    tree = readJsonText(text)
    if isinstance(tree, list):
        return [buildFormPart(each, f"$[{index}]") for index, each in enumerate(tree)]
    return buildFormPart(tree, "$")


def buildFormPart(tree: Tree, path: str) -> JsonFormPart:
    """Return the part one form describes, its path saying where it sits."""
    version = tree.get("jsonFormVersion") if isinstance(tree, dict) else None
    if version != jsonFormVersion:
        raise composeFormRefusal(
            f"{path}.jsonFormVersion", f"is {writeJsonText(version)}, and pybers "
            f"reads version {jsonFormVersion} of the JSON form",
        )
    match decodeTree(tree, JsonForm, path):
        case DocumentJsonForm(document=document):
            return buildDocument(document, f"{path}.document")
        case SheetJsonForm(sheet=sheet, documentTables=entries):
            return buildSheet(sheet, entries, f"{path}.sheet")
        case TableJsonForm(sheetName=sheetName, table=table, documentTables=entries):
            return buildPart(table, sheetName, entries, f"{path}.table")
        case RangeJsonForm(
            sheetName=sheetName, extent=extent, table=table, documentTables=entries
        ):
            built = buildPart(table, sheetName, entries, f"{path}.table")
            outside = [each.address for each in table.cells
                       if not extent.covers(each.address)]
            if outside:
                raise composeFormRefusal(
                    f"{path}.table", f"holds {outside[0]}, outside {extent}"
                )
            return tuple(built.cells[each.address] for each in table.cells)
        case CellJsonForm(
            sheetName=sheetName, cell=cell, table=table, documentTables=entries
        ):
            if [each.address for each in table.cells] != [cell]:
                raise composeFormRefusal(
                    f"{path}.table", f"must hold the cell {cell} and no other"
                )
            return buildPart(table, sheetName, entries, f"{path}.table").cells[cell]
        case ColorJsonForm(color=color):
            return color
        case TypefacesJsonForm(typefaces=typefaces):
            return typefaces
        case ParagraphStyleJsonForm(paragraphStyle=named):
            return named
        case CharacterStyleJsonForm(characterStyle=named):
            return named
        case FontDependentsJsonForm(fontDependents=dependents):
            return dependents
        case _:
            raise composeFormRefusal(path, "holds no part of a document")


def buildJsonForm(subject: object, extent: CellRangeLike | None) -> object:
    """Return the form a subject is written as, or the subject when it is a value."""
    if extent is not None and not isinstance(subject, Table):
        raise JsonFormError(composeRefusal(
            f"The extent {extent}", "narrows only a table, and the part given is a "
            f"{type(subject).__name__}",
        ))
    match subject:
        case Color():
            return ColorJsonForm(jsonFormVersion, subject)
        case Typefaces():
            return TypefacesJsonForm(jsonFormVersion, subject)
        case ParagraphStyleNamed():
            return ParagraphStyleJsonForm(jsonFormVersion, subject)
        case CharacterStyleNamed():
            return CharacterStyleJsonForm(jsonFormVersion, subject)
        case FontDependents():
            return FontDependentsJsonForm(jsonFormVersion, subject)
        case list():
            return [
                buildJsonForm(*each) if isinstance(each, tuple)
                else buildJsonForm(each, None)
                for each in subject
            ]
        case Document():
            return DocumentJsonForm(jsonFormVersion, buildDocumentForm(subject))
        case Sheet():
            entries = listTableEntries(subject.document)
            return SheetJsonForm(jsonFormVersion, buildSheetForm(subject), entries)
        case Table():
            sheetName = None if subject.sheet is None else subject.sheet.name
            entries = listTableEntries(subject.document)
            if extent is None:
                table = buildTableForm(subject)
                return TableJsonForm(jsonFormVersion, sheetName, table, entries)
            narrowed = subject._rangeResolve(findOneRange(extent))
            table = buildTableForm(subject, narrowed)
            return RangeJsonForm(jsonFormVersion, sheetName, narrowed, table, entries)
        case Cell(table=None):
            raise JsonFormError(composeRefusal(
                f"The cell at {subject.address}", "belongs to no table, and a cell's "
                "form is written inside its table",
            ))
        case Cell(table=owner) if owner is not None:
            sheetName = None if owner.sheet is None else owner.sheet.name
            only = CellRange.parse(str(subject.address))
            table = buildTableForm(owner, only)
            return CellJsonForm(
                jsonFormVersion, sheetName, subject.address, table,
                listTableEntries(owner.document),
            )
    return subject


def findOneRange(extent: CellRangeLike) -> CellRange:
    """Return the one range a table is narrowed to, refusing a list of several."""
    ranges = toCellRanges(extent)
    if len(ranges) != 1:
        raise JsonFormError(composeRefusal(
            f"The extent {extent}", f"selects {len(ranges)} ranges, and a table is "
            "narrowed to one", "Give one range",
        ))
    return ranges[0]


__all__ = ["JsonFormError", "formatJsonForm", "jsonFormVersion", "parseJsonForm"]
