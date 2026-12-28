# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A drawable style update: each matched drawable's style merged, checked and replaced.

A drawable takes the properties Numbers' inspector offers its type
(findings-07-drawables.md). A given property its type lacks is reported as skipped, and
the others still apply. A property pybers reads and does not yet write is rejected only
when its value would change. A locked drawable, or a member of a locked group, rejects
every change but `lock: false`.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any, NoReturn

from pybers.absence import UNDETERMINED
from pybers.addressing.reference import DrawableReference, TableReference
from pybers.addressing.text import idMarker
from pybers.color.colors import findStoredNumber
from pybers.document.sheets import SelectionError, Sheet
from pybers.drawable.changes import DrawableChange, DrawableChanges
from pybers.drawable.drawables import (
    AUTO,
    Drawable,
    DrawableGroup,
    DrawableOther,
    DrawableStyle,
    DrawableTextBox,
    DrawableType,
    horizontalFlip,
    iterateDrawables,
    noFlip,
    positionFields,
)
from pybers.drawable.geometry import (
    applyGroupSize,
    findDrawablePosition,
    findExactPosition,
    isTransformed,
    listCorners,
    removeTransforms,
    resolveGroupFrame,
    resolveImageCrop,
)
from pybers.drawable.text import drawableProperties, formatLength
from pybers.errors import (
    WriteError,
    composeRejection,
    composeTogetherRejection,
    formatChoiceList,
    nothingWritten,
)
from pybers.format.text import parseSettingName
from pybers.selection.drawables import findDrawableType
from pybers.selection.selector import SelectorLike
from pybers.status import PartSkip
from pybers.style.cells import CellStyleTextWrap
from pybers.style.strokes import (
    StrokeBrush,
    StrokeFrame,
    StrokePatterned,
    formatStroke,
)
from pybers.table.cells import Table
from pybers.table.placement import TablePlacement, applyTableSize

if TYPE_CHECKING:
    from pybers.document.sheets import Document
    from pybers.selection.matching import PartMatch

# The groups holding a drawable, outermost first.
type DrawableGroups = tuple[DrawableGroup, ...]
# A drawable to change, with its sheet and the reference its change reports.
type DrawableTarget = tuple[Sheet, Drawable, DrawableReference | TableReference]

# Each property by its field name and its CSS name, in the order `show` prints them.
cssNames: dict[str, str] = {parseSettingName(each): each for each in drawableProperties}
placeFieldsByAxis: tuple[tuple[str, ...], ...] = (
    ("left", "leftEdge", "centerX", "rightEdge"),
    ("top", "topEdge", "centerY", "bottomEdge"),
)
# What a part reports and a caller states only as it stands.
readOnlyFields: tuple[str, ...] = ("naturalWidth", "naturalHeight")
frameFields: frozenset[str] = frozenset({
    "left", "top", "width", "height", *positionFields,
})
transformFields: frozenset[str] = frozenset({"rotate", "scale", "aspectRatioLock"})
placeFields: frozenset[str] = frozenset({"lock", "zIndex"})
boxFields: frozenset[str] = frozenset({
    "background", "padding", "verticalAlign", "textWrap",
})
shapeFields: frozenset[str] = (
    frameFields | transformFields | placeFields | boxFields | {"opacity", "border"}
)
# What Numbers' inspector offers each type (findings-07-drawables.md).
offeredFields: dict[DrawableType, frozenset[str]] = {
    DrawableType.TABLE: frameFields | placeFields,
    DrawableType.GROUP: frameFields | transformFields | placeFields,
    DrawableType.IMAGE: frameFields | transformFields | placeFields | {
        "opacity", "border", "objectViewBox", "naturalWidth", "naturalHeight",
    },
    DrawableType.LINE: frozenset({
        "left", "top", *positionFields, "rotate", "scale", "opacity", "border",
        "markerStart", "markerEnd",
    }) | placeFields,
    DrawableType.SHAPE: shapeFields,
    DrawableType.TEXT_BOX: shapeFields,
    DrawableType.CHART: frozenset({"left", "top", *positionFields}),
    DrawableType.UNKNOWN: frozenset(),
}
# The subset pybers writes.
writtenFields: dict[DrawableType, frozenset[str]] = {
    DrawableType.TABLE: frozenset({"left", "top", "width", "height"}) | placeFields,
    DrawableType.GROUP: frozenset({"left", "top", "width", "height"})
    | transformFields | placeFields,
} | {
    DrawableType.SHAPE: shapeFields - {"textWrap"},
    DrawableType.TEXT_BOX: shapeFields,
    DrawableType.IMAGE: offeredFields[DrawableType.IMAGE] - set(readOnlyFields),
    DrawableType.LINE: offeredFields[DrawableType.LINE] - {"markerStart", "markerEnd"},
    DrawableType.CHART: offeredFields[DrawableType.CHART],
}
halfRotation: Decimal = Decimal(180)
fullRotation: Decimal = Decimal(360)


