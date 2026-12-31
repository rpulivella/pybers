# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 149-filter-stale-values-probe, whose typed values contradict its hidden rows.

`129g` keeps column A greater than 15. Row 3 stays hidden though A3 now passes, and row
5 stays shown though A5 now fails, so a save by Numbers shows whether it applied the
filter again on opening. No formula reads either cell. Run from the repository root with
`.venv/bin/python3 tests/measurements/149-filter-stale-values-probe.py`.
"""

from pathlib import Path

import pybers

target = Path(__file__).with_suffix(".numbers")
document = pybers.open(target.with_name("129g-filter-hides-rows.numbers"))
table = document.table()
table.cell("C1").formula = None
table.cell("C1").value = 100
table.cell("A3").value = 50
table.cell("A5").value = 5
table.cell("A2").value = "input as 1, with 50, 20, 5 and 40 typed in A3 to A6"
table.cell("C2").value = "input as 100, so no formula reads A3 or A5"
document.save(target)
