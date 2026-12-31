# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The features a font includes, and how a style's features are decided against its font.

Each font is Fira Sans, which the tests ship, or one the test builds with no features,
so every case runs on any machine.
"""

from pathlib import Path

import pytest

import pybers
from conftest import (
    buildNumeralFont,
    findFiraSansBook,
    findLines,
    firaSansDirectory,
    goldenDirectory,
    runCommand,
)
from pybers import (
    CharacterStyle,
    FontVariantValue,
    ParagraphStyle,
    PartSkip,
    TypefaceStyleset,
)

smallCaps = FontVariantValue.SMALL_CAPS
tabular = FontVariantValue.TABULAR_NUMS


def buildBareFont(path: Path) -> pybers.TypefaceFont:
    """Write a font holding only tabular digits and no feature, and return it."""
    buildNumeralFont(path, {}, "")
    return pybers.openTypefaces(path).font("Probe")


def findFeatures(font: pybers.TypefaceFont) -> pybers.TypefaceFeatures:
    """Return the features a font includes, which a test's font always yields."""
    features = pybers.findTypefaceFeatures(font)
    assert features is not pybers.UNDETERMINED
    return features


def createTable() -> pybers.Document:
    """Return a created document holding an empty table `T`."""
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    return document


def testFiraSansNamesEachStylisticSetAsTheFontDoes() -> None:
    features = findFeatures(findFiraSansBook())
    assert TypefaceStyleset(3, "Stylistic variant ampersand") in features.stylesets


def testFiraSansCaseRaisesPunctuation() -> None:
    assert findFeatures(findFiraSansBook()).casePunctuationRaised is True


def testFiraSansDrawsEveryNumeralCombination() -> None:
    numerals = findFeatures(findFiraSansBook()).numerals
    assert numerals is not pybers.UNDETERMINED
    assert len(numerals) == 4


@pytest.mark.parametrize("font", [
    "FiraSans-Regular", "SourceSansPro-Regular", "Bitter-Regular",
])
def testAStyleTakesEachNumeralCombinationAFontLists(font: str) -> None:
    known = pybers.openTypefaces().font(postScriptName=font)
    assert known is not None
    numerals = findFeatures(known).numerals
    assert numerals is not pybers.UNDETERMINED and len(numerals) > 1
    document = pybers.create("en_US")
    for number, listed in enumerate(numerals):
        added = document.paragraphStyleAdd(f"Numerals {number}", ParagraphStyle(
            font=font, fontVariant=listed,
        ), source="pybers-base")
        assert added.after.properties.fontVariant == listed


def testAFontWithoutFeaturesIncludesOnlyItsOwnNumerals(tmp_path: Path) -> None:
    features = findFeatures(buildBareFont(tmp_path / "bare.ttf"))
    assert (
        features.fontVariant, features.numerals, features.casePunctuationRaised
    ) == ((tabular,), ((tabular,),), None)


def testAFileThatIsNotAFontIsUndetermined(tmp_path: Path) -> None:
    font = buildBareFont(tmp_path / "bare.ttf")
    (tmp_path / "bare.ttf").write_text("Lorem ipsum")
    assert pybers.findTypefaceFeatures(font) is pybers.UNDETERMINED


def testScriptSettingAFeatureTheFontLacksIsRejectedNamingFontAndValue(
    tmp_path: Path,
) -> None:
    document = createTable()
    with pytest.raises(pybers.WriteError) as rejected:
        document.cellSet("Sheet 1::T::A1", "Lorem", paragraphStyle=ParagraphStyle(
            font=buildBareFont(tmp_path / "bare.ttf"), fontVariant=[smallCaps],
        ))
    assert str(rejected.value).startswith(
        "'small-caps' is not a feature the font Probe-Regular includes."
    )
    assert document.sheets[0].table("T").cell("A1").value is None


def testScriptSettingAFeatureTheFontIncludesWritesIt() -> None:
    document = createTable()
    document.cellSet("Sheet 1::T::A1", "Lorem & ipsum", paragraphStyle=ParagraphStyle(
        font=findFiraSansBook(), fontVariant=[FontVariantValue.STYLESET_3],
    ))
    applied = document.sheets[0].table("T").cell("A1").paragraphStyle
    assert applied is not None and applied.variation is not None
    assert applied.variation.fontVariant == (FontVariantValue.STYLESET_3,)


def testChangingAStyleToAFontLackingItsFeaturesDropsThemAndReports(
    tmp_path: Path,
) -> None:
    document = pybers.create("en_US")
    change = document.paragraphStyleUpdate(
        "pybers-base", ParagraphStyle(font=buildBareFont(tmp_path / "bare.ttf"))
    )
    assert change.after.properties.fontVariant == (tabular,)
    assert change.skipped == (PartSkip(
        "@paragraph-style::pybers-base",
        "states lining-nums, which Probe-Regular lacks, so it was dropped",
    ),)


