# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The golden confirmation report's text, as the report shows it.

Only `tools/local/lib/golden_confirm.py` is imported, so nothing here drives Numbers.
"""

from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath
from tools.local.lib import golden_confirm as report  # noqa: E402


@pytest.mark.parametrize(("value", "span"), [
    ("big", "`big`"),
    (111.0, "`111.0`"),
    (True, "`true`"),
    ("a`b", "``a`b``"),
    ("`x", "`` `x ``"),
    (None, "nothing"),
    ("", "empty text"),
])
def testAValueIsQuotedAsACodeSpan(value: object, span: str) -> None:
    assert report.formatCodeSpan(value) == span


@pytest.mark.parametrize(("formula", "spaced"), [
    ('=$A$1&" units"', '=$A$1 & " units"'),
    ("=Table 1::A11*2+1", "=Table 1::A11 * 2 + 1"),
    ('=IF(SUM(A1:A10)>10,"a&b","c")', '=IF(SUM(A1:A10) > 10,"a&b","c")'),
    ("=SUM(Sheet 1::Table 1::$B:$C)", "=SUM(Sheet 1::Table 1::$B:$C)"),
    ("=-A1^-2", "=-A1 ^ -2"),
    ("=(1+2)*-3", "=(1 + 2) * -3"),
    ("=50%*2", "=50% * 2"),
    ("=A1<>B1", "=A1 <> B1"),
])
def testAFormulaIsSpacedAroundEachOperator(formula: str, spaced: str) -> None:
    assert report.formatSpacedFormula(formula) == spaced


def testUnreadableFormulaTextIsShownAsWritten() -> None:
    assert report.formatSpacedFormula('="open') == '="open'


def testDataFormatSettingsAreKeyedByTheNameTheHelperGave() -> None:
    elements = [
        {"role": "AXStaticText", "value": "Decimals:", "setting": ""},
        {"role": "AXTextField", "value": "2", "setting": "Decimals"},
        {"role": "AXPopUpButton", "value": "(100)",
         "setting": "Unlabeled PopUpButton 1"},
    ]
    assert report.readDataFormatSettings(elements) == {
        "Decimals": "2", "Unlabeled PopUpButton 1": "(100)",
    }


def testPopUpMenuItemsJoinUnderOneSetting() -> None:
    elements = [
        {"role": "AXTextField", "value": "Item 1", "setting": "Items"},
        {"role": "AXTextField", "value": "Item 2", "setting": "Items"},
    ]
    assert report.readDataFormatSettings(elements) == {"Items": "Item 1, Item 2"}


def testEveryCommittedRecipeHoldsOnlyKeysTheHelperTakes() -> None:
    recipePaths = report.measurementDirectory.glob(f"*{report.recipeSuffix}")
    names = sorted(path.name.removesuffix(report.recipeSuffix) for path in recipePaths)
    recipes = [report.readMeasurementRecipe(name) for name in names]
    steps = [step for recipe in recipes for step in recipe.steps]
    assert any(step.get("setting") == "Rule" for step in steps)


def writeRecipe(directory: Path, step: str) -> str:
    (directory / f"probe{report.recipeSuffix}").write_text(
        f'base = "00-baseline"\n\n[[step]]\n{step}\n'
    )
    return "probe"


def testADrawableStepNamesEachItemByItsClass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(report, "measurementDirectory", tmp_path)
    name = writeRecipe(tmp_path, (
        'action = "drawableSet"\nsheet = "Sheet 1"\nwidth = 600\n'
        'items = [{ drawable = "table", name = "Table 1" }]'
    ))
    steps = report.readMeasurementRecipe(name).steps
    assert steps[0]["items"] == [{"drawable": "table", "name": "Table 1"}]


@pytest.mark.parametrize("item", [
    '{ index = 2 }', '{ drawable = "shape", index = 2, label = "B" }',
])
def testADrawableItemTheHelperCannotReadIsRejected(
    item: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(report, "measurementDirectory", tmp_path)
    name = writeRecipe(tmp_path, f'action = "drawableSet"\nitems = [{item}]')
    with pytest.raises(report.GoldenConfirmError, match="holds an item"):
        report.readMeasurementRecipe(name)


def testAParagraphStyleStepNamesItsRowInNumbersMenu() -> None:
    steps = [
        {"action": "textControlSet", "setting": "Paragraph Style", "value": "Heading"},
        {"action": "select", "range": "A1"},
    ]
    resolved = report.findStyleMenuRows(steps, [findDocumentPath("00-baseline")])
    listed = [
        each.name for each in
        pybers.open(findDocumentPath("00-baseline")).styles.paragraphStyles
        if each.listed
    ]
    assert resolved[0] == steps[0] | {
        "row": listed.index("Heading") + 1, "rows": len(listed)
    }
    assert resolved[1] == steps[1]


def testAParagraphStyleTheMenuLacksIsRejected() -> None:
    steps = [
        {"action": "textControlSet", "setting": "Paragraph Style", "value": "Ipsum"}
    ]
    with pytest.raises(report.GoldenConfirmError, match="'Ipsum' is not in the menu"):
        report.findStyleMenuRows(steps, [findDocumentPath("00-baseline")])


def testATextSliceStepCountsCharacters() -> None:
    steps = [{"action": "textSelect", "range": "C1", "value": "2:4"}]
    resolved = report.findTextSlices(steps, [findDocumentPath("36-unicode-text")])
    assert resolved == [
        steps[0] | {"textStart": 2, "textLength": 2, "text": "\U00020b9fC"}
    ]


def testATextSliceCountsTheTextTypedBeforeIt() -> None:
    steps = [
        {"action": "textType", "range": "C1", "value": "\nLorem"},
        {"action": "textSelect", "range": "C1", "value": "-5:"},
    ]
    resolved = report.findTextSlices(steps, [findDocumentPath("36-unicode-text")])
    assert resolved[1]["text"] == "Lorem"
    assert resolved[1]["textStart"] == 6


def testATextSliceReachingOutsideTheCellIsRejected() -> None:
    steps = [{"action": "textSelect", "range": "C1", "value": "4:9"}]
    with pytest.raises(report.GoldenConfirmError, match="reaches outside"):
        report.findTextSlices(steps, [findDocumentPath("36-unicode-text")])
