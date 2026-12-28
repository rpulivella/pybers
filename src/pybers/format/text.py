# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A format's and a control's text form: its name, then each setting as a CSS declaration.

`percent; fraction-digits: 1` is what `pybers set --cell-format` reads and `pybers show`
prints, a format Automatic chose followed by `(automatic)`, and `slider; minimum: 0;
maximum: 100; increment: 1` what `--cell-control` reads. The JSON form carries the same
setting names as an object, so the two say the same thing in two notations.
"""

import dataclasses
import re
import typing
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import cast

from pybers._family import listFamilyMembers
from pybers.absence import UNDETERMINED
from pybers.errors import (
    PybersError,
    composeChoiceRejection,
    composeRejection,
    formatChoiceList,
)
from pybers.format.controls import (
    CellControl,
    CellControlBase,
    CellControlType,
    CellControlUnknown,
)
from pybers.format.formats import (
    CellFormat,
    CellFormatAutomatic,
    CellFormatBase,
    CellFormatFamily,
    CellFormatShown,
    CellFormatUnknown,
)

automaticSuffix: str = " (automatic)"
# Each shown format a text form can specify, by its family, every one pybers builds.
type CellFormatBuild = Callable[[], CellFormatShown]
shownMembers: tuple[type[CellFormatBase], ...] = cast(
    tuple[type[CellFormatBase], ...], listFamilyMembers(CellFormatShown)
)
formatsByFamily: frozendict[CellFormatFamily, CellFormatBuild] = frozendict({
    member.formatFamily: cast(CellFormatBuild, member)
    for member in shownMembers if member is not CellFormatUnknown
})
controlMembers: tuple[type[CellControlBase], ...] = cast(
    tuple[type[CellControlBase], ...], listFamilyMembers(CellControl)
)
controlsByType: frozendict[CellControlType, type[CellControlBase]] = frozendict({
    member.controlType: member for member in controlMembers
    if member is not CellControlUnknown
})
camelBoundary: re.Pattern[str] = re.compile(r"(?<!^)(?=[A-Z])")
quotedItems: re.Pattern[str] = re.compile(r'\s*"((?:[^"\\]|\\.)*)"\s*(?:,|$)')
quotedText: re.Pattern[str] = re.compile(r'"((?:[^"\\]|\\.)*)"', re.DOTALL)
# A CSS escape: a hex code point and one optional space, or any character itself.
cssEscape: re.Pattern[str] = re.compile(r"\\(?:([0-9a-fA-F]{1,6}) ?|(.))", re.DOTALL)
lineBreaks: str = "\n\u2028"
hexDigitsOrSpace: str = "0123456789abcdefABCDEF "


class CellFormatError(PybersError, ValueError):
    """A format's text form specifies no family or setting a format has."""


class CellControlError(PybersError, ValueError):
    """A control's text form specifies no control or setting a control has."""


