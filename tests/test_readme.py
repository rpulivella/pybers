# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Each command sample in the README, compared with the command's own output.

Each sample runs on `20-formula-shapes`, which the README calls `shapes.numbers`. A line
holding `…` alone ends a sample early, and `{ … }` marks an abridged object. Run
with `--golden-write` to write each sample again.
"""

import json
import re
import shlex
from pathlib import Path

import pytest

from conftest import findDocumentPath, removeGutter, runCommand

readmePath: Path = Path(__file__).resolve().parent.parent / "README.md"
samplePattern: re.Pattern[str] = re.compile(
    r"```console\n\$ (pybers show shapes\.numbers[^\n]*)\n(.*?)```", re.DOTALL
)
abridged: str = "{ … }"
cutShort: str = "…\n"


def readSamples() -> list[tuple[str, str]]:
    """Return each command the README runs on its sample document, and its output."""
    return samplePattern.findall(readmePath.read_text())


def reduceStyles(node: object) -> object:
    """Return a JSON tree with each table's style replaced by a mark."""
    if isinstance(node, list):
        return [reduceStyles(each) for each in node]
    if isinstance(node, dict):
        return {
            key: abridged if key == "tableStyle" else reduceStyles(value)
            for key, value in node.items()
        }
    return node


def runSample(command: str, shown: str) -> str:
    """Return what a sample's command prints now, as the README abridges it."""
    arguments = shlex.split(command.removeprefix("pybers "))
    arguments[1] = str(findDocumentPath("20-formula-shapes"))
    output = runCommand(*arguments).stdout
    if "--output-format" in arguments:
        tree = reduceStyles(json.loads(output))
        text = json.dumps(tree, indent=2, ensure_ascii=False) + "\n"
        return text.replace(f'"{abridged}"', abridged)
    printed = removeGutter(output)
    if shown.endswith(cutShort):
        kept = printed.splitlines(keepends=True)[:shown.count("\n") - 1]
        return "".join(kept) + cutShort
    return printed


def testEachSampleIsWhatItsCommandPrints(request: pytest.FixtureRequest) -> None:
    samples = readSamples()
    assert samples
    current = {command: runSample(command, shown) for command, shown in samples}
    if any("unknown" in each for each in current.values()):
        pytest.skip("the font the samples' heights need is not on this machine")
    if request.config.getoption("--golden-write"):
        text = readmePath.read_text()
        for command, shown in samples:
            text = text.replace(
                f"$ {command}\n{shown}", f"$ {command}\n{current[command]}"
            )
        readmePath.write_text(text)
        return
    assert dict(samples) == current