def validateDrawableStyle(drawableStyle: DrawableStyle) -> None:
    """Reject anything an edit cannot apply: no style, an empty one, or an invalid one.
    """
    if not isinstance(drawableStyle, DrawableStyle):
        raise WriteError(composeRejection(
            f"A {type(drawableStyle).__name__}", "is not a drawable style",
            "Give a `DrawableStyle`", nothingWritten,
        ))
    if drawableStyle == DrawableStyle():
        raise WriteError(composeRejection(
            "The drawable style given",
            "states no property",
            "State at least one property",
            nothingWritten,
        ))
    drawableStyle.validate()


def applyFlip(style: DrawableStyle) -> DrawableStyle:
    """Return a style whose vertical flip is a horizontal one rotated 180 degrees more.

    Numbers stores no vertical flip (findings-07-drawables.md), so `scale: 1 -1` adds
    180 degrees to the drawable's rotation.
    """
    if style.scale is None or style.scale[1] == 1:
        return style
    rotated = ((style.rotate or Decimal(0)) + halfRotation) % fullRotation
    return replace(
        style, rotate=rotated, scale=noFlip if style.scale[0] == -1 else horizontalFlip
    )


def isSameProperty(field: str, before: object, after: object) -> bool:
    """Report whether two property values are equal, comparing a border as printed."""
    if field == "border" and before is not None and after is not None:
        return formatStroke(before) == formatStroke(after)  # type: ignore[arg-type]
    return before == after


def findZIndex(drawable: Drawable) -> int:
    """Return a drawable's place in its order, counted from one at the back."""
    return drawable.drawableStyle.zIndex or 0


def findReordered(
    reference: str, moved: Drawable, siblings: Sequence[Drawable], zIndex: int
) -> list[Drawable]:
    """Return siblings back to front with one moved to a place among them.

    The others keep their order, as Numbers' Arrange buttons keep it
    (findings-07-drawables.md).
    """
    if zIndex > len(siblings):
        alone = len(siblings) == 1
        raise WriteError(composeRejection(
            f"`{reference}`", f"cannot be ordered at z-index {zIndex} since "
            + ("it is the only drawable" if alone
               else f"only {len(siblings)} drawables share its order"),
            f"Specify z-index 1{'' if alone else f' to {len(siblings)}'} instead",
            nothingWritten,
        ))
    ordered = [each for each in sorted(siblings, key=findZIndex) if each is not moved]
    ordered.insert(zIndex - 1, moved)
    return ordered


def buildReplacedDrawables(
    drawables: tuple[DrawableOther, ...],
    replacements: Mapping[int, DrawableOther | tuple[DrawableOther, ...] | None],
) -> tuple[DrawableOther, ...]:
    """Return drawables with each replacement made, or removed where it is None.

    `replacements` is keyed by the `id` of the drawable replaced, at any depth, and a
    tuple takes its place in order, each sharing its z-index until renumbered. A group
    is rebuilt only when one of its members is, so every other drawable keeps its
    identity. One left with no member is removed, and any other is fitted to its members
    again. Each level is back to front.
    """
    found: list[DrawableOther] = []
    for each in drawables:
        kept = replacements.get(id(each), each)
        if kept is None:
            continue
        if isinstance(kept, tuple):
            found.extend(kept)
            continue
        if isinstance(kept, DrawableGroup):
            members = buildReplacedDrawables(kept.drawables, replacements)
            if kept.drawables and not members:
                continue
            if [*map(id, members)] != [*map(id, kept.drawables)]:
                kept = resolveGroupFrame(replace(kept, drawables=members))
        found.append(kept)
    return tuple(sorted(found, key=findZIndex))


