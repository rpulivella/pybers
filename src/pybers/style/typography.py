# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The properties of a text style, and a document's named paragraph and character styles.

`ParagraphStyle` and `CharacterStyle` hold what a style states, as `CellStyle` does for
a cell's box, and a property is None when the style leaves it to the text beneath.
`ParagraphStyleApplied` is what a cell or a table section follows: a named paragraph
style and the variation over it, as a CSS class and an inline style.
Numbers stores a paragraph style's character properties on the same archive as its
paragraph properties, so `ParagraphStyle` holds both, and the two classes share one base
so their character properties cannot diverge. A stored property pybers does not model
is kept as protobuf text under its archive field name, so it survives a round trip and
appears in the JSON form (findings-04-text.md).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any, ClassVar, overload, override

from pybers.absence import UNDETERMINED
from pybers.addressing.text import formatQuotedReferenceText
from pybers.color.colors import Color
from pybers.errors import (
    Message,
    PybersError,
    WriteError,
    composeChoiceRejection,
    composeRejection,
    nothingWritten,
)
from pybers.format.text import parseSettingName
from pybers.status import PartSkip
from pybers.typeface.fonts import TypefaceFont, TypefaceSlant
from pybers.validation import (
    Validated,
    ValueRule,
    buildKindRule,
    buildNumberRule,
    findNoRejection,
)


class TypefaceWeight(StrEnum):
    """The bold flag a text style sets, named by CSS's two weight keywords.

    `bold` makes Numbers draw the typeface's own Bold font, whatever the weight of
    the stored font (107-font-bold-italic).
    """

    NORMAL = "normal"
    BOLD = "bold"


class TextAlign(StrEnum):
    """How a paragraph's lines align across its width; `auto` aligns by content."""

    AUTO = "auto"
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"
    JUSTIFY = "justify"


class TextTransform(StrEnum):
    """How a run's letters are cased, by CSS's `text-transform` and one word of its own.

    `capitalize` is Numbers' Start Case, and `title-case`, which CSS lacks, its Title
    Case. Numbers' Small Caps scales capitals down, so pybers never writes it.
    """

    NONE = "none"
    UPPERCASE = "uppercase"
    CAPITALIZE = "capitalize"
    TITLE_CASE = "title-case"


class TextLineHeightMode(StrEnum):
    """A line spacing mode, one for each entry in Numbers' Spacing menu."""

    LINES = "lines"
    EXACTLY = "exactly"
    AT_LEAST = "at-least"
    BETWEEN = "between"


@dataclass(frozen=True, slots=True)
class TextLineHeight:
    """A paragraph's line spacing: its mode, and an amount in lines or in points."""

    mode: TextLineHeightMode
    amount: Decimal


# Unannotated, because mypy accepts a sentinel as a type only in this exact form.
# A property set explicitly to none, showing its own default over the text beneath.
INITIAL = sentinel("INITIAL")


class FontVariantValue(StrEnum):
    """One OpenType feature Numbers can store, by the CSS `font-variant-*` keyword."""

    LINING_NUMS = "lining-nums"
    OLDSTYLE_NUMS = "oldstyle-nums"
    PROPORTIONAL_NUMS = "proportional-nums"
    TABULAR_NUMS = "tabular-nums"
    DIAGONAL_FRACTIONS = "diagonal-fractions"
    STACKED_FRACTIONS = "stacked-fractions"
    ORDINAL = "ordinal"
    SLASHED_ZERO = "slashed-zero"
    SMALL_CAPS = "small-caps"
    ALL_SMALL_CAPS = "all-small-caps"
    PETITE_CAPS = "petite-caps"
    ALL_PETITE_CAPS = "all-petite-caps"
    SUPER = "super"
    SUB = "sub"
    COMMON_LIGATURES = "common-ligatures"
    NO_COMMON_LIGATURES = "no-common-ligatures"
    DISCRETIONARY_LIGATURES = "discretionary-ligatures"
    NO_DISCRETIONARY_LIGATURES = "no-discretionary-ligatures"
    HISTORICAL_LIGATURES = "historical-ligatures"
    NO_HISTORICAL_LIGATURES = "no-historical-ligatures"
    CONTEXTUAL = "contextual"
    NO_CONTEXTUAL = "no-contextual"
    SWASH = "swash"
    HISTORICAL_FORMS = "historical-forms"
    STYLESET_1 = "styleset(1)"
    STYLESET_2 = "styleset(2)"
    STYLESET_3 = "styleset(3)"
    STYLESET_4 = "styleset(4)"
    STYLESET_5 = "styleset(5)"
    STYLESET_6 = "styleset(6)"
    STYLESET_7 = "styleset(7)"
    STYLESET_8 = "styleset(8)"
    STYLESET_9 = "styleset(9)"
    STYLESET_10 = "styleset(10)"
    STYLESET_11 = "styleset(11)"
    STYLESET_12 = "styleset(12)"
    STYLESET_13 = "styleset(13)"
    STYLESET_14 = "styleset(14)"
    STYLESET_15 = "styleset(15)"
    STYLESET_16 = "styleset(16)"
    STYLESET_17 = "styleset(17)"
    STYLESET_18 = "styleset(18)"
    STYLESET_19 = "styleset(19)"
    STYLESET_20 = "styleset(20)"

    @property
    def longhand(self) -> str:
        """Return the CSS longhand this value belongs to, `font-variant-numeric`."""
        return fontVariantLonghands[self]

    @property
    def group(self) -> str:
        """Return the choice this value belongs to, such as `numeral-case`."""
        return fontVariantGroups.get(self, self.value)


