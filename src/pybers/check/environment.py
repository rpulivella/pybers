# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The versions a bug report needs: pybers, Python, protobuf and the system.

Each is read from the running Python, never by searching the computer.
"""

import platform
from importlib import metadata

import pybers

from ..absence import UNDETERMINED
from .report import CheckEnvironment


def findPybersVersion() -> str | UNDETERMINED:
    """Return the installed pybers version, UNDETERMINED when it runs uninstalled."""
    try:
        return pybers.__version__
    except metadata.PackageNotFoundError:
        return UNDETERMINED


def readCheckEnvironment() -> CheckEnvironment:
    """Return what pybers is running on."""
    return CheckEnvironment(
        pybersVersion=findPybersVersion(),
        pythonVersion=platform.python_version(),
        protobufVersion=metadata.version("protobuf"),
        operatingSystem=platform.platform(),
    )


__all__ = ["readCheckEnvironment"]
