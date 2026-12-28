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

from pybers.addressing.reference import (
    NamedStyleKind,
    NamedStyleReference,
    SheetReference,
    TableReference,
)
from pybers.addressing.text import (
    atMarker,
    escapeMarker,
    idMarker,
    normalizeWrittenText,
    readEscapedText,
    referenceSeparator,
)
from pybers.drawable.drawables import DrawableType, DrawableTypeReference
from pybers.errors import (
    PybersError,
    composeChoiceRejection,
    composeRejection,
    composeTextRejection,
    formatChoiceList,
)
from pybers.format.text import formatQuoted, parseEscapedText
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
    anyDepth,
    documentScheme,
    drawableScheme,
    drawableTypeNames,
    fontScheme,
    hasPseudo,
    namedStyleScheme,
    nthPattern,
    pseudoNegation,
)
from pybers.selection.scheme import SelectorScheme

groupSeparator: str = ","
# What states that a name is a sheet's or a table's, as `@paragraph-style::` does.
sheetKind: str = f"{atMarker}sheet{referenceSeparator}"
tableKind: str = f"{atMarker}table{referenceSeparator}"
wildcards: str = "*?"
pseudoName: re.Pattern[str] = re.compile(r"[a-z][a-z-]*")
# `[name]`, `[name=value]`, `[weight>=600]`, or a quoted value an `s` flag ends.
attributePattern: re.Pattern[str] = re.compile(
    r'(?P<name>[^=<>"]*?)\s*(?:(?P<operator>>=|<=|=|>|<)\s*'
    r'(?:"(?P<quoted>(?:[^"\\]|\\.)*)"\s*(?P<flag>s)?|(?P<bare>[^"]*?)))?\s*'
)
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
        written = formatQuoted(self.value) if self.quoted else self.value
        flag = f" {exactFlag}" if self.exact else ""
        return f"[{self.name}{self.operator}{written}{flag}]"


