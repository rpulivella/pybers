#!/usr/bin/env python3
"""\
Creating named paragraph and character styles, and reading their text form back.

UPDATES
2026-11-30  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/30"

from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import copyDocument, firaSansDirectory
from pybers import (
    CharacterStyle,
    ParagraphStyle,
    TextAlign,
    TypefaceSlant,
    TypefaceWeight,
)
from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSSArchives_pb2 as tss
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.style.typography import updateTextStyle

fira = pybers.openTypefaces(firaSansDirectory)
heading = ParagraphStyle(
    font=fira.font("Fira Sans", weight=600), fontSize=18, textAlign=TextAlign.CENTER
)
bookTitle = CharacterStyle(fontSlant=TypefaceSlant.ITALIC)


def readStylesheetKeys(path: Path) -> dict[str, str]:
    """Return the name of each keyed style, by its stylesheet key."""
    index = ArchiveIndex(readPackage(path))
    stylesheet = index.resolve(findRoot(index).stylesheet, tss.StylesheetArchive)
    textStyles: dict[
        int, type[tswp.ParagraphStyleArchive] | type[tswp.CharacterStyleArchive]
    ] = {
        findArchiveTypeId(each): each
        for each in (tswp.ParagraphStyleArchive, tswp.CharacterStyleArchive)
    }
    keys: dict[str, str] = {}
    for entry in stylesheet.identifier_to_style_map:
        stored = index.byIdentifier.get(entry.style.identifier)
        typeId = None if stored is None else readArchiveTypeId(stored)
        styleClass = None if typeId is None else textStyles.get(typeId)
        if styleClass is not None:
            keys[entry.identifier] = index.resolve(entry.style, styleClass).super.name
    return keys


def readPresetNames(path: Path) -> tuple[list[str], list[str]]:
    """Return the names the theme's paragraph and character menus list, in order."""
    index = ArchiveIndex(readPackage(path))
    theme = index.resolve(findRoot(index).theme, tn.ThemeArchive)
    presets = theme.super.Extensions[tswp.ThemePresetsArchive.extension]
    return (
        [index.resolve(each, tswp.ParagraphStyleArchive).super.name
         for each in presets.paragraph_style_presets],
        [index.resolve(each, tswp.CharacterStyleArchive).super.name
         for each in presets.character_style_presets],
    )


def createSaved(tmp_path: Path) -> Path:
    """Return a saved created document holding one new style of each kind."""
    document = pybers.create("en_US")
    document.paragraphStyleAdd("Heading Fira", heading, source="pybers-base")
    document.characterStyleAdd("Book Title", bookTitle)
    path = tmp_path / "styles.numbers"
    document.save(path)
    return path


def testCreatedParagraphStyleReadsBackWithWhatItStatesAndWhatItCopied(
    tmp_path: Path,
) -> None:
    styles = pybers.open(createSaved(tmp_path)).styles.paragraphStyles
    base, created = styles[1].properties, styles[2].properties
    assert (styles[2].name, styles[2].listed) == ("Heading Fira", True)
    assert (created.font, created.fontSize, created.textAlign) == (
        "FiraSans-SemiBold", Decimal(18), TextAlign.CENTER,
    )
    assert created.archiveParagraphFields == base.archiveParagraphFields


def testCreatedParagraphStyleIsKeyedAndListedAsNumbersListsOne(tmp_path: Path) -> None:
    path = createSaved(tmp_path)
    assert readStylesheetKeys(path)["text-1-paragraphstyle"] == "Heading Fira"
    assert readPresetNames(path)[0] == ["pybers-base", "Heading Fira"]


def testCreatedParagraphStyleKeepsTheCountItCopied(tmp_path: Path) -> None:
    styles = pybers.open(createSaved(tmp_path)).styles.paragraphStyles
    assert styles[2]._overrideCount == styles[1]._overrideCount == 57


def testCreatedThemeListsNoneFirstAndKeysLink(tmp_path: Path) -> None:
    path = createSaved(tmp_path)
    keys = readStylesheetKeys(path)
    assert (keys["character-style-null"], keys["character-style-hyperlink"]) == (
        "None", "Link",
    )
    assert readPresetNames(path)[1] == ["None", "Book Title"]


def testFirstCharacterStyleBringsNoneAndLinkWhereTheDocumentLacksThem(
    tmp_path: Path,
) -> None:
    working = copyDocument("99-cell-fill-in-a-created-table", tmp_path)
    document = pybers.open(working)
    assert document.styles.characterStyles == ()
    document.characterStyleAdd("Book Title", bookTitle)
    document.save()
    characters = pybers.open(working).styles.characterStyles
    assert [(each.name, each.listed) for each in characters] == [
        ("None", False), ("Link", False), ("Book Title", True),
    ]


def testCreatedCharacterStyleStatesOnlyWhatItWasGiven(tmp_path: Path) -> None:
    characters = pybers.open(createSaved(tmp_path)).styles.characterStyles
    assert (characters[2].properties, characters[2]._overrideCount) == (bookTitle, 1)


