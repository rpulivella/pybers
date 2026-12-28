# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The formats every command offers, the option that chooses one, and how each is written.

A command passes its result and its own text renderer to `showResult`, and never
builds JSON itself: `--output-format json` is `pybers.formatJsonForm`, the library's one
serializer, so a command's JSON and a script's are the same text. See
`docs/cli-design.md`.
"""

from collections.abc import Callable, Iterator
from enum import StrEnum

import click
from rich.console import RenderableType

import pybers
from pybers.cli._console import console, statusConsole
from pybers.cli._help import ChoiceOfValues
from pybers.cli._report import Gutter, formatUnsupported


class OutputFormat(StrEnum):
    """A format for a command's printed result."""

    TEXT = "text"
    JSON = "json"


outputFormatOption = click.option(
    "--output-format", "outputFormat", type=ChoiceOfValues(OutputFormat),
    default=OutputFormat.TEXT, show_default=True,
    help="Format of the printed result.",
)


def iterateTables(result: object) -> Iterator[pybers.Table]:
    """Yield each whole table a result holds, which its JSON form writes whole."""
    match result:
        case pybers.Table():
            yield result
        case pybers.Sheet():
            yield from result.tables
        case pybers.Document():
            for sheet in result.sheets:
                yield from sheet.tables
        case list():
            for each in result:
                yield from iterateTables(each)
        case _:
            pass


def showResult[T](
    result: T,
    outputFormat: OutputFormat,
    renderText: Callable[[T], RenderableType],
    *,
    extent: pybers.CellRange | None = None,
) -> None:
    """Print a command's result on stdout in the requested format.

    `extent` narrows a table to one range, as `pybers.formatJsonForm` takes it.
    """
    if outputFormat is OutputFormat.JSON:
        for table in iterateTables(result):
            if table.unsupported:
                showStatus(formatUnsupported(table))
        console.out(pybers.formatJsonForm(result, extent), highlight=False)
    else:
        console.print(Gutter(renderText(result)))


def showStatus(line: RenderableType) -> None:
    """Print `Written:` or `Skipped:` on stderr, in the result's gutter."""
    statusConsole.print(Gutter(line))


__all__ = ["OutputFormat", "outputFormatOption", "showResult", "showStatus"]
