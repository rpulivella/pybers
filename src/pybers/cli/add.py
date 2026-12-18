# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers add`: create the sheet, table, text box, group or named style a selector states.

The selector states the kind of part and its name, `Budget::@table::Q3`, and a text box,
which has no name, its kind alone, `Budget::@text-box`. A paragraph
style copies each property its text leaves unstated from `--source`, and a character
style states only what its text states. The part prints as `pybers show` prints it, and
the document is saved unless the call is a preview.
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
    showStatus,
)
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._named import openParsingTypefaces, typefacesOption
from pybers.cli._report import composeOutcome, formatSkip
from pybers.cli.show import ShownPart, findShownDrawable, showParts

type NewPart = (
    pybers.SheetReference | pybers.TableReference | pybers.NamedStyleReference
    | pybers.DrawableTypeReference
)


# The drawables `add` creates by their type, a table aside, which takes its name.
creatable: frozenset[pybers.DrawableType] = frozenset({
    pybers.DrawableType.TEXT_BOX, pybers.DrawableType.GROUP,
})


def parseNewPart(
    selector: str,
) -> NewPart:
    """Return the one part a selector states by its kind and name."""
    if selector.startswith(("@paragraph-style", "@character-style")):
        return pybers.NamedStyleReference.parse(selector)
    stated = pybers.findStatedPart(selector)
    if isinstance(stated, pybers.DrawableTypeReference) and (
        stated.drawableType not in creatable
    ):
        raise composeUsageRejection(
            f"Creating a drawable of type `{stated.drawableType}`", "is not supported",
            "Provide `@table`, `@text-box` or `@group` instead", pybers.nothingWritten,
        )
    if stated is not None:
        return stated
    raise composeUsageRejection(
        selector, "states no kind of part to create with its name",
        "Write it as `@sheet::Summary`, `Budget::@table::Q3`, `Budget::@text-box` or "
        "`@paragraph-style::Heading`", pybers.nothingWritten,
    )


