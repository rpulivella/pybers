# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Help shows a span quoted in backticks as a literal, without the backticks only in color.
"""

import click

from conftest import renderPlain
from pybers.cli._app import app
from pybers.cli._help import formatHelp, formatHelpText


def testColoredHelpDropsTheBackticksAndStylesTheSpan() -> None:
    shown = formatHelpText("Give `fonts` or a file.", colored=True)
    assert shown.plain == "Give fonts or a file."
    assert [(span.start, span.end, span.style) for span in shown.spans] == [
        (5, 10, "literal"),
    ]


def testPlainTextKeepsTheBackticks() -> None:
    assert formatHelpText("Give `fonts` or a file.", colored=False).plain == (
        "Give `fonts` or a file."
    )


def renderShowHelp(color: bool) -> str:
    """Return `pybers show --help` as plain text, rendered in color or not."""
    show = app.get_command(click.Context(app), "show")
    assert show is not None
    shown = formatHelp(show, click.Context(show, info_name="show", color=color))
    return renderPlain(shown)


def testHelpInColorShowsNoBacktick() -> None:
    assert "`" not in renderShowHelp(color=True)


def testPlainHelpKeepsTheBackticks() -> None:
    assert "`typefaces`" in renderShowHelp(color=False)
