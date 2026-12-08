#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Standards Check, the command line over `lib/standards.py`.

The checks, their scope and their history live in `tools/workflow/lib/standards.py`,
which the preflight and the tests import.

Usage:
    .venv/bin/python3 -m tools.workflow.standards_check
    .venv/bin/python3 -m tools.workflow.standards_check --all
    .venv/bin/python3 -m tools.workflow.standards_check docs/decisions.md
    .venv/bin/python3 -m tools.workflow.standards_check --text 'draft copy'
"""

__usage__ = (
    ".venv/bin/python3 -m tools.workflow.standards_check "
    "[--all | PATH ... | --text STRING]"
)

import argparse
import sys
from pathlib import Path

from tools.workflow.lib.standards import (
    Finding,
    checkExtensions,
    checkFile,
    console,
    listFiles,
    showFindings,
)


def main() -> int:
    """Parse the scope, run the checks, print the report."""
    parser = argparse.ArgumentParser(
        description="Lint prose and Python house style.",
        epilog="With no arguments, checks git-changed files.")
    parser.add_argument("paths", nargs="*", help="files or directories to check")
    parser.add_argument("--all", action="store_true", help="check the whole tree")
    parser.add_argument("--text", help="lint a raw string instead of files")
    parser.add_argument("--ext", choices=checkExtensions, default=".md",
                        help="which check set --text gets (default: .md)")
    arguments = parser.parse_args()

    findings: list[Finding] = []
    warnings: list[str] = []

    if arguments.text is not None:
        pseudo = Path(f"<text>{arguments.ext}")
        checkFile(pseudo, findings, text=arguments.text)
        return showFindings(findings, [pseudo], warnings)

    files = listFiles(arguments, warnings)
    if not files:
        console.print("[green]PASS[/], nothing in scope to check.")
        return 0
    for path in files:
        checkFile(path, findings)
    return showFindings(findings, files, warnings)


if __name__ == "__main__":
    sys.exit(main())
