# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The one resolver: what a selector matches in a document, a sheet or a table.

Each owner reads a selector relative to itself, as a path is read: a document's
positions are sheet, table and cells, a sheet's table and cells, and a table's cells
alone. The resolver walks the sheets, tables and cells a selector reaches, and parses
its text on each call; `docs/findings/findings-13-selection.md` measures that this
simple form is fast enough. The typed lookups, `document.sheet`, `document.table`,
`sheet.table` and `table.cell`, are one-group selections through it.

A table name matches without regard to case and a sheet name with it. Numbers will
not create two table names differing only in case on one sheet, and enforces nothing
about sheet names, so folding them would invent a collision the file does not have.
"""

import difflib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from typing import Any, NoReturn

from pybers.addressing.ranges import CellRange, SelectionMatch
from pybers.addressing.reference import (
    CellAddress,
    CellReference,
    DrawableReference,
    FontReference,
    NamedStyleKind,
    NamedStyleReference,
    SheetReference,
    TableReference,
    TextSliceReference,
    cellPattern,
)
from pybers.addressing.text import (
    ReferenceError,
    escapeSelectorName,
    formatQuotedReferenceText,
    idMarker,
    readEscapedText,
)
from pybers.document.sheets import Document, SelectionError, Sheet
from pybers.drawable.drawables import DrawableOther
from pybers.errors import (
    Message,
    composeRejection,
    composeTextRejection,
    nothingWritten,
)
from pybers.richtext.slices import (
    RichTextError,
    findTextOccurrences,
    resolveTextSlice,
)
from pybers.selection.conditions import (
    SelectorAxis,
    cellPseudoClasses,
    documentScheme,
    fontScheme,
    matchPseudoClass,
    namedStyleScheme,
    positionNames,
    readDrawableText,
)
from pybers.selection.drawables import matchSheetDrawables
from pybers.selection.resolver import (
    formatQuotedChoices,
    listPresent,
    matchConditions,
    matchName,
    matchNoPseudoClass,
    setComponents,
    validateExactMatch,
)
from pybers.selection.scheme import SelectorNameMatch, SelectorScheme
from pybers.selection.selector import (
    SelectorComponent,
    SelectorCondition,
    SelectorError,
    SelectorGroup,
    SelectorLike,
    SelectorNegation,
    SelectorPseudoClass,
    SelectorTextSlice,
    fontAtRule,
    isDrawablePattern,
    toSelector,
)
from pybers.status import PartSkip
from pybers.table.bounds import findCellsMiss, resolveBoundedRange
from pybers.table.cells import Table

type SelectionOwner = Document | Sheet | Table

# The most matches a rejection lists before counting the rest.
listedLimit: int = 10


@dataclass(frozen=True, slots=True)
class PartMatch:
    """One sheet, table, range, cell, drawable, slice of text or named style matched."""

    sheet: Sheet | None
    table: Table | None = None
    cells: CellAddress | CellRange | None = None
    documentPart: NamedStyleReference | FontReference | None = None
    textSlice: slice | None = None
    drawable: DrawableOther | None = None

    @property
    def reference(self) -> SelectionMatch:
        """Return how to point at this from anywhere in its document."""
        if self.documentPart is not None:
            return self.documentPart
        if self.drawable is not None:
            assert self.sheet is not None and self.drawable.identifier is not None
            drawable = DrawableReference(self.sheet.name, self.drawable.identifier)
            if self.textSlice is None:
                return drawable
            return TextSliceReference(
                drawable, self.textSlice.start, self.textSlice.stop
            )
        sheetReference = None if self.sheet is None else SheetReference(self.sheet.name)
        if self.table is None:
            assert sheetReference is not None
            return sheetReference
        tableReference = TableReference(sheet=sheetReference, name=self.table.name)
        if self.cells is None:
            return tableReference
        if isinstance(self.cells, CellAddress):
            cell = CellReference(self.cells.row, self.cells.col, table=tableReference)
            if self.textSlice is not None:
                return TextSliceReference(
                    cell, self.textSlice.start, self.textSlice.stop
                )
            return cell
        return replace(self.cells, table=tableReference)


def formatMatches(matches: Sequence[SelectionMatch]) -> str:
    """Return matches as a list of their written forms, the rest counted."""
    if not matches:
        return "nothing"
    shown = ", ".join(f"`{each}`" for each in matches[:listedLimit])
    rest = len(matches) - listedLimit
    return shown if rest <= 0 else f"{shown} and {rest} more"


def findPositions(owner: SelectionOwner) -> int:
    """Return how many positions a selector given to an owner fills."""
    if isinstance(owner, Document):
        return len(positionNames)
    return 2 if isinstance(owner, Sheet) else 1


def selectNamed[NamedT: Sheet | Table](
    items: Sequence[NamedT], component: SelectorComponent | None,
    nameMatch: SelectorNameMatch,
) -> list[NamedT]:
    """Return the items a component matches, in their order."""
    return [item for item in items if matchName(component, item.name, nameMatch)]


def readCellsComponent(
    component: SelectorComponent, group: SelectorGroup
) -> CellAddress | CellRange | None:
    """Return the cell or range a cells component selects, None for any cell."""
    text = readEscapedText(component.pattern)
    if text in ("", "*"):
        return None
    try:
        if cellPattern.match(text) is not None:
            return CellReference.parse(text).address
        return CellRange.parse(text)
    except ReferenceError as exc:
        written = str(group)
        where = max(written.find(component.pattern), 0)
        raise SelectorError(composeTextRejection(
            written, where, "is not a cell, a range, a column or a row",
            "Write it as `B3`, `B2:D9`, `B` or `3`, counting rows from one",
        )) from exc


def listAddresses(
    table: Table,
    area: CellRange,
    group: SelectorGroup,
    exclusions: list[CellAddress | CellRange],
) -> list[CellAddress]:
    """Return each address of an area meeting a group's conditions, merges ignored."""
    found = []
    cells = table.cells
    for address in area:
        if any(
            each == address if isinstance(each, CellAddress) else each.covers(address)
            for each in exclusions
        ):
            continue
        cell = cells.get(address)
        if matchConditions(
            group.conditions, documentScheme, cell,
            partial(matchPseudoClass, table=table, address=address, cell=cell),
        ):
            found.append(address)
    return found


