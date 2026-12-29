# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The drawable model: a table, or a frozen value of each other type a sheet places.

A drawable's frame is its frame before rotation, rotated about its center, as CSS states
a box before its `rotate` and as Numbers stores it. Its `zIndex` counts the sheet's or
the group's whole order from one at the back, tables included
(findings-07-drawables.md).
"""

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, cast, final, override

from pybers._family import FamilyMember, validateFamily
from pybers.absence import UNDETERMINED
from pybers.addressing.reference import DrawableReference, SheetReference
from pybers.addressing.text import atMarker, formatReferenceText
from pybers.dimensions import Dimensions, DimensionsContext
from pybers.errors import Message, composeRejection
from pybers.interchange._tree import jsonFormReadOnly
from pybers.richtext.tree import RichText
from pybers.style.cells import (
    CellStyle,
    CellStylePaddingSides,
    CellStyleTextWrap,
    CellStyleVerticalAlign,
    findInsets,
)
from pybers.style.fills import Fill
from pybers.style.strokes import Stroke
from pybers.style.typography import INITIAL
from pybers.validation import (
    Validated,
    ValueRule,
    buildKindRule,
    buildNumberRule,
    findNoRejection,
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


class DrawablePropertyStorage(StrEnum):
    """Where a document keeps a drawable's property, which decides what writes it."""

    DRAWABLE = "drawable"
    STYLE = "style"
    ORDER = "order"
    MASK = "mask"
    LINE_END = "line-end"
    # A text box wraps its text unless its width is automatic, which alone is stored.
    WIDTH = "width"
    # Computed from the frame: an update takes one, and only a computed style states it.
    COMPUTED = "computed"
    # A fact of what the drawable holds, which no caller changes.
    CONTENT = "content"


@dataclass(frozen=True, slots=True)
class DrawableProperty:
    """One property of a `DrawableStyle`: its rule, who offers it and who keeps it.

    `offered` is each type whose inspector in Numbers has it (findings-07-drawables.md),
    and `unwritten` each of those pybers reads and cannot change yet.
    """

    rule: ValueRule
    storage: DrawablePropertyStorage
    offered: frozenset[DrawableType]
    unwritten: frozenset[DrawableType] = frozenset()
    # Whether a whole number given for it is held as a `Decimal`.
    isDecimal: bool = False


textTypes: frozenset[DrawableType] = frozenset({
    DrawableType.SHAPE, DrawableType.TEXT_BOX,
})
imageTypes: frozenset[DrawableType] = frozenset({DrawableType.IMAGE})
lineTypes: frozenset[DrawableType] = frozenset({DrawableType.LINE})
lookTypes: frozenset[DrawableType] = textTypes | imageTypes | lineTypes
turnedTypes: frozenset[DrawableType] = lookTypes | {DrawableType.GROUP}
orderedTypes: frozenset[DrawableType] = turnedTypes | {DrawableType.TABLE}
sizedTypes: frozenset[DrawableType] = orderedTypes - lineTypes
placedTypes: frozenset[DrawableType] = orderedTypes | {DrawableType.CHART}


def buildComputedPlace(name: str) -> DrawableProperty:
    """Return the property of an edge or a center, where a sheet shows a drawable."""
    return DrawableProperty(
        buildNumberRule(name), DrawablePropertyStorage.COMPUTED, placedTypes,
        isDecimal=True,
    )