def validatePlaceResolved(reference: str, held: DrawableStyle) -> None:
    """Reject an edge or a center on a drawable's own style, which a save cannot store.
    """
    stated = [each for each in positionFields if getattr(held, each) is not None]
    if stated:
        raise WriteError(composeRejection(
            f"`{reference}`", f"holds `{cssNames[stated[0]]}`, which a document cannot "
            "store", "Set it with `drawableStyleUpdate`", nothingWritten,
        ))


def validateShapeWrap(reference: str, stated: DrawableStyle) -> None:
    """Reject `text-wrap: nowrap` on a shape, whose text Numbers always wraps."""
    if stated.textWrap is CellStyleTextWrap.NOWRAP:
        raise WriteError(composeRejection(
            f"`{reference}`", "is a shape. Its text always wraps",
            "Omit `text-wrap`, or provide `wrap`", nothingWritten,
        ))


def validateTextBoxSize(reference: str, stated: DrawableStyle) -> None:
    """Reject a height, a width of zero, or a width and `text-wrap` that disagree."""
    if isinstance(stated.height, Decimal):
        raise WriteError(composeRejection(
            f"`{reference}`", "is a text box. Its height is always automatic",
            "Omit `height`, or provide `auto`", nothingWritten,
        ))
    if stated.width == 0:
        raise WriteError(composeRejection(
            f"`{reference}`", "is a text box. Its width cannot be zero",
            "Provide a length greater than 0pt, or `auto`", nothingWritten,
        ))
    if None not in (stated.width, stated.textWrap) and (
        (stated.width is AUTO) is not (stated.textWrap is CellStyleTextWrap.NOWRAP)
    ):
        assert stated.width is not None and stated.textWrap is not None
        raise WriteError(composeTogetherRejection(
            f"`{reference}`", [
                f"`width: {formatLength(stated.width)}`",
                f"`text-wrap: {stated.textWrap}`",
            ], "text wraps only at a fixed width", nothingWritten,
        ))


def matchTextWrap(
    reference: str, textBox: DrawableTextBox, stated: DrawableStyle
) -> DrawableStyle:
    """Return a style stating both a text box's width and its wrap if it states either.

    Numbers' stored layout can be older than the text (findings-07-drawables.md), so
    no width is taken from it.
    """
    if stated.width is not None:
        return replace(stated, textWrap=(
            CellStyleTextWrap.NOWRAP if stated.width is AUTO else CellStyleTextWrap.WRAP
        ))
    if stated.textWrap in (None, textBox.drawableStyle.textWrap):
        return stated
    if stated.textWrap is CellStyleTextWrap.NOWRAP:
        return replace(stated, width=AUTO)
    raise WriteError(composeRejection(
        f"`{reference}`", "is auto-sized. Text wraps only at a fixed width",
        "Provide `width` instead", nothingWritten,
    ))


def findDrawableGroups(sheets: Iterable[Sheet]) -> dict[int, DrawableGroups]:
    """Return the groups holding each drawable, outermost first, keyed by its `id`."""
    return {
        id(each): groups for sheet in sheets
        for each, groups in iterateDrawables(sheet.drawables)
    }


def validateUnlocked(
    reference: str, drawable: Drawable, groups: DrawableGroups
) -> None:
    """Reject an edit to a drawable that is locked or in a locked group."""
    if any(group.drawableStyle.lock for group in groups):
        raise WriteError(composeRejection(
            f"`{reference}`", "sits in a locked group",
            "Unlock its group first with `lock: false`", nothingWritten,
        ))
    if drawable.drawableStyle.lock:
        raise WriteError(composeRejection(
            f"`{reference}`", "is locked", "Unlock it first with `lock: false`",
            nothingWritten,
        ))


