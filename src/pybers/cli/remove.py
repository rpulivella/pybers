#!/usr/bin/env python3
"""\
`pybers remove`: remove each named style a selector matches, or a cell property.

Each cell changed prints as `pybers show` prints it, each part skipped prints why on
stderr, and the document is saved only when something changed and the call was not a
preview.

UPDATES
2026-12-01  Named styles removed, `--replacement` taking their users, for
            PYB-268.
2026-12-01  Written for PYB-268, from `set --cell-style-remove`.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/12/01"

from pathlib import Path

import click

import pybers
from pybers.cli._common import (
    composeUsageChoiceRefusal,
    findSaveTarget,
    listSelectorCompletions,
    outputOption,
    previewOption,
    reportPybersErrors,
)
from pybers.cli._console import showProgress, statusConsole
from pybers.cli._formats import OutputFormat, outputFormatOption
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._named import composeMatchSkip, findAmbiguousSkip
from pybers.cli._report import composeOutcome
from pybers.cli.set import printCellChanges
from pybers.cli.show import ShownPart


@click.command("remove", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument, shell_complete=listSelectorCompletions,
    help="The named styles to remove, such as `@paragraph-style::Old Body`, or the "
    "cells to remove a property from, such as `Budget::Q3::B2:B9`.",
)
@click.option(
    "--cell-style-property", "cellStyleProperty", metavar="PROPERTY",
    help="One property to clear from each cell's box, so the cell shows what its "
    "table states: background, padding, vertical-align or text-wrap.",
)
@click.option(
    "--replacement", metavar="NAME",
    help="The named style of the same kind each part using a removed style takes, "
    "needed while it is in use.",
)
@outputOption
@previewOption
@click.option(
    "--extend", is_flag=True,
    help="Grow the table when SELECTOR selects one cell lying outside it.",
)
@outputFormatOption
@click.pass_context
def runRemove(
    context: click.Context, file: Path, selector: str,
    cellStyleProperty: str | None, replacement: str | None, output: Path | None,
    preview: bool, extend: bool, outputFormat: OutputFormat,
) -> None:
    """Remove each named style SELECTOR matches, or a property of each cell."""
    properties = [each.value for each in pybers.CellStyleProperty]
    if cellStyleProperty is not None and cellStyleProperty not in properties:
        raise composeUsageChoiceRefusal(
            cellStyleProperty, "a cell style property", properties, "remove",
            pybers.nothingWritten,
        )
    target = findSaveTarget(file, output, preview)
    with reportPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        matches = document.select(selector)
        changes = pybers.CellChanges(())
        if cellStyleProperty is not None:
            changes = document.cellStylePropertyRemove(
                selector, pybers.CellStyleProperty(cellStyleProperty), extend=extend
            )
        removed: list[ShownPart] = []
        reassigned: dict[str, tuple[pybers.PartDependent, ...]] = {}
        skipped: list[pybers.PartSkip] = []
        for match in matches:
            match match:
                case pybers.NamedStyleReference(kind=kind) if cellStyleProperty is None:
                    ambiguous = findAmbiguousSkip(document, match)
                    if ambiguous is not None:
                        skipped.append(ambiguous)
                        continue
                    reassigned[str(match)] = document.dependentsFind(match)
                    if kind is pybers.NamedStyleKind.PARAGRAPH:
                        removed.append(
                            document.paragraphStyleRemove(match.name, replacement)
                        )
                    else:
                        removed.append(
                            document.characterStyleRemove(match.name, replacement)
                        )
                case pybers.CellReference() | pybers.CellRange() if (
                    cellStyleProperty is not None
                ):
                    pass
                case _:
                    skipped.append(composeMatchSkip(match))
        # A part the cell call skipped for not being a cell is reported above.
        uncelled = {
            str(each) for each in matches
            if not isinstance(each, pybers.CellReference | pybers.CellRange)
        }
        skipped += [each for each in changes.skipped if each.place not in uncelled]
        changed = changes.changed or bool(removed)
        if target is not None and changed:
            document.save(target, onProgress=onProgress)
    printCellChanges(
        document, pybers.CellChanges(changes.changes, tuple(skipped)), removed,
        outputFormat, reassigned,
    )
    statusConsole.print(composeOutcome(changed, target, "already clear"))


__all__ = ["runRemove"]
