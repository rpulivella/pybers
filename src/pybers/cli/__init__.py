# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The `pybers` command, a front end reaching the library through `import pybers`.

Each command is a module here, registered in `_app`, and a command that gains
subcommands becomes a package of its own. Click and Rich come from the `cli` extra,
so `main` says how to install them rather than failing with a traceback.
"""

import sys


def main() -> None:
    """Run the `pybers` command."""
    try:
        from pybers.cli._app import app
    except ModuleNotFoundError as exc:
        if exc.name not in ("click", "rich"):
            raise
        sys.exit(
            "The pybers command needs Click and Rich. Install them with: "
            "pip install 'pybers[cli]'"
        )
    app(prog_name="pybers")


__all__ = ["main"]
