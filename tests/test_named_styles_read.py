#!/usr/bin/env python3
"""\
Reading a document's named paragraph and character styles, against 105 to 106b.

UPDATES
2026-11-26  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/26"

import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath
from pybers import (
    CharacterStyle,
    CharacterStyleNamed,
    ParagraphStyle,
    ParagraphStyleNamed,
    TextAlign,
    TypefaceSlant,
    TypefaceWeight,
)

base = pybers.open(findDocumentPath("105-named-styles-base"))


def findParagraphStyle(document: pybers.Document, name: str) -> ParagraphStyleNamed:
    """Return the document's named paragraph style with this name."""
    return next(each for each in document.styles.paragraphStyles if each.name == name)


def findCharacterStyle(document: pybers.Document, name: str) -> CharacterStyleNamed:
    """Return the document's named character style with this name."""
    return next(each for each in document.styles.characterStyles if each.name == name)


def testListedParagraphStylesAreTheThemesPresets() -> None:
    listed = {each.name for each in base.styles.paragraphStyles if each.listed}
    assert listed == {
        "Title", "Subtitle", "Heading", "Heading Red", "Body", "Caption",
        "Fixture Para", "Unused Para",
    }


def testKeyedParagraphStyleNoPresetListsIsHidden() -> None:
    assert not findParagraphStyle(base, "Label").listed
    assert not findParagraphStyle(base, "Default").listed


def testListedCharacterStylesAreTheThemesPresets() -> None:
    assert {each.name for each in base.styles.characterStyles if each.listed} == {
        "None", "Unused Char", "Fixture Char", "Link", "Italic", "Emphasis",
        "Strikethrough", "Underline", "Gray",
    }


def testNumbersItalicStatesItsSlantAlone() -> None:
    assert findCharacterStyle(base, "Italic").properties == CharacterStyle(
        fontSlant=TypefaceSlant.ITALIC
    )


def testNumbersEmphasisStatesItsWeightAlone() -> None:
    assert findCharacterStyle(base, "Emphasis").properties == CharacterStyle(
        fontWeight=TypefaceWeight.BOLD
    )


def testColorStoredTwiceReadsAsOneTextColor() -> None:
    gray = findCharacterStyle(base, "Gray").properties
    assert gray.textColor == pybers.Color.parse("color(srgb 0.36862746 0.36862746 "
                                                "0.36862746 / 1)")
    assert gray.archiveFields == frozendict()


def testStyleMadeFromSelectedTextKeepsTheFontItCaptured() -> None:
    fixture = findCharacterStyle(base, "Fixture Char").properties
    assert (fixture.font, fixture.fontSlant) == (
        "HelveticaNeue-Italic", TypefaceSlant.ITALIC,
    )


def testUnnamedPropertyIsCarriedByItsArchiveFieldName() -> None:
    link = findCharacterStyle(base, "Link").properties
    assert link.archiveFields == frozendict(
        {"underline": "underline: kSingleUnderline"}
    )


def testParagraphStyleReadsItsNamedProperties() -> None:
    title = findParagraphStyle(base, "Title").properties
    assert (title.font, title.fontWeight, title.fontSize, title.textAlign) == (
        "HelveticaNeue-Bold", TypefaceWeight.BOLD, Decimal(24), TextAlign.AUTO,
    )


def testReferenceReadsAsTheNameOfTheStyleItSpecifies() -> None:
    body = findParagraphStyle(base, "Body").properties
    assert body.archiveParagraphFields["list_style"] == 'list_style: "None"'


def testDeletedStyleLeftInTheStylesheetIsPassedOver() -> None:
    deleted = pybers.open(findDocumentPath("105e-delete-unused-para"))
    assert "Unused Para" not in {each.name for each in deleted.styles.paragraphStyles}


def testVariationIsNoNamedStyle() -> None:
    names = [each.name for each in base.styles.paragraphStyles]
    assert "" not in names


def testCreatedDocumentListsNoneAndHoldsLinkUnlisted() -> None:
    styles = pybers.create("en_US").styles.characterStyles
    assert [(each.name, each.listed) for each in styles] == [
        ("None", True), ("Link", False),
    ]


def testCreatedDocumentReportsTheStylesItsSaveWrites(tmp_path: Path) -> None:
    created = pybers.create("en_US")
    created.save(tmp_path / "created.numbers")
    assert pybers.open(tmp_path / "created.numbers").styles == created.styles


def testCreatedDocumentListsPybersBaseAndNotDefault() -> None:
    styles = pybers.create("en_US").styles.paragraphStyles
    assert [(each.name, each.listed) for each in styles] == [
        ("Default", False), ("pybers-base", True),
    ]


def testParagraphStyleCarriesEveryCharacterProperty() -> None:
    character = {each.name for each in dataclasses.fields(CharacterStyle)}
    assert character <= {each.name for each in dataclasses.fields(ParagraphStyle)}


def testParagraphPropertyGivenToCharacterStyleIsRefused() -> None:
    with pytest.raises(TypeError, match="textAlign"):
        CharacterStyle(textAlign=TextAlign.CENTER)  # type: ignore[call-arg]


def testStylesReadBackEqualFromTheJsonForm() -> None:
    readBack = pybers.parseJsonForm(pybers.formatJsonForm(base))
    assert isinstance(readBack, pybers.Document)
    assert readBack.styles == base.styles


@pytest.mark.parametrize("named", [
    findParagraphStyle(base, "Heading"), findCharacterStyle(base, "Italic"),
])
def testNamedStyleFormReadsBackEqual(
    named: ParagraphStyleNamed | CharacterStyleNamed,
) -> None:
    assert pybers.parseJsonForm(pybers.formatJsonForm(named)) == named


def testArrayOfStyleFormsReadsBackAsEachStyle() -> None:
    shown = [findParagraphStyle(base, "Body"), findCharacterStyle(base, "Gray")]
    assert pybers.parseJsonForm(pybers.formatJsonForm(shown)) == shown


def testCreatedDefaultStatesWhatPybersBaseStates() -> None:
    created = {each.name: each.properties for each in pybers.create("en_US")
               .styles.paragraphStyles}
    default, base = created["Default"], created["pybers-base"]
    assert [
        (getattr(default, name), getattr(base, name)) for name in (
            "font", "fontSize", "textColor", "lineHeight", "indentFirstLine",
            "indentLeft", "indentRight",
        ) if getattr(default, name) != getattr(base, name)
    ] == []


def testNumbersKeepsWhatACreatedDefaultStates() -> None:
    saved = pybers.open(findDocumentPath("99b-created-document-saved-unedited"))
    default = findParagraphStyle(saved, "Default").properties
    assert (default.font, default.lineHeight) == (
        "AvenirNext-Regular",
        pybers.TextLineHeight(pybers.TextLineHeightMode.EXACTLY, Decimal("15.5")),
    )
