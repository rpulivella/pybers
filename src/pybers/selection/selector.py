# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A selector, the frozen form of the text every caller selects with, and its parser.

A selector has three positions, sheet, table and cells, joined by `::`. Written
plainly, its components fill them from the left, and after a leading `::` from the
right, as the groups of an IPv6 address do. Conditions follow the components, in
the manner of CSS: `[kind=number]`, `:empty`, `:nth-row(2n)` and `:not(...)`, which
also follows a component to remove names from it. Commas group several selectors.

A backslash makes the next character literal, so a sheet named `Q3, draft` is
written `Q3\\, draft`. A colon begins a condition only when a condition's name
follows it, which is why `B2:D9` stays a range.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Final, Literal, override

from pybers.addressing.reference import NamedStyleKind
from pybers.addressing.text import (
    atMarker,
    escapeMarker,
    normalizeWrittenText,
    referenceSeparator,
)
from pybers.errors import (
    PybersError,
    composeChoiceRejection,
    composeRejection,
    composeTextRejection,
    formatChoiceList,
)
from pybers.richtext.slices import (
    RichTextError,
    formatSliceText,
    formatTextSlice,
    parseSliceText,
    parseTextSlice,
    sliceMarker,
    textMarker,
)
from pybers.selection.conditions import (
    documentScheme,
    fontScheme,
    namedStyleScheme,
    nthPattern,
    pseudoNegation,
)
from pybers.selection.scheme import SelectorScheme

groupSeparator: str = ","
wildcards: str = "*?"
pseudoName: re.Pattern[str] = re.compile(r"[a-z][a-z-]*")
# `[name]`, `[name=value]`, `[weight>=600]`, or a quoted value an `s` flag ends.
attributePattern: re.Pattern[str] = re.compile(
    r'(?P<name>[^=<>"]*?)\s*(?:(?P<operator>>=|<=|=|>|<)\s*'
    r'(?:"(?P<quoted>(?:[^"\\]|\\.)*)"\s*(?P<flag>s)?|(?P<bare>[^"]*?)))?\s*'
)
quoteEscape: re.Pattern[str] = re.compile(r'\\(.)')
exactFlag: str = "s"
# The at-rule selecting the fonts a document's styles state.
fontAtRule: Final = "font"
ordinals: frozendict[int, str] = frozendict({2: "third", 3: "fourth"})
# The selector forms that narrow each matched cell to part of its text.
textNarrowings: tuple[str, ...] = (sliceMarker, textMarker)
ignoreCaseFlag: str = "i"


class SelectorError(PybersError, ValueError):
    """A selector that does not parse, saying which part is wrong and where."""


@dataclass(frozen=True, slots=True)
class SelectorComponent:
    """One position's pattern as written, escapes kept, and the patterns it removes.

    An empty pattern, or `*`, means any.
    """

    pattern: str
    exclusions: tuple[str, ...] = ()

    @property
    def exact(self) -> bool:
        """Report whether this selects one thing, with no wildcard and no exclusion."""
        return (
            bool(self.pattern) and not findWildcard(self.pattern)
            and not self.exclusions
        )

    @override
    def __str__(self) -> str:
        removed = "".join(f":not({each})" for each in self.exclusions)
        return f"{self.pattern}{removed}"


@dataclass(frozen=True, slots=True)
class SelectorAttribute:
    """A condition on a modeled field, `[kind=number]`, or on its presence, `[kind]`.

    `[weight>=600]` compares, and a quoted value, `[postscript="Avenir-Book" s]`,
    may end in the `s` flag that compares it exactly, as in CSS.
    """

    name: str
    value: str | None = None
    operator: str = "="
    exact: bool = False
    quoted: bool = False

    @override
    def __str__(self) -> str:
        if self.value is None:
            return f"[{self.name}]"
        value = self.value.replace("\\", "\\\\").replace('"', '\\"')
        written = f'"{value}"' if self.quoted else self.value
        flag = f" {exactFlag}" if self.exact else ""
        return f"[{self.name}{self.operator}{written}{flag}]"


