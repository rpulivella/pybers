# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`themeStyles` is the one theme, and the design's colors and the logo's caret agree.
"""

import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from pybers.cli._console import themeStyles

repositoryRoot: Path = Path(__file__).resolve().parent.parent
designPath: Path = repositoryRoot / "docs" / "cli-design.md"
logoPath: Path = repositoryRoot / "docs" / "logo" / "pybers-logo-dark.svg"
tableRow: re.Pattern[str] = re.compile(r"^\| `([^`]+)` \| `([^`]+)` \|")


def readDesignStyles() -> dict[str, str]:
    """Return each style and its Rich style, as the design's color table lists them."""
    lines = designPath.read_text().splitlines()
    start = lines.index("| Style | Rich style | Meaning | Example |") + 2
    rows = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        rows.append(line)
    return {
        found.group(1): found.group(2)
        for found in map(tableRow.match, rows) if found is not None
    }


def readLogoCaretColor() -> str:
    """Return the caret's fill in the dark logo, the one a terminal draws."""
    caret = next(
        element for element in ElementTree.parse(logoPath).iter()
        if element.get("id") == "caret-bar"
    )
    return caret.get("fill", "").lower()


def testTheDesignsColorTableIsTheTheme() -> None:
    assert readDesignStyles() == dict(themeStyles)


def testTheLogosCaretIsTheDarkLogosOrange() -> None:
    assert themeStyles["logo.caret"].split()[-1] == readLogoCaretColor()
