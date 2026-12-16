# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A line: its width in points, its color, its pattern, cap, join and miter limit.

One value serves a cell's border, a table's gridline and outline, and later a shape's
border and a text outline, since Numbers stores each as the same `TSD.StrokeArchive`.
A dash is a list of lengths in multiples of the width, as `43-stroke-dashes` and
`100b-lines` measured. See findings-04-text.md and findings-06-styles.md.
"""

import re
from abc import ABC
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar, cast, final

from pybers._family import FamilyMember, validateFamily
from pybers.color.colors import (
    Color,
    ColorError,
    findNearestFloat32,
    findShortestDecimal,
)
from pybers.errors import PybersError, composeRejection
from pybers.validation import (
    ValueRule,
    buildKindRule,
    buildNumberRule,
    findNumberRejection,
)

# The six lengths `TSD.StrokePatternArchive` holds, of which `count` are live.
strokeDashSlots: int = 6


class StrokeError(PybersError, ValueError):
    """A stroke Numbers cannot store, stating why."""


def readStrokeNumber(name: str, number: object) -> Decimal:
    """Return a number as the Decimal specifying the float32 a stroke stores."""
    rejection = findNumberRejection(f"stroke {name}", number, (int, float, Decimal))
    if rejection is not None:
        raise StrokeError(rejection)
    try:
        return findShortestDecimal(findNearestFloat32(float(cast(Decimal, number))))
    except ColorError as exc:
        raise StrokeError(composeRejection(
            f"The stroke {name} {number}", "is too large for Numbers to store"
        )) from exc


def buildLengthRule(name: str) -> ValueRule:
    """Return the rule of a length that may be zero."""
    return buildNumberRule(name, Decimal(0), fix="Provide 0pt or a greater length")


def raiseRejected(rejection: str | None) -> None:
    """Raise a rule's rejection, since a stroke is judged as it is built."""
    if rejection is not None:
        raise StrokeError(rejection)


class StrokeCap(StrEnum):
    """How a line ends, named as SVG's `stroke-linecap` names it."""

    BUTT = "butt"
    ROUND = "round"
    SQUARE = "square"


class StrokeJoin(StrEnum):
    """How a line turns a corner, named as SVG's `stroke-linejoin` names it."""

    MITER = "miter"
    ROUND = "round"
    BEVEL = "bevel"


class StrokePatternType(StrEnum):
    """What kind of pattern a stroke draws."""

    SOLID = "solid"
    DASH = "dash"
    EMPTY = "empty"
    BRUSH = "brush"
    FRAME = "frame"
    PATTERNED = "patterned"


class StrokePatternBase(FamilyMember, ABC):
    """How a stroke lays its color along its line, identified by its `patternType`."""

    __slots__ = ()
    patternType: ClassVar[StrokePatternType]


@final
@dataclass(frozen=True, slots=True)
class StrokeSolid(StrokePatternBase):
    """An unbroken line."""

    patternType: ClassVar[StrokePatternType] = StrokePatternType.SOLID


@final
@dataclass(frozen=True, slots=True)
class StrokeDash(StrokePatternBase):
    """Dashes and gaps in turn, each length a multiple of the stroke's width.

    A dot is a dash of 0.001 with a round cap, as Numbers draws one.
    """

    patternType: ClassVar[StrokePatternType] = StrokePatternType.DASH
    lengths: tuple[Decimal, ...]
    phase: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        if not 1 <= len(self.lengths) <= strokeDashSlots:
            raise StrokeError(composeRejection(
                f"A dash of {len(self.lengths)} lengths", "is not supported, since "
                f"Numbers stores from 1 to {strokeDashSlots}",
            ))
        lengths = tuple(
            readStrokeNumber("dash length", each) for each in self.lengths
        )
        for each in lengths:
            raiseRejected(buildLengthRule("dash length")(each))
        object.__setattr__(self, "lengths", lengths)
        object.__setattr__(self, "phase", readStrokeNumber("dash phase", self.phase))


@final
@dataclass(frozen=True, slots=True)
class StrokeEmpty(StrokePatternBase):
    """No line, stated, which hides any other line drawn at the same place."""

    patternType: ClassVar[StrokePatternType] = StrokePatternType.EMPTY


@final
@dataclass(frozen=True, slots=True)
class StrokeBrush(StrokePatternBase):
    """A brush stroke Numbers draws by name, randomized by its seed.

    Its stored pattern is solid, so the brush is checked before the pattern is
    believed. `seed` is None where none is stored, as in every brush measured.
    """

    patternType: ClassVar[StrokePatternType] = StrokePatternType.BRUSH
    name: str
    seed: int | None = None


@final
@dataclass(frozen=True, slots=True)
class StrokeFrame(StrokePatternBase):
    """A picture frame, carried as stored."""

    patternType: ClassVar[StrokePatternType] = StrokePatternType.FRAME


@final
@dataclass(frozen=True, slots=True)
class StrokePatterned(StrokePatternBase):
    """A patterned stroke, carried as stored."""

    patternType: ClassVar[StrokePatternType] = StrokePatternType.PATTERNED


type StrokePattern = (
    StrokeSolid | StrokeDash | StrokeEmpty | StrokeBrush | StrokeFrame
    | StrokePatterned
)

validateFamily(StrokePatternBase, StrokePattern, "patternType")


