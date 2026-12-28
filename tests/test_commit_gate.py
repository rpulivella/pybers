# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The commit gate: a commit waits until `/standards` has stamped exactly what it commits.
"""

import io
import json
import subprocess
from pathlib import Path

import pytest

from tools.workflow import standards_check


@pytest.fixture(autouse=True)
def stagedRepository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Work in a repository of its own, with one change staged."""
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    writeStaged(tmp_path, "first")
    return tmp_path


def writeStaged(folder: Path, text: str) -> None:
    """Stage a file holding a text."""
    (folder / "a.md").write_text(text)
    subprocess.run(["git", "add", "a.md"], check=True)


def runGate(monkeypatch: pytest.MonkeyPatch, payload: str) -> int:
    """Return the gate's exit status for one hook payload."""
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))
    return standards_check.runCommitGate()


def runCommand(monkeypatch: pytest.MonkeyPatch, command: str) -> int:
    """Return the gate's exit status for one command."""
    return runGate(monkeypatch, json.dumps({"tool_input": {"command": command}}))


@pytest.mark.parametrize("command", [
    'git commit -m "x"', 'git -C . commit -m "x"', 'cd . && git commit -m "x"',
    'git -c a.b=c commit -m "x"',
])
def testAnUnstampedCommitIsBlockedAndAStampedOneIsNot(
    monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    assert runCommand(monkeypatch, command) == 2
    assert standards_check.writeStamp() == 0
    assert runCommand(monkeypatch, command) == 0


def testAChangeStagedAfterTheStampIsBlocked(
    monkeypatch: pytest.MonkeyPatch, stagedRepository: Path
) -> None:
    standards_check.writeStamp()
    writeStaged(stagedRepository, "second")
    assert runCommand(monkeypatch, 'git commit -m "x"') == 2


@pytest.mark.parametrize("command", [
    'git add a.md && git commit -m "x"', 'git commit -am "x"',
    'git commit --all -m "x"', 'git commit -q -a -m "x"',
])
def testACommandThatStagesAndCommitsIsBlockedEvenWhenStamped(
    monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    standards_check.writeStamp()
    assert runCommand(monkeypatch, command) == 2


@pytest.mark.parametrize("command", [
    "ls", "git status", "git log --grep=commit", "git add a.md", "git show HEAD",
])
def testACommandThatCommitsNothingPasses(
    monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    assert runCommand(monkeypatch, command) == 0


def testAMessageThatMentionsAnOptionIsNotReadAsOne(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    standards_check.writeStamp()
    assert runCommand(monkeypatch, 'git commit -m "fix -a and --all"') == 0


@pytest.mark.parametrize("payload", ["", "not json", "{}"])
def testAPayloadTheGateCannotReadIsBlocked(
    monkeypatch: pytest.MonkeyPatch, payload: str
) -> None:
    assert runGate(monkeypatch, payload) == 2


def testNothingStagedIsNeverStamped() -> None:
    subprocess.run(["git", "rm", "-q", "--cached", "a.md"], check=True)
    assert standards_check.writeStamp() == 1


def testTheHookRunsTheGateBeforeEveryCommand() -> None:
    settings = json.loads(
        (Path(__file__).resolve().parent.parent / ".claude" / "settings.json")
        .read_text()
    )
    (hook,) = settings["hooks"]["PreToolUse"]
    assert hook["matcher"] == "Bash"
    assert hook["hooks"][0]["command"].endswith("standards_check --commit-gate")
