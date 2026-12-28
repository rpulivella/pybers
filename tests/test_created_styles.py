# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The text styles a created document offers beside `pybers-base`, each in Seravek.
"""

from pathlib import Path

import pytest
from test_named_styles_add import readPresetNames

import pybers
from conftest import runCommand
from pybers import FontVariantValue, ParagraphStyle, TextTransform
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId

lining, oldstyle = FontVariantValue.LINING_NUMS, FontVariantValue.OLDSTYLE_NUMS
proportional, tabular = (
    FontVariantValue.PROPORTIONAL_NUMS, FontVariantValue.TABULAR_NUMS
)
paragraphNames: tuple[str, ...] = ("pybers-prose", "pybers-heading", "pybers-label")
# What a theme preset gives its text, which Numbers replaces rather than only removes.
presetNames: frozenset[str] = frozenset({"pybers-prose", "pybers-label"})
characterNames: tuple[str, ...] = ("pybers-all-caps", "pybers-small-caps")
prose: str = "Lorem (ipsum) [dolor] 0123456789 office"


def createSaved(tmp_path: Path) -> Path:
    """Return a created document saved with a table `T` and nothing else."""
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=2, cols=2)
    document.save(tmp_path / "created.numbers")
    return tmp_path / "created.numbers"


def findStyle(
    document: pybers.Document, name: str
) -> pybers.ParagraphStyleNamed | pybers.CharacterStyleNamed:
    """Return a document's named style of either kind by its name."""
    held: list[pybers.ParagraphStyleNamed | pybers.CharacterStyleNamed] = [
        *document.styles.paragraphStyles, *document.styles.characterStyles
    ]
    return next(each for each in held if each.name == name)


def readCharacterArchive(path: Path, name: str) -> tswp.CharacterStyleArchive:
    """Return a saved named character style's archive, for what no call shows."""
    index = ArchiveIndex(readPackage(path))
    styleType = findArchiveTypeId(tswp.CharacterStyleArchive)
    held = [
        index.identifierResolve(each.identifier, tswp.CharacterStyleArchive)
        for each in index.byIdentifier.values()
        if readArchiveTypeId(each) == styleType
    ]
    return next(each for each in held if each.super.name == name)


def testACreatedDocumentListsItsOwnStylesInNumbersMenus(tmp_path: Path) -> None:
    assert readPresetNames(createSaved(tmp_path)) == (
        ["pybers-base", "pybers-prose", "pybers-heading", "pybers-label"],
        ["None", "pybers-all-caps", "pybers-small-caps"],
    )


def testProseStatesOldstyleProportionalNumeralsAndLigaturesInSeravek() -> None:
    style = findStyle(pybers.create("en_US"), "pybers-prose").properties
    assert (style.font, style.fontVariant) == ("Seravek", (
        oldstyle, proportional, FontVariantValue.COMMON_LIGATURES,
    ))


def testHeadingStatesLiningProportionalNumeralsInSeravek() -> None:
    style = findStyle(pybers.create("en_US"), "pybers-heading").properties
    assert (style.font, style.fontVariant) == ("Seravek", (lining, proportional))


def testLabelStatesWhiteCenteredMediumSeravekForAShapesText() -> None:
    style = findStyle(pybers.create("en_US"), "pybers-label").properties
    assert isinstance(style, ParagraphStyle)
    assert (style.font, style.textColor, style.textAlign, style.fontVariant) == (
        "Seravek-Medium", pybers.Color.white, pybers.TextAlign.CENTER,
        (lining, proportional),
    )


@pytest.mark.parametrize(("name", "presets"), [
    ("pybers-prose", {"text-box-preset", "line-preset"}),
    ("pybers-label", {"shape-preset"}),
    ("pybers-heading", set()),
])
def testEachPresetTakesItsTextStyle(
    tmp_path: Path, name: str, presets: set[str]
) -> None:
    document = pybers.open(createSaved(tmp_path))
    assert {each.kind.value for each in document.dependentsFind(
        pybers.NamedStyleReference(pybers.NamedStyleKind.PARAGRAPH, name)
    )} == presets


def testAllCapsWritesCapitalFormsBesideUppercase(tmp_path: Path) -> None:
    path = createSaved(tmp_path)
    style = findStyle(pybers.open(path), "pybers-all-caps").properties
    archive = readCharacterArchive(path, "pybers-all-caps").char_properties
    assert style.textTransform is TextTransform.UPPERCASE
    assert [
        (each.feature_type, each.feature_selector) for each in archive.font_features
    ] == [(33, 0), (33, 2)]


