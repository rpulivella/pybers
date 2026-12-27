# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Create a text box's archives: its shape, its text and its two empty captions.

The shape follows the theme's text box preset itself, as each does in
`125-text-boxes-inserted`. Its frame and its look are then written as any other
drawable's are (findings-07-drawables.md).

Private. The archive half of the drawable feature.
"""

from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal

from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex, buildUuid
from pybers._persistence.metadata import PackageRegistry, buildArchive
from pybers.color.colors import findShortestDecimal
from pybers.document.sheets import Document, Sheet
from pybers.drawable._read import (
    findTextBoxPreset,
    heightStatedFlag,
    widthStatedFlag,
)
from pybers.drawable.drawables import (
    AUTO,
    Drawable,
    DrawableGroup,
    DrawableTextBox,
    iterateDrawables,
)
from pybers.drawable.geometry import findStyleBounds
from pybers.richtext._write import StyleCache, createTextStorage
from pybers.table.placement import resetRowHeight

# The space between a drawable given no place and the one above it, one row.
drawableGap: float = resetRowHeight
# An estimate of automatic height: `126` lays out one line of `pybers-prose` at 23.7.
lineHeight: float = 16.0
paddingHeight: float = 8.0
# How text flows around a drawable, as every one Numbers inserts states it.
wrapType: int = 4
wrapDirection: int = 2
wrapFitType: int = 1
wrapMargin: float = 12.0
wrapAlphaThreshold: float = 0.5
# The corners of the outline Numbers gives a text box, which it scales to its frame.
outlineSize: int = 100


def applyExteriorWrap(drawable: tsd.DrawableArchive) -> None:
    """State how text flows around a drawable, as Numbers states it on each."""
    wrap = drawable.exterior_text_wrap
    wrap.type = wrapType
    wrap.direction = wrapDirection
    wrap.fit_type = wrapFitType
    wrap.margin = wrapMargin
    wrap.alpha_threshold = wrapAlphaThreshold


def findBottom(drawable: Drawable) -> float | None:
    """Return a drawable's bottom edge, estimated from its lines if sized to its text.

    None is returned for one given no place yet.
    """
    style = drawable.drawableStyle
    bounds = findStyleBounds(style)
    if bounds is not None:
        return float(bounds.bottom)
    if style.top is None:
        return None
    if style.height is AUTO and isinstance(drawable, DrawableTextBox):
        return float(style.top) + paddingHeight + lineHeight * len(
            drawable.richText.paragraphs
        )
    return float(style.top)


def findFreeTop(drawables: Iterable[Drawable]) -> float:
    """Return the first top below every drawable already placed, 0 below none."""
    return max((
        bottom + drawableGap for each in drawables
        if (bottom := findBottom(each)) is not None
    ), default=0.0)


def buildTextBox(
    parent: int, preset: int, title: int, caption: int, storage: int, width: float
) -> tswp.ShapeInfoArchive:
    """Return a text box sized to its text, stating each field Numbers states."""
    info = tswp.ShapeInfoArchive(is_text_box=True)
    info.owned_storage.identifier = storage
    # Numbers still states the field its own schema deprecates.
    info.deprecated_storage.identifier = storage  # type: ignore[deprecated]
    shape = info.super
    shape.style.identifier = preset
    shape.strokePatternOffsetDistance = 0
    drawable = shape.super
    drawable.geometry.position.x = drawable.geometry.position.y = 0
    drawable.geometry.size.width = drawable.geometry.size.height = 0
    drawable.geometry.flags = 0
    drawable.geometry.angle = 0
    applyDrawableFlags(drawable, parent)
    drawable.title.identifier, drawable.caption.identifier = title, caption
    source = shape.pathsource
    source.horizontalFlip = source.verticalFlip = False
    # Numbers caches the laid-out size here and lays the text out again on opening.
    source.bezier_path_source.naturalSize.width = width
    source.bezier_path_source.naturalSize.height = 0
    applyRectanglePath(source.bezier_path_source.path, outlineSize, outlineSize)
    return info


def applyDrawableFlags(drawable: tsd.DrawableArchive, parent: int) -> None:
    """State a created drawable's parent, its text wrap, and each flag as off."""
    drawable.parent.identifier = parent
    applyExteriorWrap(drawable)
    drawable.exterior_text_wrap.is_html_wrap = False
    drawable.locked = drawable.aspect_ratio_locked = False
    drawable.title_hidden = drawable.caption_hidden = False


