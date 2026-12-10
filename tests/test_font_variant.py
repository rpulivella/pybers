# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A text style's OpenType features, named as CSS `font-variant` names them.
"""

import json
from pathlib import Path

import pytest

import pybers
from conftest import (
    findDocumentPath,
    findFiraSansBook,
    findLines,
    goldenDirectory,
    runCommand,
    runShowCommand,
)
from pybers import (
    INITIAL,
    CharacterStyle,
    FontVariantAat,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleProperty,
    TextStyleError,
    formatTextStyle,
)
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers.interchange import formatJsonForm, parseJsonForm
from pybers.style._read import readDrawnLigatures, readFontVariant
from pybers.style._write import applyFontVariant
from pybers.style.typography import (
    removeTextStyleProperty,
    resolveParagraphStyle,
    updateTextStyle,
)
from pybers.style.typographytext import parseCharacterStyle, parseParagraphStyle

oldstyle = FontVariantValue.OLDSTYLE_NUMS
proportional = FontVariantValue.PROPORTIONAL_NUMS
allSmallCaps = FontVariantValue.ALL_SMALL_CAPS
cells: str = "Sheet 1::T::A1:B1"


def buildFeatures(*pairs: tuple[int, int]) -> tswp.CharacterStylePropertiesArchive:
    """Return character properties storing these feature pairs in this order."""
    archive = tswp.CharacterStylePropertiesArchive()
    for featureType, featureSelector in pairs:
        archive.font_features.add(
            feature_type=featureType, feature_selector=featureSelector
        )
    return archive


def readStoredPairs(style: CharacterStyle) -> list[tuple[int, int]]:
    """Return the pairs a style writes, in the order it writes them."""
    archive = tswp.CharacterStylePropertiesArchive()
    applyFontVariant(style, archive)
    return [
        (each.feature_type, each.feature_selector) for each in archive.font_features
    ]


def testSmallCapitalsMadeInNumbersReadAsTheirValuesInStoredOrder() -> None:
    styles = pybers.open(findDocumentPath("05-opentype")).styles.characterStyles
    smallcap = next(each for each in styles if each.name == "smallcap")
    assert smallcap.properties.fontVariant == (allSmallCaps, oldstyle, proportional)


def testThemeStylesStatingNoFeaturesReadAsInitial() -> None:
    styles = pybers.open(findDocumentPath("05-opentype")).styles.paragraphStyles
    assert {each.properties.fontVariant for each in styles} == {INITIAL}


def testPairNamingNoValueReadsAsItsTypeAndSelector() -> None:
    assert readFontVariant(buildFeatures((99, 0), (21, 0))) == (
        FontVariantAat(99, 0), oldstyle,
    )


def testBothSmallCapitalPairsReadAsOneValueInEitherOrder() -> None:
    assert readFontVariant(buildFeatures((37, 1), (6, 1), (38, 1))) == (
        allSmallCaps, proportional,
    )


def testPairContradictingAnEarlierValueReadsAsItsTypeAndSelector() -> None:
    assert readFontVariant(buildFeatures((21, 0), (21, 1))) == (
        oldstyle, FontVariantAat(21, 1),
    )


def testNoFeaturesStoredReadsAsNotStated() -> None:
    assert readFontVariant(tswp.CharacterStylePropertiesArchive()) is None


def testAllSmallCapsWritesBothPairsAsNumbersStoresThem() -> None:
    assert readStoredPairs(CharacterStyle(fontVariant=[allSmallCaps])) == [
        (38, 1), (37, 1),
    ]


def testInitialWritesFeaturesStatedAsNone() -> None:
    archive = buildFeatures((21, 0))
    applyFontVariant(CharacterStyle(fontVariant=INITIAL), archive)
    assert list(archive.font_features) == [] and archive.font_features_null


def testFeaturesReplaceAStoredNoneOfTheirOwn() -> None:
    archive = tswp.CharacterStylePropertiesArchive(font_features_null=True)
    applyFontVariant(CharacterStyle(fontVariant=[oldstyle]), archive)
    assert archive.HasField("font_features_null")
    assert not archive.font_features_null


def testNoFeaturesGivenIsInitial() -> None:
    assert CharacterStyle(fontVariant=()).fontVariant is INITIAL


def testTwoValuesOfOneChoiceAreRejected() -> None:
    with pytest.raises(TextStyleError, match="oldstyle-nums and lining-nums"):
        CharacterStyle(fontVariant=[oldstyle, FontVariantValue.LINING_NUMS])


def testSuperscriptAndOrdinalsAreRejectedSinceNumbersStoresOnePosition() -> None:
    with pytest.raises(TextStyleError, match="super and ordinal"):
        CharacterStyle(fontVariant=[FontVariantValue.SUPER, FontVariantValue.ORDINAL])


def testFeaturesSurviveASaveAndReopen(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    stated = CharacterStyle(fontVariant=[
        allSmallCaps, FontVariantValue.STYLESET_4, FontVariantAat(99, 0),
    ])
    document.characterStyleAdd("Caps", stated)
    document.save(tmp_path / "features.numbers")
    reopened = pybers.open(tmp_path / "features.numbers").styles.characterStyles
    assert next(each for each in reopened if each.name == "Caps").properties == stated


def testShorthandPrintsEachValueInStoredOrder() -> None:
    style = CharacterStyle(fontVariant=[oldstyle, proportional, FontVariantAat(99, 0)])
    assert formatTextStyle(style) == [
        "font-variant: oldstyle-nums proportional-nums aat(99 0)",
    ]


def testInitialPrintsAsNormal() -> None:
    assert formatTextStyle(CharacterStyle(fontVariant=INITIAL)) == [
        "font-variant: normal",
    ]


@pytest.mark.parametrize("text", [
    "font-variant: oldstyle-nums proportional-nums aat(99 0) styleset(4)",
    "font-variant: all-small-caps discretionary-ligatures",
    "font-variant: normal",
])
def testShorthandReadsBackFromItsOwnText(text: str) -> None:
    assert formatTextStyle(parseCharacterStyle(text)) == [text]


def testLonghandReplacesWhatTheShorthandStatesForIt() -> None:
    style = parseParagraphStyle(
        "font-variant: oldstyle-nums small-caps; font-variant-numeric: lining-nums"
    )
    assert style.fontVariant == (
        FontVariantValue.SMALL_CAPS, FontVariantValue.LINING_NUMS,
    )


def testLonghandNormalIsRejectedPointingAtTheRemoval() -> None:
    with pytest.raises(TextStyleError, match="Remove the property font-variant-caps"):
        parseParagraphStyle("font-variant-caps: normal")


def testUpdateReplacesOnlyTheChoiceItStates() -> None:
    base = ParagraphStyle(fontVariant=[oldstyle, proportional, FontVariantAat(99, 0)])
    stated = ParagraphStyle(fontVariant=[FontVariantValue.LINING_NUMS])
    assert updateTextStyle(base, stated).fontVariant == (
        proportional, FontVariantAat(99, 0), FontVariantValue.LINING_NUMS,
    )


def testUpdateStatingNormalReplacesEveryFeature() -> None:
    base = ParagraphStyle(fontVariant=[oldstyle, proportional])
    assert updateTextStyle(base, ParagraphStyle(fontVariant=INITIAL)).fontVariant is (
        INITIAL
    )


def testVariationResolvesOverItsNamedStyleWhole() -> None:
    named = ParagraphStyle(fontVariant=[oldstyle, proportional])
    variation = ParagraphStyle(fontVariant=[FontVariantValue.SMALL_CAPS])
    assert resolveParagraphStyle(named, variation).fontVariant == (
        FontVariantValue.SMALL_CAPS,
    )


def testRemovingALonghandKeepsTheOthers() -> None:
    style = ParagraphStyle(fontVariant=[oldstyle, FontVariantValue.SMALL_CAPS])
    removed = removeTextStyleProperty(style, ParagraphStyleProperty.FONT_VARIANT_CAPS)
    assert removed.fontVariant == (oldstyle,)


def testRemovingTheLastValueLeavesFeaturesNotStated() -> None:
    style = ParagraphStyle(fontVariant=[FontVariantValue.SMALL_CAPS])
    removed = removeTextStyleProperty(style, ParagraphStyleProperty.FONT_VARIANT_CAPS)
    assert removed.fontVariant is None


def createFeaturedCells(tmp_path: Path) -> Path:
    """Return a saved created table `T` stating oldstyle proportional numerals."""
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    document.cellSet(
        cells, "Lorem 0123",
        paragraphStyle=ParagraphStyle(fontVariant=[oldstyle, proportional]),
    )
    document.save(tmp_path / "featured.numbers")
    return tmp_path / "featured.numbers"


def readCellFeatures(path: Path) -> list[object]:
    """Return what each cell's own variation states for its features."""
    table = pybers.open(path).sheet("Sheet 1").table("T")
    applied = [table.cell(address).paragraphStyle for address in ("A1", "B1")]
    return [
        None if each is None or each.variation is None else each.variation.fontVariant
        for each in applied
    ]


