# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers move`: move the drawables a selector matches into a sheet or a group.

Each keeps its position, so moving every drawable out of a group ungroups it, and a
group left empty goes. Each moved drawable prints as `pybers show` prints it, each one
skipped prints why on stderr, and the document is saved only when something moved.
"""

from pathlib import Path

import click

import pybers
from pybers.cli._common import (
    findSaveTarget,
    listSelectorCompletions,
    outputOption,
    previewOption,
    showPybersErrors,
)
from pybers.cli._console import showProgress
from pybers.cli._formats import OutputFormat, outputFormatOption, showStatus
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._report import composeOutcome
from pybers.cli.set import listDrawablesChanged, showCellChanges


@click.command("move", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument, shell_complete=listSelectorCompletions,
    help="Drawables to move, such as `Budget::#907626::@drawable`.",
)
@click.argument(
    "destination", cls=PybersArgument, shell_complete=listSelectorCompletions,
    help="Destination sheet or group, such as `Budget` or `Budget::#907626`.",
)
@outputOption
@previewOption
@outputFormatOption
@click.pass_context
def runMove(
    context: click.Context, file: Path, selector: str, destination: str,
    output: Path | None, preview: bool, outputFormat: OutputFormat,
) -> None:
    """Move drawables into a sheet or a group, keeping their positions."""
    target = findSaveTarget(file, output, preview)
    with showPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        moved = document.drawablesMove(selector, destination)
        shown = listDrawablesChanged(document, moved)
        if target is not None and moved.changed:
            document.save(target, onProgress=onProgress)
    showCellChanges(
        document, pybers.CellChanges((), moved.skipped), shown, outputFormat
    )
    showStatus(composeOutcome(moved.changed, target, "already there"))


__all__ = ["runMove"]