def testSmallCapsStatesRealSmallCapitalsAndNeverNumbersSmallCaps(
    tmp_path: Path,
) -> None:
    path = createSaved(tmp_path)
    style = findStyle(pybers.open(path), "pybers-small-caps").properties
    archive = readCharacterArchive(path, "pybers-small-caps").char_properties
    assert style.fontVariant == (FontVariantValue.ALL_SMALL_CAPS,)
    assert not archive.HasField("capitalization")


@pytest.mark.parametrize("name", paragraphNames)
def testEachParagraphStyleUpdatesRenamesAndRemoves(tmp_path: Path, name: str) -> None:
    path = createSaved(tmp_path)
    document = pybers.open(path)
    document.paragraphStyleUpdate(name, ParagraphStyle(fontSize=14))
    document.paragraphStyleRename(name, "Lorem")
    document.save()
    assert findStyle(pybers.open(path), "Lorem").properties.fontSize == 14
    document = pybers.open(path)
    if name in presetNames:
        with pytest.raises(pybers.WriteError, match="preset"):
            document.paragraphStyleRemove("Lorem")
    document.paragraphStyleRemove(
        "Lorem", replacement="pybers-base" if name in presetNames else None
    )
    document.save()
    assert "Lorem" not in [
        each.name for each in pybers.open(path).styles.paragraphStyles
    ]


@pytest.mark.parametrize("name", characterNames)
def testEachCharacterStyleUpdatesRenamesAndRemoves(tmp_path: Path, name: str) -> None:
    path = createSaved(tmp_path)
    document = pybers.open(path)
    document.characterStyleUpdate(name, pybers.CharacterStyle(fontSize=14))
    document.characterStyleRename(name, "Lorem")
    document.save()
    assert findStyle(pybers.open(path), "Lorem").properties.fontSize == 14
    document = pybers.open(path)
    document.characterStyleRemove("Lorem")
    document.save()
    assert "Lorem" not in [
        each.name for each in pybers.open(path).styles.characterStyles
    ]


@pytest.mark.parametrize("selector", [
    *(f"@paragraph-style::{each}" for each in paragraphNames),
    *(f"@character-style::{each}" for each in characterNames),
])
def testEachStyleUpdatesRenamesAndRemovesByCommand(
    tmp_path: Path, selector: str
) -> None:
    path = createSaved(tmp_path)
    option = "--paragraph-style" if "paragraph" in selector else "--character-style"
    kind = selector.split("::")[0]
    steps: list[tuple[str | Path, ...]] = [
        ("update", path, selector, option, "font-size: 14pt"),
        ("rename", path, selector, "Lorem"),
        ("show", path, f"{kind}::Lorem"),
        ("remove", path, f"{kind}::Lorem", *(
            ("--replacement", "pybers-base")
            if selector.split("::")[1] in presetNames else ()
        )),
    ]
    results = [runCommand(*step) for step in steps]
    assert [each.exit_code for each in results] == [0, 0, 0, 0], results[-1].output
    assert "font-size: 14pt" in results[2].stdout
    assert runCommand("show", path, f"{kind}::Lorem").exit_code != 0


def testScriptGivesACellProseAndItsTextShowsIt(tmp_path: Path) -> None:
    path = createSaved(tmp_path)
    document = pybers.open(path)
    document.cellSet("Sheet 1::T::A1", prose, paragraphStyle="pybers-prose")
    document.save()
    table = pybers.open(path).sheet("Sheet 1").table("T")
    assert table.cell("A1").paragraphStyle == pybers.ParagraphStyleApplied(
        "pybers-prose"
    )
    assert table.cellParagraphStyleComputed("A1").fontVariant == (
        oldstyle, proportional, FontVariantValue.COMMON_LIGATURES,
    )


def testCommandGivesACellProseAndShowPrintsIt(tmp_path: Path) -> None:
    path = createSaved(tmp_path)
    written = runCommand(
        "set", path, "Sheet 1::T::A1", prose, "--paragraph-style", "pybers-prose"
    )
    assert written.exit_code == 0, written.output
    shown = runCommand("show", path, "Sheet 1::T::A1").stdout
    assert "pybers-prose" in shown
