# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The two consoles every command prints through, and the theme naming each style by role.

`console` carries results on stdout and `statusConsole` carries spinners, progress
and rejections on stderr, so a piped or pasted result never holds a spinner frame.
Lines are soft-wrapped, so a pasted report keeps each fact on one line, and a tree
draws two-column guides rather than Rich's four. See `docs/cli-design.md`.
"""

from collections.abc import Generator
from contextlib import contextmanager

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskID, TextColumn
from rich.status import Status
from rich.theme import Theme
from rich.tree import Tree

import pybers

themeStyles: frozendict[str, str] = frozendict({
    "heading": "bold",
    "literal": "bold cyan",
    "placeholder": "italic yellow",
    "label": "dim",
    "value": "bold",
    "reference": "cyan",
    "note": "italic",
    "success": "green",
    "failure": "red",
    "warning": "yellow",
    "badge.info": "bold black on cyan",
    "badge.success": "bold black on green",
    "badge.warning": "bold black on yellow",
    "badge.failure": "bold white on red",
    "logo.grid": "dim",
    "logo.mark": "bold",
    "logo.caret": "bold #ee9e10",
    "logo.name": "bold",
})
theme: Theme = Theme(themeStyles)



def buildConsole(stderr: bool) -> Console:
    """Return a console that wraps a long line at a space, only in a terminal.

    Piped output is never wrapped, so a pasted report or JSON document keeps each
    line intact.
    """
    output = Console(theme=theme, highlight=False, stderr=stderr)
    output.soft_wrap = not output.is_terminal
    return output


console: Console = buildConsole(stderr=False)
statusConsole: Console = buildConsole(stderr=True)


def isColored(output: Console) -> bool:
    """Report whether a console shows color, so a style can mark text by itself."""
    return output.is_terminal and not output.no_color and (
        output.color_system is not None
    )


class TreeCompact(Tree):
    """A Rich tree whose guides are two columns wide rather than four."""

    ASCII_GUIDES = ("  ", "| ", "+ ", "` ")
    # Rich picks the second and third sets for bold and double-underlined guides.
    TREE_GUIDES = [
        ("  ", "│ ", "├ ", "└ "),
        ("  ", "┃ ", "┣ ", "┗ "),
        ("  ", "║ ", "╠ ", "╚ "),
    ]


# One column wide, so a spinner fits the gutter where a section's marker sits.
spinnerName: str = "dots3"


class ProgressDisplay:
    """The one display a call's progress shows on stderr, a spinner or a bar.

    Rich runs one live display per console, so a step of a known total stops the
    spinner before its bar starts, and the reverse.
    """

    def __init__(self) -> None:
        self.status: Status | None = None
        self.progress: Progress | None = None
        self.task: TaskID | None = None

    def __call__(self, step: pybers.ProgressStep) -> None:
        if step.total is None:
            self.progressClose()
            if self.status is None:
                self.status = statusConsole.status(
                    step.message, spinner=spinnerName, spinner_style="value"
                )
                self.status.start()
            self.status.update(step.message)
            return
        self.statusClose()
        if self.progress is None:
            self.progress = Progress(
                SpinnerColumn(spinnerName, style="value"),
                TextColumn("{task.description}"),
                BarColumn(
                    bar_width=24, style="label", complete_style="value",
                    finished_style="value", pulse_style="value",
                ),
                TextColumn("{task.completed}/{task.total}", style="value"),
                console=statusConsole,
                transient=True,
                # Rich ends a bar with a newline where nothing was drawn.
                disable=not statusConsole.is_interactive,
            )
            self.progress.start()
        if self.task is None:
            self.task = self.progress.add_task(step.message, total=step.total)
        elif self.progress.tasks[0].description != step.message:
            # A new count restarts the bar.
            self.progress.reset(self.task, total=step.total, description=step.message)
        self.progress.update(self.task, completed=step.completed, total=step.total)

    def statusClose(self) -> None:
        """Stop the spinner, if one shows, leaving nothing behind."""
        if self.status is not None:
            self.status.stop()
            self.status = None

    def progressClose(self) -> None:
        """Stop the bar, if one shows, leaving nothing behind."""
        if self.progress is not None:
            self.progress.stop()
            self.progress, self.task = None, None


@contextmanager
def showProgress() -> Generator[ProgressDisplay]:
    """Show each step a call reports while it runs, and nothing once it finishes."""
    display = ProgressDisplay()
    try:
        yield display
    finally:
        display.statusClose()
        display.progressClose()


__all__ = [
    "ProgressDisplay", "TreeCompact", "console", "showProgress", "statusConsole",
    "theme", "themeStyles",
]
