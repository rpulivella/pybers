# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers FILE` runs `check --names`, and every other first word is a command.
"""

import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import findDocumentPath
from pybers.cli._app import app

baselinePath: Path = findDocumentPath("00-baseline")
runner: CliRunner = CliRunner()


def testAFileAloneRunsCheckWithNames() -> None:
    result = runner.invoke(app, [str(baselinePath)])
    assert result.exit_code == 0
    assert "Readable: true" in result.stdout
    assert "└ Table 1: 1 row × 1 column" in result.stdout


def testNoArgumentsPrintsTheHelp() -> None:
    result = runner.invoke(app, [])
    assert result.output.rstrip() == runner.invoke(app, ["--help"]).output.rstrip()


def testCheckByNameReachesCheckWithoutNames() -> None:
    result = runner.invoke(app, ["check", str(baselinePath)])
    assert result.exit_code == 0
    assert " Sheet\n └ Table: 1 row × 1 column" in result.stdout
    assert "Table 1" not in result.stdout


def testARootOptionBeforeTheFileStillApplies() -> None:
    result = runner.invoke(app, ["--debug", str(baselinePath)])
    assert result.exit_code == 0
    assert "└ Table 1: 1 row × 1 column" in result.stdout


def testAFileNamedLikeACommandIsReachedThroughItsPath(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copy(baselinePath, tmp_path / "check")
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["./check"])
    assert result.exit_code == 0
    assert "▌Sheets" in result.stdout


def testAMisspelledCommandStatesTheClosestCommand() -> None:
    result = runner.invoke(app, ["sow", str(baselinePath)])
    assert result.exit_code == 2
    assert "No such command 'sow'. Did you mean 'show'?" in result.stderr


def testAMissingDocumentIsCheckedAndRejected() -> None:
    result = runner.invoke(app, ["budgte.numbers"])
    assert result.exit_code == 1
    assert "pybers check: budgte.numbers does not exist." in result.stderr
