# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The few lines each consumer writes to find a font before naming it in a style.

Both read the catalog pybers ships and a brand's own font file, so each runs alike on
any system.
"""

from pathlib import Path

from click.testing import CliRunner
from fontbuilders import buildFont, italicSelection, saveCollection

import pybers
from conftest import findDocumentPath
from pybers.cli._app import app


def saveBrandFont(folder: Path) -> Path:
    """Return a brand's font file, a regular and a semibold italic."""
    return saveCollection([
        buildFont("Brand Sans", "Regular", "BrandSans-Regular"),
        buildFont("Brand Sans", "Semibold Italic", "BrandSans-SemiboldItalic", 600,
                  italicSelection),
    ], folder / "BrandSans.ttc")


def testAScriptAuthorFindsTheFacesAStyleWillName(tmp_path: Path) -> None:
    typefaces = pybers.openTypefaces()
    heading = typefaces.font("Avenir Next", weight=600)
    italics = typefaces.select("AvenirNext[slant=italic][weight>=600]")

    brand = pybers.openTypefaces(saveBrandFont(tmp_path))
    emphasis = brand.font("brand sans", weight=600, slant=pybers.TypefaceSlant.ITALIC)

    assert heading.postScriptName == "AvenirNext-DemiBold"
    assert [each.postScriptName for each in italics] == [
        "AvenirNext-DemiBoldItalic", "AvenirNext-BoldItalic", "AvenirNext-HeavyItalic",
    ]
    assert emphasis.postScriptName == "BrandSans-SemiboldItalic"
    assert brand.font(postScriptName="BrandSans-SemiboldItalic") == emphasis


def testACommandFindsAFaceAndChecksADocumentsFaces(tmp_path: Path) -> None:
    runner = CliRunner()
    brandPath = saveBrandFont(tmp_path)

    shown = runner.invoke(app, ["show", "typefaces", "avenir next::demi bold"]).stdout
    brand = runner.invoke(app, ["show", str(brandPath), "*[slant=italic]"]).stdout
    checked = runner.invoke(
        app, ["check", str(findDocumentPath("52-table-reset-styled"))]
    ).stdout

    assert "Font: AvenirNext-DemiBold" in shown
    assert "Font: BrandSans-SemiboldItalic" in brand
    assert "AvenirNext-Regular: catalog" in checked
