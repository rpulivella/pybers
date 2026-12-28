# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Each composer builds its shape of message in the order `docs/message-design.md` sets.
"""

from pathlib import Path

import pytest

import pybers
from pybers import errors


def testARejectionReadsPlaceCauseFixThenWhatWasNotDone() -> None:
    message = pybers.composeRejection(
        "Sheet 1::Table 1::B4",
        "holds a formula. A value written there would discard it",
        "Clear the formula first",
        errors.nothingWritten,
    )
    assert message == (
        "Sheet 1::Table 1::B4 holds a formula. A value written there would discard "
        "it. Clear the formula first. Nothing was written."
    )


def testARejectionWithNoFixAndNothingWithheldEndsAtItsCause() -> None:
    assert pybers.composeRejection("'x'", "is not a color") == "'x' is not a color."


def testARejectionLeavesOutAMissingFixAndKeepsWhatWasNotDone() -> None:
    message = pybers.composeRejection(
        "B4", "is outside Table 1", None, errors.nothingWritten
    )
    assert message == "B4 is outside Table 1. Nothing was written."


@pytest.mark.parametrize("part", ["cause", "fix", "notDone"])
def testAPartArrivingWithItsOwnPeriodIsRejected(part: str) -> None:
    parts = {"cause": "is wrong", "fix": "Fix it", "notDone": errors.nothingWritten}
    parts[part] += "."
    with pytest.raises(ValueError, match="takes no period"):
        pybers.composeRejection("B4", parts["cause"], parts["fix"], parts["notDone"])


def testMalformedTextNamesItsColumnCountedFromOne() -> None:
    message = errors.composeTextRejection(
        "Budget::Q3::B0", 12, "is not an address, since rows count from one",
        "Write it as `B1`",
    )
    assert message == (
        "`Budget::Q3::B0`, column 13, is not an address, since rows count from one. "
        "Write it as `B1`."
    )


def testAnUnreadableDocumentNamesItsFileAndThatNothingWasRead() -> None:
    message = errors.composeReadRejection(
        Path("/tmp/budget.numbers"), "is not a zip archive",
    )
    assert message == "/tmp/budget.numbers is not a zip archive. Nothing was read."


def testAFaultAsksForAReportAtTheIssuesAddress() -> None:
    message = errors.composeFault(
        "Sheet 1::Table 1", "holds a formula key past the end of its cell record",
        errors.nothingWritten,
    )
    assert message == (
        "Sheet 1::Table 1 holds a formula key past the end of its cell record. Report "
        f"this at {errors.issuesAddress}. Nothing was written."
    )


def testARejectedChoiceNamesTheClosestChoice() -> None:
    error = pybers.composeChoiceRejection(
        pybers.PybersError, "outr", "a border position", ["outer", "between", "all"],
        errors.nothingWritten,
    )
    assert str(error) == (
        "'outr' is not a border position. The closest is outer. Nothing was written."
    )
    assert error.choices == ()


def testARejectedChoiceListsFiveChoicesOrFewerWhenNoneIsClose() -> None:
    error = pybers.composeChoiceRejection(
        pybers.PybersError, "zzz", "a border style", ["solid", "dashed", "dotted"],
    )
    assert str(error) == (
        "'zzz' is not a border style. The choices are solid, dashed and dotted."
    )


def testARejectedChoiceCarriesMoreThanFiveChoicesItCannotName() -> None:
    choices = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot"]
    error = pybers.composeChoiceRejection(
        pybers.PybersError, "zzz", "a letter", choices
    )
    assert str(error) == "'zzz' is not a letter."
    assert error.choices == tuple(choices)


def testAnErrorRejectsTextNoComposerBuilt() -> None:
    with pytest.raises(TypeError, match="takes a composed Message"):
        pybers.WriteError("B4 holds a formula.")  # type: ignore[arg-type]


def testAnErrorKeepsTheMessageItsComposerBuilt() -> None:
    message = pybers.composeRejection("B4", "holds a formula")
    assert pybers.WriteError(message).message is message


def testASaveRejectionStatesItsPartFirst() -> None:
    inner = pybers.composeRejection("A width", "cannot be negative")
    assert errors.composeSaveRejection("Sheet 1::#5", inner) == (
        "`Sheet 1::#5` cannot be saved. A width cannot be negative."
    )


def testARejectedChoiceIsTheErrorTypeAsked() -> None:
    error = pybers.composeChoiceRejection(pybers.WriteError, "zzz", "a letter", ["a"])
    assert isinstance(error, pybers.WriteError)


def testValuesThatExcludeEachOtherReadAlikeHoweverMany() -> None:
    two, three = (
        errors.composeTogetherRejection("B4", given, "each sets the same axis")
        for given in (
            ["`left`", "`left-edge`"], ["`left`", "`left-edge`", "`center-x`"]
        )
    )
    assert two == (
        "B4 cannot provide both `left` and `left-edge` together, since each sets the "
        "same axis. Provide only one."
    )
    assert three.startswith("B4 cannot provide `left`, `left-edge` and `center-x`")


def testAnUnsupportedActionSaysWhatThePartIsThenWhatIsNotSupported() -> None:
    assert errors.composeUnsupportedRejection(
        "Sheet 1::#5", "is a chart", "Removing", errors.nothingWritten
    ) == (
        "Sheet 1::#5 is a chart. Removing one is not supported. Nothing was written."
    )
