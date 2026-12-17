# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Which calculation-engine owner is which table, and the identity a formula knows it by.

A table records neither its internal owner id nor the identity a formula in another
table specifies it by. Both live on the engine's dependency entry for it, so finding
either means walking the tracker rather than reading the table, and reading the
table the obvious way finds nothing at all.
"""

from dataclasses import dataclass

from .._generated import TSCEArchives_pb2 as tsce
from .._generated import TSPMessages_pb2 as tsp
from .._persistence.index import ArchiveIndex, wordBits, wordMask
from .._persistence.metadata import PackageRegistry
from .._persistence.types import findArchiveTypeId, readArchiveTypeId
from ..errors import (
    ReadError,
    WriteError,
    composeRejection,
    nothingRead,
    nothingWritten,
)

# The `owner_kind` a table's dependency entry carries, as against the other owners
# the calculation engine tracks.
tableOwnerKind: int = 1


def findCalculationEngineHeld(
    index: ArchiveIndex,
) -> tsce.CalculationEngineArchive | None:
    """Return the document's one calculation engine, or None when it holds none.

    A document holding no table needs none, so a created one holds none and Numbers
    creates it on save, measured 2026-11-02, findings-10-creation.md. Two are rejected.
    """
    found = [
        archive for archive in index.byIdentifier.values()
        if readArchiveTypeId(archive)
        == findArchiveTypeId(tsce.CalculationEngineArchive)
    ]
    if len(found) > 1:
        raise ReadError(composeRejection(
            "The document", f"holds {len(found)} calculation engines rather than one, "
            "so which holds the tables' identities cannot be told "
            "(TSCE.CalculationEngineArchive)", notDone=nothingRead,
        ))
    if not found:
        return None
    return index.identifierResolve(
        found[0].identifier, tsce.CalculationEngineArchive
    )


def findCalculationEngine(index: ArchiveIndex) -> tsce.CalculationEngineArchive:
    """Return the document's one calculation engine, or raise and say why."""
    engine = findCalculationEngineHeld(index)
    if engine is None:
        raise ReadError(composeRejection(
            "The document", "holds no calculation engine, so its tables have no "
            "identity and neither a merge nor a recalculation request can be written "
            "(TSCE.CalculationEngineArchive)", "Open it in Numbers and save it again",
            nothingWritten,
        ))
    return engine


@dataclass(frozen=True, slots=True)
class TableOwner:
    """One table's calculation-engine entry, and the archive holding it.

    The identifier travels with the message because registering a formula cell
    changes that archive and it has to be written back. Looking it up a second
    time would mean walking the dependency tracker again to find what this walk
    already had in hand.
    """

    identifier: int
    dependencies: tsce.FormulaOwnerDependenciesArchive


def readTableOwnerEntries(
    index: ArchiveIndex, engine: tsce.CalculationEngineArchive
) -> dict[int, TableOwner]:
    """Return each table's dependency entry, keyed by its `TST.TableInfoArchive`.

    Read the long way round because there is no short one: a table records neither
    its internal owner id nor its owner uid. Both live here, on the entry whose
    `owner_kind` is 1 and whose `formula_owner` points back at the table. Measured
    2026-09-02, see findings-02-formulas.md and findings-03-structure.md.
    """
    entries: dict[int, TableOwner] = {}
    for reference in engine.dependency_tracker.formula_owner_dependencies:
        dependencies = index.resolve(reference, tsce.FormulaOwnerDependenciesArchive)
        if dependencies.owner_kind != tableOwnerKind:
            continue
        if not dependencies.HasField("formula_owner"):
            continue
        entries[dependencies.formula_owner.identifier] = TableOwner(
            identifier=reference.identifier, dependencies=dependencies
        )
    return entries


