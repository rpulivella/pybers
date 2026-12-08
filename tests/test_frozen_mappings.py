# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every mapping pybers hands out, or keeps as a fixed table, rejects a change.
"""

from collections.abc import Callable, Mapping
from typing import Any

import pytest

import pybers
from conftest import findDocumentPath
from pybers import UNDETERMINED
from pybers._persistence.types import archiveTypeIds, archiveTypes
from pybers.cli._console import themeStyles
from pybers.format._read import formatsByType
from pybers.formula.functions import functionsByIndex, functionsByName
from pybers.formula.syntax import (
    binaryOperators,
    operatorPrecedence,
    operatorSymbols,
    unaryOperators,
)
from pybers.table._read import storedKinds
from pybers.table._records import kindPhrases


def readCheckMappings() -> tuple[Mapping[Any, Any], Mapping[Any, Any]]:
    """Return both type tables of a real check, the cell table included."""
    check = pybers.checkDocument(findDocumentPath("00-baseline"))
    assert check.unrecognizedCellTypes is not UNDETERMINED
    return check.untestedArchiveTypes, check.unrecognizedCellTypes


def readTableIdentities() -> Mapping[Any, Any]:
    """Return the table names a sheet's formulas use, in a document naming others."""
    return pybers.open(findDocumentPath("20-formula-shapes")).sheets[0].tableIdentities


def readCellTableNames() -> Mapping[Any, Any]:
    """Return the table names a cell of that document knows."""
    document = pybers.open(findDocumentPath("20-formula-shapes"))
    return document.sheets[0].tables[0].cell("A1").tableNames


mappingReaders: dict[str, Callable[[], Mapping[Any, Any]]] = {
    "Check.untestedArchiveTypes": lambda: readCheckMappings()[0],
    "Check.unrecognizedCellTypes": lambda: readCheckMappings()[1],
    "archiveTypes": lambda: archiveTypes,
    "archiveTypeIds": lambda: archiveTypeIds,
    "storedKinds": lambda: storedKinds,
    "formatsByType": lambda: formatsByType,
    "kindPhrases": lambda: kindPhrases,
    "binaryOperators": lambda: binaryOperators,
    "unaryOperators": lambda: unaryOperators,
    "operatorSymbols": lambda: operatorSymbols,
    "operatorPrecedence": lambda: operatorPrecedence,
    "functionsByName": lambda: functionsByName,
    "functionsByIndex": lambda: functionsByIndex,
    "themeStyles": lambda: themeStyles,
    "Sheet.tableIdentities": readTableIdentities,
    "Cell.tableNames": readCellTableNames,
}


@pytest.mark.parametrize("name", mappingReaders)
def testMappingIsAFrozendict(name: str) -> None:
    assert type(mappingReaders[name]()) is frozendict


@pytest.mark.parametrize("name", mappingReaders)
def testMappingRejectsAnEntry(name: str) -> None:
    mapping: Any = mappingReaders[name]()
    with pytest.raises(TypeError):
        mapping["added"] = "rejected"
