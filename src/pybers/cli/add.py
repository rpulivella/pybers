#!/usr/bin/env python3
"""\
`pybers add`: create the named style a reference specifies.

A paragraph style copies each property its text leaves unstated from `--source`, and
a character style states only what its text states. The style prints as `pybers
show` prints it, and the document is saved unless the call is a preview.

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
    composeUsageRefusal,
    findSaveTarget,
    outputOption,
    previewOption,
    reportPybersErrors,
)
from pybers.cli._console import showProgress, statusConsole
from pybers.cli._formats import OutputFormat, outputFormatOption, printResult
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._named import openParsingTypefaces, typefacesOption
from pybers.cli._report import composeOutcome
from pybers.cli.show import NamedStyle, ShownPart, formatShownParts


@click.command("add", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument,
    help="The one named style to create, such as `@paragraph-style::Heading Fira`.",
)
@click.option(
    "--paragraph-style", "paragraphStyle", metavar="STYLE",
    help="The declarations a new paragraph style states, such as `font-weight: 600`.",
)
@click.option(
    "--character-style", "characterStyle", metavar="STYLE",
    help="The declarations a new character style states, such as "
    "`font-slant: italic`.",
)
@click.option(
    "--source", metavar="NAME",
    help="The named paragraph style supplying each property --paragraph-style "
    "leaves unstated.",
)
@typefacesOption
@outputOption
@previewOption
@outputFormatOption
@click.pass_context
def runAdd(
    context: click.Context, file: Path, selector: str, paragraphStyle: str | None,
    characterStyle: str | None, source: str | None, typefacesPath: Path | None,
    output: Path | None, preview: bool, outputFormat: OutputFormat,
) -> None:
    """Create the named style SELECTOR specifies."""
    with reportPybersErrors(context):
        reference = pybers.NamedStyleReference.parse(selector)
    paragraph = reference.kind is pybers.NamedStyleKind.PARAGRAPH
    if (characterStyle if paragraph else paragraphStyle) is not None:
        option = "--character-style" if paragraph else "--paragraph-style"
        raise composeUsageRefusal(
            option, f"states another kind of style than {reference}",
            "Give the option of its kind", pybers.nothingWritten,
        )
    if paragraph and source is None:
        raise composeUsageRefusal(
            str(reference), "is a paragraph style, which copies every property it "
            "leaves unstated", "Give --source NAME", pybers.nothingWritten,
        )
    if not paragraph and source is not None:
        raise composeUsageRefusal(
            "--source", "applies to a paragraph style, and a character style "
            "states only what it changes", "Omit it", pybers.nothingWritten,
        )
    target = findSaveTarget(file, output, preview)
    with reportPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        typefaces = openParsingTypefaces(typefacesPath)
        added: NamedStyle
        if paragraph:
            assert source is not None
            stated = (
                pybers.ParagraphStyle() if paragraphStyle is None
                else pybers.parseParagraphStyle(paragraphStyle, typefaces)
            )
            added = document.paragraphStyleAdd(reference.name, stated, source=source)
        else:
            added = document.characterStyleAdd(reference.name, (
                pybers.CharacterStyle() if characterStyle is None
                else pybers.parseCharacterStyle(characterStyle, typefaces)
            ))
        if target is not None:
            document.save(target, onProgress=onProgress)
    shown: list[ShownPart] = [added]
    printResult(shown, outputFormat,
                lambda each: formatShownParts(each, document))
    statusConsole.print(composeOutcome(True, target, ""))


__all__ = ["runAdd"]
