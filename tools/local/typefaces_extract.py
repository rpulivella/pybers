#!/usr/bin/env python3
"""\
pybers font catalog

Read every font macOS installs, as pybers reads any font file, and report how the fonts
differ from the catalog committed at src/pybers/_generated/typefaces.py.

**Why macOS is the source.** A document opened on a Mac draws its text with a font that
Mac has, so the catalog lists every font macOS installs, and a script on a server with
none of them still names fonts every Mac carries. The catalog is read once on a Mac and
committed, because `pip install pybers` has no macOS to read. See docs/decisions.md.

**When to run it.** When a new major version of macOS ships, which the suite reports
on a Mac by failing `tests/test_typeface_catalog.py`. Nothing is written unless
--write is passed.

Usage:
    .venv/bin/python3 -m tools.local.typefaces_extract
    .venv/bin/python3 -m tools.local.typefaces_extract --write
    .venv/bin/python3 -m tools.local.typefaces_extract --write --preview

macOS only.

UPDATES
2026-12-01  Records macOS's bold trait for each font, and reports each static font
            whose bold bit disagrees, for PYB-268.
2026-11-24  Written for PYB-315.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/24"
__usage__ = ".venv/bin/python3 -m tools.local.typefaces_extract [options]"

import argparse
import platform
from pathlib import Path

from rich.console import Console
from rich.markup import escape

from tools.local.lib.typefacetable import formatModule, readCommitted, readSystemRows
from tools.workflow.lib.shared import RichHelpFormatter, repositoryRoot

console: Console = Console()

# Committed, so that naming a font never needs a local macOS.
generatedPath: Path = repositoryRoot / "src" / "pybers" / "_generated" / "typefaces.py"


def main() -> int:
    """Parse arguments, read the fonts, report the difference, and write when asked."""
    parser = argparse.ArgumentParser(
        description=(
            "Read every font macOS installs, and report how they differ from the "
            "committed catalog."
        ),
        formatter_class=RichHelpFormatter,
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help=f"write {generatedPath.relative_to(repositoryRoot)}",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="with --write, print what would be written and write nothing",
    )
    arguments = parser.parse_args()

    macOS = platform.mac_ver()[0]
    if not macOS:
        console.print("[red]The font catalog is read from macOS, and this is not.[/]")
        return 1
    rows, disagreeing = readSystemRows()
    console.print(f"macOS {macOS}: {len(rows)} fonts")
    console.print(
        f"Static fonts whose bold bit disagrees with macOS: {len(disagreeing)}"
    )
    for name in disagreeing:
        console.print(f"  {escape(name)}")
    committed = readCommitted(generatedPath)
    if committed is None:
        console.print(
            f"No catalog is committed at {generatedPath.relative_to(repositoryRoot)}."
        )
    else:
        added = sorted(set(rows) - set(committed))
        removed = sorted(set(committed) - set(rows))
        console.print(f"Added: {len(added)}, removed: {len(removed)}")
        for label, changed in (("+", added), ("-", removed)):
            for row in changed:
                console.print(f"  {label} {escape(repr(row))}")

    if not arguments.write:
        console.print(
            "\nRead-only run. Pass --write to update "
            f"{generatedPath.relative_to(repositoryRoot)}."
        )
        return 0

    source = formatModule(rows, macOS)
    if arguments.preview:
        console.print("\n[bold]Would write[/]")
        console.print(source, markup=False, highlight=False)
        return 0

    generatedPath.write_text(source)
    console.print(
        f"\n[green]Wrote[/] {escape(str(generatedPath.relative_to(repositoryRoot)))}, "
        f"{len(rows)} fonts."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
