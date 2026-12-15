# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The merge every style shares: each property from the first style stating it.

A cell's style, a table section's and a drawable's each state a property or leave it
None, so one merge serves them all.
"""

from dataclasses import fields, replace
from typing import Any


def updateStyles[StyleT: Any](*styles: StyleT) -> StyleT:
    """Return one style stating each property the first of `styles` to state it does."""
    first = styles[0]
    return replace(first, **{
        each.name: next((
            getattr(style, each.name) for style in styles
            if getattr(style, each.name) is not None
        ), None)
        for each in fields(first)
    })


__all__ = ["updateStyles"]
