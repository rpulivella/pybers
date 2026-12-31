# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Each command sample in the docs, compared with the command's own output.

A sample runs on a test document or the bundled Fira Sans, never on a font of the
machine's. A line holding `…` alone ends a sample early, and `{ … }` marks an abridged
object. Run with `--golden-write` to write each sample again.
"""

import json
import re
import shlex
from pathlib import Path
from textwrap import indent

import pytest

from conftest import findDocumentPath, firaSansDirectory, removeGutter, runCommand

repository: Path = Path(__file__).resolve().parent.parent
sampledDocs: tuple[Path, ...] = (
    repository / "README.md", repository / "docs" / "cli-design.md",
)
# The file behind each name a sample shows.
samplePaths: frozendict[str, Path] = frozendict({
    "shapes.numbers": findDocumentPath("20-formula-shapes"),
    "fira-sans": firaSansDirectory,
})
samplePattern: re.Pattern[str] = re.compile(
    r"^( *)```console\n *\$ (pybers show (?:shapes\.numbers|fira-sans)[^\n]*)\n"
    r"(.*?)^ *```", re.DOTALL | re.MULTILINE
)
abridged: str = "{ … }"
cutShort: str = "…\n"


def readSamples(path: Path) -> list[tuple[str, str]]:
    """Return each command a doc shows on a sample file, and its output."""
    return [
        (command, "".join(
            line.removeprefix(margin) for line in shown.splitlines(keepends=True)
        )) for margin, command, shown in samplePattern.findall(path.read_text())
    ]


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
    arguments[1] = str(samplePaths[arguments[1]])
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


def normalizeSizes(shown: str, printed: str) -> str:
    """Return a sample with each size this machine lacks the font for as it prints."""
    lines = shown.splitlines(keepends=True)
    for number, line in enumerate(printed.splitlines()[:len(lines)]):
        for name, unsized in re.findall(r"([a-z-]+): (unknown|auto)", line):
            lines[number] = re.sub(
                rf"(?<![a-z-]){name}: [\d.]+pt", f"{name}: {unsized}", lines[number]
            )
    return "".join(lines)


@pytest.mark.parametrize("path", sampledDocs, ids=lambda path: path.name)
def testEachSampleIsWhatItsCommandPrints(
    path: Path, request: pytest.FixtureRequest
) -> None:
    samples = readSamples(path)
    assert samples
    current = {command: runSample(command, shown) for command, shown in samples}
    if request.config.getoption("--golden-write"):
        path.write_text(samplePattern.sub(
            lambda found: f"{found[1]}```console\n{found[1]}$ {found[2]}\n"
            f"{indent(current[found[2]], found[1])}{found[1]}```", path.read_text()
        ))
        return
    for command, shown in samples:
        assert normalizeSizes(shown, current[command]) == current[command]