def findConditionAxes(condition: SelectorCondition) -> SelectorAxis | None:
    """Return the axes of a cell's place a condition reads, None for what it holds."""
    match condition:
        case SelectorPseudoClass(name=name):
            return cellPseudoClasses[name].axes
        case SelectorNegation(alternatives=alternatives):
            return findAxes(each for one in alternatives for each in one)
        case _:
            return None


def findAxes(conditions: Iterable[SelectorCondition]) -> SelectorAxis | None:
    """Return every axis some conditions read, None if one reads what a cell holds."""
    found = SelectorAxis(0)
    for condition in conditions:
        axes = findConditionAxes(condition)
        if axes is None:
            return None
        found |= axes
    return found


def matchTracks(
    table: Table, area: CellRange, group: SelectorGroup,
) -> list[CellRange] | None:
    """Return each whole row or column a group's conditions select, asked once each.

    None where they read both axes or what a cell holds, or the area holds only part
    of each track, since the answer then differs from cell to cell.
    """
    extent = table.extent
    axes = findAxes(group.conditions)
    if extent is None or group.textSlice is not None or not group.conditions:
        return None
    if axes is SelectorAxis.ROW and (area.startCol, area.endCol) == (
        extent.startCol, extent.endCol
    ):
        line = CellRange(area.startRow, extent.startCol, area.endRow, extent.startCol)
        return [
            CellRange(each.row, None, each.row, None)
            for each in listAddresses(table, line, group, [])
        ]
    if axes is SelectorAxis.COLUMN and (area.startRow, area.endRow) == (
        extent.startRow, extent.endRow
    ):
        line = CellRange(extent.startRow, area.startCol, extent.startRow, area.endCol)
        return [
            CellRange(None, each.col, None, each.col)
            for each in listAddresses(table, line, group, [])
        ]
    return None


