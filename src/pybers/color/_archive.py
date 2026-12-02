# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A color read from `TSP.Color` and composed back, its float32 values untouched.

`TSP.Color` defaults alpha and headroom to 1 when a writer omits them, so reading a
color takes those defaults and composing one always states both.

Private. The archive half of the color feature.
"""

from pybers._generated import TSPMessages_pb2 as tsp
from pybers.color.colors import Color, ColorSpace


def readColor(archive: tsp.Color) -> Color:
    """Return the color an archive holds."""
    match archive.model:
        case tsp.Color.cmyk:
            return Color(
                ColorSpace.DEVICE_CMYK, (archive.c, archive.m, archive.y, archive.k),
                archive.a, archive.headroom,
            )
        case tsp.Color.white:
            return Color(
                ColorSpace.DEVICE_GRAY, (archive.w,), archive.a, archive.headroom
            )
        case _:
            wide = archive.rgbspace == tsp.Color.p3
            space = ColorSpace.DISPLAY_P3 if wide else ColorSpace.SRGB
            return Color(
                space, (archive.r, archive.g, archive.b), archive.a, archive.headroom
            )


def composeColor(color: Color) -> tsp.Color:
    """Return the archive a color is stored as, its alpha and headroom always stated."""
    match color.colorSpace:
        case ColorSpace.DEVICE_CMYK:
            cyan, magenta, yellow, black = map(float, color.components)
            return tsp.Color(
                model=tsp.Color.cmyk, c=cyan, m=magenta, y=yellow, k=black,
                a=float(color.alpha), headroom=float(color.headroom),
            )
        case ColorSpace.DEVICE_GRAY:
            return tsp.Color(
                model=tsp.Color.white, w=float(color.components[0]),
                a=float(color.alpha), headroom=float(color.headroom),
            )
        case ColorSpace.SRGB | ColorSpace.DISPLAY_P3:
            red, green, blue = map(float, color.components)
            wide = color.colorSpace is ColorSpace.DISPLAY_P3
            return tsp.Color(
                model=tsp.Color.rgb, r=red, g=green, b=blue, a=float(color.alpha),
                rgbspace=tsp.Color.p3 if wide else tsp.Color.srgb,
                headroom=float(color.headroom),
            )


__all__ = ["composeColor", "readColor"]
