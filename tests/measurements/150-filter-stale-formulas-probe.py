# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 150-filter-stale-formulas-probe, whose filter reads formulas not yet calculated.

`129g` keeps column A greater than 15. Row 3 stays hidden though A3 will calculate to
50, and row 5 stays shown though A5 will calculate to 2, so a save by Numbers shows
whether calculating them applied the filter again. Run from the repository root with
`.venv/bin/python3 tests/measurements/150-filter-stale-formulas-probe.py`.
"""

from pathlib import Path

import pybers

target = Path(__file__).with_suffix(".numbers")
document = pybers.open(target.with_name("129g-filter-hides-rows.numbers"))
table = document.table()
table.cell("A3").formulaText = "=B1*25"
table.cell("A5").formulaText = "=B1*1"
table.cell("A2").value = "input as 1, with =B1*25, 20, =B1*1 and 40 in A3 to A6"
document.save(target)
