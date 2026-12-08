# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Restarting a pull request's canceled or failed workflow runs, and nothing else.

GitHub is stood in for at the API boundary, and the restarts recorded.
"""

import importlib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tools.workflow.lib import pull_request as pullRequest

repositoryRoot: Path = Path(__file__).resolve().parent.parent

def readPrScript() -> ModuleType:
    """Return the pull request tool, imported the way its own tests import it."""
    return importlib.import_module("tools.workflow.pr")


def buildRun(
    runId: int, name: str, conclusion: str | None, created: str
) -> dict[str, Any]:
    """Return a workflow run as GitHub's API describes one."""
    return {"id": runId, "name": name, "conclusion": conclusion, "created_at": created}


def runRerunCommand(
    monkeypatch: pytest.MonkeyPatch, runs: list[dict[str, Any]], *extra: str,
    failure: Exception | None = None,
) -> tuple[int, list[int]]:
    """Re-run a pull request's runs with GitHub stood in for, returning the restarts."""
    pr = readPrScript()
    restarted: list[int] = []

    def runStandIn(token: str, runId: int) -> None:
        if failure is not None:
            raise failure
        restarted.append(runId)

    monkeypatch.setattr(pr.github, "resolveToken", lambda: "token")
    monkeypatch.setattr(
        pr, "readPullRequest",
        lambda token, number: pullRequest.PullRequestSummary(
            number=167, title="", url="", state="open", isDraft=False, head="",
            headRepository="", headSha="a" * 40, base="develop", nodeId="",
            author="",
        ),
    )
    monkeypatch.setattr(
        pr.github, "requestJson",
        lambda url, token, **options: {"workflow_runs": runs},
    )
    monkeypatch.setattr(pr, "runWorkflowRun", runStandIn)
    arguments = pr.buildParser().parse_args(["rerun", "167", *extra])
    return pr.runRerun(arguments), restarted


def readOutput(capsys: pytest.CaptureFixture[str]) -> str:
    """Return what the tool printed, with rich's line wrapping undone."""
    return " ".join(capsys.readouterr().out.split())


def testCanceledAndFailedRunsRestartAndPassingOnesDoNot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs = [
        buildRun(1, "preflight", "cancelled", "2026-10-05T01:00:00Z"),
        buildRun(2, "readiness", "failure", "2026-10-05T01:00:00Z"),
        buildRun(3, "merge-readiness", "success", "2026-10-05T01:00:00Z"),
    ]
    code, restarted = runRerunCommand(monkeypatch, runs)
    assert code == 0
    assert restarted == [1, 2]


def testOnlyTheNewestRunOfAWorkflowCounts(monkeypatch: pytest.MonkeyPatch) -> None:
    runs = [
        buildRun(2, "preflight", "success", "2026-10-05T02:00:00Z"),
        buildRun(1, "preflight", "cancelled", "2026-10-05T01:00:00Z"),
    ]
    _, restarted = runRerunCommand(monkeypatch, runs)
    assert restarted == []


def testNothingToRerunSaysSoAndRestartsNothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = [buildRun(1, "preflight", "success", "2026-10-05T01:00:00Z")]
    code, restarted = runRerunCommand(monkeypatch, runs)
    assert (code, restarted) == (0, [])
    assert "Nothing to re-run" in readOutput(capsys)


def testARunStillInProgressIsNotRestarted(monkeypatch: pytest.MonkeyPatch) -> None:
    runs = [buildRun(1, "preflight", None, "2026-10-05T01:00:00Z")]
    _, restarted = runRerunCommand(monkeypatch, runs)
    assert restarted == []


def testAPreviewNamesTheRunsAndRestartsNone(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = [buildRun(1, "preflight", "cancelled", "2026-10-05T01:00:00Z")]
    code, restarted = runRerunCommand(monkeypatch, runs, "--preview")
    assert (code, restarted) == (0, [])
    assert "would restart preflight" in readOutput(capsys)


def testARejectedRestartFailsNamingTheRunAndTheReason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pr = readPrScript()
    rejection = pr.github.GitHubHttpError(
        403, "GitHub returned HTTP 403: not accessible"
    )
    runs = [buildRun(1, "preflight", "cancelled", "2026-10-05T01:00:00Z")]
    with pytest.raises(RuntimeError, match="Could not restart preflight.*403"):
        runRerunCommand(monkeypatch, runs, failure=rejection)
