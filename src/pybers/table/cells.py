# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A table's grid, the cells in it, and the merges across it.

Addressing lives in `pybers.addressing`. Nothing
here takes a bare row and column pair: a cell is selected by an address, or by `row=`
and `col=` spelled out, so the two axes cannot be passed in the wrong order.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, override

from pybers.absence import MIXED
from pybers.addressing.identity import parseTableIdentity
from pybers.addressing.ranges import CellRange, CellRangeLike, toCellRanges
from pybers.addressing.reference import (
    CellAddress,
    CellReference,
    CellReferenceLike,
    SheetReference,
    TableReference,
    TextSliceReference,
    firstColumn,
    firstRow,
    toCellReference,
    toCellReferenceNamed,
)
from pybers.addressing.text import ReferenceError
from pybers.dimensions import Dimensions, DimensionsContext
from pybers.drawable.drawables import DrawableStyle
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.formula.relocation import FormulaReferenceRelocation
from pybers.style.cells import CellStyle
from pybers.style.fills import Fill
from pybers.style.strokes import Stroke
from pybers.style.typography import (
    CharacterStyle,
    ParagraphStyle,
    ParagraphStyleApplied,
    findAppliedNamed,
)
from pybers.table.borders import (
    CellBorders,
    CellBorderSide,
    TableBorders,
)
from pybers.table.bordersdraw import findCellBordersByPosition, findComputedLine
from pybers.table.bounds import findCellsMiss, validateRangeInside
from pybers.table.cell import Cell
from pybers.table.copy import copyCells
from pybers.table.dimensions import measureTable
from pybers.table.fill import CellValueFill, fillCells
from pybers.table.headers import TableHeaders, validateHeadersFit
from pybers.table.merges import MergeRange, addMerge
from pybers.table.placement import TablePlacement, findRangeStyle
from pybers.table.protection import TableReliance, listUnsupported
from pybers.table.relocation import moveCells
from pybers.table.rows import TableRows
from pybers.table.structure import (
    buildGridEdit,
    buildTrackIdentities,
    updateGrid,
)
from pybers.table.tablestyle import (
    TableBand,
    TableLine,
    TableStyle,
    TableStyleChange,
    TableStyleError,
    buildTableStyle,
    findComputedCellStyle,
    findComputedCharacterStyle,
    findComputedFill,
    findComputedParagraphStyle,
    resetTableStyle,
    sectionFields,
)
from pybers.table.tracks import (
    TrackStyle,
    findTrackStyle,
    findTrackStyleComputed,
    findTrackStyles,
)

if TYPE_CHECKING:
    # Guarded because `sheet` imports this module, and the link back is a type
    # reference rather than anything this module calls.
    from pybers.document.sheets import Document, Sheet
    from pybers.selection.matching import SelectionMatch
    from pybers.selection.selector import SelectorLike

