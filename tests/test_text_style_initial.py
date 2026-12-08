# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A text style's font, text color and line height set explicitly to none, as `INITIAL`.
"""

from pathlib import Path

import pytest
from google.protobuf.message import Message
from test_cli_named_styles import runPybers

import pybers
from pybers import INITIAL, CharacterStyle, ParagraphStyle, formatTextStyle
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers.style._read import readLineHeight, readTextStyle
from pybers.style._write import applyParagraphStyle, applyTextStyle
from pybers.style.typography import updateTextStyle
from pybers.style.typographytext import parseParagraphStyle


def findNoName(identifier: int) -> None:
    """Return no style name, since these archives reference none."""
    return None


def findNoIdentifier(kind: type[Message], name: str) -> None:
    """Return no style identifier, since these archives reference none."""
    return None


def testStoredNoneReadsAsInitialForFontAndColor() -> None:
    archive = tswp.CharacterStylePropertiesArchive(
        font_name_null=True, font_color_null=True, tsd_fill_null=True
    )
    style = readTextStyle(archive, findNoName, CharacterStyle)
    assert style.font is INITIAL and style.textColor is INITIAL
    assert not style.archiveFields


def testStoredNoneReadsAsInitialForLineHeight() -> None:
    paragraph = tswp.ParagraphStylePropertiesArchive(line_spacing_null=True)
    assert readLineHeight(paragraph) is INITIAL


def testInitialWritesEachNoneAndClearsTheValue() -> None:
    archive = tswp.CharacterStylePropertiesArchive(font_name="FiraSans-Regular")
    black = CharacterStyle(textColor=pybers.Color.black)
    applyTextStyle(black, archive, findNoIdentifier)
    applyTextStyle(
        CharacterStyle(font=INITIAL, textColor=INITIAL), archive, findNoIdentifier
    )
    assert not archive.HasField("font_name") and not archive.HasField("font_color")
    assert archive.font_name_null and archive.font_color_null and archive.tsd_fill_null


def testValueWrittenOverInitialClearsTheNone() -> None:
    archive = tswp.CharacterStylePropertiesArchive(font_name_null=True)
    applyTextStyle(CharacterStyle(font="FiraSans-Regular"), archive, findNoIdentifier)
    assert archive.font_name == "FiraSans-Regular"
    assert not archive.HasField("font_name_null")


def testLineHeightInitialWritesItsNone() -> None:
    paragraph = tswp.ParagraphStylePropertiesArchive()
    paragraph.line_spacing.amount = 2
    applyParagraphStyle(ParagraphStyle(lineHeight=INITIAL), paragraph, findNoIdentifier)
    assert not paragraph.HasField("line_spacing") and paragraph.line_spacing_null


@pytest.mark.parametrize("text", [
    "font: initial", "text-color: initial", "line-height: initial",
])
def testInitialPrintsAndReadsBack(text: str) -> None:
    assert formatTextStyle(parseParagraphStyle(text)) == [text]


@pytest.mark.parametrize(("stated", "named"), [
    (ParagraphStyle(font=INITIAL), "font"),
    (ParagraphStyle(textColor=INITIAL), "text-color"),
    (ParagraphStyle(lineHeight=INITIAL), "line-height"),
])
def testStatingNoneIsRejectedAndNothingChanges(
    stated: ParagraphStyle, named: str
) -> None:
    document = pybers.create("en_US")
    before = document.styles
    with pytest.raises(pybers.WriteError, match=f"The {named} initial"):
        document.paragraphStyleAdd("Cleared", stated, source="pybers-base")
    assert document.styles == before


def testCommandStatingNoneWritesNothing(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheets[0].tableAdd("T", rows=1, cols=1)
    document.cellSet("Sheet 1::T::A1", "Lorem")
    path = tmp_path / "cleared.numbers"
    document.save(path)
    before = path.read_bytes()
    result = runPybers(
        "update", path, "Sheet 1::T::A1", "--paragraph-style", "text-color: initial"
    )
    assert result.exit_code == 1 and "text-color initial" in result.stderr
    assert path.read_bytes() == before


def testNoneNumbersMadeIsCarriedThroughAnUnrelatedUpdate() -> None:
    carried = ParagraphStyle(font=INITIAL, textColor=INITIAL)
    updated = updateTextStyle(carried, ParagraphStyle(fontSize=12))
    assert (updated.font, updated.textColor) == (INITIAL, INITIAL)