def findWholeTracks(
    table: Table, group: SelectorGroup, addresses: list[CellAddress]
) -> list[CellRange]:
    """Return the rows, or else the columns, that addresses chosen by place fill.

    Empty where they fill neither, or where a condition reads what a cell holds, since
    a row that happens to be all numbers is still its cells.
    """
    if findAxes(group.conditions) is None:
        return []
    rows = sorted({each.row for each in addresses})
    if len(addresses) == len(rows) * table.colCount:
        return [CellRange(row, None, row, None) for row in rows]
    columns = sorted({each.col for each in addresses})
    if len(addresses) == len(columns) * table.rowCount:
        return [CellRange(None, column, None, column) for column in columns]
    return []


def matchCells(
    tables: Sequence[tuple[Sheet | None, Table]],
    component: SelectorComponent | None,
    group: SelectorGroup,
) -> list[PartMatch]:
    """Return what a cells component and a group's conditions match in each table."""
    selected = None if component is None else readCellsComponent(component, group)
    exclusions = [] if component is None else [
        found for each in component.exclusions
        if (found := readCellsComponent(SelectorComponent(each), group)) is not None
    ]
    expand = bool(group.conditions or exclusions or group.textSlice)
    matches: list[PartMatch] = []
    misses: list[Message] = []
    for sheet, table in tables:
        extent = table.extent
        if selected is None:
            if extent is None:
                continue
            area: CellRange | CellAddress = extent
        else:
            miss = findCellsMiss(table, selected)
            if miss is not None:
                misses.append(miss)
                continue
            area = selected
        if not expand:
            matches.append(PartMatch(sheet, table, area))
            continue
        assert extent is not None
        bounded = (
            CellRange.fromReferences(area, area) if isinstance(area, CellAddress)
            else area.resolve(extent)
        )
        if not exclusions and not isinstance(area, CellAddress):
            whole = matchTracks(table, bounded, group)
            if whole is not None:
                matches += [PartMatch(sheet, table, each) for each in whole]
                continue
        addresses = listAddresses(table, bounded, group, exclusions)
        if group.textSlice is None and not isinstance(area, CellAddress) and (
            tracks := findWholeTracks(table, group, addresses)
        ):
            matches += [PartMatch(sheet, table, each) for each in tracks]
            continue
        for address in addresses:
            merge = table.mergeFind(address) if table.mergeRanges else None
            if merge is not None and merge.anchor != address:
                continue
            if group.textSlice is None:
                matches.append(PartMatch(sheet, table, address))
                continue
            matches += [
                PartMatch(sheet, table, address, textSlice=each)
                for each in listTextSlices(table, address, group.textSlice)
            ]
    if selected is not None and misses and len(misses) == len(tables):
        if len(misses) == 1:
            raise ReferenceError(misses[0])
        raise ReferenceError(composeRejection(
            f"`{selected}`", f"is outside each of the {len(tables)} tables selected"
        ))
    return matches


def listTextSlices(
    table: Table, address: CellAddress, narrowing: SelectorTextSlice
) -> list[slice]:
    """Return each part of a cell's text a group selects, none for a cell without text.

    A slice reaching past the end of the text is rejected rather than shortened, and
    text the cell does not contain selects nothing.
    """
    cell = table.cells.get(address)
    text = None if cell is None else cell.value
    if not isinstance(text, str):
        return []
    reference = CellReference(address.row, address.col, table=table.reference)
    return findTextSlices(text, narrowing, reference)


def findTextSlices(
    text: str, narrowing: SelectorTextSlice, part: CellReference | DrawableReference
) -> list[slice]:
    """Return each part of one cell's or drawable's text a narrowing selects."""
    if narrowing.text is not None:
        return [
            slice(start, end) for start, end in findTextOccurrences(
                text, narrowing.text, narrowing.ignoreCase
            )
        ]
    assert narrowing.textSlice is not None
    place = f"`{part}{narrowing}`"
    try:
        start, end = resolveTextSlice(narrowing.textSlice, text, place)
    except RichTextError as exc:
        raise SelectionError(exc.message) from exc
    return [slice(start, end)]


