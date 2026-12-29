# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A color as Numbers stores it: its color space, its components, alpha and headroom.

Nothing here converts a color. A component is the float32 the file holds, kept as the
shortest Decimal that reads back to it, so `0.1` stays `0.1`, and the text form is CSS
syntax that specifies the same numbers. Numbers stores RGB alone, whichever slider
chose the color, so a stored CMYK or grayscale color reads and survives but pybers
creates none in a document. See findings-06-styles.md and `docs/decisions.md`.
"""

import re
import struct
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from functools import cache
from typing import ClassVar, cast, override

from pybers.errors import PybersError, composeChoiceRejection, composeRejection
from pybers.validation import findNumberRejection

# The fewest significant digits that always read back to the same float32.
float32Digits: int = 9
# Computed from its bits, the largest number a float32 holds.
maxFloat32: Decimal = Decimal(struct.unpack(">f", bytes.fromhex("7f7fffff"))[0])
hexChannelMaximum: int = 255

numberPattern: str = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
functionPattern: re.Pattern[str] = re.compile(r"([a-z0-9-]+)\((.*)\)", re.DOTALL)
hexPattern: re.Pattern[str] = re.compile(r"#[0-9a-f]+")

carryingForms: str = (
    "#rrggbbaa, color(srgb r g b / a), color(display-p3 r g b / a), "
    "device-cmyk(c m y k / a) or device-gray(w / a)"
)
# Each CSS function or `color()` space specifying a model Numbers does not store.
unstoredModels: frozendict[str, str] = frozendict({
    "hsl": "HSL", "hsla": "HSL", "hwb": "HWB", "lab": "Lab", "lch": "LCH",
    "oklab": "OKLab", "oklch": "OKLCH", "xyz": "XYZ", "xyz-d50": "XYZ",
    "xyz-d65": "XYZ",
})
unstoredSpaces: frozenset[str] = frozenset({
    "srgb-linear", "display-p3-linear", "a98-rgb", "prophoto-rgb", "rec2020",
})


# A float loses nothing here, since a component is rounded to a float32 either way.
type ColorNumber = Decimal | float | int


class ColorError(PybersError, ValueError):
    """A color Numbers cannot store, or text that is not one, saying why."""


class ColorSpace(StrEnum):
    """What a color's components are measured in, which also decides how many it has."""

    SRGB = "srgb"
    DISPLAY_P3 = "display-p3"
    DEVICE_CMYK = "device-cmyk"
    DEVICE_GRAY = "device-gray"


componentCounts: frozendict[ColorSpace, int] = frozendict({
    ColorSpace.SRGB: 3, ColorSpace.DISPLAY_P3: 3,
    ColorSpace.DEVICE_CMYK: 4, ColorSpace.DEVICE_GRAY: 1,
})
rgbSpaces: frozendict[str, ColorSpace] = frozendict({
    "srgb": ColorSpace.SRGB, "display-p3": ColorSpace.DISPLAY_P3,
})


def findNearestFloat32(number: float) -> float:
    """Return the float32 nearest a number, as the float that represents it exactly."""
    try:
        packed = struct.pack("<f", number)
    except OverflowError as exc:
        raise ColorError(composeRejection(
            str(number), "is too large for the float32 a color stores"
        )) from exc
    rounded: float = struct.unpack("<f", packed)[0]
    return rounded


def findFloat32Step(number: float) -> int:
    """Return a float32's position among all float32 values, so steps count."""
    bits: int = struct.unpack("<i", struct.pack("<f", number))[0]
    return bits if bits >= 0 else -(bits & 0x7FFFFFFF)


def findShortestDecimal(number: float, steps: int = 0) -> Decimal:
    """Return the shortest Decimal within `steps` float32 values of one, `0.1` for 0.1f.

    `steps` is 1 where Numbers stores one setting as either of two neighboring
    float32 values, as it stores 10% character spacing (findings-04-text.md).
    """
    for digits in range(1, float32Digits):
        shown = f"{number:.{digits}g}"
        nearest = findNearestFloat32(float(shown))
        if abs(findFloat32Step(nearest) - findFloat32Step(number)) <= steps:
            return Decimal(format(Decimal(shown), "f"))
    return Decimal(format(Decimal(f"{number:.{float32Digits}g}"), "f"))


def findStoredNumber(value: Decimal | float) -> Decimal:
    """Return a number as it reads back once Numbers stores it as a float32."""
    return findShortestDecimal(findNearestFloat32(float(value)))


