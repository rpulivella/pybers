# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers remove`: remove each named style and drawable matched, or a property of each.

Each cell changed prints as `pybers show` prints it, each part skipped prints why on
stderr, and the document is saved only when something changed and the call was not a
preview.
"""

from pathlib import Path

import click

import pybers
from pybers.cli._common import (
    composeUsageChoiceRejection,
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
)
from pybers.cli._report import composeOutcome, findUnchangedReason
from pybers.cli.set import listDrawablesChanged, showCellChanges
from pybers.cli.show import ShownPart, findPart


@click.command("remove", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument, shell_complete=listSelectorCompletions,
    help=(
        "Named styles or drawables to remove, such as `Budget::@image`, or the cells "
        "and text whose property is removed, such as `Budget::Q3::B2:B9`."
    ),
)
@click.option(
    "--cell-style-property", "cellStyleProperty", metavar="PROPERTY",
    help=(
        "Cell box property to clear, so the cell shows its table's: background, "
        "padding, vertical-align or text-wrap."
    ),
)
@click.option(
    "--paragraph-style-property", "paragraphStyleProperty", metavar="PROPERTY",
    help=(
        "Paragraph property to clear, so the text shows its named style's: font, "
        "font-weight, font-slant, font-size, text-color, letter-spacing, "
        "baseline-shift, text-align, line-height, indent-first-line, indent-left, "
        "indent-right, space-before or space-after."
    ),
)
@click.option(
    "--character-style-property", "characterStyleProperty", metavar="PROPERTY",
    help=(
        "Character property to clear, so the text shows its named styles': font, "
        "font-weight, font-slant, font-size, text-color, text-transform, "
        "letter-spacing, baseline-shift or a font-variant."
    ),
)
@click.option(
    "--replacement", metavar="NAME",
    help=(
        "Named style that replaces a removed one wherever it is used (required while "
        "it is in use)."
    ),
)
@outputOption
@previewOption
@click.option(
    "--extend", is_flag=True,
    help="Grow the table to reach a single cell outside it.",
)
@outputFormatOption
@click.pass_context
def runRemove(
    context: click.Context, file: Path, selector: str,
    cellStyleProperty: str | None, paragraphStyleProperty: str | None,
    characterStyleProperty: str | None, replacement: str | None, output: Path | None,
    preview: bool, extend: bool, outputFormat: OutputFormat,
) -> None:
    """Remove named styles and drawables, or one property of cells and text."""
    properties = [each.value for each in pybers.CellStyleProperty]
    if cellStyleProperty is not None and cellStyleProperty not in properties:
        raise composeUsageChoiceRejection(
            cellStyleProperty, "a cell style property", properties, "remove",
            pybers.nothingWritten,
        )
    textProperties = [each.value for each in pybers.ParagraphStyleProperty]
    if paragraphStyleProperty is not None and (
        paragraphStyleProperty not in textProperties
    ):
        raise composeUsageChoiceRejection(
            paragraphStyleProperty, "a paragraph style property", textProperties,
            "remove", pybers.nothingWritten,
        )
    characterProperties = [
        each.value for each in pybers.ParagraphStyleProperty
        if each.isCharacterProperty
    ]
    if characterStyleProperty is not None and (
        characterStyleProperty not in characterProperties
    ):
        raise composeUsageChoiceRejection(
            characterStyleProperty, "a character style property",
            characterProperties, "remove", pybers.nothingWritten,
        )
    cellProperty = any(each is not None for each in (
        cellStyleProperty, paragraphStyleProperty, characterStyleProperty
    ))
    target = findSaveTarget(file, output, preview)
    with showPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        matches = document.select(selector)
        changes = pybers.CellChanges(())
        if cellStyleProperty is not None:
            changes = document.cellStylePropertyRemove(
                selector, pybers.CellStyleProperty(cellStyleProperty), extend=extend
            )
        celled = any(isCellPart(each) for each in matches)
        texts = {str(each) for each in matches if isDrawableTextPart(each)}
        written = pybers.DrawableChanges(())
        if paragraphStyleProperty is not None:
            paragraph = pybers.ParagraphStyleProperty(paragraphStyleProperty)
            if celled or not texts:
                changes += document.cellParagraphStylePropertyRemove(
                    selector, paragraph, extend=extend
                )
            if texts:
                written += document.drawableParagraphStylePropertyRemove(
                    selector, paragraph
                )
        if characterStyleProperty is not None:
            character = pybers.ParagraphStyleProperty(characterStyleProperty)
            if celled or not texts:
                changes += document.cellCharacterStylePropertyRemove(
                    selector, character
                )
            if texts:
                written += document.drawableCharacterStylePropertyRemove(
                    selector, character
                )
        reassigned: dict[str, tuple[pybers.PartDependent, ...]] = {}
        skipped: list[pybers.PartSkip] = []
        removed: list[ShownPart] = listDrawablesChanged(document, written)
        drawn = {str(each) for each in matches if isDrawablePart(each)}
        if drawn and not cellProperty:
            # Found first, since a removed drawable is no longer in the document.
            shown = {
                str(each): findPart(document, each) for each in matches
                if isinstance(each, pybers.DrawableReference)
            }
            written = document.drawableRemove(selector)
            removed += [shown[str(each.reference)] for each in written.changes]
            skipped += [each for each in written.skipped if each.place in drawn]
        for match in matches:
            match match:
                case pybers.NamedStyleReference(kind=kind) if not cellProperty:
                    ambiguous = findAmbiguousSkip(document, match)
                    if ambiguous is not None:
                        skipped.append(ambiguous)
                        continue
                    reassigned[str(match)] = document.dependentsFind(match)
                    if kind is pybers.NamedStyleKind.PARAGRAPH:
                        removed.append(
                            document.paragraphStyleRemove(match.name, replacement)
                        )
                    else:
                        removed.append(
                            document.characterStyleRemove(match.name, replacement)
                        )
                case pybers.CellReference() | pybers.CellRange() if cellProperty:
                    pass
                case pybers.TextSliceReference() | pybers.DrawableReference() if (
                    paragraphStyleProperty is not None
                    or characterStyleProperty is not None
                ):
                    pass
                case pybers.DrawableReference() | pybers.TableReference() if (
                    not cellProperty
                ):
                    pass
                case _:
                    skipped.append(composeMatchSkip(match))
        # A part the cell call skipped for not being a cell is reported above.
        uncelled = {
            str(each) for each in matches if not isCellPart(each)
        }
        if cellProperty:
            skipped += [each for each in written.skipped if each.place in texts]
        skipped += [each for each in changes.skipped if each.place not in uncelled]
        changed = changes.changed or bool(removed)
        if target is not None and changed:
            document.save(target, onProgress=onProgress)
    showCellChanges(
        document, pybers.CellChanges(changes.changes, tuple(skipped)), removed,
        outputFormat, reassigned,
    )
    showStatus(composeOutcome(
        changed, target,
        findUnchangedReason(matches, changes, skipped, "already clear"),
    ))


__all__ = ["runRemove"]