# Each value's longhand, the five CSS `font-variant-*` properties Numbers can store.
fontVariantLonghands: frozendict[FontVariantValue, str] = frozendict({
    **{each: "font-variant-numeric" for each in (
        FontVariantValue.LINING_NUMS, FontVariantValue.OLDSTYLE_NUMS,
        FontVariantValue.PROPORTIONAL_NUMS, FontVariantValue.TABULAR_NUMS,
        FontVariantValue.DIAGONAL_FRACTIONS, FontVariantValue.STACKED_FRACTIONS,
        FontVariantValue.ORDINAL, FontVariantValue.SLASHED_ZERO,
    )},
    **{each: "font-variant-caps" for each in (
        FontVariantValue.SMALL_CAPS, FontVariantValue.ALL_SMALL_CAPS,
        FontVariantValue.PETITE_CAPS, FontVariantValue.ALL_PETITE_CAPS,
    )},
    FontVariantValue.SUPER: "font-variant-position",
    FontVariantValue.SUB: "font-variant-position",
    **{each: "font-variant-ligatures" for each in (
        FontVariantValue.COMMON_LIGATURES, FontVariantValue.NO_COMMON_LIGATURES,
        FontVariantValue.DISCRETIONARY_LIGATURES,
        FontVariantValue.NO_DISCRETIONARY_LIGATURES,
        FontVariantValue.HISTORICAL_LIGATURES, FontVariantValue.NO_HISTORICAL_LIGATURES,
        FontVariantValue.CONTEXTUAL, FontVariantValue.NO_CONTEXTUAL,
    )},
    FontVariantValue.SWASH: "font-variant-alternates",
    FontVariantValue.HISTORICAL_FORMS: "font-variant-alternates",
    **{each: "font-variant-alternates" for each in FontVariantValue
       if each.value.startswith("styleset(")},
})
fontVariantLonghandNames: tuple[str, ...] = tuple(dict.fromkeys(
    fontVariantLonghands.values()
))
# Each value's choice, a group of mutually exclusive features in CSS and in Numbers.
# Ordinals share Numbers' vertical position with super and sub, which CSS does not.
fontVariantGroups: frozendict[FontVariantValue, str] = frozendict({
    FontVariantValue.LINING_NUMS: "numeral-case",
    FontVariantValue.OLDSTYLE_NUMS: "numeral-case",
    FontVariantValue.PROPORTIONAL_NUMS: "numeral-spacing",
    FontVariantValue.TABULAR_NUMS: "numeral-spacing",
    FontVariantValue.DIAGONAL_FRACTIONS: "fractions",
    FontVariantValue.STACKED_FRACTIONS: "fractions",
    FontVariantValue.ORDINAL: "position", FontVariantValue.SUPER: "position",
    FontVariantValue.SUB: "position",
    FontVariantValue.SMALL_CAPS: "caps", FontVariantValue.ALL_SMALL_CAPS: "caps",
    FontVariantValue.PETITE_CAPS: "caps", FontVariantValue.ALL_PETITE_CAPS: "caps",
    FontVariantValue.COMMON_LIGATURES: "common-ligatures",
    FontVariantValue.NO_COMMON_LIGATURES: "common-ligatures",
    FontVariantValue.DISCRETIONARY_LIGATURES: "discretionary-ligatures",
    FontVariantValue.NO_DISCRETIONARY_LIGATURES: "discretionary-ligatures",
    FontVariantValue.HISTORICAL_LIGATURES: "historical-ligatures",
    FontVariantValue.NO_HISTORICAL_LIGATURES: "historical-ligatures",
    FontVariantValue.CONTEXTUAL: "contextual",
    FontVariantValue.NO_CONTEXTUAL: "contextual",
})


@dataclass(frozen=True, slots=True)
class FontVariantAat:
    """A stored feature pair no `FontVariantValue` names, kept so it survives a save.

    Its text form is `aat(99 0)`, its Apple Advanced Typography type and selector.
    """

    featureType: int
    featureSelector: int

    def __post_init__(self) -> None:
        """Reject a type or selector Numbers cannot store, each 32 bits unsigned."""
        for name, number in (
            ("type", self.featureType), ("selector", self.featureSelector),
        ):
            if not 0 <= number <= aatNumberLimit:
                raise TextStyleError(composeRejection(
                    f"The feature {name} {number}",
                    f"is not between 0-{aatNumberLimit}",
                    "Provide a whole number in that range",
                ))

    @override
    def __str__(self) -> str:
        """Return the pair as `aat(99 0)`, the text `parse` reads back."""
        return f"aat({self.featureType} {self.featureSelector})"

    @classmethod
    def parse(cls, text: str) -> FontVariantAat:
        """Return the pair `aat(99 0)` specifies, rejecting any other text."""
        body = text.strip().removeprefix("aat(").removesuffix(")")
        numbers = body.split()
        if (
            not text.strip().startswith("aat(") or not text.strip().endswith(")")
            or len(numbers) != 2 or not all(each.isdigit() for each in numbers)
        ):
            raise TextStyleError(composeRejection(
                f"The feature {text!r}", "is not a pair of whole numbers",
                "Write it as aat(TYPE SELECTOR), such as aat(99 0)",
            ))
        return cls(int(numbers[0]), int(numbers[1]))


type FontVariantEntry = FontVariantValue | FontVariantAat
type FontVariantPair = tuple[int, int]
# The pairs Numbers stores for each value, in the order it stores them. Each pair is the
# selector SFNTLayoutTypes.h (macOS 27.2 SDK) names at the line given, and those
# 05-opentype, 07-text-superscript and 32-named-styles hold are measured there too.
fontVariantPairs: frozendict[
    FontVariantValue, tuple[FontVariantPair, ...]
] = frozendict({
    FontVariantValue.OLDSTYLE_NUMS: ((21, 0),),  # line 365, 05-opentype
    FontVariantValue.LINING_NUMS: ((21, 1),),  # line 366, 05-opentype
    FontVariantValue.TABULAR_NUMS: ((6, 0),),  # line 176, 32-named-styles
    FontVariantValue.PROPORTIONAL_NUMS: ((6, 1),),  # line 177, 05-opentype
    FontVariantValue.STACKED_FRACTIONS: ((11, 1),),  # line 231
    FontVariantValue.DIAGONAL_FRACTIONS: ((11, 2),),  # line 232
    FontVariantValue.SUPER: ((10, 1),),  # line 218, 07-text-superscript
    FontVariantValue.SUB: ((10, 2),),  # line 219, 07-text-superscript
    FontVariantValue.ORDINAL: ((10, 3),),  # line 220, 07-text-superscript
    FontVariantValue.SLASHED_ZERO: ((14, 4),),  # line 255, 05-opentype
    FontVariantValue.SMALL_CAPS: ((37, 1),),  # line 612
    FontVariantValue.PETITE_CAPS: ((37, 2),),  # line 613
    FontVariantValue.ALL_SMALL_CAPS: ((38, 1), (37, 1)),  # lines 623 and 612
    FontVariantValue.ALL_PETITE_CAPS: ((38, 2), (37, 2)),  # lines 624 and 613
    FontVariantValue.COMMON_LIGATURES: ((1, 2),),  # line 103
    FontVariantValue.NO_COMMON_LIGATURES: ((1, 3),),  # line 104, 05-opentype
    FontVariantValue.DISCRETIONARY_LIGATURES: ((1, 4),),  # line 105, 05-opentype
    FontVariantValue.NO_DISCRETIONARY_LIGATURES: ((1, 5),),  # line 106
    FontVariantValue.HISTORICAL_LIGATURES: ((1, 20),),  # line 121
    FontVariantValue.NO_HISTORICAL_LIGATURES: ((1, 21),),  # line 122
    FontVariantValue.CONTEXTUAL: ((36, 0),),  # line 597
    FontVariantValue.NO_CONTEXTUAL: ((36, 1),),  # line 598
    FontVariantValue.SWASH: ((36, 2),),  # line 599
    # OpenType hist: type 40 is absent from the header, and 05-opentype measures it.
    FontVariantValue.HISTORICAL_FORMS: ((40, 0),),
    # Stylistic set n is selector 2n, lines 549 to 587; set 3 measured in 05-opentype.
    **{
        FontVariantValue(f"styleset({number})"): ((35, 2 * number),)
        for number in range(1, 21)
    },
})
# The largest feature type or selector `FontFeatureArchive` stores, a uint32.
aatNumberLimit: int = 2**32 - 1


