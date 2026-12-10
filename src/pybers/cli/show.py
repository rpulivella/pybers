# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers show`: a whole document, or every part a selector matches, in full.

The command opens the document, makes at most one `select` call, and never saves.
Each match prints in full, one after another with a blank line between: a range as its
table narrowed to it, as `formatJsonForm` writes one, and a cell the fields of its JSON
form, in that form's order and under its names, folded onto three lines. A selector's
JSON is always an array of those forms, which `parseJsonForm` reads back.
`tests/test_cli_show.py` fails when the form gains a field this command does not print.
"""

import functools
from collections.abc import Mapping, Sequence
from itertools import groupby
from pathlib import Path

import click
from rich.console import Group, RenderableType
from rich.text import Text

import pybers
from pybers.cli._common import listSelectorCompletions, showPybersErrors
from pybers.cli._console import showProgress
from pybers.cli._formats import (
    OutputFormat,
    outputFormatOption,
    showResult,
    showStatus,
)
from pybers.cli._help import PybersArgument, PybersCommand
from pybers.cli._report import (
    BadgeLevel,
    childIndent,
    fieldGap,
    formatBadge,
    formatCount,
    formatCountShown,
    formatDependentsListed,
    formatFields,
    formatLine,
    formatListed,
    formatParts,
    formatSection,
    formatSegments,
    formatSkip,
    formatYesNo,
    listChildren,
)

type DocumentPart = pybers.Document | pybers.Sheet | pybers.Table | pybers.Cell

# The FILE showing the typefaces pybers knows, so a file of that name is `./typefaces`.
typefacesFile: str = "typefaces"


def formatControl(control: pybers.CellControl | None) -> str:
    """Return a control as its text form, which `pybers set --cell-control` reads."""
    return "none" if control is None else pybers.formatCellControl(control)


def formatCellStyle(cellStyle: pybers.CellStyle | None) -> str:
    """Return a cell style as its text form, which `pybers set --cell-style` reads."""
    shown = None if cellStyle is None else pybers.formatCellStyle(cellStyle)
    return shown or "none"


def formatParagraphStyle(applied: pybers.ParagraphStyleApplied | None) -> str:
    """Return a cell's paragraph style as `pybers set --paragraph-style` reads it."""
    if applied is None:
        return "none"
    # Read only for a font, since reading the typefaces takes a moment.
    font = applied.variation is not None and isinstance(applied.variation.font, str)
    return pybers.formatParagraphStyleApplied(
        applied, readShownTypefaces() if font else None
    )


def formatRichText(
    cell: pybers.Cell, indent: int, within: slice | None = None
) -> Group:
    """Return a cell's rich text: its counts, then each paragraph with its runs beneath.

    A run crossing a paragraph break is listed under each paragraph, cut to it, since
    each part shows its own paragraph's style. Each line starts with the slice it
    covers, which pastes back as a selector. Given `within`, only the paragraphs and
    runs overlapping that slice are listed.
    """
    richText = cell.richText
    if richText is None:
        return Group(formatFields(indent, ("Rich text", "none")))
    text = cell.value if isinstance(cell.value, str) else ""
    span = within or slice(0, len(text))
    inner = indent + childIndent
    lines = []
    for paragraph in richText.paragraphs:
        if not pybers.isPartReached(paragraph, span):
            continue
        reference = pybers.TextSliceReference(
            cell.reference, paragraph.start, paragraph.end
        )
        lines.append(
            formatSegments(inner, "Paragraph", str(reference))
            .append(fieldGap).append_text(formatFields(
                0, ("Paragraph style", formatParagraphStyle(paragraph.paragraphStyle)),
                ("Paragraph style computed", formatComputedText(cell, reference)),
            ))
        )
        for run in richText.runs:
            if not pybers.isPartReached(run, slice(paragraph.start, paragraph.end)) or (
                not pybers.isPartReached(run, span)
            ):
                continue
            piece = pybers.TextSliceReference(
                cell.reference, max(run.start, paragraph.start),
                min(run.end, paragraph.end),
            )
            lines.append(
                formatSegments(inner + childIndent, "Run", str(piece))
                .append(fieldGap).append_text(formatFields(
                    0, ("Text", pybers.formatSliceText(text[piece.textSlice])),
                    ("Character style", "none" if run.characterStyle is None
                     else pybers.formatCharacterStyleApplied(run.characterStyle)),
                    ("Character style computed",
                     formatComputedText(cell, piece, character=True)),
                ))
            )
    return Group(
        formatFields(indent, ("Rich text", ", ".join((
            formatCount(sum(
                pybers.isPartReached(each, span) for each in richText.paragraphs
            ), "paragraph"),
            formatCount(sum(
                pybers.isPartReached(each, span) for each in richText.runs
            ), "run"),
        )))),
        *lines,
    )


