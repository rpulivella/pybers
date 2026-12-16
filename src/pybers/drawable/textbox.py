# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Adding a text box to a sheet, in the look and text style its document gives one."""

from dataclasses import replace
from decimal import Decimal

from pybers.addressing.reference import DrawableReference
from pybers.document.sheets import Document, Sheet
from pybers.drawable.drawables import (
    DrawableStyle,
    DrawableTextBox,
    iterateDrawables,
)
from pybers.drawable.update import applyDrawableStyle, validateDrawableStyle
from pybers.errors import PybersError, WriteError, composeRejection, nothingWritten
from pybers.richtext.edits import buildPlainRichText
from pybers.style.cells import CellStyleTextWrap
from pybers.style.typography import (
    ParagraphStyleApplied,
    findStyleNamed,
    isFollowingNamedStyle,
)

# Above every archive a created package holds, so a drawable added before the first
# save keeps its identifier.
firstUnsavedIdentifier: int = 1000
defaultStyleName: str = "Default"


def readPreset(document: Document) -> DrawableTextBox:
    """Return the text box a document's theme offers, a created theme's when unsaved."""
    # Imported here, as `save` imports the writer, so the model loads alone.
    if document._package is None:
        from pybers.document._theme import readCreatedTextBoxPreset

        return readCreatedTextBoxPreset()
    from pybers._persistence.index import ArchiveIndex
    from pybers.drawable._read import readTextBoxPreset

    return readTextBoxPreset(ArchiveIndex(document._package))


def buildIdentifier(document: Document) -> int:
    """Return an identifier no archive and no drawable of a document has."""
    from pybers._persistence.index import ArchiveIndex
    from pybers._persistence.metadata import PackageRegistry

    highest = (
        firstUnsavedIdentifier - 1 if document._package is None
        else PackageRegistry(ArchiveIndex(document._package)).identifierHighestFind()
    )
    return max(highest, *(
        drawable.identifier or 0 for sheet in document.sheets
        for drawable, _ in iterateDrawables(sheet.drawables)
    ), 0) + 1


def findTextStyle(
    document: Document, preset: DrawableTextBox, name: str | None
) -> ParagraphStyleApplied:
    """Return the paragraph style a new text box takes, its preset's unless named.

    `Default` stands in for a preset whose style the document does not list.
    """
    held = document.styles.paragraphStyles
    if name is None:
        offered = preset.richText.paragraphs[0].paragraphStyle
        followed = [each for each in held if isFollowingNamedStyle(offered, each)]
        if len(followed) == 1:
            return replace(offered, name=followed[0].name)
        name = defaultStyleName
    return ParagraphStyleApplied(findStyleNamed(held, name, "paragraph")[1].name)


def addTextBox(
    sheet: Sheet, text: str, drawableStyle: DrawableStyle | None,
    paragraphStyle: str | None,
) -> DrawableTextBox:
    """Add a text box at the front of a sheet, or change nothing when rejected."""
    document = sheet.document
    if document is None:
        raise WriteError(composeRejection(
            f"The sheet {sheet.name!r}",
            "belongs to no document",
            "Add the sheet to a document first",
            nothingWritten,
        ))
    for given, noun, kinds in (
        (text, "text", (str,)), (paragraphStyle, "a paragraph style's name",
                                 (str, type(None))),
    ):
        if not isinstance(given, kinds):
            raise WriteError(composeRejection(
                f"A {type(given).__name__}", f"is not {noun}", "Give a `str`",
                nothingWritten,
            ))
    preset = readPreset(document)
    style = replace(
        preset.drawableStyle, left=None, top=None,
        zIndex=len(sheet.tables) + len(sheet.drawables) + 1,
    )
    if drawableStyle is not None:
        validateDrawableStyle(drawableStyle)
        if isinstance(drawableStyle.width, Decimal):
            # A fixed width wraps the text, so neither is a change to a new box.
            style = replace(
                style, width=drawableStyle.width, textWrap=CellStyleTextWrap.WRAP
            )
    textBox = DrawableTextBox(
        style,
        buildPlainRichText(text, findTextStyle(document, preset, paragraphStyle)),
        identifier=buildIdentifier(document),
    )
    assert textBox.identifier is not None
    reference = DrawableReference(sheet.name, textBox.identifier)
    before = sheet.drawables
    sheet.drawables = (*before, textBox)
    if drawableStyle is not None:
        try:
            applyDrawableStyle(
                [sheet], [(sheet, textBox, reference)], drawableStyle, str(reference)
            )
        except PybersError:
            sheet.drawables = before
            raise
    added = sheet.drawable(reference)
    assert isinstance(added, DrawableTextBox)
    return added


__all__ = ["addTextBox"]
