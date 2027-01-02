# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The lines and parts every command prints with, so the same fact always reads alike.

A line is `label: value`, and a count's noun agrees with it in number. Everything a
command reports sits one column in, and that gutter holds only each section's marker.
Each component draws through the theme's styles alone. See `docs/cli-design.md`.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from enum import StrEnum
from pathlib import Path

from rich.console import Console, ConsoleOptions, Group, RenderableType
from rich.segment import Segment
from rich.style import Style
from rich.text import Text

import pybers
from pybers.cli._console import TreeCompact

codeSpan: re.Pattern[str] = re.compile(r"`([^`]+)`")


class BadgeLevel(StrEnum):
    """How much a badge or a line asks of the reader, each level one style."""

    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    FAILURE = "failure"


def formatLine(label: str, value: str, level: BadgeLevel | None = None) -> Text:
    """Return `label: value`, the value bold, or in the style of its level."""
    style = "value" if level is None else level.value
    return Text.assemble((f"{label}: ", "label"), (value, style))


# Marks a badge's text, and the marks its edges take where no color draws its padding.
badgeMeta: str = "badge"
badgeMarks: tuple[str, str] = ("‹", "›")


def formatBadge(word: str, level: BadgeLevel) -> Text:
    """Return a word set apart as a badge, `UNRECOGNIZED`, styled by its level.

    The word is upper case and padded in its color, and where no color is drawn
    `Gutter` sets it in marks instead, `‹UNRECOGNIZED›`, so no line ends in a space.
    """
    shown = Text(f" {word.upper()} ", f"badge.{level}")
    shown.stylize(Style(meta={badgeMeta: True}))
    return shown


def applyBadgeMarks(segment: Segment) -> Segment:
    """Return a badge's segment with its padding replaced by marks, any other as is."""
    style = segment.style
    if style is None or not style.meta.get(badgeMeta):
        return segment
    return Segment(f"{badgeMarks[0]}{segment.text.strip()}{badgeMarks[1]}", style)


# How far a part's children sit under it, and the separator between one line's fields.
childIndent: int = 2
segmentGap: str = "  "
fieldGap: str = "   "

class IndentedLine:
    """A renderable set in from the left, every line it wraps onto at the same edge.

    Leading spaces would indent only the first line, so a wrapped value would return
    to the left margin, and `Padding` fills each line with spaces to the width. Text
    that is not wrapped, piped output, keeps leading spaces, and no line ends in a
    space, so nothing pasted carries one.
    """

    def __init__(self, shown: RenderableType, indent: int) -> None:
        self.shown = shown
        self.indent = indent

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> Iterator[RenderableType | Segment]:
        if console.soft_wrap and isinstance(self.shown, Text):
            yield Text(" " * self.indent).append_text(self.shown)
            return
        inner = options.update_width(max(options.max_width - self.indent, 1))
        for line in console.render_lines(self.shown, inner, pad=False):
            # Wrapping at a space, or a table's column padding, leaves one at the end.
            while line and not line[-1].text.rstrip():
                line = line[:-1]
            if line:
                last = line[-1]
                line = [*line[:-1], Segment(last.text.rstrip(), last.style)]
            yield Segment(" " * self.indent)
            yield from line
            yield Segment.line()


def applyIndent(shown: RenderableType, indent: int) -> RenderableType:
    """Return a renderable set `indent` columns in, the one place one is indented."""
    return shown if not indent else IndentedLine(shown, indent)


def formatSegments(
    indent: int, label: str, name: str, *segments: str, badge: Text | None = None,
    fields: Sequence[tuple[str, str]] = (),
) -> RenderableType:
    """Return a part's line: its label and name, then a badge, segments and fields.

    An empty segment is omitted, so a zero count or an empty list prints nothing.
    """
    shown = Text.assemble((f"{label}: ", "heading"), (name, "reference"))
    if badge is not None:
        shown.append(" ").append_text(badge)
    for segment in segments:
        if segment:
            shown.append(segmentGap).append(segment, "value")
    if fields:
        shown.append(fieldGap).append_text(buildFieldsText(fields))
    return applyIndent(shown, indent)


