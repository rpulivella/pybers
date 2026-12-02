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

from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pybers.color.colors import Color
from pybers.errors import PybersError, composeRefusal
from pybers.typeface.fonts import TypefaceFont, TypefaceSlant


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


# Bold where macOS's verdict is unrecorded: right for 637 of 663 static catalog fonts.
boldWeight: int = 600

type TextStyleFont = str | TypefaceFont

# The `*_null` fields marking a typed property explicitly none, kept by archive name.
characterNullFields: frozendict[str, tuple[str, ...]] = frozendict({
    "font": ("font_name_null",), "textColor": ("font_color_null", "tsd_fill_null"),
})
paragraphNullFields: frozendict[str, tuple[str, ...]] = frozendict({
    "lineHeight": ("line_spacing_null",),
})


def dropStatedNullFields(
    archived: frozendict[str, str], stated: dict[str, object],
    nullFields: frozendict[str, tuple[str, ...]],
) -> frozendict[str, str]:
    """Return archive fields without the explicit none of each property stated.

    A value and its `*_null` field contradict each other (findings-04-text.md), so a
    stated value replaces an inherited or carried explicit none.
    """
    dropped = {
        name for named, names in nullFields.items()
        if stated[named] is not None for name in names
    }
    return frozendict({
        name: text for name, text in archived.items() if name not in dropped
    })


class TextStyleError(PybersError, ValueError):
    """A style's text or properties state something its kind of style cannot."""


def findFontFlags(
    font: TextStyleFont | None, fontWeight: TypefaceWeight | None,
    fontSlant: TypefaceSlant | None,
) -> tuple[str | None, TypefaceWeight | None, TypefaceSlant | None]:
    """Return a font's PostScript name and both flags, each the font's own trait.

    A flag a run inherits overrules the font a style names, so both are stated, false
    included, and a flag contradicting the font is refused (findings-04-text.md). A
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
            raise TextStyleError(composeRefusal(
                f"The {name} {stated}", f"contradicts the font {font.postScriptName}, "
                f"whose own {name} is {trait}, so Numbers would draw another font",
                "Choose the font with that trait, or omit the flag",
            ))
    return font.postScriptName, weight, slant


@dataclass(frozen=True, slots=True, init=False)
class TextStyleBase:
    """The character properties paragraph and character styles share.

    `font` holds a PostScript name, given directly or as a `TypefaceFont`.
    `archiveFields` holds every other stored field, by its archive field name.
    `_boldGuessed` is true where `fontWeight` came from the font's weight, since
    macOS's verdict on it is unrecorded, so a document's own evidence may replace it.
    """

    font: str | None = None
    fontWeight: TypefaceWeight | None = None
    fontSlant: TypefaceSlant | None = None
    fontSize: Decimal | None = None
    textColor: Color | None = None
    archiveFields: frozendict[str, str] = field(default_factory=frozendict)
    _boldGuessed: bool = field(default=False, init=False, repr=False, compare=False)

    def _characterAssign(
        self, font: TextStyleFont | None, fontWeight: TypefaceWeight | None,
        fontSlant: TypefaceSlant | None, fontSize: Decimal | int | None,
        textColor: Color | None, archiveFields: frozendict[str, str],
    ) -> None:
        """Set the character properties, holding a font by name and an int as Decimal.
        """
        name, weight, slant = findFontFlags(font, fontWeight, fontSlant)
        archiveFields = dropStatedNullFields(
            archiveFields, {"font": name, "textColor": textColor}, characterNullFields
        )
        if isinstance(fontSize, int) and not isinstance(fontSize, bool):
            fontSize = Decimal(fontSize)
        guessed = isinstance(font, TypefaceFont) and font.bold is None and (
            fontWeight is None
        )
        for each, value in (
            ("font", name), ("fontWeight", weight), ("fontSlant", slant),
            ("fontSize", fontSize), ("textColor", textColor),
            ("archiveFields", archiveFields), ("_boldGuessed", guessed),
        ):
            object.__setattr__(self, each, value)


@dataclass(frozen=True, slots=True, init=False)
class CharacterStyle(TextStyleBase):
    """The properties a character style states for a run of text, never inherited ones.
    """

    def __init__(
        self, *, font: TextStyleFont | None = None,
        fontWeight: TypefaceWeight | None = None,
        fontSlant: TypefaceSlant | None = None,
        fontSize: Decimal | int | None = None, textColor: Color | None = None,
        archiveFields: frozendict[str, str] = frozendict(),
    ) -> None:
        """Set a run's character properties; None leaves a property unstated."""
        self._characterAssign(
            font, fontWeight, fontSlant, fontSize, textColor, archiveFields
        )