def findFontVariantConflict(
    entries: Sequence[FontVariantEntry],
) -> tuple[FontVariantValue, FontVariantValue] | None:
    """Return the first value conflicting with one before it, and that earlier one.

    The one place a contradiction is decided: two values of one choice, such as
    `oldstyle-nums` beside `lining-nums`. A stored pair pybers cannot name is a
    `FontVariantAat`, which conflicts with nothing.
    """
    seen: list[FontVariantValue] = []
    for each in entries:
        if not isinstance(each, FontVariantValue):
            continue
        for earlier in seen:
            if earlier.group == each.group:
                return earlier, each
        seen.append(each)
    return None


def validateFontVariant(entries: Sequence[FontVariantEntry]) -> None:
    """Reject a value conflicting with one before it, naming both."""
    found = findFontVariantConflict(entries)
    if found is None:
        return
    earlier, later = found
    raise TextStyleError(composeRejection(
        f"The font-variant values {earlier} and {later}",
        "choose the same feature differently", "Keep one of them",
    ))


# The ligature choices Numbers' Ligatures menu overrides unless it is Use Default
# (112b, 115), so a save writes Use Default beside any of them and the pairs decide.
ligaturesMenuGroups: frozenset[str] = frozenset({
    "common-ligatures", "discretionary-ligatures", "historical-ligatures",
})
# The values that turn a feature off, which a font lacking the feature leaves as is.
fontVariantOffValues: frozenset[FontVariantValue] = frozenset({
    FontVariantValue.NO_COMMON_LIGATURES, FontVariantValue.NO_DISCRETIONARY_LIGATURES,
    FontVariantValue.NO_HISTORICAL_LIGATURES, FontVariantValue.NO_CONTEXTUAL,
})
# Numbers' Small Caps, which scales capitals down rather than drawing small capitals.
syntheticSmallCaps: str = "capitalization: kSmallCaps"

# Bold where macOS's verdict is unrecorded: right for 637 of 663 static catalog fonts.
boldWeight: int = 600

# What Numbers names the character style and the list style that state nothing.
noStyleName: str = "None"

type TextStyleFont = str | TypefaceFont

class TextStyleError(PybersError, ValueError):
    """A style's text or properties state something its kind of style cannot."""


# The OpenType tag each numeral keyword requests, the one map from one to the other.
numeralTags: frozendict[FontVariantValue, str] = frozendict({
    FontVariantValue.LINING_NUMS: "lnum", FontVariantValue.OLDSTYLE_NUMS: "onum",
    FontVariantValue.PROPORTIONAL_NUMS: "pnum", FontVariantValue.TABULAR_NUMS: "tnum",
})


def findStyleFont(style: TextStyleBase) -> TypefaceFont | None:
    """Return the font a style specifies, or None where pybers knows none by its name.

    The one lookup of a style's font: the font a caller gave it, while the style still
    states that font's name, else the typefaces pybers knows.
    """
    if not isinstance(style.font, str):
        return None
    given = style._fontGiven
    if given is not None and given.postScriptName == style.font:
        return given
    # Imported here, as reading the typefaces loads the selection engine.
    from pybers.typeface.typefaces import findKnownFont

    return findKnownFont(style.font)


def findDrawnFont(style: TextStyleBase) -> TypefaceFont | None:
    """Return the font Numbers draws a resolved style in, or None where unknown here.

    A bold or italic flag that disagrees with the font chooses another, as macOS does
    (findings-04-text.md).
    """
    known = findStyleFont(style)
    if known is None:
        return None
    _, weight, slant = findFontFlags(known, None, None)
    if style.fontWeight in (None, weight) and style.fontSlant in (None, slant):
        return known
    from pybers.typeface.typefaces import findTraitFont

    return findTraitFont(
        known,
        None if style.fontWeight in (None, weight)
        else style.fontWeight is TypefaceWeight.BOLD,
        None if style.fontSlant in (None, slant)
        else style.fontSlant is not TypefaceSlant.NORMAL,
    )


def validateNumeralsDrawn(style: TextStyleBase, stated: TextStyleBase) -> None:
    """Reject numerals `style` shows that its font does not draw as stated.

    The one place this is decided, from the font's own file, and only when `stated`,
    what a call gives, sets a font or features. A font pybers cannot find or read, or
    whose numerals it cannot decide, passes.
    """
    if stated.font is None and stated.fontVariant is None:
        return
    if not isinstance(style.fontVariant, tuple):
        return
    numerals = [each for each in style.fontVariant if each in numeralTags]
    known = findStyleFont(style)
    if not numerals or known is None:
        return
    # Imported here, as reading a font loads fontTools.
    from pybers.typeface._numerals import findDrawnStatements, findUndrawnNumerals

    file = Path(known.file)
    undrawn = findUndrawnNumerals(
        file, known.postScriptName, frozenset(numeralTags[each] for each in numerals)
    )
    if undrawn is UNDETERMINED or not undrawn:
        return
    drawn = findDrawnStatements(file, known.postScriptName)
    # The map's order writes case before spacing, as CSS does.
    choices = [] if drawn is UNDETERMINED else [
        " ".join(value for value, tag in numeralTags.items() if tag in drawnTags)
        for drawnTags in drawn
    ]
    raise composeChoiceRejection(
        WriteError, " ".join(each.value for each in numerals),
        "a numeral combination the typeface "
        f"{formatQuotedReferenceText(known.typeface)} draws", choices, nothingWritten,
    )


