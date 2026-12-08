# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The function table `functions-extract.py` writes, read back and compared.

Prints nothing and reads no binary, so a test imports it without Numbers installed.
"""

import ast
from dataclasses import dataclass
from pathlib import Path

from pybers import NumbersFunction, NumbersFunctionAvailability
from tools.local.lib.licenseheader import buildLicenseHeader


@dataclass(frozen=True)
class FunctionTable:
    """An extracted table, and everything a reader needs to judge it."""

    functions: dict[str, NumbersFunction]
    uncovered: tuple[str, ...]
    corroborated: int
    disagreements: tuple[tuple[str, int, int], ...]
    version: str
    build: str


@dataclass(frozen=True)
class TableComparison:
    """How a freshly extracted table differs from the committed one."""

    added: tuple[NumbersFunction, ...]
    removed: tuple[NumbersFunction, ...]
    changed: tuple[tuple[NumbersFunction, NumbersFunction], ...]
    unchangedCount: int


def readCommitted(path: Path) -> dict[str, NumbersFunction] | None:
    """Return the table a file holds, or None when no file is written yet.

    Read as a literal rather than imported, so it reads the file at `path` rather
    than the module Python already loaded.
    """
    if not path.is_file():
        return None
    for statement in ast.parse(path.read_text(), str(path)).body:
        if not isinstance(statement, ast.AnnAssign | ast.Assign):
            continue
        targets = (
            [statement.target] if isinstance(statement, ast.AnnAssign)
            else statement.targets
        )
        named = any(
            isinstance(target, ast.Name) and target.id == "functions"
            for target in targets
        )
        if not named or statement.value is None:
            continue
        return {
            str(name): NumbersFunction(
                str(name),
                None if row[0] is None else int(row[0]),
                int(row[1]), int(row[2]), int(row[3]),
                NumbersFunctionAvailability(row[4]),
            )
            for name, row in ast.literal_eval(statement.value).items()
        }
    return None


def compareTables(
    extracted: dict[str, NumbersFunction], committed: dict[str, NumbersFunction]
) -> TableComparison:
    """Report what a regeneration would change, which is what makes it reviewable."""
    added = tuple(
        function for name, function in sorted(extracted.items())
        if name not in committed
    )
    removed = tuple(
        function for name, function in sorted(committed.items())
        if name not in extracted
    )
    changed = tuple(
        (committed[name], function)
        for name, function in sorted(extracted.items())
        if name in committed and committed[name] != function
    )
    unchanged = sum(
        1 for name, function in extracted.items() if committed.get(name) == function
    )
    return TableComparison(added, removed, changed, unchanged)


def formatModule(table: FunctionTable, destination: Path) -> str:
    """Return the source of the generated module, one line per function."""
    entries = "\n".join(
        f'    "{function.name}": ({function.index}, '
        f"{function.minimumArguments}, {function.maximumArguments}, "
        f'{function.repeatingGroupSize}, "{function.availability}"),'
        for _name, function in sorted(table.functions.items())
    )
    total = len(table.functions) + len(table.uncovered)
    return buildLicenseHeader(destination) + f'''"""\\
Numbers formula functions, by index. Machine output, do not edit.

Written by tools/local/functions_extract.py from Numbers {table.version}
(build {table.build}). A correction made here is destroyed by the next
extraction; correct the extractor instead.

Each row is the index, the minimum argument count, the maximum, the size of the
repeating group that makes the maximum a floor rather than a ceiling, and how
the function may be used. A group of zero means the maximum is exact.

An index of None means the format stores the function as its own node types
rather than as an indexed call. Availability is one of three: offered in the
function browser, reserved with an index and no argument spec so Numbers
refuses the name, or internal, which Numbers uses itself and never offers.

{len(table.functions)} of the {total} functions Numbers names are covered.
"""

functions: dict[str, tuple[int | None, int, int, int, str]] = {{
{entries}
}}
'''
