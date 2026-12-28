# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Validate every style a save is about to write, before any archive changes.

An edit validates what a caller gives it, and this catches what never went through one,
such as a drawable assigned to `sheet.drawables`. A property the document already holds
is not judged, so an odd value Numbers stored survives an edit beside it.

Private. `pybers.document._write` is its one caller.
"""

from collections.abc import Iterator

from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence.index import ArchiveIndex
from pybers.absence import UNCHANGED
from pybers.addressing.reference import (
    DrawableReference,
    NamedStyleKind,
    NamedStyleReference,
)
from pybers.document.sheets import Document
from pybers.drawable._read import (
    DrawableReading,
    readStoredDrawables,
)
from pybers.drawable.drawables import (
    DrawableShape,
    DrawableTextBox,
    DrawableType,
    iterateDrawables,
)
from pybers.drawable.update import (
    validateOffered,
    validatePlaceResolved,
    validateShapeWrap,
    validateTextBoxSize,
)
from pybers.errors import (
    WriteError,
    composeRejection,
    composeSaveRejection,
    nothingWritten,
)
from pybers.richtext.edits import listStylesApplied
from pybers.style._read import readDocumentStyles
from pybers.style.typography import (
    CharacterStyleApplied,
    ParagraphStyleApplied,
    findAppliedNamed,
)
from pybers.table._read import TableTracks, readTableTracks
from pybers.table.cell import Cell
from pybers.table.cells import Table
from pybers.table.kinds import emptyStorage
from pybers.table.tablestyle import resetParagraphStyleName, sectionFields
from pybers.table.tracks import findBodyHiddenRejection, findTrackSizeRejection
from pybers.validation import isWholeNumber, validateSaved


def validateNamedStyles(document: Document, index: ArchiveIndex) -> None:
    """Validate each named style against the one its archive holds."""
    stored = readDocumentStyles(index)
    for kind, held, before in (
        (NamedStyleKind.PARAGRAPH, document.styles.paragraphStyles,
         stored.paragraphStyles),
        (NamedStyleKind.CHARACTER, document.styles.characterStyles,
         stored.characterStyles),
    ):
        properties = {each._identifier: each.properties for each in before}
        named = {each.name: each.properties for each in before}
        for style in held:
            was = properties.get(style._identifier) or named.get(style.name)
            validateSaved(
                NamedStyleReference(kind, style.name), style.properties, was
            )


def iterateAsked(
    cell: Cell,
) -> Iterator[ParagraphStyleApplied | CharacterStyleApplied]:
    """Yield each text style an edit gave a cell, its rich text's included."""
    if isinstance(cell._paragraphStyleAsked, ParagraphStyleApplied):
        yield cell._paragraphStyleAsked
    if cell._richTextAsked is not UNCHANGED and cell._richTextAsked is not None:
        yield from listStylesApplied(cell._richTextAsked)


def validateCells(document: Document) -> None:
    """Validate each box and text style an edit gave a cell."""
    # Cells edited together share a style, so each is judged once.
    passed: set[int] = set()
    for _, table, cell in document.cellsIterate():
        # Only a record in the file is exempt, and a cell never saved has none.
        stored = cell._stored if (
            cell._origin is not None or cell._copiedFrom is not None
        ) else emptyStorage
        box = cell._cellStyleAsked
        if box is not UNCHANGED and box is not None and id(box) not in passed:
            validateSaved(cell.reference, box, stored.cellStyle)
            passed.add(id(box))
        for shown in (cell._formatAsked, cell._controlAsked):
            if shown is not None and shown is not UNCHANGED and id(shown) not in passed:
                validateSaved(
                    cell.reference, shown, stored.presentation.format,
                    stored.presentation.control,
                )
                passed.add(id(shown))
        for applied in iterateAsked(cell):
            if id(applied) in passed:
                continue
            validateSaved(
                cell.reference, applied, stored.paragraphStyle,
                *(getattr(table.tableStyle, each.paragraphStyle)
                  for each in sectionFields.values()),
                *(() if stored.richText is None
                  else listStylesApplied(stored.richText)),
            )
            passed.add(id(applied))


def validateDrawables(document: Document, index: ArchiveIndex) -> None:
    """Validate each drawable against the one its archive holds, its text included."""
    reading = DrawableReading(index, {}, {})
    for sheet in document.sheets:
        stored = {
            each.identifier: each for each in readStoredDrawables(reading, sheet)
        }
        for drawable, _ in iterateDrawables(sheet.drawables):
            was = stored.get(drawable.identifier)
            if was == drawable or drawable.identifier is None:
                continue
            reference = DrawableReference(sheet.name, drawable.identifier)
            if not isWholeNumber(drawable.identifier, 1):
                raise WriteError(composeRejection(
                    f"`{reference}`", "has an identifier less than 1",
                    "Provide a whole number greater than 0", nothingWritten,
                ))
            # One pybers cannot create is rejected for that alone, as the save does.
            if was is not None or isinstance(drawable, DrawableTextBox):
                validateOffered(
                    reference, drawable.drawableType, drawable.drawableStyle,
                    None if was is None else was.drawableStyle,
                )
            validatePlaceResolved(f"{reference}", drawable.drawableStyle)
            validateSaved(
                reference, drawable.drawableStyle,
                None if was is None else was.drawableStyle,
            )
            if isinstance(drawable, DrawableTextBox):
                validateTextBoxSize(f"{reference}", drawable.drawableStyle)
            elif isinstance(drawable, DrawableShape):
                validateShapeWrap(f"{reference}", drawable.drawableStyle)
            if isinstance(drawable, DrawableTextBox | DrawableShape):
                held = listStylesApplied(was.richText) if isinstance(
                    was, DrawableTextBox | DrawableShape
                ) else []
                for applied in listStylesApplied(drawable.richText):
                    validateSaved(reference, applied, *held)