@dataclass(frozen=True, slots=True)
class FontVariantIncluded:
    """What a style's font makes of its features: those kept, and the skip reported.

    `skipped` reports features dropped, or a font whose features went unvalidated,
    and is None where the font includes every feature.
    """

    fontVariant: tuple[FontVariantEntry, ...] | INITIAL | None
    skipped: PartSkip | None = None


def resolveFeaturesIncluded(
    style: TextStyleBase, stated: TextStyleBase, place: str
) -> FontVariantIncluded:
    """Return the features `style` keeps on its font, rejecting one stated it lacks.

    The one place a feature is decided against its font. A feature `stated` gives that
    the font lacks is rejected. One a new font lacks or cannot draw beside the rest, or
    an off value with nothing to turn off, is dropped and reported, as Numbers draws
    none of them (findings-04-text.md). A font pybers cannot find is reported.
    """
    kept = style.fontVariant
    if (stated.font is None and stated.fontVariant is None) or not (
        isinstance(kept, tuple) and kept and isinstance(style.font, str)
    ):
        return FontVariantIncluded(kept)
    known = findStyleFont(style)
    # Imported here, as reading a font loads fontTools.
    from pybers.typeface._features import findTypefaceFeatures

    features = UNDETERMINED if known is None else findTypefaceFeatures(known)
    if features is UNDETERMINED:
        return FontVariantIncluded(kept, PartSkip(
            place, f"specifies {style.font}, which pybers cannot find here, so its "
            "features were not validated",
        ))
    given = stated.fontVariant if isinstance(stated.fontVariant, tuple) else ()
    validated = kept if stated.font is not None else given
    lacking = [each for each in validated if each not in features.fontVariant]
    numerals = [each for each in kept if each in numeralTags and each not in lacking]
    carried = [each for each in numerals if each not in given]
    if carried and known is not None:
        from pybers.typeface._numerals import findUndrawnNumerals

        undrawn = findUndrawnNumerals(
            Path(known.file), known.postScriptName,
            frozenset(numeralTags[each] for each in numerals),
        )
        if undrawn is not UNDETERMINED:
            lacking += [each for each in carried if numeralTags[each] in undrawn]
    for each in lacking:
        if each in given and each not in fontVariantOffValues:
            raise composeChoiceRejection(
                WriteError, str(each), f"a feature the font {style.font} includes",
                [str(value) for value in features.fontVariant], nothingWritten,
            )
    if not lacking:
        return FontVariantIncluded(kept)
    dropped = " and ".join(str(each) for each in lacking)
    return FontVariantIncluded(
        tuple(each for each in kept if each not in lacking),
        PartSkip(place, f"states {dropped}, which {style.font} lacks, so "
                 f"{'they were' if len(lacking) > 1 else 'it was'} dropped"),
    )


def buildStatedRule(name: str, rule: ValueRule) -> ValueRule:
    """Return a rule that also rejects a property set explicitly to none.

    Numbers rewrites each on saving, the font as Helvetica, the color as a transparent
    No Fill and the line height as nothing (114b-initial-and-lists-saved), so pybers
    carries them through and never writes them.
    """
    def findRejection(value: object) -> Message | None:
        if value is not INITIAL:
            return rule(value)
        return composeRejection(
            f"The {name} initial", "is not supported",
            "Omit the property so the text beneath decides, or give "
            "text a transparent color",
        )
    return findRejection


def findLineHeightRejection(value: object) -> Message | None:
    """Return why a line height is not one Numbers draws, or None.

    Numbers drops an exact height of zero or less (findings-04-text.md).
    """
    if not isinstance(value, TextLineHeight):
        return buildKindRule("line height", TextLineHeight)(value)
    exact = value.mode in (TextLineHeightMode.LINES, TextLineHeightMode.EXACTLY)
    return buildNumberRule(
        "line height", Decimal(0), exclusive=exact,
        fix=None if exact else "Provide 0pt or a greater length",
    )(value.amount)


def buildSpacingRule(name: str) -> ValueRule:
    """Return the rule of an indent or a space, which Numbers never takes negative."""
    return buildNumberRule(name, Decimal(0))


def findFontFlags(
    font: TextStyleFont | INITIAL | None, fontWeight: TypefaceWeight | None,
    fontSlant: TypefaceSlant | None,
) -> tuple[str | INITIAL | None, TypefaceWeight | None, TypefaceSlant | None]:
    """Return a font's PostScript name and both flags, each the font's own trait.

    A flag a run inherits overrules the font a style names, so both are stated, false
    included, and a flag contradicting the font is rejected (findings-04-text.md). A
    bare PostScript name keeps the flags given, for the save to resolve.
    """
    if not isinstance(font, TypefaceFont):
        return font, fontWeight, fontSlant
    bold = font.weight >= boldWeight if font.bold is None else font.bold
    weight = TypefaceWeight.BOLD if bold else TypefaceWeight.NORMAL
    slant = (
        TypefaceSlant.NORMAL if font.slant is TypefaceSlant.NORMAL
        else TypefaceSlant.ITALIC
    )
    for stated, trait, name in (
        (fontWeight, weight, "font-weight"), (fontSlant, slant, "font-slant"),
    ):
        if stated is not None and stated != trait:
            raise TextStyleError(composeRejection(
                f"The {name} {stated}",
                f"contradicts the font {font.postScriptName}, whose own {name} is "
                f"{trait}",
                "Choose the font with that trait, or omit the flag",
            ))
    return font.postScriptName, weight, slant


