# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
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
"""

import tempfile
from collections.abc import Iterator
from copy import copy
from dataclasses import dataclass, fields, is_dataclass
from pathlib import Path
from typing import Any

from .._engine import requestRecalculation
from .._generated import TNArchives_pb2 as tn
from .._generated import TSTArchives_pb2 as tst
from .._persistence import (
    NumbersPackage,
    PackageRegistry,
    writePackage,
)
from .._persistence.container import PackageSnapshot, previewMembers
from .._persistence.index import ArchiveIndex, findRoot
from .._persistence.types import findArchiveTypeId
from ..drawable._create import listUnsavedIdentifiers
from ..drawable._write import writeDrawables
from ..drawable.drawables import listDrawableTexts
from ..drawable.placing import applyAutomaticPlaces
from ..errors import WriteError, composeRejection, nothingWritten
from ..richtext.edits import listStylesApplied
from ..status import ProgressListener, composeProgressCount, removeProgress
from ..style._read import readDocumentStyles
from ..style._write import writeNamedStyles
from ..style.typography import DocumentStyles, ParagraphStyleApplied
from ..table._write import TableSave, openTableSave
from ..table.cells import Table
from ..table.tablestyle import resetParagraphStyleName
from ._create import buildModelPackage, createSheets
from ._locale import writeLocale
from ._read import setAwaitedCells
from ._validate import validateDocument
from .sheets import Document, documentSuffix


def isNewStyleApplied(document: Document, index: ArchiveIndex) -> bool:
    """Report whether any part asks for a named style the file does not hold yet."""
    held = readDocumentStyles(index)
    # A new table's own text style is created with it.
    paragraphs = {each.name for each in held.paragraphStyles} | {
        resetParagraphStyleName
    }
    characters = {each.name for each in held.characterStyles}
    return any(
        applied.name not in paragraphs
        for _, _, applied in document._paragraphStylesIterate()
    ) or any(
        applied.name not in characters
        for _, _, applied in document._characterStylesIterate()
    ) or any(
        applied.name not in (
            paragraphs if isinstance(applied, ParagraphStyleApplied) else characters
        )
        for sheet in document.sheets
        for _, richText in listDrawableTexts(sheet.name, sheet.drawables)
        for applied in listStylesApplied(richText)
    )


def applyDocumentEdits(
    document: Document, package: NumbersPackage, onProgress: ProgressListener
) -> tuple[TableSave, DocumentStyles]:
    """Write each changed cell and each named style change back into the archives.

    The model is compared against the archives rather than tracked as it is edited.
    A caller assigns to `Cell.value` directly, so there is no hook to record a
    change, and a comparison cannot go stale the way a dirty flag can.
    """
    index = ArchiveIndex(package)
    registry = PackageRegistry(index)
    validateDocument(document, index)
    registry.identifiersAdd(listUnsavedIdentifiers(document, index))
    createSheets(document, registry)
    for sheet in document.sheets:
        applyAutomaticPlaces(sheet)
    if isNewStyleApplied(document, index):
        # A cell names a style by its archive, so one created in this save comes first.
        document.styles = writeNamedStyles(document.styles, [], index, registry)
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
            if index.referenceTypeFind(drawable) == tableInfoTypeId
        ]
        if len(sheet.tables) != len(tableReferences):
            raise WriteError(composeRejection(
                f"The sheet {sheet.name!r}", f"holds {len(tableReferences)} tables in "
                f"its file and {len(sheet.tables)} in the model, and adding or "
                "removing a table this way is not supported", notDone=nothingWritten,
            ))
        references = {each.identifier: each for each in tableReferences}
        for table in sheet.tables:
            assert table._identifier is not None
            tableReference = references[table._identifier]
            tables.tableWrite(table, tableReference)
            written.append((table, tableReference.identifier))
            onProgress(composeProgressCount("writing the tables", len(written), total))

    writeDrawables(document, index, registry)
    if writeLocale(document, index):
        for table, identifier in written:
            tables.formulasSet(table, identifier)
    requestRecalculation(index, tables.written)
    styles = writeNamedStyles(
        document.styles, document._styleRemovals, index, registry
    )
    registry.save()
    return tables, styles


def resolveSaveTarget(document: Document, path: Path | str | None) -> Path:
    """Resolve where a save lands: the argument, or where the document came from.

    A document that was never read from disk has no path to fall back on, so an
    argumentless save on one is rejected rather than guessed at.
    """
    if path is not None:
        return Path(path)
    if document._sourcePath is None:
        raise WriteError(composeRejection(
            "This document",
            "was not read from a file",
            "Give a path to save it to",
            nothingWritten,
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
        raise WriteError(composeRejection(
            str(directory),
            "is not a directory",
            "Give a path in a directory that exists",
            nothingWritten,
        ))

    # Opened only to reserve a unique name in the target's own directory, so that
    # the replace below is atomic on the same filesystem. `delete=False` keeps the
    # file after the block, and the block is what closes it.
    with tempfile.NamedTemporaryFile(
        dir=directory, prefix=f".{target.stem}-", suffix=documentSuffix, delete=False
    ) as handle:
        temporary = Path(handle.name)
    try:
        writePackage(package, temporary, onProgress)
        temporary.replace(target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def iterateMutable(document: Document) -> Iterator[Any]:
    """Yield every part of a model that can change, found by walking it.

    A frozen part cannot change, and the package keeps a snapshot of its own.
    """
    pending: list[Any] = [document]
    seen: set[int] = {id(document._package)}
    while pending:
        part = pending.pop()
        if id(part) in seen:
            continue
        seen.add(id(part))
        if isinstance(part, dict):
            pending.extend(part.values())
        elif isinstance(part, list):
            pending.extend(part)
        elif is_dataclass(part):
            kind: Any = type(part)
            if kind.__dataclass_params__.frozen:
                continue
            yield part
            pending.extend(getattr(part, each.name) for each in fields(part))


@dataclass(frozen=True, slots=True)
class ModelSnapshot:
    """Every field of every part of a document that can change, at one moment.

    Nothing a save changes is named here, so a part or a field added later is restored
    without anyone remembering to say so.
    """

    held: list[tuple[Any, str, Any, Any]]

    @classmethod
    def fromDocument(cls, document: Document) -> ModelSnapshot:
        """Record each field, and what each list and dictionary holds."""
        return cls([
            (part, each.name, value,
             copy(value) if isinstance(value, list | dict) else None)
            for part in iterateMutable(document) for each in fields(part)
            for value in (getattr(part, each.name),)
        ])

    def apply(self) -> None:
        """Put every field back, and every list and dictionary as it was filled."""
        for part, name, value, filled in self.held:
            if isinstance(value, list):
                value[:] = filled
            elif isinstance(value, dict):
                value.clear()
                value.update(filled)
            setattr(part, name, value)


def removeStalePreviews(package: NumbersPackage, snapshot: PackageSnapshot) -> None:
    """Remove the pictures of a document an edit changed, which pybers cannot draw.

    Numbers draws them again on its next save, and a save that changed nothing keeps
    them, so it writes the document back byte for byte.
    """
    changed = package.members != snapshot.members or any(
        each.modified for each in package.iwaFiles
    )
    if changed:
        for name in previewMembers:
            package.otherMemberRemove(name)


def writeDocument(
    document: Document,
    path: Path | str | None = None,
    onProgress: ProgressListener = removeProgress,
) -> None:
    """Write a document back to a `.numbers` package.

    Reached through `Document.save`, which is the caller-facing spelling. This
    function exists separately so the model layer can stay free of any import of
    the persistence layer.
    """
    applySave(document, resolveSaveTarget(document, path), onProgress)


def applySave(
    document: Document, target: Path | None, onProgress: ProgressListener
) -> None:
    """Carry every edit into the package and write it, or, given no target, undo it.

    One path for `Document.save` and `Document.validate`, so what the second accepts
    the first writes.
    """
    model = ModelSnapshot.fromDocument(document)
    # A document built in memory, from its JSON form among others, is created on save.
    if document._package is None:
        document._package = buildModelPackage(document)
    package = document._package
    assert package is not None
    snapshot = package.snapshot()
    try:
        tables, styles = applyDocumentEdits(document, package, onProgress)
        if target is not None:
            removeStalePreviews(package, snapshot)
            writeAtomically(package, target, onProgress)
    except Exception:
        package.restore(snapshot)
        model.apply()
        raise
    if target is None:
        package.restore(snapshot)
        model.apply()
        return
    # Assigned after the file is written, so a failed save leaves the model unchanged.
    document.styles = styles
    document._styleRemovals.clear()
    # The save changed the package these were read from.
    document._references = None
    updateCellOrigins(document)
    tables.storageUpdate(target)
    setAwaitedCells(document, ArchiveIndex(package))


def updateCellOrigins(document: Document) -> None:
    """Record where each saved cell's record now sits, since the save moved it there."""
    for sheet in document.sheets:
        for table in sheet.tables:
            table._storedCellCount = 0
            for cell in table.cells.values():
                cell._storedFormula = cell.formula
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
                table._storedCellCount += cell._origin is not None


# `Document.save` reaches `writeDocument` and nothing else, and no other module in
# `src/` imports from here at all. Everything above exists to get that one function
# its job done, so it is named for the call site rather than for a caller who does
# not exist. Stated rather than assumed, because a published package makes every
# undeclared name someone else's dependency.
__all__ = ["WriteError", "applySave", "writeDocument"]