@dataclass(slots=True)
class Table:
    """A single table on a sheet, a sparse grid of cells plus its merges.

    `identifier` is what a formula in another table names this one by, and it lives
    in the calculation engine rather than on the table, which is why a table a script
    constructs has none until a document gives it one.
    """

    name: str
    rowCount: int = 0
    colCount: int = 0
    # The feature's own store; a caller reads `cells`, which rejects a write.
    _cells: dict[CellAddress, Cell] = field(default_factory=dict)
    mergeRanges: list[MergeRange] = field(default_factory=list)
    identifier: str = ""
    # The archive this table was read from or saved as, and None until it has one.
    _identifier: int | None = field(
        default=None, repr=False, compare=False, kw_only=True
    )
    # The document this belongs to, so a formula reaching another table can be written
    # as the text Numbers shows without the caller supplying the names. Excluded from
    # equality and `repr`, the same as `Cell.table`.
    document: Document | None = field(
        default=None, repr=False, compare=False, kw_only=True
    )
    # Each row's and column's identity, in order, which Numbers keys hidden state by
    # and a broken reference records. Fresh for a table built rather than read.
    _rowIdentities: list[int] = field(
        default_factory=list, repr=False, compare=False, kw_only=True
    )
    _columnIdentities: list[int] = field(
        default_factory=list, repr=False, compare=False, kw_only=True
    )
    _headers: TableHeaders = field(default_factory=TableHeaders, kw_only=True)
    # What relies on its rows and columns, and the charts drawing it.
    _reliances: tuple[TableReliance, ...] = field(
        default=(), repr=False, compare=False, kw_only=True
    )
    _chartIdentifiers: frozenset[int] = field(
        default=frozenset(), repr=False, compare=False, kw_only=True
    )

    # Every stroke stored on a side of a cell, keyed by row and column identity.
    _borders: TableBorders = field(
        default_factory=TableBorders, repr=False, compare=False, kw_only=True
    )
    _tableStyle: TableStyle = field(default=resetTableStyle, kw_only=True)
    _placement: TablePlacement = field(
        default_factory=TablePlacement, repr=False, compare=False, kw_only=True
    )

    def __post_init__(self) -> None:
        """Identify every track that arrived without identities, and judge its own."""
        if self.identifier:
            parseTableIdentity(self.identifier)
        if not self._rowIdentities:
            self._rowIdentities = buildTrackIdentities(self.rowCount)
        if not self._columnIdentities:
            self._columnIdentities = buildTrackIdentities(self.colCount)

    @override
    def __eq__(self, other: object) -> bool:
        """Compare every field equality covers, each cell's borders and track's style.

        Both are kept by track identity, which a table read from its JSON form does not
        share, so they compare by position.
        """
        if not isinstance(other, Table):
            return NotImplemented
        return all(
            getattr(self, each.name) == getattr(other, each.name)
            for each in fields(self) if each.compare
        ) and findTrackStyles(self) == findTrackStyles(other) and (
            findCellBordersByPosition(self) == findCellBordersByPosition(other)
        )

    def _cellStyleInheritedFind(self, address: CellAddress) -> CellStyle:
        """Return the cell style a cell at `address` inherits from its section."""
        section = self._headers.sectionFind(address, self.rowCount)
        style: CellStyle = getattr(self._tableStyle, sectionFields[section].cellStyle)
        return style

    def cellParagraphStyleInheritedFind(
        self, address: CellReferenceLike
    ) -> ParagraphStyleApplied:
        """Return the paragraph style a cell follows from its table section."""
        where = self._addressResolve(address)
        section = self._headers.sectionFind(where, self.rowCount)
        applied: ParagraphStyleApplied = getattr(
            self._tableStyle, sectionFields[section].paragraphStyle
        )
        return applied

    @property
    def drawableStyle(self) -> DrawableStyle:
        """Return its place, locks, order and size, `AUTO` high if a row fits text."""
        return self._placement.styleFind(self._rowIdentities, self._columnIdentities)

    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size Numbers draws this table at, its visible rows and columns."""
        return measureTable(self)

    @property
    def unsupported(self) -> tuple[str, ...]:
        """Return what a save keeps in this table that pybers cannot write itself."""
        return listUnsupported(self)

    @property
    def tableStyle(self) -> TableStyle:
        """Return the lines this table draws: gridlines, separators and outline."""
        return self._tableStyle

    def tableStyleSet(
        self,
        tableStyle: TableStyle | None = None,
        **parts: TableLine | TableBand | CellStyle | ParagraphStyleApplied | bool,
    ) -> TableStyleChange:
        """Set this table's style, wholly or a part by name, and report the change.

        `tableStyleSet(tableOutline=TableLine(True, stroke))`, or a section's box by
        `headerRowsCellStyle`. Setting what the table already holds writes nothing.
        """
        before = self._tableStyle
        after = buildTableStyle(
            before if tableStyle is None else tableStyle, parts, before
        )
        for name in (each.paragraphStyle for each in sectionFields.values()):
            applied = getattr(after, name)
            if self.document is None or applied == getattr(before, name):
                continue
            try:
                findAppliedNamed(self.document.styles, applied)
            except WriteError as exc:
                raise TableStyleError(exc.message) from exc
        self._tableStyle = after
        return TableStyleChange(self.reference, before, after)

    @property
    def headers(self) -> TableHeaders:
        """Return how many header rows, header columns and footer rows this holds."""
        return self._headers

    def headersSet(
        self,
        *,
        headerRows: int | None = None,
        headerColumns: int | None = None,
        footerRows: int | None = None,
    ) -> TableHeaders:
        """Set any of this table's header and footer counts, and return all three.

        Numbers styles headers and footers itself. A change moving a cell read from a
        file into or out of them is rejected, since Numbers would re-parent its style.
        """
        held = self._headers
        headers = TableHeaders(
            held.headerRows if headerRows is None else headerRows,
            held.headerColumns if headerColumns is None else headerColumns,
            held.footerRows if footerRows is None else footerRows,
        )
        validateHeadersFit(self, headers)
        self._headers = headers
        return headers

    def rowAdd(self, row: int, count: int = 1) -> None:
        """Insert empty rows so the first is row `row`, moving the rest down.

        Every formula in the document follows, and a range growing past `row` moves
        only its far end. A merge the rows land inside grows.
        """
        updateGrid(self, buildGridEdit(self, row, count, rows=True, removing=False))

    def rowRemove(self, row: int, count: int = 1) -> list[Cell]:
        """Delete rows starting at `row`, and return each cell left reading `#REF!`.

        A range losing some of its rows shrinks, and one losing all of them breaks,
        as Numbers does. A merge losing its anchor's row is rejected.
        """
        return updateGrid(
            self, buildGridEdit(self, row, count, rows=True, removing=True)
        )

    def columnAdd(self, column: int | str, count: int = 1) -> None:
        """Insert empty columns so the first is `column`, a number or `"C"`.

        Every formula in the document follows, and a merge the columns land inside
        grows, exactly as `rowAdd` does sideways.
        """
        updateGrid(self, buildGridEdit(self, column, count, rows=False, removing=False))

    def columnRemove(self, column: int | str, count: int = 1) -> list[Cell]:
        """Delete columns starting at `column`, returning each cell left `#REF!`.

        The sideways counterpart of `rowRemove`, with the same rejections.
        """
        return updateGrid(
            self, buildGridEdit(self, column, count, rows=False, removing=True)
        )

    def cellsMove(
        self,
        source: CellRangeLike,
        anchor: CellReferenceLike,
        *,
        references: FormulaReferenceRelocation,
    ) -> list[Cell]:
        """Move a block so its top-left lands on `anchor`, carrying merges and styles.

        `references` has no default. Returns each cell whose formula now reads a
        cell the move emptied. Occupied destinations and cut merges raise.
        """
        return moveCells(self, source, anchor, references)

    def cellsCopy(
        self,
        source: CellRangeLike,
        anchor: CellReferenceLike,
        *,
        references: FormulaReferenceRelocation,
    ) -> CellRange:
        """Copy a block so its top-left lands on `anchor`, with merges and borders.

        `references` has no default. Returns where the copy landed. Occupied
        destinations, an overlap with the source and cut merges raise.
        """
        return copyCells(self, source, anchor, references)

    @property
    def cells(self) -> Mapping[CellAddress, Cell]:
        """Return the cells by address, read-only, since only the table edits them."""
        return MappingProxyType(self._cells)

    def cell(
        self,
        address: CellReferenceLike | None = None,
        *,
        row: int | None = None,
        col: int | None = None,
    ) -> Cell:
        """Return the cell at an address or at `row=` and `col=`, creating it if absent.

        A cell absent from the file is empty, not missing, so reading one inside
        the grid is never an error. Two addresses raise: one outside the declared
        grid, and one swallowed by a merge, reached through its anchor.
        """
        key = self._addressResolve(toCellReferenceNamed(address, row, col))
        miss = findCellsMiss(self, key)
        if miss is not None:
            # A covered position has NO record in the tile, so creating one is what
            # produces a phantom record. See findings-03-structure.md.
            raise ReferenceError(miss)
        if key not in self._cells:
            self._cells[key] = Cell(address=key, table=self)
        return self._cells[key]

    @property
    def rows(self) -> TableRows:
        """Return the declared grid row by row, creating no cell until one is reached.

        A merged block is in its anchor's row once. A table with no grid has no rows.
        """
        last = self.rowCount if self.extent is not None else firstRow - 1
        return TableRows(self, range(firstRow, last + 1))

    def gridIterate(self) -> Iterator[Cell]:
        """Yield each cell of the declared grid once, row by row, a merge at its anchor.

        Every cell yielded is kept, so a write through one reaches the file. Unlike
        `Document.cellsIterate`, an empty cell is yielded too.
        """
        for row in self.rows:
            yield from row

    def select(self, selector: SelectorLike) -> tuple[SelectionMatch, ...]:
        """Return what a selector matches in this table, read as its cells: `B2:D9`."""
        from pybers.selection.matching import selectOwnerReferences

        return selectOwnerReferences(self, selector)

    @property
    def reference(self) -> TableReference:
        """Return how to point at this table from anywhere: its name and its sheet's."""
        sheet = self.sheet
        return TableReference(
            sheet=None if sheet is None else SheetReference(sheet.name), name=self.name
        )

    def _addressResolve(self, reference: CellReferenceLike) -> CellAddress:
        """Return where a reference points in this table, rejecting another table's.

        A reference selecting no table is taken as this table's, the way a relative path
        is taken from the directory it is used in.
        """
        found = toCellReference(reference)
        self._tableNamedValidate(found.table, found)
        return found.address

    def _rangeResolve(self, item: CellRange) -> CellRange:
        """Return a range as this table's own, rejecting one selecting another table."""
        self._tableNamedValidate(item.table, item)
        return replace(item, table=None)

    def _tableNamedValidate(self, named: TableReference | None, found: object) -> None:
        """Reject a reference or a range selecting a table other than this one."""
        if named is None:
            return
        sheet = self.sheet
        if named.name.casefold() == self.name.casefold() and (
            named.sheet is None
            or (sheet is not None and named.sheet.name == sheet.name)
        ):
            return
        raise ReferenceError(composeRejection(
            str(found), f"selects a table other than {self.reference}"
        ))

    def isAddressable(self, address: CellReferenceLike) -> bool:
        """Report whether an address selects a cell this table can hand over.

        False for a position swallowed by a merge, which is why a range over a
        merged block yields the anchor once rather than one cell per position.
        """
        reference = self._addressResolve(address)
        merge = self.mergeFind(reference)
        return merge is None or merge.anchor == reference

    @property
    def sheet(self) -> Sheet | None:
        """Return the sheet holding this table, found through its document, or None."""
        if self.document is None:
            return None
        return next(
            (
                sheet for sheet in self.document.sheets
                if any(table is self for table in sheet.tables)
            ),
            None,
        )

    @property
    def extent(self) -> CellRange | None:
        """Return the grid this table declares, or None when it has none.

        Read from the declared size, never derived from populated cells: 7 of the 74
        tables in the documents declare more than their cells reach, so deriving it
        returns a real rectangle smaller than the table.
        """
        if self.rowCount < 1 or self.colCount < 1:
            return None
        return CellRange(firstRow, firstColumn, self.rowCount, self.colCount)

    def cellsFill(
        self, source: CellRangeLike, through: CellRangeLike, *,
        references: FormulaReferenceRelocation, values: CellValueFill,
    ) -> int:
        """Repeat a block of any content across a range, copying each cell whole.

        Neither rule has a default. Positions a merge covers are skipped, and a
        block holding a merge is rejected. `CONTINUE_SERIES` continues each column
        that begins a series, in any one direction. Returns how many cells were filled.
        """
        return fillCells(self, source, through, references, values)

    def mergeAdd(self, address: CellRangeLike) -> MergeRange:
        """Merge a block of cells into one, anchored at its top-left, and return it.

        **The covered cells are discarded permanently**, as Numbers writes no record
        where its own merge covers (`22-merge-2x2`). A merge imported from Excel keeps
        a style-only record at each, which a save preserves.
        """
        return addMerge(self, self._boundedRangeResolve(address, "merge"))

    def mergeRemove(self, address: CellReferenceLike) -> MergeRange:
        """Unmerge the block occupying a cell, and return the merge that was removed.

        Takes any cell of the block rather than its extent, since two merges can never
        claim one cell. Every covered position reads as empty afterward: the values
        went when the merge was made, and nothing restores them.
        """
        merge = self.mergeFind(address)
        if merge is None:
            found = self._addressResolve(address)
            raise ReferenceError(composeRejection(
                str(CellReference(found.row, found.col, table=self.reference)),
                "is covered by no merge", notDone=nothingWritten,
            ))
        self.mergeRanges.remove(merge)
        return merge

    def _boundedRangeResolve(self, address: CellRangeLike, action: str) -> CellRange:
        """Return the one bounded rectangle an address selects, inside this table.

        An unbounded range is rejected rather than bounded by the table, because a block
        that follows the grid as it grows is not a block.
        """
        ranges = toCellRanges(address)
        if len(ranges) != 1:
            raise ReferenceError(composeRejection(
                str(address), f"selects {len(ranges)} blocks. A {action} covers only "
                "one", notDone=nothingWritten,
            ))
        item = self._rangeResolve(ranges[0])
        if item.rowsUnbounded or item.colsUnbounded:
            raise ReferenceError(composeRejection(
                str(item), "is open on an axis", "Bound its rows and its columns",
                nothingWritten,
            ))
        validateRangeInside(self, item)
        return item

    def _bordersRead(self, address: CellAddress) -> CellBorders:
        """Return the sides of the cell at an address, a merge's spanning all of it."""
        merge = self.mergeFind(address)
        extent = merge.extent if merge is not None else CellRange.fromReferences(
            address, address
        )
        top, left = extent.startRow, extent.startCol
        bottom, right = extent.endRow, extent.endCol
        assert top is not None and left is not None
        assert bottom is not None and right is not None
        return self._borders.cellBordersRead(
            self._rowIdentities, self._columnIdentities, top, left, bottom, right
        )

    def cellBorderComputed(
        self, address: CellReferenceLike, side: CellBorderSide
    ) -> Stroke | MIXED | None:
        """Return the line an edge displays, or None where it displays none.

        A stored stroke prevails, the later of two that disagree, and a hidden one
        draws nothing; else the table's own line for that edge, while it shows.
        """
        return findComputedLine(self, self._addressResolve(address), side)

    def rangePositionComputed(self, address: CellRangeLike) -> DrawableStyle:
        """Return the frame of a cell, row or range, and where its sheet shows it."""
        return findRangeStyle(self, address)

    def trackStyleFind(self, address: CellRangeLike) -> TrackStyle:
        """Return the style a person set on one row or column, such as `3` or `B`."""
        return findTrackStyle(self, address)

    def trackStyleComputed(self, address: CellRangeLike) -> TrackStyle:
        """Return how one row or column shows: its size, and what hides it."""
        return findTrackStyleComputed(self, address)

    def cellFillComputed(self, address: CellReferenceLike) -> Fill:
        """Return the fill a cell displays, `FillNone` where it displays none.

        A fill the cell states prevails, then the band on its body row, then its
        section's.
        """
        return findComputedFill(self, self._addressResolve(address))

    def cellStyleComputed(self, address: CellReferenceLike) -> CellStyle:
        """Return the box a cell displays, every property resolved as CSS computes."""
        return findComputedCellStyle(self, self._addressResolve(address))

    def cellParagraphStyleComputed(
        self, reference: CellReferenceLike | TextSliceReference
    ) -> ParagraphStyle:
        """Return the paragraph style a cell or a slice of its text shows, resolved.

        A cell reports its first character, and a slice reaching paragraphs that show
        different styles is rejected.
        """
        where, within = self._textResolve(reference)
        return findComputedParagraphStyle(self, where, within, str(reference))

    def cellCharacterStyleComputed(
        self, reference: CellReferenceLike | TextSliceReference
    ) -> CharacterStyle:
        """Return the character style a cell or a slice of its text shows, resolved.

        A cell reports its first character, and a slice reaching spans that show
        different styles is rejected.
        """
        where, within = self._textResolve(reference)
        return findComputedCharacterStyle(self, where, within, str(reference))

    def _textResolve(
        self, reference: CellReferenceLike | TextSliceReference
    ) -> tuple[CellAddress, slice | None]:
        """Return the cell a reference identifies here, and a slice's positions."""
        if isinstance(reference, TextSliceReference):
            part = reference.part
            if not isinstance(part, CellReference):
                raise ReferenceError(composeRejection(
                    str(reference), "is a slice of a drawable's text, not a cell's",
                    "Give a slice of one of this table's cells",
                ))
            return self._addressResolve(part), reference.textSlice
        return self._addressResolve(reference), None

    def mergeFind(self, address: CellReferenceLike) -> MergeRange | None:
        """Return the merge occupying this cell, or None when none does.

        The only way to tell a covered cell from an empty one, since a covered
        position holds no value whatever wrote the merge. Derived on every call rather
        than stored, because a copy would go stale the moment a merge changed.
        """
        reference = self._addressResolve(address)
        for merge in self.mergeRanges:
            if merge.covers(reference):
                return merge
        return None