def selectDrawables(
    document: Document, selector: SelectorLike
) -> tuple[list[PartMatch], list[PartSkip]]:
    """Return the matching drawables and text slices, and a skip for each other match.

    A selector that matches parts but no drawable is rejected.
    """
    from pybers.selection.matching import selectParts

    matched = selectParts(document, selector)
    parts = [
        each for each in matched
        if each.drawable is not None or isDrawableMatch(each)
    ]
    if matched and not parts:
        raise SelectionError(composeRejection(
            f"`{selector}`", "selects no drawable",
            "Select drawables, such as `Sheet 1::@shape` or `Sheet 1::@table`",
            nothingWritten,
        ))
    return parts, [
        PartSkip(str(each.reference), "is not a drawable")
        for each in matched if each not in parts
    ]


def findComputedStyle(
    sheet: Sheet, reference: str | DrawableReference | TableReference
) -> DrawableStyle:
    """Return the style of one drawable on a sheet, with each edge and its center."""
    if isinstance(reference, TableReference):
        # Matched whole, since a table's name may itself hold a separator.
        for table in sheet.tables:
            if table.reference == reference:
                return applyPosition(table, ())
        return applyPosition(sheet.table(str(reference)), ())
    if isinstance(reference, str) and idMarker not in reference:
        return applyPosition(sheet.table(reference), ())
    drawable = sheet.drawable(reference)
    return applyPosition(drawable, findDrawableGroups([sheet])[id(drawable)])


def applyPosition(drawable: Drawable, groups: DrawableGroups) -> DrawableStyle:
    """Return a drawable's style with where its sheet shows it, once it has a place."""
    style = drawable.drawableStyle
    if style.left is None or style.top is None:
        return style
    position: dict[str, Any] = findDrawablePosition(drawable, style, groups)
    return replace(style, **position)


def listComputedDrawables(sheet: Sheet) -> tuple[DrawableOther, ...]:
    """Return a sheet's drawables, each style saying where its sheet shows it."""
    return buildReplacedDrawables(sheet.drawables, {
        id(each): replace(each, drawableStyle=applyPosition(each, groups))
        for each, groups in iterateDrawables(sheet.drawables)
    })


def removePositions(
    drawables: tuple[DrawableOther, ...]
) -> tuple[DrawableOther, ...]:
    """Return drawables without where their sheet showed them, which none stores."""
    cleared: dict[str, Any] = dict.fromkeys(positionFields)
    return buildReplacedDrawables(drawables, {
        id(each): replace(each, drawableStyle=replace(each.drawableStyle, **cleared))
        for each, _ in iterateDrawables(drawables)
    })


def composeSliceSkip(reference: object) -> PartSkip:
    """Return the skip of a text slice by an edit that takes a whole drawable."""
    return PartSkip(
        str(reference), "is a slice of a drawable's text, not a drawable"
    )


def selectWholeDrawables(
    document: Document, selector: SelectorLike
) -> tuple[list[DrawableTarget], list[PartSkip]]:
    """Return each matching drawable or table, and a skip for each other match."""
    parts, skipped = selectDrawables(document, selector)
    targets: list[DrawableTarget] = []
    for part in parts:
        drawable: Drawable | None = part.drawable or part.table
        if part.textSlice is not None:
            skipped.append(composeSliceSkip(part.reference))
            continue
        assert part.sheet is not None and drawable is not None
        assert isinstance(part.reference, DrawableReference | TableReference)
        targets.append((part.sheet, drawable, part.reference))
    return targets, skipped


def raiseUnknownPosition(
    reference: str, drawable: Drawable, style: DrawableStyle, field: str, axis: int
) -> NoReturn:
    """Reject a position that depends on a size only Numbers' layout decides."""
    size = "width" if axis == 0 and style.width is AUTO else "height"
    instead = f"`{placeFieldsByAxis[axis][0]}`"
    raise WriteError(composeRejection(
        f"`{reference}`", (
            "holds an auto-sized text box"
            if isinstance(drawable, DrawableGroup)
            else f"is a text box. Its {size} is automatic"
        ) + f", so its `{cssNames[field]}` is unknown",
        f"Provide {instead} instead" + (
            f", or {instead} with a `width`"
            if size == "width" and not isinstance(drawable, DrawableGroup) else ""
        ), nothingWritten,
    ))