def findSliceCell(
    document: pybers.Document, reference: pybers.TextSliceReference
) -> pybers.Cell:
    """Return the cell holding a slice a selector matched."""
    table = reference.cell.table
    assert table is not None
    return document.table(table).cell(reference.cell)


def formatShownSlice(
    document: pybers.Document, reference: pybers.TextSliceReference
) -> Group:
    """Return a slice's line with its text, then each paragraph and run it overlaps."""
    cell = findSliceCell(document, reference)
    text = cell.value if isinstance(cell.value, str) else ""
    within = reference.textSlice
    return Group(
        formatSegments(0, "Slice", str(reference)).append(fieldGap).append_text(
            formatFields(0, ("Text", pybers.formatSliceText(text[within])))
        ),
        formatRichText(cell, childIndent, within),
    )


def formatComputedText(
    cell: pybers.Cell, reference: pybers.TextSliceReference | None = None,
    character: bool = False,
) -> str:
    """Return the properties a cell's text, or a slice of it, shows, its font by name.

    By PostScript name, since every named style states a font and reading the
    typefaces to print a family would slow every cell shown. `character` asks for
    the character style rather than the paragraph style.
    """
    table = cell.table
    if table is None or table.document is None:
        return "none"
    where = cell.address if reference is None else reference
    computed = (
        table.cellCharacterStyleComputed(where) if character
        else table.cellParagraphStyleComputed(where)
    )
    return "; ".join(pybers.formatTextStyle(computed)) or "none"


def formatFormat(cellFormat: pybers.CellFormat | pybers.UNDETERMINED | None) -> str:
    """Return a format as its text form, which `pybers set --cell-format` reads."""
    return "none" if cellFormat is None else pybers.formatCellFormat(cellFormat)


def formatCell(cell: pybers.Cell, indent: int = 0) -> Group:
    """Return a cell's fields of its JSON form, in its order, folded onto lines."""
    presentation = cell.presentation
    text, typeCode = cell.formulaText, cell.unrecognizedTypeCode
    table = cell.table
    computed = None if table is None else table.cellStyleComputed(cell.address)
    inner = indent + childIndent
    return Group(
        formatSegments(indent, "Cell", str(cell.reference)),
        formatFields(
            inner,
            ("Value", pybers.formatTextField(pybers.formatCellValue(cell.value))),
            ("Kind", cell.kind.value),
            ("Formula text", "none" if text is None else text),
            ("Value cached", formatYesNo(cell.valueCached)),
        ),
        formatFields(
            inner,
            ("Format", formatFormat(presentation.format)),
            ("Control", formatControl(presentation.control)),
        ),
        formatFields(inner, ("Cell style", formatCellStyle(cell.cellStyle))),
        formatFields(inner, ("Cell style computed", formatCellStyle(computed))),
        formatFields(
            inner, ("Paragraph style", formatParagraphStyle(cell.paragraphStyle))
        ),
        formatFields(inner, ("Paragraph style computed", formatComputedText(cell))),
        formatRichText(cell, inner),
        formatFields(inner, ("Borders", pybers.formatCellBorders(cell) or "none")),
        formatFields(
            inner,
            ("Unrecognized type code", "none" if typeCode is None else str(typeCode)),
        ),
    )


def listCells(
    table: pybers.Table, extent: pybers.CellRange | None = None
) -> list[pybers.Cell]:
    """Return the cells a table stores, within an extent when one is given, by row."""
    return [
        table.cells[address]
        for address in sorted(table.cells, key=lambda address: address.asRowColumn())
        if extent is None or extent.covers(address)
    ]


