#!/usr/bin/env python3
"""\
A closed family of frozen dataclasses: an abstract base and the union a `match` uses.

The base gives every member its behavior, and the union is what mypy checks a `match`
against for exhaustiveness. Each member names itself by a class attribute the base
declares, its discriminator, which the JSON form writes beside its fields.
`checkFamily` runs once at import, so a member that is not a frozen, slotted
dataclass, that the union forgets, or whose discriminator is missing or repeated,
stops the import.

Private. Infrastructure the model families share.

UPDATES
2026-11-23  Every message composed by its shape's composer, for PYB-307.
2026-11-09  A union may hold another family alias, as `CellFormat` holds
            `CellFormatShown`, for PYB-145.
2026-10-24  A family names its members by a discriminator, for PYB-259.
2026-10-22  Written for PYB-255.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/10/22"

from enum import StrEnum
from typing import TypeAliasType, get_args, override

from pybers.errors import composeRefusal

# Each family's base and the attribute its members name themselves by.
familyDiscriminators: dict[type[FamilyMember], str] = {}


class FamilyMember:
    """A base whose direct subclasses are a family's members, and are never extended."""

    __slots__ = ()

    @override
    def __init_subclass__(cls, **keywords: object) -> None:
        super().__init_subclass__(**keywords)
        # A family's base subclasses FamilyMember directly, and a member its base.
        extended = [base for base in cls.__bases__ if base is not FamilyMember
                    and issubclass(base, FamilyMember)
                    and FamilyMember not in base.__bases__]
        if extended:
            raise TypeError(composeRefusal(
                cls.__name__, f"extends {extended[0].__name__}, a member of a closed "
                "family", "Add a member to the family instead",
            ))


def listFamilyMembers(declared: object) -> tuple[type, ...]:
    """Return the classes a union names, through every alias it holds."""
    while isinstance(declared, TypeAliasType):
        declared = declared.__value__
    arguments = get_args(declared)
    if not arguments:
        assert isinstance(declared, type)
        return (declared,)
    return tuple(member for each in arguments for member in listFamilyMembers(each))


def checkFamily(
    base: type[FamilyMember], union: TypeAliasType, discriminator: str
) -> None:
    """Refuse a family whose members and union disagree, or whose member is mutable."""
    members = listFamilyMembers(union)
    # By name, since `slots=True` leaves the class it replaced among the subclasses.
    named = {member.__qualname__ for member in members}
    subclassed = {each.__qualname__ for each in base.__subclasses__()}
    if named != subclassed:
        disagreeing = sorted(named ^ subclassed)
        raise TypeError(composeRefusal(
            f"{union.__name__} and {base.__name__}", f"disagree on {disagreeing}"
        ))
    for member in members:
        parameters = getattr(member, "__dataclass_params__", None)
        slotted = "__slots__" in vars(member)
        if parameters is None or not parameters.frozen or not slotted:
            raise TypeError(
                composeRefusal(member.__name__, "is not a frozen, slotted dataclass")
            )
    names = [getattr(member, discriminator, None) for member in members]
    if not all(isinstance(name, StrEnum) for name in names):
        raise TypeError(composeRefusal(
            f"A member of {union.__name__}", f"leaves {discriminator} unset",
            f"Set {discriminator} on every member",
        ))
    if len(set(names)) != len(names):
        raise TypeError(composeRefusal(
            f"Two members of {union.__name__}", f"share a {discriminator}"
        ))
    familyDiscriminators[base] = discriminator


def findFamilyDiscriminator(member: type) -> str | None:
    """Return the attribute a family member names itself by, or None for no member."""
    for base, discriminator in familyDiscriminators.items():
        if issubclass(member, base):
            return discriminator
    return None


__all__ = [
    "FamilyMember", "checkFamily", "familyDiscriminators", "findFamilyDiscriminator",
]
