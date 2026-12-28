# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The drawable model: a table, or a frozen value of each other type a sheet places.

A drawable's frame is its frame before rotation, rotated about its center, as CSS states
a box before its `rotate` and as Numbers stores it. Its `zIndex` counts the sheet's or
the group's whole order from one at the back, tables included
(findings-07-drawables.md).
"""

from abc import ABC
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, cast, final, override

from pybers._family import FamilyMember, validateFamily
from pybers.absence import UNDETERMINED
from pybers.addressing.reference import DrawableReference, SheetReference
from pybers.addressing.text import atMarker, formatReferenceText
from pybers.errors import Message, composeRejection
from pybers.interchange._tree import jsonFormReadOnly
from pybers.richtext.tree import RichText
from pybers.style.cells import (
    CellStyle,
    CellStylePaddingSides,
    CellStyleTextWrap,
    CellStyleVerticalAlign,
)
from pybers.style.fills import Fill
from pybers.style.strokes import Stroke
from pybers.style.typography import INITIAL
from pybers.validation import (
    Validated,
    ValueRule,
    buildKindRule,
    buildNumberRule,
    findNumberRejection,
    isWholeNumber,
)

if TYPE_CHECKING:
    from pybers.table.cells import Table

# Unannotated, because mypy accepts a sentinel as a type only in this exact form.
# A width or height a text box takes from its text, as CSS `auto` sizes a box.
AUTO = sentinel("AUTO")


class DrawableType(StrEnum):
    """The type of a drawable, as Numbers' Insert menu names it."""

    TABLE = "table"
    TEXT_BOX = "text-box"
    SHAPE = "shape"
    IMAGE = "image"
    LINE = "line"
    GROUP = "group"
    CHART = "chart"
    UNKNOWN = "unknown"

    @property
    def noun(self) -> str:
        """Return the type as a reader says it, `text box`."""
        return self.value.replace("-", " ")


class DrawableShapeType(StrEnum):
    """The item of Numbers' shape library a shape is, or `custom` for a path edited.

    A square is a rectangle and a circle an oval, since no special case has a type of
    its own (findings-07-drawables.md).
    """

    RECTANGLE = "rectangle"
    ROUNDED_RECTANGLE = "rounded-rectangle"
    OVAL = "oval"
    TRIANGLE = "triangle"
    RIGHT_TRIANGLE = "right-triangle"
    ARROW = "arrow"
    DOUBLE_ARROW = "double-arrow"
    DIAMOND = "diamond"
    QUOTE_BUBBLE = "quote-bubble"
    CALLOUT = "callout"
    POLYGON = "polygon"
    STAR = "star"
    PARALLELOGRAM = "parallelogram"
    CAPSULE = "capsule"
    CUSTOM = "custom"


# The two scales Numbers stores, unflipped and flipped horizontally.
# A line's markers are its ends as SVG names them, `simple-arrow`, and a vertical flip
# reads as a horizontal one rotated 180 degrees further.
noFlip: tuple[Decimal, Decimal] = (Decimal(1), Decimal(1))
horizontalFlip: tuple[Decimal, Decimal] = (Decimal(-1), Decimal(1))
flipScales: frozenset[Decimal] = frozenset({Decimal(1), Decimal(-1)})


# Where a drawable shows on its sheet, taken by an update and reported when computed.
positionFields: tuple[str, ...] = (
    "leftEdge", "topEdge", "rightEdge", "bottomEdge", "centerX", "centerY",
)
numberFields: frozenset[str] = frozenset({
    "left", "top", "width", "height", "rotate", "opacity", *positionFields,
    "naturalWidth", "naturalHeight",
})


def buildSizeRule(name: str) -> ValueRule:
    """Return the rule of a width or a height, which a text box may leave automatic."""
    rule = buildNumberRule(
        f"drawable's {name}", Decimal(0), fix="Give a length greater than 0pt"
    )
    return lambda value: None if value is AUTO else rule(value)


def findViewBoxRejection(viewBox: object) -> Message | None:
    """Return why a value is not an image's view box or `INITIAL`, or None."""
    return None if viewBox is INITIAL else buildKindRule("view box", DrawableViewBox)(
        viewBox
    )


