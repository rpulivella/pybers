#!/usr/bin/env python3
"""\
`pybers rename`: give the one part a selector matches a new name.

A named style keeps everything but its name, its place in Numbers' menu included.
The style prints as `pybers show` prints it, and the document is saved only when the
name changed and the call was not a preview.

UPDATES
2026-12-01  Written for PYB-268.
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
    findSaveTarget,
    listSelectorCompletions,
    outputOption,
    previewOption,
    reportPybersErrors,
)
from pybers.cli._console import showProgress, statusConsole
from pybers.cli._formats import OutputFormat, outputFormatOption, printResult
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._named import findMatchKind
from pybers.cli._report import composeOutcome
from pybers.cli.show import ShownPart, formatShownParts


@click.command("rename", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument, shell_complete=listSelectorCompletions,
    help="The one part to rename, such as `@character-style::Book Title`.",
)
@click.argument(
    "renamed", cls=PybersArgument, metavar="NEW-NAME",
    help="The new name, written plainly rather than as a selector.",
)
@outputOption
@previewOption
@outputFormatOption
@click.pass_context
def runRename(
    context: click.Context, file: Path, selector: str, renamed: str,
    output: Path | None, preview: bool, outputFormat: OutputFormat,
) -> None:
    """Give the one part SELECTOR matches the name NEW-NAME."""
    target = findSaveTarget(file, output, preview)
    with reportPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        matches = document.select(selector)
        if len(matches) != 1 or not isinstance(
            matches[0], pybers.NamedStyleReference
        ):
            raise pybers.SelectionError(pybers.composeRefusal(
                f"`{selector}`", "matches " + (
                    f"a {findMatchKind(matches[0])}, and renaming one is not "
                    "supported" if len(matches) == 1
                    else f"{len(matches)} parts, and a rename takes one"
                ), "Select one named style, such as `@paragraph-style::Body`",
                pybers.nothingWritten,
            ))
        reference = matches[0]
        change = (
            document.paragraphStyleRename(reference.name, renamed)
            if reference.kind is pybers.NamedStyleKind.PARAGRAPH
            else document.characterStyleRename(reference.name, renamed)
        )
        if target is not None and change.changed:
            document.save(target, onProgress=onProgress)
    shown: list[ShownPart] = [change.after]
    printResult(shown, outputFormat,
                lambda each: formatShownParts(each, document))
    statusConsole.print(
        composeOutcome(change.changed, target, f"already named {renamed}")
    )


__all__ = ["runRename"]