def testScriptAddsSmallCapitalsKeepingTheNumerals(tmp_path: Path) -> None:
    path = createFeaturedCells(tmp_path)
    document = pybers.open(path)
    document.cellParagraphStyleUpdate(
        cells, ParagraphStyle(fontVariant=[FontVariantValue.ALL_SMALL_CAPS])
    )
    document.save(path)
    assert readCellFeatures(path) == [(oldstyle, proportional, allSmallCaps)] * 2


def testCommandAddsSmallCapitalsKeepingTheNumerals(tmp_path: Path) -> None:
    path = createFeaturedCells(tmp_path)
    result = runCommand(
        "update", path, cells, "--paragraph-style", "font-variant-caps: all-small-caps"
    )
    assert result.exit_code == 0
    assert readCellFeatures(path) == [(oldstyle, proportional, allSmallCaps)] * 2


def testCommandRemovesOneLonghandKeepingTheRest(tmp_path: Path) -> None:
    path = createFeaturedCells(tmp_path)
    runCommand("update", path, cells, "--paragraph-style", "font-variant: small-caps")
    result = runCommand(
        "remove", path, cells, "--paragraph-style-property", "font-variant-numeric"
    )
    assert result.exit_code == 0
    assert readCellFeatures(path) == [(FontVariantValue.SMALL_CAPS,)] * 2