def formatTablesPlace(
    owner: Document | Sheet, component: SelectorComponent | None, sheets: list[Sheet]
) -> str:
    """Return where a rejection says tables were looked for: a sheet or the document."""
    if len(sheets) == 1 and (isinstance(owner, Sheet) or (
        component is not None and component.exact
    )):
        return formatQuotedReferenceText(str(SheetReference(sheets[0].name)))
    if component is None or component.pattern in ("", "*"):
        return "this document"
    return "the sheets selected"


def listDocumentFonts(document: Document) -> list[str]:
    """Return each PostScript name a document's styles state, saved or not, sorted."""
    from pybers._persistence.index import ArchiveIndex
    from pybers.style._dependents import listFontNames

    saved = () if document._package is None else listFontNames(
        ArchiveIndex(document._package)
    )
    styles = document.styles
    held = [
        font for font in (
            *(each.properties.font for each in styles.paragraphStyles),
            *(each.properties.font for each in styles.characterStyles),
            *(each.variation.font for each in document._stylesAppliedIterate()
              if each.variation is not None),
        ) if isinstance(font, str)
    ]
    return sorted({*saved, *held}, key=str.casefold)


def matchAtRule(owner: SelectionOwner, group: SelectorGroup) -> list[PartMatch]:
    """Return each named style of one kind, or each font, a group matches, in order.

    Only a document holds named styles and fonts, so a group given to a sheet or a
    table is rejected.
    """
    atRule = group.atRule
    assert atRule is not None
    if not isinstance(owner, Document):
        raise SelectionError(composeRejection(
            f"`{group}`",
            f"selects from a document, not from a {type(owner).__name__.lower()}",
            "Select from the document",
        ))
    component = group.components[0] if group.components else None
    found: list[tuple[str, Any]]
    scheme: SelectorScheme[Any]
    if atRule == fontAtRule:
        kind, scheme = "font", fontScheme
        found = [(each, each) for each in listDocumentFonts(owner)]
        buildReference: Callable[[str], NamedStyleReference | FontReference] = (
            FontReference
        )
    else:
        kind, scheme = str(atRule).replace("-", " "), namedStyleScheme
        styles = (
            owner.styles.paragraphStyles if atRule is NamedStyleKind.PARAGRAPH
            else owner.styles.characterStyles
        )
        found = [(each.name, each) for each in styles]
        buildReference = partial(NamedStyleReference, atRule)
    matched = [
        (name, item) for name, item in found
        if matchName(component, name, scheme.nameMatch)
    ]
    if not matched and component is not None:
        names = list(dict.fromkeys(name for name, _ in found))
        closest = difflib.get_close_matches(component.pattern, names, n=1)
        references = [str(buildReference(each)) for each in names]
        fix = (
            "The closest is "
            f"{formatQuotedReferenceText(str(buildReference(closest[0])))}"
            if closest else listPresent(kind, references)
        )
        validateExactMatch(component, kind, "this document", fix)
    return [
        PartMatch(None, documentPart=buildReference(name))
        for name, item in matched
        if matchConditions(group.conditions, scheme, item, matchNoPseudoClass)
    ]


def findDrawableSheets(owner: SelectionOwner, group: SelectorGroup) -> list[Sheet]:
    """Return the sheets a drawable group reads, rejecting a drawable out of place.

    A drawable follows its sheet's name, or a leading `::` for every sheet.
    """
    components = group.components
    first = next(
        index for index, each in enumerate(components)
        if isDrawablePattern(each.pattern)
    )
    if isinstance(owner, Table):
        raise SelectionError(composeRejection(
            f"`{group}`",
            "selects drawables. A table holds none",
            "Select from its sheet",
        ))
    named = isinstance(owner, Document) and not group.fromRight
    if first != (1 if named else 0):
        cause = (
            "places a drawable where a sheet is named" if named and first == 0
            else "places a drawable after a table, and only a sheet or a group "
            "holds drawables"
        )
        raise SelectionError(composeRejection(
            f"`{group}`", cause,
            "Write the drawable after its sheet, such as `Sheet 1::@shape`, or "
            "`::@shape` for every sheet",
        ))
    if isinstance(owner, Sheet):
        return [owner]
    if not named:
        return list(owner.sheets)
    sheets = selectNamed(owner.sheets, components[0], SelectorNameMatch.EXACT)
    if not sheets:
        validateExactMatch(
            components[0], "sheet", "this document", listPresent(
                "sheet", [str(SheetReference(each.name)) for each in owner.sheets]
            ),
        )
    return sheets