def applyAspectLock(before: DrawableStyle, stated: DrawableStyle) -> DrawableStyle:
    """Return a style whose one size given scales the other, while its aspect is locked.

    Numbers keeps a locked image's proportions when only its width is set (`35e`).
    """
    locked = before.aspectRatioLock if stated.aspectRatioLock is None else (
        stated.aspectRatioLock
    )
    width, height = before.width, before.height
    if not locked or not (isinstance(width, Decimal) and isinstance(height, Decimal)):
        return stated
    if isinstance(stated.width, Decimal) and stated.height is None:
        return replace(stated, height=height * stated.width / width)
    if isinstance(stated.height, Decimal) and stated.width is None:
        return replace(stated, width=width * stated.height / height)
    return stated


def resolvePlace(
    reference: str, drawable: Drawable, stated: DrawableStyle, groups: DrawableGroups
) -> DrawableStyle:
    """Return a style whose edges and center become the `left` and `top` they mean.

    A size given with no position on an axis keeps the drawable's own top left corner
    where it shows, as Numbers keeps it (findings-07-drawables.md).
    """
    before = drawable.drawableStyle
    given = [
        [each for each in names if getattr(stated, each) is not None]
        for names in placeFieldsByAxis
    ]
    for names in given:
        if len(names) > 1:
            raise WriteError(composeTogetherRejection(
                f"`{reference}`", [f"`{cssNames[each]}`" for each in names],
                "each sets the same axis", nothingWritten,
            ))
    edges = [each for names in given for each in names if each in positionFields]
    resized = any(
        getattr(stated, each) not in (None, getattr(before, each))
        for each in ("width", "height")
    )
    if not edges and not resized:
        return stated
    transformed = [each for each in groups if isTransformed(each.drawableStyle)]
    if transformed and edges and len(edges) != sum(map(len, given)):
        state = "rotated" if transformed[0].drawableStyle.rotate else "flipped"
        raise WriteError(composeRejection(
            f"`{reference}`", f"sits in a {state} group. `left` and `top` follow the "
            "group, and an edge or a center follows the sheet",
            "Provide an edge or a center for both", nothingWritten,
        ))
    rotated = applyFlip(replace(
        before, rotate=before.rotate if stated.rotate is None else stated.rotate,
        scale=before.scale if stated.scale is None else stated.scale,
        left=stated.left if stated.left is not None else before.left or Decimal(0),
        top=stated.top if stated.top is not None else before.top or Decimal(0),
    ))
    after = replace(
        rotated, width=before.width if stated.width is None else stated.width,
        height=before.height if stated.height is None else stated.height,
    )
    position = findDrawablePosition(drawable, after, groups)
    exact = findExactPosition(after, groups)
    was, now = listCorners(rotated, groups), listCorners(after, groups)
    shifts = [Decimal(0), Decimal(0)]
    for axis, names in enumerate(given):
        if names and names[0] in positionFields:
            place = position[names[0]]
            if place is UNDETERMINED:
                raiseUnknownPosition(reference, drawable, after, names[0], axis)
            # A position equal to the one reported moves nothing.
            wanted = getattr(stated, names[0])
            if wanted != place:
                shifts[axis] = wanted - exact[names[0]]
        elif not names and resized and was is not None and now is not None:
            shifts[axis] = was[0][axis] - now[0][axis]
    x, y = removeTransforms(groups, *shifts)
    placed = {}
    for name, names, shift in (("left", given[0], x), ("top", given[1], y)):
        if shift or names and names[0] in positionFields:
            placed[name] = getattr(after, name) + shift
            if isTransformed(after) or groups:
                placed[name] = findStoredNumber(placed[name])
    return replace(stated, **dict.fromkeys(positionFields, None), **placed)