@dataclass(frozen=True, slots=True, init=False)
class ParagraphStyle(TextStyleBase):
    """The paragraph and character properties a paragraph style states.

    `archiveParagraphFields` holds the stored paragraph fields pybers does not
    model.
    """

    textAlign: TextAlign | None = None
    lineHeight: TextLineHeight | None = None
    indentFirstLine: Decimal | None = None
    indentLeft: Decimal | None = None
    indentRight: Decimal | None = None
    archiveParagraphFields: frozendict[str, str] = field(default_factory=frozendict)

    def __init__(
        self, *, font: TextStyleFont | None = None,
        fontWeight: TypefaceWeight | None = None,
        fontSlant: TypefaceSlant | None = None,
        fontSize: Decimal | int | None = None, textColor: Color | None = None,
        archiveFields: frozendict[str, str] = frozendict(),
        textAlign: TextAlign | None = None,
        lineHeight: TextLineHeight | None = None,
        indentFirstLine: Decimal | int | None = None,
        indentLeft: Decimal | int | None = None,
        indentRight: Decimal | int | None = None,
        archiveParagraphFields: frozendict[str, str] = frozendict(),
    ) -> None:
        """Set a paragraph's properties; None leaves a property unstated."""
        self._characterAssign(
            font, fontWeight, fontSlant, fontSize, textColor, archiveFields
        )
        object.__setattr__(self, "textAlign", textAlign)
        object.__setattr__(self, "lineHeight", lineHeight)
        for each, length in (
            ("indentFirstLine", indentFirstLine), ("indentLeft", indentLeft),
            ("indentRight", indentRight),
        ):
            if isinstance(length, int) and not isinstance(length, bool):
                length = Decimal(length)
            object.__setattr__(self, each, length)
        object.__setattr__(self, "archiveParagraphFields", dropStatedNullFields(
            archiveParagraphFields, {"lineHeight": lineHeight}, paragraphNullFields
        ))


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
class ParagraphStyleApplied:
    """The named paragraph style a part follows, and the variation set on it alone.

    `variation` states only what overrides the named style, None where nothing
    does. `_identifier` is the named style's archive, which tells apart styles
    sharing a name.
    """

    name: str
    variation: ParagraphStyle | None = None
    _identifier: int | None = field(default=None, repr=False, compare=False)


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

    @property
    def fieldName(self) -> str:
        """Return the `ParagraphStyle` field holding this property, `fontSize`."""
        head, *rest = self.value.split("-")
        return head + "".join(each.title() for each in rest)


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


def updateTextStyle[StyleT: (CharacterStyle, ParagraphStyle)](
    base: StyleT, stated: StyleT
) -> StyleT:
    """Return `base` with each property `stated` sets replaced, and the rest kept.

    Archive fields merge the same way, field by field.
    """
    changes = {
        each.name: getattr(stated, each.name) for each in fields(stated)
        if getattr(stated, each.name) is not None
        and not each.name.startswith("archive") and each.init
    }
    if stated.font is not None:
        # A new font's flags replace the old font's, which would contradict it.
        changes["fontWeight"] = stated.fontWeight
        changes["fontSlant"] = stated.fontSlant
    changes["archiveFields"] = base.archiveFields | stated.archiveFields
    if isinstance(base, ParagraphStyle) and isinstance(stated, ParagraphStyle):
        changes["archiveParagraphFields"] = (
            base.archiveParagraphFields | stated.archiveParagraphFields
        )
    return replace(base, **changes)