def splitDeclarations(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Return a text form's leading name and each `name: value`, a quoted `;` kept."""
    parts, current, quoted, escaped = [], "", False, False
    for character in text:
        if character == ";" and not quoted:
            parts.append(current)
            current = ""
            continue
        current += character
        if escaped:
            escaped = False
        elif character == "\\":
            escaped = quoted
        elif character == '"':
            quoted = not quoted
    head, *declarations = [part.strip() for part in [*parts, current]]
    return head, [
        (name.strip(), value.strip())
        for name, _, value in (each.partition(":") for each in declarations)
    ]


def composeSettingRejection[ErrorType: PybersError](
    errorType: type[ErrorType], given: str, owner: str, settings: list[str]
) -> ErrorType:
    """Return the rejection of a setting a format or a control does not take."""
    if not settings:
        return errorType(composeRejection(
            repr(given), f"is not a setting of {owner}, which takes none", "Remove it"
        ))
    return composeChoiceRejection(errorType, given, f"a setting of {owner}", settings)


def formatSettingName(field: str) -> str:
    """Return a setting's field as the text form writes it, `fraction-digits`."""
    return camelBoundary.sub("-", field).lower()


def parseSettingName(text: str) -> str:
    """Return the field a text form's setting name specifies, `fractionDigits`."""
    head, *rest = text.split("-")
    return head + "".join(each.title() for each in rest)


# Each boolean as text, in the words CSS and JSON write a boolean with.
booleanTexts: frozendict[str, bool] = frozendict({"true": True, "false": False})


def formatBoolean(value: bool) -> str:
    """Return a boolean as text, `true` or `false`."""
    return next(text for text, each in booleanTexts.items() if each is value)


def formatQuoted(text: str) -> str:
    """Return text in quotes, escaped as CSS escapes a string.

    `"` and `\\` are escaped, and a line break is written as its CSS hex escape,
    `\\A` or `\\2028`, with a space after it when a hex digit follows, so the text
    stays on one line.
    """
    shown = []
    for position, each in enumerate(text):
        if each in '"\\':
            shown.append(f"\\{each}")
        elif each in lineBreaks:
            following = text[position + 1:position + 2]
            gap = " " if following and following in hexDigitsOrSpace else ""
            shown.append(f"\\{ord(each):X}{gap}")
        else:
            shown.append(each)
    return '"' + "".join(shown) + '"'


def parseQuoted(text: str) -> str | None:
    """Return the text one quoted string holds, or None where it is not one."""
    found = quotedText.fullmatch(text.strip())
    return None if found is None else parseEscapedText(found[1])


def parseEscapedText(text: str) -> str:
    """Return a quoted string's contents with every escape read.

    A CSS hex escape, such as `\\A`, is also read.
    """
    return cssEscape.sub(
        lambda found: chr(int(found[1], 16)) if found[1] else found[2], text
    )


def formatCellFormat(cellFormat: CellFormat | UNDETERMINED) -> str:
    """Return a format as its text form, `(automatic)` after one Automatic chose."""
    if cellFormat is UNDETERMINED:
        return "unknown"
    if isinstance(cellFormat, CellFormatAutomatic):
        return formatCellFormat(cellFormat.computed) + automaticSuffix
    declarations = [
        f"{formatSettingName(each.name)}: "
        f"{'none' if (setting := getattr(cellFormat, each.name)) is None else setting}"
        for each in dataclasses.fields(cellFormat) if each.compare
    ]
    return "; ".join([cellFormat.formatFamily.value, *declarations])


def parseCellFormatShown(text: str) -> CellFormatShown:
    """Return the shown format a text form specifies, rejecting what it cannot build."""
    family, declarations = splitDeclarations(text)
    member = next(
        (each for named, each in formatsByFamily.items() if named.value == family), None
    )
    if member is None:
        raise composeChoiceRejection(
            CellFormatError, family, "a format family",
            ["automatic", *(each.value for each in formatsByFamily)],
        )
    shown = member()
    if declarations:
        settings = [formatSettingName(each.name) for each in dataclasses.fields(shown)]
        raise composeSettingRejection(
            CellFormatError, declarations[0][0], family, settings
        )
    return shown


def parseCellFormat(text: str) -> CellFormat:
    """Return the format a text form specifies, `automatic` or a family and settings.

    A format Automatic chose, as `pybers show` prints it, reads back as that Automatic,
    and `unknown (automatic)` as one whose pick a save has yet to make.
    """
    form = text.strip()
    if form == CellFormatFamily.AUTOMATIC.value:
        return CellFormatAutomatic()
    if form.endswith(automaticSuffix):
        shown = form.removesuffix(automaticSuffix).strip()
        if shown == "unknown":
            return CellFormatAutomatic()
        return CellFormatAutomatic(parseCellFormatShown(shown))
    return parseCellFormatShown(form)


def formatControlSetting(setting: object) -> str:
    """Return one setting of a control as its text form writes it."""
    if isinstance(setting, bool):
        return formatBoolean(setting)
    if isinstance(setting, tuple):
        return ", ".join(formatQuoted(item) for item in setting)
    return str(setting)


def formatCellControl(control: CellControl) -> str:
    """Return a control as its text form, its type then each setting it holds."""
    declarations = [
        f"{formatSettingName(each.name)}: "
        f"{formatControlSetting(getattr(control, each.name))}"
        for each in dataclasses.fields(control) if each.compare
    ]
    return "; ".join([control.controlType.value, *declarations])


def parseControlSetting(where: str, declared: object, text: str) -> object:
    """Return one setting of a control read from its text, rejecting what it is not."""
    if declared is bool and text in booleanTexts:
        return booleanTexts[text]
    if declared is Decimal:
        try:
            return Decimal(text)
        except InvalidOperation as exc:
            raise CellControlError(composeRejection(
                repr(text), f"is not a number, and {where} takes one"
            )) from exc
    if typing.get_origin(declared) is tuple:
        items = quotedItems.findall(text)
        if "".join(quotedItems.split(text)[::2]).strip() == "" and items:
            return tuple(parseEscapedText(item) for item in items)
        raise CellControlError(composeRejection(
            repr(text), f"is not a list of quoted items, and {where} takes one",
            'Write it as `"Low", "High"`',
        ))
    kind = "true or false" if declared is bool else "a value"
    raise CellControlError(
        composeRejection(repr(text), f"is not {kind}, and {where} takes {kind}")
    )


def parseCellControl(text: str) -> CellControl | None:
    """Return the control a text form specifies, or None for `none`, no control."""
    name, declarations = splitDeclarations(text)
    if name == "none" and not declarations:
        return None
    member = next(
        (each for kind, each in controlsByType.items() if kind.value == name), None
    )
    if member is None:
        raise composeChoiceRejection(
            CellControlError, name, "a control",
            ["none", *(kind.value for kind in controlsByType)],
        )
    assert dataclasses.is_dataclass(member)
    hints = typing.get_type_hints(member)
    settings = {
        formatSettingName(each.name): each.name
        for each in dataclasses.fields(member) if each.compare
    }
    given: dict[str, object] = {}
    for setting, value in declarations:
        field = settings.get(setting)
        if field is None:
            raise composeSettingRejection(
                CellControlError, setting, name, list(settings)
            )
        given[field] = parseControlSetting(f"{name} {setting}", hints[field], value)
    missing = [setting for setting, field in settings.items() if field not in given]
    if missing:
        raise CellControlError(composeRejection(
            f"A {name} control", f"needs {formatChoiceList(missing)}",
            f"Write each as `{missing[0]}: value`",
        ))
    return cast(CellControl, member(**given))


__all__ = [
    "CellControlError", "CellFormatError", "formatCellControl", "formatCellFormat",
    "booleanTexts", "formatBoolean",
    "formatQuoted", "parseCellControl", "parseCellFormat", "parseQuoted",
    "parseSettingName",
]
