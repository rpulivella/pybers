# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Write 148-trait-fonts-probe, whose styles state a bold or italic their font is not.

Each row holds its own number, so the PDF Numbers exports shows which font it drew for
which style. The fonts are ones the measuring Mac holds, chosen where CoreText, AppKit
and pybers would draw another. Run from the repository root with
`.venv/bin/python3 tests/measurements/148-trait-fonts-probe.py`.
"""

from pathlib import Path

import pybers
from pybers import ParagraphStyle, TypefaceSlant, TypefaceWeight

# Each font by its PostScript name, then whether its style states bold and italic.
cases: tuple[tuple[str, bool, bool], ...] = (
    ("AJensonPro-Capt", True, False),
    ("AJensonPro-Disp", True, False),
    ("AJensonPro-LtSubh", True, True),
    ("MinionPro-Capt", True, False),
    ("MinionPro-Disp", False, True),
    ("WarnockPro-LightDisp", False, True),
    ("BriosoPro-LightPoster", True, False),
    ("MyriadPro-LightCond", True, False),
    ("MyriadPro-Semibold", False, True),
    ("Gotham-Thin", True, False),
    ("Gotham-Thin", False, True),
    ("Gotham-Black", False, True),
    ("Gotham-Book", True, True),
    ("Archer-Book", True, False),
    ("Archer-Light", False, True),
    ("GothamRounded-Book", True, False),
    ("Didot-HTF-L06-Light", True, False),
    ("Whitney-Book", True, False),
    ("Whitney-Black", True, False),
    ("AvenirNext-DemiBold", False, False),
    ("AvenirNext-UltraLight", True, False),
    ("HelveticaNeue-Light", True, False),
    ("HelveticaNeue-CondensedBold", False, False),
    ("FiraSans-Light", True, False),
    ("FiraSans-Heavy", True, True),
    ("AvianoSans", False, True),
    ("MuseoSans-300Italic", True, True),
    ("SkolarSansLatn-Lt", True, False),
)

document = pybers.create("en_US")
table = document.sheet().tableAdd("Traits", len(cases), 2)
for row, (font, isBold, isItalic) in enumerate(cases, start=1):
    table.cell(f"A{row}").value = f"R{row:02} Hamburgefonstiv"
    table.cell(f"B{row}").value = f"{font}, bold {isBold}, italic {isItalic}"
    document.cellParagraphStyleUpdate(f"::Traits::A{row}", ParagraphStyle(
        font=font, fontVariant=[],
        fontWeight=TypefaceWeight.BOLD if isBold else TypefaceWeight.NORMAL,
        fontSlant=TypefaceSlant.ITALIC if isItalic else TypefaceSlant.NORMAL,
    ))
document.save(Path(__file__).with_suffix(".numbers"))
