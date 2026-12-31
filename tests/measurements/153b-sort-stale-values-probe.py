# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 153b-sort-stale-values-probe, whose typed value contradicts the sort it stores.

`153` is sorted by column A, descending. A3 falls from 30 to 5, below the 20 and 10
under it, so a save by Numbers shows whether it sorts again on opening. Run from the
repository root with `.venv/bin/python3
tests/measurements/153b-sort-stale-values-probe.py`.
"""

from decimal import Decimal
from pathlib import Path

import pybers

target = Path(__file__).with_suffix(".numbers")
document = pybers.open(target.with_name("153-sort-descending.numbers"))
cell = document.table().cell("A3")
assert cell.value == Decimal(30)
cell.value = 5
document.save(target)