@click.command("add", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(path_type=Path),
    help="The .numbers document.",
)
@click.argument(
    "selector", cls=PybersArgument,
    help="The kind of part to create and its name: `@sheet::Summary`, "
    "`Budget::@table::Q3` or `@paragraph-style::Heading Fira`. A text box and a group "
    "have no name: `Budget::@text-box`, `Budget::@group`.",
)
@click.argument(
    "content", cls=PybersArgument, required=False,
    help="What a new part holds: a text box's text, or the drawables a group joins, "
    "such as `Budget::@shape`.",
)
@click.option(
    "--rows", type=click.IntRange(min=1), metavar="COUNT",
    help="How many rows a new table holds.",
)
@click.option(
    "--columns", type=click.IntRange(min=1), metavar="COUNT",
    help="How many columns a new table holds.",
)
@click.option(
    "--drawable-style", "drawableStyle", metavar="STYLE",
    help="Where a new table or text box sits, such as `left: 360pt; top: 180pt`. A "
    "`left` not given is 0, and a `top` not given is below everything on the sheet. A "
    "text box also takes a `width`, `auto` to fit its text, and a look, such as "
    "`background: #ffd60aff`.",
)
@click.option(
    "--paragraph-style", "paragraphStyle", metavar="STYLE",
    help="The declarations a new paragraph style states, such as "
    "`font-weight: 600`, or the name of the paragraph style a new text box takes.",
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
    context: click.Context, file: Path, selector: str, content: str | None,
    rows: int | None, columns: int | None, drawableStyle: str | None,
    paragraphStyle: str | None, characterStyle: str | None, source: str | None,
    typefacesPath: Path | None, output: Path | None, preview: bool,
    outputFormat: OutputFormat,
) -> None:
    """Create the sheet, table, text box, group or named style SELECTOR specifies."""
    with showPybersErrors(context):
        reference = parseNewPart(selector)
    isTable = isinstance(reference, pybers.TableReference)
    made = {
        pybers.SheetReference: "sheet", pybers.TableReference: "table",
        pybers.NamedStyleReference: "named style",
        pybers.DrawableTypeReference: "text box",
    }[type(reference)]
    if isinstance(reference, pybers.DrawableTypeReference):
        made = reference.drawableType.noun
    for name, value, kinds in (
        ("CONTENT", content, ("text box", "group")),
        ("--rows", rows, ("table",)),
        ("--columns", columns, ("table",)),
        ("--drawable-style", drawableStyle, ("table", "text box")),
        ("--paragraph-style", paragraphStyle, ("named style", "text box")),
        ("--character-style", characterStyle, ("named style",)),
        ("--source", source, ("named style",)),
    ):
        if value is not None and made not in kinds:
            raise composeUsageRejection(
                name,
                f"applies only to a {' or a '.join(kinds)}",
                "Omit it",
                pybers.nothingWritten,
            )
    if isinstance(reference, pybers.NamedStyleReference):
        addNamedStyle(
            context, file, reference, paragraphStyle, characterStyle, source,
            typefacesPath, output, preview, outputFormat,
        )
        return
    if isTable and (rows is None or columns is None):
        raise composeUsageRejection(
            "A table",
            "requires rows and columns",
            "Provide --rows and --columns",
            pybers.nothingWritten,
        )
    if made == "group" and content is None:
        raise composeUsageRejection(
            "A group", "requires members", "Provide them after the selector",
            pybers.nothingWritten,
        )
    if made == "text box" and content is None:
        raise composeUsageRejection(
            "A text box", "requires text", "Provide it after the selector",
            pybers.nothingWritten,
        )
    target = findSaveTarget(file, output, preview)
    with showPybersErrors(context), showProgress() as onProgress:
        document = pybers.open(file, onProgress=onProgress)
        textBox: pybers.DrawableTextBox | None = None
        shown: ShownPart
        if isinstance(reference, pybers.TableReference):
            assert rows is not None and columns is not None
            shown = document.sheet(reference.sheet).tableAdd(
                reference.name, rows, columns,
                None if drawableStyle is None
                else pybers.parseDrawableStyle(drawableStyle),
            )
        elif made == "group":
            assert isinstance(reference, pybers.DrawableTypeReference)
            assert content is not None
            grouped = document.sheet(reference.sheet).groupAdd(content)
            group = grouped.changes[0].reference
            assert isinstance(group, pybers.DrawableReference)
            shown = findShownDrawable(
                document.sheet(reference.sheet), f"#{group.identifier}"
            )
        elif isinstance(reference, pybers.DrawableTypeReference):
            assert content is not None
            textBox = document.sheet(reference.sheet).textBoxAdd(
                content,
                None if drawableStyle is None
                else pybers.parseDrawableStyle(drawableStyle),
                paragraphStyle,
            )
            shown = findShownDrawable(
                document.sheet(reference.sheet), f"#{textBox.identifier}"
            )
        else:
            if any(each.name == reference.name for each in document.sheets):
                raise pybers.SelectionError(pybers.composeRejection(
                    f"The sheet '{reference}'",
                    "already exists",
                    "Provide another name",
                    pybers.nothingWritten,
                ))
            shown = document.sheetAdd(reference.name)
        if target is not None:
            document.save(target, onProgress=onProgress)
        if textBox is not None and isinstance(reference, pybers.DrawableTypeReference):
            # Read again, since the save places a text box given no place.
            shown = findShownDrawable(
                document.sheet(reference.sheet), f"#{textBox.identifier}"
            )
    showParts([shown], document, outputFormat)
    showStatus(composeOutcome(True, target, ""))


def addNamedStyle(
    context: click.Context, file: Path, reference: pybers.NamedStyleReference,
    paragraphStyle: str | None, characterStyle: str | None, source: str | None,
    typefacesPath: Path | None, output: Path | None, preview: bool,
    outputFormat: OutputFormat,
) -> None:
    """Create a named style, print it, and save the document unless previewing."""
    paragraph = reference.kind is pybers.NamedStyleKind.PARAGRAPH
    if (characterStyle if paragraph else paragraphStyle) is not None:
        option = "--character-style" if paragraph else "--paragraph-style"
        raise composeUsageRejection(
            option, f"states another kind of style than {reference}",
            "Give the option of its kind", pybers.nothingWritten,
        )
    if paragraph and source is None:
        raise composeUsageRejection(
            "A new paragraph style",
            "requires a source",
            "Provide --source NAME",
            pybers.nothingWritten,
        )
    if not paragraph and source is not None:
        raise composeUsageRejection(
            "--source",
            "applies only to a paragraph style",
            "Omit it",
            pybers.nothingWritten,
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
    showParts([added.after], document, outputFormat)
    for skip in added.skipped:
        showStatus(formatSkip(skip))
    showStatus(composeOutcome(True, target, ""))


__all__ = ["runAdd"]
