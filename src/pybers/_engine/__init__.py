# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The calculation engine: what it knows that a table does not, and what it is told.

Writing back, there are three registers and none of them is optional. Each one is
silent when it is wrong, which is why they live together rather than beside
whichever feature trips over one first. One module per concern: `owners` finds
which owner is which table, `registration` and `ranges` tell the engine what each
formula reads, `remapping` moves what a structural edit moves, and
`recalculation` lists the cells that changed.

Private, and named so. Nothing here belongs to the surface `import pybers` offers,
and nothing here knows a model type.
"""

from .creation import createCalculationEngine
from .dependencies import (
    CellEdge,
    FormulaDependencies,
    RangeEdge,
    SpanEdge,
)
from .owners import (
    TableOwner,
    findCalculationEngine,
    findCalculationEngineHeld,
    findOwnerEntry,
    readTableIdentities,
    readTableOwnerEntries,
    readTableOwnerIds,
)
from .recalculation import (
    readAwaitedCells,
    requestRecalculation,
)
from .registration import (
    addFormulaCells,
    listRegisteredCells,
)
from .remapping import (
    StoredTrackMapping,
    moveOwnerCoordinates,
    moveOwnerCoordinatesByLines,
)

__all__ = [
    "CellEdge",
    "FormulaDependencies",
    "StoredTrackMapping",
    "RangeEdge",
    "SpanEdge",
    "TableOwner",
    "createCalculationEngine",
    "findCalculationEngine",
    "findCalculationEngineHeld",
    "findOwnerEntry",
    "listRegisteredCells",
    "readAwaitedCells",
    "readTableIdentities",
    "readTableOwnerEntries",
    "readTableOwnerIds",
    "addFormulaCells",
    "moveOwnerCoordinates",
    "moveOwnerCoordinatesByLines",
    "requestRecalculation",
]
