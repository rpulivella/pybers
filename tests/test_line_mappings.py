# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A line map counted from zero and one counted from one are types mypy keeps apart.

Both answer where a line lands after an edit, and one passed where the other belongs
lands every formula, merge or tile a line away with nothing raised, so the stored
map's methods carry names of their own and mypy rejects the swap.
"""

import re
from pathlib import Path

import mypy.api
import pytest

import pybers

swappedMappings: str = """\
from pybers._engine.remapping import StoredLineMapping
from pybers.addressing.lines import LineMapping, LinesUnchanged
from pybers.table._lines import LineMap


def takeModel(lines: LineMapping) -> None:
    pass


def takeStored(lines: StoredLineMapping) -> None:
    pass


takeModel(LinesUnchanged())
takeStored(LineMap(lines=(0,), count=1))
takeModel(LineMap(lines=(0,), count=1))
takeStored(LinesUnchanged())
"""


def testMypyRejectsEachLineMapWhereTheOtherBelongs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MYPYPATH", str(Path(pybers.__file__).resolve().parent.parent))
    source = tmp_path / "swapped.py"
    source.write_text(swappedMappings)
    report, _, _ = mypy.api.run(
        ["--strict", "--no-incremental", "--cache-dir", str(tmp_path), str(source)]
    )
    rejected = re.findall(r"swapped\.py:(\d+): error: Argument 1 to", report)
    assert rejected == ["16", "17"], report
