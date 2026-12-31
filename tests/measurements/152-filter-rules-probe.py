# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 152-filter-rules-probe, one table for each filter rule Numbers offers, unfiltered.

Each sheet is one kind of rule and each table is named for the rule its recipe gives it,
since a label in a body row could be hidden. A row's label sits beside its value and
says what was input. The dates count from the day this runs, because Numbers compares
some rules with today. Run from the repository root with
`.venv/bin/python3 tests/measurements/152-filter-rules-probe.py`.
"""

import datetime
from decimal import Decimal
from pathlib import Path

import pybers

type Entry = str | bool | Decimal | datetime.datetime | datetime.timedelta | None

today = datetime.datetime.combine(datetime.date.today(), datetime.time())
numbers = [Decimal(each) for each in ("-20", "0", "10", "20", "20", "20.5", "30", "40")]
texts = ["apple", "Apple", "apple pie", "pineapple", "pear", "20"]
dayOffsets = (-400, -40, -8, -7, -3, -1, 0, 1, 3, 7, 8, 40, 400)
dates = [today + datetime.timedelta(days=each) for each in dayOffsets]
minutes = (0, 30, 60, 60, 90, 120, 1440)
durations = [datetime.timedelta(minutes=each) for each in minutes]

# Each sheet's values, ending in an empty cell and one of another kind, then its rules.
sheets: dict[str, tuple[list[Entry], tuple[str, ...]]] = {
    "Number": ([*numbers, None, "text"], (
        "Equal to", "Not equal to", "Greater than", "Greater than or equal to",
        "Less than", "Less than or equal to", "Is positive", "Is negative", "Between",
        "Not between", "Above average", "Below average", "In the top", "In the bottom",
    )),
    "Text": ([*texts, None, Decimal(20)], (
        "Is", "Is not", "Starts with", "Does not start with", "Ends with",
        "Does not end with", "Contains", "Does not contain",
    )),
    "Date": ([*dates, None, "text"], (
        "Yesterday", "Today", "Tomorrow", "In this", "In the next", "In the last",
        "Exactly", "Before", "After", "Between", "The date", "Before the date",
        "After the date", "In the range",
    )),
    "Duration": ([*durations, None, Decimal(60)], (
        "Equal to", "Not equal to", "Greater than", "Greater than or equal to",
        "Less than", "Less than or equal to", "Between", "Not between",
        "Above average", "Below average", "In the top", "In the bottom",
    )),
    "Cell": (["apple", "pear", "pear", Decimal(20), True, False, True, False, None], (
        "Is blank", "Is not blank", "Is unique", "Is a duplicate", "Is distinct",
        "Is checked", "Is not checked", "Is TRUE", "Is FALSE",
    )),
}
# Every rule filters column B but these two, which show how a rule finds its column.
otherColumns = {("Number", "Greater than"): "A", ("Number", "Less than"): "D"}

document = pybers.create("en_US")
for sheetName, (values, rules) in sheets.items():
    sheet = document.sheetAdd(sheetName)
    for rule in rules:
        valueColumn = otherColumns.get((sheetName, rule), "B")
        labelColumn = "B" if valueColumn == "A" else "A"
        table = sheet.tableAdd(rule, len(values), 4)
        for row, value in enumerate(values, start=1):
            # pybers writes no checkbox, so the recipe gives these two cells theirs.
            isCheckbox = sheetName == "Cell" and row in (7, 8)
            label = "empty" if value is None else f"input as {value}"
            table.cell(f"{labelColumn}{row}").value = (
                f"{label}, Checkbox" if isCheckbox else label
            )
            if value is not None:
                table.cell(f"{valueColumn}{row}").value = value
document.save(Path(__file__).with_suffix(".numbers"))
