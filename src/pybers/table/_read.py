# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
One table out of its archives and into the model: tiles, rows and cell records.

Three traps the documents established, all of which produce a plausible wrong
answer rather than an error, and all of which are handled here rather than left
to a caller:

- **The tile LIST is authoritative, never archive order.** Tile archive
  identifiers are demonstrably not in row order, so iterating archives as found
  scrambles a large table in silence.
- **`tile_row_index` is local to its tile.** A document row is
  `tileid * tile_size + tile_row_index`. Reading it as a document row gives eight
  different rows on an eight-tile table and raises nothing.
- **Strings are pooled.** A text cell holds a key into the table's STRING data
  list rather than the text, so a decode stopping at the record returns an integer
  that looks like a perfectly good number.

Private. The table feature offers `Table` and `Cell`, not the walk that builds one.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import cast

from .._generated import TSKArchives_pb2 as tsk
from .._generated import TSPMessages_pb2 as tsp
from .._generated import TSTArchives_pb2 as tst
from .._persistence import CellDecodeError
from .._persistence.cells import (
    CellRecord,
    cellStyleSlot,
    conditionalSlot,
    currencyFormatSlot,
    findSlotValue,
    paragraphStyleSlot,
)
from .._persistence.index import (
    ArchiveIndex,
    findRoot,
    readDataList,
    readUuidValue,
    stringListType,
)
from .._persistence.rows import readStoredTiles
from ..absence import UNCHANGED
from ..addressing import CellRange
from ..addressing.reference import CellAddress, originOffset
from ..color.colors import findShortestDecimal
from ..currency import CurrencyAmount
from ..drawable._read import readDrawableStyle
from ..drawable.drawables import DrawableType, findOfferedStyle
from ..errors import ReadError, composeFault, composeReadRejection
from ..format._controls import readControls
from ..format._read import currencyFormatType, readRecordControl, readRecordFormat
from ..format.controls import CellControl
from ..formula._read import readFormula, readFormulaTable, resolveFormula
from ..formula.nodes import Formula
from ..richtext._read import readRichTexts, readRichTextTable
from ..richtext.tree import RichText
from ..style._read import readCellParagraphStyles, readCellStyles
from ..style.cells import CellStyle
from ..style.typography import ParagraphStyleApplied
from ._borders import readTableBorders
from ._cellstyles import readOwnCellStyles, readSectionVariations
from ._filters import readTableFilter
from ._tablestyle import readTableStyle
from .cell import Cell
from .cells import Table
from .headers import TableHeaders
from .kinds import CellKind, CellPresentation, CellStorage, emptyStorage
from .merges import MergeRange
from .placement import TablePlacement
from .tracks import TrackVisibility, hidingOrder
from .values import CellValue

# Record type bytes whose value is a four-byte key into a pooled list, not the value.
stringTypeByte: int = 3
richTextTypeByte: int = 9
currencyTypeByte: int = 10

# The kind each measured type byte stores. Type 8 is a failed formula, which holds no
# value, so its formula key sits where a result would. See findings-01-values.md.
storedKinds: frozendict[int, CellKind] = frozendict({
    0: CellKind.EMPTY,
    2: CellKind.NUMBER,
    3: CellKind.TEXT,
    5: CellKind.DATE_TIME,
    6: CellKind.BOOLEAN,
    7: CellKind.DURATION,
    8: CellKind.ERROR,
    9: CellKind.RICH_TEXT,
    10: CellKind.CURRENCY,
})


def readStringTable(index: ArchiveIndex, dataStore: tst.DataStore) -> dict[int, str]:
    """Return the table's pooled strings, keyed as the cell records address them."""
    if not dataStore.HasField("stringTable"):
        return {}
    entries = readDataList(index, dataStore.stringTable, stringListType)
    return {key: entry.string for key, entry in entries.items()}