@dataclass(frozen=True, slots=True)
class SelectorPseudoClass:
    """A condition on a part's state or position, `:empty` or `:nth-row(2n+1)`.

    `textSlice` is the text a `:has(:text("Q3"))` seeks.
    """

    name: str
    argument: str | None = None
    textSlice: SelectorTextSlice | None = None

    @override
    def __str__(self) -> str:
        if self.textSlice is not None:
            return f":{self.name}({self.textSlice})"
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

    `atRule` is the kind of part an `@paragraph-style::Body` or `@font::Avenir-Book`
    group selects, a kind of named style or a font, and None for a sheet, table or
    cell. Such a group has one component, the name. `textSlice` narrows each matched
    cell to part of its text. `kindStated` is the `sheet` or `table` written as
    `@sheet::Budget` or `Budget::@table::Q3`, with the index of the component it names.
    """

    components: tuple[SelectorComponent, ...]
    fromRight: bool = False
    conditions: tuple[SelectorCondition, ...] = ()
    atRule: NamedStyleKind | Literal["font"] | None = None
    textSlice: SelectorTextSlice | None = None
    kindStated: tuple[str, int] | None = None

    @override
    def __str__(self) -> str:
        shown = [str(each) for each in self.components]
        if self.kindStated is not None:
            kind, index = self.kindStated
            shown.insert(index, f"{atMarker}{kind}")
        written = referenceSeparator.join(shown)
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


def findStatedPart(
    selector: SelectorLike
) -> (
    SheetReference | TableReference | NamedStyleReference | DrawableTypeReference | None
):
    """Return the one part a selector states by kind and name, `Budget::@table::Q3`.

    A drawable has no name, so its type and sheet state it, `Budget::@text-box`. None
    for any other selector, such as one with a wildcard, a condition or no kind.
    """
    groups = toSelector(selector).groups
    group = groups[0]
    if (
        len(groups) > 1 or group.conditions or group.textSlice is not None
        or not group.components or not all(each.exact for each in group.components)
    ):
        return None
    *holders, name = [readEscapedText(each.pattern) for each in group.components]
    last = group.components[-1].pattern
    if len(holders) == 1 and last.startswith(atMarker) and (
        last.removeprefix(atMarker) in DrawableType
    ):
        return DrawableTypeReference(
            SheetReference(holders[0]), DrawableType(last.removeprefix(atMarker))
        )
    if isinstance(group.atRule, NamedStyleKind):
        return NamedStyleReference(group.atRule, name)
    if group.kindStated == ("sheet", 0) and not holders:
        return SheetReference(name)
    if group.kindStated == ("table", len(holders)):
        return TableReference(
            name=name, sheet=SheetReference(holders[0]) if holders else None
        )
    return None


def isDrawablePattern(pattern: str) -> bool:
    """Report whether a component selects drawables, `@shape`, `#907404` or `**`."""
    return pattern.startswith((atMarker, idMarker)) or pattern == anyDepth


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
    """Return the pieces between commas no bracket, parenthesis or quote encloses."""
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
        self.baseScheme = scheme
        self.drawableSeen = False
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
        narrowings = textNarrowings if (
            self.scheme is documentScheme or self.scheme is drawableScheme
        ) else ()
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
        if self.scheme is documentScheme and self.matchesToken(atMarker) and (
            not self.isDrawableTypeHere() and not self.matchesToken(sheetKind)
        ):
            return self.atRuleGroupParse()
        fromRight = self.matchesToken(referenceSeparator)
        if fromRight:
            self.index += len(referenceSeparator)
        components: list[SelectorComponent] = []
        conditions: tuple[SelectorCondition, ...] = ()
        positions = self.scheme.positions
        kindStated: tuple[str, int] | None = None
        if self.baseScheme is documentScheme and not fromRight and self.matchesToken(
            sheetKind
        ):
            self.index += len(sheetKind)
            kindStated = ("sheet", 0)
        while True:
            if len(components) == len(positions) and self.scheme is not drawableScheme:
                raise self.fault(
                    f"begins a {ordinals[len(positions)]} position. A selector holds "
                    f"only {formatChoiceList(positions)}",
                    f"Write it as `{referenceSeparator.join(positions)}`",
                )
            start = self.index
            if self.baseScheme is documentScheme and not self.drawableSeen and (
                kindStated is None and self.matchesToken(tableKind)
            ):
                self.index += len(tableKind)
                if fromRight and not components:
                    # `::@table::Q3` is Q3 of every sheet, so the sheet is any.
                    components, fromRight = [SelectorComponent("*")], False
                kindStated = ("table", len(components))
                start = self.index
            component = self.componentParse()
            self.drawableComponentValidate(component, start)
            if kindStated is not None and kindStated[1] == len(components) and (
                not component.pattern or self.drawableSeen
            ):
                raise self.fault(
                    f"states no {kindStated[0]}'s name", "Write it after the `::`, or "
                    "omit the `::` to select every one", start,
                )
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
            tuple(components), fromRight, conditions, textSlice=self.textSlice,
            kindStated=kindStated,
        )

    def isDrawableTypeHere(self) -> bool:
        """Report whether the `@` here begins a drawable's type, not an at-rule."""
        found = pseudoName.match(self.text, self.index + 1, self.end)
        return found is not None and found.group() in drawableTypeNames

    def drawableComponentValidate(
        self, component: SelectorComponent, start: int
    ) -> None:
        """Reject an unknown drawable type, a malformed identifier, or a name after one.

        Only a group's members follow a drawable, so every later component is one.
        """
        pattern = component.pattern
        if self.baseScheme is not documentScheme:
            return
        if not isDrawablePattern(pattern):
            if self.drawableSeen:
                raise self.fault(
                    "follows a drawable, and only a group's members follow one",
                    "Select a member by `@TYPE` or `#ID`", start,
                )
            self.scheme = self.baseScheme
            return
        self.drawableSeen = True
        if pattern.startswith(atMarker) and pattern[1:] not in drawableTypeNames:
            raise composeChoiceRejection(
                SelectorError, pattern, "a drawable's type",
                [f"{atMarker}{each}" for each in drawableTypeNames], listedAlways=True,
            )
        if pattern.startswith(idMarker) and not pattern[1:].isdecimal():
            raise self.fault(
                f"holds `{pattern}`. A drawable's identifier is a number",
                "Write it as a number, such as `#907404`", start,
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
                    "begins a second name. An at-rule selects by only one",
                    "Write a `::` inside a name as `\\:\\:`",
                )
        conditions = self.conditionsParse() if self.index < self.end else ()
        return SelectorGroup(components, conditions=conditions, atRule=atRule)

    def componentParse(self) -> SelectorComponent:
        """Return one position's pattern, up to `::`, a condition or the group's end."""
        start = self.index
        # Switch schemes before reading, so `:nth-of-type` ends a drawable's component.
        if self.baseScheme is documentScheme and isDrawablePattern(
            self.text[start:self.end].lstrip(" ")[:2]
        ):
            self.scheme = drawableScheme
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
        """Return the text inside the parentheses opening here, and move past them.

        A parenthesis inside quotes, as in `:text("a)")`, is part of the text.
        """
        if not self.matchesToken("("):
            raise self.fault("lacks the `(` that opens a condition's argument")
        depth = 0
        quoted = False
        index = self.index
        while index < self.end:
            character = self.text[index]
            if character == escapeMarker:
                index += 2
                continue
            if character == '"':
                quoted = not quoted
            elif quoted:
                pass
            elif character == "(":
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
        begin, finish = self.parenthesesRead()
        argument = self.text[begin:finish].strip()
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

    def hasParse(self, start: int) -> SelectorTextSlice:
        """Return the text a `:has(:text("Q3"))` here seeks."""
        begin, finish = self.parenthesesRead()
        inner = SelectorParser(self.text, begin, finish, self.scheme)
        inner.spacesSkip()
        if not inner.matchesToken(f":{textMarker}("):
            raise self.fault(
                f"holds a `:{hasPseudo}()` that seeks no `:{textMarker}()`",
                f'Write it as `:{hasPseudo}(:{textMarker}("Q3"))`', start,
            )
        sought = inner.textSliceParse()
        inner.spacesSkip()
        if inner.index < inner.end:
            raise self.fault(
                f"holds text after the `:{textMarker}()` inside `:{hasPseudo}()`",
                "Remove it", inner.index,
            )
        return sought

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
                f"gives `[{name}]` a value. It takes none",
                f"Write it as `[{name}]`, or `:not([{name}])` for its opposite",
                start,
            )
        if operator != "=" and not attribute.ordered:
            raise self.fault(
                f"compares `[{name}]` with `{operator}`. It takes only `=`",
                f"Write it as `[{name}=...]`", start,
            )
        quoted = found["quoted"] is not None
        value = (
            parseEscapedText(found["quoted"]) if quoted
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
                    else f"Provide `[{name}]` as {attribute.takes}", start,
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
            parsers = [
                SelectorParser(self.text, each, last, self.scheme)
                for each, last in splitTopLevel(self.text, begin, finish)
            ]
            alternatives = tuple(each.conditionsParse() for each in parsers)
            if any(each.textSlice is not None for each in parsers):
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
        if name == hasPseudo:
            return SelectorPseudoClass(name, textSlice=self.hasParse(start))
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
    "findStatedPart",
    "findWildcard",
    "isDrawablePattern",
    "toSelector",
]
