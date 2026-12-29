# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The typefaces pybers knows, and selecting their fonts with a document's selector.

`openTypefaces()` holds the catalog pybers ships and the fonts the machine offers, and
`openTypefaces(path)` one font file's fonts. A font both know reports the catalog, so
`[source=catalog]` selects every font a Mac on the catalog's macOS carries. A
typefaces selector has two positions, typeface and font, read by the one parser and
resolver a document's selector is, every name compared loosely, so `AvenirNext`
selects Avenir Next.
"""

import difflib
import functools
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import overload

from pybers.addressing.text import formatQuotedReferenceText
from pybers.errors import (
    Message,
    composeRejection,
    formatChoiceList,
    nothingRead,
)
from pybers.selection.resolver import (
    listPresent,
    matchConditions,
    matchName,
    matchNoPseudoClass,
    normalizeName,
    setComponents,
    validateExactMatch,
)
from pybers.selection.scheme import (
    SelectorAttributeField,
    SelectorNameMatch,
    SelectorScheme,
)
from pybers.selection.selector import SelectorLike, toSelector
from pybers.status import (
    PartSkip,
    ProgressListener,
    composeProgressCount,
    composeProgressStep,
    removeProgress,
)
from pybers.typeface._files import TypefaceError, readFileFonts, unreadableCause
from pybers.typeface._machine import findMachineFontFiles
from pybers.typeface.fonts import (
    TypefaceFont,
    TypefaceSlant,
    TypefaceSource,
    fontSuffixes,
)

# A font's weight when none is given, and the range CSS `font-weight` takes.
regularWeight: int = 400
weightRange: tuple[int, int] = (1, 1000)
# Where the catalog's files sit on every Mac.
systemFonts: PurePosixPath = PurePosixPath("/System/Library/Fonts")
slantOrder: tuple[TypefaceSlant, ...] = tuple(TypefaceSlant)

typefaceScheme: SelectorScheme[TypefaceFont] = SelectorScheme(
    positions=("typeface", "font"),
    attributes=frozendict(
        weight=SelectorAttributeField(
            lambda font: font.weight, parse=int, ordered=True,
            takes="a whole number from 1 to 1000",
        ),
        slant=SelectorAttributeField(
            lambda font: font.slant.value, tuple(each.value for each in TypefaceSlant)
        ),
        source=SelectorAttributeField(
            lambda font: font.source.value, tuple(each.value for each in TypefaceSource)
        ),
        postscript=SelectorAttributeField(
            lambda font: font.postScriptName, parse=str, text=True
        ),
    ),
    pseudoClasses=frozendict(),
    nameMatch=SelectorNameMatch.LOOSE,
    groupExample="Avenir Next::Demi Bold",
    conditionExamples=("[weight>=600]",),
    exclusionExample="Avenir*:not(Avenir Next Condensed)",
)


# The words of a font's name that state only its weight or its slant, Fira's `Two` to
# `Eight` and Fieldwork's `Hair` among them.
traitWords: frozenset[str] = frozenset({
    "regular", "roman", "book", "normal", "italic", "oblique", "bold", "semibold",
    "demibold", "extrabold", "ultrabold", "light", "ultralight", "extralight",
    "medium", "heavy", "black", "thin", "hairline", "demi", "semi", "extra", "ultra",
    "plain", "semilight", "hair", "two", "four", "eight",
})


@functools.cache
def readCatalogFonts() -> tuple[TypefaceFont, ...]:
    """Return every font macOS installs, from the catalog pybers ships, read once."""
    from pybers._generated.typefaces import fonts

    return tuple(
        TypefaceFont(
            typeface=typeface, name=name, postScriptName=postScriptName,
            weight=weight, slant=TypefaceSlant(slant), source=TypefaceSource.CATALOG,
            file=systemFonts / file, bold=bold,
        )
        for postScriptName, typeface, name, weight, slant, file, bold in fonts
    )


def sortFonts(fonts: Iterable[TypefaceFont]) -> tuple[TypefaceFont, ...]:
    """Return fonts by typeface, then weight, slant and PostScript name."""
    return tuple(sorted(fonts, key=lambda font: (
        font.typeface.casefold(), font.weight, slantOrder.index(font.slant),
        font.postScriptName,
    )))


def findWeightRejection(weight: object) -> Message | None:
    """Return why a weight is not one CSS takes, or None when it is."""
    if isinstance(weight, bool) or not isinstance(weight, int) or not (
        weightRange[0] <= weight <= weightRange[1]
    ):
        return composeRejection(
            f"The weight {weight!r}", "is not a whole number from 1 to 1000",
            "Give one such as 400 or 700",
        )
    return None


def findSlantRejection(slant: object) -> Message | None:
    """Return why a slant is not a `TypefaceSlant`, or None when it is."""
    if isinstance(slant, TypefaceSlant):
        return None
    choices = formatChoiceList([f"TypefaceSlant.{each.name}" for each in TypefaceSlant])
    return composeRejection(
        f"The slant {slant!r}", "is not a TypefaceSlant", f"Give one of {choices}"
    )


def normalizeTypefaceName(name: str) -> str:
    """Return a typeface's or a font's name as a selector compares it, `avenirnext`."""
    return normalizeName(name, SelectorNameMatch.LOOSE).casefold()


def findClosestName(written: str, names: Iterable[str]) -> str | None:
    """Return the part of a rejection stating the closest name, or None when none is."""
    loose = {normalizeTypefaceName(each): each for each in names}
    wanted = normalizeTypefaceName(written)
    closest = difflib.get_close_matches(wanted, list(loose), n=1)
    return None if not closest else (
        f"The closest is {formatQuotedReferenceText(loose[closest[0]])}"
    )


@dataclass(frozen=True, slots=True)
class Typefaces:
    """The fonts pybers knows, each PostScript name once, and each file it skipped."""

    fonts: tuple[TypefaceFont, ...]
    skipped: tuple[PartSkip, ...] = ()

    def select(self, selector: SelectorLike) -> tuple[TypefaceFont, ...]:
        """Return every font a selector matches, as `document.select` does."""
        found = toSelector(selector, typefaceScheme)
        match = typefaceScheme.nameMatch
        typefaceNames = list(dict.fromkeys(font.typeface for font in self.fonts))
        matches: dict[str, TypefaceFont] = {}
        for group in found.groups:
            placed, _ = setComponents(group, typefaceScheme.positions, 2, "typeface")
            typefaceComponent, fontComponent = placed
            selected = [
                each for each in typefaceNames
                if matchName(typefaceComponent, each, match)
            ]
            if not selected:
                assert typefaceComponent is not None
                validateExactMatch(
                    typefaceComponent, "typeface", "the typefaces pybers knows",
                    findClosestName(typefaceComponent.pattern, typefaceNames),
                )
            inTypefaces = [font for font in self.fonts if font.typeface in selected]
            fonts = [
                font for font in inTypefaces
                if matchName(fontComponent, font.name, match)
            ]
            if selected and not fonts:
                within = (
                    formatQuotedReferenceText(selected[0]) if len(selected) == 1
                    else "the typefaces selected"
                )
                validateExactMatch(
                    fontComponent, "font", within,
                    listPresent("font", [font.name for font in inTypefaces]),
                )
            for font in fonts:
                if matchConditions(
                    group.conditions, typefaceScheme, font, matchNoPseudoClass
                ):
                    matches.setdefault(font.postScriptName, font)
        return tuple(matches.values())

    def featuresFind(
        self, *, onProgress: ProgressListener | None = None
    ) -> Typefaces:
        """Return these fonts with the features each includes read from its file.

        `onProgress` receives each font read, since reading every font takes seconds.
        """
        from pybers.typeface._features import findTypefaceFeatures

        report = onProgress or removeProgress
        phrase = "reading each font's features"
        report(composeProgressCount(phrase, 0, len(self.fonts)))
        read: list[TypefaceFont] = []
        for completed, font in enumerate(self.fonts, 1):
            read.append(replace(font, features=findTypefaceFeatures(font)))
            report(composeProgressCount(phrase, completed, len(self.fonts)))
        return Typefaces(tuple(read), self.skipped)

    @overload
    def font(
        self, typeface: str, weight: int = ..., slant: TypefaceSlant = ...
    ) -> TypefaceFont: ...

    @overload
    def font(self, *, postScriptName: str) -> TypefaceFont | None: ...

    def font(
        self, typeface: str | None = None, weight: int = regularWeight,
        slant: TypefaceSlant = TypefaceSlant.NORMAL, *,
        postScriptName: str | None = None,
    ) -> TypefaceFont | None:
        """Return the font a typeface, weight and slant specify, or a PostScript name.

        A weight or slant the typeface lacks is rejected, listing the fonts it
        has, because Numbers would draw a different font. An unknown PostScript
        name returns None.
        """
        if (typeface is None) == (postScriptName is None):
            raise TypefaceError(composeRejection(
                "A font", "requires a typeface or a PostScript name"
                if typeface is None
                else "takes a typeface or a PostScript name, not both",
                "Give one of them",
            ))
        if postScriptName is not None:
            wanted = normalizeTypefaceName(postScriptName)
            return next((
                each for each in self.fonts
                if normalizeTypefaceName(each.postScriptName) == wanted
            ), None)
        assert typeface is not None
        rejection = findWeightRejection(weight) or findSlantRejection(slant)
        if rejection is not None:
            raise TypefaceError(rejection)
        wanted = normalizeTypefaceName(typeface)
        inTypeface = [
            each for each in self.fonts
            if normalizeTypefaceName(each.typeface) == wanted
        ]
        if not inTypeface:
            typefaceNames = dict.fromkeys(each.typeface for each in self.fonts)
            raise TypefaceError(composeRejection(
                formatQuotedReferenceText(typeface), "is not a typeface pybers knows",
                findClosestName(typeface, typefaceNames),
            ))
        quoted = formatQuotedReferenceText(inTypeface[0].typeface)
        found = [
            each for each in inTypeface if each.weight == weight and each.slant is slant
        ]
        if not found:
            sloped = [each for each in inTypeface if each.slant is slant] or inTypeface
            closest = min(sloped, key=lambda each: abs(each.weight - weight))
            raise TypefaceError(composeRejection(
                quoted, f"has no font of weight {weight} and {slant} slant",
                f"The closest is {formatFontChoices([closest])}, "
                f"{closest.postScriptName}, and its fonts are "
                f"{formatFontChoices(inTypeface)}",
            ))
        if len(found) > 1:
            names = formatChoiceList([
                f"{formatQuotedReferenceText(each.name)} ({each.postScriptName})"
                for each in found
            ])
            raise TypefaceError(composeRejection(
                quoted, f"has {len(found)} fonts of weight {weight} and {slant} "
                f"slant, {names}", "Choose one by its PostScript name",
            ))
        return found[0]


def formatFontChoices(fonts: Iterable[TypefaceFont]) -> str:
    """Return fonts as a rejection lists them, `'Bold' (700, normal)`."""
    return formatChoiceList([
        f"{formatQuotedReferenceText(font.name)} ({font.weight}, {font.slant})"
        for font in fonts
    ])


def openTypefaces(
    path: Path | str | None = None, *, onProgress: ProgressListener | None = None
) -> Typefaces:
    """Return the fonts pybers knows, or the fonts of the font file or folder `path`.

    For a folder, every font file directly inside it is read. `onProgress` receives
    each step and each font file read.
    """
    report = onProgress or removeProgress
    if path is None:
        report(composeProgressStep("reading the catalog"))
        fonts = {font.postScriptName: font for font in readCatalogFonts()}
        report(composeProgressStep("finding the fonts on this machine"))
        return readFontFiles(
            fonts, findMachineFontFiles(), TypefaceSource.MACHINE,
            "reading the fonts on this machine", report,
        )
    target = Path(path)
    if target.is_file():
        report(composeProgressStep("reading the font file"))
        return Typefaces(sortFonts(readFileFonts(target, TypefaceSource.FILE)))
    if not target.is_dir():
        raise TypefaceError(composeRejection(
            str(target), "does not exist", None, nothingRead
        ))
    files = sorted(
        each for each in target.iterdir()
        if each.is_file() and each.suffix.lower() in fontSuffixes
    )
    if not files:
        raise TypefaceError(composeRejection(
            str(target), "holds no .otf, .ttf, .ttc or .otc font file", None,
            nothingRead,
        ))
    return readFontFiles(
        {}, files, TypefaceSource.FILE, "reading the font files", report
    )


@functools.cache
def readKnownTypefaces() -> Typefaces:
    """Return the typefaces pybers knows, read once, to resolve a bare font name."""
    return openTypefaces()


@functools.cache
def findKnownFont(postScriptName: str) -> TypefaceFont | None:
    """Return the font pybers knows by a PostScript name, looked up once."""
    return readKnownTypefaces().font(postScriptName=postScriptName)


@functools.cache
def findTraitFont(
    font: TypefaceFont, bold: bool | None, slanted: bool
) -> TypefaceFont | None:
    """Return the font of a typeface macOS draws in place of one, given its flags.

    `bold` is None where the weight stays, else the typeface's Bold or its Regular. The
    width stays, so Helvetica Neue draws Bold and never Condensed Bold. A typeface with
    no such slant draws upright (findings-04-text.md).
    """
    # Imported here, as `_files` loads fontTools and the style model reaches this one.
    from pybers.style.typography import TypefaceWeight, findFontFlags
    from pybers.typeface._files import boldWeight

    weight = font.weight if bold is None else boldWeight if bold else regularWeight
    alike = [
        each for each in readKnownTypefaces().fonts
        if each.typeface == font.typeface
        and listDesignWords(each) == listDesignWords(font)
        and (bold is None or bold is (
            findFontFlags(each, None, None)[1] is TypefaceWeight.BOLD
        ))
    ]
    leaning = [each for each in alike if each.slant is not TypefaceSlant.NORMAL]
    upright = [each for each in alike if each.slant is TypefaceSlant.NORMAL]
    offered = (leaning or upright) if slanted else upright
    return min(offered, key=lambda each: abs(each.weight - weight), default=None)


def listDesignWords(font: TypefaceFont) -> frozenset[str]:
    """Return the words of a font's name beyond weight and slant, such as its width.

    A word holding a digit states a weight too, such as Hiragino's `W6` or `65 Bold`.
    """
    return frozenset(
        each for each in font.name.lower().split()
        if each not in traitWords and not any(map(str.isdigit, each))
    )


def readFontFiles(
    fonts: dict[str, TypefaceFont], files: Sequence[Path], source: TypefaceSource,
    phrase: str, report: ProgressListener,
) -> Typefaces:
    """Return `fonts` plus every font the files hold, skipping each unreadable file.

    When a PostScript name repeats, the first font found is kept.
    """
    skipped: list[PartSkip] = []
    report(composeProgressCount(phrase, 0, len(files)))
    for completed, file in enumerate(files, 1):
        try:
            for font in readFileFonts(file, source):
                fonts.setdefault(font.postScriptName, font)
        except TypefaceError:
            skipped.append(PartSkip(str(file), unreadableCause))
        report(composeProgressCount(phrase, completed, len(files)))
    return Typefaces(sortFonts(fonts.values()), tuple(skipped))


__all__ = [
    "Typefaces", "typefaceScheme", "openTypefaces",
    "readCatalogFonts", "readKnownTypefaces",
]
