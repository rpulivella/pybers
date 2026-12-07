# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A run's casing as CSS `text-transform`, and the capital forms All Caps writes beside it.
"""

from pathlib import Path

from test_cli_named_styles import runPybers

import pybers
from conftest import findDocumentPath
from pybers import (
    INITIAL,
    CharacterStyle,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleApplied,
    TextTransform,
    formatTextStyle,
)
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.style._write import applyTextStyle
from pybers.style.typography import countStatedProperties
from pybers.style.typographytext import parseCharacterStyle

oldstyle = FontVariantValue.OLDSTYLE_NUMS
caseForms = [(33, 0), (33, 2)]
smallCapsField = frozendict({"capitalization": "capitalization: kSmallCaps"})
cells: str = "Sheet 1::T::A1:B1"


def findNoIdentifier(kind: type, name: str) -> None:
    """Return no style identifier, since these archives reference none."""
    return None


def writeCharacterProperties(
    style: CharacterStyle, inherited: tswp.CharacterStylePropertiesArchive | None = None
) -> tswp.CharacterStylePropertiesArchive:
    """Return the character properties a style writes over what it inherits."""
    archive = tswp.CharacterStylePropertiesArchive()
    applyTextStyle(style, archive, findNoIdentifier, inherited)
    return archive


def listPairs(archive: tswp.CharacterStylePropertiesArchive) -> list[tuple[int, int]]:
    """Return the feature pairs an archive stores, in order."""
    return [
        (each.feature_type, each.feature_selector) for each in archive.font_features
    ]


def testUppercasePrintsAndReadsBack() -> None:
    assert formatTextStyle(parseCharacterStyle("text-transform: uppercase")) == [
        "text-transform: uppercase",
    ]


def testUppercaseWritesAllCapsWithCapitalFormsAndSpacing() -> None:
    archive = writeCharacterProperties(
        CharacterStyle(textTransform=TextTransform.UPPERCASE)
    )
    assert archive.capitalization == tswp.CharacterStylePropertiesArchive.kAllCaps
    assert listPairs(archive) == caseForms


def testUppercaseKeepsTheFeaturesStatedBesideIt() -> None:
    style = CharacterStyle(
        textTransform=TextTransform.UPPERCASE, fontVariant=[oldstyle]
    )
    assert listPairs(writeCharacterProperties(style)) == [(21, 0), *caseForms]


def testVariationInUppercaseRestatesItsNamedStylesFeatures() -> None:
    named = tswp.CharacterStylePropertiesArchive()
    named.font_features.add(feature_type=21, feature_selector=0)
    archive = writeCharacterProperties(
        CharacterStyle(textTransform=TextTransform.UPPERCASE), named
    )
    assert listPairs(archive) == [(21, 0), *caseForms]


def testSmallCapitalsReplaceNumbersSyntheticSmallCaps() -> None:
    style = CharacterStyle(
        fontVariant=[FontVariantValue.SMALL_CAPS], archiveFields=smallCapsField
    )
    assert "capitalization" not in style.archiveFields
    assert style.textTransform is TextTransform.NONE


def testAnyCasingReplacesNumbersSyntheticSmallCaps() -> None:
    style = CharacterStyle(
        textTransform=TextTransform.UPPERCASE, archiveFields=smallCapsField
    )
    assert "capitalization" not in style.archiveFields


def testSyntheticSmallCapsAloneIsCarriedThrough() -> None:
    assert CharacterStyle(archiveFields=smallCapsField).archiveFields == smallCapsField


def readCellPairs(path: Path, reference: str) -> list[tuple[int, int]]:
    """Return the feature pairs of the paragraph style archive a cell's text names."""
    document = pybers.open(path)
    applied = document.sheet("Sheet 1").table("T").cell(reference).paragraphStyle
    assert applied is not None and applied._identifier is not None
    index = ArchiveIndex(readPackage(path))
    styleType = findArchiveTypeId(tswp.ParagraphStyleArchive)
    variations = [
        archive for archive in index.byIdentifier.values()
        if readArchiveTypeId(archive) == styleType
    ]
    held = [
        index.identifierResolve(each.identifier, tswp.ParagraphStyleArchive)
        for each in variations
    ]
    found = [
        each for each in held
        if each.super.parent.identifier == applied._identifier
        and each.char_properties.capitalization
        == tswp.CharacterStylePropertiesArchive.kAllCaps
    ]
    return listPairs(found[0].char_properties)


