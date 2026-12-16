# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The steps every resolver shares, whatever a selector selects from.

Each places components, compares names and meets conditions.

A document's resolver and the typefaces' each walk their own parts and call these, so a
wildcard, a `:not()` or an attribute means one thing everywhere.
"""

import operator
import re
from collections.abc import Callable, Sequence
from typing import Any, assert_never

from pybers.addressing.text import escapeMarker, formatQuotedReferenceText
from pybers.document.sheets import SelectionError
from pybers.errors import composeRejection, formatChoiceList
from pybers.selection.scheme import (
    SelectorAttributeField,
    SelectorNameMatch,
    SelectorScheme,
)
from pybers.selection.selector import (
    SelectorAttribute,
    SelectorComponent,
    SelectorCondition,
    SelectorError,
    SelectorGroup,
    SelectorNegation,
    SelectorPseudoClass,
)

# What a loose name leaves out, so `AvenirNext` and `Avenir Next` compare equal.
looseIgnored: str = " -"
comparisons: frozendict[str, Callable[[Any, Any], bool]] = frozendict({
    "=": operator.eq, "<": operator.lt, "<=": operator.le, ">": operator.gt,
    ">=": operator.ge,
})


def normalizeName(name: str, nameMatch: SelectorNameMatch) -> str:
    """Return a name as its rule compares it, a loose one without spaces or hyphens."""
    if nameMatch is SelectorNameMatch.LOOSE:
        return name.translate({ord(each): None for each in looseIgnored})
    return name


def buildPattern(pattern: str, nameMatch: SelectorNameMatch) -> re.Pattern[str]:
    """Return a written name pattern as an expression, `*` and `?` its wildcards."""
    parts: list[str] = []
    index = 0
    while index < len(pattern):
        character = pattern[index]
        index += 1
        if character == escapeMarker and index < len(pattern):
            character = pattern[index]
            index += 1
            literal = True
        else:
            literal = False
        if normalizeName(character, nameMatch) == "":
            continue
        if not literal and character in "*?":
            parts.append({"*": ".*", "?": "."}[character])
        else:
            parts.append(re.escape(character))
    caseless = nameMatch is not SelectorNameMatch.EXACT
    return re.compile("".join(parts), re.IGNORECASE if caseless else 0)


def matchName(
    component: SelectorComponent | None, name: str, nameMatch: SelectorNameMatch
) -> bool:
    """Report whether a name fits a component and none of its exclusions."""
    if component is None:
        return True
    compared = normalizeName(name, nameMatch)
    if component.pattern and not buildPattern(
        component.pattern, nameMatch
    ).fullmatch(compared):
        return False
    return not any(
        buildPattern(each, nameMatch).fullmatch(compared)
        for each in component.exclusions
    )


def setComponents(
    group: SelectorGroup, positions: tuple[str, ...], filled: int, kind: str
) -> tuple[list[SelectorComponent | None], int]:
    """Return a component for each position, and the deepest reached.

    `filled` counts the positions an owner's selector reaches, from the last, so a
    selector given to a table fills its cells alone.
    """
    first = len(positions) - filled
    components = group.components
    if len(components) > filled:
        reached = positions[first:]
        raise SelectorError(composeRejection(
            f"`{group}`",
            f"fills {len(components)} positions. A selector given to a {kind} fills "
            f"at most {filled}, {formatChoiceList(reached)}",
            "Select from the document to reach more",
        ))
    placed: list[SelectorComponent | None] = [None] * len(positions)
    last = len(positions) - 1
    if group.fromRight:
        start = len(positions) - len(components)
        depth = last
    else:
        start = first
        depth = last if group.conditions else first + len(components) - 1
    for index, component in enumerate(components):
        placed[start + index] = component
    return placed, depth


def matchAttribute[ItemT](
    attribute: SelectorAttribute, field: SelectorAttributeField[ItemT], item: ItemT,
    nameMatch: SelectorNameMatch,
) -> bool:
    """Report whether an item, or any value in its set, meets an attribute condition."""
    found = field.read(item)
    if attribute.value is None or found is None:
        return found is not None and attribute.value is None
    wanted = attribute.value if field.parse is None else field.parse(attribute.value)
    held = found if isinstance(found, frozenset) else (found,)
    if field.text and not attribute.exact:
        return any(
            normalizeName(str(each), nameMatch).casefold()
            == normalizeName(str(wanted), nameMatch).casefold()
            for each in held
        )
    return any(comparisons[attribute.operator](each, wanted) for each in held)


def matchNoPseudoClass(pseudoClass: SelectorPseudoClass) -> bool:
    """Reject a pseudo-class, for a scheme admitting none, whose parser rejected it."""
    raise AssertionError(f"The parser admitted the pseudo-class {pseudoClass.name!r}.")


def matchConditions[ItemT](
    conditions: tuple[SelectorCondition, ...], scheme: SelectorScheme[ItemT],
    item: ItemT, matchPseudoClass: Callable[[SelectorPseudoClass], bool],
) -> bool:
    """Report whether an item meets every condition, a pseudo-class by its owner."""
    for condition in conditions:
        match condition:
            case SelectorAttribute(name=name):
                met = matchAttribute(
                    condition, scheme.attributes[name], item, scheme.nameMatch
                )
            case SelectorPseudoClass():
                met = matchPseudoClass(condition)
            case SelectorNegation(alternatives=alternatives):
                met = not any(
                    matchConditions(each, scheme, item, matchPseudoClass)
                    for each in alternatives
                )
            case _:
                assert_never(condition)
        if not met:
            return False
    return True


def listPresent(kind: str, names: Sequence[str]) -> str:
    """Return the part of a rejection listing the names present, to ask for one."""
    if not names:
        return f"It holds no {kind}s"
    return f"The {kind}s are {formatQuotedChoices(names)}"


def formatQuotedChoices(names: Sequence[str]) -> str:
    """Return names as prose, each quoted as reference text."""
    return formatChoiceList([formatQuotedReferenceText(each) for each in names])


def validateExactMatch(
    component: SelectorComponent | None, kind: str, within: str, fix: str | None
) -> None:
    """Reject a component naming one thing exactly that nothing searched carries."""
    if component is None or not component.exact:
        return
    raise SelectionError(composeRejection(
        formatQuotedReferenceText(component.pattern), f"selects no {kind} in {within}",
        fix,
    ))


__all__ = [
    "buildPattern", "listPresent", "matchAttribute", "matchConditions", "matchName",
    "matchNoPseudoClass",
    "normalizeName", "setComponents", "formatQuotedChoices", "validateExactMatch",
]
