# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The few lines each consumer writes to style part of a cell's text."""

from pathlib import Path

import pybers
from conftest import findLines, runCommand, runShowCommand

text: str = "Total 😀 due\nby Friday"


def saveLabelDocument(folder: Path) -> Path:
    """Return a created document whose A1 holds a two-paragraph label."""
    document = pybers.create("en_US")
    document.sheet().tableAdd("Invoice", rows=1, cols=1)
    document.cellSet("::Invoice::A1", text)
    path = folder / "invoice.numbers"
    document.save(path)
    return path


def testAScriptAuthorEmphasizesOneWordOfALabel(tmp_path: Path) -> None:
    path = saveLabelDocument(tmp_path)

    document = pybers.open(path)
    document.cellCharacterStyleUpdate(
        '::Invoice::A1:text("due")', pybers.parseCharacterStyle("font-weight: bold")
    )
    document.cellCharacterStyleSet('::Invoice::A1:text("Friday")', "pybers-small-caps")
    document.save(path)

    richText = pybers.open(path).table("Invoice").cell("A1").richText
    assert richText is not None
    assert [
        (each.text, pybers.formatCharacterStyleApplied(style))
        for paragraph in richText.paragraphs for each in paragraph.spans
        if (style := each.characterStyle) is not None
    ] == [
        ("due", "None; font-weight: bold"), ("Friday", "pybers-small-caps"),
    ]


def testACommandEmphasizesOneWordOfALabel(tmp_path: Path) -> None:
    path = saveLabelDocument(tmp_path)

    bolded = runCommand(
        "update", path, '::Invoice::A1:text("due")', "--character-style",
        "font-weight: bold",
    )
    capped = runCommand(
        "set", path, '::Invoice::A1:text("Friday")', "--character-style",
        "pybers-small-caps",
    )
    shown = runShowCommand(path, "::Invoice::A1")

    assert (bolded.exit_code, capped.exit_code) == (0, 0)
    assert findLines(shown, "Character style") == [
        "Character style: none", "Character style: None; font-weight: bold",
        "Character style: none", "Character style: none",
        "Character style: pybers-small-caps",
        "Character style: @character-style::None",
        "Character style: @character-style::pybers-small-caps",
    ]
