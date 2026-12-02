# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What a formula reads, in the engine's own terms: an owner id and a stored coordinate.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CellEdge:
    """One cell a formula reads, its owner specified only when it is another table."""

    row: int
    column: int
    owner: int | None = None


@dataclass(frozen=True, slots=True)
class RangeEdge:
    """One bounded rectangle a formula reads, in the owner that holds it."""

    top: int
    left: int
    bottom: int
    right: int
    owner: int


@dataclass(frozen=True, slots=True)
class SpanEdge:
    """Whole columns or whole rows a formula reads, in the owner that holds them."""

    begin: int
    end: int
    columns: bool
    owner: int


@dataclass(frozen=True, slots=True)
class FormulaDependencies:
    """Everything one formula reads, which is what makes it recompute again.

    Numbers evaluates an undeclared formula once, on open, in an order of its own,
    so a formula reading a cell computed after it caches that cell's stale state.
    See findings-02-formulas.md.
    """

    cells: tuple[CellEdge, ...] = ()
    ranges: tuple[RangeEdge, ...] = ()
    spans: tuple[SpanEdge, ...] = ()


__all__ = [
    "CellEdge",
    "FormulaDependencies",
    "RangeEdge",
    "SpanEdge",
]
