# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Removing drawables through `document.drawableRemove`, then saving the document.

Each measurement is a document Numbers deleted one drawable from, so what pybers removes
is compared with what Numbers removed (findings-07-drawables.md).
"""

from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, readArchiveBodies, runCommand
from pybers import DrawableStyle
from pybers._engine.owners import findCalculationEngine
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._persistence import PackageRegistry, readPackage
from pybers._persistence.container import previewMembers
from pybers._persistence.difference import listPackageDifferences
from pybers._persistence.index import ArchiveIndex

grouped = "121f-drawables-grouped"
sharedImage, loneImage = "#933694", "#937444"


def listRemoved(origin: Path, edited: Path) -> set[str]:
    """Return what an edit removed: archives, members, UUIDs and data records.

    Numbers replaces its view, its metadata, its pictures and its sidebar's nodes on
    every save, and recalculates, so those are omitted.
    """
    packages = [readPackage(each) for each in (origin, edited)]
    removed = {
        str(each) for each in listPackageDifferences(*packages)
        if each.change == "removed" and not any(
            name in each.member for name in ("ViewState", "Metadata", "Calculation")
        ) and each.typeName != "TSK.TreeNode" and each.member not in previewMembers
    }
    recorded = [
        {f"UUID of {entry.identifier}" for component in registry.components.values()
         if "Calculation" not in component.preferred_locator
         for entry in component.object_uuid_map_entries}
        | {f"data {each.identifier}" for each in registry.metadata.datas}
        for registry in (PackageRegistry(ArchiveIndex(each)) for each in packages)
    ]
    return removed | recorded[0] - recorded[1]


def removeAndSave(name: str, selector: str, tmp_path: Path) -> Path:
    document = pybers.open(findDocumentPath(name))
    assert document.drawableRemove(selector).changed
    document.save(tmp_path / "removed.numbers")
    return tmp_path / "removed.numbers"


@pytest.mark.parametrize(("origin", "selector", "measured"), [
    ("34-shape", "Sheet 1::#924010", "34c-shape-deleted"),
    ("35-image", f"Sheet 1::{sharedImage}", "35b-image-sharing-data-deleted"),
    ("35-image", f"Sheet 1::{loneImage}", "35c-image-alone-deleted"),
    ("44-line-ends", "Sheet 1::#907539", "44b-connected-shape-deleted"),
    ("70-retirement-template-15-4", "Retirement::@chart", "70b-chart-deleted"),
    ("128-chart-inserted", "Sheet 1::@chart", "128b-chart-deleted"),
    ("70-retirement-template-15-4", "Retirement::#1139787",
     "70c-text-box-own-style-deleted"),
    (grouped, "Sheet 1::@group", "121q-drawables-group-deleted"),
    (grouped, "Sheet 1::#907821", "121r-drawables-group-member-deleted"),
    (grouped, "Sheet 1::#907821, Sheet 1::#907817",
     "121s-drawables-group-left-with-one"),
    (grouped, "Sheet 1::@group::@shape", "121t-drawables-group-emptied"),
])
def testARemovalTakesWhatNumbersTakes(
    origin: str, selector: str, measured: str, tmp_path: Path
) -> None:
    path = findDocumentPath(origin)
    written = removeAndSave(origin, selector, tmp_path)
    removed = listRemoved(path, written)
    assert removed and removed == listRemoved(path, findDocumentPath(measured))


@pytest.mark.parametrize(("selector", "measured"), [
    ("Sheet 1::@group", "121q-drawables-group-deleted"),
    ("Sheet 1::#907821", "121r-drawables-group-member-deleted"),
    ("Sheet 1::@group::@shape", "121t-drawables-group-emptied"),
])
def testTheDrawablesLeftReadAsNumbersLeavesThem(
    selector: str, measured: str, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath(grouped))
    document.drawableRemove(selector)
    wanted = pybers.open(findDocumentPath(measured)).sheet().drawables
    assert document.sheet().drawables == wanted
    document.save(tmp_path / "left.numbers")
    assert pybers.open(tmp_path / "left.numbers").sheet().drawables == wanted


def testALineKeepsItsRouteAndLosesItsConnection(tmp_path: Path) -> None:
    path = removeAndSave("44-line-ends", "Sheet 1::#907539", tmp_path)
    before, after, numbers = (
        ArchiveIndex(readPackage(each)).identifierResolve(
            911281, tsd.ConnectionLineArchive
        ) for each in (
            findDocumentPath("44-line-ends"), path,
            findDocumentPath("44b-connected-shape-deleted"),
        )
    )
    assert after.super == before.super
    for line in (after, numbers):
        assert not line.HasField("connected_to")
        assert not line.HasField("connected_to_uuid")
        assert line.connected_from == before.connected_from


def testRemovingEveryUserOfAnImageRemovesItsFile(tmp_path: Path) -> None:
    path = tmp_path / "removed.numbers"
    document = pybers.open(findDocumentPath("35-image"))
    document.drawableStyleUpdate("Sheet 1::@image", DrawableStyle(lock=False))
    document.drawableRemove("Sheet 1::@image")
    document.save(path)
    assert pybers.open(path).sheet().drawables == ()
    members = {each.name for each in readPackage(path).members}
    assert not {each for each in members if each.endswith(".png")}


def testALockedDrawableIsNotRemoved() -> None:
    document = pybers.open(findDocumentPath("121k-drawables-group-locked"))
    before = document.sheet().drawables
    for selector in ("Sheet 1::@group", "Sheet 1::@group::@shape"):
        with pytest.raises(pybers.WriteError, match="lock: false"):
            document.drawableRemove(selector)
    assert document.sheet().drawables == before


def testAChartLeavesTheEngineAsNumbersLeavesIt(tmp_path: Path) -> None:
    path = removeAndSave("70-retirement-template-15-4", "Retirement::@chart", tmp_path)
    ours, numbers = (
        findCalculationEngine(ArchiveIndex(readPackage(each))).dependency_tracker
        for each in (path, findDocumentPath("70b-chart-deleted"))
    )
    assert ours.number_of_formulas == numbers.number_of_formulas
    # Owner 53 is one any save of this document drops, as `70c` drops it too.
    kept, theirs = (
        {each.internal_owner_id for each in tracker.owner_id_map.map_entry}
        for tracker in (ours, numbers)
    )
    assert kept == theirs | {53}
    document = pybers.open(path)
    assert not any(
        isinstance(each, pybers.DrawableChart)
        for each in document.sheet("Retirement").drawables
    )


def testATableAndACellAreSkipped() -> None:
    document = pybers.open(findDocumentPath(grouped))
    changes = document.drawableRemove(
        "Sheet 1::Table 1, Sheet 1::Table 1::A1, Sheet 1::#907404"
    )
    assert {each.place: each.reason for each in changes.skipped} == {
        "Sheet 1::Table 1": "is a table, and removing one is not supported",
        "Sheet 1::Table 1::A1": "is not a drawable",
    }
    assert len(document.sheet().tables) == 1
    assert [each.drawableStyleAfter for each in changes.changes] == [None]


def testAFailedSaveRestoresTheImageFile(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("35-image"))
    document.drawableRemove(f"Sheet 1::{loneImage}")
    with pytest.raises(pybers.WriteError, match="is not a directory"):
        document.save(tmp_path / "absent" / "removed.numbers")
    document.save(tmp_path / "removed.numbers")
    path = findDocumentPath("35-image")
    assert listRemoved(path, tmp_path / "removed.numbers") == listRemoved(
        path, findDocumentPath("35c-image-alone-deleted")
    )


def testATextBoxAddedAndRemovedLeavesNoTrace(tmp_path: Path) -> None:
    paths = tmp_path / "plain.numbers", tmp_path / "unsaved.numbers"
    document = pybers.create("en_US")
    document.sheet().textBoxAdd("Kept", DrawableStyle(left=0, top=0))
    document.save(paths[0])
    box = document.sheet().textBoxAdd("Lorem", DrawableStyle(left=0, top=80))
    document.drawableRemove(f"Sheet 1::#{box.identifier}")
    document.save(paths[1])
    plain, unsaved = (readArchiveBodies(readPackage(each)) for each in paths)
    assert plain == unsaved


def testACommandRemovesADrawableAndPrintsIt(tmp_path: Path) -> None:
    path = tmp_path / "notes.numbers"
    document = pybers.create("en_US")
    document.sheet().textBoxAdd("Lorem", DrawableStyle(left=0, top=0))
    document.sheet().textBoxAdd("Ipsum", DrawableStyle(left=0, top=80))
    document.save(path)
    preview = runCommand("remove", path, "Sheet 1::@text-box", "--preview")
    assert len(pybers.open(path).sheet().drawables) == 2
    result = runCommand("remove", path, 'Sheet 1::@text-box:has(:text("Lorem"))')
    assert "Lorem" in result.stdout and "Ipsum" not in result.stdout
    assert "Ipsum" in preview.stdout
    (left,) = pybers.open(path).sheet().drawables
    assert isinstance(left, pybers.DrawableTextBox) and left.text == "Ipsum"


def testACommandReportsATableItDoesNotRemove(tmp_path: Path) -> None:
    path = tmp_path / "table.numbers"
    document = pybers.create("en_US")
    document.sheet().tableAdd("Q3", rows=2, cols=2)
    document.save(path)
    result = runCommand("remove", path, "Sheet 1::Q3")
    assert "Skipped: Sheet 1::Q3" in result.stderr
    assert "removing one is not supported" in result.stderr
    assert len(pybers.open(path).sheet().tables) == 1
