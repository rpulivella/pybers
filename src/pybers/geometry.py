# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A place on a sheet in points, as opposed to a cell's place in a table's grid.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Position:
    """A point on a sheet, in points, measured from the sheet's top-left corner."""

    x: float
    y: float
