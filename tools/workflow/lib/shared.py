# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What more than one tooling script needs, implemented once.

Imported by every tool under `tools/`, including the job that posts
the readiness comment, which installs rich alone. Nothing here may need more than the
standard library and rich.
"""

import argparse
import re
from pathlib import Path

try:
    from rich_argparse import RichHelpFormatter
except ImportError:  # the readiness posting job installs rich alone
    RichHelpFormatter = argparse.HelpFormatter  # type: ignore[assignment,misc]

__all__ = ["RichHelpFormatter", "errorExitCode", "readTicketNumber", "repositoryRoot"]

repositoryRoot: Path = Path(__file__).resolve().parents[3]

# A command exits 2 when it could not ask its question, which a "no" answer never means.
errorExitCode: int = 2

ticketBranchPattern: re.Pattern[str] = re.compile(r"^[a-z]+/(\d+)-")


def readTicketNumber(branch: str) -> str:
    """Return the ticket number a `<type>/<N>-<title>` branch carries, or ''."""
    match = ticketBranchPattern.match(branch)
    return match.group(1) if match else ""