def readFormatTypes(index: ArchiveIndex, dataStore: tst.DataStore) -> dict[int, int]:
    """Return each format entry's `format_type`, keyed as the records name it."""
    if not dataStore.format_table.identifier:
        return {}
    dataList = index.resolve(dataStore.format_table, tst.TableDataList)
    return {
        int(entry.key): int(entry.format.format_type)
        for entry in dataList.entries if entry.HasField("format")
    }


# The custom format type a Currency token gives; its code is in the document's list.
customCurrencyFormatType: int = 274


def readCustomCurrencyCodes(index: ArchiveIndex) -> dict[tuple[int, int], str]:
    """Return each custom format's currency code, keyed by its UUID's two halves."""
    reference = findRoot(index).super.custom_format_list
    if not reference.identifier:
        return {}
    formats = index.resolve(reference, tsk.CustomFormatListArchive)
    return {
        (uuid.lower, uuid.upper): custom.default_format.currency_code
        for uuid, custom in zip(formats.uuids, formats.custom_formats, strict=True)
        if custom.default_format.currency_code
    }


def readCurrencyCodes(index: ArchiveIndex, dataStore: tst.DataStore) -> dict[int, str]:
    """Return the currency code of each format entry that specifies one, by its key.

    A Currency format holds its code itself, and a custom format holding a Currency
    token holds it in the document's custom format list, as findings-11 records.
    """
    if not dataStore.format_table.identifier:
        return {}
    dataList = index.resolve(dataStore.format_table, tst.TableDataList)
    codes: dict[int, str] = {}
    custom: dict[tuple[int, int], str] | None = None
    for entry in dataList.entries:
        found = entry.format
        if found.format_type == currencyFormatType and found.currency_code:
            codes[int(entry.key)] = found.currency_code
        elif found.format_type == customCurrencyFormatType:
            if custom is None:
                custom = readCustomCurrencyCodes(index)
            code = custom.get((found.custom_uid.lower, found.custom_uid.upper))
            if code:
                codes[int(entry.key)] = code
    return codes


def readCellValue(
    record: CellRecord,
    strings: dict[int, str],
    richText: dict[int, str],
    currencyCodes: dict[int, str],
) -> CellValue:
    """Return a cell's value, a currency amount carrying the code its format holds.

    A currency record whose format specifies no code it can follow keeps its `Decimal`,
    carried through rather than given a currency it may not have.
    """
    value = resolveValue(record, strings, richText)
    if record.typeByte == currencyTypeByte and isinstance(value, Decimal):
        key = findSlotValue(record, currencyFormatSlot)
        code = None if key is None else currencyCodes.get(key)
        if code is not None:
            return CurrencyAmount(value, code)
    return value


def readRecordStorage(
    record: CellRecord, formatTypes: dict[int, int], controls: dict[int, CellControl],
    cellStyles: Mapping[int, CellStyle],
    paragraphStyles: Mapping[int, ParagraphStyleApplied],
    richTexts: Mapping[int, RichText],
) -> CellStorage:
    """Return a record's stored data beyond its value.

    A rich cell's paragraph styles belong to its rich text. Its record's paragraph slot
    repeats the first paragraph's style (findings-04-text.md), so it is ignored.
    """
    kind = storedKinds.get(record.typeByte, CellKind.UNKNOWN)
    presentation = CellPresentation(
        format=readRecordFormat(record, formatTypes),
        control=readRecordControl(record, controls),
    )
    unrecognized = record.typeByte if kind is CellKind.UNKNOWN else None
    styleKey = findSlotValue(record, cellStyleSlot)
    cellStyle = None if styleKey is None else cellStyles[styleKey]
    if kind is CellKind.RICH_TEXT and isinstance(record.value, int):
        return CellStorage(
            kind, presentation, unrecognized, cellStyle, None,
            richTexts.get(record.value),
        )
    paragraphKey = findSlotValue(record, paragraphStyleSlot)
    paragraphStyle = None if paragraphKey is None else paragraphStyles[paragraphKey]
    return CellStorage(kind, presentation, unrecognized, cellStyle, paragraphStyle)


