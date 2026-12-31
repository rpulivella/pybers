# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The size text takes: its lines, broken where Numbers breaks them, and their heights.

How `RichText` computes its own dimensions. Each rule was measured in `138`, whose rows
hold a case apiece (findings-04-text.md). It knows nothing of cells or text boxes, which
give it the width left for text and add their own insets and borders.
"""

import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import pairwise

from pybers.absence import UNDETERMINED
from pybers.color.colors import findStoredNumber
from pybers.dimensions import Dimensions, DimensionsContext
from pybers.richtext.computed import resolveComputedParagraph
from pybers.richtext.tree import RichText, RichTextParagraph, paragraphBreak
from pybers.style.typography import (
    CharacterStyle,
    DocumentStyles,
    ParagraphStyle,
    TextLineHeight,
    TextLineHeightMode,
    TextTransform,
    findDrawnFont,
    findStyleNamed,
    resolveRunStyle,
)
from pybers.typeface._dimensions import (
    FontLine,
    findFeatureTags,
    findFontReader,
    findNearestWhole,
)

# Unicode's LINE SEPARATOR, which Shift-Return types within a paragraph.
lineBreak: str = "\u2028"
hyphens: frozenset[str] = frozenset("-\u2010/")
dashes: frozenset[str] = frozenset("\u2013\u2014")
naturalLineHeight: TextLineHeight = TextLineHeight(
    TextLineHeightMode.LINES, Decimal(1)
)
# How much of an exact line height sits above the baseline.
exactAscentShare: float = 0.8


@dataclass(frozen=True, slots=True)
class TextCharacter:
    """One drawn character: how far it advances, and the line its font sets.

    `substituted` marks one its font lacks, which macOS draws in a font of its own.
    """

    text: str
    advance: float | UNDETERMINED
    fontLine: FontLine
    substituted: bool = False


@dataclass(frozen=True, slots=True)
class TextLine:
    """One line: its width without trailing spaces, its font lines and its spacing."""

    width: float | UNDETERMINED
    fontLines: frozenset[FontLine]
    lineHeight: TextLineHeight
    substituted: bool
    # The space between the paragraph this line ends and the next.
    spaceAfter: float = 0.0


def measureRichText(
    richText: RichText, styles: DocumentStyles, width: Decimal | None
) -> Dimensions:
    """Return the size rich text takes, wrapped at a width unless it is None."""
    lines: list[TextLine] = []
    spaceAfter = Decimal(0)
    for paragraph in richText.paragraphs:
        shown = resolveComputedParagraph(styles, paragraph.paragraphStyle)
        spans = [
            (span.text, resolveRunStyle(
                shown,
                None if span.characterStyle is None else findStyleNamed(
                    styles.characterStyles, span.characterStyle.name, "character"
                )[1].properties,
                None if span.characterStyle is None else span.characterStyle.variation,
            ))
            for span in paragraph.spans
        ]
        found = findParagraphLines(
            shown, spans, None if width is None else float(width)
        )
        if found is UNDETERMINED:
            return Dimensions(UNDETERMINED, UNDETERMINED)
        if lines:
            # The larger space applies alone, and neither shows at the text's ends.
            space = max(spaceAfter, shown.spaceBefore or Decimal(0))
            lines[-1] = replace(lines[-1], spaceAfter=float(space))
        spaceAfter = shown.spaceAfter or Decimal(0)
        lines += found
    widths = [each.width for each in lines if each.width is not UNDETERMINED]
    height = findLinesHeight(lines)
    return Dimensions(
        UNDETERMINED if len(widths) < len(lines) else findStoredNumber(max(widths)),
        UNDETERMINED if height is UNDETERMINED else findStoredNumber(height),
    )


def measureLine(context: DimensionsContext) -> Dimensions:
    """Return the size of one empty line in the style a context gives its text."""
    assert context.paragraphStyle is not None
    return measureRichText(
        RichText((RichTextParagraph(context.paragraphStyle),)), context.styles, None
    )


def findParagraphLines(
    shown: ParagraphStyle, spans: Sequence[tuple[str, CharacterStyle]],
    width: float | None,
) -> list[TextLine] | UNDETERMINED:
    """Return a paragraph's lines, an empty one holding its own style's one line.

    `UNDETERMINED` where a font is not here, or where text wraps by unknown widths.
    """
    characters: list[TextCharacter] = []
    fontLine: FontLine | None = None
    for text, style in spans or [("", resolveRunStyle(shown, None, None))]:
        measured = measureSpan(text.removesuffix(paragraphBreak), style)
        if measured is UNDETERMINED:
            return UNDETERMINED
        fontLine, drawn = measured
        characters += drawn
    assert fontLine is not None
    # No rule is known for a line too narrow for a letter.
    if width is not None and any(
        each.advance is UNDETERMINED or each.advance > width for each in characters
    ):
        return UNDETERMINED
    lineHeight = shown.lineHeight
    if not isinstance(lineHeight, TextLineHeight):
        lineHeight = naturalLineHeight
    first, left, right = (
        float(each or 0)
        for each in (shown.indentFirstLine, shown.indentLeft, shown.indentRight)
    )
    # Numbers fits text as though unindented when its first line has no indent.
    if not first:
        left = right = 0.0
    # A right indent narrows wrapped text and widens no automatic width (147).
    lines: list[TextLine] = []
    for number, line in enumerate(splitLines(
        characters, None if width is None else width - right, first, left
    )):
        used = findLineWidth(line)
        lines.append(TextLine(
            UNDETERMINED if used is UNDETERMINED
            else used + (left if number else first),
            frozenset(each.fontLine for each in line) or frozenset({fontLine}),
            lineHeight, any(each.substituted for each in line),
        ))
    return lines


def measureSpan(
    text: str, style: CharacterStyle
) -> tuple[FontLine, list[TextCharacter]] | UNDETERMINED:
    """Return the line a span's font sets, and each of its characters as drawn."""
    font = findDrawnFont(style)
    reader = UNDETERMINED if font is None else findFontReader(font)
    if reader is UNDETERMINED or style.fontSize is None:
        return UNDETERMINED
    size = float(style.fontSize)
    # Letter spacing is a percentage of the font size, added after each character.
    spacing = float(style.letterSpacing or 0) / 100 * size
    tags = findFeatureTags(
        style.fontVariant if isinstance(style.fontVariant, tuple) else (),
        bool(spacing),
    )
    cased = applyTransform(text, style.textTransform)
    if cased is UNDETERMINED:
        cased, tags = text, UNDETERMINED
    fontLine = reader.lineFind(size)
    # Raised text reaches higher and lowered text further down, and neither gives up
    # what an unshifted line takes.
    shift = float(style.baselineShift or 0)
    fontLine = replace(
        fontLine, ascent=fontLine.ascent + max(shift, 0),
        descent=fontLine.descent + max(-shift, 0),
    )
    characters: list[TextCharacter] = []
    for number, part in enumerate(cased.split(lineBreak)):
        if number:
            characters.append(TextCharacter(lineBreak, 0.0, fontLine))
        widths = (
            UNDETERMINED if tags is UNDETERMINED
            else reader.widthsFind(part, tags, size)
        )
        characters += [
            TextCharacter(
                each,
                UNDETERMINED if widths is UNDETERMINED else widths[place] + spacing,
                fontLine, substituted=not reader.isDrawable(each),
            )
            for place, each in enumerate(part)
        ]
    return fontLine, characters


