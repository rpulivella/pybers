# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The installed pybers version, read from the package's metadata.

`pyproject.toml` states the version once, and installing pybers records it in the
package's metadata.
"""

from importlib import metadata

version = metadata.version("pybers")
