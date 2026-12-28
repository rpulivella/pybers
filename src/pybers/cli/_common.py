# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What every command shares.

The root options, where a write goes, how a pybers error reaches a person, and what a
selector completes to.

The root callback stores `CommandSettings` on Click's context object, which is
how Click hands a group's options down to its commands.
"""

from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import click
from click.shell_completion import CompletionItem

import pybers
from pybers.cli._console import isColored, statusConsole
from pybers.cli._report import formatLiterals, formatRejection


@dataclass(frozen=True, slots=True)
class CommandSettings:
    """The root options, as every command reads them."""

    debug: bool = False


def findCommandSettings(context: click.Context) -> CommandSettings:
    """Return the root options, or the defaults for a command invoked alone."""
    settings = context.find_object(CommandSettings)
    return settings if settings is not None else CommandSettings()


@contextmanager
def showPybersErrors(context: click.Context) -> Generator[None]:
    """Turn a pybers error into one line on stderr and status 1, unless debugging."""
    try:
        yield
    except pybers.PybersError as exc:
        if findCommandSettings(context).debug:
            raise
        command = str(context.info_name)
        statusConsole.print(formatRejection(
            command, formatRejectionText(exc, command), isColored(statusConsole)
        ))
        raise click.exceptions.Exit(1) from exc


def formatRejectionText(error: pybers.PybersError, command: str) -> str:
    """Return a rejection as a command shows it, saying where choices it omits are."""
    if not error.choices:
        return str(error)
    pointer = (
        "Write a language and a region, such as `de_DE`."
        if isinstance(error, pybers.LocaleError)
        else "`pybers check FILE --names` lists every one."
        if error.choicesInDocument
        else f"`pybers {command} --help` lists every one."
    )
    if error.notDone is None:
        return f"{error} {pointer}"
    notDone = f" {error.notDone}."
    return f"{str(error).removesuffix(notDone)} {pointer}{notDone}"


def formatUsageText(message: str) -> str:
    """Return a usage error's text, its literals styled where the terminal has color.

    Click prints a usage error itself and takes only a string, so the string carries
    the style.
    """
    if not isColored(statusConsole):
        return message
    with statusConsole.capture() as captured:
        statusConsole.print(formatLiterals(message, True), end="", soft_wrap=True)
    return captured.get()


def composeUsageRejection(
    place: str, cause: str, fix: str | None = None, notDone: str | None = None
) -> click.BadParameter:
    """Return a command line's own rejection, the one place one is built.

    Shown only at a shell, so its words may specify options and arguments.
    """
    return click.BadParameter(formatUsageText(
        pybers.composeRejection(place, cause, fix, notDone)
    ))


def composeUsageChoiceRejection(
    given: str, noun: str, choices: Sequence[str], command: str,
    notDone: str | None = None,
) -> click.BadParameter:
    """Return a command line's rejection of a choice, as a library one is shown."""
    rejected = pybers.composeChoiceRejection(
        pybers.PybersError, given, noun, choices, notDone
    )
    return click.BadParameter(formatUsageText(
        formatRejectionText(rejected, command)
    ))


outputOption = click.option(
    "-o", "output", metavar="NEW", type=click.Path(path_type=Path),
    help="Write the changed document to NEW, leaving FILE unchanged.",
)
previewOption = click.option(
    "--preview", is_flag=True, help="Show the change without writing it."
)


def listSelectorCompletions(
    context: click.Context, parameter: click.Parameter, incomplete: str
) -> list[CompletionItem]:
    """Return the sheets, tables and named styles of the FILE typed, as selectors."""
    documentPath = context.params.get("file")
    if documentPath is None:
        return []
    try:
        document = pybers.open(documentPath)
    except pybers.PybersError:
        # A FILE that is not yet a document has nothing to offer.
        return []
    # Styles only after `@`, so a bare Tab offers the sheets and tables a person sees.
    selectors = [
        str(pybers.NamedStyleReference(kind, each.name))
        for kind, styles in (
            (pybers.NamedStyleKind.PARAGRAPH, document.styles.paragraphStyles),
            (pybers.NamedStyleKind.CHARACTER, document.styles.characterStyles),
        )
        for each in styles
    ] if incomplete.startswith("@") else [
        selector
        for sheet in document.sheets
        for selector in (
            str(pybers.SheetReference(sheet.name)),
            *(str(table.reference) for table in sheet.tables),
        )
    ]
    return [
        CompletionItem(each) for each in dict.fromkeys(selectors)
        if each.startswith(incomplete)
    ]


def findSaveTarget(
    documentPath: Path, output: Path | None, preview: bool
) -> Path | None:
    """Return where a writing verb writes, None for a preview, or reject the flags.

    A writing verb changes FILE itself, since the verb is the act. `-o` specifies a
    new document instead, and never one that exists, whatever it is.
    """
    if preview and output is not None:
        raise composeUsageRejection(
            "-o and --preview", "cannot be given together", "Give one of them",
            pybers.nothingWritten,
        )
    if output is not None and output.exists():
        raise composeUsageRejection(
            f"-o {output}",
            "specifies a file that already exists",
            f"Specify a new path, or omit -o to change {documentPath} itself",
            pybers.nothingWritten,
        )
    if preview:
        return None
    return documentPath if output is None else output


__all__ = [
    "CommandSettings",
    "listSelectorCompletions",
    "composeUsageChoiceRejection",
    "composeUsageRejection",
    "findCommandSettings",
    "findSaveTarget",
    "formatRejectionText",
    "outputOption",
    "previewOption",
    "showPybersErrors",
]