def applyTransform(
    text: str, textTransform: TextTransform | None
) -> str | UNDETERMINED:
    """Return text as its transform draws it, Title Case following no known rule."""
    match textTransform:
        case None | TextTransform.NONE:
            return text
        case TextTransform.UPPERCASE:
            return text.upper()
        case TextTransform.CAPITALIZE:
            return "".join(
                each.upper() if before.isspace() else each
                for before, each in pairwise(f" {text}")
            )
        case TextTransform.TITLE_CASE:
            return UNDETERMINED


def splitLines(
    characters: Sequence[TextCharacter], width: float | None, first: float,
    left: float,
) -> list[Sequence[TextCharacter]]:
    """Return the characters of each line, a word too wide for one broken within it."""
    lines: list[Sequence[TextCharacter]] = []
    start, used = 0, first
    for begin, end in iterateWords(characters):
        word = characters[begin:end]
        if word[0].text == lineBreak:
            lines.append(characters[start:begin])
            start, used = end, left
            continue
        if width is None:
            continue
        wide = findLineWidth(word)
        assert wide is not UNDETERMINED
        if used + wide > width:
            if begin > start:
                lines.append(characters[start:begin])
                start, used = begin, left
            if used + wide > width:
                for index in range(begin, end):
                    advance = readAdvance(characters[index])
                    if index > start and used + advance > width and (
                        not characters[index].text.isspace()
                    ):
                        lines.append(characters[start:index])
                        start, used = index, left
                    used += advance
                continue
        used += sum(readAdvance(each) for each in word)
    return [*lines, characters[start:]]