def createOldstyleCells(tmp_path: Path) -> Path:
    """Return a saved created table `T` following a style with oldstyle numerals."""
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    document.paragraphStyleAdd(
        "Lorem", ParagraphStyle(fontVariant=[oldstyle]), source="pybers-base"
    )
    document.cellSet(cells, "Lorem (ipsum) 0123", paragraphStyle="Lorem")
    document.save(tmp_path / "caps.numbers")
    return tmp_path / "caps.numbers"


def testScriptSetsUppercaseKeepingTheNamedStylesNumerals(tmp_path: Path) -> None:
    path = createOldstyleCells(tmp_path)
    document = pybers.open(path)
    document.cellParagraphStyleUpdate(
        cells, ParagraphStyle(textTransform=TextTransform.UPPERCASE)
    )
    document.save(path)
    applied = pybers.open(path).sheet("Sheet 1").table("T").cell("A1").paragraphStyle
    assert applied == ParagraphStyleApplied(
        "Lorem", ParagraphStyle(textTransform=TextTransform.UPPERCASE)
    )
    assert readCellPairs(path, "A1") == [(6, 0), (21, 0), *caseForms]


def testCommandSetsUppercase(tmp_path: Path) -> None:
    path = createOldstyleCells(tmp_path)
    result = runPybers(
        "update", path, cells, "--paragraph-style", "text-transform: uppercase"
    )
    assert result.exit_code == 0
    applied = pybers.open(path).sheet("Sheet 1").table("T").cell("B1").paragraphStyle
    assert applied is not None and applied.variation is not None
    assert applied.variation.textTransform is TextTransform.UPPERCASE


def testUppercaseOverNoFeaturesReadsAsInitial() -> None:
    style = CharacterStyle(textTransform=TextTransform.UPPERCASE, fontVariant=INITIAL)
    assert listPairs(writeCharacterProperties(style)) == caseForms


def testTitleCaseMadeInNumbersReadsAsTitleCase() -> None:
    table = pybers.open(findDocumentPath("113b-text-capitalization")).sheet(
        "Sheet 1"
    ).table("Table 1")
    shown = [table.cell(address).paragraphStyle for address in ("A1", "B1", "C1")]
    assert [None if each is None or each.variation is None
            else each.variation.textTransform for each in shown] == [
        TextTransform.TITLE_CASE, TextTransform.CAPITALIZE, None,
    ]


def testTitleCaseWritesTitledWithLinguisticsAsNumbersStoresIt() -> None:
    archive = writeCharacterProperties(
        CharacterStyle(textTransform=TextTransform.TITLE_CASE)
    )
    assert archive.capitalization == tswp.CharacterStylePropertiesArchive.kTitled
    assert archive.capitalization_uses_linguistics


def testCapitalizeWritesTitledAlone() -> None:
    archive = tswp.CharacterStylePropertiesArchive(capitalization_uses_linguistics=True)
    applyTextStyle(
        CharacterStyle(textTransform=TextTransform.CAPITALIZE), archive,
        findNoIdentifier,
    )
    assert archive.capitalization == tswp.CharacterStylePropertiesArchive.kTitled
    assert not archive.HasField("capitalization_uses_linguistics")


def testTitleCaseCountsTwoOverridesAsNumbersDoes() -> None:
    assert countStatedProperties(
        CharacterStyle(textTransform=TextTransform.TITLE_CASE)
    ) == 2