@dataclass(frozen=True, slots=True, init=False)
class TextStyleBase(Validated):
    """The character properties paragraph and character styles share.

    `font` holds a PostScript name, given directly or as a `TypefaceFont`. A
    property set explicitly to none is `INITIAL`, and `archiveFields` holds every other
    stored field, by its archive field name. `letterSpacing` is a percentage of the font
    size, and `baselineShift` a signed length in points, positive raising the text.
    `_boldGuessed` is true where `fontWeight` came from the font's weight, since
    macOS's verdict on it is unrecorded, so a document's own evidence may replace it.
    `_fontGiven` is the `TypefaceFont` a caller gave, so its file is found again.
    """

    font: str | INITIAL | None = None
    fontWeight: TypefaceWeight | None = None
    fontSlant: TypefaceSlant | None = None
    fontSize: Decimal | None = None
    textColor: Color | INITIAL | None = None
    textTransform: TextTransform | None = None
    fontVariant: tuple[FontVariantEntry, ...] | INITIAL | None = None
    letterSpacing: Decimal | None = None
    baselineShift: Decimal | None = None
    archiveFields: frozendict[str, str] = field(default_factory=frozendict)
    _boldGuessed: bool = field(default=False, init=False, repr=False, compare=False)
    _fontGiven: TypefaceFont | None = field(default=None, repr=False, compare=False)

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "font": buildStatedRule("font", buildKindRule("font", str)),
        "fontWeight": buildKindRule("font weight", TypefaceWeight),
        "fontSlant": buildKindRule("font slant", TypefaceSlant),
        "fontSize": buildNumberRule("font size", Decimal(0), exclusive=True),
        "textColor": buildStatedRule("text-color", buildKindRule("text color", Color)),
        "textTransform": buildKindRule("text transform", TextTransform),
        "fontVariant": findNoRejection,
        "letterSpacing": buildNumberRule("letter spacing"),
        "baselineShift": buildNumberRule("baseline shift"),
        "archiveFields": findNoRejection,
    })

    def _characterSet(
        self, font: TextStyleFont | INITIAL | None,
        fontWeight: TypefaceWeight | None,
        fontSlant: TypefaceSlant | None, fontSize: Decimal | int | None,
        textColor: Color | INITIAL | None,
        textTransform: TextTransform | None,
        fontVariant: Sequence[FontVariantEntry] | INITIAL | None,
        letterSpacing: Decimal | int | None, baselineShift: Decimal | int | None,
        archiveFields: frozendict[str, str], fontGiven: TypefaceFont | None,
    ) -> None:
        """Set the character properties, holding a font by name and an int as Decimal.

        No features is `INITIAL`, since Numbers stores no list as features set to none.
        Real small capitals, or any casing, replace Numbers' synthetic Small Caps.
        """
        if fontVariant is not None and fontVariant is not INITIAL:
            fontVariant = tuple(fontVariant)
            validateFontVariant(fontVariant)
            if any(
                isinstance(each, FontVariantValue)
                and each.group in ligaturesMenuGroups for each in fontVariant
            ):
                # The save writes Numbers' Ligatures menu beside the value (115).
                archiveFields = frozendict({
                    name: text for name, text in archiveFields.items()
                    if name != "ligatures"
                })
            if not fontVariant:
                fontVariant = INITIAL
        if archiveFields.get("capitalization") == syntheticSmallCaps and (
            textTransform is not None or any(
                isinstance(each, FontVariantValue)
                and each.longhand == "font-variant-caps"
                for each in (fontVariant if isinstance(fontVariant, tuple) else ())
            )
        ):
            archiveFields = frozendict({
                name: text for name, text in archiveFields.items()
                if name != "capitalization"
            })
            textTransform = textTransform or TextTransform.NONE
        if isinstance(font, TypefaceFont):
            fontGiven = font
        name, weight, slant = findFontFlags(font, fontWeight, fontSlant)
        fontSize, letterSpacing, baselineShift = (
            Decimal(each) if isinstance(each, int) and not isinstance(each, bool)
            else each for each in (fontSize, letterSpacing, baselineShift)
        )
        guessed = isinstance(font, TypefaceFont) and font.bold is None and (
            fontWeight is None
        )
        for each, value in (
            ("font", name), ("fontWeight", weight), ("fontSlant", slant),
            ("fontSize", fontSize), ("textColor", textColor),
            ("textTransform", textTransform), ("fontVariant", fontVariant),
            ("letterSpacing", letterSpacing), ("baselineShift", baselineShift),
            ("archiveFields", archiveFields), ("_boldGuessed", guessed),
            ("_fontGiven", fontGiven),
        ):
            object.__setattr__(self, each, value)


@dataclass(frozen=True, slots=True, init=False)
class CharacterStyle(TextStyleBase):
    """The properties a character style states for a span of text, none inherited."""

    def __init__(
        self, *, font: TextStyleFont | INITIAL | None = None,
        fontWeight: TypefaceWeight | None = None,
        fontSlant: TypefaceSlant | None = None,
        fontSize: Decimal | int | None = None,
        textColor: Color | INITIAL | None = None,
        textTransform: TextTransform | None = None,
        fontVariant: Sequence[FontVariantEntry] | INITIAL | None = None,
        letterSpacing: Decimal | int | None = None,
        baselineShift: Decimal | int | None = None,
        archiveFields: frozendict[str, str] = frozendict(),
        _fontGiven: TypefaceFont | None = None,
    ) -> None:
        """Set a run's character properties; None leaves a property unstated."""
        self._characterSet(
            font, fontWeight, fontSlant, fontSize, textColor, textTransform,
            fontVariant, letterSpacing, baselineShift, archiveFields, _fontGiven,
        )