def buildFieldsText(fields: Sequence[tuple[str, str]]) -> Text:
    """Return several labeled fields folded onto one line, unindented."""
    shown = Text()
    for index, (label, value) in enumerate(fields):
        if index:
            shown.append(fieldGap)
        shown.append_text(formatLine(label, value))
    return shown


def formatFields(indent: int, *fields: tuple[str, str]) -> RenderableType:
    """Return several labeled fields folded onto one line, indented `indent` columns."""
    return applyIndent(buildFieldsText(fields), indent)


def formatCountShown(count: int, noun: str, plural: str | None = None) -> str:
    """Return a count with its noun, or nothing when the count is zero."""
    return formatCount(count, noun, plural) if count else ""


def listChildren(children: Sequence[RenderableType]) -> list[RenderableType]:
    """Return each child of a part, a blank line before each."""
    return [shown for child in children for shown in (Text(""), child)]


def formatParts(parts: Sequence[RenderableType]) -> Group:
    """Return parts consecutively, a blank line between each."""
    return Group(*parts[:1], *listChildren(parts[1:]))


def formatSections(
    sections: Iterable[tuple[str, Sequence[RenderableType]]],
) -> list[RenderableType]:
    """Return each section as its title over its parts, omitting a section with none."""
    return [
        Group(formatSection(title), formatParts(parts))
        for title, parts in sections if parts
    ]


def formatNote(text: str, indent: int = 0) -> RenderableType:
    """Return a secondary line, a traceback frame or a step a write skipped."""
    return applyIndent(Text(text, "note"), indent)


def formatHeading(label: str, indent: int = 0) -> RenderableType:
    """Return `Label:` over its following lines."""
    return applyIndent(Text(f"{label}:", "label"), indent)


# A block element, which terminals draw in one cell, where a font can draw `■` wide.
sectionMarker: str = "▌"


class SectionHeading(Text):
    """A section's title, the one line `Gutter` leaves in the gutter's column."""


def formatSection(title: str, value: str | None = None) -> SectionHeading:
    """Return a section's marker and title, `▌Sheets`, then its value if it has one."""
    shown = SectionHeading(f"{sectionMarker}{title}", "heading")
    if value is not None:
        shown.append(": ", "heading").append(value, "value")
    return shown


class Gutter:
    """A command's report indented one column, a column only section markers use.

    Groups are walked so a section heading nested in one still reaches the edge.
    """

    def __init__(self, renderable: RenderableType) -> None:
        self.renderable = renderable

    def leavesList(self, renderable: RenderableType) -> Iterator[RenderableType]:
        """Yield each renderable a group holds, at any depth, in order."""
        if isinstance(renderable, Group):
            for each in renderable.renderables:
                yield from self.leavesList(each)
        else:
            yield renderable

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> Iterator[Segment]:
        inner = options.update_width(max(options.max_width - 1, 1))
        colorless = console.color_system is None or console.no_color
        for leaf in self.leavesList(self.renderable):
            if isinstance(leaf, SectionHeading):
                yield from console.render(leaf, options)
                continue
            for line in Segment.split_lines(console.render(leaf, inner)):
                if colorless:
                    line = [applyBadgeMarks(segment) for segment in line]
                # A blank line stays empty, so nothing pasted ends in a space.
                if any(segment.text for segment in line):
                    yield Segment(" ")
                yield from line
                yield Segment.line()


def formatDependentsListed(
    dependents: Sequence[pybers.PartDependentShown], indent: int = 0
) -> Group:
    """Return `Dependents:` over each dependent, styled as a reference or as a note."""
    return Group(formatHeading("Dependents", indent), *(
        applyIndent(
            Text(each.text, "reference" if each.pastesBack else "note"),
            indent + childIndent,
        )
        for each in dependents
    ))


