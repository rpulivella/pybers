# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The committed font catalog: every font macOS installs, each named once and on scale.

`/release-tag` reads the catalog again on the Mac cutting a release, so it matches the
macOS of the release that ships it rather than of whichever Mac runs the suite.
"""

from pybers._generated.typefaces import fonts
from pybers.typeface.fonts import TypefaceSlant


def testCatalogNamesEachFaceOnce() -> None:
    names = [row[0] for row in fonts]
    assert len(names) == len(set(names))


def testCatalogHoldsNoHiddenFace() -> None:
    assert not [
        row for row in fonts if row[0].startswith(".") or row[1].startswith(".")
    ]


def testCatalogWeightsAndSlantsAreOnTheCssScale() -> None:
    slants = {each.value for each in TypefaceSlant}
    assert all(100 <= row[3] <= 1000 and row[4] in slants for row in fonts)
