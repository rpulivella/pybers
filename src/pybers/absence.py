# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The reasons a value can be missing, beyond there being nothing to hold.

`None` means nothing exists. A sentinel here means something exists, or will, and
pybers does not have it, and states why. Each one earns its place only where a caller
acts differently on that reason, which is why there are four and not one per case.

Defined once and compared by identity, so a second definition anywhere would never
match the first. Every feature imports them from here.
"""

# Unannotated, because mypy accepts a sentinel as a type only in this exact form.
# A part of a write the caller did not give, so the cell keeps what it holds.
UNCHANGED = sentinel("UNCHANGED")
# Values exist that do not agree, such as the strokes along one side of a merge.
MIXED = sentinel("MIXED")
UNDETERMINED = sentinel("UNDETERMINED")
WITHHELD = sentinel("WITHHELD")

__all__ = ["MIXED", "UNCHANGED", "UNDETERMINED", "WITHHELD"]
