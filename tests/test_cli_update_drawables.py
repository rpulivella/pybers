# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
`pybers update --drawable-style`, on copies of documents Numbers made.

`121f-drawables-grouped` holds `Table 1`, shapes A, E and F on the sheet, and a group of
B, C and D, each by the identifier its file gives it.
"""

import json
import shutil
from pathlib import Path

import pytest
from click.testing import Result

import pybers
from conftest import findDocumentPath, removeGutter, runCommand

shapeA, group, shapeE = "Sheet 1::#907404", "Sheet 1::#907823", "Sheet 1::#907476"


@pytest.fixture
def grouped(tmp_path: Path) -> Path:
    return Path(shutil.copyfile(
        findDocumentPath("121f-drawables-grouped"), tmp_path / "grouped.numbers"
    ))


def runStyleUpdate(path: Path, selector: str, style: str, *options: str) -> Result:
    return runCommand("update", path, selector, "--drawable-style", style, *options)


def testAnUpdatedDrawablePrintsAsShowPrintsItAndIsSaved(grouped: Path) -> None:
    result = runStyleUpdate(grouped, shapeA, "left: 72pt; opacity: 72%")
    lines = removeGutter(result.stdout).splitlines()
    assert lines[:2] == [
        "▌Drawables", "Shape: Sheet 1::#907404  z-index 2  rectangle",
    ]
    style = pybers.open(grouped).sheet().drawable("#907404").drawableStyle
    assert lines[2] == f"  Drawable style: {pybers.formatDrawableStyle(style)}"
    assert "left: 72pt" in lines[2] and "opacity: 72%" in lines[2]


def testAnOpacityGivenAsANumberPrintsAsAPercentage(grouped: Path) -> None:
    result = runStyleUpdate(grouped, shapeA, "opacity: 0.72")
    assert "opacity: 72%" in removeGutter(result.stdout)
    style = pybers.open(grouped).sheet().drawable("#907404").drawableStyle
    assert style.opacity == pybers.parseDrawableStyle("opacity: 72%").opacity


def testABorderPrintsAsGivenAndIsSaved(grouped: Path) -> None:
    result = runStyleUpdate(grouped, shapeA, "border: 2pt dashed #ff0000ff")
    assert "border: 2pt dashed #ff0000ff" in removeGutter(result.stdout)
    assert "Nothing written" in runStyleUpdate(
        grouped, shapeA, "border: 2pt dashed #ff0000ff"
    ).stderr


def testAPrintedStylePastedBackWritesNothing(grouped: Path) -> None:
    before = grouped.read_bytes()
    document = pybers.open(grouped)
    for reference, style in (
        ("Sheet 1::Table 1", document.table().drawableStyle),
        (shapeE, document.sheet().drawable("#907476").drawableStyle),
    ):
        result = runStyleUpdate(
            grouped, reference, pybers.formatDrawableStyle(style)
        )
        assert "already set" in result.stderr
    assert grouped.read_bytes() == before


def testAPropertyATypeLacksIsReportedAndTheRestApply(grouped: Path) -> None:
    result = runStyleUpdate(grouped, group, "top: 50pt; opacity: 50%")
    assert "Skipped: Sheet 1::#907823  offers no opacity" in removeGutter(result.stderr)
    assert pybers.open(grouped).sheet().drawable("#907823").drawableStyle.top == 50


def testACellAmongDrawablesIsSkippedOnce(grouped: Path) -> None:
    result = runStyleUpdate(grouped, f"Sheet 1::Table 1::A1, {shapeE}", "lock: true")
    assert result.stderr.count("Skipped:") == 1
    assert pybers.open(grouped).sheet().drawable("#907476").drawableStyle.lock


def testASelectorMatchingNothingWritesNothing(grouped: Path) -> None:
    result = runStyleUpdate(grouped, "Sheet 1::@shape[opacity=1%]", "left: 0pt")
    assert result.exit_code == 0
    assert "nothing matched" in result.stderr


def testALockedDrawableIsRejectedWithItsUnlocking(grouped: Path) -> None:
    runStyleUpdate(grouped, shapeE, "lock: true")
    result = runStyleUpdate(grouped, shapeE, "left: 0pt")
    assert result.exit_code == 1
    assert "Unlock it first with `lock: false`" in result.stderr
    assert runStyleUpdate(grouped, shapeE, "lock: false").exit_code == 0


def testAPreviewPrintsTheStyleAndWritesNothing(grouped: Path) -> None:
    before = grouped.read_bytes()
    result = runStyleUpdate(grouped, shapeA, "rotate: 15deg", "--preview")
    assert "rotate: 15deg" in result.stdout
    assert grouped.read_bytes() == before


def testAnUpdatedDrawableWritesItsJsonForm(grouped: Path) -> None:
    result = runStyleUpdate(
        grouped, shapeA, "left: 80pt", "--output-format", "json"
    )
    assert json.loads(result.stdout)[0]["drawableStyle"]["left"] == 80