def applyRectanglePath(path: tsp.Path, width: float, height: float) -> None:
    """Replace a path with a rectangle from the origin, closed as Numbers closes one."""
    del path.elements[:]
    corners = ((0, 0), (width, 0), (width, height), (0, height))
    for position, (x, y) in enumerate(corners):
        kind = tsp.Path.lineTo if position else tsp.Path.moveTo
        path.elements.add(type=kind).points.add(x=x, y=y)
    path.elements.add(type=tsp.Path.closeSubpath)
    path.elements.add(type=tsp.Path.moveTo).points.add(x=0, y=0)


def applyMaskFrame(
    mask: tsd.MaskArchive, crop: tuple[float, float, float, float]
) -> None:
    """Place a mask's frame at a crop, its natural size the crop's size."""
    geometry = mask.super.geometry
    geometry.position.x, geometry.position.y = crop[0], crop[1]
    natural = mask.pathsource.bezier_path_source.naturalSize
    geometry.size.width = natural.width = crop[2]
    geometry.size.height = natural.height = crop[3]


def createMask(
    index: ArchiveIndex, registry: PackageRegistry, identifier: int,
    crop: tuple[float, float, float, float],
) -> None:
    """Give an image a mask showing a crop, as Numbers adds one on cropping it (`35f`).

    Its path is the image's frame, as the frame stands when the mask is made.
    """
    image = index.identifierResolve(identifier, tsd.ImageArchive)
    mask = tsd.MaskArchive()
    drawable = mask.super
    drawable.geometry.flags = image.super.geometry.flags
    drawable.geometry.angle = 0
    applyMaskFrame(mask, crop)
    applyDrawableFlags(drawable, identifier)
    source = mask.pathsource
    source.horizontalFlip = source.verticalFlip = False
    size = image.super.geometry.size
    applyRectanglePath(source.bezier_path_source.path, size.width, size.height)
    componentId = registry.component(identifier)
    image.mask.identifier = registry.identifierBuild()
    registry.archiveAdd(
        componentId, buildArchive(image.mask.identifier, mask, weak=(identifier,)), mask
    )
    registry.objectUuidAdd(componentId, image.mask.identifier, buildUuid())
    registry.archiveReferencesSet(identifier, image)


def createTextBox(
    index: ArchiveIndex, registry: PackageRegistry, parent: int,
    textBox: DrawableTextBox, preset: int, cache: StyleCache,
) -> None:
    """Create one text box's four archives, each with the UUID Numbers records."""
    assert textBox.identifier is not None
    componentId = registry.component(parent)
    title, caption = createCaptions(registry, componentId)
    storage = createTextStorage(
        index, registry, componentId, None, textBox.richText, cache
    )
    width = textBox.drawableStyle.width
    info = buildTextBox(
        parent, preset, title, caption, storage,
        float(width) if isinstance(width, Decimal) else 0,
    )
    registry.archiveAdd(componentId, buildArchive(textBox.identifier, info), info)
    for identifier in (textBox.identifier, title, caption, storage):
        registry.objectUuidAdd(componentId, identifier, buildUuid())


def createCaptions(registry: PackageRegistry, componentId: int) -> tuple[int, int]:
    """Create the empty title and caption every drawable Numbers creates refers to."""
    title, caption = registry.identifierBuild(), registry.identifierBuild()
    for identifier in (title, caption):
        empty = tsd.StandinCaptionArchive()
        registry.archiveAdd(componentId, buildArchive(identifier, empty), empty)
    return title, caption