@cache
def findHexChannels() -> frozendict[Decimal, int]:
    """Return each float32 a whole number of 255ths rounds to, and that whole number."""
    return frozendict({
        readChannel("component", whole / hexChannelMaximum): whole
        for whole in range(hexChannelMaximum + 1)
    })


def readChannel(name: str, number: object) -> Decimal:
    """Return one number as the Decimal specifying its float32, or reject it."""
    rejection = findNumberRejection(name, number, (int, float, Decimal))
    if rejection is not None:
        raise ColorError(rejection)
    return findStoredNumber(cast(Decimal, number))


def parseNumbers(text: str, count: int, form: str) -> tuple[Decimal, ...]:
    """Return the numbers a space-separated list holds, exactly `count` of them."""
    words = text.split()
    plain = all(re.fullmatch(numberPattern, each) for each in words)
    if len(words) != count or not plain:
        noun = "number" if count == 1 else "numbers"
        raise ColorError(composeRejection(
            repr(text.strip()), f"is not the {count} plain {noun} {form} takes here"
        ))
    return tuple(Decimal(each) for each in words)


def parseAlphaBody(
    body: str, count: int, form: str
) -> tuple[tuple[Decimal, ...], Decimal]:
    """Return a function's components and alpha, rejecting a body omitting the alpha."""
    before, slash, after = body.partition("/")
    if not slash:
        raise ColorError(composeRejection(
            repr(body.strip()), "omits the alpha every color states",
            f"Write it as {form}",
        ))
    return parseNumbers(before, count, form), parseNumbers(after, 1, form)[0]


def parseHexColor(text: str) -> Color:
    """Return the sRGB color `#rrggbbaa` specifies, rejecting every shorter hex form."""
    if hexPattern.fullmatch(text) is None or len(text) != 9:
        if hexPattern.fullmatch(text) is not None and len(text) in (4, 7):
            raise ColorError(composeRejection(
                repr(text), "omits the alpha every color states",
                "Write it as #rrggbbaa",
            ))
        raise ColorError(composeRejection(
            repr(text), "is not a color", "Write a hex color as #rrggbbaa"
        ))
    red, green, blue, alpha = (
        int(text[start:start + 2], 16) / hexChannelMaximum for start in (1, 3, 5, 7)
    )
    return Color(ColorSpace.SRGB, (red, green, blue), alpha)


def parseFunctionColor(name: str, body: str, text: str) -> Color:
    """Return the color a CSS function specifies, rejecting a model Numbers lacks."""
    match name:
        case "color":
            return parseColorFunction(body, text)
        case "device-cmyk":
            components, alpha = parseAlphaBody(body, 4, "device-cmyk(c m y k / a)")
            return Color(ColorSpace.DEVICE_CMYK, components, alpha)
        case "device-gray":
            components, alpha = parseAlphaBody(body, 1, "device-gray(w / a)")
            return Color.gray(components[0], alpha)
        case "rgb" | "rgba":
            raise ColorError(composeRejection(
                repr(text), f"uses {name}(), which is not supported",
                "Write an sRGB color as #rrggbbaa or color(srgb r g b / a)",
            ))
        case _ if name in unstoredModels:
            raise composeUnstoredRejection(text, unstoredModels[name])
        case _:
            raise ColorError(composeRejection(
                repr(text), "is not a color", f"Write it as {carryingForms}"
            ))


def composeUnstoredRejection(text: str, space: str) -> ColorError:
    """Return the rejection of a color in a model or space Numbers does not store."""
    return ColorError(composeRejection(
        repr(text),
        f"is in {space}, which is not supported",
        "Write it in RGB, as srgb or display-p3",
    ))


def parseColorFunction(body: str, text: str) -> Color:
    """Return the RGB color `color(space r g b / a)` specifies, its space Numbers'."""
    spaceName, _, rest = body.strip().partition(" ")
    if spaceName in unstoredModels:
        raise composeUnstoredRejection(text, unstoredModels[spaceName])
    if spaceName in unstoredSpaces:
        raise composeUnstoredRejection(text, spaceName)
    if spaceName not in rgbSpaces:
        raise composeChoiceRejection(
            ColorError, spaceName, "a color() space", tuple(rgbSpaces)
        )
    form = f"color({spaceName} r g b / a)"
    components, alpha = parseAlphaBody(rest, 3, form)
    return Color(rgbSpaces[spaceName], components, alpha)


