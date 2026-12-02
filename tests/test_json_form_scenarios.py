# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The JSON form as each consumer meets it: a script author's few lines, and a command's.
"""

import json
from decimal import Decimal
from pathlib import Path

from click.testing import CliRunner

import pybers
from conftest import copyDocument, findDocumentPath
from pybers.cli._app import app

runner: CliRunner = CliRunner()


def testAScriptReadsATablesNumbersExactlyFromItsJsonForm() -> None:
    document = pybers.open(findDocumentPath("20-formula-shapes"))
    table = document.sheet("Sheet 1").table("Table 1")
    form = json.loads(pybers.formatJsonForm(table),
                      parse_float=Decimal, parse_int=Decimal)
    sums = [cell for cell in form["table"]["cells"] if cell["formulaText"]]
    assert sums[0]["value"] == table.cell(sums[0]["address"]).value
    assert pybers.parseJsonForm(pybers.formatJsonForm(table)) == table


def testAScriptSavesAWholeDocumentAsJsonAndReadsItBack(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("20-formula-shapes"))
    saved = tmp_path / "document.json"
    saved.write_text(pybers.formatJsonForm(document))
    assert pybers.parseJsonForm(saved.read_text()) == document


def testACommandsJsonIsTheLibrarysJsonForm(tmp_path: Path) -> None:
    working = copyDocument("20-formula-shapes", tmp_path)
    result = runner.invoke(app, [
        "set", str(working), "::Table 2::B2", "1234567890123456789012345678901234",
        "--preview", "--output-format", "json",
    ])
    printed = json.loads(result.stdout, parse_float=Decimal, parse_int=Decimal)
    exact = Decimal("1234567890123456789012345678901234")
    assert printed[0]["table"]["cells"][0]["value"] == exact
    document = pybers.open(working)
    document.cellSet("::Table 2::B2", exact)
    cell = document.table("Table 2").cell("B2")
    assert result.stdout.rstrip("\n") == pybers.formatJsonForm([cell])