def removeFormulaOwners(
    index: ArchiveIndex, registry: PackageRegistry, drawables: set[int]
) -> set[int]:
    """Remove from the engine each formula owner whose drawable is removed.

    Returns each owner's archive, for its caller to remove with its tiles. The tracker
    drops the owner, its entry in the owner map and its formulas from its count, as
    Numbers does when a chart is deleted (`70b`).
    """
    found = [
        archive for archive in index.byIdentifier.values()
        if readArchiveTypeId(archive)
        == findArchiveTypeId(tsce.CalculationEngineArchive)
    ]
    if not found:
        return set()
    engineId = found[0].identifier
    engine = index.identifierResolve(engineId, tsce.CalculationEngineArchive)
    tracker = engine.dependency_tracker
    owners: dict[int, tsce.FormulaOwnerDependenciesArchive] = {}
    for reference in tracker.formula_owner_dependencies:
        owner = index.resolve(reference, tsce.FormulaOwnerDependenciesArchive)
        if owner.formula_owner.identifier in drawables:
            owners[int(reference.identifier)] = owner
    if not owners:
        return set()
    internal = {owner.internal_formula_owner_id for owner in owners.values()}
    kept = [
        each for each in tracker.formula_owner_dependencies
        if each.identifier not in owners
    ]
    del tracker.formula_owner_dependencies[:]
    tracker.formula_owner_dependencies.extend(kept)
    entries = [
        each for each in tracker.owner_id_map.map_entry
        if each.internal_owner_id not in internal
    ]
    del tracker.owner_id_map.map_entry[:]
    tracker.owner_id_map.map_entry.extend(entries)
    tracker.number_of_formulas -= sum(
        len(index.resolve(tile, tsce.CellRecordTileArchive).cell_records)
        for owner in owners.values()
        for tile in owner.tiled_cell_dependencies.cell_record_tiles
    )
    declared = [
        each for each in registry.strongReferencesRead(engineId) if each not in owners
    ]
    registry.archiveSet(engineId, engine, declared)
    return set(owners)


def readOwnerUuid(uid: tsp.UUID) -> str:
    """Return a table's owner uid as the hexadecimal a formula specifies it by.

    A formula spells the identity as four 32-bit words and the owner entry spells
    it as two 64-bit halves, low half first. The two are the same value, matched
    across `20-formula-shapes` on 2026-09-08, and this is the only conversion
    between them on the read path.
    """
    words = (
        uid.lower & wordMask,
        uid.lower >> wordBits,
        uid.upper & wordMask,
        uid.upper >> wordBits,
    )
    return "".join(f"{word:08x}" for word in words)


def readTableIdentities(index: ArchiveIndex) -> dict[int, str]:
    """Return each table's formula identity, keyed by its `TST.TableInfoArchive`."""
    engine = findCalculationEngineHeld(index)
    if engine is None:
        return {}
    return {
        identifier: readOwnerUuid(owner.dependencies.formula_owner_uid)
        for identifier, owner in readTableOwnerEntries(index, engine).items()
    }


def findOwnerEntry(
    entries: dict[int, TableOwner],
    identifier: int,
    name: str,
) -> TableOwner:
    """Return one table's dependency entry, or reject naming the table."""
    entry = entries.get(identifier)
    if entry is None:
        raise WriteError(composeRejection(
            repr(name), "has no entry in the calculation engine, which every table "
            "Numbers writes carries, so neither its merges nor its edited cells can "
            "be written", "Open it in Numbers and save it again", nothingWritten,
        ))
    return entry


def readTableOwnerIds(
    index: ArchiveIndex, engine: tsce.CalculationEngineArchive
) -> dict[int, int]:
    """Return each table's internal owner id, keyed by its own archive."""
    return {
        identifier: owner.dependencies.internal_formula_owner_id
        for identifier, owner in readTableOwnerEntries(index, engine).items()
    }


__all__ = [
    "TableOwner",
    "findCalculationEngine",
    "findCalculationEngineHeld",
    "findOwnerEntry",
    "readOwnerUuid",
    "readTableIdentities",
    "readTableOwnerEntries",
    "readTableOwnerIds",
    "tableOwnerKind",
]
