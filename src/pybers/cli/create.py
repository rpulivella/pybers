# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers create`: make a new document of one empty sheet.

It never replaces a file. The new document's sheets, styles and fonts print as
`pybers check --names` prints them, without what that says for a bug report.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

import click
from rich.console import Group

import pybers
from pybers.cli._common import composeUsageRejection, previewOption, showPybersErrors
from pybers.cli._console import showProgress
from pybers.cli._formats import OutputFormat, outputFormatOption, showResult, showStatus
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._report import composeOutcome, formatLine
from pybers.cli.check import formatCheckContents


@click.command("create", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document to make, at a path where nothing exists.",
)
@click.option(
    "--locale", metavar="LOCALE",
    help="The language and region its values are written in, such as `de_DE`, and this "
    "machine's when not given.",
)
@previewOption
@outputFormatOption
@click.pass_context
def runCreate(
    context: click.Context, file: Path, locale: str | None, preview: bool,
    outputFormat: OutputFormat,
) -> None:
    """Make a new document of one empty sheet."""
    if file.exists():
        raise composeUsageRejection(
            str(file),
            "already exists",
            "Provide a new path",
            pybers.nothingWritten,
        )
    with showPybersErrors(context), showProgress() as onProgress:
        document = pybers.create(locale or pybers.findMachineLocale())
        with TemporaryDirectory() as unkept:
            # A preview is checked as a document too, and goes with its directory.
            path = Path(unkept) / "preview.numbers" if preview else file
            document.save(path, onProgress=onProgress)
            check = pybers.checkDocument(path, names=True)
    showResult(check, outputFormat, lambda shown: Group(
        formatLine("Locale", document.localeIdentifier or "none"),
        formatCheckContents(shown),
    ))
    showStatus(composeOutcome(True, None if preview else file, ""))


__all__ = ["runCreate"]
