# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Edits to the text of text boxes and shapes.

The styling itself is shared with cells, in `Document._richTextStylesApply`.
"""

from dataclasses import replace
from typing import TYPE_CHECKING

from pybers.absence import UNCHANGED
from pybers.addressing.reference import DrawableReference, TextSliceReference
from pybers.drawable.changes import DrawableChange, DrawableChanges
from pybers.drawable.drawables import (
    DrawableOther,
    DrawableShape,
    DrawableTextBox,
    iterateDrawables,
)
from pybers.drawable.update import (
    buildReplacedDrawables,
    selectDrawables,
    validateUnlocked,
)
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.richtext.edits import SpanStyleBuilder, buildPlainRichText
from pybers.richtext.shown import findOneShownStyle, listShownStyles
from pybers.richtext.tree import RichText
from pybers.selection.selector import SelectorLike
from pybers.status import PartSkip
from pybers.style.typography import (
    CharacterStyle,
    ParagraphStyle,
    ParagraphStyleApplied,
    toParagraphStyle,
)

if TYPE_CHECKING:
    from pybers.document.sheets import Document, ParagraphStyleBuilder, Sheet

type TextHolder = DrawableTextBox | DrawableShape


def selectTexts(
    document: Document, selector: SelectorLike
) -> tuple[list[tuple[TextHolder, slice | None, str]], list[PartSkip]]:
    """Return the matching text boxes and shapes, each with any slice of its text.

    Every other match is returned as a skip. A locked drawable is rejected.
    """
    parts, others = selectDrawables(document, selector)
    skipped = [PartSkip(str(each.reference), "is not a drawable") for each in others]
    holders = {
        id(each): groups for sheet in document.sheets
        for each, groups in iterateDrawables(sheet.drawables)
    }
    found: list[tuple[TextHolder, slice | None, str]] = []
    for part in parts:
        drawable, reference = part.drawable, str(part.reference)
        if not isinstance(drawable, DrawableTextBox | DrawableShape):
            skipped.append(PartSkip(reference, "holds no text"))
            continue
        validateUnlocked(reference, drawable, any(
            group.drawableStyle.lock for group in holders[id(drawable)]
        ))
        found.append((drawable, part.textSlice, reference))
    return found, skipped


def applyTexts(
    document: Document, texts: dict[int, RichText], skipped: list[PartSkip]
) -> DrawableChanges:
    """Replace the text of each drawable, keyed by its `id`, and return the changes."""
    changes: list[DrawableChange] = []
    for sheet in document.sheets:
        replacements: dict[int, DrawableOther] = {}
        for drawable, _ in iterateDrawables(sheet.drawables):
            richText = texts.get(id(drawable))
            if richText is None or not isinstance(
                drawable, DrawableTextBox | DrawableShape
            ):
                continue
            assert drawable.identifier is not None
            changes.append(DrawableChange(
                DrawableReference(sheet.name, drawable.identifier),
                drawable.drawableStyle, drawable.drawableStyle,
                drawable.richText, richText,
            ))
            if richText != drawable.richText:
                replacements[id(drawable)] = replace(drawable, richText=richText)
        sheet.drawables = buildReplacedDrawables(sheet.drawables, replacements)
    return DrawableChanges(tuple(changes), tuple(dict.fromkeys(skipped)))


def setDrawables(
    document: Document, selector: SelectorLike, text: str | UNCHANGED,
    paragraphStyle: str | ParagraphStyle | ParagraphStyleApplied | UNCHANGED,
) -> DrawableChanges:
    """Set the text, the paragraph style, or both, of every matching drawable."""
    if text is UNCHANGED and paragraphStyle is UNCHANGED:
        raise WriteError(composeRejection(
            "No text or paragraph style", "was given", "Provide at least one",
            nothingWritten,
        ))
    if text is not UNCHANGED and not isinstance(text, str):
        raise WriteError(composeRejection(
            f"A {type(text).__name__}", "is not text", "Give a `str`", nothingWritten,
        ))
    if paragraphStyle is None:
        raise WriteError(composeRejection(
            "A drawable's text", "always follows a named paragraph style",
            "Provide a named style to apply", nothingWritten,
        ))
    stated = (
        paragraphStyle.variation if isinstance(paragraphStyle, ParagraphStyleApplied)
        else paragraphStyle if isinstance(paragraphStyle, ParagraphStyle) else None
    )
    if isinstance(paragraphStyle, ParagraphStyle | ParagraphStyleApplied):
        paragraphStyle.validate()
    build = document._paragraphStyleSetBuild(paragraphStyle)
    replaced: dict[int, RichText] = {}
    skipped: list[PartSkip] = []
    if text is not UNCHANGED:
        found, skipped = selectTexts(document, selector)
        for drawable, textSlice, reference in found:
            if textSlice is not None:
                skipped.append(PartSkip(
                    reference, "is a slice of a drawable's text, not a drawable"
                ))
                continue
            replaced[id(drawable)] = buildPlainRichText(
                text, drawable.richText.paragraphs[0].paragraphStyle
            )
    if build is UNCHANGED:
        return applyTexts(document, replaced, skipped)
    return applyTextStyles(
        document, selector, buildParagraphStyle=build, paragraphStated=stated,
        replaced=replaced, skipped=skipped,
    )


def applyTextStyles(
    document: Document, selector: SelectorLike, *,
    buildParagraphStyle: ParagraphStyleBuilder | None = None,
    buildWholeStyle: ParagraphStyleBuilder | None = None,
    buildSpan: SpanStyleBuilder | None = None,
    paragraphStated: ParagraphStyle | None = None,
    characterStated: CharacterStyle | None = None,
    replaced: dict[int, RichText] | None = None,
    skipped: list[PartSkip] | None = None,
) -> DrawableChanges:
    """Style the text of every matching drawable, or change nothing if one is rejected.

    `buildWholeStyle` applies only when all of a drawable's text matches, because
    Numbers then stores a character property on the paragraph. `replaced` is text that
    the same call has already set.
    """
    texts = dict(replaced or {})
    found, unreached = selectTexts(document, selector)
    skips = [*(skipped or ()), *unreached]
    for drawable, textSlice, reference in found:
        richText = texts.get(id(drawable), drawable.richText)
        length = len(richText.text)
        if buildSpan is not None and not length:
            skips.append(PartSkip(reference, "holds no text"))
            continue
        if replaced and textSlice is not None:
            continue
        whole = textSlice is None or (textSlice.start, textSlice.stop) == (0, length)
        paragraph = buildParagraphStyle or (buildWholeStyle if whole else None)
        statedParagraph = paragraphStated or (
            None if characterStated is None else toParagraphStyle(characterStated)
        )
        dropped: dict[PartSkip, None] = {}
        if paragraph is not None and statedParagraph is not None:
            paragraph = document._paragraphFeaturesBuild(
                paragraph, statedParagraph, reference, dropped
            )
        span = buildSpan
        if span is not None and characterStated is not None:
            span = document._spanFeaturesBuild(
                span, characterStated, reference, dropped
            )
        texts[id(drawable)] = document._richTextStylesApply(
            richText, textSlice, paragraph, span
        )
        skips += dropped
    return applyTexts(document, texts, skips)


def listDrawableShown(
    sheet: Sheet, reference: str | DrawableReference | TextSliceReference
) -> list[tuple[ParagraphStyle, CharacterStyle]]:
    """Return the paragraph and character style of each span in a drawable's text."""
    from pybers.document.sheets import SelectionError
    from pybers.selection.matching import selectParts

    found = selectParts(sheet, str(reference))
    drawable = found[0].drawable if len(found) == 1 else None
    if sheet.document is None or not isinstance(
        drawable, DrawableTextBox | DrawableShape
    ):
        raise SelectionError(composeRejection(
            f"`{reference}`", "selects no single text box or shape",
            "Select one, such as `#907404`",
        ))
    return listShownStyles(
        sheet.document.styles, drawable.richText, found[0].textSlice
    )


def findDrawableParagraphStyle(
    sheet: Sheet, reference: str | DrawableReference | TextSliceReference
) -> ParagraphStyle:
    """Return the paragraph style of a drawable's text, or of a slice of it."""
    return findOneShownStyle(
        [each for each, _ in listDrawableShown(sheet, reference)],
        f"`{reference}`", "paragraph", "paragraph",
    )


def findDrawableCharacterStyle(
    sheet: Sheet, reference: str | DrawableReference | TextSliceReference
) -> CharacterStyle:
    """Return the character style of a drawable's text, or of a slice of it."""
    return findOneShownStyle(
        [each for _, each in listDrawableShown(sheet, reference)],
        f"`{reference}`", "character", "run",
    )


__all__ = [
    "findDrawableCharacterStyle", "findDrawableParagraphStyle", "setDrawables",
    "applyTextStyles",
]