def findScaleRejection(scale: object) -> Message | None:
    """Return why a scale is not a flip, the only one Numbers offers, or None."""
    if isinstance(scale, tuple) and len(scale) == 2 and set(scale) <= flipScales:
        return None
    shown = " ".join(map(str, scale)) if isinstance(scale, tuple) else repr(scale)
    return composeRejection(
        f"A scale of {shown}", "is not a flip", "Provide `-1 1` to flip horizontally, "
        "`1 -1` to flip vertically, or `1` for neither",
    )


def findZIndexRejection(zIndex: object) -> Message | None:
    """Return why a z-index is not a place in any order, or None."""
    if isWholeNumber(zIndex, 1):
        return None
    return composeRejection(
        f"A z-index of {zIndex}", "is not a valid index", "Z-index 1 is the back limit",
    )


def findOpacityRejection(opacity: object) -> Message | None:
    """Return why an opacity is not a whole percent, or None."""
    rejection = findNumberRejection("opacity", opacity)
    if rejection is not None:
        return rejection
    percent = cast(Decimal, opacity) * 100
    if 0 <= percent <= 100 and percent % 1 == 0:
        return None
    return composeRejection(
        f"An opacity of {percent.normalize():f}%",
        "is not a whole percent between 0-100%",
        f"Provide {min(max(round(percent), 0), 100)}%, the nearest valid value",
    )


@dataclass(frozen=True, slots=True)
class DrawableViewBox(Validated):
    """The part of an image its crop shows, in the image's own points, as `xywh()`."""

    x: Decimal
    y: Decimal
    width: Decimal
    height: Decimal

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "x": buildNumberRule("view box's x"), "y": buildNumberRule("view box's y"),
        "width": buildNumberRule(
            "view box's width", Decimal(0), exclusive=True,
            fix="Provide a width greater than 0pt",
        ),
        "height": buildNumberRule(
            "view box's height", Decimal(0), exclusive=True,
            fix="Provide a height greater than 0pt",
        ),
    })


