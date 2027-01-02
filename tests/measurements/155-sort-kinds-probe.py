# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 155-sort-kinds-probe, unsorted tables for where Numbers sorts each kind of value.

Column A labels each value of column B with its place before the sort, so a sorted table
shows where each row went and whether equal values keep their order. Two sheets hold the
same tables, one for each direction, and the Headers sheet holds a header row and a
footer row. Run from the repository root with
`.venv/bin/python3 tests/measurements/155-sort-kinds-probe.py`.
"""

import datetime
from decimal import Decimal
from pathlib import Path

import pybers
from pybers import CharacterStyle, CurrencyAmount, TypefaceWeight

type Entry = (
    str | bool | Decimal | CurrencyAmount | datetime.datetime | datetime.timedelta
    | None
)

newYear = datetime.datetime(2027, 1, 1)
hour = datetime.timedelta(hours=1)


def buildNumbers(*values: int | None) -> list[Entry]:
    """Return each value as a cell holds it, None staying empty."""
    return [None if each is None else Decimal(each) for each in values]


def buildAmounts(*amounts: tuple[int, str]) -> list[Entry]:
    """Return an amount for each number and currency code."""
    return [CurrencyAmount(Decimal(amount), code) for amount, code in amounts]


tables: dict[str, list[Entry]] = {
    "Text heading": ["Amount", *buildNumbers(30, 10, 20, None)],
    "Rich text heading": ["Amount", *buildNumbers(30, 10, 20, None)],
    "Empty between": buildNumbers(30, None, 10, None, 20, None),
    "Equal values": buildNumbers(2, 1, 2, 1, 2),
    "Every kind": [
        "text", True, hour, None, Decimal(20), newYear, False,
        CurrencyAmount(Decimal(10), "EUR"), Decimal(-5), "=1/0", "another",
    ],
    "Currencies": [
        *buildAmounts((10, "EUR"), (5, "USD"), (7, "EUR"), (20, "JPY"), (5, "EUR")),
        Decimal(8), Decimal(5),
    ],
    "Text": [
        "banana", "Banana", "apple", "Äpfel", "zebra", "10", "9", " space", "_line",
        "b-2", "b 1", "éclair", "eclair",
    ],
    "Booleans": [True, False, None, True, False],
    "Dates": [
        newYear + 12 * hour, newYear, newYear - hour, None, newYear + 11 * hour,
    ],
    "Durations": [2 * hour, hour / 2, 24 * hour, None, hour],
}


def addTable(sheet: pybers.Sheet, name: str, values: list[Entry]) -> pybers.Table:
    """Add a table of labeled values, giving a formula where a value is one."""
    table = sheet.tableAdd(name, len(values), 2)
    for row, value in enumerate(values, start=1):
        table.cell(f"A{row}").value = (
            f"{row}: empty" if value is None else f"{row}: input as {value}"
        )
        if isinstance(value, str) and value.startswith("="):
            table.cell(f"B{row}").formulaText = value
        elif value is not None:
            table.cell(f"B{row}").value = value
    return table


document = pybers.create("en_US")
for direction in ("Ascending", "Descending"):
    sheet = document.sheetAdd(direction)
    for name, values in tables.items():
        addTable(sheet, name, values)
    document.cellCharacterStyleUpdate(
        f'{direction}::Rich text heading::B1:text("mount")',
        CharacterStyle(fontWeight=TypefaceWeight.BOLD),
    )
sheet = document.sheetAdd("Headers")
for name in ("Sorted", "Filtered"):
    headed = addTable(sheet, name, ["Amount", *buildNumbers(30, 10, None, 20, 60)])
    headed.headersSet(headerRows=1, footerRows=1)
document.save(Path(__file__).with_suffix(".numbers"))