# Every property, declared here alone and in the order its text form prints.
drawableStyleProperties: frozendict[str, DrawableProperty] = frozendict({
    "left": DrawableProperty(
        buildNumberRule("left"), DrawablePropertyStorage.DRAWABLE, placedTypes,
        isDecimal=True,
    ),
    "top": DrawableProperty(
        buildNumberRule("top"), DrawablePropertyStorage.DRAWABLE, placedTypes,
        isDecimal=True,
    ),
    "width": DrawableProperty(
        buildSizeRule("width"), DrawablePropertyStorage.DRAWABLE, sizedTypes,
        isDecimal=True,
    ),
    "height": DrawableProperty(
        buildSizeRule("height"), DrawablePropertyStorage.DRAWABLE, sizedTypes,
        isDecimal=True,
    ),
    "leftEdge": buildComputedPlace("left edge"),
    "topEdge": buildComputedPlace("top edge"),
    "rightEdge": buildComputedPlace("right edge"),
    "bottomEdge": buildComputedPlace("bottom edge"),
    "centerX": buildComputedPlace("center x"),
    "centerY": buildComputedPlace("center y"),
    "objectViewBox": DrawableProperty(
        findViewBoxRejection, DrawablePropertyStorage.MASK, imageTypes
    ),
    "contentWidth": DrawableProperty(
        findNoRejection, DrawablePropertyStorage.CONTENT, frozenset(), isDecimal=True
    ),
    "contentHeight": DrawableProperty(
        findNoRejection, DrawablePropertyStorage.CONTENT, frozenset(), isDecimal=True
    ),
    "naturalWidth": DrawableProperty(
        buildNumberRule("natural width"), DrawablePropertyStorage.CONTENT, imageTypes,
        unwritten=imageTypes, isDecimal=True,
    ),
    "naturalHeight": DrawableProperty(
        buildNumberRule("natural height"), DrawablePropertyStorage.CONTENT, imageTypes,
        unwritten=imageTypes, isDecimal=True,
    ),
    "rotate": DrawableProperty(
        buildNumberRule("rotation"), DrawablePropertyStorage.DRAWABLE, turnedTypes,
        isDecimal=True,
    ),
    "scale": DrawableProperty(
        findScaleRejection, DrawablePropertyStorage.DRAWABLE, turnedTypes
    ),
    "zIndex": DrawableProperty(
        findZIndexRejection, DrawablePropertyStorage.ORDER, orderedTypes
    ),
    "opacity": DrawableProperty(
        findOpacityRejection, DrawablePropertyStorage.STYLE, lookTypes, isDecimal=True
    ),
    "lock": DrawableProperty(
        buildKindRule("lock", bool), DrawablePropertyStorage.DRAWABLE, orderedTypes
    ),
    "aspectRatioLock": DrawableProperty(
        buildKindRule("aspect ratio lock", bool), DrawablePropertyStorage.DRAWABLE,
        turnedTypes - lineTypes,
    ),
    "background": DrawableProperty(
        CellStyle.rules["background"], DrawablePropertyStorage.STYLE, textTypes
    ),
    "padding": DrawableProperty(
        CellStyle.rules["padding"], DrawablePropertyStorage.STYLE, textTypes
    ),
    "verticalAlign": DrawableProperty(
        CellStyle.rules["verticalAlign"], DrawablePropertyStorage.STYLE, textTypes
    ),
    "textWrap": DrawableProperty(
        CellStyle.rules["textWrap"], DrawablePropertyStorage.WIDTH, textTypes,
        unwritten=frozenset({DrawableType.SHAPE}),
    ),
    "border": DrawableProperty(
        buildKindRule("border", Stroke), DrawablePropertyStorage.STYLE, lookTypes
    ),
    "markerStart": DrawableProperty(
        buildKindRule("start marker", str), DrawablePropertyStorage.LINE_END, lineTypes,
        unwritten=lineTypes,
    ),
    "markerEnd": DrawableProperty(
        buildKindRule("end marker", str), DrawablePropertyStorage.LINE_END, lineTypes,
        unwritten=lineTypes,
    ),
})


def listStoredProperties(storage: DrawablePropertyStorage) -> tuple[str, ...]:
    """Return the field of each property a document keeps in one place."""
    return tuple(
        name for name, each in drawableStyleProperties.items()
        if each.storage is storage
    )


positionFields: tuple[str, ...] = listStoredProperties(DrawablePropertyStorage.COMPUTED)
readOnlyFields: tuple[str, ...] = listStoredProperties(DrawablePropertyStorage.CONTENT)
offeredFields: frozendict[DrawableType, frozenset[str]] = frozendict({
    kind: frozenset(
        name for name, each in drawableStyleProperties.items() if kind in each.offered
    )
    for kind in DrawableType
})
writtenFields: frozendict[DrawableType, frozenset[str]] = frozendict({
    kind: frozenset(
        name for name in offered if kind not in drawableStyleProperties[name].unwritten
    )
    for kind, offered in offeredFields.items()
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
    contentWidth: Decimal | UNDETERMINED | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    contentHeight: Decimal | UNDETERMINED | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    naturalWidth: Decimal | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )
    naturalHeight: Decimal | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        name: each.rule for name, each in drawableStyleProperties.items()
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
        contentWidth: Decimal | int | UNDETERMINED | None = None,
        contentHeight: Decimal | int | UNDETERMINED | None = None,
    ) -> None:
        """Hold each property given, a whole number as a `Decimal`."""
        given = locals()
        for each in fields(DrawableStyle):
            value = given[each.name]
            if drawableStyleProperties[each.name].isDecimal and (
                isinstance(value, int) and not isinstance(value, bool)
            ):
                value = Decimal(value)
            object.__setattr__(self, each.name, value)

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

    @abstractmethod
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size this drawable takes before its rotation and its groups'."""