def formatTable(table: pybers.Table, indent: int = 0) -> Group:
    """Return a table's size, headers, merges and cell count, its lines, then cells."""
    headers = table.headers
    cells = listCells(table)
    merges = ", ".join(str(merge.extent) for merge in table.mergeRanges)
    return Group(
        formatSegments(
            indent, "Table", str(table.reference),
            f"{formatCount(table.rowCount, 'row')} × "
            f"{formatCount(table.colCount, 'column')}",
            ", ".join(each for each in (
                formatCountShown(headers.headerRows, "header row"),
                formatCountShown(headers.headerColumns, "header column"),
                formatCountShown(headers.footerRows, "footer row"),
            ) if each),
            f"merges {merges}" if merges else "",
            formatCountShown(len(cells), "cell"),
        ),
        formatTableStyleLines(table.tableStyle, indent + childIndent),
        *listChildren([formatCell(cell, indent + childIndent) for cell in cells]),
    )


def formatTableStyleLines(tableStyle: pybers.TableStyle, indent: int) -> Group:
    """Return a table's lines as CSS declarations, one per line under their label.

    Each line pastes back into `pybers update --table-style`.
    """
    return formatListed("Table style", pybers.formatTableStyle(tableStyle), indent)


def formatRange(table: pybers.Table, extent: pybers.CellRange) -> Group:
    """Return a range, qualified by its table, then each cell stored within it."""
    cells = listCells(table, extent)
    return Group(
        formatSegments(0, "Range", str(extent), formatCountShown(len(cells), "cell")),
        *listChildren([formatCell(cell, childIndent) for cell in cells]),
    )


def formatSheet(sheet: pybers.Sheet) -> Group:
    """Return a sheet's name and table count, then each of its tables."""
    count = formatCountShown(len(sheet.tables), "table")
    return Group(
        formatSegments(0, "Sheet", sheet.name, count),
        *listChildren([formatTable(table, childIndent) for table in sheet.tables]),
    )


type NamedStyle = pybers.ParagraphStyleNamed | pybers.CharacterStyleNamed


@functools.cache
def readShownTypefaces() -> pybers.Typefaces:
    """Return the typefaces a style's font prints among, read once per command."""
    with showProgress() as onProgress:
        return pybers.openTypefaces(onProgress=onProgress)


def findStyleReference(named: NamedStyle) -> pybers.NamedStyleReference:
    """Return the reference a named style prints as, so it pastes back."""
    kind = (
        pybers.NamedStyleKind.PARAGRAPH if isinstance(named, pybers.ParagraphStyleNamed)
        else pybers.NamedStyleKind.CHARACTER
    )
    return pybers.NamedStyleReference(kind, named.name)


def formatDependents(dependents: Sequence[pybers.PartDependent]) -> RenderableType:
    """Return a part's dependents under `Dependents:`, one per line, or none."""
    if not dependents:
        return formatFields(childIndent, ("Dependents", "none"))
    return formatDependentsListed(pybers.formatPartDependents(dependents), childIndent)


def findDependentsShown(
    document: pybers.Document,
    reference: pybers.NamedStyleReference | pybers.FontReference,
) -> tuple[pybers.PartDependent, ...]:
    """Return a part's dependents, a spinner showing while the document is walked."""
    with showProgress() as onProgress:
        return document.dependentsFind(reference, onProgress=onProgress)


def formatNamedStyle(
    named: NamedStyle, document: pybers.Document,
    dependents: Sequence[pybers.PartDependent] | None = None,
) -> Group:
    """Return a named style's line, its declarations and its dependents.

    `dependents` are the ones it had, for a style just removed, which has none now.
    """
    declarations = pybers.formatTextStyle(named.properties, readShownTypefaces())
    badge = None if named.listed else formatBadge("unlisted", BadgeLevel.INFO)
    label = (
        "Paragraph style" if isinstance(named, pybers.ParagraphStyleNamed)
        else "Character style"
    )
    kindStyles = (
        document.styles.paragraphStyles
        if isinstance(named, pybers.ParagraphStyleNamed)
        else document.styles.characterStyles
    )
    carrying = sum(each.name == named.name for each in kindStyles)
    # A name several styles carry specifies none of them, so the line says how many.
    shared = f"carried by {formatCount(carrying, 'style')}" if carrying > 1 else ""
    return Group(
        formatSegments(
            0, label, str(findStyleReference(named)), shared, badge=badge
        ),
        formatListed("Properties", declarations, childIndent) if declarations
        else formatFields(childIndent, ("Properties", "none")),
        formatDependents(
            findDependentsShown(document, findStyleReference(named))
            if dependents is None else dependents
        ),
    )