def validateIdentifiers(
    owner: Document | Sheet, group: SelectorGroup, sheets: list[Sheet]
) -> None:
    """Reject an identifier no drawable on the sheets read carries."""
    wanted = [
        each.pattern for each in group.components if each.pattern.startswith(idMarker)
    ]
    present = {
        f"{idMarker}{reference.identifier}"
        for sheet in sheets for reference, _ in sheet.drawablesIterate()
    }
    missing = [each for each in wanted if each not in present]
    if missing:
        component = group.components[0] if isinstance(owner, Document) else None
        raise SelectionError(composeRejection(
            formatQuotedReferenceText(missing[0]),
            f"selects no drawable in {formatTablesPlace(owner, component, sheets)}",
            "Give the identifier of a drawable on that sheet",
        ))


def matchDrawables(owner: SelectionOwner, group: SelectorGroup) -> list[PartMatch]:
    """Return what a group selecting drawables matches, by sheet, back to front."""
    sheets = findDrawableSheets(owner, group)
    assert not isinstance(owner, Table)
    validateIdentifiers(owner, group, sheets)
    first = 0 if group.fromRight or not isinstance(owner, Document) else 1
    matches: list[PartMatch] = []
    for sheet in sheets:
        for drawable in matchSheetDrawables(sheet, group.components[first:], group):
            if isinstance(drawable, Table):
                if group.textSlice is None:
                    matches.append(PartMatch(sheet, drawable))
                continue
            if group.textSlice is None:
                matches.append(PartMatch(sheet, drawable=drawable))
                continue
            text = readDrawableText(drawable)
            if text is None or drawable.identifier is None:
                continue
            reference = DrawableReference(sheet.name, drawable.identifier)
            matches += [
                PartMatch(sheet, textSlice=each, drawable=drawable)
                for each in findTextSlices(text, group.textSlice, reference)
            ]
    return matches


def matchGroup(owner: SelectionOwner, group: SelectorGroup) -> list[PartMatch]:
    """Return what one group matches within an owner, in the owner's order."""
    if group.atRule is not None:
        return matchAtRule(owner, group)
    if any(isDrawablePattern(each.pattern) for each in group.components):
        return matchDrawables(owner, group)
    if group.kindStated is not None:
        raise SelectionError(composeRejection(
            f"`{group}`", "states the kind of a part to create",
            f"Write it as `{replace(group, kindStated=None)}` to select it",
        ))
    placed, depth = setComponents(
        group, positionNames, findPositions(owner), type(owner).__name__.lower()
    )
    if isinstance(owner, Table):
        return matchCells([(owner.sheet, owner)], placed[2], group)
    if isinstance(owner, Sheet):
        sheets = [owner]
    else:
        sheets = selectNamed(owner.sheets, placed[0], SelectorNameMatch.EXACT)
        if not sheets:
            validateExactMatch(
                placed[0], "sheet", "this document", listPresent(
                    "sheet", [str(SheetReference(each.name)) for each in owner.sheets]
                ),
            )
        if depth == 0:
            if group.textSlice is not None:
                raise SelectionError(composeRejection(
                    f"`{group}`",
                    f"narrows text with `{group.textSlice}`, but selects sheets",
                    f"Select cells first, such as `::B4{group.textSlice}`",
                ))
            return [PartMatch(sheet) for sheet in sheets]
    component = placed[1]
    # `*` alone matches what `**` does at one depth: every drawable, tables included.
    if depth == 1 and group.textSlice is None and component is not None and (
        component.pattern in ("", "*")
    ):
        return [
            PartMatch(sheet, each) if isinstance(each, Table)
            else PartMatch(sheet, drawable=each)
            for sheet in sheets
            for each in matchSheetDrawables(sheet, [component], group)
        ]
    tables = [
        (sheet, table) for sheet in sheets
        for table in selectNamed(sheet.tables, placed[1], SelectorNameMatch.CASELESS)
    ]
    if sheets and not tables:
        within = formatTablesPlace(owner, placed[0], sheets)
        validateExactMatch(
            placed[1], "table", within, listPresent("table", [
                str(TableReference(
                    sheet=None if len(sheets) == 1 else SheetReference(sheet.name),
                    name=each.name,
                ))
                for sheet in sheets for each in sheet.tables
            ]),
        )
    if depth == 1:
        if group.textSlice is not None:
            raise SelectionError(composeRejection(
                f"`{group}`",
                f"narrows text with `{group.textSlice}`, but selects tables",
                f"Select cells first, such as `::B4{group.textSlice}`",
            ))
        return [PartMatch(sheet, table) for sheet, table in tables]
    return matchCells(tables, placed[2], group)