def formatListed(
    label: str, items: Iterable[str], indent: int = 0, summary: str | None = None
) -> Group:
    """Return a heading, then each item a value on its own line beneath it.

    A summary describes the whole list, so it follows the label on the heading's line.
    """
    return Group(
        formatHeading(label, indent) if summary is None
        else formatFields(indent, (label, summary)),
        *(applyIndent(Text(item, "value"), indent + childIndent) for item in items),
    )


def formatTree(root: Text) -> TreeCompact:
    """Return a tree growing from a root node, its guides drawn as labels are."""
    return TreeCompact(root, guide_style="label")


def formatTreeNode(
    name: str, value: str | None = None, *, badge: Text | None = None
) -> Text:
    """Return a tree node: its name, an optional badge, then a description."""
    shown = Text(name, "value")
    if badge is not None:
        shown.append(" ").append_text(badge)
    if value is not None:
        shown.append(": ", "label").append(value, "value")
    return shown


def formatBadgedNode(name: str, badge: Text, note: str) -> Text:
    """Return a tree's node set apart by a badge, `B7  UNRECOGNIZED  cell type 4`."""
    return Text.assemble((name, "reference"), " ", badge, (f" {note}", "note"))


def formatLiterals(text: str, colored: bool) -> Text:
    """Return help or a message, each span in backticks styled as a literal.

    The backticks are dropped only where the color survives to mark the span.
    """
    shown = Text()
    end = 0
    for found in codeSpan.finditer(text):
        span = found[1] if colored else found[0]
        shown.append(text[end:found.start()]).append(span, "literal")
        end = found.end()
    return shown.append(text[end:])


def formatRejection(command: str, reason: str, colored: bool) -> Text:
    """Return the one line a rejected command prints, `pybers show: …`."""
    return Text.assemble(
        (f"pybers {command}: ", "failure"), formatLiterals(reason, colored)
    )


def composeOutcome(changed: bool, target: Path | None, unchanged: str) -> Text:
    """Return whether a write wrote, and where, or the phrase saying why it did not."""
    if not changed:
        return Text(f"Nothing written: {unchanged}", "note")
    if target is None:
        return Text("Nothing written: previewing only", "note")
    return formatLine("Written", str(target))


def findUnchangedReason(
    matches: Sequence[pybers.SelectionMatch], changes: pybers.CellChanges,
    skipped: Sequence[pybers.PartSkip], settled: str,
) -> str:
    """Return the phrase saying why a write changed nothing.

    `settled` when a matched part already holds what was asked, `every match skipped`
    when every match was skipped, and `nothing matched` otherwise.
    """
    places = {each.place for each in skipped}
    reached = bool(changes.changes) or any(
        str(each) not in places for each in matches
        if not isinstance(each, pybers.CellReference | pybers.CellRange)
    )
    if reached:
        return settled
    return "every match skipped" if skipped else "nothing matched"


def formatUnsupported(table: pybers.Table) -> Text:
    """Return what JSON does not hold of a table, `Unsupported: Budget::Q3  filter`."""
    held = ", ".join(table.unsupported)
    return formatLine("Unsupported", f"{table.reference}{segmentGap}{held}")


def formatSkip(skip: pybers.PartSkip) -> Text:
    """Return a part a call skipped, `Skipped: Budget::Q3::B4  holds a formula`."""
    return formatLine("Skipped", f"{skip.place}{segmentGap}{skip.reason}")


def formatCount(count: int, noun: str, plural: str | None = None) -> str:
    """Return a count with its noun, `1 row` or `10 rows`, `plural` an irregular one."""
    return f"{count} {noun}" if count == 1 else f"{count} {plural or noun + 's'}"


__all__ = [
    "BadgeLevel", "Gutter", "SectionHeading", "childIndent", "composeOutcome",
    "fieldGap", "findUnchangedReason", "formatBadge", "formatBadgedNode",
    "formatDependentsListed",
    "formatCount", "formatCountShown", "formatFields", "formatHeading",
    "formatLine", "formatListed", "formatNote", "formatParts", "formatRejection",
    "formatSection", "formatSections", "formatSegments", "formatSkip",
    "formatUnsupported",
    "formatTree", "formatTreeNode",
    "listChildren", "sectionMarker", "segmentGap",
]