@dataclass(frozen=True, slots=True, init=False)
class Color:
    """A color in Numbers' own terms, never converted, and unequal across spaces.

    `Color(ColorSpace.SRGB, (1, 0.5, 0), 1)`, sRGB.
    `Color(ColorSpace.DISPLAY_P3, (1, 0.5, 0), 1)`, Display P3.
    `Color(ColorSpace.DEVICE_CMYK, (0, 0, 0, 1), 1)`, CMYK.
    `Color.gray(0.5, 1)`, grayscale, stored as Numbers stores it, three equal sRGB.
    `Color.black` and `Color.white`, the two tokens.
    """

    colorSpace: ColorSpace
    components: tuple[Decimal, ...]
    alpha: Decimal
    headroom: Decimal = Decimal(1)

    black: ClassVar[Color]
    white: ClassVar[Color]

    def __init__(
        self, colorSpace: ColorSpace, components: Sequence[ColorNumber],
        alpha: ColorNumber, headroom: ColorNumber = 1,
    ) -> None:
        if not isinstance(colorSpace, ColorSpace):
            raise ColorError(
                composeRejection(f"The space {colorSpace!r}", "is not a ColorSpace")
            )
        count = componentCounts[colorSpace]
        if len(components) != count:
            raise ColorError(composeRejection(
                f"{len(components)} components", f"do not fit color space "
                f"{colorSpace}, which takes {count}",
            ))
        alpha = readChannel("alpha", alpha)
        if not 0 <= alpha <= 1:
            raise ColorError(
                composeRejection(
                    f"An alpha of {alpha}",
                    "is not between 0-1",
                )
            )
        headroom = readChannel("headroom", headroom)
        if headroom <= 0:
            raise ColorError(
                composeRejection(
                    "A headroom",
                    "must be greater than 0",
                )
            )
        held = tuple(readChannel("component", each) for each in components)
        if not all(0 <= each <= headroom for each in held):
            shown = ", ".join(map(str, held))
            raise ColorError(composeRejection(
                f"The components {shown}",
                f"are not between 0-{headroom}, the headroom",
            ))
        object.__setattr__(self, "colorSpace", colorSpace)
        object.__setattr__(self, "components", held)
        object.__setattr__(self, "alpha", alpha)
        object.__setattr__(self, "headroom", headroom)

    @classmethod
    def gray(cls, level: ColorNumber, alpha: ColorNumber) -> Color:
        """Return a gray from one level, as the Gray Scale sliders store it.

        Numbers stores three equal sRGB components, so this is what the color holds.
        """
        return cls(ColorSpace.SRGB, (level, level, level), alpha)

    @classmethod
    def parse(cls, text: str) -> Color:
        """Return the color CSS text specifies, which always states its alpha.

        `#ff8000ff`, sRGB. `color(display-p3 1 0.5 0 / 1)`, Display P3.
        `device-cmyk(0 0 0 1 / 1)`, CMYK. `device-gray(0.5 / 1)`, grayscale, read as
        `Color.gray` reads it, so it prints as `color(srgb 0.5 0.5 0.5 / 1)`.
        `black` and `white`, the two tokens.
        """
        form = text.strip().lower()
        if form == "black":
            return cls.black
        if form == "white":
            return cls.white
        if form.startswith("#"):
            return parseHexColor(form)
        found = functionPattern.fullmatch(form)
        if found is None:
            raise ColorError(composeRejection(
                repr(text), "is not a color",
                f"Write it as {carryingForms}, or write black or white",
            ))
        return parseFunctionColor(found[1], found[2], text)

    @override
    def __str__(self) -> str:
        if self.headroom != 1:
            raise ColorError(composeRejection(
                f"A color with a headroom of {self.headroom}", "has no text form, "
                "since CSS has no syntax for headroom", "Write it in its JSON form, "
                "which carries headroom",
            ))
        numbers = " ".join(map(str, self.components))
        match self.colorSpace:
            case ColorSpace.DEVICE_CMYK | ColorSpace.DEVICE_GRAY:
                return f"{self.colorSpace}({numbers} / {self.alpha})"
            case ColorSpace.SRGB:
                channels = findHexChannels()
                wholes = [channels.get(each) for each in (*self.components, self.alpha)]
                if None not in wholes:
                    return "#" + "".join(f"{each:02x}" for each in wholes)
                return f"color({self.colorSpace} {numbers} / {self.alpha})"
            case ColorSpace.DISPLAY_P3:
                return f"color({self.colorSpace} {numbers} / {self.alpha})"


# Numbers stores black and white chosen with any slider but CMYK as these.
Color.black = Color.gray(0, 1)
Color.white = Color.gray(1, 1)


__all__ = ["Color", "ColorError", "ColorNumber", "ColorSpace"]
