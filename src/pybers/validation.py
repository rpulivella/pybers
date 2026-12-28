# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Which values a model type takes, and the two moments they are judged.

A type an edit takes has one method, `validate`, which the `SupportsValidate` protocol
names for the type checker. How it judges is its own affair: a flat type extends
`Validated` and lists a rule for each field, and any other writes the method itself. The
small functions here are the one owner of each check they share.

An edit validates what a caller gave, and the save validates everything that changed, so
no path writes a value unjudged. Reading never validates, since a document may hold a
value pybers would not write.
"""

import math
from annotationlib import Format, get_annotations
from collections.abc import Callable, Mapping
from dataclasses import fields
from decimal import Decimal
from enum import Enum
from typing import Any, ClassVar, Protocol, override

from pybers.errors import (
    Message,
    WriteError,
    composeChoiceRejection,
    composeRejection,
    composeSaveRejection,
    composeWithheldRejection,
    formatChoiceList,
    nothingWritten,
)

# Returns why a value is rejected, or None. An unset field is never given to its rule.
type ValueRule = Callable[[Any], Message | None]


class SupportsValidate(Protocol):
    """A value an edit takes and a save writes, which judges itself."""

    def validate(self, *held: Any) -> None:
        """Raise a `WriteError` unless each property is valid or already `held`."""


def findNoRejection(value: object) -> Message | None:
    """Accept a value checked as it is built, or kept as the document stored it."""
    return None


def isWholeNumber(value: object, least: int) -> bool:
    """Report whether a value is an int of at least `least`, which a bool is not."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= least


def findNumberRejection(
    name: str, value: object, kinds: tuple[type, ...] = (Decimal,)
) -> Message | None:
    """Return why a value is not a finite number of the kinds given, or None."""
    if isinstance(value, bool) or not isinstance(value, kinds) or not (
        value.is_finite() if isinstance(value, Decimal)
        else isinstance(value, int | float) and math.isfinite(value)
    ):
        return composeRejection(
            f"The {name} {value!r}", "is not a finite number",
            "Provide a `Decimal` or an `int`",
        )
    return None


def buildNumberRule(
    name: str, least: Decimal | None = None, *, exclusive: bool = False,
    fix: str | None = None,
) -> ValueRule:
    """Return the rule of a finite number, not below `least`, nor at it if exclusive."""
    def findRejection(value: Any) -> Message | None:
        rejection = findNumberRejection(name, value)
        if rejection is not None:
            return rejection
        if least is None or value > least or value == least and not exclusive:
            return None
        return composeRejection(
            f"A {name}", f"must be greater than {least}" if exclusive
            else "cannot be negative", fix,
        )
    return findRejection


def findTextRejection(
    place: str, value: object, kinds: tuple[type, ...]
) -> Message | None:
    """Return the rejection of text equal to an enum member's value, or None.

    A `StrEnum` member equals its text, so the closest choice would be the text itself.
    """
    if not isinstance(value, str) or isinstance(value, Enum):
        return None
    for kind in kinds:
        if issubclass(kind, Enum):
            for member in kind:
                if member.value == value:
                    return composeRejection(
                        place, f"is text, not a {kind.__name__}",
                        f"Provide `{kind.__name__}.{member.name}`",
                    )
    return None


def findEnumMember[Member: Enum](
    value: object, kind: type[Member], noun: str
) -> Member:
    """Return a value an edit took if it is a member of `kind`, or reject it."""
    if isinstance(value, kind):
        return value
    rejection = findTextRejection(repr(value), value, (kind,))
    if rejection is not None:
        raise WriteError(composeWithheldRejection(rejection, nothingWritten))
    raise composeChoiceRejection(
        WriteError, value, noun, [str(each.value) for each in kind], nothingWritten
    )


def buildKindRule(name: str, *kinds: type, called: str | None = None) -> ValueRule:
    """Return the rule of a value of one of some types, listing an enum's choices.

    `called` specifies the types a caller knows by another name, as a family.
    """
    shown = called or "` or a `".join(each.__name__ for each in kinds)

    def findRejection(value: object) -> Message | None:
        if isinstance(value, kinds):
            return None
        textRejection = findTextRejection(f"The {name} {value!r}", value, kinds)
        if textRejection is not None:
            return textRejection
        choices = [
            str(each.value) for kind in kinds if issubclass(kind, Enum) for each in kind
        ]
        return composeRejection(
            f"The {name} {value!r}",
            f"is not a `{shown}`",
            f"Provide one of {formatChoiceList(choices)}" if choices else None,
        )
    return findRejection


class Validated:
    """The `validate` of a flat type, whose fields are each judged alone by a rule.

    A subclass states `rules`, and one leaving a field without a rule, or a rule without
    a field, fails as it is defined, so no property is added unjudged.
    """

    __slots__ = ()
    rules: ClassVar[Mapping[str, ValueRule]] = frozendict()

    @override
    def __init_subclass__(cls, **keywords: object) -> None:
        """Reject a subclass whose rules and fields differ."""
        super().__init_subclass__(**keywords)
        stated = {
            name for base in cls.__mro__ if base is not Validated
            for name, annotation in get_annotations(base, format=Format.STRING).items()
            if not name.startswith("_") and not annotation.startswith("ClassVar")
        }
        differing = sorted(stated ^ set(cls.rules))
        if differing:
            raise TypeError(
                f"{cls.__name__} needs a rule for each field and a field for each "
                f"rule, and these differ: {', '.join(differing)}"
            )

    def validate(self, *held: Any) -> None:
        """Raise a `WriteError` unless each property is valid or already `held`."""
        rejection = self.rejectionFind(*held)
        if rejection is not None:
            raise WriteError(composeWithheldRejection(rejection, nothingWritten))

    def rejectionFind(self, *held: Any) -> Message | None:
        """Return why the first property its rule does not take is rejected, or None.

        A property equal to one in `held`, the document's own, is kept and not judged.
        """
        for each in fields(self):  # type: ignore[arg-type]
            name = each.name
            value = getattr(self, name)
            if name.startswith("_") or value is None:
                continue
            before = [getattr(other, name, None) for other in held if other is not None]
            if any(value == other for other in before):
                continue
            rejection = self.rules[name](value)
            if rejection is None and isinstance(value, Validated):
                rejection = value.rejectionFind(*before)
            if rejection is not None:
                return rejection
        return None


def validateSaved(
    place: object, value: SupportsValidate | None, *held: object
) -> None:
    """Validate a value about to be saved, its rejection specifying its part."""
    if value is None:
        return
    try:
        value.validate(*held)
    except WriteError as exc:
        raise WriteError(composeSaveRejection(place, exc.message)) from exc


__all__ = [
    "SupportsValidate", "Validated", "ValueRule", "buildKindRule", "buildNumberRule",
    "findNoRejection", "findNumberRejection", "isWholeNumber", "validateSaved",
]
