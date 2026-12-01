#!/usr/bin/env python3
"""\
Selecting named styles, `@paragraph-style::NAME`, against 105 and 105j.

UPDATES
2026-12-01  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/12/01"

import pytest

import pybers
from conftest import findDocumentPath
from pybers import NamedStyleKind, NamedStyleReference
from pybers.selection.selector import Selector

base = pybers.open(findDocumentPath("105-named-styles-base"))
cased = pybers.open(findDocumentPath("105j-style-name-case"))


def composeParagraph(name: str) -> NamedStyleReference:
    """Return the reference to a named paragraph style."""
    return NamedStyleReference(NamedStyleKind.PARAGRAPH, name)


def composeCharacter(name: str) -> NamedStyleReference:
    """Return the reference to a named character style."""
    return NamedStyleReference(NamedStyleKind.CHARACTER, name)


@pytest.mark.parametrize("text", [
    "@paragraph-style", "@paragraph-style::Body", "@character-style::*[listed=no]",
    "Budget::Q3, @paragraph-style::Heading Fira",
])
def testSelectorTextReadsBackAsWritten(text: str) -> None:
    assert str(Selector.parse(text)) == text


def testKindAloneSelectsEachNameOfItOnceInStylesheetOrder() -> None:
    names = dict.fromkeys(each.name for each in base.styles.paragraphStyles)
    expected = tuple(composeParagraph(each) for each in names)
    assert base.select("@paragraph-style") == expected


def testNameSelectsThatStyleAlone() -> None:
    assert base.select("@character-style::Italic") == (composeCharacter("Italic"),)


def testNameMatchesWithItsCaseAsNumbersHoldsTwoStyles() -> None:
    assert cased.select("@paragraph-style::body") == (composeParagraph("body"),)
    assert cased.select("@paragraph-style::Body") == (composeParagraph("Body"),)


def testListedConditionSelectsTheStylesNoMenuOffers() -> None:
    unlisted = base.select("@paragraph-style::*[listed=no]")
    assert composeParagraph("Default") in unlisted
    assert composeParagraph("Body") not in unlisted


def testExclusionAndPatternSelectByName() -> None:
    assert base.select("@paragraph-style::Heading*:not(Heading Red)") == (
        composeParagraph("Heading"),
    )


def testGroupsMixStylesWithOtherParts() -> None:
    assert base.select("Sheet 1, @character-style::Gray") == (
        pybers.SheetReference("Sheet 1"), composeCharacter("Gray"),
    )


def testNameNoStyleCarriesIsRefusedStatingTheClosest() -> None:
    with pytest.raises(
        pybers.SelectionError, match="The closest is '@paragraph-style::Body'"
    ):
        base.select("@paragraph-style::Bdy")


def testNameNothingIsCloseToIsRefusedListingEachNameOnce() -> None:
    with pytest.raises(pybers.SelectionError) as refused:
        base.select("@paragraph-style::Zzzzzzzz")
    assert str(refused.value).count("Table Title 1") == 1


def testPatternMatchingNothingSelectsNothing() -> None:
    assert base.select("@character-style::Zz*") == ()


def testKindPybersLacksIsRefusedListingTheKinds() -> None:
    with pytest.raises(pybers.SelectorError, match="@para' is not a kind"):
        base.select("@para::Body")


def testDocumentConditionOnAStyleIsRefused() -> None:
    with pytest.raises(pybers.SelectorError, match="The choices are \\[listed\\]"):
        base.select("@paragraph-style[kind=number]")


def testSheetIsRefusedASelectorForStyles() -> None:
    with pytest.raises(pybers.SelectionError, match="which a document holds"):
        base.sheet().select("@paragraph-style")


def testCellWriteSkipsANamedStyleSayingWhat() -> None:
    document = pybers.open(findDocumentPath("105-named-styles-base"))
    changes = document.cellSet("@paragraph-style::Body", 1)
    assert [(each.place, each.reason) for each in changes.skipped] == [
        ("@paragraph-style::Body", "is a named style, not a cell"),
    ]


def testSheetNameStartingWithTheAtMarkerIsEscapedAndSelected() -> None:
    document = pybers.create("en_US")
    document.sheetAdd("@Notes")
    reference = pybers.SheetReference("@Notes")
    assert str(reference) == "\\@Notes"
    assert document.select(str(reference)) == (reference,)
