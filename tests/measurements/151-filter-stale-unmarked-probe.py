# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 151-filter-stale-unmarked-probe, `149` with no cell marked for recalculation.

pybers marks every cell it edits and offers no call that leaves one unmarked, so this
empties the marks in the archive. A save by Numbers then shows whether opening alone
applies a filter again. Run from the repository root with `.venv/bin/python3
tests/measurements/151-filter-stale-unmarked-probe.py`.
"""

from pathlib import Path

from pybers._engine.owners import findCalculationEngine
from pybers._engine.recalculation import buildDirtySet, readDirtySet
from pybers._generated import TSCEArchives_pb2 as tsce
from pybers._persistence import readPackage, writePackage
from pybers._persistence.index import ArchiveIndex

target = Path(__file__).with_suffix(".numbers")
index = ArchiveIndex(
    readPackage(target.with_name("149-filter-stale-values-probe.numbers"))
)
marks = findCalculationEngine(index).refs_to_dirty
marked = readDirtySet(index.resolve(marks, tsce.ReferencesToDirtyArchive))
print("marked in 149, by owner, as row and column from 0:", marked)
index.archiveWrite(marks.identifier, buildDirtySet({}))
writePackage(index.package, target)
