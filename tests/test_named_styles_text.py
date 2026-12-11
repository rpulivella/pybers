# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A text style's CSS text form, each font as the fewest declarations identifying it.
"""

from decimal import Decimal
from pathlib import PurePath

import pytest
from click.testing import CliRunner

import pybers
from conftest import findDocumentPath, firaSansDirectory, removeGutter
from pybers import (
    CharacterStyle,
    ParagraphStyle,
    TextAlign,
    TypefaceFont,
    TypefaceSlant,
    TypefaceSource,
    TypefaceWeight,
    formatTextStyle,
)
from pybers.cli._app import app

fira = pybers.openTypefaces(firaSansDirectory)


def testFontItsWeightAndSlantChooseAlonePrintsAsItsTypeface() -> None:
    style = CharacterStyle(font="FiraSans-SemiBold", fontWeight=TypefaceWeight.BOLD)
    assert formatTextStyle(style, fira) == [
        "font-family: Fira Sans", "font-weight: 600", "font-slant: normal",
    ]


def testFontSharingItsWeightPrintsByPostScriptName() -> None:
    assert formatTextStyle(CharacterStyle(font="FiraSans-Hair"), fira) == [
        "font: FiraSans-Hair",
    ]


def testFontNobodyHereKnowsPrintsByPostScriptName() -> None:
    assert formatTextStyle(CharacterStyle(font="BrandSans-Bold"), fira) == [
        "font: BrandSans-Bold",
    ]


def testFontWithNoTypefacesGivenPrintsByPostScriptName() -> None:
    assert formatTextStyle(CharacterStyle(font="FiraSans-SemiBold")) == [
        "font: FiraSans-SemiBold",
    ]


def testFlagDisagreeingWithItsFontPrintsBesideThePostScriptName() -> None:
    style = CharacterStyle(font="FiraSans-Medium", fontWeight=TypefaceWeight.BOLD)
    assert formatTextStyle(style, fira) == [
        "font: FiraSans-Medium", "font-weight: bold",
    ]


def testSlantWithNoFontPrintsAsTheFlagAlone() -> None:
    style = CharacterStyle(fontSlant=TypefaceSlant.ITALIC)
    assert formatTextStyle(style, fira) == ["font-slant: italic"]


def testParagraphStylePrintsEveryPropertyItStatesInOrder() -> None:
    style = ParagraphStyle(
        font="FiraSans-Book", fontSize=Decimal(18),
        textColor=pybers.Color.parse("#c0392bff"), textAlign=TextAlign.CENTER,
        indentLeft=Decimal("4.5"),
    )
    assert formatTextStyle(style, fira) == [
        "font-family: Fira Sans", "font-weight: 350", "font-slant: normal",
        "font-size: 18pt", "text-color: #c0392bff", "text-align: center",
        "indent-left: 4.5pt",
    ]


def testStyleStatingNothingPrintsNoDeclaration() -> None:
    assert formatTextStyle(CharacterStyle(), fira) == []


def testShowPrintsEachNamedStyleAfterTheSheetsTheUnlistedBadgedLast() -> None:
    result = CliRunner().invoke(
        app, ["show", str(findDocumentPath("105-named-styles-base"))]
    )
    assert result.exit_code == 0, result.output
    lines = removeGutter(result.stdout).splitlines()
    italic = lines.index("Character style: @character-style::Italic")
    assert lines[italic + 1:italic + 3] == ["  Properties:", "    font-slant: italic"]
    parts = [line for line in lines if line.endswith("::Default ‹UNLISTED›")]
    assert parts == ["Paragraph style: @paragraph-style::Default ‹UNLISTED›"]
    assert lines.index(parts[0]) > italic > lines.index("Sheet: Sheet 1  1 table")


@pytest.mark.parametrize(("postScriptName", "weight", "bold", "flag"), [
    ("SFPro-CondensedMedium", 540, True, TypefaceWeight.BOLD),
    ("SFCompact-Medium", 556, False, TypefaceWeight.NORMAL),
    ("NewYork-Semibold", 568, True, TypefaceWeight.BOLD),
])
def testRecordedBoldTraitDecidesTheFlagWhateverTheWeight(
    postScriptName: str, weight: int, bold: bool, flag: TypefaceWeight
) -> None:
    font = TypefaceFont(
        "Measured", "Medium", postScriptName, weight, TypefaceSlant.NORMAL,
        TypefaceSource.CATALOG, PurePath("Measured.ttf"), bold=bold,
    )
    assert pybers.CharacterStyle(font=font).fontWeight is flag


@pytest.mark.parametrize(("weight", "flag"), [
    (590, TypefaceWeight.NORMAL), (600, TypefaceWeight.BOLD),
])
def testUnrecordedBoldTraitFollowsWeightSixHundred(
    weight: int, flag: TypefaceWeight
) -> None:
    font = TypefaceFont(
        "Bitter", "SemiBold", "Bitter-SemiBold", weight, TypefaceSlant.NORMAL,
        TypefaceSource.FILE, PurePath("Bitter.ttf"),
    )
    assert pybers.CharacterStyle(font=font).fontWeight is flag


def testMediumBelowNumbersBoldWeightStatesBothFlagsNormal() -> None:
    medium = TypefaceFont(
        "SF Pro", "Medium", "SFPro-Medium", 510, TypefaceSlant.NORMAL,
        TypefaceSource.CATALOG, PurePath("SF-Pro.ttf"),
    )
    style = pybers.CharacterStyle(font=medium)
    assert (style.fontWeight, style.fontSlant) == (
        TypefaceWeight.NORMAL, TypefaceSlant.NORMAL,
    )


def testFlagContradictingTheFontIsRejected() -> None:
    medium = TypefaceFont(
        "SF Pro", "Medium", "SFPro-Medium", 510, TypefaceSlant.NORMAL,
        TypefaceSource.CATALOG, PurePath("SF-Pro.ttf"),
    )
    with pytest.raises(pybers.TextStyleError, match="contradicts the font SFPro"):
        pybers.CharacterStyle(font=medium, fontWeight=TypefaceWeight.BOLD)


condensedMedium = TypefaceFont(
    "SF Pro", "Condensed Medium", "SFPro-CondensedMedium", 540, TypefaceSlant.NORMAL,
    TypefaceSource.FILE, PurePath("SF-Pro.ttf"),
)


def testGuessedBoldFlagTakesTheOneTheDocumentStates() -> None:
    measured = pybers.open(findDocumentPath("110-font-bold-threshold"))
    added = measured.characterStyleAdd(
        "Condensed", pybers.CharacterStyle(font=condensedMedium)
    )
    assert added.after.properties.fontWeight is TypefaceWeight.BOLD


def testGuessedBoldFlagStandsWhereTheDocumentHasNoEvidence() -> None:
    created = pybers.create("en_US")
    added = created.characterStyleAdd(
        "Condensed", pybers.CharacterStyle(font=condensedMedium)
    )
    assert added.after.properties.fontWeight is TypefaceWeight.NORMAL


def testStatedBoldFlagIsNeverReplacedByTheDocument() -> None:
    measured = pybers.open(findDocumentPath("110-font-bold-threshold"))
    stated = pybers.CharacterStyle(
        font=condensedMedium, fontWeight=TypefaceWeight.NORMAL
    )
    added = measured.characterStyleAdd("Condensed", stated)
    assert added.after.properties.fontWeight is TypefaceWeight.NORMAL


def testTextNamingNoFontReadsNoTypefaces() -> None:
    def raiseReading() -> pybers.Typefaces:
        raise AssertionError("the typefaces were read")

    style = pybers.parseParagraphStyle(
        "font-weight: bold; font-size: 12pt", raiseReading
    )
    assert style.fontSize == Decimal(12)


def testTextNamingAFontReadsTheTypefacesOnce() -> None:
    reads: list[int] = []

    def readFira() -> pybers.Typefaces:
        reads.append(1)
        return fira

    style = pybers.parseParagraphStyle("font-family: Fira Sans", readFira)
    assert style.font == "FiraSans-Regular"
    assert reads == [1]
