# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 114-initial-and-lists-probe, which pybers writes and Numbers draws for PYB-120.

Run from the repository root with
`.venv/bin/python3 tests/measurements/114-initial-and-lists-probe.py`.
"""

import sys
from decimal import Decimal
from pathlib import Path

import pybers
from pybers import (
    Color,
    FontVariantAat,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleApplied,
    TextLineHeight,
    TextLineHeightMode,
)

repository = Path(__file__).parents[2]
sys.path[:0] = [str(repository), str(repository / "tests")]
from golden.builders import writeLabel  # noqa: E402

text = "Lorem (ipsum) [dolor] 0123456789 sit-amet, consectetur adipiscing elit sed do"
allCaps = frozendict({"capitalization": "capitalization: kAllCaps"})
caseForms = [FontVariantAat(33, 0), FontVariantAat(33, 2)]
entries = [
    ("Probe, no variation", None),
    # pybers refuses to write these three nones, so the probe states them by field name.
    ("Probe, variation font: initial", ParagraphStyle(
        archiveFields=frozendict({"font_name_null": "font_name_null: true"}))),
    ("Probe, variation text-color: initial", ParagraphStyle(archiveFields=frozendict({
        "font_color_null": "font_color_null: true",
        "tsd_fill_null": "tsd_fill_null: true",
    }))),
    ("Probe, variation line-height: initial", ParagraphStyle(
        archiveParagraphFields=frozendict(
            {"line_spacing_null": "line_spacing_null: true"}))),
    ("Probe, variation font-variant: small-caps",
     ParagraphStyle(fontVariant=[FontVariantValue.SMALL_CAPS])),
    ("Probe, variation All Caps alone", ParagraphStyle(archiveFields=allCaps)),
    ("Probe, variation All Caps with aat(33 0) aat(33 2)",
     ParagraphStyle(archiveFields=allCaps, fontVariant=caseForms)),
    ("Probe, variation font AvenirNext-Regular, All Caps with aat(33 0) aat(33 2)",
     ParagraphStyle(
         font="AvenirNext-Regular", archiveFields=allCaps, fontVariant=caseForms
     )),
]

document = pybers.create("en_US")
document.sheets[0].tableAdd("T", rows=2, cols=len(entries) + 1)
document.paragraphStyleAdd("Probe", ParagraphStyle(
    font="FiraSans-Regular", textColor=Color.parse("#c0392bff"),
    lineHeight=TextLineHeight(TextLineHeightMode.LINES, Decimal(2)),
    fontVariant=[FontVariantValue.OLDSTYLE_NUMS],
), source="pybers-base")
columns = "ABCDEFGHIJ"
for column, (label, variation) in zip(columns, entries, strict=False):
    document.cellSet(f"Sheet 1::T::{column}1", text,
                     paragraphStyle=ParagraphStyleApplied("Probe", variation))
    writeLabel(document, f"Sheet 1::T::{column}2", f"written by pybers as {label}")
writeLabel(document, f"Sheet 1::T::{columns[len(entries)]}2", "empty")
# Row 1 wraps too, so line spacing shows across several lines.
document.cellStyleUpdate(
    f"Sheet 1::T::A1:{columns[len(entries) - 1]}1",
    pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
)
document.save(Path(__file__).parent / "114-initial-and-lists-probe.numbers")