def raiseSharedSheetName(
    document: Document, sheets: list[Sheet], remedy: str
) -> NoReturn:
    """Reject a name several sheets carry, giving each one's position, then a remedy."""
    positions = ", ".join(
        str(position) for position, each in enumerate(document.sheets, start=1)
        if any(each is sheet for sheet in sheets)
    )
    raise SelectionError(composeRejection(
        formatQuotedReferenceText(str(SheetReference(sheets[0].name))),
        f"names {len(sheets)} sheets in this document, at positions {positions}",
        remedy,
    ))


def selectParts(owner: SelectionOwner, selector: SelectorLike) -> list[PartMatch]:
    """Return every part a selector matches within an owner, each once, in order.

    Two parts a reference cannot tell apart, on two sheets of one name, are rejected.
    """
    found = toSelector(selector)
    matches: dict[SelectionMatch, PartMatch] = {}
    for group in found.groups:
        for part in matchGroup(owner, group):
            held = matches.setdefault(part.reference, part)
            if held.sheet is not part.sheet and isinstance(owner, Document):
                assert held.sheet is not None and part.sheet is not None
                raiseSharedSheetName(
                    owner, [held.sheet, part.sheet],
                    "Rename one, since a selector reaches a sheet by its name",
                )
    return list(matches.values())


def selectOwnerReferences(
    owner: SelectionOwner, selector: SelectorLike
) -> tuple[SelectionMatch, ...]:
    """Return what a selector matches within an owner, as references."""
    return tuple(part.reference for part in selectParts(owner, selector))


def findSheet(document: Document, name: str | SheetReference | None) -> Sheet:
    """Return the one sheet a reference names, or the only sheet when none is named."""
    if name is None:
        sheets = document.sheets
    else:
        reference = SheetReference.parse(name) if isinstance(name, str) else name
        group = SelectorGroup((SelectorComponent(escapeSelectorName(reference.name)),))
        sheets = [part.sheet for part in matchGroup(document, group)
                  if part.sheet is not None]
    if len(sheets) == 1:
        return sheets[0]
    if name is None and not sheets:
        raise SelectionError(
            composeRejection("This document", "holds no sheet", "Add one first")
        )
    if name is None:
        present = [str(SheetReference(each.name)) for each in document.sheets]
        raise SelectionError(composeRejection(
            "This document",
            f"holds {len(sheets)} sheets",
            f"Name one of them, {formatQuotedChoices(present)}",
        ))
    raiseSharedSheetName(document, sheets, "Reach one by its position instead")


def buildTableGroup(
    owner: Document | Sheet, reference: TableReference
) -> SelectorGroup:
    """Return the one-group selection a table reference makes within an owner.

    A reference naming its sheet, given to a sheet, names that sheet or is rejected.
    """
    name = SelectorComponent(escapeSelectorName(reference.name))
    if isinstance(owner, Sheet):
        if reference.sheet is not None and reference.sheet.name != owner.name:
            wanted = formatQuotedReferenceText(str(reference.sheet))
            raise SelectionError(composeRejection(
                formatQuotedReferenceText(str(reference)),
                f"selects a table on sheet {wanted}, and this is sheet "
                f"{formatQuotedReferenceText(str(SheetReference(owner.name)))}",
                f"Look it up on {wanted} instead",
            ))
        return SelectorGroup((name,))
    if reference.sheet is None:
        return SelectorGroup((SelectorComponent(""), name))
    sheet = SelectorComponent(escapeSelectorName(reference.sheet.name))
    return SelectorGroup((sheet, name))


