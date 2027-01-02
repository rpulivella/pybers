# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Turn a `.numbers` package into the object model: the read half of the binding.

`pybers._persistence` reads the container and decodes cell records, and each
feature holds its own dataclasses. Neither knows about the other, and this module
is what joins them at the document level, handing each table to the feature that
owns it.

The archive index and the two lookups every reader needs are in
`pybers.archives`; formulas are in `pybers.readformula` and the calculation
engine in `pybers.readengine`. What is left here is the walk from a document down
to a cell.

Three traps the documents established, all of which produce a plausible wrong
answer rather than an error, and all of which are handled here rather than left
to a caller:

- **Order comes from lists, never from archive order.** Sheets come from
  `DocumentArchive.sheets`, drawables from `SheetArchive.drawable_infos`, and
  tiles from `TileStorage.tiles`. Tile archive identifiers are demonstrably not
  in row order, so iterating archives as found scrambles a large table silently.
- **`tile_row_index` is local to its tile.** A document row is
  `tileid * tile_size + tile_row_index`. Reading it as a document row gives eight
  different rows on an eight-tile table and raises nothing.
- **Strings are pooled.** A text cell holds a key into the table's STRING data
  list, not the text, so a decode that stops at the record returns an integer
  that looks like a perfectly good number.
"""

import itertools
from collections.abc import Callable
from pathlib import Path

from .._engine import readAwaitedCells, readTableIdentities
from .._generated import TNArchives_pb2 as tn
from .._generated import TSPMessages_pb2 as tsp
from .._generated import TSTArchives_pb2 as tst
from .._persistence import NumbersPackage, readPackage
from .._persistence.index import ArchiveIndex, findRoot
from .._persistence.types import findArchiveTypeId
from ..addressing.reference import CellAddress, originOffset
from ..drawable._read import DrawableReading, readDrawables
from ..errors import ReadError
from ..status import ProgressListener, composeProgressCount, removeProgress
from ..style._read import readDocumentStyles
from ..style.typography import ParagraphStyleApplied
from ..table._protection import (
    listTableReliances,
    readChartSources,
    readPivotSources,
)
from ..table._read import readTable
from ..table._tablestyle import readDocumentTableStyle
from ..table.protection import TableReliance
from ..timezone import TimeZoneLike, machineTimeZone, toTimeZone
from .sheets import Document, Sheet


def listTableReferences(
    index: ArchiveIndex, sheetArchive: tn.SheetArchive
) -> list[tsp.Reference]:
    """Return a sheet's tables in its own drawable order.

    A table is one kind of drawable among several. Shapes, images and text boxes
    share the list and belong to other tickets, so they are skipped by type here
    rather than parsed.
    """
    tableTypeId = findArchiveTypeId(tst.TableInfoArchive)
    return [
        reference for reference in sheetArchive.drawable_infos
        if index.referenceTypeFind(reference) == tableTypeId
    ]


def readSheet(
    index: ArchiveIndex,
    sheetArchive: tn.SheetArchive,
    identifier: int,
    source: Path | None,
    identities: dict[int, str],
    onTableRead: Callable[[], None],
    paragraphStylesRead: dict[int, ParagraphStyleApplied],
    pivoted: set[str], charted: dict[int, set[str]],
) -> Sheet:
    """Build one `Sheet`, taking its tables in the sheet's own drawable order."""
    sheet = Sheet(
        name=sheetArchive.name,
        drawables=readDrawables(
            DrawableReading(index, paragraphStylesRead, {}), sheetArchive.drawable_infos
        ),
        _identifier=identifier,
    )
    places = {
        each.identifier: zIndex
        for zIndex, each in enumerate(sheetArchive.drawable_infos, start=1)
    }
    for reference in listTableReferences(index, sheetArchive):
        info = index.resolve(reference, tst.TableInfoArchive)
        table = readTable(
            index, info, source, identities.get(reference.identifier, ""),
            paragraphStylesRead, places[reference.identifier],
        )
        table._identifier = reference.identifier
        table._reliances = (
            *listTableReliances(index, info),
            *((TableReliance.PIVOT_SOURCE,) if table.identifier in pivoted else ()),
        )
        table._chartIdentifiers = frozenset(
            chart for chart, sources in charted.items() if table.identifier in sources
        )
        sheet.tables.append(table)
        onTableRead()
    return sheet


def open(  # noqa: A001
    path: Path | str,
    *,
    timeZone: TimeZoneLike = machineTimeZone,
    onProgress: ProgressListener | None = None,
) -> Document:
    """Read a `.numbers` file into a `Document`, writing aware dates in `timeZone`.

    Shadows the builtin deliberately. The zone defaults to the one pybers runs in, and
    specifying one makes a script's result the same wherever it runs. `onProgress`
    hears each member and table read, counted against its total.
    """
    zone = toTimeZone(timeZone)
    source = Path(path)
    report = onProgress or removeProgress
    document = readDocument(readPackage(source, report), source, report)
    document.timeZone = zone
    return document


def setAwaitedCells(document: Document, index: ArchiveIndex) -> None:
    """Record on each table the cells its file lists for Numbers to calculate from."""
    awaited = readAwaitedCells(index)
    for sheet in document.sheets:
        for table in sheet.tables:
            table._awaitedCells = frozenset(
                CellAddress(row + originOffset, column + originOffset)
                for row, column in awaited.get(table._identifier or 0, ())
            )


def readDocument(
    package: NumbersPackage,
    source: Path | None,
    onProgress: ProgressListener = removeProgress,
) -> Document:
    """Build a `Document` from a package read from `source`, or created when None."""
    index = ArchiveIndex(package)
    root = findRoot(index)

    # The package travels with the document because `Document.save` writes it back.
    locale = root.super.super
    symbols = locale.formatting_symbols
    document = Document(
        styles=readDocumentStyles(index),
        _package=package,
        _sourcePath=source,
        _currencySymbols=frozendict(
            (each.code, each.symbol) for each in symbols.currency_symbols
        ),
        _currencyPattern=symbols.currency_pattern,
        _localeIdentifier=locale.locale_identifier,
        _tableStyleTheme=readDocumentTableStyle(index),
    )
    identities = readTableIdentities(index)
    sheetArchives = [
        (reference.identifier, index.resolve(reference, tn.SheetArchive))
        for reference in root.sheets
    ]
    total = sum(len(listTableReferences(index, each)) for _, each in sheetArchives)
    tablesRead = itertools.count(1)

    def showTableRead() -> None:
        onProgress(composeProgressCount("reading the tables", next(tablesRead), total))

    paragraphStylesRead: dict[int, ParagraphStyleApplied] = {}
    pivoted, charted = readPivotSources(index), readChartSources(index)
    for identifier, sheetArchive in sheetArchives:
        document.sheets.append(readSheet(
            index, sheetArchive, identifier, source, identities, showTableRead,
            paragraphStylesRead, pivoted, charted,
        ))
    document._ownersSet()
    setAwaitedCells(document, index)
    return document


__all__ = ["ArchiveIndex", "ReadError", "open", "readDocument", "setAwaitedCells"]
