#!/usr/bin/env python3
"""\
pybers' type hints reach a script author's own type checker, through `py.typed`.

Without the marker a script's mypy treats every pybers name as `Any`, so a hint holds
inside this repository and checks nothing for anyone using it.

UPDATES
2026-11-28  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/28"

import os
from pathlib import Path

from mypy import api

import pybers


def checkScript(directory: Path, source: str) -> tuple[int, str]:
    """Return mypy's exit status and report for a script outside this repository."""
    (directory / "script.py").write_text(source)
    previous = Path.cwd()
    os.chdir(directory)
    try:
        report, _, status = api.run([
            "--strict", "--no-incremental", "--cache-dir", str(directory / "cache"),
            "script.py",
        ])
    finally:
        os.chdir(previous)
    return status, report


def testLibraryShipsTheTypedMarker() -> None:
    assert (Path(pybers.__file__).parent / "py.typed").is_file()


def testScriptGivingACharacterStyleAParagraphPropertyFailsItsTypeCheck(
    tmp_path: Path,
) -> None:
    status, report = checkScript(tmp_path, (
        "import pybers\n"
        "pybers.CharacterStyle(textAlign=pybers.TextAlign.CENTER)\n"
    ))
    assert status == 1
    assert 'Unexpected keyword argument "textAlign" for "CharacterStyle"' in report


def testScriptGivingAParagraphStyleItsPropertyPassesItsTypeCheck(
    tmp_path: Path,
) -> None:
    status, report = checkScript(tmp_path, (
        "import pybers\n"
        "pybers.ParagraphStyle(textAlign=pybers.TextAlign.CENTER)\n"
    ))
    assert status == 0, report