def findTable(owner: Document | Sheet, name: str | TableReference | None) -> Table:
    """Return the one table a reference names, or the only table when none is named."""
    if name is None:
        depth = 2 if isinstance(owner, Document) else 1
        group = SelectorGroup(tuple(SelectorComponent("") for _ in range(depth)))
    else:
        reference = TableReference.parse(name) if isinstance(name, str) else name
        group = buildTableGroup(owner, reference)
    found = [part for part in matchGroup(owner, group) if part.table is not None]
    if len(found) == 1 and found[0].table is not None:
        return found[0].table
    qualified = [
        str(TableReference(name=part.table.name)) if isinstance(owner, Sheet)
        else str(part.reference)
        for part in found if part.table is not None
    ]
    within = (
        "This document" if isinstance(owner, Document)
        else formatQuotedReferenceText(str(SheetReference(owner.name)))
    )
    if name is None:
        if not found:
            raise SelectionError(
                composeRejection(within, "holds no table", "Add one first")
            )
        raise SelectionError(composeRejection(
            within,
            f"holds {len(found)} tables",
            f"Name one of them, {formatQuotedChoices(qualified)}",
        ))
    raise SelectionError(composeRejection(
        formatQuotedReferenceText(str(name)), "selects a table on more than one sheet",
        f"Name its sheet as well, as {formatQuotedChoices(qualified)} do",
    ))


def findDrawable(sheet: Sheet, reference: str | DrawableReference) -> DrawableOther:
    """Return the one drawable other than a table that a reference selects."""
    if isinstance(reference, DrawableReference):
        if reference.sheetName != sheet.name:
            raise SelectionError(composeRejection(
                formatQuotedReferenceText(str(reference)),
                f"is on a sheet other than "
                f"{formatQuotedReferenceText(str(SheetReference(sheet.name)))}",
                "Look it up on its own sheet",
            ))
        written = f"{idMarker}{reference.identifier}"
    else:
        written = reference
    found = selectParts(sheet, written)
    if len(found) == 1 and found[0].drawable is not None and (
        found[0].textSlice is None
    ):
        return found[0].drawable
    raise SelectionError(composeRejection(
        formatQuotedReferenceText(str(reference)),
        f"selects {formatMatches([each.reference for each in found])}. A lookup "
        "returns only one drawable",
        "Select one drawable, such as `#907404`",
    ))


def findPartKind(part: PartMatch) -> str:
    """Return the kind of part a match is, as a skipped part words it."""
    if part.textSlice is not None:
        return "slice of text"
    if part.documentPart is not None:
        return (
            "font" if isinstance(part.documentPart, FontReference) else "named style"
        )
    if part.drawable is not None:
        return "drawable"
    if part.table is None:
        return "sheet"
    if part.cells is None:
        return "table"
    return "cell" if isinstance(part.cells, CellAddress) else "range of cells"


def findCellTargets(
    document: Document, selector: SelectorLike, slicesSkipped: bool = True
) -> tuple[list[tuple[Table, CellAddress]], list[PartSkip]]:
    """Return each cell a write to whole cells reaches, once, and each part it skips.

    A range represents each cell it covers. A merge represents its anchor. A slice of
    a cell's text is skipped, so a value never replaces the cell's whole text.
    """
    targets: dict[tuple[int, CellAddress], tuple[Table, CellAddress]] = {}
    skipped: list[PartSkip] = []
    for part in selectParts(document, selector):
        table, cells = part.table, part.cells
        if part.textSlice is not None:
            if not slicesSkipped:
                continue
            skipped.append(PartSkip(
                str(part.reference), "is a slice of a cell's text, not a cell"
            ))
            continue
        if table is None or cells is None:
            skipped.append(PartSkip(
                str(part.reference), f"is a {findPartKind(part)}, not a cell"
            ))
            continue
        addresses = (
            [cells] if isinstance(cells, CellAddress)
            else [] if table.extent is None
            else [each for each in cells.resolve(table.extent)
                  if table.isAddressable(each)]
        )
        for address in addresses:
            targets.setdefault((id(table), address), (table, address))
    return list(targets.values()), skipped