@dataclass(frozen=True, slots=True, init=False)
class ParagraphStyle(TextStyleBase):
    """The paragraph and character properties a paragraph style states.

    Between two paragraphs, the larger of one's `spaceAfter` and the next's
    `spaceBefore` applies. `archiveParagraphFields` holds the stored paragraph fields
    pybers does not model.
    """

    textAlign: TextAlign | None = None
    lineHeight: TextLineHeight | INITIAL | None = None
    indentFirstLine: Decimal | None = None
    indentLeft: Decimal | None = None
    indentRight: Decimal | None = None
    spaceBefore: Decimal | None = None
    spaceAfter: Decimal | None = None
    archiveParagraphFields: frozendict[str, str] = field(default_factory=frozendict)

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        **TextStyleBase.rules,
        "textAlign": buildKindRule("text alignment", TextAlign),
        "lineHeight": buildStatedRule("line-height", findLineHeightRejection),
        "indentFirstLine": buildSpacingRule("first line indent"),
        "indentLeft": buildSpacingRule("left indent"),
        "indentRight": buildSpacingRule("right indent"),
        "spaceBefore": buildSpacingRule("space before"),
        "spaceAfter": buildSpacingRule("space after"),
        "archiveParagraphFields": findNoRejection,
    })

    def __init__(
        self, *, font: TextStyleFont | INITIAL | None = None,
        fontWeight: TypefaceWeight | None = None,
        fontSlant: TypefaceSlant | None = None,
        fontSize: Decimal | int | None = None,
        textColor: Color | INITIAL | None = None,
        textTransform: TextTransform | None = None,
        fontVariant: Sequence[FontVariantEntry] | INITIAL | None = None,
        letterSpacing: Decimal | int | None = None,
        baselineShift: Decimal | int | None = None,
        archiveFields: frozendict[str, str] = frozendict(),
        textAlign: TextAlign | None = None,
        lineHeight: TextLineHeight | INITIAL | None = None,
        indentFirstLine: Decimal | int | None = None,
        indentLeft: Decimal | int | None = None,
        indentRight: Decimal | int | None = None,
        spaceBefore: Decimal | int | None = None,
        spaceAfter: Decimal | int | None = None,
        archiveParagraphFields: frozendict[str, str] = frozendict(),
        _fontGiven: TypefaceFont | None = None,
    ) -> None:
        """Set a paragraph's properties; None leaves a property unstated."""
        self._characterSet(
            font, fontWeight, fontSlant, fontSize, textColor, textTransform,
            fontVariant, letterSpacing, baselineShift, archiveFields, _fontGiven,
        )
        object.__setattr__(self, "textAlign", textAlign)
        object.__setattr__(self, "lineHeight", lineHeight)
        for each, length in (
            ("indentFirstLine", indentFirstLine), ("indentLeft", indentLeft),
            ("indentRight", indentRight), ("spaceBefore", spaceBefore),
            ("spaceAfter", spaceAfter),
        ):
            if isinstance(length, int) and not isinstance(length, bool):
                length = Decimal(length)
            object.__setattr__(self, each, length)
        object.__setattr__(self, "archiveParagraphFields", archiveParagraphFields)


@dataclass(frozen=True, slots=True)
class ParagraphStyleNamed:
    """A named paragraph style, and whether Numbers lists it in its style menu.

    `_identifier` is its archive, None until a save creates one. `_overrideCount` is
    the count its archive records, kept because the properties cannot derive it
    (findings-06).
    """

    name: str
    properties: ParagraphStyle
    listed: bool
    _identifier: int | None = field(default=None, repr=False, compare=False)
    _overrideCount: int = field(default=0, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class ParagraphStyleApplied(Validated):
    """The named paragraph style a part follows, and the variation set on it alone.

    `variation` states only what overrides the named style, None where nothing
    does. `_identifier` is the named style's archive, which tells apart styles
    sharing a name.
    """

    name: str
    variation: ParagraphStyle | None = None
    _identifier: int | None = field(default=None, repr=False, compare=False)

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "name": buildKindRule("named style", str),
        "variation": buildKindRule("variation", ParagraphStyle),
    })


# The character fields that both character and paragraph styles hold.
characterFieldNames: frozenset[str] = frozenset(
    each.name for each in fields(TextStyleBase) if not each.name.startswith("_")
)


class ParagraphStyleProperty(StrEnum):
    """One property a paragraph style states, by the name its text form gives it."""

    FONT = "font"
    FONT_WEIGHT = "font-weight"
    FONT_SLANT = "font-slant"
    FONT_SIZE = "font-size"
    TEXT_COLOR = "text-color"
    TEXT_ALIGN = "text-align"
    LINE_HEIGHT = "line-height"
    INDENT_FIRST_LINE = "indent-first-line"
    INDENT_LEFT = "indent-left"
    INDENT_RIGHT = "indent-right"
    SPACE_BEFORE = "space-before"
    SPACE_AFTER = "space-after"
    TEXT_TRANSFORM = "text-transform"
    LETTER_SPACING = "letter-spacing"
    BASELINE_SHIFT = "baseline-shift"
    FONT_VARIANT = "font-variant"
    FONT_VARIANT_NUMERIC = "font-variant-numeric"
    FONT_VARIANT_CAPS = "font-variant-caps"
    FONT_VARIANT_POSITION = "font-variant-position"
    FONT_VARIANT_LIGATURES = "font-variant-ligatures"
    FONT_VARIANT_ALTERNATES = "font-variant-alternates"

    @property
    def isCharacterProperty(self) -> bool:
        """Report whether a character style holds this property; `font-size` is one."""
        return self.fieldName in characterFieldNames

    @property
    def fieldName(self) -> str:
        """Return the `ParagraphStyle` field holding this property, `fontSize`."""
        if self.value.startswith("font-variant"):
            return "fontVariant"
        return parseSettingName(self.value)


def removeTextStyleProperty[StyleT: (CharacterStyle, ParagraphStyle)](
    style: StyleT, styleProperty: ParagraphStyleProperty
) -> StyleT:
    """Return a copy of a style without one property, so the style beneath shows it.

    Removing a `font-variant-*` longhand, such as `font-variant-numeric`, removes only
    that longhand's features and keeps the rest. This is the one place a property is
    removed.
    """
    longhand = styleProperty.value
    if not longhand.startswith("font-variant-"):
        cleared: dict[str, Any] = {styleProperty.fieldName: None}
        return replace(style, **cleared)
    if not isinstance(style.fontVariant, tuple):
        # Features set to none or not stated hold no longhand's values to clear.
        return style
    kept = tuple(
        each for each in style.fontVariant
        if not isinstance(each, FontVariantValue) or each.longhand != longhand
    )
    return replace(style, fontVariant=kept or None)


@overload
def updateStyleApplied(
    applied: ParagraphStyleApplied, stated: ParagraphStyle
) -> ParagraphStyleApplied: ...
@overload
def updateStyleApplied(
    applied: CharacterStyleApplied, stated: CharacterStyle
) -> CharacterStyleApplied: ...
def updateStyleApplied(applied: Any, stated: Any) -> Any:
    """Return a part's style with each property `stated` sets changed in its variation.

    This is the one update of a variation, for a paragraph and for a span. Every
    other property is kept.
    """
    variation = applied.variation or type(stated)()
    return replace(applied, variation=updateTextStyle(variation, stated))


