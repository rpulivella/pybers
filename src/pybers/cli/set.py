# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers set`: the cells and tables a selector matches, or a document's locale.

The command reads the text into a value and a format, makes one `cellSet` call, and
saves only
when a cell changed and the call was not a preview. Each cell written prints as
`pybers show` prints it, in text and JSON alike, and each part skipped prints why on
stderr.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import click
from rich.text import Text

import pybers
from pybers.cli._common import (
    composeUsageChoiceRejection,
    composeUsageRejection,
    findSaveTarget,
    listSelectorCompletions,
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
from pybers.cli._help import ChoiceOfValues, PybersArgument, PybersCommand
from pybers.cli._named import openParsingTypefaces, typefacesOption
from pybers.cli._report import (
    composeOutcome,
    findUnchangedReason,
    formatLine,
    formatSkip,
)
from pybers.cli.show import ShownPart, formatShownParts

# Spelled out rather than read from the enums, so `--help` never loads the model;
# `test_cli_set_borders` holds each equal to its enum.
borderPositions: tuple[str, ...] = (
    "all", "outer", "outer-top", "outer-right", "outer-bottom", "outer-left",
    "between", "between-rows", "between-columns",
)
borderStyles: tuple[str, ...] = ("solid", "dashed", "dotted", "hidden")


def showCellChanges(
    document: pybers.Document, changes: pybers.CellChanges, parts: list[ShownPart],
    outputFormat: OutputFormat,
    removed: Mapping[str, Sequence[pybers.PartDependent]] | None = None,
) -> None:
    """Print each cell changed once and each other part as `show` does, then skips."""
    shown: list[ShownPart] = [
        document.table(reference.table).cell(reference)
        for reference in dict.fromkeys(each.reference for each in changes.changes)
        if reference.table is not None
    ]
    showResult([*shown, *parts], outputFormat,
                lambda each: formatShownParts(each, document, removed))
    for skip in changes.skipped:
        showStatus(formatSkip(skip))


@dataclass(frozen=True, slots=True)
class DocumentLocale:
    """A document's language and region, under the key its JSON form gives it."""

    localeIdentifier: str | None


def formatLocale(locale: DocumentLocale) -> Text:
    """Return a document's locale as `pybers show` prints it."""
    current = locale.localeIdentifier
    return formatLine("Locale", current or "none")


@click.command("set", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument, required=False,
    shell_complete=listSelectorCompletions,
    help=(
        "The cells to set, such as `Budget::Q3::B4`, `::Q3::B4` for B4 of "
        "every table named Q3, or `Budget::Q*::B2:B9[kind=number]`, left "
        "out with --locale."
    ),
)
@click.argument(
    "value", cls=PybersArgument, required=False,
    help=(
        "The value as text, such as 42, 42 EUR, TRUE, 2026-10-20 09:00, 1h 30m "
        "or any text, each cell keeping its value when it is left out."
    ),
)
@click.option(
    "--as", "kind",
    metavar="KIND",
    help=(
        "Read VALUE as this kind rather than inferring it: number, currency, "
        "boolean, date, duration or text."
    ),
)
@click.option(
    "--time-zone", "timeZone",
    metavar="ZONE",
    help=(
        "Write a date carrying an offset as the wall-clock time in ZONE, "
        "such as America/New_York, rather than the zone pybers is running in."
    ),
)
@click.option(
    "--cell-format", "cellFormat",
    metavar="FORMAT",
    help=(
        "The format each cell shows its value with, as `pybers show` prints "
        "one: automatic, number or text."
    ),
)
@click.option(
    "--cell-control", "cellControl",
    metavar="CONTROL",
    help=(
        "The control each cell presents its value through, as `pybers show` "
        "prints one, or none to remove it."
    ),
)
@click.option(
    "--cell-style", "cellStyle",
    metavar="STYLE",
    help=(
        "The box each cell is drawn in, replacing its whole box, as `pybers "
        "show` prints one: background, padding, vertical-align and text-wrap "
        "as CSS, or none to remove it."
    ),
)
@click.option(
    "--paragraph-style", "paragraphStyle",
    metavar="STYLE",
    help=(
        "The paragraph style each cell's text follows, replacing its own, as "
        "`pybers show` prints one: a named style, then any declarations "
        "overriding it, such as `Heading; font-weight: bold`; declarations "
        "alone over the section's style; or none to remove it."
    ),
)
@click.option(
    "--character-style", "characterStyle",
    metavar="STYLE",
    help=(
        "The character style each matched text takes, replacing its own, such as "
        "`Emphasis` or `Emphasis; font-weight: bold`; declarations alone, such as "
        "`font-weight: bold`; or none to return it to its paragraph's style. Give "
        "part of a cell's text as SELECTOR with :slice(6:13) or :text(\"ipsum\")."
    ),
)
@typefacesOption
# Text rather than the enum, so `--help` never loads the model.
@click.option(
    "--border",
    metavar="POSITION",
    help=(
        "Draw borders on the one block SELECTOR selects, at this part of it: "
        "all, outer, outer-top, outer-right, outer-bottom, outer-left, "
        "between, between-rows or between-columns."
    ),
)
@click.option(
    "--border-style", "borderStyle",
    metavar="STYLE",
    help=(
        "The --border line, solid when left out: solid, dashed, dotted, hidden "
        "to draw nothing and hide the table's line, or none to remove the "
        "borders."
    ),
)
@click.option(
    "--border-width", "borderWidth",
    metavar="LENGTH",
    help="The --border line's width, such as 1pt, and 0.35pt when left out.",
)
@click.option(
    "--border-color", "borderColor",
    metavar="COLOR",
    help=(
        "The --border line's color, as `pybers show` prints one, such as "
        "#ff0000ff, and black when left out."
    ),
)
@click.option(
    "--locale",
    metavar="LOCALE",
    help=(
        "The document's language and region, such as de_DE or en_GB, given "
        "with no SELECTOR."
    ),
)
@click.option(
    "--conflict",
    type=ChoiceOfValues(pybers.CellFormatConflict),
    default=pybers.CellFormatConflict.REJECT, show_default=True,
    help=(
        "What a --cell-format that cannot show a cell's value does: reject the "
        "write, or give that cell the Automatic format and say so."
    ),
)
@outputOption
@previewOption
@click.option(
    "--extend", is_flag=True,
    help="Grow the table when SELECTOR selects one cell lying outside it.",
)
@outputFormatOption
@click.pass_context
def runSet(
    context: click.Context,
    file: Path,
    selector: str | None,
    value: str | None,
    kind: str | None,
    timeZone: str | None,
    cellFormat: str | None,
    cellControl: str | None,
    cellStyle: str | None,
    paragraphStyle: str | None,
    characterStyle: str | None,
    typefacesPath: Path | None,
    border: str | None,
    borderStyle: str | None,
    borderWidth: str | None,
    borderColor: str | None,
    locale: str | None,
    conflict: pybers.CellFormatConflict,
    extend: bool,
    output: Path | None,
    preview: bool,
    outputFormat: OutputFormat,
) -> None:
    """Set what SELECTOR matches, or with --locale the document's locale."""
    cellParts = (value, cellFormat, cellControl, cellStyle, paragraphStyle)
    everyPart = (*cellParts, characterStyle, border)
    if locale is not None:
        if selector is not None or any(part is not None for part in everyPart):
            raise composeUsageRejection(
                "--locale", "sets the whole document, so it takes no SELECTOR and "
                "nothing else to set", "Give --locale alone", pybers.nothingWritten,
            )
        setLocale(context, file, locale, output, preview, outputFormat)
        return
    if selector is None:
        raise composeUsageRejection(
            "SELECTOR", "is missing", "Give a SELECTOR, or --locale",
            pybers.nothingWritten,
        )
    if border is None and any(
        part is not None for part in (borderStyle, borderWidth, borderColor)
    ):
        raise composeUsageRejection(
            "--border-style, --border-width and --border-color", "describe a "
            "--border, and none is given", "Give --border POSITION",
            pybers.nothingWritten,
        )
    if all(part is None for part in everyPart):
        raise composeUsageRejection(
            "SELECTOR", "is given with nothing to set", "Give a VALUE, a "
            "--cell-format, a --cell-control, a --cell-style, a --paragraph-style, "
            "a --character-style or a --border",
            pybers.nothingWritten,
        )
    if border is not None and border not in borderPositions:
        raise composeUsageChoiceRejection(
            border, "a border position", borderPositions, "set", pybers.nothingWritten
        )
    if borderStyle is not None and borderStyle not in ("none", *borderStyles):
        raise composeUsageChoiceRejection(
            borderStyle, "a border style", (*borderStyles, "none"), "set",
            pybers.nothingWritten,
        )
    target = findSaveTarget(file, output, preview)
    with showPybersErrors(context), showProgress() as onProgress:
        document = (
            pybers.open(file, onProgress=onProgress) if timeZone is None
            else pybers.open(file, timeZone=timeZone, onProgress=onProgress)
        )
        changes = pybers.CellChanges(())
        if any(part is not None for part in cellParts):
            changes = document.cellSet(
                selector,
                pybers.UNCHANGED if value is None
                else pybers.parseCellValue(value, kind),
                format=(
                    pybers.UNCHANGED if cellFormat is None
                    else pybers.parseCellFormat(cellFormat)
                ),
                control=(
                    pybers.UNCHANGED if cellControl is None
                    else pybers.parseCellControl(cellControl)
                ),
                cellStyle=(
                    pybers.UNCHANGED if cellStyle is None
                    else pybers.parseCellStyle(cellStyle)
                ),
                paragraphStyle=(
                    pybers.UNCHANGED if paragraphStyle is None
                    else pybers.parseParagraphStyleApplied(
                        paragraphStyle, openParsingTypefaces(typefacesPath)
                    )
                ),
                conflict=conflict,
                extend=extend,
            )
        if characterStyle is not None:
            changes += document.cellCharacterStyleSet(
                selector, pybers.parseCharacterStyleApplied(
                    characterStyle, openParsingTypefaces(typefacesPath)
                ),
            )
        if border is not None:
            drawn = document.cellBordersSet(
                selector, pybers.CellBorderPosition(border),
                style=(
                    pybers.CellBorderStyle.SOLID if borderStyle is None
                    else None if borderStyle == "none"
                    else pybers.CellBorderStyle(borderStyle)
                ),
                width=(
                    None if borderWidth is None
                    else pybers.parseLength(borderWidth, "--border-width")
                ),
                color=None if borderColor is None else pybers.Color.parse(borderColor),
            )
            changes += drawn
        if target is not None and changes.changed:
            document.save(target, onProgress=onProgress)
    showCellChanges(document, changes, [], outputFormat)
    showStatus(composeOutcome(changes.changed, target, findUnchangedReason(
        (), changes, changes.skipped, "already set"
    )))


def setLocale(
    context: click.Context, documentPath: Path, identifier: str, output: Path | None,
    preview: bool, outputFormat: OutputFormat,
) -> None:
    """Change a document's locale and print it, saving only a change."""
    target = findSaveTarget(documentPath, output, preview)
    with showPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(documentPath, onProgress=onProgress)
        changed = document.localeSet(identifier).changed
        if target is not None and changed:
            document.save(target, onProgress=onProgress)
    showResult(DocumentLocale(document.localeIdentifier), outputFormat, formatLocale)
    showStatus(
        composeOutcome(changed, target, f"already {document.localeIdentifier}")
    )


__all__ = ["showCellChanges", "runSet"]