def testAnOffValueWithNothingToTurnOffIsDroppedRatherThanRejected(
    tmp_path: Path,
) -> None:
    document = createTable()
    written = document.cellSet("Sheet 1::T::A1", "office", paragraphStyle=(
        ParagraphStyle(
            font=buildBareFont(tmp_path / "bare.ttf"),
            fontVariant=[FontVariantValue.NO_COMMON_LIGATURES],
        )
    ))
    assert [each.reason for each in written.skipped] == [
        "states no-common-ligatures, which Probe-Regular lacks, so it was dropped",
    ]


def testAFontPybersCannotFindIsReportedAndItsFeaturesKept() -> None:
    document = pybers.create("en_US")
    added = document.characterStyleAdd("Missing", CharacterStyle(
        font="PybersMissing-Regular", fontVariant=[smallCaps],
    ))
    assert added.after.properties.fontVariant == (smallCaps,)
    assert [each.reason for each in added.skipped] == [
        "specifies PybersMissing-Regular, which pybers cannot find here, so its "
        "features were not validated",
    ]


def testAFeatureASpanStatesThatItsFontLacksIsRejected(tmp_path: Path) -> None:
    document = createTable()
    document.cellSet("Sheet 1::T::A1", "Lorem ipsum", paragraphStyle=ParagraphStyle(
        font=buildBareFont(tmp_path / "bare.ttf"),
    ))
    with pytest.raises(pybers.WriteError, match="'small-caps' is not a feature"):
        document.cellCharacterStyleUpdate(
            "Sheet 1::T::A1:slice(0:5)", CharacterStyle(fontVariant=[smallCaps])
        )
    assert document.sheets[0].table("T").cell("A1").richText is None


def testAFeatureASpanStatesThatItsFontIncludesIsWritten() -> None:
    document = createTable()
    document.cellSet("Sheet 1::T::A1", "Lorem ipsum", paragraphStyle=ParagraphStyle(
        font=findFiraSansBook(),
    ))
    document.cellCharacterStyleUpdate(
        "Sheet 1::T::A1:slice(0:5)", CharacterStyle(fontVariant=[smallCaps])
    )
    richText = document.sheets[0].table("T").cell("A1").richText
    assert richText is not None
    style = richText.paragraphs[0].spans[0].characterStyle
    assert style is not None and style.variation is not None
    assert style.variation.fontVariant == (smallCaps,)


def createSavedTable(tmp_path: Path) -> Path:
    """Return the path of a saved created document holding an empty table `T`."""
    path = tmp_path / "created.numbers"
    createTable().save(path)
    return path


def testCommandSettingAFeatureTheFontLacksIsRejected(tmp_path: Path) -> None:
    path = createSavedTable(tmp_path)
    buildBareFont(tmp_path / "bare.ttf")
    result = runCommand(
        "set", path, "Sheet 1::T::A1", "--paragraph-style",
        "font-family: Probe; font-variant-caps: small-caps",
        "--typefaces", tmp_path / "bare.ttf",
    )
    assert result.exit_code != 0
    assert "'small-caps' is not a feature the font Probe-Regular includes" in (
        result.stderr
    )


def testCommandChangingAStyleToAFontLackingItsFeaturesReportsThemDropped(
    tmp_path: Path,
) -> None:
    path = createSavedTable(tmp_path)
    buildBareFont(tmp_path / "bare.ttf")
    result = runCommand(
        "update", path, "@paragraph-style::pybers-base", "--paragraph-style",
        "font-family: Probe", "--typefaces", tmp_path / "bare.ttf",
    )
    assert result.exit_code == 0, result.stderr
    assert (
        "@paragraph-style::pybers-base  states lining-nums, which Probe-Regular "
        "lacks, so it was dropped"
    ) in result.stderr


def testAFontsFeaturesAreWithheldUntilRead() -> None:
    assert findFiraSansBook().features is pybers.WITHHELD


def testReadingTypefacesFeaturesGivesEachFontItsOwn() -> None:
    font = findFiraSansBook()
    typefaces = pybers.Typefaces((font,)).featuresFind()
    assert typefaces.fonts[0].features == pybers.findTypefaceFeatures(font)


def testAFontsFeaturesReadBackThroughTheJsonForm() -> None:
    typefaces = pybers.Typefaces((findFiraSansBook(),)).featuresFind()
    assert pybers.parseJsonForm(pybers.formatJsonForm(typefaces)) == typefaces


