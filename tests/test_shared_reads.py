# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The shared test document reads in conftest.py, and their guard.
"""

import pybers
from conftest import findChangedSharedReads, findDocumentPath, openSharedDocument


def testAChangedSharedDocumentIsFoundAndNoLongerShared() -> None:
    path = findDocumentPath("00-baseline")
    openSharedDocument(path).sheets.append(pybers.Sheet("Added"))

    assert findChangedSharedReads() == [("document", path)]
    assert len(openSharedDocument(path).sheets) == len(pybers.open(path).sheets)


def testAnUnchangedSharedDocumentIsTheSameRead() -> None:
    path = findDocumentPath("00-baseline")

    assert openSharedDocument(path) is openSharedDocument(path)
    assert findChangedSharedReads() == []
