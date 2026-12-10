# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A slice of a cell's text: its text form, its ends, and its UTF-16 counts."""

import pytest

import pybers
from pybers.richtext import resolveTextSlice
from pybers.richtext._units import toCharacterOffset, toCodeUnitOffset

astralText: str = "AB\U00020b9fCD"


@pytest.mark.parametrize(("text", "expected"), [
    ("3:7", slice(3, 7)), (":7", slice(None, 7)), ("3:", slice(3, None)),
    (":", slice(None, None)), ("-2:", slice(-2, None)), (" 0:1 ", slice(0, 1)),
])
def testATextSliceReadsAsPythonWritesOne(text: str, expected: slice) -> None:
    assert pybers.parseTextSlice(text) == expected


@pytest.mark.parametrize("text", ["3", "3:7:1", "a:b", "", "3-7"])
def testMalformedTextSliceIsRejected(text: str) -> None:
    with pytest.raises(pybers.RichTextError, match="is not a start and an end"):
        pybers.parseTextSlice(text)


@pytest.mark.parametrize("textSlice", [slice(3, 7), slice(None, 7), slice(-2, None)])
def testATextSliceFormatsAsItParses(textSlice: slice) -> None:
    assert pybers.parseTextSlice(pybers.formatTextSlice(textSlice)) == textSlice


@pytest.mark.parametrize(("textSlice", "expected"), [
    (slice(1, 3), (1, 3)), (slice(None, None), (0, 5)), (slice(-2, None), (3, 5)),
    (slice(2, 3), (2, 3)),
])
def testASliceResolvesToPythonCharacters(
    textSlice: slice, expected: tuple[int, int]
) -> None:
    assert resolveTextSlice(textSlice, astralText) == expected


@pytest.mark.parametrize("textSlice", [slice(0, 6), slice(-6, None), slice(4, 9)])
def testASliceReachingOutsideTheTextIsRejected(textSlice: slice) -> None:
    with pytest.raises(pybers.RichTextError, match="reaches outside"):
        resolveTextSlice(textSlice, astralText)


@pytest.mark.parametrize("textSlice", [slice(2, 2), slice(3, 1)])
def testASliceSelectingNoCharacterIsRejected(textSlice: slice) -> None:
    with pytest.raises(pybers.RichTextError, match="selects no characters"):
        resolveTextSlice(textSlice, astralText)


def testASliceThatStepsIsRejected() -> None:
    with pytest.raises(pybers.RichTextError, match="steps over"):
        resolveTextSlice(slice(0, 4, 2), astralText)


@pytest.mark.parametrize("end", [True, 1.5, "1"])
def testASliceEndThatIsNotAnIntIsRejected(end: object) -> None:
    with pytest.raises(pybers.RichTextError, match="not an int"):
        resolveTextSlice(slice(end, None), astralText)


def testAnAstralCharacterTakesTwoCodeUnits() -> None:
    assert [toCodeUnitOffset(astralText, each) for each in range(6)] == [
        0, 1, 2, 4, 5, 6
    ]


def testCodeUnitsConvertBackToCharacters() -> None:
    assert [toCharacterOffset(astralText, each) for each in (0, 1, 2, 4, 5, 6)] == [
        0, 1, 2, 3, 4, 5
    ]


def testACodeUnitInsideASurrogatePairIsRejected() -> None:
    with pytest.raises(pybers.RichTextError, match="surrogate pair"):
        toCharacterOffset(astralText, 3)


def testACodeUnitBeyondTheTextIsRejected() -> None:
    with pytest.raises(pybers.RichTextError, match="beyond the text"):
        toCharacterOffset(astralText, 7)