def findStoredTracks(table: Table, index: ArchiveIndex) -> TableTracks | None:
    """Return a table's rows and columns as its file holds them, None if in no file."""
    if table._identifier is None:
        return None
    info = index.identifierResolve(table._identifier, tst.TableInfoArchive)
    return readTableTracks(index, info, table.drawableStyle.zIndex or 0)


def isHidingStored(table: Table, stored: TableTracks) -> bool:
    """Report whether a table's file already hides the rows and columns it hides."""
    placement = table._placement
    return (
        table._rowIdentities == stored.rowIdentities
        and table._columnIdentities == stored.columnIdentities
        and table.headers == stored.headers
        and placement.hiddenRows == stored.placement.hiddenRows
        and placement.hiddenColumns == stored.placement.hiddenColumns
    )


def isNameStored(table: Table, index: ArchiveIndex) -> bool:
    """Report whether a table's file already gives it the name it has."""
    if table._identifier is None:
        return False
    info = index.identifierResolve(table._identifier, tst.TableInfoArchive)
    model = index.resolve(info.tableModel, tst.TableModelArchive)
    return bool(model.table_name == table.name)


def validateTableNames(document: Document, index: ArchiveIndex) -> None:
    """Reject two tables of one name on a sheet, or of one identity in the document.

    Numbers compares names without regard to case, and a formula finds a table by its
    identity alone. Two names the file already holds are kept.
    """
    identities: set[str] = set()
    for sheet in document.sheets:
        named: dict[str, list[Table]] = {}
        for table in sheet.tables:
            named.setdefault(table.name.casefold(), []).append(table)
            if table.identifier and table.identifier in identities:
                raise WriteError(composeRejection(
                    f"`{table.reference}`", "shares its identifier with another table",
                    "Omit one for a new one", nothingWritten,
                ))
            identities.add(table.identifier)
        for shared in named.values():
            renamed = [each for each in shared if not isNameStored(each, index)]
            if len(shared) > 1 and renamed:
                raise WriteError(composeRejection(
                    f"`{renamed[-1].reference}`", "shares its name with another table "
                    "on its sheet", "Rename one of them", nothingWritten,
                ))


def validateTables(document: Document, index: ArchiveIndex) -> None:
    """Validate each table's place, its rows' and columns' sizes and what it hides.

    A table hiding its whole body is judged here and where it is hidden, since removing
    a row or making one a header reaches the same state, which the next edit may leave.
    """
    for sheet in document.sheets:
        for table in sheet.tables:
            stored = findStoredTracks(table, index)
            placement = table._placement
            validateSaved(
                table.reference, placement.drawableStyle,
                None if stored is None else stored.placement.drawableStyle,
            )
            held = {} if stored is None else {
                **stored.placement.rowHeights, **stored.placement.columnWidths
            }
            for identity, size in (
                *placement.rowHeights.items(), *placement.columnWidths.items()
            ):
                rejection = findTrackSizeRejection(size)
                if rejection is not None and held.get(identity) != size:
                    raise WriteError(composeSaveRejection(table.reference, rejection))
            validateOffered(
                table.reference, DrawableType.TABLE, placement.drawableStyle,
                None if stored is None else stored.placement.drawableStyle,
            )
            for size in (placement.defaultRowHeight, placement.defaultColumnWidth):
                rejection = findTrackSizeRejection(size)
                if rejection is not None and stored is None:
                    raise WriteError(composeSaveRejection(table.reference, rejection))
            if stored is None:
                for section in sectionFields.values():
                    applied = getattr(table.tableStyle, section.paragraphStyle)
                    # The save creates the reset's own style with the table.
                    if applied.name != resetParagraphStyleName:
                        findAppliedNamed(document.styles, applied)
            if stored is not None and isHidingStored(table, stored):
                continue
            for rows in (True, False):
                hidden = findBodyHiddenRejection(table, rows)
                if hidden is not None:
                    raise WriteError(hidden)


def validateDocument(document: Document, index: ArchiveIndex) -> None:
    """Validate everything the save would change, a table's style as it is written."""
    validateNamedStyles(document, index)
    validateCells(document)
    validateTableNames(document, index)
    validateTables(document, index)
    validateDrawables(document, index)


__all__ = ["validateDocument"]
