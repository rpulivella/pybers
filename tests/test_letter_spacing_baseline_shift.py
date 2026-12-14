# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Letter spacing and baseline shift, as `letter-spacing` and `baseline-shift` state them.
"""

from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, runCommand
from pybers import (
    CharacterStyle,
    ParagraphStyle,
    ParagraphStyleApplied,
    ParagraphStyleProperty,
    PybersError,
    formatTextStyle,
    parseCharacterStyle,
    parseParagraphStyle,
)

cells: str = "Sheet 1::T::A1:B1"


def readMeasuredStyle(reference: str) -> ParagraphStyle:
    """Return the variation a cell of `120-text-tracking` sets on its own text."""
    table = pybers.open(findDocumentPath("120-text-tracking")).sheet("Sheet 1").table(
        "Table 1"
    )
    applied = table.cell(reference).paragraphStyle
    assert applied is not None and applied.variation is not None
    return applied.variation


@pytest.mark.parametrize(("text", "shown"), [
    ("letter-spacing: 10%", "letter-spacing: 10%"),
    ("letter-spacing: normal", "letter-spacing: normal"),
    ("letter-spacing: 0", "letter-spacing: normal"),
    ("letter-spacing: 0%", "letter-spacing: normal"),
    ("letter-spacing: -2.5%", "letter-spacing: -2.5%"),
    ("baseline-shift: 3pt", "baseline-shift: 3pt"),
    ("baseline-shift: -1.5pt", "baseline-shift: -1.5pt"),
])
def testDeclarationPrintsAsCssStatesIt(text: str, shown: str) -> None:
    assert formatTextStyle(parseCharacterStyle(text)) == [shown]


@pytest.mark.parametrize("value", ["1.2pt", "0.1em", "wide"])
def testLetterSpacingOtherThanAPercentIsRejected(value: str) -> None:
    with pytest.raises(PybersError) as raised:
        parseCharacterStyle(f"letter-spacing: {value}")
    assert str(raised.value) == (
        f"The letter-spacing {value!r} is not a percentage. Write it as `10%`, a "
        "fraction of the font size."
    )


def testNormalLetterSpacingIsZero() -> None:
    assert parseCharacterStyle("letter-spacing: normal").letterSpacing == 0


@pytest.mark.parametrize("value", ["super", "sub", "20%", "3"])
def testBaselineShiftOtherThanPointsIsRejected(value: str) -> None:
    with pytest.raises(PybersError) as raised:
        parseCharacterStyle(f"baseline-shift: {value}")
    assert str(raised.value) == (
        f"The baseline-shift {value!r} is not a length in points. Specify a baseline "
        "shift as `3pt`, positive to raise the text or negative to lower it."
    )


@pytest.mark.parametrize(("reference", "spacing"), [
    ("B1", Decimal(10)), ("D1", Decimal(10)), ("G1", Decimal(2)),
    ("I1", Decimal(-10)),
])
def testNumbersCharacterSpacingReadsAsTheWholePercentTyped(
    reference: str, spacing: Decimal
) -> None:
    assert readMeasuredStyle(reference).letterSpacing == spacing


def testNumbersBaselineReadsAsSignedPoints() -> None:
    assert [readMeasuredStyle(each).baselineShift for each in ("J1", "L1", "M1")] == [
        Decimal(2), Decimal(3), Decimal(-3),
    ]


def testPartlyShiftedTextReadsOnItsSpan() -> None:
    table = pybers.open(findDocumentPath("120-text-tracking")).sheet("Sheet 1").table(
        "Table 1"
    )
    [paragraph] = table.cell("N1").richText.paragraphs  # type: ignore[union-attr]
    applied = paragraph.spans[1].characterStyle
    assert applied is not None and applied.variation is not None
    assert applied.variation.baselineShift == Decimal(3)


def testBlankTemplatesTitleReadsAsMinusOnePercent() -> None:
    document = pybers.open(findDocumentPath("00-baseline"))
    [title] = [each for each in document.styles.paragraphStyles if each.name == "Title"]
    assert title.properties.letterSpacing == Decimal(-1)


@pytest.mark.parametrize("name", ["letter-spacing", "baseline-shift"])
def testEachIsACharacterPropertyBothStylesHold(name: str) -> None:
    assert ParagraphStyleProperty(name).isCharacterProperty


def testParagraphStyleTakesBothProperties() -> None:
    style = parseParagraphStyle("letter-spacing: 5%; baseline-shift: 2pt")
    assert (style.letterSpacing, style.baselineShift) == (Decimal(5), Decimal(2))


def createLoremCells(tmp_path: Path) -> Path:
    """Return a saved created table `T` whose two cells hold Lorem ipsum."""
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    document.cellSet(cells, "Lorem ipsum")
    document.save(tmp_path / "spacing.numbers")
    return tmp_path / "spacing.numbers"


def readCellVariation(path: Path, reference: str) -> ParagraphStyle | None:
    """Return the variation a saved cell sets on its paragraph style."""
    table = pybers.open(path).sheet("Sheet 1").table("T")
    applied = table.cell(reference).paragraphStyle
    return None if applied is None else applied.variation


def testScriptSetsLetterSpacingAndBaselineShift(tmp_path: Path) -> None:
    path = createLoremCells(tmp_path)
    document = pybers.open(path)
    document.cellParagraphStyleUpdate(
        cells, ParagraphStyle(letterSpacing=10, baselineShift=Decimal("-1.5"))
    )
    document.save(path)
    assert readCellVariation(path, "B1") == ParagraphStyle(
        letterSpacing=10, baselineShift=Decimal("-1.5")
    )


def testScriptSetsBaselineShiftOnPartOfACell(tmp_path: Path) -> None:
    path = createLoremCells(tmp_path)
    document = pybers.open(path)
    document.cellCharacterStyleUpdate(
        "Sheet 1::T::A1:slice(6:11)", CharacterStyle(baselineShift=3)
    )
    document.save(path)
    table = pybers.open(path).sheet("Sheet 1").table("T")
    [paragraph] = table.cell("A1").richText.paragraphs  # type: ignore[union-attr]
    shifted = [
        span.characterStyle.variation.baselineShift for span in paragraph.spans
        if span.characterStyle is not None and span.characterStyle.variation is not None
    ]
    assert shifted == [Decimal(3)]


def testLetterSpacingLeavesKerningAsItWas(tmp_path: Path) -> None:
    path = createLoremCells(tmp_path)
    kerned = frozendict({"kerning": "kerning: 0.5"})
    document = pybers.open(path)
    document.cellParagraphStyleUpdate(cells, ParagraphStyle(archiveFields=kerned))
    document.cellParagraphStyleUpdate(cells, ParagraphStyle(letterSpacing=10))
    document.save(path)
    variation = readCellVariation(path, "A1")
    assert variation is not None and variation.archiveFields == kerned


def testNumbersCharacterSpacingStatesNoKerning() -> None:
    assert "kerning" not in readMeasuredStyle("B1").archiveFields


def testCommandSetsLetterSpacingAndBaselineShift(tmp_path: Path) -> None:
    path = createLoremCells(tmp_path)
    result = runCommand(
        "set", path, cells, "--paragraph-style",
        "pybers-base; letter-spacing: 10%; baseline-shift: -1.5pt",
    )
    assert result.exit_code == 0, result.output
    assert readCellVariation(path, "A1") == ParagraphStyle(
        letterSpacing=10, baselineShift=Decimal("-1.5")
    )


def testCommandShowsLetterSpacingAndBaselineShift(tmp_path: Path) -> None:
    path = createLoremCells(tmp_path)
    runCommand("update", path, cells, "--paragraph-style", "letter-spacing: -5%")
    result = runCommand("show", path, "Sheet 1::T::A1")
    assert "letter-spacing: -5%" in result.output


def testCommandRejectsLetterSpacingInPointsWritingNothing(tmp_path: Path) -> None:
    path = createLoremCells(tmp_path)
    before = path.stat().st_mtime_ns
    result = runCommand(
        "update", path, cells, "--paragraph-style", "letter-spacing: 1.2pt"
    )
    assert result.exit_code != 0
    assert "is not a percentage" in result.output
    assert path.stat().st_mtime_ns == before


def testStyleWithBothReadsBackFromItsJsonForm(tmp_path: Path) -> None:
    path = createLoremCells(tmp_path)
    document = pybers.open(path)
    document.cellParagraphStyleUpdate(
        cells, ParagraphStyle(letterSpacing=Decimal("2.5"), baselineShift=3)
    )
    document.save(path)
    cell = pybers.open(path).sheet("Sheet 1").table("T").cell("A1")
    assert pybers.parseJsonForm(pybers.formatJsonForm(cell)) == cell
    assert cell.paragraphStyle == ParagraphStyleApplied(
        "pybers-base", ParagraphStyle(letterSpacing=Decimal("2.5"), baselineShift=3)
    )


def testCommandRemovesLetterSpacing(tmp_path: Path) -> None:
    path = createLoremCells(tmp_path)
    runCommand("update", path, cells, "--paragraph-style", "letter-spacing: 5%")
    result = runCommand(
        "remove", path, cells, "--paragraph-style-property", "letter-spacing"
    )
    assert result.exit_code == 0, result.output
    assert readCellVariation(path, "A1") is None