@dataclass(frozen=True, slots=True)
class SelectorPseudoClass:
    """A condition on a cell's state or position, `:empty` or `:nth-row(2n+1)`."""

    name: str
    argument: str | None = None

    @override
    def __str__(self) -> str:
        if self.argument is None:
            return f":{self.name}"
        return f":{self.name}({self.argument})"


@dataclass(frozen=True, slots=True)
class SelectorNegation:
    """A condition met when none of its alternatives is, `:not([kind=text], :empty)`."""

    alternatives: tuple[tuple[SelectorCondition, ...], ...]

    @override
    def __str__(self) -> str:
        written = ", ".join(
            "".join(str(each) for each in compound) for compound in self.alternatives
        )
        return f":{pseudoNegation}({written})"


type SelectorCondition = SelectorAttribute | SelectorPseudoClass | SelectorNegation


@dataclass(frozen=True, slots=True)
class SelectorTextSlice:
    """The part of each cell's text a group selects, `:slice(6:13)` or `:text("ipsum")`.

    Exactly one of `textSlice` and `text` is set, and `ignoreCase` applies to `text`.
    """

    textSlice: slice | None = None
    text: str | None = None
    ignoreCase: bool = False

    @override
    def __str__(self) -> str:
        if self.textSlice is not None:
            return f":{sliceMarker}({formatTextSlice(self.textSlice)})"
        assert self.text is not None
        flag = f" {ignoreCaseFlag}" if self.ignoreCase else ""
        return f":{textMarker}({formatSliceText(self.text)}{flag})"


@dataclass(frozen=True, slots=True)
class SelectorGroup:
    """One selector of a comma-separated list: its components and its conditions.

    `atRule` is what an `@paragraph-style::Body` or `@font::Avenir-Book` group
    selects, a kind of named style or a font, its one component the name, and None for
    a sheet, table or cell. `textSlice` narrows each matched cell to part of its text.
    """

    components: tuple[SelectorComponent, ...]
    fromRight: bool = False
    conditions: tuple[SelectorCondition, ...] = ()
    atRule: NamedStyleKind | Literal["font"] | None = None
    textSlice: SelectorTextSlice | None = None

    @override
    def __str__(self) -> str:
        written = referenceSeparator.join(str(each) for each in self.components)
        if self.atRule is not None:
            written = referenceSeparator.join(
                [f"{atMarker}{self.atRule}", *([written] if written else [])]
            )
        lead = referenceSeparator if self.fromRight else ""
        narrowed = "" if self.textSlice is None else str(self.textSlice)
        conditions = "".join(str(each) for each in self.conditions)
        return f"{lead}{written}{conditions}{narrowed}"


@dataclass(frozen=True, slots=True)
class Selector:
    """What a caller selects with: one or more groups, each matched on its own.

    The text form is what `parse` reads and `str` writes, so the library, the
    command line and an agent all hold the same thing.
    """

    groups: tuple[SelectorGroup, ...]
    scheme: SelectorScheme[Any] = field(default=documentScheme, repr=False)

    def __post_init__(self) -> None:
        if not self.groups:
            raise SelectorError(composeRejection(
                "A selector", "holds no group",
                f"Write at least one, such as `{self.scheme.groupExample}`",
            ))

    @classmethod
    def parse(
        cls, text: str, scheme: SelectorScheme[Any] = documentScheme
    ) -> Selector:
        """Return the selector text writes, rejecting it with the part and place.

        `scheme` is what it selects from, a document's sheets, tables and cells
        unless given.
        """
        example = scheme.groupExample
        if not isinstance(text, str):
            raise SelectorError(composeRejection(
                repr(text), "is not a selector, since a selector is text",
                f"Write it as a string, such as '{example}'",
            ))
        if not text.strip():
            raise SelectorError(composeRejection(
                "The selector", "is empty", f"Write one, such as `{example}`"
            ))
        groups = tuple(
            SelectorParser(text, start, end, scheme).groupParse()
            for start, end in splitTopLevel(text, 0, len(text))
        )
        return cls(groups, scheme)

    @override
    def __str__(self) -> str:
        return f"{groupSeparator} ".join(str(each) for each in self.groups)


