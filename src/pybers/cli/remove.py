#!/usr/bin/env python3
"""\
`pybers remove`: remove one property of every cell a selector matches.

Each cell changed prints as `pybers show` prints it, each part skipped prints why on
stderr, and the document is saved only when something changed and the call was not a
preview.

UPDATES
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
    composeUsageRefusal,
    findSaveTarget,
    listSelectorCompletions,
    outputOption,
    previewOption,
    reportPybersErrors,
)
from pybers.cli._console import showProgress, statusConsole
from pybers.cli._formats import OutputFormat, outputFormatOption
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._report import composeOutcome
from pybers.cli.set import printCellChanges


@click.command("remove", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument, shell_complete=listSelectorCompletions,
    help="The cells to remove from, such as `Budget::Q3::B2:B9`.",
)
@click.option(
    "--cell-style-property", "cellStyleProperty", metavar="PROPERTY",
    help="One property to clear from each cell's box, so the cell shows what its "
    "table states: background, padding, vertical-align or text-wrap.",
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
    cellStyleProperty: str | None, output: Path | None, preview: bool,
    extend: bool, outputFormat: OutputFormat,
) -> None:
    """Remove a property of every cell SELECTOR matches."""
    if cellStyleProperty is None:
        raise composeUsageRefusal(
            "SELECTOR", "is given with nothing to remove",
            "Give a --cell-style-property", pybers.nothingWritten,
        )
    properties = [each.value for each in pybers.CellStyleProperty]
    if cellStyleProperty not in properties:
        raise composeUsageChoiceRefusal(
            cellStyleProperty, "a cell style property", properties, "remove",
            pybers.nothingWritten,
        )
    target = findSaveTarget(file, output, preview)
    with reportPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        changes = document.cellStylePropertyRemove(
            selector, pybers.CellStyleProperty(cellStyleProperty), extend=extend
        )
        if target is not None and changes.changed:
            document.save(target, onProgress=onProgress)
    printCellChanges(document, changes, [], outputFormat)
    statusConsole.print(composeOutcome(changes.changed, target, "already removed"))


__all__ = ["runRemove"]
