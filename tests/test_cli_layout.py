# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A command's report sits in a one-column gutter, and each kind of text looks its role.

Only a section of a document takes the gutter's column, marked by `sectionMarker`.
"""

import click
import pytest
from click.testing import CliRunner
from rich.console import Console
from rich.style import Style
from rich.text import Text

from conftest import findDocumentPath
from pybers.cli._app import app
from pybers.cli._console import theme, themeStyles
from pybers.cli._help import formatHelp
from pybers.cli._report import (
    BadgeLevel,
    Gutter,
    formatBadge,
    formatFields,
    formatSegments,
    sectionMarker,
)

runner: CliRunner = CliRunner()
namesPath: str = str(findDocumentPath("105-named-styles-base"))


@pytest.mark.parametrize("arguments", [
    ["check", namesPath], ["check", "--names", namesPath], ["show", namesPath],
    ["show", namesPath, "Sheet 1::Table 1"], ["show", "typefaces", "Avenir Next"],
], ids=lambda arguments: " ".join(arguments[:2]))
def testEveryLineSitsInTheGutterOrOpensASection(arguments: list[str]) -> None:
    result = runner.invoke(app, arguments)
    assert result.exit_code == 0, result.output
    assert [
        line for line in result.stdout.splitlines()
        if line and not line.startswith((" ", sectionMarker))
    ] == []
    assert [line for line in result.stdout.splitlines() if line.isspace()] == []


@pytest.mark.parametrize(("arguments", "sections"), [
    (["check", namesPath], [
        "Sheets", "Paragraph styles: 27 (8 + 19 unlisted)", "Character styles: 9",
        "Fonts",
    ]),
    (["show", namesPath], ["Sheets", "Named styles"]),
    (["show", namesPath, "Sheet 1::Table 1"], ["Tables", "Named styles"]),
], ids=["check", "show", "show a part"])
def testOnlyASectionTakesTheMarker(arguments: list[str], sections: list[str]) -> None:
    lines = runner.invoke(app, arguments).stdout.splitlines()
    assert [
        line.removeprefix(sectionMarker)
        for line in lines if line.startswith(sectionMarker)
    ] == sections


def testAReportLineOnStderrSitsInTheGutter() -> None:
    result = runner.invoke(
        app, ["set", namesPath, "Sheet 1::Table 1::A1", "1", "--preview"]
    )
    assert result.exit_code == 0, result.output
    assert result.stderr.splitlines() == [" Nothing written: previewing only"]


def listHelpSpans(name: str) -> dict[str, str]:
    """Return each styled span of a command's help in color, by its text."""
    command = app.get_command(click.Context(app), name)
    assert command is not None
    context = click.Context(command, info_name=name, color=True)
    found: dict[str, str] = {}
    for line in formatHelp(command, context).renderables:
        if isinstance(line, Text):
            found |= {
                line.plain[span.start:span.end]: str(span.style) for span in line.spans
            }
    return found


def testAUsageLineSetsThePathApartFromWhatAPersonReplaces() -> None:
    spans = listHelpSpans("show")
    assert spans["show"] == "literal"
    assert spans["FILE"] == spans["[SELECTOR]"] == "placeholder"
    assert spans["Usage: "] == "heading"


@pytest.mark.parametrize("style", ["placeholder", "literal"])
def testAPlaceholderAndALiteralDifferWithoutColor(style: str) -> None:
    other = "literal" if style == "placeholder" else "placeholder"
    shown = Style.parse(themeStyles[style]).without_color
    assert shown != Style.parse(themeStyles[other]).without_color
    assert shown.bold or shown.italic


def testANoteStaysReadableAndAHeadingIsNeverUnderlined() -> None:
    assert not Style.parse(themeStyles["note"]).dim
    assert not Style.parse(themeStyles["heading"]).underline


longValue: str = (
    "Default; font-family: Avenir Next; font-weight: 400; font-variant: small-caps"
)


def renderFields(softWrap: bool) -> list[str]:
    """Return the lines a long indented field renders onto, 40 columns wide."""
    console = Console(width=40, force_terminal=True, color_system=None)
    console.soft_wrap = softWrap
    with console.capture() as captured:
        console.print(formatFields(4, ("Paragraph style", longValue)))
    return captured.get().splitlines()


def testAWrappedLineKeepsItsIndentOnEveryLine() -> None:
    lines = renderFields(softWrap=False)
    assert len(lines) > 1
    assert all(line.startswith("    ") and line[4] != " " for line in lines)


def testAWrappedLineEndsInNoSpace() -> None:
    assert [line for line in renderFields(softWrap=False) if line.endswith(" ")] == []


def testPipedOutputKeepsAnIndentedLineWhole() -> None:
    assert renderFields(softWrap=True) == [f"    Paragraph style: {longValue}"]


@pytest.mark.parametrize(
    "arguments", [["--help"], ["set", "--help"], ["show", "--help"]]
)
def testAHelpLineEndsInNoSpace(arguments: list[str]) -> None:
    result = runner.invoke(app, arguments, color=True)
    assert result.exit_code == 0
    plain = Text.from_ansi(result.stdout).plain
    assert [line for line in plain.splitlines() if line.endswith(" ")] == []


def renderBadgedLine(colored: bool) -> str:
    """Return a line ending in a badge, rendered in color or without it."""
    console = Console(
        width=80, force_terminal=colored, color_system="standard" if colored else None,
        theme=theme,
    )
    with console.capture() as captured:
        console.print(Gutter(formatSegments(
            0, "Paragraph style", "@paragraph-style::Default",
            badge=formatBadge("unlisted", BadgeLevel.WARNING),
        )))
    return captured.get()


def testABadgeWithoutColorIsSetInMarks() -> None:
    assert renderBadgedLine(colored=False) == (
        " Paragraph style: @paragraph-style::Default ‹UNLISTED›\n"
    )


def testABadgeInColorKeepsItsPadding() -> None:
    assert Text.from_ansi(renderBadgedLine(colored=True)).plain == (
        " Paragraph style: @paragraph-style::Default  UNLISTED \n"
    )
