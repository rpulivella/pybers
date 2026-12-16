# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The parts relying on a named style or a font, as `document.dependentsFind` returns them.

A dependent falls back rather than breaks when what it relies on goes, as a removed
style's dependents take its replacement. One formatter writes each as a person reads
it, so a rejection and `pybers show` name a dependent alike: by its reference where one
reaches it, so it pastes back as a selector, and in words where none does.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from pybers.addressing.ranges import SelectionMatch


class PartDependentKind(StrEnum):
    """What kind of part relies on a named style or a font."""

    NAMED_STYLE = "named-style"
    CELL = "cell"
    TEXT_SPAN = "text-span"
    TABLE = "table"
    TABLE_PRESET = "table-preset"
    TEXT_BOX_PRESET = "text-box-preset"
    SHAPE_PRESET = "shape-preset"
    LINE_PRESET = "line-preset"
    THEME = "theme"
    DRAWABLE = "drawable"
    HEADER_FOOTER = "header-footer"
    UNREADABLE = "unreadable"


@dataclass(frozen=True, slots=True)
class PartDependent:
    """One part relying on a named style or a font.

    `reference` is the part's, or the cell holding a span of text, and None where no
    reference reaches it, a header or footer's being its sheet.
    """

    kind: PartDependentKind
    reference: SelectionMatch | None = None


@dataclass(frozen=True, slots=True)
class FontDependents:
    """A font a document's styles state, by its PostScript name, and its dependents."""

    font: str
    dependents: tuple[PartDependent, ...]


@dataclass(frozen=True, slots=True)
class PartDependentShown:
    """A dependent as a person reads it, and whether it pastes back as a selector."""

    text: str
    pastesBack: bool


def formatPartDependent(dependent: PartDependent) -> PartDependentShown:
    """Return a dependent as its reference, or in words where none reaches it."""
    match dependent.kind:
        case PartDependentKind.TEXT_SPAN:
            return PartDependentShown(
                f"a span of text in {dependent.reference}", False
            )
        case (
            PartDependentKind.TABLE_PRESET | PartDependentKind.TEXT_BOX_PRESET
            | PartDependentKind.SHAPE_PRESET | PartDependentKind.LINE_PRESET
        ):
            preset = dependent.kind.value.replace("-", " ")
            return PartDependentShown(f"the theme's {preset}", False)
        case PartDependentKind.THEME:
            return PartDependentShown("the theme's captions", False)
        case PartDependentKind.HEADER_FOOTER:
            return PartDependentShown(
                f"a header or footer of {dependent.reference}", False
            )
        case PartDependentKind.UNREADABLE:
            return PartDependentShown("a part pybers cannot read", False)
        case _:
            return PartDependentShown(str(dependent.reference), True)


def formatPartDependents(
    dependents: Sequence[PartDependent],
) -> list[PartDependentShown]:
    """Return each dependent as a person reads it, the unreadable ones counted once."""
    shown = list(dict.fromkeys(
        formatPartDependent(each) for each in dependents
        if each.kind is not PartDependentKind.UNREADABLE
    ))
    others = sum(each.kind is PartDependentKind.UNREADABLE for each in dependents)
    if others == 1:
        shown.append(PartDependentShown("another part of the document", False))
    elif others:
        shown.append(
            PartDependentShown(f"{others} other parts of the document", False)
        )
    return shown


__all__ = [
    "FontDependents",
    "PartDependent",
    "PartDependentKind",
    "PartDependentShown",
    "formatPartDependent",
    "formatPartDependents",
]
