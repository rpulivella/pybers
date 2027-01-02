# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 154-filter-variants-probe, unfiltered tables for the choices within a filter rule.

`152` holds each rule once. These tables, each named for what its recipe filters by,
show how a rule compares every kind of value, rounds a percentage and counts each date
unit, and how several rules on one column combine with a rule on another. The dates
count from the day this runs. Run from the repository root with `.venv/bin/python3
tests/measurements/154-filter-variants-probe.py`.
"""

import datetime
from decimal import Decimal
from pathlib import Path

import pybers
from pybers import CurrencyAmount

type Entry = (
    str | bool | Decimal | CurrencyAmount | datetime.datetime | datetime.timedelta
    | None
)

today = datetime.datetime.combine(datetime.date.today(), datetime.time())
dayOffsets = (
    -366, -365, -93, -92, -91, -62, -61, -32, -31, -30, -14, -7, -4, -3, -1, 0, 1, 3, 4,
    7, 14, 30, 31, 32, 59, 90, 91, 365, 366,
)

sheets: dict[str, tuple[list[Entry], tuple[str, ...]]] = {
    "Mixed": ([
        Decimal(-20), Decimal(0), Decimal(20), None, "text", True, today,
        datetime.timedelta(hours=1), CurrencyAmount(Decimal(20), "EUR"),
    ], (
        "Equal to 0", "Not equal to 0", "At least 0", "Less than 10",
        "Between -5 and 5", "Not between -5 and 5", "Above average",
        "Contains 2", "Is not text",
    )),
    "Rank": ([
        Decimal(each) for each in ("-20", "0", "10", "20", "20", "20.5", "30", "40")
    ], (
        "Top 20 percent", "Top 30 percent", "Top 40 percent", "Top 4 values",
        "Bottom 20 percent", "Bottom 30 percent", "Bottom 4 values",
    )),
    "Duration": ([
        *(datetime.timedelta(minutes=each) for each in (0, 30, 60, 60, 90, 120, 1440)),
        None,
    ], ("Above average", "Below average", "Top 3 values", "Bottom 50 percent")),
    "Date": ([today + datetime.timedelta(days=each) for each in dayOffsets], (
        "This week", "This quarter", "This year", "Next 2 days", "Next 1 month",
        "Next 1 quarter", "Next 1 year", "Last 1 month", "3 days from now",
        "2 weeks ago", "1 month ago", "1 quarter ago", "1 year from now",
        "Before 1 month ago", "After 1 week from now",
    )),
}

document = pybers.create("en_US")
for sheetName, (values, names) in sheets.items():
    sheet = document.sheetAdd(sheetName)
    for name in names:
        table = sheet.tableAdd(name, len(values), 2)
        for row, value in enumerate(values, start=1):
            table.cell(f"A{row}").value = (
                "empty" if value is None else f"input as {value}"
            )
            if value is not None:
                table.cell(f"B{row}").value = value
# Column B holds a number and column C one of two words, in every combination.
grouped = [
    (Decimal(number), word) for number in (0, 10, 20) for word in ("yes", "no")
]
sheet = document.sheetAdd("Grouped")
for name in ("Two rules", "Two rules and a column, all", "Two rules and a column, any"):
    table = sheet.tableAdd(name, len(grouped), 3)
    for row, (number, word) in enumerate(grouped, start=1):
        table.cell(f"A{row}").value = f"input as {number} and {word}"
        table.cell(f"B{row}").value = number
        table.cell(f"C{row}").value = word
document.save(Path(__file__).with_suffix(".numbers"))