def testCommandShowsWhatAFontIncludesUnderItsLine() -> None:
    result = runCommand("show", firaSansDirectory, "Fira Sans::Book")
    assert result.exit_code == 0
    assert findLines(result, "Stylesets")[0].startswith(
        "Stylesets: 1 'Stylistic variants Bulgarian, different African languages'; "
    )
    assert findLines(result, "Numerals") == [
        "Numerals: lining-nums tabular-nums, lining-nums proportional-nums, "
        "oldstyle-nums tabular-nums, oldstyle-nums proportional-nums",
    ]
    assert findLines(result, "Capital forms") == [
        "Capital forms: raises punctuation"
    ]


def testCommandsFeaturesLineLeavesOutNumeralsStylesetsAndOffValues() -> None:
    result = runCommand("show", firaSansDirectory, "Fira Sans::Book")
    features = findLines(result, "Features")[0].split()
    assert not {"lining-nums", "styleset(3)", "no-common-ligatures"} & set(features)
    assert "small-caps" in features


def testCommandShowsAFontsFeaturesInItsJsonForm() -> None:
    result = runCommand(
        "show", firaSansDirectory, "Fira Sans::Book", "--output-format", "json"
    )
    shown = pybers.parseJsonForm(result.stdout)
    assert isinstance(shown, pybers.Typefaces)
    assert shown.fonts[0].features == pybers.findTypefaceFeatures(findFiraSansBook())


def testCommandShowsWhatADocumentsFontIncludesAboveItsDependents() -> None:
    result = runCommand(
        "show", goldenDirectory / "00-created-cell-dimensions-by-pybers.numbers",
        "@font::FiraSans-Regular",
    )
    assert result.exit_code == 0
    lines = [line.strip() for line in result.stdout.splitlines()]
    assert lines.index("Dependents:") > next(
        position for position, line in enumerate(lines)
        if line.startswith("Features: ")
    )
    assert findLines(result, "Capital forms") == [
        "Capital forms: raises punctuation"
    ]


def testARejectionOverSlicesInTwoFontsLeavesEveryCellUnwritten(
    tmp_path: Path,
) -> None:
    document = createTable()
    document.cellSet("Sheet 1::T::A1", "Lorem\nipsum", paragraphStyle=ParagraphStyle(
        font=findFiraSansBook(),
    ))
    document.cellSet("Sheet 1::T::B1", "Dolor\nsit", paragraphStyle=ParagraphStyle(
        font=buildBareFont(tmp_path / "bare.ttf"),
    ))
    with pytest.raises(pybers.WriteError, match="'small-caps' is not a feature"):
        document.cellParagraphStyleUpdate(
            "Sheet 1::T::A1:slice(0:3), Sheet 1::T::B1:slice(0:3)",
            ParagraphStyle(fontVariant=[smallCaps]),
        )
    assert document.sheets[0].table("T").cell("A1").richText is None


def testAFeatureDroppedFromASliceIsReportedAtTheSlice(tmp_path: Path) -> None:
    document = createTable()
    document.cellSet("Sheet 1::T::A1", "Lorem\nipsum")
    written = document.cellSet("Sheet 1::T::A1:slice(0:3)", paragraphStyle=(
        ParagraphStyle(
            font=buildBareFont(tmp_path / "bare.ttf"),
            fontVariant=[FontVariantValue.NO_COMMON_LIGATURES],
        )
    ))
    assert [(each.place, each.reason) for each in written.skipped] == [(
        "Sheet 1::T::A1:slice(0:3)",
        "states no-common-ligatures, which Probe-Regular lacks, so it was dropped",
    )]


def testTwoFilesSharingAPostScriptNameEachCheckTheirOwnStyles(
    tmp_path: Path,
) -> None:
    (tmp_path / "with").mkdir()
    (tmp_path / "without").mkdir()
    buildNumeralFont(
        tmp_path / "with" / "probe.ttf", {"sc": (600,) * 10},
        "feature smcp { sub zero by zero.sc; } smcp;",
    )
    withSmallCaps = ParagraphStyle(
        font=pybers.openTypefaces(tmp_path / "with").font("Probe"),
        fontVariant=[smallCaps],
    )
    withoutSmallCaps = ParagraphStyle(
        font=buildBareFont(tmp_path / "without" / "probe.ttf"), fontVariant=[smallCaps]
    )
    document = createTable()
    document.cellSet("Sheet 1::T::A1", "Lorem", paragraphStyle=withSmallCaps)
    with pytest.raises(pybers.WriteError, match="'small-caps' is not a feature"):
        document.cellSet("Sheet 1::T::B1", "Lorem", paragraphStyle=withoutSmallCaps)
