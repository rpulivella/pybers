# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Which numeral combinations a font draws, read from its own tables, and the rejection.

Each font here is built by the test itself, so no font's data is committed.
"""

from pathlib import Path

import pytest
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from test_cli_named_styles import runPybers

import pybers
from pybers import FontVariantValue, ParagraphStyle
from pybers.typeface._numerals import findDrawnStatements, findUndrawnNumerals

lining, oldstyle = FontVariantValue.LINING_NUMS, FontVariantValue.OLDSTYLE_NUMS
proportional, tabular = (
    FontVariantValue.PROPORTIONAL_NUMS, FontVariantValue.TABULAR_NUMS
)
digitNames: tuple[str, ...] = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
)
tabularWidth: int = 600
proportionalWidths: tuple[int, ...] = (600, 400, 550, 560, 580, 570, 590, 520, 600, 590)
avenirNext: Path = Path("/System/Library/Fonts/Avenir Next.ttc")
onMacWithAvenirNext = pytest.mark.skipif(
    not avenirNext.exists(), reason="Avenir Next is a Mac's font"
)


def buildNumeralFont(
    path: Path, sets: dict[str, tuple[int, ...]], features: str,
    defaultWidths: tuple[int, ...] = (tabularWidth,) * 10,
) -> Path:
    """Write a font holding the ten digits, a glyph set per suffix, and the features."""
    order = [".notdef", *digitNames]
    widths = dict(zip(digitNames, defaultWidths, strict=True))
    for suffix, setWidths in sets.items():
        names = [f"{name}.{suffix}" for name in digitNames]
        order += names
        widths |= dict(zip(names, setWidths, strict=True))
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap(
        {ord(str(digit)): name for digit, name in enumerate(digitNames)}
    )
    empty = TTGlyphPen(None).glyph()
    builder.setupGlyf({name: empty for name in order})
    builder.setupHorizontalMetrics(
        {name: (widths.get(name, 500), 0) for name in order}
    )
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "Probe", "styleName": "Regular",
                            "psName": "Probe-Regular"})
    builder.setupOS2()
    builder.setupPost()
    if features:
        addOpenTypeFeaturesFromString(builder.font, features)
    builder.save(path)
    return path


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


@onMacWithAvenirNext
def testScriptAddingAStyleAvenirNextCannotDrawIsRejected() -> None:
    document = pybers.create("en_US")
    with pytest.raises(pybers.WriteError) as rejected:
        document.paragraphStyleAdd("Ledger", ParagraphStyle(
            font="AvenirNext-Regular", fontVariant=[oldstyle, tabular],
        ), source="pybers-base")
    assert str(rejected.value) == (
        "'oldstyle-nums tabular-nums' is not a numeral combination the typeface "
        "'Avenir Next' draws. The closest is lining-nums tabular-nums. "
        "Nothing was written."
    )
    assert "Ledger" not in [each.name for each in document.styles.paragraphStyles]


@onMacWithAvenirNext
def testScriptAddingAStyleAvenirNextDrawsIsKept() -> None:
    document = pybers.create("en_US")
    added = document.paragraphStyleAdd("Prose", ParagraphStyle(
        font="AvenirNext-Regular", fontVariant=[oldstyle, proportional],
    ), source="pybers-base")
    assert added.properties.fontVariant == (oldstyle, proportional)


@onMacWithAvenirNext
def testAVariationAvenirNextCannotDrawLeavesTheCellUnwritten() -> None:
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    with pytest.raises(pybers.WriteError):
        document.cellSet("Sheet 1::T::A1", "0123456789", paragraphStyle=ParagraphStyle(
            font="AvenirNext-Regular", fontVariant=[proportional],
        ))
    assert document.sheets[0].table("T").cell("A1").value is None


@onMacWithAvenirNext
def testUpdatingAPropertyOtherThanFontOrNumeralsChecksNothing() -> None:
    document = pybers.create("en_US")
    changed = document.paragraphStyleUpdate(
        "pybers-base", ParagraphStyle(fontSize=12)
    )
    assert changed.after.properties.fontSize == 12


@onMacWithAvenirNext
def testACharacterStyleUpdateStatingAvenirNextNumeralsItCannotDrawIsRejected() -> None:
    document = pybers.create("en_US")
    with pytest.raises(pybers.WriteError, match="'Avenir Next' draws"):
        document.characterStyleUpdate("pybers-small-caps", pybers.CharacterStyle(
            font="AvenirNext-Regular", fontVariant=[oldstyle, tabular],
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
    assert added.properties.font == "PybersMissing-Regular"


@onMacWithAvenirNext
def testCommandAddingAStyleAvenirNextCannotDrawIsRejected(tmp_path: Path) -> None:
    path = tmp_path / "created.numbers"
    pybers.create("en_US").save(path)
    result = runPybers(
        "add", path, "@paragraph-style::Ledger", "--paragraph-style",
        "font-family: Avenir Next; font-variant-numeric: oldstyle-nums tabular-nums",
        "--source", "pybers-base",
    )
    assert result.exit_code != 0
    assert "is not a numeral combination the typeface 'Avenir Next' draws" in (
        result.stderr
    )
    assert "Ledger" not in [
        each.name for each in pybers.open(path).styles.paragraphStyles
    ]