@dataclass(frozen=True, slots=True, init=False)
class DrawableStyle(Validated):
    """A drawable's place, size and look, None for each property not stated.

    `left` and `top` place its frame before its rotation, in points. The edges and
    center are where its sheet shows it: an update takes them, and a computed style
    reports them. A rotation is in degrees, counterclockwise as in Numbers, unlike CSS.
    An image's `objectViewBox` is the part its crop shows, `INITIAL` when uncropped.
    """

    left: Decimal | None = None
    top: Decimal | None = None
    width: Decimal | AUTO | None = None
    height: Decimal | AUTO | None = None
    leftEdge: Decimal | UNDETERMINED | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    rightEdge: Decimal | UNDETERMINED | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    topEdge: Decimal | UNDETERMINED | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    bottomEdge: Decimal | UNDETERMINED | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    centerX: Decimal | UNDETERMINED | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    centerY: Decimal | UNDETERMINED | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    rotate: Decimal | None = None
    scale: tuple[Decimal, Decimal] | None = None
    zIndex: int | None = None
    lock: bool | None = None
    aspectRatioLock: bool | None = None
    opacity: Decimal | None = None
    background: Fill | None = None
    padding: Decimal | CellStylePaddingSides | None = None
    verticalAlign: CellStyleVerticalAlign | None = None
    textWrap: CellStyleTextWrap | None = None
    border: Stroke | None = None
    markerStart: str | None = None
    markerEnd: str | None = None
    objectViewBox: DrawableViewBox | INITIAL | None = None
    naturalWidth: Decimal | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    naturalHeight: Decimal | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        **CellStyle.rules,
        "left": buildNumberRule("left"), "top": buildNumberRule("top"),
        "width": buildSizeRule("width"), "height": buildSizeRule("height"),
        "leftEdge": buildNumberRule("left edge"),
        "rightEdge": buildNumberRule("right edge"),
        "topEdge": buildNumberRule("top edge"),
        "bottomEdge": buildNumberRule("bottom edge"),
        "centerX": buildNumberRule("center x"), "centerY": buildNumberRule("center y"),
        "rotate": buildNumberRule("rotation"),
        "scale": findScaleRejection, "zIndex": findZIndexRejection,
        "lock": buildKindRule("lock", bool),
        "aspectRatioLock": buildKindRule("aspect ratio lock", bool),
        "opacity": findOpacityRejection, "border": buildKindRule("border", Stroke),
        "markerStart": buildKindRule("start marker", str),
        "markerEnd": buildKindRule("end marker", str),
        "objectViewBox": findViewBoxRejection,
        "naturalWidth": buildNumberRule("natural width"),
        "naturalHeight": buildNumberRule("natural height"),
    })

    def __init__(
        self, left: Decimal | int | None = None, top: Decimal | int | None = None,
        width: Decimal | int | AUTO | None = None,
        height: Decimal | int | AUTO | None = None,
        rotate: Decimal | int | None = None,
        scale: tuple[Decimal | int, Decimal | int] | None = None,
        zIndex: int | None = None, lock: bool | None = None,
        aspectRatioLock: bool | None = None, opacity: Decimal | int | None = None,
        background: Fill | None = None,
        padding: Decimal | CellStylePaddingSides | None = None,
        verticalAlign: CellStyleVerticalAlign | None = None,
        textWrap: CellStyleTextWrap | None = None, border: Stroke | None = None,
        markerStart: str | None = None, markerEnd: str | None = None,
        leftEdge: Decimal | int | UNDETERMINED | None = None,
        rightEdge: Decimal | int | UNDETERMINED | None = None,
        topEdge: Decimal | int | UNDETERMINED | None = None,
        bottomEdge: Decimal | int | UNDETERMINED | None = None,
        centerX: Decimal | int | UNDETERMINED | None = None,
        centerY: Decimal | int | UNDETERMINED | None = None,
        objectViewBox: DrawableViewBox | INITIAL | None = None,
        naturalWidth: Decimal | int | None = None,
        naturalHeight: Decimal | int | None = None,
    ) -> None:
        """Hold each property given, a whole number as a `Decimal`."""
        for name, value in (
            ("left", left), ("top", top), ("width", width), ("height", height),
            ("rotate", rotate), ("opacity", opacity), ("scale", scale),
            ("zIndex", zIndex), ("lock", lock), ("aspectRatioLock", aspectRatioLock),
            ("background", background), ("padding", padding),
            ("verticalAlign", verticalAlign), ("textWrap", textWrap),
            ("border", border), ("markerStart", markerStart), ("markerEnd", markerEnd),
            ("leftEdge", leftEdge), ("rightEdge", rightEdge), ("topEdge", topEdge),
            ("bottomEdge", bottomEdge), ("centerX", centerX), ("centerY", centerY),
            ("objectViewBox", objectViewBox), ("naturalWidth", naturalWidth),
            ("naturalHeight", naturalHeight),
        ):
            if name in numberFields and (
                isinstance(value, int) and not isinstance(value, bool)
            ):
                value = Decimal(value)
            object.__setattr__(self, name, value)

    @property
    def box(self) -> CellStyle:
        """Return the properties a cell's box has too, as the style a cell takes."""
        return CellStyle(
            self.background, self.padding, self.verticalAlign, self.textWrap
        )


@dataclass(frozen=True, slots=True)
class DrawableTypeReference:
    """The drawables of one type on a sheet, `Budget::@text-box`."""

    sheet: SheetReference
    drawableType: DrawableType

    @override
    def __str__(self) -> str:
        return formatReferenceText(str(self.sheet), f"{atMarker}{self.drawableType}")


@dataclass(frozen=True, slots=True)
class DrawableBase(FamilyMember, ABC):
    """A drawable other than a table, its type stated by `drawableType`.

    `identifier` is its archive's, which selects it as `#907404` and survives a save,
    and None until it has an archive.
    """

    drawableType: ClassVar[DrawableType]
    drawableStyle: DrawableStyle
    identifier: int | None = field(default=None, kw_only=True)


@final
@dataclass(frozen=True, slots=True)
class DrawableTextBox(DrawableBase):
    """A shape holding only text, auto-sized unless given a width."""

    drawableType: ClassVar[DrawableType] = DrawableType.TEXT_BOX
    richText: RichText

    @property
    def text(self) -> str:
        """Return the text the box holds, its paragraphs joined."""
        return self.richText.text


@final
@dataclass(frozen=True, slots=True)
class DrawableShape(DrawableBase):
    """A shape with an outline, which may hold text, `shape` its library item."""

    drawableType: ClassVar[DrawableType] = DrawableType.SHAPE
    richText: RichText
    shape: DrawableShapeType = DrawableShapeType.CUSTOM

    @property
    def text(self) -> str:
        """Return the text the shape holds, its paragraphs joined."""
        return self.richText.text