def testCharacterStyleIsListedAfterTheFirstAsNumbersPlacesIt(tmp_path: Path) -> None:
    working = copyDocument("105-named-styles-base", tmp_path)
    document = pybers.open(working)
    document.characterStyleAdd("Book Title", bookTitle)
    document.save()
    characters = readPresetNames(working)[1]
    assert characters[:2] == ["None", "Book Title"]
    assert characters.count("None") == 1


def testSavedModelEqualsWhatReopeningReads(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.characterStyleAdd("Book Title", bookTitle)
    document.save(tmp_path / "styles.numbers")
    assert document.styles == pybers.open(tmp_path / "styles.numbers").styles


def testSavingAgainCreatesNothingTwice(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.characterStyleAdd("Book Title", bookTitle)
    document.save(tmp_path / "styles.numbers")
    document.save(tmp_path / "styles.numbers")
    names = [each.name for each in pybers.open(tmp_path / "styles.numbers")
             .styles.characterStyles]
    assert names == ["None", "Link", "Book Title"]


def testNameTheKindHoldsIsRefusedAndNothingChanges() -> None:
    document = pybers.create("en_US")
    before = document.styles
    with pytest.raises(pybers.WriteError, match="'pybers-base' is taken by another"):
        document.paragraphStyleAdd("pybers-base", heading, source="Default")
    assert document.styles == before


def testNameOfTheOtherKindIsFree() -> None:
    document = pybers.create("en_US")
    document.characterStyleAdd("pybers-base", bookTitle)
    assert document.styles.characterStyles[-1].name == "pybers-base"


def testCopyingFromAStyleTheDocumentLacksIsRefusedListingThem() -> None:
    with pytest.raises(pybers.WriteError, match="choices are Default and pybers-base"):
        pybers.create("en_US").paragraphStyleAdd("H", heading, source="Body")


def testBlankNameIsRefused() -> None:
    with pytest.raises(pybers.WriteError, match="is blank"):
        pybers.create("en_US").characterStyleAdd(" ", bookTitle)


def testCharacterStyleGivenToAParagraphStyleIsRefused() -> None:
    with pytest.raises(pybers.WriteError, match="is not a paragraph style"):
        pybers.create("en_US").paragraphStyleAdd(
            "H", bookTitle, source="pybers-base"  # type: ignore[arg-type]
        )


def testFailedSaveLeavesTheModelAsItWas(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.characterStyleAdd("Book Title", bookTitle)
    before = document.styles
    with pytest.raises(pybers.WriteError):
        document.save(tmp_path / "absent" / "styles.numbers")
    assert document.styles == before
    assert document.styles.characterStyles[0]._identifier is None


def testFontChosenByTypefaceWeightAndSlantReadsAsThatFont() -> None:
    style = pybers.parseParagraphStyle(
        "font-family: Fira Sans; font-weight: 600; text-align: center", fira
    )
    assert (style.font, style.fontWeight, style.textAlign) == (
        "FiraSans-SemiBold", TypefaceWeight.BOLD, TextAlign.CENTER,
    )


def testFontWeightAndSlantCannotChooseIsRefusedNamingEach() -> None:
    with pytest.raises(pybers.TypefaceError, match="FiraSans-Hair.*FiraSans-Thin"):
        pybers.parseCharacterStyle("font-family: Fira Sans; font-weight: 100", fira)


def testFontByPostScriptNameChoosesWhatWeightCannot() -> None:
    style = pybers.parseCharacterStyle("font: FiraSans-Hair", fira)
    assert style.font == "FiraSans-Hair"


def testFontNoTypefaceHereHasIsRefused() -> None:
    with pytest.raises(pybers.TextStyleError, match="among the typefaces given"):
        pybers.parseCharacterStyle("font: BrandSans-Bold", fira)


def testTypefaceNoTypefacesWereGivenForIsRefused() -> None:
    with pytest.raises(pybers.TextStyleError, match="none were given"):
        pybers.parseCharacterStyle("font-family: Fira Sans")


def testWeightWithNoTypefaceIsRefused() -> None:
    with pytest.raises(pybers.TextStyleError, match="needs a font-family"):
        pybers.parseCharacterStyle("font-weight: 600")


def testBoldWithNoTypefaceIsTheFlag() -> None:
    assert pybers.parseCharacterStyle("font-weight: bold") == CharacterStyle(
        fontWeight=TypefaceWeight.BOLD
    )


def testParagraphPropertyGivenToACharacterStyleIsRefusedNamingIt() -> None:
    with pytest.raises(pybers.TextStyleError, match="text-align is a paragraph prop"):
        pybers.parseCharacterStyle("text-align: center")


def testTextFormReadsBackAsTheStyleItPrints() -> None:
    style = pybers.ParagraphStyle(
        font=fira.font("Fira Sans", weight=350), fontSize=Decimal("10.5"),
        textColor=pybers.Color.parse("#c0392bff"), textAlign=TextAlign.JUSTIFY,
        indentFirstLine=Decimal(12),
    )
    text = "; ".join(pybers.formatTextStyle(style, fira))
    assert pybers.parseParagraphStyle(text, fira) == style


def testAScriptCreatesAParagraphAndACharacterStyle(tmp_path: Path) -> None:
    fonts = pybers.openTypefaces(firaSansDirectory)
    document = pybers.create("en_US")
    document.paragraphStyleAdd(
        "Heading", pybers.parseParagraphStyle(
            "font-family: Fira Sans; font-weight: 600; font-size: 18pt", fonts
        ), source="pybers-base",
    )
    document.characterStyleAdd(
        "Book Title", pybers.parseCharacterStyle("font-slant: italic")
    )
    document.save(tmp_path / "styled.numbers")
    reopened = pybers.open(tmp_path / "styled.numbers").styles
    assert [each.name for each in reopened.paragraphStyles][-1] == "Heading"
    assert [each.name for each in reopened.characterStyles][-1] == "Book Title"


@pytest.mark.parametrize(("text", "lineHeight"), [
    ("1.2", pybers.TextLineHeight(pybers.TextLineHeightMode.LINES, Decimal("1.2"))),
    ("15.5pt",
     pybers.TextLineHeight(pybers.TextLineHeightMode.EXACTLY, Decimal("15.5"))),
    ("at-least 15.5pt",
     pybers.TextLineHeight(pybers.TextLineHeightMode.AT_LEAST, Decimal("15.5"))),
    ("between 4pt",
     pybers.TextLineHeight(pybers.TextLineHeightMode.BETWEEN, Decimal(4))),
])
def testLineHeightReadsEachWayNumbersSpacesLines(
    text: str, lineHeight: pybers.TextLineHeight
) -> None:
    style = pybers.parseParagraphStyle(f"line-height: {text}")
    assert style.lineHeight == lineHeight
    assert pybers.formatTextStyle(style) == [f"line-height: {text}"]


@pytest.mark.parametrize("text", ["0", "fast", "exactly 3pt", "-1.2"])
def testLineHeightThatIsNoneOfThemIsRefused(text: str) -> None:
    with pytest.raises(pybers.TextStyleError, match="is neither a multiple of lines"):
        pybers.parseParagraphStyle(f"line-height: {text}")


def testPybersBaseSpacesItsLinesExactly() -> None:
    base = pybers.create("en_US").styles.paragraphStyles[1].properties
    assert base.lineHeight == pybers.TextLineHeight(
        pybers.TextLineHeightMode.EXACTLY, Decimal("15.5")
    )


def testCreatedStyleWritesTheLineHeightItStates(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.paragraphStyleAdd(
        "Airy", pybers.parseParagraphStyle("line-height: at-least 24pt"),
        source="pybers-base",
    )
    document.save(tmp_path / "airy.numbers")
    airy = pybers.open(tmp_path / "airy.numbers").styles.paragraphStyles[-1]
    assert airy.properties.lineHeight == pybers.TextLineHeight(
        pybers.TextLineHeightMode.AT_LEAST, Decimal(24)
    )


def testExplicitNoneSurvivesASaveByArchiveName(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.characterStyleAdd("No Shadow", CharacterStyle(
        archiveFields=frozendict({"shadow_null": "shadow_null: true"})
    ))
    document.save(tmp_path / "created.numbers")
    reopened = pybers.open(tmp_path / "created.numbers")
    saved = next(
        each for each in reopened.styles.characterStyles if each.name == "No Shadow"
    )
    assert saved.properties.archiveFields == {"shadow_null": "shadow_null: true"}
    assert saved._overrideCount == 1


def testStatedColorDropsTheExplicitNoneItReplaces() -> None:
    cleared = CharacterStyle(archiveFields=frozendict({
        "font_color_null": "font_color_null: true", "shadow_null": "shadow_null: true",
    }))
    colored = updateTextStyle(cleared, CharacterStyle(textColor=pybers.Color.black))
    assert colored.archiveFields == {"shadow_null": "shadow_null: true"}


def testStatedLineHeightDropsItsExplicitNone() -> None:
    style = ParagraphStyle(
        lineHeight=pybers.TextLineHeight(pybers.TextLineHeightMode.LINES, Decimal(1)),
        archiveParagraphFields=frozendict(
            {"line_spacing_null": "line_spacing_null: true"}
        ),
    )
    assert style.archiveParagraphFields == {}


@pytest.mark.parametrize(("font", "flags"), [
    ("AvenirNext-DemiBold", (TypefaceWeight.BOLD, TypefaceSlant.NORMAL)),
    ("AvenirNext-Regular", (TypefaceWeight.NORMAL, TypefaceSlant.NORMAL)),
    ("PybersMissing-Regular", (None, None)),
])
def testBarePostScriptNameIsSavedWithItsFontsOwnFlags(
    tmp_path: Path, font: str, flags: tuple[object, object]
) -> None:
    document = pybers.create("en_US")
    document.characterStyleAdd("Named", CharacterStyle(font=font))
    document.save(tmp_path / "created.numbers")
    named = next(
        each for each in pybers.open(tmp_path / "created.numbers").styles
        .characterStyles if each.name == "Named"
    )
    saved = named.properties
    assert (saved.font, saved.fontWeight, saved.fontSlant) == (font, *flags)
    assert named._overrideCount == 1 + sum(each is not None for each in flags)
