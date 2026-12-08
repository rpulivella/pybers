# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Smoke tests for the pybers object model: the package installs, imports and compares.
"""

import importlib
import pkgutil
import tomllib
from decimal import Decimal
from pathlib import Path
from types import ModuleType

import pytest

import pybers
from conftest import testsDirectory


def iteratePackage(name: str) -> list[ModuleType]:
    """Return every module in a package, so a check can cover all of them."""
    package = importlib.import_module(name)
    found = [package]
    for info in pkgutil.walk_packages(package.__path__, f"{name}."):
        if "_generated" in info.name:
            continue
        found.append(importlib.import_module(info.name))
    return found


def testPackageVersionIsTheOnePyprojectStates() -> None:
    """The package's __version__ is read from its metadata, so pyproject.toml states it
    once."""
    pyproject = tomllib.loads((testsDirectory.parent / "pyproject.toml").read_text())
    assert pybers.__version__ == pyproject["project"]["version"]


def testCellCreatesAndReusesCells() -> None:
    """Table.cell() creates a cell on first access and returns the same one after."""
    table = pybers.Table(name="Table 1", rowCount=1, colCount=1)
    first = table.cell("A1")
    first.value = "hello"
    second = table.cell(pybers.CellReference(1, 1))
    assert second.value == "hello"
    assert first is second


def testDocumentRoundTripsThroughEquality() -> None:
    """A model built twice the same way must compare equal, the baseline every future
    real archive round-trip test (read, write, read again) will build on."""

    def buildDocument() -> pybers.Document:
        table = pybers.Table(name="Table 1", rowCount=1, colCount=1)
        table.cell("A1").value = Decimal("42")
        return pybers.Document(sheets=[pybers.Sheet(name="Sheet 1", tables=[table])])

    assert buildDocument() == buildDocument()


def testEveryErrorThisLibraryRaisesAnswersToOneName() -> None:
    """One `except` clause can be right, which is why the root exists.

    Measured before it did: `ContainerError` escaped `pybers.open` on a file that
    was not a zip, lived in a private package, and was not exported, so the only
    correct clause was `except Exception`.
    """
    for module in iteratePackage("pybers"):
        for name in dir(module):
            found = getattr(module, name)
            if not isinstance(found, type) or not issubclass(found, Exception):
                continue
            if found.__module__.startswith("pybers."):
                assert issubclass(found, pybers.PybersError), (
                    f"{found.__module__}.{name} escapes the root"
                )


def testAnErrorKeepsTheBuiltinItAlreadyAnswered() -> None:
    """Adding the root never took a base away, so an existing `except` still works."""
    assert issubclass(pybers.ReferenceError, ValueError)
    assert issubclass(pybers.SelectionError, LookupError)
    assert issubclass(pybers.ReadError, RuntimeError)
    assert issubclass(pybers.FormulaSyntaxError, pybers.FormulaError)


def testOpeningSomethingThatIsNotADocumentRaisesTheRoot(tmp_path: Path) -> None:
    """The case that found the hole: a file that is not a zip at all."""
    broken = tmp_path / "notadocument.numbers"
    broken.write_bytes(b"this is not a zip")
    with pytest.raises(pybers.PybersError):
        pybers.open(broken)
