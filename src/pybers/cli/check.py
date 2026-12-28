# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers check FILE`: whether pybers can read a document, what it runs on, and its tree.

The output is meant to be pasted into a public bug report, so it holds nothing from
the document, not even its file name: its sheets and tables show as their kind and
size. `--names` adds the document's own names for the person holding it. Exit status 0
means pybers opened the document, and 1 means it could not, or that the file could not
be checked.
"""

from pathlib import Path

import click
from rich.console import Group, RenderableType

import pybers
from pybers.cli._common import findCommandSettings, showPybersErrors
from pybers.cli._console import TreeCompact, showProgress
from pybers.cli._formats import OutputFormat, outputFormatOption, showResult
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._report import (
    BadgeLevel,
    childIndent,
    formatBadge,
    formatBadgedNode,
    formatCount,
    formatLine,
    formatNote,
    formatSection,
    formatTree,
    formatTreeNode,
)


def formatPybersVersion(found: str | pybers.UNDETERMINED) -> str:
    """Return the pybers version, which an uninstalled pybers cannot determine."""
    return "unknown" if found is pybers.UNDETERMINED else found


def formatNumbersVersion(
    found: pybers.NumbersVersion | pybers.UNDETERMINED | None,
) -> str:
    """Return a Numbers version as `Numbers 15.3.1 (build 7050.1.1-2)`."""
    if found is None:
        return "none"
    if found is pybers.UNDETERMINED:
        return "unknown"
    return f"Numbers {found.version} (build {found.build})"


def formatTypeCounts(
    counts: frozendict[int, int] | pybers.UNDETERMINED,
) -> tuple[str, BadgeLevel | None]:
    """Return type identifiers with their counts, as a warning when there are any."""
    if counts is pybers.UNDETERMINED:
        return "unknown", None
    if not counts:
        return "none", None
    found = ", ".join(f"{typeId} (x{count})" for typeId, count in counts.items())
    return found, BadgeLevel.WARNING


def formatReadable(failure: pybers.CheckFailure | None) -> list[RenderableType]:
    """Return the lines saying whether pybers read the document, and if not, why."""
    if failure is None:
        return [formatLine("Readable", pybers.formatBoolean(True), BadgeLevel.SUCCESS)]
    reason = failure.errorType
    if failure.message is not pybers.WITHHELD:
        reason = f"{reason}: {failure.message}"
    unread = f"{pybers.formatBoolean(False)}, {reason}"
    return [formatLine("Readable", unread, BadgeLevel.FAILURE)] + [
        formatNote(f"at {frame}", childIndent) for frame in failure.frames
    ]


def chooseName(name: str | pybers.WITHHELD, kind: str) -> str:
    """Return a name, or the kind of thing it names when it is withheld."""
    return name if isinstance(name, str) else kind


def formatSheetTree(sheet: pybers.CheckSheet) -> TreeCompact:
    """Return a sheet as a tree of its tables and sizes, unrecognized cells badged."""
    tree = formatTree(formatTreeNode(chooseName(sheet.name, "Sheet")))
    for table in sheet.tables:
        size = (
            f"{formatCount(table.rowCount, 'row')} × "
            f"{formatCount(table.colCount, 'column')}"
        )
        branch = tree.add(formatTreeNode(chooseName(table.name, "Table"), size))
        for cell in table.unrecognizedCells:
            branch.add(formatBadgedNode(
                cell.address, formatBadge("unrecognized", BadgeLevel.WARNING),
                f"cell type {cell.typeCode}",
            ))
    return tree


def formatSheets(
    sheets: tuple[pybers.CheckSheet, ...] | pybers.UNDETERMINED,
) -> list[RenderableType]:
    """Return the sheets section, one tree per sheet holding its tables."""
    if sheets is pybers.UNDETERMINED:
        return [formatSection("Sheets", "unknown")]
    return [formatSection("Sheets"), *(formatSheetTree(sheet) for sheet in sheets)]


def formatStyleCount(styles: tuple[pybers.CheckStyle, ...]) -> str:
    """Return a style count, with its unlisted share: `12 (10 + 2 unlisted)`."""
    unlisted = sum(not each.listed for each in styles)
    if not styles:
        return "none"
    if not unlisted:
        return str(len(styles))
    return f"{len(styles)} ({len(styles) - unlisted} + {unlisted} unlisted)"


def formatStyles(
    label: str, styles: tuple[pybers.CheckStyle, ...] | pybers.UNDETERMINED,
) -> list[RenderableType]:
    """Return a section counting one kind of named style, listing each when asked."""
    if styles is pybers.UNDETERMINED:
        return [formatSection(label, "unknown")]
    return [formatSection(label, formatStyleCount(styles)), *(
        formatTreeNode(each.name, badge=None if each.listed else formatBadge(
            "unlisted", BadgeLevel.INFO
        ))
        for each in styles if isinstance(each.name, str)
    )]


def formatFonts(
    fonts: tuple[pybers.CheckFont, ...] | pybers.UNDETERMINED,
) -> list[RenderableType]:
    """Return the fonts section, one tree node per font."""
    if fonts is pybers.UNDETERMINED:
        return [formatSection("Fonts", "unknown")]
    if not fonts:
        return [formatSection("Fonts", "none")]
    return [formatSection("Fonts"), *(
        formatTreeNode(
            font.postScriptName, "none" if font.source is None else font.source.value
        )
        for font in fonts
    )]


def formatCheckContents(check: pybers.Check) -> Group:
    """Return the sections of a check listing a document's sheets, styles and fonts."""
    return Group(
        *formatSheets(check.sheets),
        *formatStyles("Paragraph styles", check.paragraphStyles),
        *formatStyles("Character styles", check.characterStyles),
        *formatFonts(check.fonts),
    )


def formatCheck(check: pybers.Check) -> Group:
    """Return a check as the lines a bug report pastes."""
    environment = check.environment
    shown: list[RenderableType] = [
        formatLine("pybers", formatPybersVersion(environment.pybersVersion)),
        formatLine("Python", environment.pythonVersion),
        formatLine("protobuf", environment.protobufVersion),
        formatLine("OS", environment.operatingSystem),
        formatLine("Saved with", formatNumbersVersion(check.savedBy)),
        *formatReadable(check.failure),
        formatLine(
            "Untested archive types", *formatTypeCounts(check.untestedArchiveTypes)
        ),
        formatLine(
            "Unrecognized cell types", *formatTypeCounts(check.unrecognizedCellTypes)
        ),
    ]
    return Group(*shown, formatCheckContents(check))


@click.command("check", cls=PybersCommand)
# Not `readable`, so pybers alone rejects a file, with one message and status.
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path, readable=False),
    help="The .numbers document.",
)
@click.option(
    "--names", is_flag=True,
    help=(
        "Also show sheet, table and style names and unrecognized cells' addresses, "
        "which are private."
    ),
)
@outputFormatOption
@click.pass_context
def runCheck(
    context: click.Context, file: Path, names: bool, outputFormat: OutputFormat
) -> None:
    """Report whether pybers can read a document, for a bug report."""
    with showPybersErrors(context), showProgress() as onProgress:
        check = pybers.checkDocument(file, names=names, onProgress=onProgress)
    showResult(check, outputFormat, formatCheck)
    if check.failure is not None:
        if findCommandSettings(context).debug and check.failure.error is not None:
            raise check.failure.error
        raise click.exceptions.Exit(1)


__all__ = ["formatCheck", "formatCheckContents", "runCheck"]
