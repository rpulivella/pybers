# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Setting a board Status reads it back.

GitHub answers a mutation without errors even when the board ends up holding something
else.
"""

from typing import Any

import pytest

from tools.workflow.lib import github

coordinates = github.BoardCoordinates(
    "PVT_synthetic", "PVTSSF_synthetic", {"Todo": "todo", "In Progress": "progress"},
)


def applyReadBack(monkeypatch: pytest.MonkeyPatch, boardReads: str) -> None:
    """Answer the mutation with nothing and the read-back with `boardReads`."""
    def requestStandIn(
        token: str, query: str, variables: dict[str, Any]
    ) -> dict[str, Any]:
        if "mutation" in query:
            return {}
        return {"node": {"fieldValueByName": {"name": boardReads}}}
    monkeypatch.setattr(github, "requestGraphql", requestStandIn)


def testStatusThatLandedPasses(monkeypatch: pytest.MonkeyPatch) -> None:
    applyReadBack(monkeypatch, "In Progress")
    github.setBoardStatus(
        "synthetic-token", coordinates, "PVTI_synthetic", "In Progress"
    )


def testStatusTheBoardDoesNotHoldFailsLoudly(monkeypatch: pytest.MonkeyPatch) -> None:
    applyReadBack(monkeypatch, "Todo")
    with pytest.raises(RuntimeError, match="reads 'Todo'"):
        github.setBoardStatus(
            "synthetic-token", coordinates, "PVTI_synthetic", "In Progress"
        )
