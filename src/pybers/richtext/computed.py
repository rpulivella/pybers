# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The styles that text in a cell or a drawable shows, with every property resolved."""

from pybers.errors import composeRejection
from pybers.richtext.tree import (
    RichText,
    findParagraphSlices,
    findSpanSlices,
    isPartReached,
)
from pybers.style.typography import (
    CharacterStyle,
    DocumentStyles,
    ParagraphStyle,
    ParagraphStyleApplied,
    TextStyleError,
    findAppliedNamed,
    findStyleNamed,
    resolveParagraphStyle,
    resolveRunStyle,
)


def resolveComputedParagraph(
    styles: DocumentStyles, applied: ParagraphStyleApplied
) -> ParagraphStyle:
    """Return a paragraph's style with every property resolved."""
    return resolveParagraphStyle(
        findAppliedNamed(styles, applied).properties, applied.variation
    )


def listComputedStyles(
    styles: DocumentStyles, richText: RichText, within: slice | None
) -> list[tuple[ParagraphStyle, CharacterStyle]]:
    """Return the paragraph and character style of each span within a slice.

    With no slice, only the first character is reported. A span's own overrides come
    first, then its named character style, then its paragraph (findings-04-text.md).
    """
    span = within or slice(0, 1)
    computed = []
    for node, place in findParagraphSlices(richText):
        if not isPartReached(place, span):
            continue
        paragraphComputed = resolveComputedParagraph(styles, node.paragraphStyle)
        for each, spanPlace in findSpanSlices(node, place.start):
            if not isPartReached(spanPlace, span):
                continue
            style = each.characterStyle
            named = None if style is None else findStyleNamed(
                styles.characterStyles, style.name, "character"
            )[1].properties
            computed.append((paragraphComputed, resolveRunStyle(
                paragraphComputed, named, None if style is None else style.variation
            )))
    return computed


def findOneComputedStyle[StyleT: (ParagraphStyle, CharacterStyle)](
    styles: list[StyleT], place: str, kind: str, part: str
) -> StyleT:
    """Return the style all the text shares, or reject text with more than one."""
    if not styles:
        raise TextStyleError(composeRejection(
            place, "reaches no character of its text",
            "Give a slice holding a character",
        ))
    if any(each != styles[0] for each in styles):
        raise TextStyleError(composeRejection(
            place, f"shows text in more than one {kind} style",
            f"Give a slice within one {part}",
        ))
    return styles[0]


__all__ = ["findOneComputedStyle", "listComputedStyles", "resolveComputedParagraph"]
