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

from pybers._generated import TSDArchives_pb2 as tsd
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
    readCropWindow,
    readStoredDrawables,
)
from pybers.drawable.drawables import (
    DrawableImage,
    DrawableOther,
    DrawableShape,
    DrawableTextBox,
    iterateDrawables,
)
from pybers.drawable.update import (
    validatePlaceResolved,
    validateShapeWrap,
    validateTextBoxSize,
)
from pybers.errors import (
    WriteError,
    composeRejection,
    composeUnsupportedRejection,
    nothingWritten,
)
from pybers.richtext.edits import listStylesApplied
from pybers.style._read import readDocumentStyles
from pybers.style.typography import CharacterStyleApplied, ParagraphStyleApplied
from pybers.table._read import readHiddenTracks
from pybers.table.cell import Cell
from pybers.table.tablestyle import sectionFields
from pybers.validation import validateSaved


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
        stored = cell._stored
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


def validateImageSize(
    index: ArchiveIndex, reference: DrawableReference, image: DrawableImage,
    was: DrawableOther | None,
) -> None:
    """Reject a new size for a cropped image, whose crop would no longer fit it."""
    if was is None or image.identifier is None or all(
        getattr(image.drawableStyle, each) == getattr(was.drawableStyle, each)
        for each in ("width", "height")
    ):
        return
    archive = index.identifierResolve(image.identifier, tsd.ImageArchive)
    if readCropWindow(index, archive) is not None:
        raise WriteError(composeUnsupportedRejection(
            f"`{reference}`", "is a cropped image", "Resizing", nothingWritten,
        ))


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
            validatePlaceResolved(f"{reference}", drawable.drawableStyle)
            validateSaved(
                reference, drawable.drawableStyle,
                None if was is None else was.drawableStyle,
            )
            if isinstance(drawable, DrawableImage):
                validateImageSize(index, reference, drawable, was)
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


def validateHiddenTracks(document: Document, index: ArchiveIndex) -> None:
    """Reject a table hiding a row or column its file shows, or showing one it hides."""
    for sheet in document.sheets:
        for table in sheet.tables:
            stored: tuple[frozenset[int], frozenset[int]] = (frozenset(), frozenset())
            if table._identifier is not None:
                info = index.identifierResolve(table._identifier, tst.TableInfoArchive)
                stored = readHiddenTracks(
                    index.resolve(info.tableModel, tst.TableModelArchive)
                )
            placement = table._placement
            rows, columns = set(table._rowIdentities), set(table._columnIdentities)
            if (placement.hiddenRows & rows, placement.hiddenColumns & columns) != (
                stored[0] & rows, stored[1] & columns
            ):
                raise WriteError(composeRejection(
                    f"Hiding or showing a row or column of `{table.reference}`",
                    "is not supported", notDone=nothingWritten,
                ))


def validateDocument(document: Document, index: ArchiveIndex) -> None:
    """Validate every style the save would change but a table's, judged as it is read.
    """
    validateNamedStyles(document, index)
    validateCells(document)
    validateDrawables(document, index)
    validateHiddenTracks(document, index)


__all__ = ["validateDocument"]
