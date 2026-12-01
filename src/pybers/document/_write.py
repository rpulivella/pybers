#!/usr/bin/env python3
"""\
Write a `Document` back to a `.numbers` package: the write half of the binding.

The mirror of `pybers.document._read`. `Document.save` reaches it through a
function-local import, so that importing the model never drags in the persistence
layer. See CLAUDE.md, "Document is the single handle".

Each table is saved by the table feature's own entry point, `TableSave`, and the
calculation engine's registers live in `pybers._engine`. What is left here is the
walk over sheets and tables, the recalculation request, and staging a package on
disk.

**Saving mutates the archives that were read rather than building new ones.** A
document holds far more than this model represents yet, and every one of those
parts survives only because nothing touched it. Constructing a fresh package from
the model would silently drop all of it, and the loss would show up as a document
Numbers opens with its charts, conditional formats and print settings quietly
gone, rather than as an error.

UPDATES
2026-11-30  Each named style the model holds and the file does not is created, for
            PYB-268.
2026-11-24  A save reports each table and member it writes, for PYB-319.
2026-11-23  Every message composed by its shape's composer, for PYB-307.
2026-11-03  A document built in memory is created on save, for PYB-261.
2026-11-02  A created document saves, for PYB-261.
2026-10-28  A changed region is written, marking every formula for
            recalculation, for PYB-272.
2026-09-01  Written for #2: the unchanged round trip.
2026-09-01  Numeric edits reach the tile they came from, for #2.
2026-09-02  Edited cells are marked for recalculation, for #25.
2026-09-02  Merges are written back to the merge store, for #16.
2026-09-08  Formulas and the engine moved to modules of their own, for #45.
2026-09-14  A sheet or table the model gained is created before anything else is
            written, for PYB-63.
2026-09-18  Rows and columns added or removed reach every archive indexed by one,
            and the edited table's formulas are registered afresh, for PYB-17.
2026-09-22  One index serves the whole save, creation included, for PYB-109.
2026-09-22  Type identifiers are asked of the registry by class, for PYB-113.
2026-09-22  Only the walk is left: every table is saved through the table feature's one
            entry point, for PYB-113.
2026-09-23  A successful save records where each cell's record now sits, for
            PYB-18.
2026-09-29  A filled cell forgets the cell it copied once the save placed its
            record, for PYB-118.
2026-09-29  A copied cell does the same, its copy now saying whether borders go
            with it, for PYB-136.
2026-10-01  A successful save describes each cell by the record it left, for
            PYB-141.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/09/02"

import tempfile
from pathlib import Path

from .._engine import requestRecalculation
from .._generated import TNArchives_pb2 as tn
from .._generated import TSTArchives_pb2 as tst
from .._persistence import (
    NumbersPackage,
    PackageRegistry,
    writePackage,
)
from .._persistence.index import ArchiveIndex, findRoot
from .._persistence.types import findArchiveTypeId
from ..errors import WriteError, composeRefusal, nothingWritten
from ..status import ProgressListener, composeProgressCount, dropProgress
from ..style._write import writeNamedStyles
from ..style.typography import DocumentStyles
from ..table._write import TableSave, openTableSave
from ..table.cells import Table
from ._create import composeModelPackage, createSheets
from ._locale import writeLocale
from .sheets import Document, Sheet


def applyDocumentEdits(
    document: Document, package: NumbersPackage, onProgress: ProgressListener
) -> tuple[TableSave, DocumentStyles]:
    """Write every changed cell of every table, and each named style created, back.

    The model is compared against the archives rather than tracked as it is edited.
    A caller assigns to `Cell.value` directly, so there is no hook to record a
    change, and a comparison cannot go stale the way a dirty flag can.
    """
    index = ArchiveIndex(package)
    registry = PackageRegistry(index)
    createSheets(document, registry)
    tables = openTableSave(document, registry)
    root = findRoot(index)
    tableInfoTypeId = findArchiveTypeId(tst.TableInfoArchive)
    written: list[tuple[Table, int]] = []
    total = sum(len(sheet.tables) for sheet in document.sheets)

    # Strict, because `createSheets` has made the two lists one list, and a plain
    # `zip` would stop at the shorter side in silence if that ever stopped holding.
    for sheet, reference in zip(document.sheets, root.sheets, strict=True):
        sheetArchive = index.resolve(reference, tn.SheetArchive)
        tableReferences = [
            drawable for drawable in sheetArchive.drawable_infos
            if index.typeOf(drawable) == tableInfoTypeId
        ]
        if len(sheet.tables) != len(tableReferences):
            raise WriteError(composeRefusal(
                f"The sheet {sheet.name!r}", f"holds {len(tableReferences)} tables in "
                f"its file and {len(sheet.tables)} in the model, and adding or "
                "removing a table this way is not supported", notDone=nothingWritten,
            ))
        for table, tableReference in zip(sheet.tables, tableReferences, strict=True):
            tables.tableWrite(table, tableReference)
            written.append((table, tableReference.identifier))
            onProgress(composeProgressCount("writing the tables", len(written), total))

    if writeLocale(document, index):
        for table, identifier in written:
            tables.formulasMark(table, identifier)
    requestRecalculation(index, tables.written)
    styles = writeNamedStyles(
        document.styles, document._styleRemovals, index, registry
    )
    registry.save()
    return tables, styles


def resolveSaveTarget(document: Document, path: Path | str | None) -> Path:
    """Resolve where a save lands: the argument, or where the document came from.

    A document that was never read from disk has no path to fall back on, so an
    argumentless save on one is refused rather than guessed at.
    """
    if path is not None:
        return Path(path)
    if document._sourcePath is None:
        raise WriteError(composeRefusal(
            "This document", "was not read from a file, so it has no place to be "
            "saved in", "Give a path to save it to", nothingWritten,
        ))
    return document._sourcePath


def writeAtomically(
    package: NumbersPackage, target: Path, onProgress: ProgressListener
) -> None:
    """Write a package to a temporary name beside the target, then take its place.

    A `.numbers` package is a zip rewritten whole, so writing straight to the
    target would leave a truncated file where the document used to be if anything
    failed part way through. The temporary lands in the same directory, and
    therefore on the same filesystem, which is what makes the replacement atomic.
    """
    directory = target.parent
    if not directory.is_dir():
        raise WriteError(composeRefusal(
            str(directory), f"is not a directory, so {target.name} cannot be saved in "
            "it", "Give a path in a directory that exists", nothingWritten,
        ))

    # Opened only to reserve a unique name in the target's own directory, so that
    # the replace below is atomic on the same filesystem. `delete=False` keeps the
    # file after the block, and the block is what closes it.
    with tempfile.NamedTemporaryFile(
        dir=directory, prefix=f".{target.stem}-", suffix=".numbers", delete=False
    ) as handle:
        temporary = Path(handle.name)
    try:
        writePackage(package, temporary, onProgress)
        temporary.replace(target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def listIdentifiable(document: Document) -> list[Sheet | Table]:
    """Return every sheet and table, each of which records the archive it has."""
    items: list[Sheet | Table] = []
    for sheet in document.sheets:
        items.append(sheet)
        items.extend(sheet.tables)
    return items


def writeDocument(
    document: Document,
    path: Path | str | None = None,
    onProgress: ProgressListener = dropProgress,
) -> None:
    """Write a document back to a `.numbers` package.

    Reached through `Document.save`, which is the caller-facing spelling. This
    function exists separately so the model layer can stay free of any import of
    the persistence layer.
    """
    target = resolveSaveTarget(document, path)
    # A document built in memory, from its JSON form among others, is created on save.
    created = document._package is None
    if created:
        document._package = composeModelPackage(document)
    package = document._package
    assert package is not None
    # Created sheets and tables change both the package and the model's identifiers,
    # so a save that fails part way undoes both rather than leaving a retry to
    # create them twice.
    snapshot = package.snapshot()
    identified = {
        id(item) for item in listIdentifiable(document) if item._identifier is not None
    }
    try:
        tables, styles = applyDocumentEdits(document, package, onProgress)
        writeAtomically(package, target, onProgress)
    except Exception:
        package.restore(snapshot)
        for item in listIdentifiable(document):
            if id(item) not in identified:
                item._identifier = None
        if created:
            document._package = None
            document.sheets[0]._identifier = None
        raise
    # Taken only once the file is written, so a failed save leaves the model as it was.
    document.styles = styles
    document._styleRemovals.clear()
    updateCellOrigins(document)
    tables.storageUpdate(target)


def updateCellOrigins(document: Document) -> None:
    """Record where each saved cell's record now sits, since the save moved it there."""
    for sheet in document.sheets:
        for table in sheet.tables:
            for cell in table.cells.values():
                copy = cell._copiedFrom
                copied = None if copy is None else copy.source
                cell._copiedFrom = None
                if copied is not None and copied._origin is None:
                    cell._origin = None
                if (
                    cell._origin is not None
                    or cell.value is not None
                    or cell.formula is not None
                    or copied is not None and copied._origin is not None
                ):
                    cell._origin = cell.address


# `Document.save` reaches `writeDocument` and nothing else, and no other module in
# `src/` imports from here at all. Everything above exists to get that one function
# its job done, so it is named for the call site rather than for a caller who does
# not exist. Stated rather than assumed, because a published package makes every
# undeclared name someone else's dependency.
__all__ = ["WriteError", "writeDocument"]