def testValueWithNoNumbersEquivalentIsRejectedNamingIt() -> None:
    with pytest.raises(TextStyleError, match="'titling-caps' is not a font-variant"):
        parseCharacterStyle("font-variant: titling-caps")


def testValueInAnotherLonghandIsRejectedNamingItsOwn() -> None:
    with pytest.raises(TextStyleError, match="belongs to font-variant-numeric"):
        parseCharacterStyle("font-variant-caps: oldstyle-nums")


def testPairInALonghandIsRejected() -> None:
    with pytest.raises(TextStyleError, match="not a font-variant-numeric value"):
        parseCharacterStyle("font-variant-numeric: aat(21 0)")


def testMalformedPairIsRejected() -> None:
    with pytest.raises(TextStyleError, match="not a pair of whole numbers"):
        parseCharacterStyle("font-variant: aat(40)")


def testJsonFormWritesAPairAsItsTextAndReadsItBack() -> None:
    named = pybers.ParagraphStyleNamed(
        "Body", ParagraphStyle(fontVariant=[oldstyle, FontVariantAat(99, 0)]),
        listed=True,
    )
    text = formatJsonForm(named)
    assert json.loads(text)["paragraphStyle"]["properties"]["fontVariant"] == [
        "oldstyle-nums", "aat(99 0)",
    ]
    assert parseJsonForm(text) == named


def testALigatureValueWritesUseDefaultBesideItsPair() -> None:
    archive = tswp.CharacterStylePropertiesArchive(
        ligatures=tswp.CharacterStylePropertiesArchive.kRequiredLigatures
    )
    applyFontVariant(
        CharacterStyle(fontVariant=[FontVariantValue.DISCRETIONARY_LIGATURES]), archive
    )
    assert archive.ligatures == tswp.CharacterStylePropertiesArchive.kStandardLigatures
    assert [(each.feature_type, each.feature_selector)
            for each in archive.font_features] == [(1, 4)]


def testRareLigaturesWithCommonOffWriteBothPairsUnderUseDefault() -> None:
    style = CharacterStyle(fontVariant=[
        FontVariantValue.NO_COMMON_LIGATURES, FontVariantValue.DISCRETIONARY_LIGATURES,
    ])
    assert readStoredPairs(style) == [(1, 3), (1, 4)]


def testUseNoneOverridesHistoricalLigaturesAsNumbersDrawsThem() -> None:
    archive = buildFeatures((1, 20))
    archive.ligatures = tswp.CharacterStylePropertiesArchive.kRequiredLigatures
    assert readDrawnLigatures(archive, readFontVariant(archive)) == (
        FontVariantValue.NO_COMMON_LIGATURES,
    )


def testUseNoneOverrulesARareLigaturePairAsNumbersDrawsIt() -> None:
    archive = buildFeatures((1, 4))
    archive.ligatures = tswp.CharacterStylePropertiesArchive.kRequiredLigatures
    assert readDrawnLigatures(archive, readFontVariant(archive)) == (
        FontVariantValue.NO_COMMON_LIGATURES,
    )


def testUseAllOverrulesACommonLigaturesOffPairAsNumbersDrawsIt() -> None:
    archive = buildFeatures((21, 0), (1, 3))
    archive.ligatures = tswp.CharacterStylePropertiesArchive.kAllLigatures
    assert readDrawnLigatures(archive, readFontVariant(archive)) == (
        oldstyle, FontVariantValue.DISCRETIONARY_LIGATURES,
    )


def testHistoricalFormMadeInNumbersReadsAsHistoricalForms() -> None:
    assert readFontVariant(buildFeatures((40, 0))) == (
        FontVariantValue.HISTORICAL_FORMS,
    )


