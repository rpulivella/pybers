# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Which glyphs a font draws for a run of text, by its own `GSUB` table.

It follows the lookups a run's features name, as OpenType states them: each in the
table's order, over the run from its start, the first subtable to match deciding. That
covers scripts whose letters stand alone. It positions no marks and reorders nothing, so
text needing either never reaches it.

Private. How a font's reader finds the glyphs whose widths it adds.
"""

from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, override

from fontTools.ttLib import TTFont

from pybers.absence import UNDETERMINED
from pybers.typeface._numerals import findFeatureLookups

# A glyph and the position in its text of the character it begins at.
type PlacedGlyph = tuple[int, str]

singleSubstitution, multipleSubstitution, ligatureSubstitution = 1, 2, 4
contextSubstitution, chainSubstitution = 5, 6
# How deep one contextual lookup may call another, which a font can make endless.
nestingLimit: int = 8


# The glyphs that may stand at one place of a rule.
type GlyphChoice = Collection[str]
type ContextRule = tuple[
    list[GlyphChoice], list[GlyphChoice], list[GlyphChoice], Sequence[Any]
]


@dataclass(slots=True, eq=False)
class GlyphTable:
    """A font's `GSUB` table, with each lookup and each rule found in it held."""

    ttFont: TTFont
    orders: dict[frozenset[str], list[int]] = field(default_factory=dict)
    # Each contextual subtable's rules by the glyph they begin at, keyed by `id`.
    rules: dict[tuple[int, str], list[ContextRule]] = field(default_factory=dict)

    def orderFind(self, tags: frozenset[str]) -> list[int]:
        """Return the lookups some features run, in the table's own order."""
        if tags not in self.orders:
            lookups = findFeatureLookups(self.ttFont, tags)
            self.orders[tags] = sorted({
                each for indices in lookups.values() for each in indices
            })
        return self.orders[tags]

    def rulesFind(self, subtable: Any, glyph: str) -> list[ContextRule]:
        """Return the rules of a contextual subtable that may begin at a glyph."""
        key = id(subtable), glyph
        if key not in self.rules:
            self.rules[key] = [
                rule for rule in iterateRules(subtable, glyph) if glyph in rule[1][0]
            ]
        return self.rules[key]


def applySubstitutions(
    table: GlyphTable, tags: frozenset[str], glyphs: Sequence[PlacedGlyph]
) -> list[PlacedGlyph] | UNDETERMINED:
    """Return the glyphs a run draws once each lookup its features name has run.

    `UNDETERMINED` where the run reaches a kind of lookup pybers does not follow.
    """
    drawn = list(glyphs)
    for index in table.orderFind(tags):
        at = 0
        while at < len(drawn):
            step = applyLookup(table, index, drawn, at, 0)
            if step is UNDETERMINED:
                return UNDETERMINED
            at += max(step, 1)
    return drawn


def applyLookup(
    table: GlyphTable, index: int, glyphs: list[PlacedGlyph], at: int, depth: int
) -> int | UNDETERMINED:
    """Substitute at one place, and return how many glyphs it leaves behind it.

    0 means no subtable matched, or that an earlier substitution took the place away.
    """
    if depth > nestingLimit:
        return UNDETERMINED
    if at >= len(glyphs):
        return 0
    for kind, subtable in iterateSubtables(table.ttFont["GSUB"].table, index):
        step = applySubtable(table, kind, subtable, glyphs, at, depth)
        if step is UNDETERMINED or step:
            return step
    return 0


def iterateSubtables(table: Any, index: int) -> Iterator[tuple[int, Any]]:
    """Yield each subtable of a lookup with its kind, an extension's own within it."""
    lookup = table.LookupList.Lookup[index]
    for subtable in lookup.SubTable:
        inner = getattr(subtable, "ExtSubTable", None)
        if inner is None:
            yield lookup.LookupType, subtable
        else:
            yield subtable.ExtensionLookupType, inner


def applySubtable(
    table: GlyphTable, kind: int, subtable: Any, glyphs: list[PlacedGlyph], at: int,
    depth: int,
) -> int | UNDETERMINED:
    """Substitute by one subtable, and return how many glyphs it leaves behind it."""
    position, glyph = glyphs[at]
    if kind in (singleSubstitution, multipleSubstitution):
        if glyph not in subtable.mapping:
            return 0
        found = subtable.mapping[glyph]
        drawn = [found] if isinstance(found, str) else found
        glyphs[at:at + 1] = [(position, each) for each in drawn]
        return len(drawn) or 1
    if kind == ligatureSubstitution:
        following = [name for _, name in glyphs[at + 1:]]
        for each in subtable.ligatures.get(glyph, ()):
            if following[:len(each.Component)] == each.Component:
                glyphs[at:at + 1 + len(each.Component)] = [(position, each.LigGlyph)]
                return 1
        return 0
    if kind in (contextSubstitution, chainSubstitution):
        return applyContext(table, subtable, glyphs, at, depth)
    covered = getattr(subtable, "Coverage", None) or getattr(
        subtable, "alternates", None
    )
    names = getattr(covered, "glyphs", covered) or ()
    return UNDETERMINED if glyph in names else 0


