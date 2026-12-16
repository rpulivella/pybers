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

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex, buildUuid
from pybers._persistence.metadata import PackageRegistry, buildArchive
from pybers.addressing.reference import DrawableReference
from pybers.color.colors import findShortestDecimal
from pybers.document.sheets import Document, Sheet
from pybers.drawable._read import findTextBoxPreset, readTextBoxPreset
from pybers.drawable.drawables import (
    AUTO,
    Drawable,
    DrawableTextBox,
    iterateDrawables,
)
from pybers.errors import WriteError, composeRejection, nothingWritten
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
outlineCorners: tuple[tuple[int, int], ...] = ((0, 0), (100, 0), (100, 100), (0, 100))


def applyExteriorWrap(drawable: tsd.DrawableArchive) -> None:
    """State how text flows around a drawable, as Numbers states it on each."""
    wrap = drawable.exterior_text_wrap
    wrap.type = wrapType
    wrap.direction = wrapDirection
    wrap.fit_type = wrapFitType
    wrap.margin = wrapMargin
    wrap.alpha_threshold = wrapAlphaThreshold


def findHeight(drawable: Drawable) -> float:
    """Return a drawable's height, estimated from its lines where it is automatic."""
    height = drawable.drawableStyle.height
    if isinstance(height, Decimal):
        return float(height)
    if height is AUTO and isinstance(drawable, DrawableTextBox):
        return paddingHeight + lineHeight * len(drawable.richText.paragraphs)
    return 0.0


def findFreeTop(drawables: Iterable[Drawable]) -> float:
    """Return the first top below every drawable already placed, 0 below none."""
    return max((
        float(each.drawableStyle.top) + findHeight(each) + drawableGap
        for each in drawables if each.drawableStyle.top is not None
    ), default=0.0)


def buildTextBox(
    sheetId: int, preset: int, title: int, caption: int, storage: int, width: float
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
    drawable.parent.identifier = sheetId
    applyExteriorWrap(drawable)
    drawable.exterior_text_wrap.is_html_wrap = False
    drawable.locked = drawable.aspect_ratio_locked = False
    drawable.title.identifier, drawable.caption.identifier = title, caption
    drawable.title_hidden = drawable.caption_hidden = False
    source = shape.pathsource
    source.horizontalFlip = source.verticalFlip = False
    # Numbers caches the laid-out size here and lays the text out again on opening.
    source.bezier_path_source.naturalSize.width = width
    source.bezier_path_source.naturalSize.height = 0
    elements = source.bezier_path_source.path.elements
    for position, (x, y) in enumerate(outlineCorners):
        kind = tsp.Path.lineTo if position else tsp.Path.moveTo
        elements.add(type=kind).points.add(x=x, y=y)
    elements.add(type=tsp.Path.closeSubpath)
    elements.add(type=tsp.Path.moveTo).points.add(x=0, y=0)
    return info


def createTextBox(
    index: ArchiveIndex, registry: PackageRegistry, sheetId: int,
    textBox: DrawableTextBox, preset: int, cache: StyleCache,
) -> None:
    """Create one text box's four archives, each with the UUID Numbers records."""
    assert textBox.identifier is not None
    componentId = registry.component(sheetId)
    title, caption = registry.identifierBuild(), registry.identifierBuild()
    for identifier in (title, caption):
        empty = tsd.StandinCaptionArchive()
        registry.archiveAdd(componentId, buildArchive(identifier, empty), empty)
    text = tswp.StorageArchive()
    # Numbers states a drop cap run on a text box's text, and none on a cell's.
    text.table_drop_cap_style.entries.add(character_index=0)
    storage = createTextStorage(
        index, registry, componentId, textBox.richText, cache, text
    )
    width = textBox.drawableStyle.width
    info = buildTextBox(
        sheetId, preset, title, caption, storage,
        float(width) if isinstance(width, Decimal) else 0,
    )
    registry.archiveAdd(componentId, buildArchive(textBox.identifier, info), info)
    for identifier in (textBox.identifier, title, caption, storage):
        registry.objectUuidAdd(componentId, identifier, buildUuid())


def createTextBoxes(
    document: Document, index: ArchiveIndex, registry: PackageRegistry
) -> None:
    """Create every text box the model gained, and place each given no place."""
    cache: StyleCache = {}
    for sheet in document.sheets:
        created = [
            each for each in sheet.drawables
            if isinstance(each, DrawableTextBox) and each.identifier is not None
            and each.identifier not in index.byIdentifier
        ]
        if not created:
            continue
        preset, offered = findTextBoxPreset(index), readTextBoxPreset(index)
        assert sheet._identifier is not None
        archive = index.identifierResolve(sheet._identifier, tn.SheetArchive)
        references = registry.strongReferencesRead(sheet._identifier)
        applyDrawablePlaces(sheet, created)
        for textBox in created:
            assert textBox.identifier is not None
            border = textBox.drawableStyle.border
            if border is not None and border != offered.drawableStyle.border:
                raise WriteError(composeRejection(
                    "Creating `border` on "
                    f"`{DrawableReference(sheet.name, textBox.identifier)}`",
                    "is not supported", notDone=nothingWritten,
                ))
            createTextBox(index, registry, sheet._identifier, textBox, preset, cache)
            archive.drawable_infos.add(identifier=textBox.identifier)
            references.append(textBox.identifier)
        registry.archiveSet(sheet._identifier, archive, references)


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
    "applyExteriorWrap", "createTextBoxes", "drawableGap", "findFreeTop",
    "listUnsavedIdentifiers",
]