def testCreatedBaseStatesLiningTabularNumeralsInSeravek() -> None:
    base = next(
        each for each in pybers.create("en_US").styles.paragraphStyles
        if each.name == "pybers-base"
    ).properties
    assert (base.font, base.fontVariant) == (
        "Seravek", (FontVariantValue.LINING_NUMS, FontVariantValue.TABULAR_NUMS),
    )


def testScriptReadsTheFeaturesACellShows() -> None:
    table = pybers.open(findDocumentPath("112b-font-variant-typography")).sheet(
        "Sheet 1"
    ).table("Table 1")
    shown = table.cellParagraphStyleComputed("B1").fontVariant
    assert shown == (FontVariantValue.DIAGONAL_FRACTIONS,)


def testCommandPrintsTheFeaturesACellStates() -> None:
    # A variation stating no font, so the machine's fonts cannot change the line.
    golden = goldenDirectory / "00-created-font-variants-set-by-pybers.numbers"
    result = runShowCommand(golden, "Sheet 1::Features::B1")
    assert result.exit_code == 0
    assert findLines(result, "Paragraph style") == [
        "Paragraph style: Fira Features; font-variant: all-small-caps",
        "Paragraph style: @paragraph-style::Fira Features",
    ]


def readSavedFeatures(
    document: pybers.Document, tmp_path: Path
) -> tuple[object, frozendict[str, str]]:
    """Return what cell A1 of table `T` states for its features once saved."""
    document.save(tmp_path / "saved.numbers")
    applied = pybers.open(tmp_path / "saved.numbers").sheet("Sheet 1").table(
        "T"
    ).cell("A1").paragraphStyle
    assert applied is not None and applied.variation is not None
    return applied.variation.fontVariant, applied.variation.archiveFields


def createFeaturedCell(
    fontVariant: list[FontVariantValue], font: pybers.TypefaceFont | None = None
) -> pybers.Document:
    """Return a created table `T` whose A1 states these features, in `font` if given."""
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=1, cols=1)
    document.cellSet(
        "Sheet 1::T::A1", "office",
        paragraphStyle=ParagraphStyle(font=font, fontVariant=fontVariant),
    )
    return document



def testRemovingTheLigaturesLonghandLeavesNeitherValueNorMenu(tmp_path: Path) -> None:
    document = createFeaturedCell([oldstyle, FontVariantValue.NO_COMMON_LIGATURES])
    document.cellParagraphStylePropertyRemove(
        "Sheet 1::T::A1", ParagraphStyleProperty.FONT_VARIANT_LIGATURES
    )
    features, archived = readSavedFeatures(document, tmp_path)
    assert features == (oldstyle,) and "ligatures" not in archived


def testUpdatingRareLigaturesKeepsCommonLigaturesAsTheyWere(tmp_path: Path) -> None:
    document = createFeaturedCell(
        [FontVariantValue.NO_COMMON_LIGATURES], findFiraSansBook()
    )
    document.cellParagraphStyleUpdate(
        "Sheet 1::T::A1",
        ParagraphStyle(fontVariant=[FontVariantValue.DISCRETIONARY_LIGATURES]),
    )
    features, archived = readSavedFeatures(document, tmp_path)
    assert features == (
        FontVariantValue.NO_COMMON_LIGATURES, FontVariantValue.DISCRETIONARY_LIGATURES,
    )
    assert "ligatures" not in archived


def testALigatureValueKeepsItsPlaceThroughASave(tmp_path: Path) -> None:
    stated = [FontVariantValue.DISCRETIONARY_LIGATURES, oldstyle]
    features, _ = readSavedFeatures(
        createFeaturedCell(stated, findFiraSansBook()), tmp_path
    )
    assert features == tuple(stated)


def testRemovingALonghandFromFeaturesSetToNoneKeepsThem() -> None:
    style = ParagraphStyle(fontVariant=INITIAL)
    removed = removeTextStyleProperty(style, ParagraphStyleProperty.FONT_VARIANT_CAPS)
    assert removed.fontVariant is INITIAL


@pytest.mark.parametrize("text", ["aat(4294967296 0)", "aat(40 4294967296)"])
def testAPairBeyondWhatNumbersStoresIsRejected(text: str) -> None:
    with pytest.raises(TextStyleError, match="outside the 0 to 4294967295"):
        FontVariantAat.parse(text)


def testRareLigaturesWithCommonOffMadeInNumbersReadAsBoth() -> None:
    assert readFontVariant(buildFeatures((1, 3), (1, 4))) == (
        FontVariantValue.NO_COMMON_LIGATURES, FontVariantValue.DISCRETIONARY_LIGATURES,
    )
