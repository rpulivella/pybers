# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 115-ligature-pairs-under-default, pybers' ligature probe for PYB-120.

One table per typeface, each cell holding every test string and stating ligature
pairs by archive field name, since pybers derives Numbers' Ligatures menu from its own
values. A cell leaves the menu at Use Default, inherited from `pybers-base`, unless its
label says Use None. Run from the repository root with
`.venv/bin/python3 tests/measurements/115-ligature-pairs-under-default.py`.
"""

import sys
from decimal import Decimal
from pathlib import Path

import pybers
from pybers import ParagraphStyle

repository = Path(__file__).parents[2]
sys.path[:0] = [str(repository), str(repository / "tests")]
from golden.builders import writeLabel  # noqa: E402

# Fira Sans joins ft and fj as rare, Skolar Sans ct and st, Junicode ch and ck as
# historical, and each joins ffi as common.
text = "loft office fjord fluffy act fast check"
fonts = {
    "Fira": "FiraSans-Regular", "Skolar": "SkolarSansLatn-Rg",
    "Junicode": "JunicodeVF-Regular",
}


def buildPairs(*selectors: int) -> str:
    """Return ligature pairs of type 1 as protobuf text, in the order given."""
    return " ".join(
        f"font_features {{ feature_type: 1 feature_selector: {each} }}"
        for each in selectors
    )


useNone = "ligatures: kRequiredLigatures"
cases = [
    ("Ligatures Use Default, no pairs", frozendict()),
    ("Ligatures Use Default, Typography rare on",
     frozendict({"font_features": buildPairs(4)})),
    ("Ligatures Use Default, Typography common off, rare on",
     frozendict({"font_features": buildPairs(3, 4)})),
    ("Ligatures Use Default, Typography common off",
     frozendict({"font_features": buildPairs(3)})),
    ("Ligatures Use Default, Typography historical on",
     frozendict({"font_features": buildPairs(20)})),
    ("Ligatures Use None, Typography historical on",
     frozendict({"ligatures": useNone, "font_features": buildPairs(20)})),
]
columns = "ABCDEFGHIJ"

document = pybers.create("en_US")
for at, (tableName, font) in enumerate(fonts.items()):
    document.sheets[0].tableAdd(
        tableName, rows=2, cols=len(cases) + 1,
        drawableStyle=pybers.DrawableStyle(left=Decimal(0), top=Decimal(at * 320)),
    )
    for column, (label, archived) in zip(columns, cases, strict=False):
        document.cellSet(
            f"Sheet 1::{tableName}::{column}1", text,
            paragraphStyle=ParagraphStyle(font=font, archiveFields=archived),
        )
        writeLabel(
            document, f"Sheet 1::{tableName}::{column}2",
            f"written by pybers as {font}, {label}",
        )
    writeLabel(document, f"Sheet 1::{tableName}::{columns[len(cases)]}2", "empty")
    document.cellStyleUpdate(
        f"Sheet 1::{tableName}::A1:{columns[len(cases) - 1]}1",
        pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
    )
document.save(Path(__file__).parent / "115-ligature-pairs-under-default.numbers")
