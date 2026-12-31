# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every style value is judged alike, whether a script builds it or text is parsed into it.

A parser rejects only text it cannot read, and the check every edit shares judges the
value. A rule written in a parser never reaches a script, so each property of each style
is listed here: with a value at its limit, or as one whose values no number limits.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import pytest

import pybers
from pybers import (
    CellStyle,
    CharacterStyle,
    DrawableStyle,
    ParagraphStyle,
    TextLineHeight,
    TextLineHeightMode,
)
from pybers.drawable.text import cssNames
from pybers.style.cells import CellStyleProperty
from pybers.style.typographytext import characterProperties, textProperties

# Any, since each kind's calls take its own style alone.
type Style = Any


@dataclass(frozen=True)
class StyleKind:
    """One kind of style: its properties, its parser, and each call that takes one."""

    properties: frozenset[str]
    parse: Callable[[str], Style]
    edits: tuple[Callable[[pybers.Document, Style], object], ...]
    unlimited: frozenset[str]


cell = "Sheet 1::Lorem::A1"
colorsAndWords = frozenset({
    "background", "vertical-align", "text-wrap", "text-color", "text-transform",
    "text-align", "font", "font-family", "font-slant", "font-weight",
})
fontVariants = frozenset(
    each for each in textProperties if each.startswith("font-variant")
)
kinds: dict[str, StyleKind] = {
    "cell": StyleKind(
        frozenset(each.value for each in CellStyleProperty), pybers.parseCellStyle,
        (
            lambda document, style: document.cellSet(cell, cellStyle=style),
            lambda document, style: document.cellStyleUpdate(cell, style),
        ),
        colorsAndWords,
    ),
    "paragraph": StyleKind(
        frozenset(textProperties), pybers.parseParagraphStyle,
        (
            lambda document, style: document.cellSet(cell, paragraphStyle=style),
            lambda document, style: document.cellParagraphStyleUpdate(cell, style),
            lambda document, style: document.paragraphStyleUpdate(
                "pybers-prose", style
            ),
            lambda document, style: document.paragraphStyleAdd(
                "New", style, source="pybers-prose"
            ),
        ),
        colorsAndWords | fontVariants,
    ),
    "character": StyleKind(
        frozenset(characterProperties), pybers.parseCharacterStyle,
        (
            lambda document, style: document.cellCharacterStyleUpdate(cell, style),
            lambda document, style: document.characterStyleUpdate(
                "pybers-all-caps", style
            ),
            lambda document, style: document.characterStyleAdd("New", style),
        ),
        colorsAndWords | fontVariants,
    ),
    "drawable": StyleKind(
        frozenset(cssNames.values()), pybers.parseDrawableStyle,
        (
            lambda document, style: document.drawableStyleUpdate(
                "Sheet 1::@text-box", style
            ),
            lambda document, style: document.sheet().textBoxAdd("ipsum", style),
        ),
        # A border checks its own width as it is built, on every path.
        colorsAndWords | {
            "lock", "aspect-ratio-lock", "marker-start", "marker-end", "border",
            # A position may lie anywhere, off the sheet's origin included.
            "left-edge", "top-edge", "right-edge", "bottom-edge", "center-x",
            "center-y",
            # An image's own size, which a caller reads and never sets.
            "natural-width", "natural-height", "content-width",
            "content-height",
        },
    ),
}


def buildLineHeight(mode: TextLineHeightMode, amount: int) -> ParagraphStyle:
    return ParagraphStyle(lineHeight=TextLineHeight(mode, Decimal(amount)))