def formatFontDependents(shown: pybers.FontDependents) -> Group:
    """Return a font's line, its fields as `show typefaces` prints them, dependents."""
    font = readShownTypefaces().font(postScriptName=shown.font)
    reference = str(pybers.FontReference(shown.font))
    if font is None:
        line = formatSegments(
            0, "Font", reference, badge=formatBadge("unknown", BadgeLevel.WARNING)
        )
    else:
        line = formatSegments(0, "Font", reference).append(fieldGap).append_text(
            formatFields(
                0, ("Typeface", font.typeface), ("Weight", str(font.weight)),
                ("Slant", font.slant.value), ("Source", font.source.value),
            )
        )
    return Group(line, formatDependents(shown.dependents))


def formatDocument(document: pybers.Document) -> Group:
    """Return a document's locale, then its sheets and its named styles as sections.

    Each follows its JSON form's order, and listed paragraph styles print first, then
    listed character styles, then every unlisted style.
    """
    styles = document.styles
    named: list[NamedStyle] = [*styles.paragraphStyles, *styles.characterStyles]
    ordered = sorted(named, key=lambda each: not each.listed)
    sections = [
        ("Sheets", [formatSheet(each) for each in document.sheets]),
        ("Named styles", [formatNamedStyle(each, document) for each in ordered]),
    ]
    locale = document.localeIdentifier
    return Group(formatLine("Locale", locale or "none"), *listChildren([
        Group(formatSection(title), formatParts(parts))
        for title, parts in sections if parts
    ]))


def formatPart(part: DocumentPart) -> RenderableType:
    """Return a document, sheet, table or cell as the lines a person reads."""
    match part:
        case pybers.Document():
            return formatDocument(part)
        case pybers.Sheet():
            return formatSheet(part)
        case pybers.Table():
            return formatTable(part)
        case pybers.Cell():
            return formatCell(part)


type ShownPart = (
    DocumentPart | NamedStyle | pybers.FontDependents | pybers.TextSliceReference
    | tuple[pybers.Table, pybers.CellRange]
)


def findPart(document: pybers.Document, match: pybers.SelectionMatch) -> ShownPart:
    """Return the part a match points at, a range as its table and that range.

    A slice of a cell's text stays its reference, since its cell is found when printed.
    """
    match match:
        case pybers.SheetReference():
            return document.sheet(match.name)
        case pybers.TableReference():
            return document.table(match)
        case pybers.CellReference(table=table) if table is not None:
            return document.table(table).cell(match)
        case pybers.CellRange(table=table) if table is not None:
            return (document.table(table), match)
        case pybers.NamedStyleReference(kind=kind, name=name):
            styles = (
                document.styles.paragraphStyles
                if kind is pybers.NamedStyleKind.PARAGRAPH
                else document.styles.characterStyles
            )
            return next(each for each in styles if each.name == name)
        case pybers.FontReference(postScriptName=font):
            return pybers.FontDependents(font, findDependentsShown(document, match))
        case pybers.TextSliceReference():
            return match
        case _:
            pass
    raise AssertionError(f"The match {match!r} belongs to no table.")


def formatShownPart(
    part: ShownPart, document: pybers.Document,
    removed: Mapping[str, Sequence[pybers.PartDependent]],
) -> RenderableType:
    """Return one part as `show` prints it alone, a range as its narrowed table."""
    if isinstance(part, tuple):
        return formatRange(*part)
    if isinstance(part, pybers.ParagraphStyleNamed | pybers.CharacterStyleNamed):
        return formatNamedStyle(
            part, document, removed.get(str(findStyleReference(part)))
        )
    if isinstance(part, pybers.FontDependents):
        return formatFontDependents(part)
    if isinstance(part, pybers.TextSliceReference):
        return formatShownSlice(document, part)
    return formatPart(part)


