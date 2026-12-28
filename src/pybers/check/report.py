# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What a check of a document found, holding nothing the document contains unless asked.

A report is meant to be posted publicly when the document cannot be, so every
field of `Check` is a version, a type identifier, a count, a size, or a location in
pybers's own source. Every sheet and table name is WITHHELD unless a caller asks
for names, which are never meant for posting. A font is named, since its name is the
font's and not the document's.
"""

from dataclasses import dataclass, field

from ..absence import UNDETERMINED, WITHHELD
from ..typeface.fonts import TypefaceSource


@dataclass(frozen=True, slots=True)
class NumbersVersion:
    """A release of Numbers, as its version and the build that carries it."""

    version: str
    build: str


@dataclass(frozen=True, slots=True)
class CheckEnvironment:
    """What pybers is running on. `pybersVersion` is UNDETERMINED when not installed."""

    pybersVersion: str | UNDETERMINED
    pythonVersion: str
    protobufVersion: str
    operatingSystem: str


@dataclass(frozen=True, slots=True)
class CheckFailure:
    """Why pybers could not open a document, and where in pybers it stopped.

    `message` is WITHHELD for an error pybers does not raise itself, because its
    text was never audited and may quote the document. `error` is the exception itself,
    omitted from `repr` and equality, so a caller can raise it with its traceback.
    """

    errorType: str
    message: str | WITHHELD
    frames: tuple[str, ...]
    error: BaseException | None = field(default=None, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class CheckCell:
    """A cell of a type pybers does not recognize, by its address in its table."""

    address: str
    typeCode: int


@dataclass(frozen=True, slots=True)
class CheckTable:
    """One table, its name WITHHELD unless asked for, its size, unrecognized cells."""

    name: str | WITHHELD
    rowCount: int
    colCount: int
    unrecognizedCells: tuple[CheckCell, ...] = ()


@dataclass(frozen=True, slots=True)
class CheckSheet:
    """One sheet, its name WITHHELD unless asked for, its tables in its own order."""

    name: str | WITHHELD
    tables: tuple[CheckTable, ...]


@dataclass(frozen=True, slots=True)
class CheckFont:
    """One font a document uses, and where pybers knows it, or None.

    `source` is None where neither the catalog nor this machine knows the font.
    """

    postScriptName: str
    source: TypefaceSource | None


@dataclass(frozen=True, slots=True)
class CheckStyle:
    """A named style as a check reports it.

    `name` is WITHHELD unless the caller asks for names, and `listed` says whether
    Numbers offers the style in its menu.
    """

    name: str | WITHHELD
    listed: bool


@dataclass(frozen=True, slots=True)
class Check:
    """Whether pybers can read a document, and what a bug report about it needs.

    Both type tables count archives or cells by type identifier. Cell types and
    `sheets` are UNDETERMINED when the document could not be opened.
    `savedBy` is None when the document records no Numbers, and UNDETERMINED when its
    record cannot be read.
    """

    environment: CheckEnvironment
    savedBy: NumbersVersion | UNDETERMINED | None
    failure: CheckFailure | None
    untestedArchiveTypes: frozendict[int, int]
    unrecognizedCellTypes: frozendict[int, int] | UNDETERMINED
    sheets: tuple[CheckSheet, ...] | UNDETERMINED
    paragraphStyles: tuple[CheckStyle, ...] | UNDETERMINED
    characterStyles: tuple[CheckStyle, ...] | UNDETERMINED
    fonts: tuple[CheckFont, ...] | UNDETERMINED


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
]