def readMerges(model: tst.TableModelArchive) -> list[MergeRange]:
    """Return the table's merges, read from the merge store.

    Merges are stored as FORMULAS, which is not guessable: each merge is a
    complete `TSCE.FormulaArchive` whose colon tract carries the range, so this
    reads `merge_owner.formula_store` rather than inferring anything from the
    grid. See findings-03-structure.md.

    Matched by the presence of a colon tract rather than by node type, because
    the tract is the thing being read and asking for it directly cannot drift
    from an enum value.
    """
    if not model.HasField("merge_owner"):
        return []

    merges: list[MergeRange] = []
    for pair in model.merge_owner.formula_store.formulas:
        for node in pair.formula.AST_node_array.AST_node:
            if not node.HasField("AST_colon_tract"):
                continue
            tract = node.AST_colon_tract
            if not tract.absolute_column or not tract.absolute_row:
                continue
            column, row = tract.absolute_column[0], tract.absolute_row[0]
            # `range_end` is omitted for a single row or column rather than
            # repeating the beginning, so its absence means a span of one.
            lastColumn = (
                column.range_end if column.HasField("range_end") else column.range_begin
            )
            lastRow = row.range_end if row.HasField("range_end") else row.range_begin
            merges.append(
                MergeRange(
                    CellRange(
                        row.range_begin + originOffset,
                        column.range_begin + originOffset,
                        lastRow + originOffset,
                        lastColumn + originOffset,
                    )
                )
            )
    return merges


def readTrackIdentities(
    index: ArchiveIndex, model: tst.TableModelArchive
) -> tuple[list[int], list[int]]:
    """Return each row's and column's identity, in the table's own order.

    `*_uid_for_index` is a permutation into the sorted list, so reading that list
    positionally selects the wrong track. See findings-03-structure.md.
    """
    uids = index.resolve(model.base_column_row_uids, tst.ColumnRowUIDMapArchive)
    rows = [readUuidValue(uids.sorted_row_uids[at]) for at in uids.row_uid_for_index]
    columns = [
        readUuidValue(uids.sorted_column_uids[at])
        for at in uids.column_uid_for_index
    ]
    return rows, columns


def readConditionFormulas(
    index: ArchiveIndex, dataStore: tst.DataStore
) -> dict[int, tuple[Formula, ...]]:
    """Return each highlighting rule set's conditions, keyed as records name them.

    One condition per rule, hosted on the cell the rule colors, which is what lets
    a move rewrite them exactly as it rewrites a formula.
    """
    if not dataStore.HasField("conditionalstyletable"):
        return {}
    dataList = index.resolve(dataStore.conditionalstyletable, tst.TableDataList)
    return {
        int(entry.key): tuple(
            readFormula(rule.predicate.formula)
            for rule in index.resolve(
                entry.reference, tst.ConditionalStyleSetArchive
            ).rules.rule
        )
        for entry in dataList.entries
    }


def readTrackSizes(
    index: ArchiveIndex, buckets: Iterable[tsp.Reference], identities: list[int]
) -> dict[int, Decimal]:
    """Return each sized track's height or width keyed by the track's identity.

    A track storing 0 takes its table's default, so it is omitted.
    """
    return {
        identities[header.index]: findShortestDecimal(header.size)
        for bucket in buckets
        for header in index.resolve(bucket, tst.HeaderStorageBucket).headers
        if header.size > 0 and header.index < len(identities)
    }