# A kind, a value as text, the same value as a script builds it, and whether it is kept.
values: tuple[tuple[str, str, Style, bool], ...] = (
    ("cell", "padding: 0pt", CellStyle(padding=Decimal(0)), True),
    ("cell", "padding: -4pt", CellStyle(padding=Decimal(-4)), False),
    ("paragraph", "font-size: 0pt", ParagraphStyle(fontSize=0), False),
    ("paragraph", "font-size: -5pt", ParagraphStyle(fontSize=-5), False),
    ("paragraph", "letter-spacing: -5%", ParagraphStyle(letterSpacing=-5), True),
    ("paragraph", "baseline-shift: -5pt", ParagraphStyle(baselineShift=-5), True),
    ("character", "font-size: 0pt", CharacterStyle(fontSize=0), False),
    ("character", "font-size: -5pt", CharacterStyle(fontSize=-5), False),
    ("character", "letter-spacing: -5%", CharacterStyle(letterSpacing=-5), True),
    ("character", "baseline-shift: -5pt", CharacterStyle(baselineShift=-5), True),
    ("paragraph", "indent-first-line: 0pt", ParagraphStyle(indentFirstLine=0), True),
    ("paragraph", "indent-first-line: -5pt", ParagraphStyle(indentFirstLine=-5), False),
    ("paragraph", "indent-left: 0pt", ParagraphStyle(indentLeft=0), True),
    ("paragraph", "indent-left: -5pt", ParagraphStyle(indentLeft=-5), False),
    ("paragraph", "indent-right: 0pt", ParagraphStyle(indentRight=0), True),
    ("paragraph", "indent-right: -5pt", ParagraphStyle(indentRight=-5), False),
    ("paragraph", "space-before: 6pt", ParagraphStyle(spaceBefore=6), True),
    ("paragraph", "space-before: -5pt", ParagraphStyle(spaceBefore=-5), False),
    ("paragraph", "space-after: 0pt", ParagraphStyle(spaceAfter=0), True),
    ("paragraph", "space-after: -5pt", ParagraphStyle(spaceAfter=-5), False),
    ("paragraph", "line-height: 0",
     buildLineHeight(TextLineHeightMode.LINES, 0), False),
    ("paragraph", "line-height: 0pt",
     buildLineHeight(TextLineHeightMode.EXACTLY, 0), False),
    ("paragraph", "line-height: -5pt",
     buildLineHeight(TextLineHeightMode.EXACTLY, -5), False),
    ("paragraph", "line-height: at-least 0pt",
     buildLineHeight(TextLineHeightMode.AT_LEAST, 0), True),
    ("paragraph", "line-height: between -5pt",
     buildLineHeight(TextLineHeightMode.BETWEEN, -5), False),
    ("drawable", "left: -20pt", DrawableStyle(left=Decimal(-20)), True),
    ("drawable", "top: -20pt", DrawableStyle(top=Decimal(-20)), True),
    ("drawable", "width: -5pt", DrawableStyle(width=Decimal(-5)), False),
    ("drawable", "width: 0pt", DrawableStyle(width=Decimal(0)), False),
    ("drawable", "height: -5pt", DrawableStyle(height=Decimal(-5)), False),
    ("drawable", "rotate: -30deg", DrawableStyle(rotate=Decimal(-30)), True),
    ("drawable", "scale: 2 1", DrawableStyle(scale=(Decimal(2), Decimal(1))), False),
    ("drawable", "z-index: 0", DrawableStyle(zIndex=0), False),
    ("drawable", "opacity: 120%", DrawableStyle(opacity=Decimal("1.2")), False),
    ("drawable", "opacity: -5%", DrawableStyle(opacity=Decimal("-0.05")), False),
    ("drawable", "opacity: 1.2", DrawableStyle(opacity=Decimal("1.2")), False),
    ("drawable", "padding: -4pt", DrawableStyle(padding=Decimal(-4)), False),
    ("drawable", "object-view-box: xywh(0pt 0pt 0pt 10pt)", DrawableStyle(
        objectViewBox=pybers.DrawableViewBox(
            Decimal(0), Decimal(0), Decimal(0), Decimal(10)
        )
    ), False),
)


def createDocument() -> pybers.Document:
    document = pybers.create("en_US")
    document.sheet().tableAdd("Lorem", rows=1, cols=1).cell("A1").value = "Lorem"
    document.sheet().textBoxAdd("Lorem", DrawableStyle(left=200, top=0))
    return document


@pytest.mark.parametrize("kind", kinds)
def testEveryPropertyIsListedWithALimitOrAsHavingNone(kind: str) -> None:
    listed = {text.partition(":")[0] for each, text, _, _ in values if each == kind}
    assert kinds[kind].properties - kinds[kind].unlimited - listed == set()


@pytest.mark.parametrize(
    ("kind", "text", "style", "kept"), values,
    ids=[f"{kind} {text}" for kind, text, _, _ in values],
)
def testAValueIsJudgedAlikeFromTextAndFromAScript(
    kind: str, text: str, style: Style, kept: bool
) -> None:
    parsed = kinds[kind].parse(text)
    assert parsed == style
    for edit in kinds[kind].edits:
        for given in (parsed, style):
            document = createDocument()
            if kept:
                edit(document, given)
                continue
            before = pybers.formatJsonForm(document)
            with pytest.raises(pybers.WriteError):
                edit(document, given)
            assert pybers.formatJsonForm(document) == before


@pytest.mark.parametrize("value", [9.5, "9pt", True, Decimal("NaN")])
def testAFontSizeThatIsNoFiniteNumberIsRejected(value: object) -> None:
    with pytest.raises(pybers.WriteError, match="is not a finite number"):
        createDocument().paragraphStyleUpdate(
            "pybers-prose", ParagraphStyle(fontSize=value)  # type: ignore[arg-type]
        )


def testAWeightThatIsNoKeywordIsRejected() -> None:
    with pytest.raises(pybers.WriteError, match="is not a `TypefaceWeight`"):
        createDocument().paragraphStyleUpdate(
            "pybers-prose", ParagraphStyle(fontWeight=-5)  # type: ignore[arg-type]
        )


def testATableSectionsTextIsJudgedAsAnyParagraphStyleIs() -> None:
    document = createDocument()
    table = document.table()
    style = pybers.parseTableStyle("body-font-size: -5pt", table.tableStyle)
    with pytest.raises(pybers.TableStyleError, match="must be greater than 0"):
        table.tableStyleSet(style)
