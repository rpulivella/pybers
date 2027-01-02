# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 156-filter-text-and-headers-probe, unfiltered tables for two questions.

Each table of the Searched sheet is named for the text its recipe searches for, which
shows how Numbers writes each kind of value before a text rule reads it. The Headers
sheet holds a header row, a header column and a footer row, each failing its rule. Run
from the repository root with
`.venv/bin/python3 tests/measurements/156-filter-text-and-headers-probe.py`.
"""

import datetime
from decimal import Decimal
from pathlib import Path

import pybers
from pybers import CurrencyAmount

values = (
    Decimal(20), Decimal("1234.5"), Decimal("0.5"), CurrencyAmount(Decimal(20), "EUR"),
    datetime.datetime(2026, 12, 31), datetime.datetime(2026, 12, 31, 9, 5),
    datetime.timedelta(hours=1), datetime.timedelta(minutes=90), True, None,
)
searched = (
    "2026-12", "/2026", "Dec", "9:05", "00:00", "€", "EUR", "20.", "1234", "1,234",
    "0.5", "h", "30", "TRUE", "0",
)

document = pybers.create("en_US")
sheet = document.sheetAdd("Searched")
for text in searched:
    table = sheet.tableAdd(text, len(values), 2)
    for row, value in enumerate(values, start=1):
        table.cell(f"A{row}").value = "empty" if value is None else f"input as {value}"
        if value is not None:
            table.cell(f"B{row}").value = value
sheet = document.sheetAdd("Headers")
for name in ("Body column", "Header column"):
    table = sheet.tableAdd(name, 5, 3)
    table.headersSet(headerRows=1, headerColumns=1, footerRows=1)
    for address, title in (("A1", "First"), ("B1", "Second"), ("C1", "Third")):
        table.cell(address).value = title
    for row, number in enumerate((10, 20, 30, 5), start=2):
        table.cell(f"A{row}").value = number
        table.cell(f"B{row}").value = f"input as {number}"
        table.cell(f"C{row}").value = number
document.save(Path(__file__).with_suffix(".numbers"))
