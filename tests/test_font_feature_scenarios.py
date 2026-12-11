# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The few lines each consumer writes to give a cell's text its font's own features."""

from decimal import Decimal
from pathlib import Path

import pybers
from conftest import findLines, firaSansDirectory, runCommand, runShowCommand

oldstyle = pybers.FontVariantValue.OLDSTYLE_NUMS
smallCaps = pybers.FontVariantValue.SMALL_CAPS
lining = pybers.FontVariantValue.LINING_NUMS
tabular = pybers.FontVariantValue.TABULAR_NUMS


def savePriceDocument(folder: Path) -> Path:
    """Return a created document whose A1 holds a word beside a price."""
    document = pybers.create("en_US")
    document.sheet().tableAdd("Prices", rows=1, cols=1)
    document.cellSet("::Prices::A1", "Lorem ipsum 1234.50")
    path = folder / "prices.numbers"
    document.save(path)
    return path


def listSpanFeatures(path: Path) -> list[tuple[str, object]]:
    """Return each styled span of A1 and the features its own variation states."""
    richText = pybers.open(path).table("Prices").cell("A1").richText
    assert richText is not None
    return [
        (each.text, style.variation.fontVariant)
        for paragraph in richText.paragraphs for each in paragraph.spans
        if (style := each.characterStyle) is not None and style.variation is not None
    ]


def testAScriptAuthorSetsOldstyleNumeralsAndSmallCapsInFiraSans(
    tmp_path: Path,
) -> None:
    path = savePriceDocument(tmp_path)

    document = pybers.open(path)
    fira = pybers.openTypefaces(firaSansDirectory).font("Fira Sans", 350)
    document.cellSet("::Prices::A1", paragraphStyle=pybers.ParagraphStyle(
        font=fira, fontVariant=[oldstyle],
    ))
    document.cellCharacterStyleUpdate(
        '::Prices::A1:text("Lorem")', pybers.CharacterStyle(fontVariant=[smallCaps])
    )
    document.save(path)

    assert listSpanFeatures(path) == [("Lorem", (smallCaps,))]
    cell = pybers.open(path).table("Prices").cell("A1")
    assert pybers.parseJsonForm(pybers.formatJsonForm(cell)) == cell


def testACommandSetsOldstyleNumeralsAndSmallCapsInFiraSans(tmp_path: Path) -> None:
    path = savePriceDocument(tmp_path)

    numerals = runCommand(
        "set", path, "::Prices::A1", "--paragraph-style",
        "font-family: Fira Sans; font-weight: 350; font-variant-numeric: oldstyle-nums",
        "--typefaces", firaSansDirectory,
    )
    capitals = runCommand(
        "set", path, '::Prices::A1:text("Lorem")', "--character-style",
        "font-variant-caps: small-caps",
    )
    shown = runShowCommand(path, "::Prices::A1")

    assert (numerals.exit_code, capitals.exit_code) == (0, 0)
    assert "font-variant: oldstyle-nums" in findLines(shown, "Paragraph style")[1]
    assert "Character style: None; font-variant: small-caps" in findLines(
        shown, "Character style"
    )


def testACommandAskingForAFeatureTheFontLacksChangesNothing(tmp_path: Path) -> None:
    path = savePriceDocument(tmp_path)
    before = path.read_bytes()

    result = runCommand(
        "set", path, "::Prices::A1", "--paragraph-style",
        "font-family: Fira Sans; font-weight: 350; font-variant-alternates: swash",
        "--typefaces", firaSansDirectory,
    )

    assert result.exit_code == 1
    assert "'swash' is not a feature the font FiraSans-Book includes" in result.stderr
    assert path.read_bytes() == before


# A column of amounts in prose's oldstyle proportional numerals, which do not align.
ledgerAmounts: tuple[Decimal, ...] = (
    Decimal("1111.37"), Decimal("80.5"), Decimal("947.2"), Decimal("12"),
)
alignedStyle: str = "pybers-prose; font-variant-numeric: lining-nums tabular-nums"


def saveLedgerDocument(folder: Path) -> Path:
    """Return a created document whose column A holds amounts in `pybers-prose`."""
    document = pybers.create("en_US")
    document.sheet().tableAdd("Ledger", rows=len(ledgerAmounts), cols=1)
    for row, amount in enumerate(ledgerAmounts, start=1):
        document.cellSet(f"::Ledger::A{row}", amount, paragraphStyle="pybers-prose")
    path = folder / "ledger.numbers"
    document.save(path)
    return path


def testAScriptAuthorAlignsAColumnOfNumbersInOneCall(tmp_path: Path) -> None:
    path = saveLedgerDocument(tmp_path)

    document = pybers.open(path)
    document.cellSet(
        f"::Ledger::A1:A{len(ledgerAmounts)}",
        paragraphStyle=pybers.parseParagraphStyleApplied(alignedStyle),
    )
    document.save(path)

    cells = [pybers.open(path).table("Ledger").cell(f"A{row}")
             for row in range(1, len(ledgerAmounts) + 1)]
    assert [cell.value for cell in cells] == list(ledgerAmounts)
    assert [cell.paragraphStyle for cell in cells] == [
        pybers.ParagraphStyleApplied(
            "pybers-prose", pybers.ParagraphStyle(fontVariant=(lining, tabular))
        )
    ] * len(ledgerAmounts)


def testACommandAlignsAColumnOfNumbersInOneCall(tmp_path: Path) -> None:
    path = saveLedgerDocument(tmp_path)

    result = runCommand(
        "set", path, f"::Ledger::A1:A{len(ledgerAmounts)}",
        "--paragraph-style", alignedStyle,
    )
    shown = runShowCommand(path, f"::Ledger::A1:A{len(ledgerAmounts)}")

    assert result.exit_code == 0
    assert findLines(shown, "Paragraph style")[:len(ledgerAmounts)] == [
        "Paragraph style: pybers-prose; font-variant: lining-nums tabular-nums"
    ] * len(ledgerAmounts)
