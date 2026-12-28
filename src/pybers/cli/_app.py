# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The command registry: the `pybers` Click group, its root options, and every command.
"""

from pathlib import Path
from typing import override

import click

import pybers
from pybers.cli._common import CommandSettings
from pybers.cli._help import writeHelp
from pybers.cli.add import runAdd
from pybers.cli.check import runCheck
from pybers.cli.create import runCreate
from pybers.cli.move import runMove
from pybers.cli.remove import runRemove
from pybers.cli.rename import runRename
from pybers.cli.set import runSet
from pybers.cli.show import runShow
from pybers.cli.update import runUpdate

# What `pybers FILE` runs, so a document always shows something.
defaultCommandArguments: tuple[str, ...] = ("check", "--names")


def isDocumentPath(argument: str) -> bool:
    """Report whether an argument is a path `check` reads, or a missing document."""
    path = Path(argument)
    return path.exists() or path.suffix.lower() == pybers.documentSuffix


class PybersGroup(click.Group):
    """The root command, which routes a first argument naming a document to `check`.

    A file named like a command is reached as `./check`, which names no command, and
    any other first argument is Click's to reject, with the closest command.
    """

    @override
    def resolve_command(
        self, ctx: click.Context, args: list[str]
    ) -> tuple[str | None, click.Command | None, list[str]]:
        """Resolve a command, or `check --names` when the first argument is a path."""
        if args and self.get_command(ctx, args[0]) is None and isDocumentPath(args[0]):
            args = [*defaultCommandArguments, *args]
        return super().resolve_command(ctx, args)

    @override
    def format_help(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        """Write the root command's help through the one renderer."""
        writeHelp(self, ctx, formatter)


@click.pass_context
def runPybers(context: click.Context, debug: bool) -> None:
    """Store the root options for every command to read."""
    context.obj = CommandSettings(debug=debug)


app: PybersGroup = PybersGroup(
    "pybers",
    callback=runPybers,
    params=[click.Option(
        ["--debug"], is_flag=True, envvar="PYBERS_DEBUG", show_envvar=True,
        help="Print an error's full traceback instead of one line.",
    )],
    commands=[
        runAdd, runCheck, runCreate, runMove, runRemove, runRename, runSet, runShow,
        runUpdate,
    ],
    help="Read and write Apple Numbers documents.",
)


__all__ = ["app"]
