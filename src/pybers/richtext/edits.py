# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Change a cell's rich text: style the runs of a slice, and find when it is plain.

Each function returns a new `RichText` and leaves the old one intact, for a change to
report as its value before. Adjacent runs of one style merge, and text with no styled
run and a single paragraph style is plain text, as Numbers stores it
(findings-04-text.md).
"""

from collections.abc import Callable
from dataclasses import replace

from pybers.richtext.runs import (
    RichText,
    RichTextParagraph,
    RichTextRun,
    isPartReached,
)
from pybers.style.typography import CharacterStyleApplied, ParagraphStyleApplied

type RunStyleBuilder = Callable[
    [RichTextRun, CharacterStyleApplied | None], CharacterStyleApplied | None
]


def buildPlainRichText(text: str, paragraphStyle: ParagraphStyleApplied) -> RichText:
    """Return plain text as rich text: a paragraph per paragraph break, one plain run.

    This is what a plain cell becomes when part of it is first styled, each paragraph
    taking the style the cell had (findings-04-text.md, `117b` K).
    """
    starts = [0] + [
        position + 1 for position, each in enumerate(text)
        if each == "\n" and position + 1 < len(text)
    ]
    ends = [*starts[1:], len(text)]
    return RichText(
        tuple(
            RichTextParagraph(start, end, paragraphStyle)
            for start, end in zip(starts, ends, strict=True)
        ),
        (RichTextRun(0, len(text)),),
    )


def splitRuns(
    runs: tuple[RichTextRun, ...], start: int, end: int
) -> tuple[RichTextRun, ...]:
    """Return runs cut so that `start` and `end` each fall between two of them."""
    split: list[RichTextRun] = []
    for run in runs:
        cuts = sorted({run.start, run.end, *(
            each for each in (start, end) if run.start < each < run.end
        )})
        split += [
            replace(run, start=first, end=last)
            for first, last in zip(cuts, cuts[1:], strict=False)
        ]
    return tuple(split)


def mergeRuns(runs: tuple[RichTextRun, ...]) -> tuple[RichTextRun, ...]:
    """Return runs with adjacent runs of one style merged, as `118b` A shows."""
    merged: list[RichTextRun] = []
    for run in runs:
        if merged and merged[-1].characterStyle == run.characterStyle:
            merged[-1] = replace(merged[-1], end=run.end)
        else:
            merged.append(run)
    return tuple(merged)


def applyRunStyles(
    richText: RichText, start: int, end: int, build: RunStyleBuilder
) -> RichText:
    """Return rich text in which each run inside a slice takes the style `build` gives.

    `build` is given a run and its current style.
    """
    runs = tuple(
        replace(run, characterStyle=build(run, run.characterStyle))
        if isPartReached(run, slice(start, end)) else run
        for run in splitRuns(richText.runs, start, end)
    )
    return replace(richText, runs=mergeRuns(runs))


def isTextPlain(richText: RichText) -> bool:
    """Report whether no run carries a style and one paragraph style covers the text.

    Numbers then stores a plain string, as `117b` B and `118b` D, E and F show.
    """
    return all(run.characterStyle is None for run in richText.runs) and len({
        (each.paragraphStyle.name, each.paragraphStyle.variation)
        for each in richText.paragraphs
    }) == 1


__all__ = [
    "RunStyleBuilder", "applyRunStyles", "buildPlainRichText", "isTextPlain",
    "mergeRuns", "splitRuns",
]