def removeStyleAppliedProperty[
    AppliedT: (ParagraphStyleApplied, CharacterStyleApplied)
](
    applied: AppliedT | None, styleProperty: ParagraphStyleProperty
) -> AppliedT | None:
    """Return a part's style with one property cleared from its variation.

    The part then shows its named style's value for that property.
    """
    if applied is None or applied.variation is None:
        return applied
    variation: Any = applied.variation
    return replace(applied, variation=removeTextStyleProperty(variation, styleProperty))


def updateFontVariant(
    base: tuple[FontVariantEntry, ...] | INITIAL | None,
    stated: tuple[FontVariantEntry, ...],
) -> tuple[FontVariantEntry, ...]:
    """Return `base` with each choice `stated` makes replaced, and the rest kept.

    A choice is a group of mutually exclusive features, so `lining-nums` replaces
    `oldstyle-nums` and keeps `proportional-nums`, as Numbers stores each choice
    apart. A pair stated as `aat(…)` replaces the pairs of its type.
    """
    groups = {each.group for each in stated if isinstance(each, FontVariantValue)}
    types = {each.featureType for each in stated if isinstance(each, FontVariantAat)}
    kept = tuple(
        each for each in (base if isinstance(base, tuple) else ())
        if (each.group not in groups if isinstance(each, FontVariantValue)
            else each.featureType not in types)
    )
    return (*kept, *stated)


@dataclass(frozen=True, slots=True)
class CharacterStyleNamed:
    """A named character style, and whether Numbers lists it in its style menu.

    `_identifier` and `_overrideCount` mean what they mean on `ParagraphStyleNamed`.
    """

    name: str
    properties: CharacterStyle
    listed: bool
    _identifier: int | None = field(default=None, repr=False, compare=False)
    _overrideCount: int = field(default=0, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class CharacterStyleApplied(Validated):
    """The named character style a span follows, and the variation applied to it alone.

    Formatting with no named style is stored as a variation of the style named
    `None`, as Numbers stores it. `_identifier` identifies the stored named style.
    """

    name: str
    variation: CharacterStyle | None = None
    _identifier: int | None = field(default=None, repr=False, compare=False)

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "name": buildKindRule("named style", str),
        "variation": buildKindRule("variation", CharacterStyle),
    })


def listPropertyNames(style: TextStyleBase) -> list[str]:
    """Return the fields of a style holding one modeled property each, `fontSize`.

    The one list every walk over a style's properties reads, so its archive fields
    and its private state are never mistaken for a property.
    """
    return [
        each.name for each in fields(style)
        if each.init and not each.name.startswith(("archive", "_"))
    ]


def updateTextStyle[StyleT: (CharacterStyle, ParagraphStyle)](
    base: StyleT, stated: StyleT, *, flagsInherited: bool = False
) -> StyleT:
    """Return `base` with each property `stated` sets replaced, and the rest kept.

    Archive fields merge the same way, field by field. A font `stated` names takes
    its own flags, unless `flagsInherited`, where it keeps those `base` states, as a
    variation's font does in Numbers (findings-04-text.md). Features merge choice by
    choice, except in a variation, whose stored list Numbers restates whole.
    """
    changes: dict[str, Any] = {
        name: getattr(stated, name) for name in listPropertyNames(stated)
        if getattr(stated, name) is not None
    }
    if isinstance(stated.fontVariant, tuple) and not flagsInherited:
        changes["fontVariant"] = updateFontVariant(base.fontVariant, stated.fontVariant)
    if isinstance(stated.font, str):
        changes["_fontGiven"] = stated._fontGiven
    if isinstance(stated.font, str) and not flagsInherited:
        # A new font's flags replace the old font's, which would contradict it.
        changes["fontWeight"] = stated.fontWeight
        changes["fontSlant"] = stated.fontSlant
    changes["archiveFields"] = base.archiveFields | stated.archiveFields
    if isinstance(base, ParagraphStyle) and isinstance(stated, ParagraphStyle):
        changes["archiveParagraphFields"] = (
            base.archiveParagraphFields | stated.archiveParagraphFields
        )
    return replace(base, **changes)


def resolveParagraphStyle[StyleT: (CharacterStyle, ParagraphStyle)](
    named: StyleT, variation: StyleT | None
) -> StyleT:
    """Return the style a part displays.

    Each property comes from its variation where that sets one, else from its style.
    """
    if variation is None:
        return named
    return updateTextStyle(named, variation, flagsInherited=True)


def readCharacterFields(style: TextStyleBase) -> dict[str, Any]:
    """Return a style's character fields by name, as either text style accepts them."""
    return {
        **{name: getattr(style, name) for name in characterFieldNames},
        "_fontGiven": style._fontGiven,
    }


def toCharacterStyle(style: TextStyleBase) -> CharacterStyle:
    """Return the character properties of a character or a paragraph style."""
    return CharacterStyle(**readCharacterFields(style))


def toParagraphStyle(style: CharacterStyle) -> ParagraphStyle:
    """Return a character style's properties as a paragraph style states them."""
    return ParagraphStyle(**readCharacterFields(style))


def resolveRunStyle(
    paragraph: ParagraphStyle, named: CharacterStyle | None,
    variation: CharacterStyle | None,
) -> CharacterStyle:
    """Return a span's displayed style, each property from the nearest layer setting it.

    The layers are its variation, its named style, then its paragraph. Numbers draws
    them in that order, as `117b` and `117c` measure (findings-04-text.md).
    """
    beneath = toCharacterStyle(paragraph)
    if named is not None:
        beneath = updateTextStyle(beneath, named)
    return resolveParagraphStyle(beneath, variation)


