# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The few lines each consumer writes to give a cell's text its font's own features."""

from pathlib import Path

import pybers
from conftest import findLines, firaSansDirectory, runCommand, runShowCommand

oldstyle = pybers.FontVariantValue.OLDSTYLE_NUMS
smallCaps = pybers.FontVariantValue.SMALL_CAPS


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