def findGroupSize(group: DrawableGroup) -> tuple[float, float]:
    """Return a new group's size, estimated from its members where one is auto-sized.

    Numbers draws a group by its members wherever its stored frame stops (`127e`).
    """
    width, height = group.drawableStyle.width, group.drawableStyle.height
    if isinstance(width, Decimal) and isinstance(height, Decimal):
        return float(width), float(height)
    right = max(
        float((each.drawableStyle.left or 0) + (
            each.drawableStyle.width if isinstance(each.drawableStyle.width, Decimal)
            else 0
        ))
        for each in group.drawables
    )
    return right, max(findBottom(each) or 0.0 for each in group.drawables)


def createGroups(
    document: Document, index: ArchiveIndex, registry: PackageRegistry
) -> None:
    """Create the archive of each group the model gained, at its frame.

    Its list of members is written as every other list is.
    """
    for sheet in document.sheets:
        assert sheet._identifier is not None
        for each, holders in iterateDrawables(sheet.drawables):
            if not isinstance(each, DrawableGroup) or each.identifier is None or (
                each.identifier in index.byIdentifier
            ):
                continue
            parent = holders[-1].identifier if holders else sheet._identifier
            assert parent is not None
            componentId = registry.component(sheet._identifier)
            title, caption = createCaptions(registry, componentId)
            group = tsd.GroupArchive()
            drawable = group.super
            frame = each.drawableStyle
            geometry = drawable.geometry
            geometry.position.x, geometry.position.y = (
                float(frame.left or 0), float(frame.top or 0)
            )
            geometry.size.width, geometry.size.height = findGroupSize(each)
            drawable.geometry.flags = widthStatedFlag | heightStatedFlag
            drawable.geometry.angle = 0
            applyDrawableFlags(drawable, parent)
            drawable.title.identifier, drawable.caption.identifier = title, caption
            registry.archiveAdd(
                componentId, buildArchive(each.identifier, group, weak=(parent,)), group
            )
            for identifier in (each.identifier, title, caption):
                registry.objectUuidAdd(componentId, identifier, buildUuid())


def createTextBoxes(
    document: Document, index: ArchiveIndex, registry: PackageRegistry
) -> None:
    """Create every text box the model gained at any depth, placing each given no place.

    Its sheet's or group's list gains it as every list is written.
    """
    cache: StyleCache = {}
    for sheet in document.sheets:
        created = [
            (each, holders) for each, holders in iterateDrawables(sheet.drawables)
            if isinstance(each, DrawableTextBox) and each.identifier is not None
            and each.identifier not in index.byIdentifier
        ]
        if not created:
            continue
        preset = findTextBoxPreset(index)
        assert sheet._identifier is not None
        applyDrawablePlaces(sheet, [each for each, holders in created if not holders])
        placed = {
            each.identifier: each for each, _ in iterateDrawables(sheet.drawables)
        }
        for textBox, holders in created:
            parent = holders[-1].identifier if holders else sheet._identifier
            assert parent is not None and textBox.identifier is not None
            held = placed[textBox.identifier]
            assert isinstance(held, DrawableTextBox)
            createTextBox(index, registry, parent, held, preset, cache)


def applyDrawablePlaces(sheet: Sheet, created: Iterable[DrawableTextBox]) -> None:
    """Give each new drawable the left and top its style leaves unset."""
    for each in created:
        style = each.drawableStyle
        if style.left is not None and style.top is not None:
            continue
        top = findFreeTop([*sheet.tables, *sheet.drawables])
        placed = replace(each, drawableStyle=replace(
            style, left=Decimal(0) if style.left is None else style.left,
            top=findShortestDecimal(top) if style.top is None else style.top,
        ))
        sheet.drawables = tuple(
            placed if held is each else held for held in sheet.drawables
        )


def listUnsavedIdentifiers(document: Document, index: ArchiveIndex) -> list[int]:
    """Return the identifiers given to drawables the package does not hold yet."""
    return [
        drawable.identifier for sheet in document.sheets
        for drawable, _ in iterateDrawables(sheet.drawables)
        if drawable.identifier is not None
        and drawable.identifier not in index.byIdentifier
    ]


__all__ = [
    "applyExteriorWrap", "createTextBoxes",
    "drawableGap", "findFreeTop",
    "listUnsavedIdentifiers",
]