def resolveParagraphStyle(
    named: ParagraphStyle, variation: ParagraphStyle | None
) -> ParagraphStyle:
    """Return what a paragraph shows: each property its variation states, else named.

    Unlike an update, a font the variation states keeps the flags it inherits, since
    an inherited flag overrules the font in Numbers too (findings-04-text.md).
    """
    if variation is None:
        return named
    changes: dict[str, Any] = {
        each.name: getattr(variation, each.name) for each in fields(variation)
        if each.init and not each.name.startswith("archive")
        and getattr(variation, each.name) is not None
    }
    changes["archiveFields"] = named.archiveFields | variation.archiveFields
    changes["archiveParagraphFields"] = (
        named.archiveParagraphFields | variation.archiveParagraphFields
    )
    return replace(named, **changes)


def findTextOverrides(
    variation: ParagraphStyle | None, named: ParagraphStyle
) -> ParagraphStyle | None:
    """Return what a variation states beyond its named style, None when nothing.

    The one place a property equal to the named style's is dropped, so setting what
    a cell already shows writes nothing.
    """
    if variation is None:
        return None
    changes: dict[str, Any] = {
        each.name: None for each in fields(variation)
        if each.init and not each.name.startswith("archive")
        and getattr(variation, each.name) == getattr(named, each.name)
    }
    changes["archiveFields"] = frozendict({
        name: text for name, text in variation.archiveFields.items()
        if named.archiveFields.get(name) != text
    })
    changes["archiveParagraphFields"] = frozendict({
        name: text for name, text in variation.archiveParagraphFields.items()
        if named.archiveParagraphFields.get(name) != text
    })
    overrides = replace(variation, **changes)
    return None if overrides == ParagraphStyle() else overrides


def countStatedProperties(style: TextStyleBase) -> int:
    """Return how many properties a style states, as `override_count` counts them.

    A field and its `_null` partner count as one property, as does a color stored in
    two fields (findings-06-styles.md).
    """
    named = sum(
        getattr(style, each.name) is not None for each in fields(style)
        if not each.name.startswith("archive") and each.init
    )
    archived = [*style.archiveFields, *getattr(style, "archiveParagraphFields", ())]
    return named + len({name.removesuffix("_null") for name in archived})


@dataclass(frozen=True, slots=True)
class ParagraphStyleChange:
    """A named paragraph style before and after an update or a rename."""

    before: ParagraphStyleNamed
    after: ParagraphStyleNamed

    @property
    def changed(self) -> bool:
        """Report whether its name or any property differs."""
        return self.before != self.after


@dataclass(frozen=True, slots=True)
class CharacterStyleChange:
    """A named character style before and after an update or a rename."""

    before: CharacterStyleNamed
    after: CharacterStyleNamed

    @property
    def changed(self) -> bool:
        """Report whether its name or any property differs."""
        return self.before != self.after


@dataclass(frozen=True, slots=True)
class DocumentStyles:
    """A document's named paragraph and character styles, each in stylesheet order."""

    paragraphStyles: tuple[ParagraphStyleNamed, ...] = ()
    characterStyles: tuple[CharacterStyleNamed, ...] = ()


def findAppliedNamed(
    styles: DocumentStyles, applied: ParagraphStyleApplied
) -> ParagraphStyleNamed:
    """Return the named style an applied paragraph style follows, refusing none held.

    Its archive decides where one is known, since two styles may share a name.
    """
    held = styles.paragraphStyles
    found = [each for each in held if each._identifier == applied._identifier] if (
        applied._identifier is not None
    ) else []
    found = found or [each for each in held if each.name == applied.name]
    if len(found) == 1:
        return found[0]
    raise TextStyleError(composeRefusal(
        f"The paragraph style {applied.name!r}",
        "is not a named style this document holds" if not found
        else f"is carried by {len(found)} named styles, so it specifies none of them",
    ))


__all__ = [
    "CharacterStyle", "CharacterStyleChange", "CharacterStyleNamed", "DocumentStyles",
    "ParagraphStyle", "ParagraphStyleApplied", "ParagraphStyleChange",
    "ParagraphStyleNamed", "ParagraphStyleProperty", "TextAlign", "TextLineHeight",
    "TextLineHeightMode", "TextStyleBase", "TextStyleError", "TypefaceWeight",
    "boldWeight", "countStatedProperties", "findAppliedNamed", "findFontFlags",
    "findTextOverrides",
    "resolveParagraphStyle", "updateTextStyle",
]