def findUpdate(
    reference: str, drawable: Drawable, stated: DrawableStyle, groups: DrawableGroups
) -> tuple[DrawableStyle, list[str]]:
    """Return a drawable's style with the given properties its type offers applied.

    Also returns the CSS names of the given properties its type lacks. Rejects a change
    pybers does not write, and any change to a locked drawable except unlocking it.
    """
    kind = findDrawableType(drawable)
    before = drawable.drawableStyle
    for field in readOnlyFields:
        if getattr(stated, field) not in (None, getattr(before, field)):
            raise WriteError(composeRejection(
                f"`{cssNames[field]}`", "is read-only", notDone=nothingWritten
            ))
    if isinstance(drawable, DrawableTextBox):
        validateTextBoxSize(reference, stated)
        stated = matchTextWrap(reference, drawable, stated)
    elif kind is DrawableType.SHAPE:
        validateShapeWrap(reference, stated)
    if "left" in offeredFields[kind]:
        stated = resolvePlace(
            reference, drawable, applyAspectLock(before, stated), groups
        )
    given = {
        field: getattr(stated, field) for field in cssNames
        if getattr(stated, field) is not None
    }
    lacking = [cssNames[field] for field in given if field not in offeredFields[kind]]
    # An equal value keeps the stored one, as `border: hidden` prints without a width.
    applied = {
        field: value for field, value in given.items()
        if field in offeredFields[kind]
        and not isSameProperty(field, getattr(before, field), value)
    }
    after = applyFlip(replace(before, **applied))
    if "objectViewBox" in applied:
        cropped = resolveImageCrop(before, applied["objectViewBox"])
        after = replace(after, **{
            each: getattr(cropped, each) for each in ("left", "top", "width", "height")
            if each not in applied
        })
    changed = [
        field for field in cssNames
        if not isSameProperty(field, getattr(before, field), getattr(after, field))
    ]
    if [each for each in changed if each != "lock"]:
        validateUnlocked(reference, drawable, groups)
    unwritten = [
        each for each in changed
        if each not in writtenFields.get(kind, frozenset())
        or kind is not DrawableType.TEXT_BOX
        and AUTO in (getattr(before, each), getattr(after, each))
    ]
    if isinstance(drawable, Table):
        validateTableSize(reference, drawable, changed)
    if unwritten:
        names = formatChoiceList([f"`{cssNames[each]}`" for each in unwritten])
        raise WriteError(composeRejection(
            f"Changing {names} on `{reference}`", "is not supported",
            notDone=nothingWritten,
        ))
    border = after.border.pattern if after.border is not None else None
    if "border" in changed and isinstance(
        border, StrokeBrush | StrokeFrame | StrokePatterned
    ):
        raise WriteError(composeRejection(
            f"Changing `border` on `{reference}`", f"to a {border.patternType} stroke "
            "is not supported", "Provide a solid, dashed, dotted or hidden one",
            nothingWritten,
        ))
    return after, lacking


def validateTableSize(reference: str, table: Table, changed: Sequence[str]) -> None:
    """Reject a new width for a table showing no column, or height showing no row."""
    placement = table._placement
    for field, lines, hidden, kind in (
        ("width", table._columnIdentities, placement.hiddenColumns, "column"),
        ("height", table._rowIdentities, placement.hiddenRows, "row"),
    ):
        if field in changed and set(lines) <= hidden.keys():
            raise WriteError(composeRejection(
                f"Changing `{field}` on `{reference}`",
                f"is not supported, since every {kind} is hidden",
                notDone=nothingWritten,
            ))


def isDrawableMatch(part: PartMatch) -> bool:
    """Report whether a match is a whole drawable or table, not its cells or text."""
    return part.textSlice is None and (
        part.drawable is not None or part.table is not None and part.cells is None
    )


def updateDrawableStyles(
    document: Document, selector: SelectorLike, drawableStyle: DrawableStyle
) -> DrawableChanges:
    """Change each property a style states on every drawable a selector matches."""
    validateDrawableStyle(drawableStyle)
    targets, skipped = selectWholeDrawables(document, selector)
    changes = applyDrawableStyle(
        document.sheets, targets, drawableStyle, str(selector)
    )
    return replace(changes, skipped=(*skipped, *changes.skipped))


