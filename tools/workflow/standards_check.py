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
    .venv/bin/python3 -m tools.workflow.standards_check --stamp

`--stamp` records that both passes of `/standards` read exactly the staged changes, and
`--commit-gate`, the hook `.claude/settings.json` runs before a command, blocks a
`git commit` of staged changes no stamp covers.
"""

__usage__ = (
    ".venv/bin/python3 -m tools.workflow.standards_check "
    "[--all | PATH ... | --text STRING]"
)

import argparse
import hashlib
import json
import re
import subprocess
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

# A commit however Git's own options precede it, such as `git -C path commit`.
commitPattern: re.Pattern[str] = re.compile(
    r"\bgit\s+(?:-{1,2}[\w.=/-]+\s+(?:[^\s-]\S*\s+)?)*commit\b(?P<options>[^|;&\n]*)"
)
stagingPattern: re.Pattern[str] = re.compile(r"\bgit\s+(?:add|rm|mv|stage)\b")
# The option that stages as it commits, read before any message begins.
commitAllPattern: re.Pattern[str] = re.compile(
    r"^(?:\s+-{1,2}[\w-]+)*?\s+(?:--all\b|-(?!-)[a-zA-Z]*a)"
)
# Claude Code reads exit status 2 from a PreToolUse hook as a block.
blockingExitCode: int = 2


def runGit(*arguments: str) -> bytes:
    """Return the output of a read-only Git command."""
    return subprocess.run(["git", *arguments], capture_output=True, check=True).stdout


def findStampPath(digest: str) -> Path:
    """Return where a stamp is kept, in Git's folder, never committed, per worktree."""
    return Path(
        runGit("rev-parse", "--git-path", "standards-stamps").decode().strip()
    ) / digest


def findStagedDigest() -> str | None:
    """Return the digest of the staged changes, or None when nothing is staged."""
    staged = runGit("diff", "--cached", "--binary")
    return hashlib.sha256(staged).hexdigest() if staged else None


def writeStamp() -> int:
    """Record that both passes of `/standards` read the staged changes."""
    digest = findStagedDigest()
    if digest is None:
        console.print("[red]FAIL[/], nothing is staged, so there is nothing to stamp.")
        return 1
    stamp = findStampPath(digest)
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.touch()
    console.print(f"[green]STAMPED[/] the staged changes, {digest[:12]}.")
    return 0


def findCommitBlock(command: str) -> str | None:
    """Return why a command may not commit, or None when a stamp covers its commit."""
    commit = commitPattern.search(command)
    if commit is None:
        return None
    if stagingPattern.search(command) or commitAllPattern.search(commit["options"]):
        return (
            "Stage the files in a command of their own, run /standards on the staged "
            "changes, then commit."
        )
    digest = findStagedDigest()
    if digest is None or findStampPath(digest).exists():
        return None
    return (
        "The staged changes have not passed /standards. Run both passes on them, then "
        "`.venv/bin/python3 -m tools.workflow.standards_check --stamp`."
    )


def runCommitGate() -> int:
    """Block a commit `/standards` has not stamped, or a command it cannot read."""
    try:
        reason = findCommitBlock(
            str(json.load(sys.stdin)["tool_input"].get("command", ""))
        )
    except (
        ValueError, KeyError, TypeError, AttributeError, OSError,
        subprocess.CalledProcessError,
    ) as exc:
        reason = (
            f"The commit gate could not read the command. {type(exc).__name__}: {exc}"
        )
    if reason is None:
        return 0
    sys.stderr.write(reason + "\n")
    return blockingExitCode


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
    parser.add_argument("--stamp", action="store_true",
                        help="record that /standards read the staged changes")
    parser.add_argument("--commit-gate", dest="commitGate", action="store_true",
                        help="block a git commit no stamp covers, as a hook")
    arguments = parser.parse_args()
    if arguments.stamp:
        return writeStamp()
    if arguments.commitGate:
        return runCommitGate()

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
