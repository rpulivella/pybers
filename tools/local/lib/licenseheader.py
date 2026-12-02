# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The license lines every generated module opens with, as every pybers file does.
"""

import datetime
import re
from pathlib import Path


def composeLicenseHeader(destination: Path) -> str:
    """Return the two license lines for a module written to destination.

    The year is when the file was first written, so a committed module keeps its own.
    """
    year = datetime.date.today().year
    if destination.is_file():
        stated = re.search(r"^# Copyright (\d{4}) ", destination.read_text(), re.M)
        if stated:
            year = int(stated.group(1))
    return (
        f"# SPDX-License-Identifier: Apache-2.0\n"
        f"# Copyright {year} Richard P Ulivella\n"
    )


__all__ = ["composeLicenseHeader"]