type SelectorLike = Selector | str


def toSelector(
    selector: SelectorLike, scheme: SelectorScheme[Any] = documentScheme
) -> Selector:
    """Return a `Selector` for whichever of its forms was given.

    One parsed for something else is rejected, since its conditions read other fields.
    """
    if not isinstance(selector, Selector):
        return Selector.parse(selector, scheme)
    if selector.scheme is not scheme:
        raise SelectorError(composeRejection(
            f"`{selector}`", f"was parsed to select {formatChoiceList(
                selector.scheme.positions)}, not {formatChoiceList(scheme.positions)}",
            "Give it as text",
        ))
    return selector


def findWildcard(pattern: str) -> bool:
    """Report whether a written pattern holds an unescaped `*` or `?`."""
    escaped = False
    for character in pattern:
        if escaped:
            escaped = False
        elif character == escapeMarker:
            escaped = True
        elif character in wildcards:
            return True
    return False


def splitTopLevel(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Return the spans between commas no bracket, parenthesis or quote encloses."""
    spans: list[tuple[int, int]] = []
    depth = 0
    quoted = False
    begin = index = start
    while index < end:
        character = text[index]
        if character == escapeMarker:
            index += 2
            continue
        if character == '"':
            quoted = not quoted
        elif quoted:
            pass
        elif character in "[(":
            depth += 1
        elif character in "])":
            depth -= 1
        elif character == groupSeparator and depth == 0:
            spans.append((begin, index))
            begin = index + 1
        index += 1
    spans.append((begin, end))
    return spans


class SelectorParser:
    """Reads one group of a selector's text, keeping where each part sits."""

    def __init__(
        self, text: str, start: int, end: int, scheme: SelectorScheme[Any]
    ) -> None:
        self.text = text
        self.index = start
        self.end = end
        self.scheme = scheme
        self.textSlice: SelectorTextSlice | None = None

    def fault(
        self, cause: str, fix: str | None = None, index: int | None = None
    ) -> SelectorError:
        """Return the rejection of the part at an index, here unless given."""
        where = self.index if index is None else index
        return SelectorError(composeTextRejection(self.text, where, cause, fix))

    def spacesSkip(self) -> None:
        while self.index < self.end and self.text[self.index] == " ":
            self.index += 1

    def matchesToken(self, token: str) -> bool:
        return self.text.startswith(token, self.index) and (
            self.index + len(token) <= self.end
        )

    def pseudoNameFind(self) -> str | None:
        """Return the condition name after a single colon here, or None."""
        if not self.matchesToken(":") or self.matchesToken(referenceSeparator):
            return None
        found = pseudoName.match(self.text, self.index + 1, self.end)
        narrowings = textNarrowings if self.scheme is documentScheme else ()
        if found is None or found.group() not in {
            *self.scheme.pseudoClasses, pseudoNegation, *narrowings
        }:
            return None
        return found.group()

    def groupParse(self) -> SelectorGroup:
        """Return the group between this parser's start and end."""
        self.spacesSkip()
        if self.index >= self.end:
            raise self.fault("is an empty group", "Remove the extra comma")
        if self.scheme is documentScheme and self.matchesToken(atMarker):
            return self.atRuleGroupParse()
        fromRight = self.matchesToken(referenceSeparator)
        if fromRight:
            self.index += len(referenceSeparator)
        components: list[SelectorComponent] = []
        conditions: tuple[SelectorCondition, ...] = ()
        positions = self.scheme.positions
        while True:
            if len(components) == len(positions):
                raise self.fault(
                    f"begins a {ordinals[len(positions)]} position, and a selector "
                    f"holds only {formatChoiceList(positions)}",
                    f"Write it as `{referenceSeparator.join(positions)}`",
                )
            component = self.componentParse()
            components.append(component)
            if self.matchesToken(referenceSeparator):
                self.index += len(referenceSeparator)
                continue
            break
        if self.index < self.end:
            conditions = self.conditionsParse()
        if fromRight and not any(each.pattern for each in components):
            components = []
        if not components and not conditions:
            raise self.fault(
                "selects nothing after its leading `::`",
                "Write a part after it, such as "
                f"`::{self.scheme.groupExample.rsplit(referenceSeparator)[-1]}`",
            )
        return SelectorGroup(
            tuple(components), fromRight, conditions, textSlice=self.textSlice
        )

    def atRuleGroupParse(self) -> SelectorGroup:
        """Return the group selecting named styles or fonts, `@font::Avenir-Book`."""
        start = self.index
        found = pseudoName.match(self.text, self.index + 1, self.end)
        written = "" if found is None else found.group()
        rules = [*(each.value for each in NamedStyleKind), fontAtRule]
        if written not in rules:
            raise composeChoiceRejection(
                SelectorError, f"{atMarker}{written}", "an at-rule pybers selects",
                [f"{atMarker}{each}" for each in rules],
            )
        self.index = start + 1 + len(written)
        atRule: NamedStyleKind | Literal["font"] = (
            fontAtRule if written == fontAtRule else NamedStyleKind(written)
        )
        self.scheme = fontScheme if atRule == fontAtRule else namedStyleScheme
        components: tuple[SelectorComponent, ...] = ()
        if self.matchesToken(referenceSeparator):
            self.index += len(referenceSeparator)
            components = (self.componentParse(),)
            if self.matchesToken(referenceSeparator):
                raise self.fault(
                    "begins a second name, and an at-rule selects by one",
                    "Write a `::` inside a name as `\\:\\:`",
                )
        conditions = self.conditionsParse() if self.index < self.end else ()
        return SelectorGroup(components, conditions=conditions, atRule=atRule)

    def componentParse(self) -> SelectorComponent:
        """Return one position's pattern, up to `::`, a condition or the group's end."""
        start = self.index
        written = ""
        exclusions: list[str] = []
        while self.index < self.end:
            character = self.text[self.index]
            if character == escapeMarker:
                if self.index + 1 >= self.end:
                    raise self.fault(
                        "ends in a backslash, which escapes nothing",
                        "Remove it, or write `\\\\` for a backslash",
                    )
                written += self.text[self.index:self.index + 2]
                self.index += 2
                continue
            if self.matchesToken(referenceSeparator) or character == "[":
                break
            name = self.pseudoNameFind()
            if name == pseudoNegation and not self.isNegatingConditions():
                exclusions += self.exclusionsParse()
                continue
            if name is not None:
                break
            if character in "]()":
                raise self.fault(
                    f"holds `{character}`, which is not part of a name",
                    f"Write it as `\\{character}`",
                )
            written += character
            self.index += 1
        pattern = normalizeWrittenText(written)
        if not pattern and exclusions:
            raise self.fault(
                "holds a `:not()` that follows no name",
                "Write the name it removes from first, such as "
                f"`{self.scheme.exclusionExample}`", start,
            )
        return SelectorComponent(pattern, tuple(exclusions))

    def isNegatingConditions(self) -> bool:
        """Report whether the `:not(` here holds conditions rather than names."""
        inner = self.index + len(pseudoNegation) + 2
        while inner < self.end and self.text[inner] == " ":
            inner += 1
        return inner < self.end and self.text[inner] in "[:"

    def parenthesesRead(self) -> tuple[int, int]:
        """Return the span inside the parentheses opening here, and move past them."""
        if not self.matchesToken("("):
            raise self.fault("lacks the `(` that opens a condition's argument")
        depth = 0
        index = self.index
        while index < self.end:
            character = self.text[index]
            if character == escapeMarker:
                index += 2
                continue
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0:
                    span = (self.index + 1, index)
                    self.index = index + 1
                    return span
            index += 1
        raise self.fault("opens a `(` that is never closed", "Close it with `)`")

    def exclusionsParse(self) -> list[str]:
        """Return the patterns a component's `:not(...)` removes."""
        self.index += 1 + len(pseudoNegation)
        start, end = self.parenthesesRead()
        patterns = []
        for begin, finish in splitTopLevel(self.text, start, end):
            pattern = self.text[begin:finish].strip()
            if not pattern:
                raise self.fault(
                    "holds a `:not()` that removes nothing",
                    "Write a name inside it, such as `:not(Q4)`", begin,
                )
            patterns.append(pattern)
        return patterns

    def conditionsParse(self) -> tuple[SelectorCondition, ...]:
        """Return the conditions from here to the group's end."""
        conditions: list[SelectorCondition] = []
        while True:
            self.spacesSkip()
            if self.index >= self.end:
                return tuple(conditions)
            if self.matchesToken(referenceSeparator):
                raise self.fault(
                    "holds a `::` after a condition, and conditions follow every "
                    "component",
                    "Move the conditions to the end",
                )
            if self.textSlice is not None:
                raise self.fault(
                    f"holds text after its `{self.textSlice}`, which ends a group",
                    "Move the conditions before it",
                )
            if self.matchesToken("["):
                conditions.append(self.attributeParse())
            elif self.matchesToken(":") and self.pseudoNameFind() in textNarrowings:
                self.textSlice = self.textSliceParse()
            elif self.matchesToken(":"):
                conditions.append(self.pseudoClassParse())
            else:
                examples = " or ".join(
                    f"`{each}`" for each in self.scheme.conditionExamples
                )
                raise self.fault(
                    "holds text after its components that is not a condition",
                    f"Write a condition as {examples}",
                )

    def textSliceParse(self) -> SelectorTextSlice:
        """Return the `:slice(6:13)` or `:text("ipsum" i)` here, ending its group."""
        start = self.index
        name = sliceMarker if self.matchesToken(f":{sliceMarker}") else textMarker
        self.index += 1 + len(name)
        if not self.matchesToken("("):
            raise self.fault(f"lacks the `(` that opens `:{name}()`")
        index, quoted = self.index + 1, False
        while index < self.end and (quoted or self.text[index] != ")"):
            if self.text[index] == escapeMarker:
                index += 1
            elif self.text[index] == '"':
                quoted = not quoted
            index += 1
        if index >= self.end:
            raise self.fault("opens a `(` that is never closed", "Close it with `)`")
        argument = self.text[self.index + 1:index].strip()
        self.index = index + 1
        try:
            if name == sliceMarker:
                return SelectorTextSlice(textSlice=parseTextSlice(argument))
            written, flagged = argument, False
            if argument.endswith(f'" {ignoreCaseFlag}'):
                written, flagged = argument[:-len(ignoreCaseFlag)].rstrip(), True
            sought = parseSliceText(written)
            if not sought:
                raise self.fault(
                    f"holds `:{name}({argument})`, which seeks no text",
                    "Give at least one character", start,
                )
            return SelectorTextSlice(text=sought, ignoreCase=flagged)
        except RichTextError as exc:
            raise self.fault(
                f"holds `:{name}({argument})`, and {str(exc)[0].lower()}"
                f"{str(exc)[1:].removesuffix('.')}", index=start,
            ) from exc

    def attributeEndFind(self) -> int:
        """Return where the `[` here closes, a `]` inside quotes not counting."""
        index = self.index + 1
        quoted = False
        while index < self.end:
            character = self.text[index]
            if quoted and character == escapeMarker:
                index += 2
                continue
            if character == '"':
                quoted = not quoted
            elif character == "]" and not quoted:
                return index
            index += 1
        raise self.fault("opens a `[` that is never closed", "Close it with `]`")

    def attributeParse(self) -> SelectorAttribute:
        """Return the attribute condition here, rejecting one its scheme lacks."""
        start = self.index
        close = self.attributeEndFind()
        found = attributePattern.fullmatch(self.text, start + 1, close)
        self.index = close + 1
        if found is None:
            raise self.fault(
                "holds a condition that is not `[name]` or `[name=value]`",
                f"Write one as `{self.scheme.conditionExamples[0]}`", start,
            )
        name, operator = found["name"].strip(), found["operator"]
        attributes = self.scheme.attributes
        attribute = attributes.get(name)
        if attribute is None:
            raise composeChoiceRejection(
                SelectorError, f"[{name}]", "a selector condition",
                [f"[{each}]" for each in attributes],
            )
        if operator is None:
            return SelectorAttribute(name)
        if attribute.values is None and attribute.parse is None:
            raise self.fault(
                f"gives `[{name}]` a value, and it takes none",
                f"Write it as `[{name}]`", start,
            )
        if operator != "=" and not attribute.ordered:
            raise self.fault(
                f"compares `[{name}]` with `{operator}`, and it takes only `=`",
                f"Write it as `[{name}=...]`", start,
            )
        quoted = found["quoted"] is not None
        value = (
            quoteEscape.sub(r"\1", found["quoted"]) if quoted
            else found["bare"].strip()
        )
        exact = found["flag"] is not None
        if exact and not attribute.text:
            raise self.fault(
                f"gives `[{name}]` the `{exactFlag}` flag, which only a name takes",
                f"Remove the `{exactFlag}`", start,
            )
        if attribute.values is not None and value not in attribute.values:
            raise composeChoiceRejection(
                SelectorError, value, f"a value of `[{name}]`", attribute.values
            )
        if attribute.parse is not None:
            try:
                attribute.parse(value)
            except ValueError as exc:
                raise self.fault(
                    f"gives `[{name}]` `{value}`, which is not one of its values",
                    None if attribute.takes is None
                    else f"Give `[{name}]` {attribute.takes}", start,
                ) from exc
        return SelectorAttribute(name, value, operator, exact, quoted)

    def pseudoClassParse(self) -> SelectorCondition:
        """Return the `:name` or `:name(argument)` here."""
        start = self.index
        found = pseudoName.match(self.text, self.index + 1, self.end)
        name = "" if found is None else found.group()
        if name == pseudoNegation:
            assert found is not None
            self.index = found.end()
            begin, finish = self.parenthesesRead()
            alternatives = tuple(
                SelectorParser(self.text, each, last, self.scheme).conditionsParse()
                for each, last in splitTopLevel(self.text, begin, finish)
            )
            for each, last in splitTopLevel(self.text, begin, finish):
                if any(
                    f":{narrowing}(" in self.text[each:last]
                    for narrowing in textNarrowings
                ):
                    raise self.fault(
                        "holds a slice of text inside `:not()`, which removes cells",
                        "Narrow the cells after `:not()` instead", start,
                    )
            if not all(alternatives):
                raise self.fault(
                    "holds a `:not()` with no condition",
                    "Write one inside it, such as "
                    f"`:not({self.scheme.conditionExamples[-1]})`", start,
                )
            return SelectorNegation(alternatives)
        takes = self.scheme.pseudoClasses.get(name)
        pseudoNames = (*self.scheme.pseudoClasses, pseudoNegation)
        if takes is None:
            raise composeChoiceRejection(
                SelectorError, f":{name}", "a selector condition",
                [f":{each}" for each in pseudoNames],
            )
        self.index = start + 1 + len(name)
        if not takes:
            return SelectorPseudoClass(name)
        begin, finish = self.parenthesesRead()
        argument = self.text[begin:finish].replace(" ", "")
        if nthPattern.fullmatch(argument) is None:
            raise self.fault(
                f"holds `{argument}`, which is not a position pattern",
                f"Give `:{name}` `2n`, `2n+1`, `3`, `odd` or `even`, counted from one",
                begin,
            )
        return SelectorPseudoClass(name, argument)


__all__ = [
    "fontAtRule",
    "Selector",
    "SelectorAttribute",
    "SelectorComponent",
    "SelectorCondition",
    "SelectorError",
    "SelectorGroup",
    "SelectorLike",
    "SelectorNegation",
    "SelectorPseudoClass",
    "SelectorTextSlice",
    "findWildcard",
    "toSelector",
]
