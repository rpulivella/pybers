# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Changing a cell's rich text: styling a slice's runs, and when it turns plain again.

Each function returns a new `RichText`, so what a cell held stays the value a change
reports as its before. Runs of one style merge, and text no run styles and one
paragraph style covers is plain, as Numbers stores it (findings-04-text.md).
"""

from collections.abc import Callable
from dataclasses import replace

from pybers.richtext.runs import RichText, RichTextParagraph, RichTextRun
from pybers.style.typography import CharacterStyleApplied, ParagraphStyleApplied

type RunStyleBuilder = Callable[
    [RichTextRun, CharacterStyleApplied | None], CharacterStyleApplied | None
]


def buildPlainRichText(text: str, paragraphStyle: ParagraphStyleApplied) -> RichText:
    """Return plain text as rich text: a paragraph per break, one unstyled run.

    The shape a plain cell takes the moment part of it is styled, each paragraph
    following the style the cell showed (findings-04-text.md, `117b` K).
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
    """Return runs with each neighbor of the same style joined, as `118b` A shows."""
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
    """Return rich text with each run inside a slice given the style `build` returns.

    `build` receives a run and its style, and returns the style it then follows.
    """
    runs = tuple(
        replace(run, characterStyle=build(run, run.characterStyle))
        if start <= run.start and run.end <= end else run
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