def readHiddenTracks(
    index: ArchiveIndex, model: tst.TableModelArchive
) -> tuple[
    dict[int, tuple[TrackVisibility, ...]], dict[int, tuple[TrackVisibility, ...]]
]:
    """Return what hides each hidden row by its identity, then each hidden column."""
    hidden: list[dict[int, tuple[TrackVisibility, ...]]] = []
    for name in ("row_hidden_state_extent", "column_hidden_state_extent"):
        found: dict[int, set[TrackVisibility]] = {}
        for states in model.hidden_states_owner.hidden_states:
            extent: tst.HiddenStateExtentArchive = getattr(states, name)
            for state in extent.base_hidden_states:
                track = readUuidValue(state.row_or_column_uid)
                found.setdefault(track, set()).update(
                    each for each, stated in (
                        (TrackVisibility.COLLAPSE, state.user_hidden),
                        (TrackVisibility.FILTER, state.filtered),
                        (TrackVisibility.PIVOT, state.pivot_hidden),
                    ) if stated
                )
            for row in readCollapsedRows(index, model, extent):
                found.setdefault(row, set()).add(TrackVisibility.CATEGORY)
        hidden.append({
            track: tuple(each for each in hidingOrder if each in stated)
            for track, stated in found.items() if stated
        })
    rows, columns = hidden
    return rows, columns


def readCollapsedRows(
    index: ArchiveIndex, model: tst.TableModelArchive,
    extent: tst.HiddenStateExtentArchive,
) -> set[int]:
    """Return the identity of each row in a category a person collapsed.

    Numbers records the collapsed group and marks none of its rows. A pivot's groups
    hold no rows of its own table, so a collapsed one gives none.
    """
    collapsed = {readUuidValue(each) for each in extent.collapsed_group_uids}
    if not collapsed or not model.HasField("category_owner"):
        return set()
    rows: set[int] = set()
    owner = index.resolve(model.category_owner, tst.CategoryOwnerRefArchive)
    for reference in owner.group_by:
        groupBy = index.resolve(reference, tst.GroupByArchive)
        if not groupBy.is_enabled:
            continue
        identities = [readUuidValue(each) for each in groupBy.row_uid_lookup.uuids]
        root = groupBy.group_node_root
        if groupBy.HasField("group_node_root_ref"):
            root = index.resolve(
                groupBy.group_node_root_ref, tst.GroupByArchive.GroupNodeArchive
            )
        pending = [(root, False)]
        while pending:
            group, within = pending.pop()
            within = within or readUuidValue(group.group_uid) in collapsed
            if within:
                rows.update(
                    identities[position]
                    for entry in group.row_lookup_uids.entries
                    for position in range(
                        entry.range_begin,
                        (entry.range_end if entry.HasField("range_end")
                         else entry.range_begin) + 1,
                    )
                )
            members = [*group.child, *(
                index.resolve(each, tst.GroupByArchive.GroupNodeArchive)
                for each in group.child_ref
            )]
            pending += [(each, within) for each in members]
    return rows


@dataclass(frozen=True, slots=True)
class TableTracks:
    """A table's rows and columns as its file holds them, in order, and its place."""

    rowIdentities: list[int]
    columnIdentities: list[int]
    headers: TableHeaders
    placement: TablePlacement


def readTableTracks(
    index: ArchiveIndex, tableInfo: tst.TableInfoArchive, zIndex: int
) -> TableTracks:
    """Read which rows and columns a table holds, their sizes and what hides each."""
    model = index.resolve(tableInfo.tableModel, tst.TableModelArchive)
    dataStore = model.base_data_store
    rowIdentities, columnIdentities = readTrackIdentities(index, model)
    return TableTracks(
        rowIdentities, columnIdentities,
        TableHeaders(
            model.number_of_header_rows,
            model.number_of_header_columns,
            model.number_of_footer_rows,
        ),
        TablePlacement(
            findOfferedStyle(
                DrawableType.TABLE, readDrawableStyle(tableInfo.super, zIndex)
            ),
            readTrackSizes(index, dataStore.rowHeaders.buckets, rowIdentities),
            readTrackSizes(index, [dataStore.columnHeaders], columnIdentities),
            findShortestDecimal(model.default_row_height),
            findShortestDecimal(model.default_column_width),
            *readHiddenTracks(index, model),
        ),
    )