# How much wider than its text and insets Numbers lays out an auto-sized text box (33).
autoWidthSlack: Decimal = Decimal(1)


def readStatedDimensions(style: DrawableStyle) -> Dimensions:
    """Return the size a style states, for a drawable no text of its own sizes."""
    return Dimensions(*(
        each if isinstance(each, Decimal) else UNDETERMINED
        for each in (style.width, style.height)
    ))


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

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return its text's size and its insets, wrapped only at a width it states."""
        across, down = findInsets(self.drawableStyle.box)
        width = self.drawableStyle.width
        fixed = width if isinstance(width, Decimal) else None
        needed = self.richText.dimensionsComputed(replace(
            context, width=None if fixed is None else fixed - across
        ))
        return Dimensions(
            fixed if fixed is not None else UNDETERMINED
            if needed.width is UNDETERMINED else needed.width + across + autoWidthSlack,
            UNDETERMINED if needed.height is UNDETERMINED else needed.height + down,
        )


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

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size it states."""
        return readStatedDimensions(self.drawableStyle)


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

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size it states."""
        return readStatedDimensions(self.drawableStyle)


@final
@dataclass(frozen=True, slots=True)
class DrawableLine(DrawableBase):
    """A line on a sheet, a connection line included."""

    drawableType: ClassVar[DrawableType] = DrawableType.LINE

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size it states."""
        return readStatedDimensions(self.drawableStyle)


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

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the box around its members, each asked for its own size."""
        from pybers.drawable.geometry import findDrawnStyle, findStyleBounds

        found = [
            findStyleBounds(findDrawnStyle(each, context.styles))
            for each in self.drawables
        ]
        known = [each for each in found if each is not None]
        if not known or len(known) < len(found):
            return readStatedDimensions(self.drawableStyle)
        return Dimensions(
            max(each.right for each in known) - min(each.left for each in known),
            max(each.bottom for each in known) - min(each.top for each in known),
        )


@final
@dataclass(frozen=True, slots=True)
class DrawableChart(DrawableBase):
    """A chart, read for its frame and its place in the order."""

    drawableType: ClassVar[DrawableType] = DrawableType.CHART

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size it states."""
        return readStatedDimensions(self.drawableStyle)


@final
@dataclass(frozen=True, slots=True)
class DrawableUnknown(DrawableBase):
    """A drawable of an archive type pybers does not interpret, kept in its place."""

    drawableType: ClassVar[DrawableType] = DrawableType.UNKNOWN
    archiveType: int = 0

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size it states."""
        return readStatedDimensions(self.drawableStyle)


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


def findOfferedStyle(kind: DrawableType, drawableStyle: DrawableStyle) -> DrawableStyle:
    """Return a style without any property its type of drawable has none of."""
    return replace(drawableStyle, **{
        each.name: None for each in fields(DrawableStyle)
        if each.name not in offeredFields[kind]
    })


__all__ = [
    "applyBox", "AUTO", "Drawable", "DrawableBase", "DrawableChart",
    "DrawableGroup", "DrawableImage", "DrawableLine", "DrawableOther",
    "DrawableProperty", "DrawablePropertyStorage", "DrawableShape",
    "DrawableShapeType", "DrawableStyle", "drawableStyleProperties",
    "DrawableTextBox", "DrawableType", "DrawableTypeReference", "DrawableUnknown",
    "DrawableViewBox", "findOfferedStyle", "horizontalFlip", "iterateDrawables",
    "listDrawableReferences", "listDrawableTexts", "listStoredProperties", "noFlip",
    "offeredFields", "positionFields", "readOnlyFields", "writtenFields",
]
