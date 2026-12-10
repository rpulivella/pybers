# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers add`: create the named style a reference specifies.

A paragraph style copies each property its text leaves unstated from `--source`, and
a character style states only what its text states. The style prints as `pybers
show` prints it, and the document is saved unless the call is a preview.
"""

from pathlib import Path

import click

import pybers
from pybers.cli._common import (
    composeUsageRejection,
    findSaveTarget,
    outputOption,
    previewOption,
    showPybersErrors,
)
from pybers.cli._console import showProgress
from pybers.cli._formats import (
    OutputFormat,
    outputFormatOption,
    showResult,
    showStatus,
)
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._named import openParsingTypefaces, typefacesOption
from pybers.cli._report import composeOutcome, formatSkip
from pybers.cli.show import ShownPart, formatShownParts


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
    with showPybersErrors(context):
        reference = pybers.NamedStyleReference.parse(selector)
    paragraph = reference.kind is pybers.NamedStyleKind.PARAGRAPH
    if (characterStyle if paragraph else paragraphStyle) is not None:
        option = "--character-style" if paragraph else "--paragraph-style"
        raise composeUsageRejection(
            option, f"states another kind of style than {reference}",
            "Give the option of its kind", pybers.nothingWritten,
        )
    if paragraph and source is None:
        raise composeUsageRejection(
            str(reference), "is a paragraph style, which copies every property it "
            "leaves unstated", "Give --source NAME", pybers.nothingWritten,
        )
    if not paragraph and source is not None:
        raise composeUsageRejection(
            "--source", "applies to a paragraph style, and a character style "
            "states only what it changes", "Omit it", pybers.nothingWritten,
        )
    target = findSaveTarget(file, output, preview)
    with showPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        typefaces = openParsingTypefaces(typefacesPath)
        added: pybers.ParagraphStyleChange | pybers.CharacterStyleChange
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
    shown: list[ShownPart] = [added.after]
    showResult(shown, outputFormat,
                lambda each: formatShownParts(each, document))
    for skip in added.skipped:
        showStatus(formatSkip(skip))
    showStatus(composeOutcome(True, target, ""))


__all__ = ["runAdd"]