def readAdvance(character: TextCharacter) -> float:
    """Return a character's advance, which wrapping text always knows."""
    assert character.advance is not UNDETERMINED
    return character.advance


def iterateWords(characters: Sequence[TextCharacter]) -> Iterator[tuple[int, int]]:
    """Yield each stretch no line breaks within, its trailing spaces included."""
    start = 0
    for index in range(1, len(characters)):
        if isBreakable(characters[index - 1].text, characters[index].text):
            yield start, index
            start = index
    if characters:
        yield start, len(characters)


def isBreakable(before: str, after: str) -> bool:
    """Report whether a line may break between two characters, by Unicode's UAX #14.

    A hyphen or a slash before a digit holds, so `2026-10-21` stays whole.
    """
    if lineBreak in (before, after):
        return True
    if after.isspace():
        return False
    if before.isspace():
        return True
    if after in hyphens or after in dashes:
        return False
    if before in dashes or before in hyphens and not after.isdigit():
        return True
    return (isIdeographic(before) or isIdeographic(after)) and (
        not unicodedata.category(after).startswith("P")
        and unicodedata.category(before) not in ("Ps", "Pi")
    )


def isIdeographic(character: str) -> bool:
    """Report whether a character is one a line breaks beside, as in Japanese."""
    return unicodedata.east_asian_width(character) in ("W", "F")


def findLineWidth(line: Sequence[TextCharacter]) -> float | UNDETERMINED:
    """Return a line's width, since trailing spaces hang past its end."""
    end = len(line)
    while end and line[end - 1].text.isspace():
        end -= 1
    advances = [
        each.advance for each in line[:end] if each.advance is not UNDETERMINED
    ]
    return UNDETERMINED if len(advances) < end else sum(advances)


def findLinesHeight(lines: Sequence[TextLine]) -> float | UNDETERMINED:
    """Return the height of every line, spacing separating each from the next.

    The last line is its natural height without its gap. An exact height instead
    splits it at the baseline, and its last line ends at its own descent. It alone
    ignores a substituted character's font and any leading macOS adds.
    """
    if any(
        (each.substituted or any(
            font.leading is UNDETERMINED for font in each.fontLines
        )) and each.lineHeight.mode is not TextLineHeightMode.EXACTLY
        for each in lines
    ):
        return UNDETERMINED
    height = 0.0
    for number, line in enumerate(lines, start=1):
        # The gap is the tallest font's alone, whatever the others state.
        tallest = max(line.fontLines, key=lambda each: each.ascent)
        ascent, gap = tallest.ascent, tallest.gap
        descent = max(each.descent for each in line.fontLines)
        # Known here, since any other mode returned above without it.
        leading = 0.0 if tallest.leading is UNDETERMINED else tallest.leading
        natural = float(sum(
            findNearestWhole(each) for each in (ascent, descent, gap, leading)
        ))
        amount, isLast = float(line.lineHeight.amount), number == len(lines)
        height += 0 if isLast else line.spaceAfter
        match line.lineHeight.mode:
            case TextLineHeightMode.EXACTLY:
                height += exactAscentShare * amount + descent if isLast else amount
            case _ if isLast:
                height += natural - gap
            case TextLineHeightMode.LINES:
                height += natural + (amount - 1) * (natural - gap)
            case TextLineHeightMode.AT_LEAST:
                height += max(amount, natural)
            case TextLineHeightMode.BETWEEN:
                height += natural + amount
    return height


__all__ = ["measureLine", "measureRichText"]