def applyDrawableStyle(
    sheets: Sequence[Sheet], targets: Sequence[DrawableTarget],
    drawableStyle: DrawableStyle, selected: str,
) -> DrawableChanges:
    """Change each property a style states on each target.

    A rejection of them all quotes `selected`. Every target is checked before any is
    changed, so a rejection changes nothing.
    """
    holders = findDrawableGroups(sheets)
    planned: list[tuple[Drawable, DrawableStyle]] = []
    changes: list[DrawableChange] = []
    skipped: list[PartSkip] = []
    lackingParts = 0
    reordered: dict[int, list[Drawable]] = {}
    sized: dict[int, TablePlacement] = {}
    for sheet, drawable, target in targets:
        reference = str(target)
        groups = holders.get(id(drawable), ())
        after, lacking = findUpdate(reference, drawable, drawableStyle, groups)
        if isinstance(drawable, Table):
            rows, columns = drawable._rowIdentities, drawable._columnIdentities
            sized[id(drawable)] = applyTableSize(
                drawable._placement, rows, columns, after
            )
            drawn = sized[id(drawable)].styleFind(rows, columns)
            after = replace(after, width=drawn.width, height=drawn.height)
        if drawableStyle.zIndex is not None and "z-index" not in lacking:
            holder: Sheet | DrawableGroup = groups[-1] if groups else sheet
            if id(holder) in reordered:
                raise WriteError(composeRejection(
                    f"`{selected}`",
                    "selects several drawables. Only one can take z-index "
                    f"{drawableStyle.zIndex}",
                    "Select one drawable in each sheet or group",
                    nothingWritten,
                ))
            reordered[id(holder)] = findReordered(
                reference, drawable,
                holder.drawables if isinstance(holder, DrawableGroup)
                else [*holder.tables, *holder.drawables],
                drawableStyle.zIndex,
            )
        if lacking:
            lackingParts += 1
            skipped.append(
                PartSkip(reference, f"offers no {formatChoiceList(lacking)}")
            )
        planned.append((drawable, after))
        changes.append(DrawableChange(target, drawable.drawableStyle, after))
    if targets and lackingParts == len(targets) and not any(
        each.changed for each in changes
    ):
        raise WriteError(composeRejection(
            f"`{selected}`", skipped[0].reason if len(targets) == 1
            else "selects drawables offering none of the properties given",
            notDone=nothingWritten,
        ))
    styles = {id(drawable): after for drawable, after in planned}
    for ordered in reordered.values():
        for zIndex, each in enumerate(ordered, start=1):
            styles[id(each)] = replace(
                styles.get(id(each), each.drawableStyle), zIndex=zIndex
            )
    applyStyles(sheets, styles, sized)
    return DrawableChanges(tuple(changes), tuple(skipped))


def applyStyles(
    sheets: Sequence[Sheet], styles: dict[int, DrawableStyle],
    sized: Mapping[int, TablePlacement] | None = None,
) -> None:
    """Give each drawable, at any depth, the style keyed by its `id`.

    A table also takes the sizes `sized` keys by its `id`.
    """
    for sheet in sheets:
        for table in sheet.tables:
            if (restyled := styles.get(id(table))) is not None:
                table._placement = (sized or {}).get(id(table), table._placement)
                table._placement.drawableStyle = replace(
                    table._placement.drawableStyle,
                    left=restyled.left, top=restyled.top,
                    lock=restyled.lock, zIndex=restyled.zIndex,
                )
        sheet.drawables = buildReplacedDrawables(sheet.drawables, {
            id(each): applyGroupSize(each, styles[id(each)])
            if isinstance(each, DrawableGroup)
            else replace(each, drawableStyle=styles[id(each)])
            for each, _ in iterateDrawables(sheet.drawables)
            if id(each) in styles and styles[id(each)] != each.drawableStyle
        })


__all__ = [
    "applyDrawableStyle", "applyStyles", "findComputedStyle", "listComputedDrawables",
    "removePositions", "updateDrawableStyles",
]