def formatShownParts(
    parts: list[ShownPart], document: pybers.Document,
    removed: Mapping[str, Sequence[pybers.PartDependent]] | None = None,
) -> Group:
    """Return each part as it prints alone, a blank line between each.

    `removed` holds, by reference, the dependents each style a call removed had.
    """
    return formatParts([
        formatShownPart(part, document, removed or {}) for part in parts
    ])


def formatFont(font: pybers.TypefaceFont) -> Text:
    """Return a font as a part's line, its PostScript name and then its fields."""
    shown = formatSegments(childIndent, "Font", font.postScriptName)
    return shown.append(fieldGap).append_text(formatFields(
        0, ("Name", font.name), ("Weight", str(font.weight)),
        ("Slant", font.slant.value), ("Source", font.source.value),
    ))


def formatFonts(fonts: Sequence[pybers.TypefaceFont]) -> Group:
    """Return each typeface and its font count, its fonts one line each beneath."""
    grouped = [
        (typeface, list(each))
        for typeface, each in groupby(fonts, key=lambda font: font.typeface)
    ]
    families = [
        Group(
            formatSegments(
                0, "Typeface", typeface, formatCount(len(each), "font")
            ),
            *(formatFont(font) for font in each),
        )
        for typeface, each in grouped
    ]
    return formatParts(families)


def isFontPath(path: Path) -> bool:
    """Return whether FILE is a font file, or a folder that is no `.numbers` package."""
    suffix = path.suffix.lower()
    return suffix in pybers.fontSuffixes or (path.is_dir() and suffix != ".numbers")


def showTypefaces(file: str, selector: str | None, outputFormat: OutputFormat) -> None:
    """Print the fonts a selector matches, and each font file skipped on stderr."""
    with showProgress() as onProgress:
        typefaces = pybers.openTypefaces(
            None if file == typefacesFile else file, onProgress=onProgress
        )
    if selector is not None:
        typefaces = pybers.Typefaces(typefaces.select(selector), typefaces.skipped)
    for skip in typefaces.skipped:
        showStatus(formatSkip(skip))
    showResult(typefaces, outputFormat, lambda shown: formatFonts(shown.fonts))


@click.command("show", cls=PybersCommand)
@click.argument(
    "file", cls=PybersArgument, type=click.Path(),
    help="The .numbers document, `typefaces` for the typefaces pybers knows, or a font "
    "file or a folder of them.",
)
@click.argument(
    "selector", cls=PybersArgument, required=False,
    shell_complete=listSelectorCompletions,
    help="What to show: `Budget`, `Budget::Q3`, `::Q3::B2:D5`, `::B4` or "
    "`Budget::Q*[kind=number]` or `@paragraph-style::Body`, each match as it shows "
    "alone, or for typefaces "
    "`Avenir Next::*Demi*` or `*[weight>=600]`.",
)
@outputFormatOption
@click.pass_context
def runShow(
    context: click.Context, file: str, selector: str | None, outputFormat: OutputFormat
) -> None:
    """Show a whole document, or every part SELECTOR matches, or the typefaces."""
    with showPybersErrors(context):
        if file == typefacesFile or isFontPath(Path(file)):
            showTypefaces(file, selector, outputFormat)
            return
        with showProgress() as onProgress:
            document = pybers.open(Path(file), onProgress=onProgress)
        if selector is None:
            showResult(document, outputFormat, formatPart)
            return
        parts = [findPart(document, each) for each in document.select(selector)]
    if outputFormat is OutputFormat.JSON:
        # A slice is written as its whole cell, whose rich text includes its runs.
        parts = [
            findSliceCell(document, each)
            if isinstance(each, pybers.TextSliceReference) else each
            for each in parts
        ]
    showResult(parts, outputFormat, lambda shown: formatShownParts(shown, document))

__all__ = ["runShow"]
