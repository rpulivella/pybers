#!/usr/bin/env python3
"""\
`pybers update`: change the properties given on every part a selector matches.

An update keeps every property it does not state, where `pybers set` replaces a part
whole. Each cell and table changed prints as `pybers show` prints it, each part
skipped prints why on stderr, and the document is saved only when something changed
and the call was not a preview.

UPDATES
2026-12-01  `--paragraph-style` and `--character-style` change named styles, and a
            part no option changes is skipped, for PYB-268.
2026-12-01  Written for PYB-268, from `set --cell-style-update` and
            `set --table-style`.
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
    listSelectorCompletions,
    outputOption,
    previewOption,
    reportPybersErrors,
)
from pybers.cli._console import showProgress, statusConsole
from pybers.cli._formats import OutputFormat, outputFormatOption
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._named import (
    composeMatchSkip,
    findAmbiguousSkip,
    openParsingTypefaces,
    typefacesOption,
    updateNamedStyle,
)
from pybers.cli._report import composeOutcome
from pybers.cli.set import printCellChanges
from pybers.cli.show import ShownPart


@click.command("update", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument, shell_complete=listSelectorCompletions,
    help="The cells, tables or named styles to update, such as "
    "`Budget::Q3::B2:B9`, `Budget::Q3` or `@paragraph-style::Body`.",
)
@click.option(
    "--cell-style", "cellStyle", metavar="STYLE",
    help="The properties of each cell's box to change, as `pybers show` prints "
    "them, every property not given kept.",
)
@click.option(
    "--table-style", "tableStyle", metavar="STYLE",
    help=(
        "The lines each table SELECTOR matches draws, as `pybers show` prints "
        "them: each `width style color` or none, its -width, -style or -color "
        "changing one part, for table-outline, "
        "body-horizontal-gridlines, body-vertical-gridlines, "
        "header-rows-horizontal-gridlines, header-rows-vertical-gridlines, "
        "header-columns-horizontal-gridlines, "
        "header-columns-vertical-gridlines, "
        "footer-rows-horizontal-gridlines, footer-rows-vertical-gridlines, "
        "header-rows-separator, header-columns-separator and "
        "footer-rows-separator; table-title and table-outline-title, yes "
        "or no; banded-rows, a color or none, with banded-rows-background "
        "its color alone; and the -background, -padding, -vertical-align and "
        "-text-wrap of body, header-rows, header-columns and footer-rows, the "
        "box their cells inherit."
    ),
)
@click.option(
    "--paragraph-style", "paragraphStyle", metavar="STYLE",
    help="The declarations to change on each named paragraph style SELECTOR "
    "matches, such as `font-size: 13pt`, every property not given kept.",
)
@click.option(
    "--character-style", "characterStyle", metavar="STYLE",
    help="The declarations to change on each named character style SELECTOR "
    "matches, every property not given kept.",
)
@typefacesOption
@outputOption
@previewOption
@click.option(
    "--extend", is_flag=True,
    help="Grow the table when SELECTOR selects one cell lying outside it.",
)
@outputFormatOption
@click.pass_context
def runUpdate(
    context: click.Context, file: Path, selector: str, cellStyle: str | None,
    tableStyle: str | None, paragraphStyle: str | None, characterStyle: str | None,
    typefacesPath: Path | None, output: Path | None, preview: bool, extend: bool,
    outputFormat: OutputFormat,
) -> None:
    """Change each property given on what SELECTOR matches, keeping every other."""
    styleTexts = {
        pybers.NamedStyleKind.PARAGRAPH: paragraphStyle,
        pybers.NamedStyleKind.CHARACTER: characterStyle,
    }
    if cellStyle is None and tableStyle is None and not any(styleTexts.values()):
        raise composeUsageRefusal(
            "SELECTOR", "is given with nothing to update", "Give a --cell-style, a "
            "--table-style, a --paragraph-style or a --character-style",
            pybers.nothingWritten,
        )
    target = findSaveTarget(file, output, preview)
    with reportPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        matches = document.select(selector)
        changes = pybers.CellChanges(())
        if cellStyle is not None:
            stated = pybers.parseCellStyle(cellStyle)
            if stated is None:
                raise pybers.CellStyleError(pybers.composeRefusal(
                    "The cell style none", "replaces a whole box, and an update "
                    "changes properties", "Give it to pybers set to remove the whole "
                    "box", pybers.nothingWritten,
                ))
            changes = document.cellStyleUpdate(selector, stated, extend=extend)
        shown: list[ShownPart] = []
        skipped: list[pybers.PartSkip] = []
        for match in matches:
            match match:
                case pybers.TableReference() if tableStyle is not None:
                    table = document.table(match)
                    if table.tableStyleSet(
                        pybers.parseTableStyle(tableStyle, table.tableStyle)
                    ).changed:
                        shown.append(table)
                case pybers.NamedStyleReference(kind=kind) if styleTexts[kind]:
                    ambiguous = findAmbiguousSkip(document, match)
                    if ambiguous is not None:
                        skipped.append(ambiguous)
                        continue
                    change = updateNamedStyle(
                        document, match, styleTexts[kind] or "",
                        openParsingTypefaces(typefacesPath),
                    )
                    if change.changed:
                        shown.append(change.after)
                case pybers.CellReference() | pybers.CellRange() if (
                    cellStyle is not None
                ):
                    pass
                case _:
                    skipped.append(composeMatchSkip(match))
        # A part the cell call skipped for not being a cell is reported above.
        uncelled = {
            str(each) for each in matches
            if not isinstance(each, pybers.CellReference | pybers.CellRange)
        }
        skipped += [each for each in changes.skipped if each.place not in uncelled]
        changed = changes.changed or bool(shown)
        if target is not None and changed:
            document.save(target, onProgress=onProgress)
    printCellChanges(
        document, pybers.CellChanges(changes.changes, tuple(skipped)), shown,
        outputFormat,
    )
    statusConsole.print(composeOutcome(changed, target, "already set"))


__all__ = ["runUpdate"]
