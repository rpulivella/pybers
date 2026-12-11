# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 119-feature-font-lacks-probe, the probe PYB-129 runs before it checks a feature.

Each case states one feature on a font that lacks it, beside a font that carries it, so
Numbers shows whether it ignores, fakes or rejects a feature its font cannot draw.
Georgia and Arial carry OpenType tables and Helvetica Neue only AAT ones, read with
fontTools on 10 December 2026. Run from the repository root with
`.venv/bin/python3 tests/measurements/119-feature-font-lacks-probe.py`.
"""

import sys
from pathlib import Path

import pybers
from pybers import FontVariantValue, ParagraphStyle, ParagraphStyleApplied

repository = Path(__file__).parents[2]
sys.path[:0] = [str(repository), str(repository / "tests")]
from golden.builders import GoldenCase, buildCaseTable  # noqa: E402

# Lowercase for small capitals, digits for numerals, and a fraction and an ordinal.
sample = "Lorem ipsum Office fjord\n0123456789 1/2 1st 2nd"


def buildCase(label: str, font: str, value: FontVariantValue) -> GoldenCase:
    """Return a case writing the sample in `font` with one feature stated."""
    def applyFeature(document: pybers.Document, reference: str) -> None:
        document.cellSet(reference, sample, paragraphStyle=ParagraphStyleApplied(
            "Default", ParagraphStyle(font=font, fontVariant=[value]),
        ))
    return GoldenCase(f"written by pybers as {label}, {value}", applyFeature)


cases = (
    buildCase("Avenir Next, carries smcp", "AvenirNext-Regular",
              FontVariantValue.SMALL_CAPS),
    buildCase("Georgia, lacks smcp", "Georgia", FontVariantValue.SMALL_CAPS),
    buildCase("Baskerville, carries AAT type 37", "Baskerville",
              FontVariantValue.SMALL_CAPS),
    buildCase("Helvetica Neue, lacks AAT type 37", "HelveticaNeue",
              FontVariantValue.SMALL_CAPS),
    buildCase("Georgia, oldstyle by default, lacks lnum", "Georgia",
              FontVariantValue.LINING_NUMS),
    buildCase("Helvetica Neue, lacks AAT type 21", "HelveticaNeue",
              FontVariantValue.OLDSTYLE_NUMS),
    buildCase("Avenir Next, carries sups", "AvenirNext-Regular",
              FontVariantValue.SUPER),
    buildCase("Arial, lacks sups", "ArialMT", FontVariantValue.SUPER),
    buildCase("Avenir Next, carries frac", "AvenirNext-Regular",
              FontVariantValue.DIAGONAL_FRACTIONS),
    buildCase("Arial, lacks frac", "ArialMT", FontVariantValue.DIAGONAL_FRACTIONS),
    buildCase("Arial, lacks ss03", "ArialMT", FontVariantValue.STYLESET_3),
)

document = pybers.create("en_US")
buildCaseTable(document, "Features", cases)
document.cellStyleUpdate(
    f"::Features::A1:{pybers.CellAddress(1, len(cases))}",
    pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
)
document.save(Path(__file__).parent / "119-feature-font-lacks-probe.numbers")