def findTextOverrides[StyleT: (CharacterStyle, ParagraphStyle)](
    variation: StyleT | None, named: StyleT
) -> StyleT | None:
    """Return the properties a variation sets that its named style does not already set.

    This is the one place an override matching the style beneath is dropped, so
    setting what a cell or a span already shows writes nothing. A font keeps its bold
    and italic flags beside it, since an inherited flag would overrule the font
    (findings-04-text.md). Return None when no override is left.
    """
    if variation is None:
        return None
    kept = {"fontWeight", "fontSlant"} if isinstance(variation.font, str) else set()
    changes: dict[str, Any] = {
        name: None for name in listPropertyNames(variation)
        if name not in kept and getattr(variation, name) == getattr(named, name)
    }
    changes["archiveFields"] = frozendict({
        name: text for name, text in variation.archiveFields.items()
        if named.archiveFields.get(name) != text
    })
    if isinstance(variation, ParagraphStyle) and isinstance(named, ParagraphStyle):
        changes["archiveParagraphFields"] = frozendict({
            name: text for name, text in variation.archiveParagraphFields.items()
            if named.archiveParagraphFields.get(name) != text
        })
    overrides = replace(variation, **changes)
    return None if overrides == type(variation)() else overrides


def countStatedProperties(style: TextStyleBase) -> int:
    """Return how many properties a style states, as `override_count` counts them.

    A field and its `_null` partner count as one property, as does a color stored in
    two fields (findings-06-styles.md).
    """
    named = sum(getattr(style, name) is not None for name in listPropertyNames(style))
    # Title Case writes two fields, and a ligature value Use Default beside its pairs,
    # and Numbers counts each field (113b, 112b).
    named += style.textTransform is TextTransform.TITLE_CASE
    # All Caps writes its capital forms, a feature list of its own (116b).
    named += (
        style.textTransform is TextTransform.UPPERCASE and style.fontVariant is None
    )
    named += isinstance(style.fontVariant, tuple) and any(
        isinstance(each, FontVariantValue)
        and each.group in ligaturesMenuGroups for each in style.fontVariant
    )
    archived = [*style.archiveFields, *getattr(style, "archiveParagraphFields", ())]
    return named + len({name.removesuffix("_null") for name in archived})


@dataclass(frozen=True, slots=True)
class ParagraphStyleChange:
    """A named paragraph style before and after a write, and each part skipped.

    `before` is None for a style the write created.
    """

    before: ParagraphStyleNamed | None
    after: ParagraphStyleNamed
    skipped: tuple[PartSkip, ...] = ()

    @property
    def changed(self) -> bool:
        """Report whether its name or any property differs."""
        return self.before != self.after


@dataclass(frozen=True, slots=True)
class CharacterStyleChange:
    """A named character style before and after a write, and each part skipped.

    `before` is None for a style the write created.
    """

    before: CharacterStyleNamed | None
    after: CharacterStyleNamed
    skipped: tuple[PartSkip, ...] = ()

    @property
    def changed(self) -> bool:
        """Report whether its name or any property differs."""
        return self.before != self.after


@dataclass(frozen=True, slots=True)
class DocumentStyles:
    """A document's named paragraph and character styles, each in stylesheet order."""

    paragraphStyles: tuple[ParagraphStyleNamed, ...] = ()
    characterStyles: tuple[CharacterStyleNamed, ...] = ()


def isFollowingNamedStyle(
    applied: ParagraphStyleApplied | CharacterStyleApplied,
    named: ParagraphStyleNamed | CharacterStyleNamed,
) -> bool:
    """Report whether a part's paragraph or character style follows a named style.

    Only a style of the same kind can. Where both carry the identifier a save stored,
    the identifiers decide, since a rename changes only the name. A style no save has
    written yet is matched by name.
    """
    if isinstance(applied, ParagraphStyleApplied) is not isinstance(
        named, ParagraphStyleNamed
    ):
        return False
    if applied._identifier is not None and named._identifier is not None:
        return applied._identifier == named._identifier
    return applied.name == named.name


def findStyleNamed[NamedT: (ParagraphStyleNamed, CharacterStyleNamed)](
    held: Sequence[NamedT], name: str, kind: str
) -> tuple[int, NamedT]:
    """Return a named style and its position in `held`, rejecting a name none has.

    A name several styles carry is rejected too, since Numbers' themes hold six
    unlisted `Table Title 1` styles and a name cannot say which (findings-06).
    """
    found = [
        (position, each) for position, each in enumerate(held) if each.name == name
    ]
    if len(found) > 1:
        raise WriteError(composeRejection(
            f"The name {name!r}",
            f"is shared by {len(found)} {kind} styles",
            "Rename them in Numbers so each name is unique",
            nothingWritten,
        ))
    if found:
        return found[0]
    raise composeChoiceRejection(
        WriteError, name, f"a named {kind} style", list(dict.fromkeys(
            each.name for each in held
        )), nothingWritten, inDocument=True,
    )


def findAppliedNamed(
    styles: DocumentStyles, applied: ParagraphStyleApplied
) -> ParagraphStyleNamed:
    """Return the named style a part's paragraph style follows, rejecting none held.

    Its archive decides where known, as `isFollowingNamedStyle` says, else its name.
    """
    held = styles.paragraphStyles
    found = [each for each in held if isFollowingNamedStyle(applied, each)]
    if len(found) == 1:
        return found[0]
    return findStyleNamed(held, applied.name, "paragraph")[1]


__all__ = [
    "INITIAL", "CharacterStyle", "CharacterStyleApplied", "CharacterStyleChange",
    "CharacterStyleNamed", "noStyleName",
    "DocumentStyles", "FontVariantAat", "FontVariantEntry", "FontVariantPair",
    "FontVariantValue", "fontVariantPairs",
    "ParagraphStyle", "ParagraphStyleApplied", "ParagraphStyleChange",
    "ParagraphStyleNamed", "ParagraphStyleProperty", "TextAlign", "TextLineHeight",
    "TextLineHeightMode", "TextStyleBase", "TextTransform", "TextStyleError",
    "TypefaceWeight",
    "boldWeight", "isFollowingNamedStyle", "validateFontVariant",
    "findFontVariantConflict", "validateNumeralsDrawn", "numeralTags",
    "FontVariantIncluded", "findStyleFont", "fontVariantOffValues",
    "resolveFeaturesIncluded",
    "countStatedProperties",
    "findAppliedNamed", "findStyleNamed", "findFontFlags",
    "findTextOverrides", "removeTextStyleProperty", "updateFontVariant",
    "removeStyleAppliedProperty", "resolveParagraphStyle", "resolveRunStyle",
    "toCharacterStyle", "toParagraphStyle",
    "updateStyleApplied", "updateTextStyle",
]