def applyContext(
    table: GlyphTable, subtable: Any, glyphs: list[PlacedGlyph], at: int, depth: int
) -> int | UNDETERMINED:
    """Run the lookups of the first rule whose glyphs surround a place."""
    rules = table.rulesFind(subtable, glyphs[at][1])
    names = [name for _, name in glyphs] if rules else []
    for before, inputs, after, records in rules:
        end = at + len(inputs)
        if not (
            matchGlyphs(inputs, names[at:end])
            and matchGlyphs(before, names[:at][::-1][:len(before)])
            and matchGlyphs(after, names[end:end + len(after)])
        ):
            continue
        for record in records:
            length = len(glyphs)
            step = applyLookup(
                table, record.LookupListIndex, glyphs, at + record.SequenceIndex,
                depth + 1,
            )
            if step is UNDETERMINED:
                return UNDETERMINED
            end += len(glyphs) - length
        return max(end - at, 1)
    return 0


def iterateRules(subtable: Any, glyph: str) -> Iterator[ContextRule]:
    """Yield each rule that may begin at a glyph: before it, from it on, and after.

    What stands before is listed nearest first. A rule states glyphs in format 1,
    classes of them in format 2, and a coverage for each place in format 3.
    """
    if subtable.Format == 3:
        stated = getattr(subtable, "InputCoverage", None) or subtable.Coverage
        yield (
            [set(each.glyphs) for each in getattr(subtable, "BacktrackCoverage", ())],
            [set(each.glyphs) for each in stated],
            [set(each.glyphs) for each in getattr(subtable, "LookAheadCoverage", ())],
            subtable.SubstLookupRecord or (),
        )
        return
    if glyph not in subtable.Coverage.glyphs:
        return
    if subtable.Format == 1:
        sets = getattr(subtable, "ChainSubRuleSet", None) or subtable.SubRuleSet
        held = sets[subtable.Coverage.glyphs.index(glyph)]
        rules = [] if held is None else (
            getattr(held, "ChainSubRule", None) or getattr(held, "SubRule", None) or []
        )
        for rule in rules:
            yield (
                [{each} for each in getattr(rule, "Backtrack", ())],
                [{glyph}, *({each} for each in rule.Input)],
                [{each} for each in getattr(rule, "LookAhead", ())],
                rule.SubstLookupRecord or (),
            )
        return
    inputs = getattr(subtable, "InputClassDef", None) or subtable.ClassDef
    sets = getattr(subtable, "ChainSubClassSet", None) or subtable.SubClassSet
    number = inputs.classDefs.get(glyph, 0)
    held = sets[number] if number < len(sets) else None
    rules = [] if held is None else (
        getattr(held, "ChainSubClassRule", None)
        or getattr(held, "SubClassRule", None) or []
    )
    for rule in rules:
        stated = getattr(rule, "Input", None)
        yield (
            [ClassMembers(subtable.BacktrackClassDef, each)
             for each in getattr(rule, "Backtrack", ())],
            [{glyph}, *(
                ClassMembers(inputs, each)
                for each in (rule.Class if stated is None else stated)
            )],
            [ClassMembers(subtable.LookAheadClassDef, each)
             for each in getattr(rule, "LookAhead", ())],
            rule.SubstLookupRecord or (),
        )


class ClassMembers(Collection[str]):
    """The glyphs of one class, every glyph a font leaves unstated being class 0."""

    def __init__(self, definition: Any, number: int) -> None:
        """Hold the class definition and the class's number."""
        self.stated = {} if definition is None else definition.classDefs
        self.number = number

    @override
    def __contains__(self, glyph: object) -> bool:
        return bool(self.stated.get(glyph, 0) == self.number)

    @override
    def __iter__(self) -> Iterator[str]:
        return (each for each, number in self.stated.items() if number == self.number)

    @override
    def __len__(self) -> int:
        return sum(1 for _ in self)


def matchGlyphs(wanted: Sequence[GlyphChoice], names: Sequence[str]) -> bool:
    """Report whether glyphs stand where a rule wants them, none missing."""
    return len(names) == len(wanted) and all(
        name in choice for name, choice in zip(names, wanted, strict=True)
    )


__all__ = ["GlyphTable", "PlacedGlyph", "applySubstitutions", "iterateSubtables"]
