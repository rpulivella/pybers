# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 116-seravek-probe, the probe PYB-332 AC 12 runs before any style sets Seravek.

It holds the five styles PYB-332 introduces, each in Seravek, and one case per feature
they state, so Numbers shows whether Seravek draws with no missing-font banner and each
feature as stated. Run from the repository root with
`.venv/bin/python3 tests/measurements/116-seravek-probe.py`.
"""

import sys
from pathlib import Path

import pybers
from pybers import (
    CharacterStyle,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleApplied,
    TextTransform,
)

repository = Path(__file__).parents[2]
sys.path[:0] = [str(repository), str(repository / "tests")]
from golden.builders import GoldenCase, buildCaseTable  # noqa: E402

# Ones and eights differ most between proportional and tabular widths.
numerals = "0123456789\n1111.11\n8888.88\n(1,234.50) [42]"
# Every mark the survey tested for a case form, beside ligature pairs and capitals.
prose = (
    "Office fjord affluent flight (Lorem) [ipsum] {dolor} «sit» ‹amet› "
    "a-b a–b a—b ¡Sí! ¿Qué? @home · 2026"
)
capitals = prose.upper()
seravek = "Seravek"
lining, oldstyle = FontVariantValue.LINING_NUMS, FontVariantValue.OLDSTYLE_NUMS
proportional, tabular = (
    FontVariantValue.PROPORTIONAL_NUMS, FontVariantValue.TABULAR_NUMS
)


def buildCase(
    label: str, text: str, style: str, variation: ParagraphStyle | None = None
) -> GoldenCase:
    """Return a case writing `text` in the named style, under a variation if given."""
    def applyParagraphStyle(document: pybers.Document, reference: str) -> None:
        document.cellSet(
            reference, text, paragraphStyle=ParagraphStyleApplied(style, variation)
        )
    return GoldenCase(f"written by pybers as {label}", applyParagraphStyle)


cases = (
    buildCase("pybers-base, Seravek lining-nums tabular-nums", numerals,
                "pybers-base"),
    buildCase("Seravek, no font-variant, its default figures", numerals,
                "pybers-base", ParagraphStyle(fontVariant=pybers.INITIAL)),
    buildCase("pybers-heading, Seravek lining-nums proportional-nums", numerals,
                "pybers-heading"),
    buildCase("pybers-prose, Seravek oldstyle-nums proportional-nums", numerals,
                "pybers-prose"),
    buildCase("Seravek oldstyle-nums tabular-nums", numerals, "pybers-prose",
                ParagraphStyle(fontVariant=[oldstyle, tabular])),
    buildCase("pybers-prose, common-ligatures", prose, "pybers-prose"),
    buildCase("pybers-prose, variation no-common-ligatures", prose,
                "pybers-prose", ParagraphStyle(fontVariant=[
                    oldstyle, proportional,
                    FontVariantValue.NO_COMMON_LIGATURES,
                ])),
    buildCase("pybers-prose, variation text-transform: uppercase, as "
                "pybers-all-caps states", prose, "pybers-prose",
                ParagraphStyle(textTransform=TextTransform.UPPERCASE)),
    buildCase("pybers-prose, text typed in capitals, no text-transform",
                capitals, "pybers-prose"),
    buildCase("pybers-prose, variation all-small-caps, as pybers-small-caps "
                "states", prose, "pybers-prose",
                ParagraphStyle(fontVariant=[FontVariantValue.ALL_SMALL_CAPS])),
    buildCase("pybers-prose, variation small-caps", prose, "pybers-prose",
                ParagraphStyle(fontVariant=[FontVariantValue.SMALL_CAPS])),
    buildCase("pybers-heading, prose text", prose, "pybers-heading"),
)

document = pybers.create("en_US")
document.paragraphStyleUpdate("pybers-base", ParagraphStyle(
    font=seravek, fontVariant=[lining, tabular],
))
document.paragraphStyleAdd("pybers-prose", ParagraphStyle(fontVariant=[
    oldstyle, proportional, FontVariantValue.COMMON_LIGATURES,
]), source="pybers-base")
document.paragraphStyleAdd("pybers-heading", ParagraphStyle(
    fontVariant=[lining, proportional],
), source="pybers-base")
document.characterStyleAdd(
    "pybers-all-caps", CharacterStyle(textTransform=TextTransform.UPPERCASE)
)
document.characterStyleAdd("pybers-small-caps", CharacterStyle(
    fontVariant=[FontVariantValue.ALL_SMALL_CAPS],
))
buildCaseTable(document, "Seravek", cases)
document.cellStyleUpdate(
    f"::Seravek::A1:{pybers.CellAddress(1, len(cases))}",
    pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP),
)
document.save(Path(__file__).parent / "116-seravek-probe.numbers")