@final
@dataclass(frozen=True, slots=True)
class DrawableImage(DrawableBase):
    """An image, its data and thumbnail kept in the package as Numbers stored them.

    `file` is the image's original file name, and `description` the text VoiceOver
    reads aloud.
    """

    drawableType: ClassVar[DrawableType] = DrawableType.IMAGE
    file: str | None = None
    description: str | None = None


@final
@dataclass(frozen=True, slots=True)
class DrawableLine(DrawableBase):
    """A line on a sheet, a connection line included."""

    drawableType: ClassVar[DrawableType] = DrawableType.LINE


@final
@dataclass(frozen=True, slots=True)
class DrawableGroup(DrawableBase):
    """Drawables joined to move, rotate and lock as one, its members in their own order.

    Its frame is the box around its members, and each member's is relative to it.
    """

    drawableType: ClassVar[DrawableType] = DrawableType.GROUP
    drawables: tuple[DrawableOther, ...] = ()

    def drawablesIterate(self) -> Iterator[DrawableOther]:
        """Yield each member at any depth, a group within it before its own members."""
        for member, _ in iterateDrawables(self.drawables):
            yield member


@final
@dataclass(frozen=True, slots=True)
class DrawableChart(DrawableBase):
    """A chart, read for its frame and its place in the order."""

    drawableType: ClassVar[DrawableType] = DrawableType.CHART


@final
@dataclass(frozen=True, slots=True)
class DrawableUnknown(DrawableBase):
    """A drawable of an archive type pybers does not interpret, kept in its place."""

    drawableType: ClassVar[DrawableType] = DrawableType.UNKNOWN
    archiveType: int = 0


type DrawableOther = (
    DrawableTextBox | DrawableShape | DrawableImage | DrawableLine | DrawableGroup
    | DrawableChart | DrawableUnknown
)
type Drawable = Table | DrawableOther

validateFamily(DrawableBase, DrawableOther, "drawableType")


def applyBox(style: DrawableStyle, box: CellStyle) -> DrawableStyle:
    """Return a drawable style stating a cell style's box."""
    return replace(
        style, background=box.background, padding=box.padding,
        verticalAlign=box.verticalAlign, textWrap=box.textWrap,
    )


def iterateDrawables(
    drawables: Sequence[DrawableOther], groups: tuple[DrawableGroup, ...] = ()
) -> Iterator[tuple[DrawableOther, tuple[DrawableGroup, ...]]]:
    """Yield each drawable at any depth and the groups holding it, outermost first."""
    for drawable in drawables:
        yield drawable, groups
        if isinstance(drawable, DrawableGroup):
            yield from iterateDrawables(drawable.drawables, (*groups, drawable))


def listDrawableReferences(
    sheetName: str, drawables: Sequence[DrawableOther]
) -> list[tuple[DrawableReference, DrawableOther]]:
    """Return each drawable with its reference, back to front, groups before members.

    A drawable with no archive yet has no identifier, so no reference reaches it.
    """
    return [
        (DrawableReference(sheetName, drawable.identifier), drawable)
        for drawable, _ in iterateDrawables(drawables)
        if drawable.identifier is not None
    ]


def listDrawableTexts(
    sheetName: str, drawables: Sequence[DrawableOther]
) -> list[tuple[DrawableReference, RichText]]:
    """Return the text each text box and shape holds, with its reference."""
    return [
        (reference, drawable.richText)
        for reference, drawable in listDrawableReferences(sheetName, drawables)
        if isinstance(drawable, DrawableTextBox | DrawableShape)
    ]


__all__ = [
    "applyBox", "horizontalFlip", "iterateDrawables", "noFlip", "positionFields",
    "AUTO", "Drawable", "DrawableBase", "DrawableChart",
    "DrawableGroup", "DrawableImage", "DrawableLine", "DrawableOther",
    "DrawableShape", "DrawableShapeType", "DrawableStyle", "DrawableTextBox",
    "DrawableType", "DrawableTypeReference",
    "DrawableUnknown", "DrawableViewBox", "listDrawableReferences", "listDrawableTexts",
]
