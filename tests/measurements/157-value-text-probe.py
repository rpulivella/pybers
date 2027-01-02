# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 157-value-text-probe and its German twin, whose formulas turn values into text.

Column C joins each value of column B to empty text, so Numbers writes there the text a
text rule searches. Run from the repository root with
`.venv/bin/python3 tests/measurements/157-value-text-probe.py`.
"""

import datetime
from decimal import Decimal
from pathlib import Path

import pybers
from pybers import CurrencyAmount

day = datetime.datetime(2026, 12, 31)
minute = datetime.timedelta(minutes=1)
values = (
    *map(Decimal, ("20", "-20", "1234.5", "0.5", "1234567.891", "0.1234567890123",
                   "1E+20", "1E-10", "20.50")),
    *(CurrencyAmount(Decimal(amount), code) for amount, code in (
        ("20", "EUR"), ("-20", "EUR"), ("1234.5", "USD"), ("1234", "JPY"),
        ("20.555", "GBP"),
    )),
    day, day.replace(hour=9, minute=5), day.replace(hour=15, minute=5, second=7),
    datetime.datetime(987, 1, 2),
    0 * minute, 60 * minute, 90 * minute, -90 * minute, 1500 * minute, 10080 * minute,
    datetime.timedelta(seconds=1.5), True, False, None, "text",
)

for stem, locale in (("157-value-text-probe", "en_US"), ("157-value-text-de", "de_DE")):
    document = pybers.create(locale)
    table = document.sheet().tableAdd("Text", len(values), 3)
    for row, value in enumerate(values, start=1):
        table.cell(f"A{row}").value = "empty" if value is None else f"input as {value}"
        if value is not None:
            table.cell(f"B{row}").value = value
        table.cell(f"C{row}").formulaText = f'=""&B{row}'
    document.save(Path(__file__).with_name(f"{stem}.numbers"))
