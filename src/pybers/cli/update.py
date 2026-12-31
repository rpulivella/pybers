# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers update`: change the properties given on every part a selector matches.

An update keeps every property it does not state, where `pybers set` replaces a part
whole. Each part changed prints as `pybers show` prints it, each part
skipped prints why on stderr, and the document is saved only when something changed
and the call was not a preview.
"""

from pathlib import Path

import click

import pybers
from pybers.cli._common import (
    composeUsageRejection,
    findSaveTarget,
    listSelectorCompletions,
    outputOption,
    previewOption,
    showPybersErrors,
)
from pybers.cli._console import showProgress
from pybers.cli._formats import OutputFormat, outputFormatOption, showStatus
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._named import (
    composeMatchSkip,
    findAmbiguousSkip,
    isCellPart,
    isDrawablePart,
    isDrawableTextPart,
    openParsingTypefaces,
    typefacesOption,
    updateNamedStyle,
)
from pybers.cli._report import composeOutcome, findUnchangedReason
from pybers.cli.set import showCellChanges
from pybers.cli.show import ShownPart, findPart


@click.command("update", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument, shell_complete=listSelectorCompletions,
    help=(
        "Cells, rows, columns, tables, drawables or named styles to update, such as "
        "`Budget::Q3::B2:B9`, `Budget::Q3::3` or `Budget::@shape`."
    ),
)
@click.option(
    "--cell-style", "cellStyle", metavar="STYLE",
    help="Cell box properties to change, as `pybers show` prints them.",
)
@click.option(
    "--table-style", "tableStyle", metavar="STYLE",
    help=(
        "Table lines, banding and section styles to change, as `pybers show` prints "
        "them, such as `table-outline: 1pt solid #000000ff; banded-rows: none`."
    ),
)
@click.option(
    "--track-style", "trackStyle", metavar="STYLE",
    help=(
        "A row's `height: 30pt` or `height: auto`, a column's `width: 90pt`, and "
        "`visibility: collapse` to hide either or `visibility: visible` to show it."
    ),
)
@click.option(
    "--paragraph-style", "paragraphStyle", metavar="STYLE",
    help=(
        "Paragraph properties to change on a named style or on text, such as "
        "`font-size: 13pt`."
    ),
)
@click.option(
    "--character-style", "characterStyle", metavar="STYLE",
    help=(
        "Character properties to change on a named style or on text, such as "
        "`font-weight: bold`."
    ),
)
@click.option(
    "--drawable-style", "drawableStyle", metavar="STYLE",
    help=(
        "Drawable properties to change, as `pybers show` prints them, such as "
        "`left: 72pt; rotate: 15deg`, or an edge or a center, such as "
        "`right-edge: 600pt`, "
        "placed on the sheet. An angle rotates counterclockwise."
    ),
)
@typefacesOption
@outputOption
@previewOption
@click.option(
    "--extend", is_flag=True,
    help="Grow the table to reach a single cell outside it.",
)
@outputFormatOption
@click.pass_context
def runUpdate(
    context: click.Context, file: Path, selector: str, cellStyle: str | None,
    tableStyle: str | None, trackStyle: str | None, paragraphStyle: str | None,
    characterStyle: str | None,
    drawableStyle: str | None, typefacesPath: Path | None, output: Path | None,
    preview: bool, extend: bool, outputFormat: OutputFormat,
) -> None:
    """Change only the properties given, keeping every other."""
    styleTexts = {
        pybers.NamedStyleKind.PARAGRAPH: paragraphStyle,
        pybers.NamedStyleKind.CHARACTER: characterStyle,
    }
    if all(
        each is None for each in (cellStyle, tableStyle, trackStyle, drawableStyle)
    ) and not any(styleTexts.values()):
        raise composeUsageRejection(
            "SELECTOR", "is given with nothing to update", "Provide a --cell-style, a "
            "--table-style, a --track-style, a --drawable-style, a --paragraph-style "
            "or a --character-style",
            pybers.nothingWritten,
        )
    target = findSaveTarget(file, output, preview)
    with showPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        matches = document.select(selector)
        changes = pybers.CellChanges(())
        if cellStyle is not None:
            stated = pybers.parseCellStyle(cellStyle)
            if stated is None:
                raise pybers.CellStyleError(pybers.composeRejection(
                    "The cell style `none`",
                    "cannot be used in an update",
                    "Use `pybers set` to remove the whole style",
                    pybers.nothingWritten,
                ))
            changes = document.cellStyleUpdate(selector, stated, extend=extend)
        celled = any(isCellPart(each) for each in matches)
        texts = {str(each) for each in matches if isDrawableTextPart(each)}
        written = pybers.DrawableChanges(())
        if paragraphStyle is not None:
            paragraph = pybers.parseParagraphStyle(
                paragraphStyle, openParsingTypefaces(typefacesPath)
            )
            if celled or not texts:
                changes += document.cellParagraphStyleUpdate(
                    selector, paragraph, extend=extend
                )
            if texts:
                written += document.drawableParagraphStyleUpdate(selector, paragraph)
        if characterStyle is not None and (celled or texts):
            character = pybers.parseCharacterStyle(
                characterStyle, openParsingTypefaces(typefacesPath)
            )
            if celled:
                changes += document.cellCharacterStyleUpdate(selector, character)
            if texts:
                written += document.drawableCharacterStyleUpdate(selector, character)
        tracks = pybers.TrackChanges(())
        if trackStyle is not None:
            tracks = document.trackStyleUpdate(
                selector, pybers.parseTrackStyle(trackStyle)
            )
        shown: list[ShownPart] = [
            findPart(document, each.reference) for each in tracks.changes
            if each.changed
        ]
        untracked = {each.place: each for each in tracks.skipped}
        skipped: list[pybers.PartSkip] = []
        placed: set[str] = set()
        drawables = {str(each) for each in matches if isDrawablePart(each)}
        if drawableStyle is not None and drawables:
            found = document.drawableStyleUpdate(
                selector, pybers.parseDrawableStyle(drawableStyle)
            )
            placed = {str(each.reference) for each in found.changes if each.changed}
            skipped += [each for each in found.skipped if each.place in drawables]
        placed |= {str(each.reference) for each in written.changes if each.changed}
        skipped += [each for each in written.skipped if each.place in texts]
        # A change to part of a drawable's text prints the whole drawable.
        sliced = {
            str(each.part): each.part for each in matches
            if isinstance(each, pybers.TextSliceReference) and str(each) in texts
            and str(each.part) in placed
        }
        shown += [findPart(document, each) for each in sliced.values()]
        for match in matches:
            match match:
                case pybers.TableReference() if (
                    tableStyle is not None or drawableStyle is not None
                ):
                    table = document.table(match)
                    restyled = tableStyle is not None and table.tableStyleSet(
                        pybers.parseTableStyle(
                            tableStyle, table.tableStyle,
                            openParsingTypefaces(typefacesPath),
                        )
                    ).changed
                    if restyled or str(match) in placed:
                        shown.append(table)
                case pybers.DrawableReference() if any(each is not None for each in (
                    drawableStyle, paragraphStyle, characterStyle
                )):
                    if str(match) in placed:
                        shown.append(findPart(document, match))
                case pybers.NamedStyleReference(kind=kind) if styleTexts[kind]:
                    ambiguous = findAmbiguousSkip(document, match)
                    if ambiguous is not None:
                        skipped.append(ambiguous)
                        continue
                    change = updateNamedStyle(
                        document, match, styleTexts[kind] or "",
                        openParsingTypefaces(typefacesPath),
                    )
                    skipped += change.skipped
                    if change.changed:
                        shown.append(change.after)
                case pybers.CellReference() | pybers.CellRange() if (
                    cellStyle is not None or paragraphStyle is not None
                    or characterStyle is not None
                ):
                    pass
                case pybers.CellReference() | pybers.CellRange() if (
                    trackStyle is not None
                ):
                    if str(match) in untracked:
                        skipped.append(untracked[str(match)])
                case pybers.TextSliceReference() if characterStyle is not None or (
                    paragraphStyle is not None
                ):
                    pass
                case _:
                    skipped.append(composeMatchSkip(match))
        # A part the cell call skipped for not being a cell is reported above.
        uncelled = {
            str(each) for each in matches if not isCellPart(each)
        }
        skipped += [each for each in changes.skipped if each.place not in uncelled]
        changed = changes.changed or bool(shown)
        if target is not None and changed:
            document.save(target, onProgress=onProgress)
    showCellChanges(
        document, pybers.CellChanges(changes.changes, tuple(skipped)), shown,
        outputFormat,
    )
    settled = "already set"
    showStatus(composeOutcome(
        changed, target, settled if tracks.changes
        else findUnchangedReason(matches, changes, skipped, settled)
    ))


__all__ = ["runUpdate"]
