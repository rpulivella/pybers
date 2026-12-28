# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every error this library raises, rooted so that one `except` clause can be right.

`PybersError` is the base of all of them, which is the shape `requests`,
`sqlalchemy` and every PEP 249 database driver settled on: a caller wrapping
`pybers.open` in a `try` needs one name, and a library without one leaves them
catching `Exception` and swallowing their own bugs along with ours.

**Each error keeps the builtin base it already had**, so `ReferenceError` is still
a `ValueError` and `SelectionError` is still a `LookupError`. Adding a root rather
than replacing those is what keeps an existing `except ValueError` working, and it
is the same move `requests` makes so that its `JSONDecodeError` answers to both
names.

Only the two general ones live here, with the composers every message is built
by, one per shape `docs/message-design.md` defines. An error belonging to a feature
lives with that feature, because moving it here would put half of `formula` in a
file named for exceptions, and `pybers` re-exports them all so a caller sees one list.
"""

import difflib
from collections.abc import Sequence

nothingWritten: str = "Nothing was written"
nothingRead: str = "Nothing was read"
issuesAddress: str = "https://github.com/rpulivella/pybers/issues"
choicesListedMost: int = 5


class Message(str):
    """Text a composer built, the only text a `PybersError` accepts."""


def formatSentence(text: str) -> str:
    """Return one part of a message as a sentence, the one place a period is added.

    A part arriving with its own period is a composer misused, rejected so the period
    is never doubled.
    """
    if text.endswith("."):
        raise ValueError(f"A message part takes no period, and {text!r} has one.")
    return f"{text}."


def composeRejection(
    place: str, cause: str, fix: str | None = None, notDone: str | None = None
) -> Message:
    """Return a rejection: the place, its cause, any fix, then what was not done.

    The structure every rejection shares, so no author repeats it.
    """
    parts = [formatSentence(f"{place} {cause}")]
    parts += [formatSentence(part) for part in (fix, notDone) if part is not None]
    return Message(" ".join(parts))


def composeTogetherRejection(
    place: str, given: Sequence[str], reason: str, notDone: str | None = None
) -> Message:
    """Return the rejection of values that exclude each other, given in one call."""
    both = "both " if len(given) == 2 else ""
    return composeRejection(
        place, f"cannot provide {both}{formatChoiceList(given)} together, since "
        f"{reason}", "Provide only one", notDone,
    )


def composeUnsupportedRejection(
    place: str, state: str, action: str, notDone: str | None = None
) -> Message:
    """Return the rejection of an action pybers does not support on a kind of part.

    `state` says what the part is, `is a chart`, and `action` is a gerund, `Removing`.
    """
    return composeRejection(
        place, f"{state}. {action} one is not supported", notDone=notDone
    )


def composeWithheldRejection(rejection: Message, notDone: str) -> Message:
    """Return a rejection a value's check composed, closed by the work left undone.

    The one place a call that cannot word its own rejection adds what was not done.
    """
    return Message(f"{rejection} {formatSentence(notDone)}")


def composeSaveRejection(place: object, rejection: Message) -> Message:
    """Return the rejection of a value a save judged, its part stated first."""
    return Message(f"{formatSentence(f'`{place}` cannot be saved')} {rejection}")


def composeTextRejection(
    text: str, index: int, cause: str, fix: str | None = None
) -> Message:
    """Return the rejection of malformed text, its place the column counted from one."""
    return composeRejection(f"`{text}`, column {index + 1},", cause, fix)


def composeReadRejection(
    path: object, cause: str, fix: str | None = None
) -> Message:
    """Return the rejection of a file pybers cannot read as a Numbers document."""
    return composeRejection(str(path), cause, fix, nothingRead)


def composeFault(place: str, cause: str, notDone: str | None = None) -> Message:
    """Return a fault in pybers, a state it should never reach, asking for a report."""
    return composeRejection(place, cause, f"Report this at {issuesAddress}", notDone)


class PybersError(Exception):
    """Anything this library raises, and the one name a caller can always catch."""

    choices: tuple[str, ...] = ()
    # Whether the document holds the choices, rather than pybers.
    choicesInDocument: bool = False
    notDone: str | None = None

    def __init__(self, message: Message) -> None:
        if not isinstance(message, Message):
            raise TypeError(f"{type(self).__name__} takes a composed Message.")
        super().__init__(message)
        self.message = message


def composeChoiceRejection[ErrorType: PybersError](
    errorType: type[ErrorType],
    given: object,
    noun: str,
    choices: Sequence[str],
    notDone: str | None = None,
    inDocument: bool = False,
    listedAlways: bool = False,
) -> ErrorType:
    """Return the rejection of a value not among its choices, stating the closest.

    Where none is close and too many to list, the error carries its choices and what
    was not done, so a consumer can say where the choices are before that. Choices
    that no help lists are `listedAlways`.
    """
    shown = given if isinstance(given, str) else repr(given)
    closest = difflib.get_close_matches(str(given), choices, n=1)
    if closest:
        fix: str | None = f"The closest is {closest[0]}"
    elif listedAlways or len(choices) <= choicesListedMost:
        fix = f"The choices are {formatChoiceList(choices)}"
    else:
        fix = None
    error = errorType(composeRejection(repr(shown), f"is not {noun}", fix, notDone))
    if fix is None:
        error.choices = tuple(choices)
        error.notDone = notDone
        error.choicesInDocument = inDocument
    return error


def formatChoiceList(choices: Sequence[str]) -> str:
    """Return choices as prose, `a, b and c`."""
    if len(choices) == 1:
        return choices[0]
    return f"{', '.join(choices[:-1])} and {choices[-1]}"


class ReadError(PybersError, RuntimeError):
    """A `.numbers` document whose structure could not be walked."""


class WriteError(PybersError, RuntimeError):
    """A document that could not be written back to a package."""


__all__ = [
    "PybersError",
    "ReadError",
    "WriteError",
    "composeChoiceRejection",
    "composeRejection",
    "composeTogetherRejection",
    "composeUnsupportedRejection",
    "nothingRead",
    "nothingWritten",
]
