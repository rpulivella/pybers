# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's filter read as the rules a person chose in Numbers.

Each table of a `152` or `154` measurement is named for the rule its recipe set, so the
rule read must be that one.
"""

import datetime
import re
from pathlib import Path

import pytest

import pybers
from conftest import (
    allDocuments,
    findDocumentPath,
    openSharedDocument,
    runShowCommand,
)
from pybers import (
    CellComparison,
    DateTimeComparison,
    DurationComparison,
    NumberComparison,
    TableFilter,
    TableFilterColumn,
    TableFilterDateUnit,
    TableFilterMatch,
    TableFilterRankUnit,
    TableFilterRule,
    TableFilterRuleCell,
    TableFilterRuleDateTime,
    TableFilterRuleDuration,
    TableFilterRuleNumber,
    TableFilterRuleText,
    TableFilterRuleUnknown,
    TextComparison,
)
from pybers._generated import TSTArchives_pb2 as tst
from pybers.table._filters import readFilterColumns
from pybers.table.filtercells import FilterDay, formatJoinedText
from pybers.table.filters import matchBodyRows
from pybers.table.tracks import listHiddenTracks

hour = datetime.timedelta(hours=1)
values, percent = TableFilterRankUnit.VALUES, TableFilterRankUnit.PERCENT
day, week = TableFilterDateUnit.DAY, TableFilterDateUnit.WEEK
month, quarter = TableFilterDateUnit.MONTH, TableFilterDateUnit.QUARTER
year = TableFilterDateUnit.YEAR


def buildRelative(
    comparison: DateTimeComparison, unit: TableFilterDateUnit, *counts: int
) -> TableFilterRuleDateTime:
    return TableFilterRuleDateTime(comparison, counts, unit)


numberRules: dict[str, TableFilterRule] = {
    "Equal to": TableFilterRuleNumber(NumberComparison.EQUAL_TO, 20),
    "Not equal to": TableFilterRuleNumber(NumberComparison.NOT_EQUAL_TO, 20),
    "Greater than": TableFilterRuleNumber(NumberComparison.GREATER_THAN, 20),
    "Greater than or equal to": TableFilterRuleNumber(
        NumberComparison.GREATER_THAN_OR_EQUAL_TO, 20
    ),
    "Less than": TableFilterRuleNumber(NumberComparison.LESS_THAN, 20),
    "Less than or equal to": TableFilterRuleNumber(
        NumberComparison.LESS_THAN_OR_EQUAL_TO, 20
    ),
    "Is positive": TableFilterRuleNumber(NumberComparison.POSITIVE),
    "Is negative": TableFilterRuleNumber(NumberComparison.NEGATIVE),
    "Between": TableFilterRuleNumber(NumberComparison.BETWEEN, [10, 30]),
    "Not between": TableFilterRuleNumber(NumberComparison.NOT_BETWEEN, [10, 30]),
    "Above average": TableFilterRuleNumber(NumberComparison.ABOVE_AVERAGE),
    "Below average": TableFilterRuleNumber(NumberComparison.BELOW_AVERAGE),
    "In the top": TableFilterRuleNumber(NumberComparison.TOP, 3, values),
    "In the bottom": TableFilterRuleNumber(NumberComparison.BOTTOM, 50, percent),
}
textRules: dict[str, TableFilterRule] = {
    name: TableFilterRuleText(comparison, "apple")
    for name, comparison in {
        "Is": TextComparison.IS, "Is not": TextComparison.IS_NOT,
        "Starts with": TextComparison.STARTS_WITH,
        "Does not start with": TextComparison.NOT_STARTS_WITH,
        "Ends with": TextComparison.ENDS_WITH,
        "Does not end with": TextComparison.NOT_ENDS_WITH,
        "Contains": TextComparison.CONTAINS,
        "Does not contain": TextComparison.NOT_CONTAINS,
    }.items()
}
lastDay = datetime.datetime(2026, 12, 31)
dateRules: dict[str, TableFilterRule] = {
    "Yesterday": TableFilterRuleDateTime(DateTimeComparison.YESTERDAY),
    "Today": TableFilterRuleDateTime(DateTimeComparison.TODAY),
    "Tomorrow": TableFilterRuleDateTime(DateTimeComparison.TOMORROW),
    "In this": buildRelative(DateTimeComparison.IN_THIS, month),
    "In the next": buildRelative(DateTimeComparison.IN_NEXT, week, 1),
    "In the last": buildRelative(DateTimeComparison.IN_LAST, day, 7),
    "Exactly": buildRelative(DateTimeComparison.ON_RELATIVE, day, -3),
    "Before": buildRelative(DateTimeComparison.BEFORE_RELATIVE, day, -3),
    "After": buildRelative(DateTimeComparison.AFTER_RELATIVE, day, -3),
    "Between": buildRelative(DateTimeComparison.BETWEEN_RELATIVE, day, -7, -1),
    "The date": TableFilterRuleDateTime(DateTimeComparison.ON, lastDay),
    "Before the date": TableFilterRuleDateTime(DateTimeComparison.BEFORE, lastDay),
    "After the date": TableFilterRuleDateTime(DateTimeComparison.AFTER, lastDay),
    "In the range": TableFilterRuleDateTime(
        DateTimeComparison.BETWEEN,
        [datetime.datetime(2026, 12, 28), datetime.datetime(2027, 1, 3)],
    ),
}
durationRules: dict[str, TableFilterRule] = {
    "Equal to": TableFilterRuleDuration(DurationComparison.EQUAL_TO, hour),
    "Not equal to": TableFilterRuleDuration(DurationComparison.NOT_EQUAL_TO, hour),
    "Greater than": TableFilterRuleDuration(DurationComparison.GREATER_THAN, hour),
    "Greater than or equal to": TableFilterRuleDuration(
        DurationComparison.GREATER_THAN_OR_EQUAL_TO, hour
    ),
    "Less than": TableFilterRuleDuration(DurationComparison.LESS_THAN, hour),
    "Less than or equal to": TableFilterRuleDuration(
        DurationComparison.LESS_THAN_OR_EQUAL_TO, hour
    ),
    "Between": TableFilterRuleDuration(
        DurationComparison.BETWEEN, [hour / 2, hour * 1.5]
    ),
    "Not between": TableFilterRuleDuration(
        DurationComparison.NOT_BETWEEN, [hour / 2, hour * 1.5]
    ),
    "Above average": TableFilterRuleDuration(DurationComparison.ABOVE_AVERAGE),
    "Below average": TableFilterRuleDuration(DurationComparison.BELOW_AVERAGE),
    "In the top": TableFilterRuleDuration(
        DurationComparison.TOP, 3, values
    ),
    "In the bottom": TableFilterRuleDuration(
        DurationComparison.BOTTOM, 50, percent
    ),
}
cellRules: dict[str, TableFilterRule] = {
    name: TableFilterRuleCell(comparison) for name, comparison in {
        "Is blank": CellComparison.BLANK, "Is not blank": CellComparison.NOT_BLANK,
        "Is unique": CellComparison.UNIQUE, "Is a duplicate": CellComparison.DUPLICATE,
        "Is distinct": CellComparison.DISTINCT, "Is checked": CellComparison.CHECKED,
        "Is not checked": CellComparison.NOT_CHECKED, "Is TRUE": CellComparison.TRUE,
        "Is FALSE": CellComparison.FALSE,
    }.items()
}
unitRules: dict[str, TableFilterRule] = {
    "This week": buildRelative(DateTimeComparison.IN_THIS, week),
    "This quarter": buildRelative(DateTimeComparison.IN_THIS, quarter),
    "This year": buildRelative(DateTimeComparison.IN_THIS, year),
    "Next 2 days": buildRelative(DateTimeComparison.IN_NEXT, day, 2),
    "Next 1 quarter": buildRelative(DateTimeComparison.IN_NEXT, quarter, 1),
    "Last 1 month": buildRelative(DateTimeComparison.IN_LAST, month, 1),
    "3 days from now": buildRelative(DateTimeComparison.ON_RELATIVE, day, 3),
    "2 weeks ago": buildRelative(DateTimeComparison.ON_RELATIVE, week, -2),
    "1 year from now": buildRelative(DateTimeComparison.ON_RELATIVE, year, 1),
    "Before 1 month ago": buildRelative(DateTimeComparison.BEFORE_RELATIVE, month, -1),
    "After 1 week from now": buildRelative(DateTimeComparison.AFTER_RELATIVE, week, 1),
}
measured: list[tuple[str, str, dict[str, TableFilterRule]]] = [
    ("152b-filter-rules-number", "Number", numberRules),
    ("152c-filter-rules-text", "Text", textRules),
    ("152d-filter-rules-date", "Date", dateRules),
    ("152e-filter-rules-duration", "Duration", durationRules),
    ("152f-filter-rules-cell", "Cell", cellRules),
    ("154e-filter-variants-date", "Date", unitRules),
]


def readTable(stem: str, sheet: str, table: str) -> pybers.Table:
    return openSharedDocument(findDocumentPath(stem)).sheet(sheet).table(table)


@pytest.mark.parametrize(("stem", "sheet", "name", "rule"), [
    (stem, sheet, name, rule)
    for stem, sheet, rules in measured for name, rule in rules.items()
])
def testARuleReadsAsThePersonSetIt(
    stem: str, sheet: str, name: str, rule: TableFilterRule
) -> None:
    column = {"Greater than": "A", "Less than": "D"}.get(name, "B")
    expected = TableFilter([
        TableFilterColumn(column if sheet == "Number" else "B", [rule])
    ])

    found = readTable(stem, sheet, name).filter

    assert found == expected
    expected.validate()


def testEveryMeasuredRuleOfTheCatalogIsExpectedHere() -> None:
    for stem, sheet, rules in measured[:5]:
        tables = openSharedDocument(findDocumentPath(stem)).sheet(sheet).tables
        assert {each.name for each in tables} == set(rules), stem


@pytest.mark.parametrize(("name", "match"), [
    ("Two rules and a column\\, all", TableFilterMatch.ALL),
    ("Two rules and a column\\, any", TableFilterMatch.ANY),
])
def testRulesOnOneColumnStayTogether(name: str, match: TableFilterMatch) -> None:
    found = readTable("154f-filter-variants-grouped", "Grouped", name).filter
    assert found == TableFilter([
        TableFilterColumn("B", [
            TableFilterRuleNumber(NumberComparison.LESS_THAN, 5),
            TableFilterRuleNumber(NumberComparison.GREATER_THAN, 15),
        ]),
        TableFilterColumn("C", [TableFilterRuleText(TextComparison.IS, "yes")]),
    ], match)


@pytest.mark.parametrize("stem", ["129-tracks-base", "152-filter-rules-probe"])
def testATableWithNoRuleHasNoFilter(stem: str) -> None:
    for sheet in openSharedDocument(findDocumentPath(stem)).sheets:
        assert [table.filter for table in sheet.tables] == [None] * len(sheet.tables)


@pytest.mark.parametrize(("stem", "selector", "lines"), [
    ("154f-filter-variants-grouped", "Grouped::Two rules and a column\\, any", [
        "Filter: match: any; enabled: true",
        "B: number less-than 5, number greater-than 15",
        'C: text is "yes"',
    ]),
    ("152b-filter-rules-number", "Number::In the top", [
        "Filter: match: all; enabled: true", "B: number top 3 values",
    ]),
    ("152d-filter-rules-date", "Date::Before", [
        "Filter: match: all; enabled: true", "B: date-time before-relative -3 day",
    ]),
    ("152d-filter-rules-date", "Date::The date", [
        "Filter: match: all; enabled: true", 'B: date-time on "2026-12-31 00:00:00"',
    ]),
    ("152e-filter-rules-duration", "Duration::Between", [
        "Filter: match: all; enabled: true", 'B: duration between "30m" "1h 30m"',
    ]),
])
def testShowPrintsAFilterUnderItsTable(
    stem: str, selector: str, lines: list[str]
) -> None:
    shown = runShowCommand(findDocumentPath(stem), selector).stdout.splitlines()
    start = shown.index(f"   {lines[0]}")
    assert [each.strip() for each in shown[start:start + len(lines) + 1]] == [
        *lines, ""
    ]


def testShowPrintsNoFilterForATableWithoutOne() -> None:
    shown = runShowCommand(findDocumentPath("129-tracks-base"), "Sheet 1::Table 1")
    assert "Filter:" not in shown.stdout


def buildStoredFilter(
    predicateType: int, qualifier: int = 0, argumentType: int = 0
) -> tst.FilterSetArchive:
    stored = tst.FilterSetArchive(filter_offsets=[0, 1])
    predicate = stored.filter_rules.add().predicate
    predicate.predicate_type = predicateType
    predicate.qualifier1, predicate.qualifier2 = qualifier, 0
    predicate.param_value0.arg_type = 4
    predicate.param_value0.relative_cell_ref.relative_column_offset = 1
    predicate.param_value1.arg_type = argumentType
    return stored


@pytest.mark.parametrize("stored", [
    buildStoredFilter(999), buildStoredFilter(33, qualifier=77),
    buildStoredFilter(5, argumentType=4), buildStoredFilter(5),
], ids=["type", "unit", "argument", "missing value"])
def testARuleNoMeasurementExplainsReadsAsUnknown(stored: tst.FilterSetArchive) -> None:
    predicateType = stored.filter_rules[0].predicate.predicate_type
    assert readFilterColumns(stored) == [
        TableFilterColumn("C", [TableFilterRuleUnknown(predicateType)])
    ]


def testRulesOutsideEveryGroupAreStillRead() -> None:
    stored = buildStoredFilter(34)
    del stored.filter_offsets[:]
    assert readFilterColumns(stored) == [
        TableFilterColumn("C", [TableFilterRuleCell(CellComparison.BLANK)])
    ]


@pytest.mark.parametrize(("rule", "message"), [
    (TableFilterRuleNumber(NumberComparison.BETWEEN, 5),
     "The number rule `between` is missing an operand. Provide two operands."),
    (TableFilterRuleNumber(NumberComparison.POSITIVE, 5),
     "The number rule `positive` does not require an operand. Remove the operand."),
    (TableFilterRuleNumber(NumberComparison.LESS_THAN, [5, 6]),
     "The number rule `less-than` requires only one operand. Provide one operand."),
    (TableFilterRuleNumber(NumberComparison.TOP, 3),
     "The number rule `top` is missing its `unit`. Provide `unit`."),
    (TableFilterRuleNumber(NumberComparison.EQUAL_TO, 3, values),
     "The number rule `equal-to` does not require `unit`. Remove `unit`."),
    (TableFilterRuleNumber(NumberComparison.TOP, -1, values), "cannot be negative"),
    (TableFilterRuleNumber(NumberComparison.EQUAL_TO, "5"),  # type: ignore[arg-type]
     "is not a finite number"),
    (TableFilterRuleText("is", "a"),  # type: ignore[arg-type]
     "Provide `TextComparison.IS`"),
    (TableFilterRuleText(None, "a"),  # type: ignore[arg-type]
     "A text rule is missing its comparison. Provide a comparison."),
])
def testARuleItsComparisonCannotTakeIsRejected(
    rule: TableFilterRule, message: str
) -> None:
    with pytest.raises(pybers.WriteError, match=re.escape(message)):
        TableFilter([TableFilterColumn("B", [rule])]).validate()


@pytest.mark.parametrize("held", [
    TableFilter([]), TableFilter([TableFilterColumn("B", [])]),
])
def testAFilterHoldingNothingIsRejected(held: TableFilter) -> None:
    with pytest.raises(pybers.WriteError, match="is unable to judge a row"):
        held.validate()


def testAPartOfAnotherTypeIsRejected() -> None:
    held = TableFilter([TableFilterColumn("B", ["x"])])  # type: ignore[list-item]
    with pytest.raises(pybers.WriteError, match=re.escape(
        "The filter on column B holds 'x', which is not a `TableFilterRule`."
    )):
        held.validate()


# The day each measurement was saved, which its relative dates count from.
savedDay = FilterDay(datetime.date(2026, 12, 31), weekStart=6)
# Each holds rows its filter contradicts, or was saved before Numbers applied it.
staleStems = {
    "149-filter-stale-values-probe", "150-filter-stale-formulas-probe",
    "151-filter-stale-unmarked-probe", "151b-filter-stale-unmarked-saved",
    "158-filter-written-probe",
}
# Written without the engine owner Numbers applies a filter through.
ownerlessNames = {"Rule alone", "Rewrite asked", "With formula"}
filteredTables = [
    (path, sheet.name, position)
    for path in allDocuments if path.stem not in staleStems
    for sheet in openSharedDocument(path).sheets
    for position, table in enumerate(sheet.tables)
    if table.filter is not None and table.name not in ownerlessNames
]


@pytest.mark.parametrize(
    ("path", "sheet", "position"), filteredTables,
    ids=[f"{path.stem}-{position}" for path, _, position in filteredTables],
)
def testAFilterShowsExactlyTheRowsNumbersShows(
    path: Path, sheet: str, position: int
) -> None:
    table = openSharedDocument(path).sheet(sheet).tables[position]
    assert table.filter is not None
    hidden = {
        row for row, causes in listHiddenTracks(table, rows=True).items()
        if pybers.TrackVisibility.FILTER in causes
    }
    matched = matchBodyRows(table, table.filter, savedDay)
    assert {row for row, shown in matched.items() if shown is not True} == hidden
    assert pybers.UNDETERMINED not in matched.values()


@pytest.mark.parametrize("stem", ["157b-value-text-saved", "157c-value-text-de-saved"])
def testATextRuleReadsAValueAsNumbersWritesIt(stem: str) -> None:
    table = next(
        each for sheet in openSharedDocument(findDocumentPath(stem)).sheets
        for each in sheet.tables if each.name == "Text"
    )
    for row in range(1, table.rowCount + 1):
        held = table.cells.get(pybers.CellAddress(row, 2))
        text = "" if held is None else formatJoinedText(held)
        if text is pybers.UNDETERMINED:
            # Numbers writes a date before 1582 in the Julian calendar.
            assert table.cell(f"C{row}").value == "0986-12-28"
            continue
        assert text == (table.cell(f"C{row}").value or ""), row


def testAWeekNoMeasurementCoversIsUnknown() -> None:
    table = readTable("154e-filter-variants-date", "Date", "This week")
    assert table.filter is not None
    day = FilterDay(datetime.date(2026, 12, 31))
    assert {*matchBodyRows(table, table.filter, day).values()} == {pybers.UNDETERMINED}


def testAFilterThatIsOffShowsEveryRow() -> None:
    table = readTable("152b-filter-rules-number", "Number", "Equal to")
    assert table.filter is not None
    off = TableFilter(table.filter.columns, isEnabled=False)
    assert {*matchBodyRows(table, off, savedDay).values()} == {True}


def testARowWaitingOnAFormulaIsUnknownAndNoOther() -> None:
    table = pybers.open(
        findDocumentPath("150-filter-stale-formulas-probe")
    ).table()
    assert table.filter is not None
    matched = matchBodyRows(table, table.filter, savedDay)
    assert {row for row, shown in matched.items() if shown is pybers.UNDETERMINED} == {
        3, 5
    }
