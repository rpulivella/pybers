# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Check whether pybers can read a document, for a bug report that cannot share it.

`report` holds what a check found and `_read` the walk that finds it. A report
holds versions, type identifiers and counts, and names only when asked for them.
"""

from pybers.check._read import checkDocument
from pybers.check.report import (
    Check,
    CheckCell,
    CheckEnvironment,
    CheckFailure,
    CheckFont,
    CheckSheet,
    CheckStyle,
    CheckTable,
    NumbersVersion,
)

__all__ = [
    "Check",
    "CheckCell",
    "CheckEnvironment",
    "CheckFont",
    "CheckFailure",
    "CheckSheet",
    "CheckStyle",
    "CheckTable",
    "NumbersVersion",
    "checkDocument",
]
