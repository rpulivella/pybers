# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 158-filter-written-probe, one filter written five ways into created tables.

Each table keeps rows where column B is greater than 15, and hides none, so a save by
Numbers shows which way it accepts and applies. The ways are the rule alone, a request
to rewrite it, its formula, the owner that formula runs in, and that owner with no
formula. pybers offers no call that writes part of a filter, so this writes the
archives. Run from the repository root with
`.venv/bin/python3 tests/measurements/158-filter-written-probe.py`.
"""

from decimal import Decimal
from pathlib import Path

import pybers
from pybers._engine.owners import readTableOwnerEntries
from pybers._generated import TSCEArchives_pb2 as tsce
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence import buildArchive, readPackage, writePackage
from pybers._persistence.decimal128 import Decimal128
from pybers._persistence.index import (
    ArchiveIndex,
    findRoot,
    readUuidValue,
    setUuid,
    setUuidWords,
)
from pybers._persistence.metadata import PackageRegistry
from pybers.addressing.reference import CellAddress
from pybers.formula._write import encodeFormula
from pybers.formula.parse import parseFormula
from pybers.table._create import buildOwner
from pybers.table._visibility import buildHiddenStates, rowsHiddenKind

names = (
    "Rule alone", "Rewrite asked", "With formula", "With owner", "Owner, no formula",
)
target = Path(__file__).with_suffix(".numbers")
hostAddress = CellAddress(1, 2)

document = pybers.create("en_US")
for name in names:
    table = document.sheet().tableAdd(name, 5, 2)
    for row, label in enumerate(
        ("input as 10", "input as 20", "input as 30", "input as =B1*0",
         "input as =B1*5"), start=1,
    ):
        table.cell(f"A{row}").value = label
    for row, number in enumerate((10, 20, 30), start=1):
        table.cell(f"B{row}").value = number
    table.cell("B4").formulaText = "=B1*0"
    table.cell("B5").formulaText = "=B1*5"
document.save(target)

index = ArchiveIndex(readPackage(target))
registry = PackageRegistry(index)
engineId = findRoot(index).super.calculation_engine.identifier
engine = index.identifierResolve(engineId, tsce.CalculationEngineArchive)
owners = readTableOwnerEntries(index, engine)
for table in pybers.open(target).sheet().tables:
    if table.name not in names:
        continue
    way = names.index(table.name)
    assert table._identifier is not None
    info = index.identifierResolve(table._identifier, tst.TableInfoArchive)
    modelId = info.tableModel.identifier
    model = index.resolve(info.tableModel, tst.TableModelArchive)
    owner = owners[table._identifier].dependencies
    buildHiddenStates(model, info, owner.formula_owner_uid)
    extent = model.hidden_states_owner.hidden_states[0].row_hidden_state_extent

    stored = tst.FilterSetArchive(is_enabled=True, filter_offsets=[0, 1])
    stored.needs_formula_rewrite_for_import = way == 1
    extent.needs_to_update_filter_set_for_import = way == 1
    predicate = stored.filter_rules.add().predicate
    predicate.predicate_type = 7
    predicate.qualifier1 = predicate.qualifier2 = 0
    predicate.for_conditional_style = False
    subject = predicate.param_value0
    subject.arg_type = 4
    subject.preserve_row = subject.preserve_column = False
    reference = subject.relative_cell_ref
    reference.relative_row_offset = reference.relative_column_offset = 0
    setUuid(reference.table_uid, readUuidValue(owner.formula_owner_uid))
    reference.preserve_row = reference.preserve_column = False
    reference.is_spanning_row = reference.is_spanning_column = False
    predicate.param_value1.arg_type = 1
    value = predicate.param_value1.arg_value
    value.double_value = 15
    value.decimal_low, value.decimal_high = Decimal128(Decimal(15)).asHalves()
    predicate.param_value2.arg_type = 0
    if way in (2, 3):
        predicate.formula.CopyFrom(encodeFormula(parseFormula(
            f"={table.name}::B1>15", hostAddress,
            tables=table.cell("A1").tableNames,
        )))
    filterId = registry.identifierBuild()
    registry.archiveAdd(
        registry.component(modelId), buildArchive(filterId, stored), stored
    )
    extent.filter_set.identifier = filterId
    registry.archiveReferencesSet(modelId, model)
    registry.archiveReferencesSet(table._identifier, info)

    if way >= 3:
        tracker = engine.dependency_tracker
        internal = 1 + max(
            each.internal_owner_id for each in tracker.owner_id_map.map_entry
        )
        base = readUuidValue(owner.formula_owner_uid)
        runner = buildOwner(base, internal, table._identifier)
        runner.ClearField("formula_owner")
        runner.owner_kind = rowsHiddenKind
        setUuid(runner.formula_owner_uid, base + rowsHiddenKind)
        for row in range(table.rowCount):
            edges = runner.cell_dependencies.cell_record.add(
                row=row, column=1
            ).expanded_edges
            edges.edge_with_owner_rows.append(row)
            edges.edge_with_owner_columns.append(1)
            edges.internal_owner_id_for_edge.append(owner.internal_formula_owner_id)
        runnerId = registry.identifierBuild()
        registry.archiveAdd(
            registry.component(engineId), buildArchive(runnerId, runner), runner
        )
        tracker.formula_owner_dependencies.add(identifier=runnerId)
        entry = tracker.owner_id_map.map_entry.add(internal_owner_id=internal)
        setUuidWords(entry.owner_id, base + rowsHiddenKind)
        tracker.number_of_formulas += table.rowCount
        registry.archiveReferencesSet(engineId, engine)
registry.save()
writePackage(index.package, target)
