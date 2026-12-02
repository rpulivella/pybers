# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The preflight's gates, each reporting how long it took.
"""

import pytest

from tools.workflow import preflight


def testEveryGateIsTimedEvenWhenItCannotRun(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> preflight.GateResult:
        raise preflight.PreflightError("no binary")

    monkeypatch.setitem(preflight.gates, "ruff", refuse)
    result = preflight.runGates(["ruff"])[0]
    assert not result.passed
    assert result.seconds >= 0