@dataclass(frozen=True, slots=True)
class Stroke:
    """A line, its width in points and its color never assumed opaque."""

    width: Decimal
    color: Color
    pattern: StrokePattern
    cap: StrokeCap = StrokeCap.BUTT
    join: StrokeJoin = StrokeJoin.MITER
    miterLimit: Decimal = Decimal(4)

    def __post_init__(self) -> None:
        width = readStrokeNumber("width", self.width)
        raiseRejected(buildLengthRule("stroke width")(width))
        for name, kind in (("color", Color), ("cap", StrokeCap), ("join", StrokeJoin)):
            raiseRejected(buildKindRule(f"stroke {name}", kind)(getattr(self, name)))
        raiseRejected(buildKindRule(
            "stroke pattern", StrokePatternBase, called="StrokePattern"
        )(self.pattern))
        object.__setattr__(self, "width", width)
        object.__setattr__(
            self, "miterLimit", readStrokeNumber("miter limit", self.miterLimit)
        )


# A line style's name, and the pattern, cap and join Numbers stores for it.
type StrokePresets = frozendict[str, tuple[StrokePattern, StrokeCap, StrokeJoin]]

# The cell Border Styles menu's lines, as Numbers 15.4 stores them in `100b-lines`.
cellStrokePresets: StrokePresets = frozendict({
    "solid": (StrokeSolid(), StrokeCap.BUTT, StrokeJoin.MITER),
    "dashed": (
        StrokeDash(lengths=(Decimal(2), Decimal(2))), StrokeCap.BUTT, StrokeJoin.MITER,
    ),
    "dotted": (
        StrokeDash(lengths=(Decimal("0.001"), Decimal(2))), StrokeCap.ROUND,
        StrokeJoin.ROUND,
    ),
})


def formatStrokePattern(stroke: Stroke, presets: StrokePresets) -> str:
    """Return a stroke's line as a preset names it, or as its pattern, cap and join."""
    for name, (pattern, cap, join) in presets.items():
        if (stroke.pattern, stroke.cap, stroke.join) == (pattern, cap, join):
            return name
    match stroke.pattern:
        case StrokeEmpty():
            return "hidden"
        case StrokeDash(lengths=lengths, phase=phase):
            shown = " ".join(map(str, lengths))
            word = f"dash({shown})" if phase == 0 else f"dash({shown} / {phase})"
        case StrokeBrush(name=name):
            word = f"brush({name})"
        case other:
            word = other.patternType.value
    return f"{word} cap({stroke.cap}) join({stroke.join})"


# A preset, or a pattern word with its cap and join, then a color: formatStroke's form.
strokePattern: re.Pattern[str] = re.compile(
    r"(?P<width>\d+(?:\.\d+)?)pt\s+(?:(?P<word>(?:dash|brush)\([^)]*\)|[a-z]+)\s+"
    r"cap\((?P<cap>[a-z]+)\)\s+join\((?P<join>[a-z]+)\)|(?P<preset>[a-z]+))\s+"
    r"(?P<color>.+)"
)
patternWords: frozendict[str, StrokePattern] = frozendict({
    "solid": StrokeSolid(), "empty": StrokeEmpty(), "frame": StrokeFrame(),
    "patterned": StrokePatterned(),
})
hiddenStroke: str = "hidden"


def parseStrokePattern(word: str) -> StrokePattern:
    """Return the pattern a word `formatStrokePattern` writes specifies."""
    if word in patternWords:
        return patternWords[word]
    inner = word[word.index("(") + 1:-1]
    if word.startswith("brush("):
        return StrokeBrush(inner)
    lengths, _, phase = inner.partition("/")
    return StrokeDash(
        tuple(Decimal(each) for each in lengths.split()),
        Decimal(phase.strip() or 0),
    )


def parseStroke(text: str, presets: StrokePresets = cellStrokePresets) -> Stroke:
    """Return the stroke `formatStroke` writes as text, `1pt dashed #000000ff`.

    `hidden` reads as an empty pattern of no width, since its text states nothing else.
    """
    text = text.strip()
    if text == hiddenStroke:
        return Stroke(Decimal(0), Color.parse("#000000ff"), StrokeEmpty())
    found = strokePattern.fullmatch(text)
    if found is None or (found["preset"] and found["preset"] not in presets):
        raise StrokeError(composeRejection(
            f"The stroke {text!r}", "is not hidden, or a width, a line and a color",
            "Write it as `1pt solid #000000ff`",
        ))
    color = Color.parse(found["color"])
    if found["preset"]:
        pattern, cap, join = presets[found["preset"]]
        return Stroke(Decimal(found["width"]), color, pattern, cap, join)
    try:
        return Stroke(
            Decimal(found["width"]), color, parseStrokePattern(found["word"]),
            StrokeCap(found["cap"]), StrokeJoin(found["join"]),
        )
    except ValueError as exc:
        raise StrokeError(composeRejection(
            f"The stroke {text!r}", f"does not read, since {exc}",
        )) from exc


def formatStroke(stroke: Stroke, presets: StrokePresets = cellStrokePresets) -> str:
    """Return a stroke as CSS writes a border, `1pt dashed #000000ff`.

    A hidden stroke draws nothing, so it is `hidden` alone.
    """
    if isinstance(stroke.pattern, StrokeEmpty):
        return hiddenStroke
    return f"{stroke.width}pt {formatStrokePattern(stroke, presets)} {stroke.color}"


__all__ = [
    "StrokePresets", "cellStrokePresets", "formatStroke", "formatStrokePattern",
    "parseStroke",
    "Stroke", "StrokeBrush", "StrokeCap", "StrokeDash", "StrokeEmpty", "StrokeError",
    "StrokeFrame", "StrokeJoin", "StrokePattern", "StrokePatternBase",
    "StrokePatternType", "StrokePatterned", "StrokeSolid", "readStrokeNumber",
    "strokeDashSlots",
]
