# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Which numeral combinations a font draws, read from its own tables, and the rejection.

Each font here is built by the test itself, so no font's data is committed.
"""

from pathlib import Path

import pytest

import pybers
from conftest import (
    buildNumeralFont,
    digitNames,
    proportionalWidths,
    runCommand,
    tabularWidth,
)
from pybers import FontVariantValue, ParagraphStyle
from pybers.typeface._numerals import findDrawnStatements, findUndrawnNumerals

lining, oldstyle = FontVariantValue.LINING_NUMS, FontVariantValue.OLDSTYLE_NUMS
proportional, tabular = (
    FontVariantValue.PROPORTIONAL_NUMS, FontVariantValue.TABULAR_NUMS
)
# A bundled font that draws lining numerals in either spacing, and no oldstyle tabular.
font: str = "Bitter-Regular"


def buildSubstitution(tag: str, source: str, target: str) -> str:
    """Return a feature substituting every digit with its suffixed form, in feaLib."""
    rules = " ".join(
        f"sub {name}{source} by {name}.{target};" for name in digitNames
    )
    return f"feature {tag} {{ {rules} }} {tag};"


def buildAvenirLike(path: Path) -> Path:
    """Write a font drawing lining tabular, and only proportional oldstyle numerals."""
    return buildNumeralFont(
        path, {"osf": proportionalWidths}, buildSubstitution("onum", "", "osf")
    )


def buildComplete(path: Path) -> Path:
    """Write a font drawing all four numeral combinations."""
    features = " ".join([
        buildSubstitution("onum", "", "tosf"),
        "feature onum { "
        + " ".join(f"sub {name}.lf by {name}.osf;" for name in digitNames)
        + " } onum;",
        buildSubstitution("pnum", "", "lf"),
        "feature pnum { "
        + " ".join(f"sub {name}.tosf by {name}.osf;" for name in digitNames)
        + " } pnum;",
    ])
    return buildNumeralFont(path, {
        "tosf": (tabularWidth,) * 10, "lf": proportionalWidths,
        "osf": proportionalWidths,
    }, features)


def findUndrawn(path: Path, *tags: str) -> frozenset[str] | object:
    """Return the features of a statement the built font does not draw."""
    return findUndrawnNumerals(path, "Probe-Regular", frozenset(tags))


def testAFontWithoutTabularOldstyleDrawsTwoCombinations(tmp_path: Path) -> None:
    font = buildAvenirLike(tmp_path / "probe.ttf")
    assert findDrawnStatements(font, "Probe-Regular") == (
        frozenset({"lnum", "tnum"}), frozenset({"onum", "pnum"}),
    )


def testOldstyleTabularIsUndrawnWhereOnlyProportionalOldstyleExists(
    tmp_path: Path,
) -> None:
    font = buildAvenirLike(tmp_path / "probe.ttf")
    assert findUndrawn(font, "onum", "tnum") == {"tnum"}


def testOldstyleAloneDrawsInItsOnlyWidths(tmp_path: Path) -> None:
    font = buildAvenirLike(tmp_path / "probe.ttf")
    assert findUndrawn(font, "onum") == frozenset()


def testProportionalIsUndrawnInAFontWithoutPnum(tmp_path: Path) -> None:
    font = buildAvenirLike(tmp_path / "probe.ttf")
    assert findUndrawn(font, "pnum") == {"pnum"}


def testSubstitutionsInExtensionLookupsAreFollowed(tmp_path: Path) -> None:
    rules = " ".join(f"sub {name} by {name}.osf;" for name in digitNames)
    font = buildNumeralFont(
        tmp_path / "probe.ttf", {"osf": proportionalWidths},
        f"lookup Oldstyle useExtension {{ {rules} }} Oldstyle; "
        "feature onum { lookup Oldstyle; } onum;",
    )
    assert findUndrawn(font, "onum", "tnum") == {"tnum"}


def testAFontWithFourSetsDrawsEveryCombination(tmp_path: Path) -> None:
    font = buildComplete(tmp_path / "probe.ttf")
    assert findDrawnStatements(font, "Probe-Regular") == tuple(
        frozenset({case, spacing}) for case in ("lnum", "onum")
        for spacing in ("pnum", "tnum")
    )


def testACaseNoFeatureDecidesIsNeverReported(tmp_path: Path) -> None:
    font = buildNumeralFont(tmp_path / "probe.ttf", {}, "", proportionalWidths)
    assert [findUndrawn(font, tag) for tag in ("lnum", "onum", "tnum")] == [
        frozenset(), frozenset(), {"tnum"},
    ]


def testAFileThatIsNotAFontIsUndetermined(tmp_path: Path) -> None:
    (tmp_path / "probe.ttf").write_text("Lorem ipsum")
    assert findUndrawn(tmp_path / "probe.ttf", "tnum") is pybers.UNDETERMINED


def testAMissingFileIsUndetermined(tmp_path: Path) -> None:
    assert findUndrawn(tmp_path / "absent.ttf", "tnum") is pybers.UNDETERMINED


def testAFontReplacedOnDiskIsReadAgain(tmp_path: Path) -> None:
    font = buildAvenirLike(tmp_path / "probe.ttf")
    assert findUndrawn(font, "onum", "tnum") == {"tnum"}
    buildComplete(font)
    assert findUndrawn(font, "onum", "tnum") == frozenset()


def testScriptAddingAStyleItsFontCannotDrawIsRejected() -> None:
    document = pybers.create("en_US")
    with pytest.raises(pybers.WriteError) as rejected:
        document.paragraphStyleAdd("Ledger", ParagraphStyle(
            font=font, fontVariant=[oldstyle, tabular],
        ), source="pybers-base")
    assert str(rejected.value) == (
        "'oldstyle-nums tabular-nums' is not a numeral combination the typeface "
        "'Bitter' draws. The closest is lining-nums tabular-nums. "
        "Nothing was written."
    )
    assert "Ledger" not in [each.name for each in document.styles.paragraphStyles]


def testScriptAddingAStyleItsFontDrawsIsKept() -> None:
    document = pybers.create("en_US")
    added = document.paragraphStyleAdd("Prose", ParagraphStyle(
        font=font, fontVariant=[lining, proportional],
    ), source="pybers-base")
    assert added.after.properties.fontVariant == (lining, proportional)


def testCaseIsReadFromTheFiguresAndNotFromTheFeatureThatChangedThem() -> None:
    # Bitter's `pnum` alone turns its digits oldstyle, before `onum` reaches them.
    document = pybers.create("en_US")
    added = document.paragraphStyleAdd("Prose", ParagraphStyle(
        font=font, fontVariant=[oldstyle, proportional],
    ), source="pybers-base")
    assert added.after.properties.fontVariant == (oldstyle, proportional)


def testAVariationItsFontCannotDrawLeavesTheCellUnwritten() -> None:
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    with pytest.raises(pybers.WriteError):
        document.cellSet("Sheet 1::T::A1", "0123456789", paragraphStyle=ParagraphStyle(
            font=font, fontVariant=[oldstyle, tabular],
        ))
    assert document.sheets[0].table("T").cell("A1").value is None


def testUpdatingAPropertyOtherThanFontOrNumeralsChecksNothing() -> None:
    document = pybers.create("en_US")
    changed = document.paragraphStyleUpdate(
        "pybers-base", ParagraphStyle(fontSize=12)
    )
    assert changed.after.properties.fontSize == 12


def testACharacterStyleUpdateStatingNumeralsItsFontCannotDrawIsRejected() -> None:
    document = pybers.create("en_US")
    with pytest.raises(pybers.WriteError, match="'Bitter' draws"):
        document.characterStyleUpdate("pybers-small-caps", pybers.CharacterStyle(
            font=font, fontVariant=[oldstyle, tabular],
        ))
    assert findCharacterFont(document, "pybers-small-caps") is None


def findCharacterFont(document: pybers.Document, name: str) -> object:
    """Return the font a named character style states."""
    return next(
        each for each in document.styles.characterStyles if each.name == name
    ).properties.font


def testAFontPybersDoesNotKnowIsRejectedNothing() -> None:
    document = pybers.create("en_US")
    added = document.paragraphStyleAdd("Unknown", ParagraphStyle(
        font="PybersMissing-Regular", fontVariant=[oldstyle, tabular],
    ), source="pybers-base")
    assert added.after.properties.font == "PybersMissing-Regular"


def testCommandAddingAStyleItsFontCannotDrawIsRejected(tmp_path: Path) -> None:
    path = tmp_path / "created.numbers"
    pybers.create("en_US").save(path)
    result = runCommand(
        "add", path, "@paragraph-style::Ledger", "--paragraph-style",
        "font-family: Bitter; font-variant-numeric: oldstyle-nums tabular-nums",
        "--source", "pybers-base",
    )
    assert result.exit_code != 0
    assert "is not a numeral combination the typeface 'Bitter' draws" in (
        result.stderr
    )
    assert "Ledger" not in [
        each.name for each in pybers.open(path).styles.paragraphStyles
    ]
