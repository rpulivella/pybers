# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What every verb acting on named styles shares.

Their kinds, the library call each kind takes, and the skip of a part an option given
does not change.

Private. Part of the command line.
"""

import functools
from collections.abc import Callable, Sequence
from pathlib import Path

import click

import pybers
from pybers.cli.show import NamedStyle, readShownTypefaces

typefacesOption = click.option(
    "--typefaces", "typefacesPath", metavar="PATH",
    type=click.Path(exists=True, path_type=Path),
    help=(
        "Font file or folder that supplies a style's fonts (default: the typefaces "
        "pybers knows)."
    ),
)


def isCellPart(match: pybers.SelectionMatch) -> bool:
    """Report whether a match is a cell, a range or a slice of a cell's text."""
    return isinstance(match, pybers.CellReference | pybers.CellRange) or (
        isinstance(match, pybers.TextSliceReference)
        and isinstance(match.part, pybers.CellReference)
    )


def isDrawableTextPart(match: pybers.SelectionMatch) -> bool:
    """Report whether a match is a drawable other than a table, or part of its text."""
    return isinstance(match, pybers.DrawableReference) or (
        isinstance(match, pybers.TextSliceReference)
        and isinstance(match.part, pybers.DrawableReference)
    )


def isDrawablePart(match: pybers.SelectionMatch) -> bool:
    """Report whether a match is a drawable, a table included."""
    return isinstance(match, pybers.DrawableReference | pybers.TableReference)


def findMatchKind(match: pybers.SelectionMatch) -> str:
    """Return the kind of part a match is, as a skip words it."""
    match match:
        case pybers.NamedStyleReference(kind=kind):
            return kind.value.replace("-", " ")
        case pybers.SheetReference():
            return "sheet"
        case pybers.TableReference():
            return "table"
        case pybers.CellReference():
            return "cell"
        case pybers.CellRange():
            return "range"
        case pybers.FontReference():
            return "font"
        case pybers.TextSliceReference():
            return "slice of text"
        case pybers.DrawableReference():
            return "drawable"


def composeMatchSkip(match: pybers.SelectionMatch) -> pybers.PartSkip:
    """Return the skip of a part no option given changes."""
    return pybers.PartSkip(
        str(match), f"is a {findMatchKind(match)}, which no option given changes"
    )


def findNamedStyles(
    document: pybers.Document, kind: pybers.NamedStyleKind
) -> Sequence[NamedStyle]:
    """Return a document's named styles of one kind."""
    if kind is pybers.NamedStyleKind.PARAGRAPH:
        return document.styles.paragraphStyles
    return document.styles.characterStyles


def findAmbiguousSkip(
    document: pybers.Document, reference: pybers.NamedStyleReference
) -> pybers.PartSkip | None:
    """Return the skip of a name several styles carry, or None for one style."""
    carrying = sum(
        each.name == reference.name
        for each in findNamedStyles(document, reference.kind)
    )
    if carrying < 2:
        return None
    return pybers.PartSkip(
        str(reference), f"is carried by {carrying} {findMatchKind(reference)}s"
    )


def openParsingTypefaces(path: Path | None) -> Callable[[], pybers.Typefaces]:
    """Return what reads the typefaces a style's text chooses its font among, once.

    Read only when the text specifies a font, so a style specifying none reads no
    catalog.
    """
    if path is None:
        return readShownTypefaces
    return functools.cache(lambda: pybers.openTypefaces(path))


def updateNamedStyle(
    document: pybers.Document, reference: pybers.NamedStyleReference, text: str,
    typefaces: Callable[[], pybers.Typefaces],
) -> pybers.ParagraphStyleChange | pybers.CharacterStyleChange:
    """Change the properties a style's text states on one named style."""
    if reference.kind is pybers.NamedStyleKind.PARAGRAPH:
        return document.paragraphStyleUpdate(
            reference.name, pybers.parseParagraphStyle(text, typefaces)
        )
    return document.characterStyleUpdate(
        reference.name, pybers.parseCharacterStyle(text, typefaces)
    )


__all__ = [
    "composeMatchSkip",
    "findAmbiguousSkip",
    "findMatchKind",
    "findNamedStyles",
    "openParsingTypefaces",
    "typefacesOption",
    "updateNamedStyle",
]