def findTextTargets(
    document: Document, selector: SelectorLike
) -> tuple[list[tuple[Table, CellAddress, slice | None]], list[PartSkip]]:
    """Return each cell or slice of text a write to text reaches, and each part skipped.

    A cell or a range represents the whole text of each cell it covers, and a merge
    represents its anchor's. A slice is its own target.
    """
    targets: dict[tuple[int, CellAddress, int, int], tuple[
        Table, CellAddress, slice | None
    ]] = {}
    cells, skipped = findCellTargets(document, selector, slicesSkipped=False)
    for part in selectParts(document, selector):
        if part.textSlice is not None and part.table is not None and isinstance(
            part.cells, CellAddress
        ):
            textSlice = part.textSlice
            key = (id(part.table), part.cells, textSlice.start, textSlice.stop)
            targets.setdefault(key, (part.table, part.cells, part.textSlice))
    for table, address in cells:
        targets.setdefault((id(table), address, -1, -1), (table, address, None))
    return list(targets.values()), skipped


def findBlockTarget(
    document: Document, selector: SelectorLike, action: str
) -> tuple[Table, CellRange]:
    """Return the one bounded block of one table a selector selects, or raise.

    Rejected before anything is written, listing what the selector matched.
    """
    parts = selectParts(document, selector)
    if len(parts) != 1 or parts[0].table is None or parts[0].cells is None or (
        parts[0].textSlice is not None
    ):
        raise SelectionError(composeRejection(
            f"`{selector}`",
            f"matches {formatMatches([part.reference for part in parts])}. A {action} "
            "applies to only one block of cells",
            "Select one block, such as `Q3::B2:D9`",
            nothingWritten,
        ))
    table, cells = parts[0].table, parts[0].cells
    block = (
        CellRange.fromReferences(cells, cells) if isinstance(cells, CellAddress)
        else cells
    )
    return table, resolveBoundedRange(table, block, action)


def findExtendTarget(
    document: Document, selector: SelectorLike
) -> tuple[Table, CellAddress]:
    """Return the one table and address a write growing its table writes.

    The selector selects one cell in one table, which may lie past the table's end.
    """
    found = toSelector(selector)
    group = found.groups[0]
    if group.atRule is not None:
        raise SelectionError(composeRejection(
            f"`{found}`",
            "selects no cell",
            "Select one cell, such as `Sheet 1::Table 1::B30`",
            nothingWritten,
        ))
    placed, depth = setComponents(
        group, positionNames, len(positionNames), "document"
    )
    component = placed[2]
    address = (
        None if len(found.groups) != 1 or group.conditions or depth != 2
        or component is None or component.exclusions or group.textSlice
        else readCellsComponent(component, group)
    )
    if not isinstance(address, CellAddress):
        raise SelectionError(composeRejection(
            f"`{found}`",
            "selects more than one cell",
            "Select one cell, such as `Sheet 1::Table 1::B30`",
            nothingWritten,
        ))
    tables = matchGroup(document, SelectorGroup(
        tuple(SelectorComponent("") if each is None else each for each in placed[:2])
    ))
    table = tables[0].table if len(tables) == 1 else None
    if table is None:
        matched = formatMatches([each.reference for each in tables])
        raise SelectionError(composeRejection(
            f"`{found}`",
            f"matches {matched}. Only one table can grow to hold a cell",
            "Select one table",
            nothingWritten,
        ))
    if not table.isAddressable(address):
        miss = findCellsMiss(table, address)
        assert miss is not None
        raise ReferenceError(miss)
    return table, address


__all__ = [
    "PartMatch",
    "findDrawable",
    "SelectionMatch",
    "SelectionOwner",
    "formatMatches",
    "findCellTargets",
    "findTextTargets",
    "findExtendTarget",
    "findPartKind",
    "findSheet",
    "findTable",
    "selectParts",
    "selectOwnerReferences",
]
