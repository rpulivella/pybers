#!/usr/bin/env python3
"""\
What every verb acting on named styles shares: their kinds, the library call each
kind takes, and the skip of a part an option given does not change.

Private. Part of the command line.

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

from collections.abc import Sequence
from pathlib import Path

import click

import pybers
from pybers.cli.show import NamedStyle, readShownTypefaces

typefacesOption = click.option(
    "--typefaces", "typefacesPath", metavar="PATH",
    type=click.Path(exists=True, path_type=Path),
    help="Choose a style's fonts among a font file's or a folder's, not the "
    "typefaces pybers knows.",
)


def findMatchKind(match: pybers.SelectionMatch) -> str:
    """Return the kind of part a match is, as a skip names it."""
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


def openParsingTypefaces(path: Path | None) -> pybers.Typefaces:
    """Return the typefaces a style's text chooses its font among."""
    if path is None:
        return readShownTypefaces()
    return pybers.openTypefaces(path)


def updateNamedStyle(
    document: pybers.Document, reference: pybers.NamedStyleReference, text: str,
    typefaces: pybers.Typefaces,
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
