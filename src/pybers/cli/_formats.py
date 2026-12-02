# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The formats every command offers, the option that chooses one, and how each is written.

A command passes its result and its own text renderer to `printResult`, and never
builds JSON itself: `--output-format json` is `pybers.formatJsonForm`, the library's one
serializer, so a command's JSON and a script's are the same text. See
`docs/cli-design.md`.
"""

from collections.abc import Callable
from enum import StrEnum

import click
from rich.console import RenderableType

import pybers
from pybers.cli._console import console, statusConsole
from pybers.cli._help import ChoiceOfValues
from pybers.cli._report import Gutter


class OutputFormat(StrEnum):
    """A format every command can print its result in."""

    TEXT = "text"
    JSON = "json"


outputFormatOption = click.option(
    "--output-format", "outputFormat", type=ChoiceOfValues(OutputFormat),
    default=OutputFormat.TEXT, show_default=True,
    help="The format of the printed result.",
)


def printResult[T](
    result: T,
    outputFormat: OutputFormat,
    renderText: Callable[[T], RenderableType],
    *,
    extent: pybers.CellRange | None = None,
) -> None:
    """Print a command's result on stdout in the format asked for.

    `extent` narrows a table to one range, as `pybers.formatJsonForm` takes it.
    """
    if outputFormat is OutputFormat.JSON:
        console.out(pybers.formatJsonForm(result, extent), highlight=False)
    else:
        console.print(Gutter(renderText(result)))


def printStatus(line: RenderableType) -> None:
    """Print `Written:` or `Skipped:` on stderr, in the gutter the result sits in."""
    statusConsole.print(Gutter(line))


__all__ = ["OutputFormat", "outputFormatOption", "printResult", "printStatus"]