def readTable(
    index: ArchiveIndex,
    tableInfo: tst.TableInfoArchive,
    source: Path | None,
    identifier: str,
    paragraphStylesRead: dict[int, ParagraphStyleApplied],
    zIndex: int,
) -> Table:
    """Build one `Table` from its `TST.TableInfoArchive`, at `zIndex` in the order.

    `paragraphStylesRead` is shared across a document's tables, so cells reaching one
    paragraph style archive share one object.
    """
    model = index.resolve(tableInfo.tableModel, tst.TableModelArchive)
    dataStore = model.base_data_store
    strings = readStringTable(index, dataStore)
    read = paragraphStylesRead
    richText = readRichTextTable(index, dataStore)
    stored = readRichTexts(index, dataStore, read, {})
    formulas = readFormulaTable(index, dataStore)
    conditions = readConditionFormulas(index, dataStore)
    tracks = readTableTracks(index, tableInfo, zIndex)
    rowIdentities, columnIdentities = tracks.rowIdentities, tracks.columnIdentities

    # The grid size is declared by the table, never inferred from which cells hold
    # something. Seven of the documents' tables declare more rows or columns than
    # their populated cells reach, so an inferred size is silently short.
    table = Table(
        name=model.table_name,
        rowCount=model.number_of_rows,
        colCount=model.number_of_columns,
        mergeRanges=readMerges(model),
        identifier=identifier,
        _rowIdentities=rowIdentities,
        _columnIdentities=columnIdentities,
        _headers=tracks.headers,
        _borders=readTableBorders(index, model, rowIdentities, columnIdentities),
        _tableStyle=readTableStyle(index, model, read),
        _placement=tracks.placement,
        _filter=readTableFilter(index, model),
    )
    paragraphStyles = readCellParagraphStyles(index, dataStore, read)
    formatTypes = readFormatTypes(index, dataStore)
    currencyCodes = readCurrencyCodes(index, dataStore)
    controls = readControls(index, dataStore)
    ownStyles = readOwnCellStyles(
        readCellStyles(index, dataStore), readSectionVariations(index, model)
    )
    for reference, record in iterateCellRecords(index, model, source):
        # A merge imported from Excel keeps a style-only record at every covered
        # position, and the model has no cell there to hold one. The archive
        # carries it through untouched, so nothing is lost.
        if not table.isAddressable(reference):
            continue
        cell = table.cell(reference)
        value = readCellValue(record, strings, richText, currencyCodes)
        setCellStorage(
            cell, record, value, formatTypes, controls,
            ownStyles[table.headers.sectionFind(reference, table.rowCount)],
            paragraphStyles, stored,
        )
        cell._value = value
        # Each cell is given its own Formula even where the archive is shared, so
        # an edit to one cannot reach another. Frozen, so sharing would be safe
        # anyway; built per cell so that neither guarantee depends on the other.
        cell.formula = cell._storedFormula = resolveFormula(record, formulas)
        cell._origin = reference
        table._storedCellCount += 1
        key = findSlotValue(record, conditionalSlot)
        if key is not None:
            cell._conditions = conditions.get(key, ())
    # A position holding a border and no record is a cell too, as `64d` shows.
    rows = {identity: at for at, identity in enumerate(rowIdentities, 1)}
    columns = {identity: at for at, identity in enumerate(columnIdentities, 1)}
    for rowIdentity, columnIdentity, _ in table._borders.edges:
        address = CellAddress(rows[rowIdentity], columns[columnIdentity])
        if table.isAddressable(address):
            table.cell(address)
    return table


def iterateCellRecords(
    index: ArchiveIndex, model: tst.TableModelArchive, source: Path | None
) -> Iterator[tuple[CellAddress, CellRecord]]:
    """Yield every record a table stores, with the cell it belongs to."""
    for stored in readStoredTiles(index, model.base_data_store):
        try:
            records = stored.records
        except CellDecodeError as exc:
            # By identifier, never by name, so a check report stays publishable.
            raise ReadError(composeReadRejection(
                source or "An unsaved document", f"holds a cell record pybers cannot "
                f"decode, in table {model.table_id}, row {stored.row + originOffset}",
            )) from exc
        for record in records:
            yield (
                CellAddress(stored.row + originOffset, record.column + originOffset),
                record,
            )


def setCellStorage(
    cell: Cell, record: CellRecord, value: CellValue, formatTypes: dict[int, int],
    controls: dict[int, CellControl], cellStyles: Mapping[int, CellStyle],
    paragraphStyles: Mapping[int, ParagraphStyleApplied],
    richTexts: Mapping[int, RichText],
) -> None:
    """Give a cell what its record stores and the value that record holds."""
    cell._stored = readRecordStorage(
        record, formatTypes, controls, cellStyles, paragraphStyles, richTexts
    )
    cell._storedValue = value
    cell._formatAsked, cell._controlAsked = None, UNCHANGED
    cell._cellStyleAsked = cell._paragraphStyleAsked = UNCHANGED
    cell._richTextAsked = UNCHANGED


def updateCellStorage(
    index: ArchiveIndex, tableInfo: tst.TableInfoArchive, table: Table, source: Path,
    paragraphStylesRead: dict[int, ParagraphStyleApplied],
) -> None:
    """Describe every cell of a saved table by the record the save left it.

    A cell the save left no record for is empty, as a cell never stored is.
    """
    model = index.resolve(tableInfo.tableModel, tst.TableModelArchive)
    dataStore = model.base_data_store
    strings = readStringTable(index, dataStore)
    richText = readRichTextTable(index, dataStore)
    stored = readRichTexts(index, dataStore, paragraphStylesRead, {})
    formatTypes = readFormatTypes(index, dataStore)
    currencyCodes = readCurrencyCodes(index, dataStore)
    controls = readControls(index, dataStore)
    ownStyles = readOwnCellStyles(
        readCellStyles(index, dataStore), readSectionVariations(index, model)
    )
    paragraphStyles = readCellParagraphStyles(index, dataStore, paragraphStylesRead)
    described: set[CellAddress] = set()
    for reference, record in iterateCellRecords(index, model, source):
        cell = table.cells.get(reference)
        if cell is None:
            continue
        value = readCellValue(record, strings, richText, currencyCodes)
        setCellStorage(
            cell, record, value, formatTypes, controls,
            ownStyles[table.headers.sectionFind(reference, table.rowCount)],
            paragraphStyles, stored,
        )
        described.add(reference)
    for reference, cell in table.cells.items():
        if reference not in described:
            cell._stored, cell._storedValue = emptyStorage, None
            cell._formatAsked, cell._controlAsked = None, UNCHANGED
            cell._cellStyleAsked = cell._paragraphStyleAsked = UNCHANGED
            cell._richTextAsked = UNCHANGED


def resolveValue(
    record: CellRecord, strings: dict[int, str], richText: dict[int, str]
) -> CellValue:
    """Return a cell's value, following a pooled key when the record holds one.

    `CellRecord.value` is deliberately `object`, because the decoder returns a
    Decimal for one type byte and an integer key for another. The invariant that a
    key-bearing type really did decode to an integer is checked here rather than
    assumed: a decoder that stopped returning one would otherwise index the pool
    with something else and hand back None, which reads as an empty cell.
    """
    if record.typeByte in (stringTypeByte, richTextTypeByte):
        key = record.value
        if not isinstance(key, int):
            raise ReadError(composeFault(
                f"A type {record.typeByte} cell", "holds a key into a pooled list, "
                f"and this one decoded as {type(key).__name__}",
            ))
        pool = strings if record.typeByte == stringTypeByte else richText
        return pool.get(key)
    # Everything the decoder returns beyond a pooled key is already a CellValue:
    # a Decimal, a datetime, a timedelta, a bool, or None for a type it does not
    # recognize. The two key-bearing types are the only integers, and both are
    # resolved above.
    return cast(CellValue, record.value)
