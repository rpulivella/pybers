# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Creating an archive, a member and a component, and registering all three.

The sweep pins the rule the registry is built on against every file Numbers wrote:
a component's strong external references are exactly what its archives reference in
other components. A registry that derived them any other way would agree with itself
and disagree with Numbers, which no round trip through pybers alone could show.
"""

from pathlib import Path

import pytest

import pybers
from conftest import (
    allDocuments,
    findDocumentPath,
    readArchiveBodies,
    readSharedPackage,
)
from pybers._generated import TSPArchiveMessages_pb2 as tspArchive
from pybers._persistence import readPackage, writePackage
from pybers._persistence.container import ContainerError
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.iwa import IWAError, createArchive
from pybers._persistence.metadata import (
    MetadataError,
    PackageRegistry,
    findMemberName,
)

tileTypeId: int = 6002
documentComponent: int = 1


def readRegistry(name: str = "00-baseline") -> PackageRegistry:
    """Return the registry of a freshly read document."""
    return PackageRegistry(ArchiveIndex(readPackage(findDocumentPath(name))))


def buildTileInfo(identifier: int, references: list[int]) -> tspArchive.ArchiveInfo:
    """Return an `ArchiveInfo` for one tile message listing the given references."""
    info = tspArchive.ArchiveInfo(identifier=identifier)
    message = info.message_infos.add(type=tileTypeId, length=0)
    message.version.extend([1, 0, 5])
    message.object_references.extend(references)
    return info


def listUndeclaredReferences(path: Path) -> list[str]:
    """Return each component whose stored strong references differ from its archives'.

    Numbers rejects a document as damaged when a component reaches an object it does
    not declare.
    """
    found = PackageRegistry(ArchiveIndex(readSharedPackage(path)))
    return [
        component.locator or component.preferred_locator
        for identifier, component in found.components.items()
        if found.strongReferencesList(identifier) != {
            (reference.component_identifier, reference.object_identifier)
            for reference in component.external_references
            if not reference.is_weak
        }
    ]


@pytest.mark.parametrize("path", allDocuments, ids=lambda path: path.stem)
def testEveryStrongExternalReferenceIsWhatTheArchivesReference(path: Path) -> None:
    assert listUndeclaredReferences(path) == []


@pytest.mark.parametrize("path", allDocuments, ids=lambda path: path.stem)
def testEveryArchiveOutsideTheRegistryBelongsToAComponent(path: Path) -> None:
    package = readSharedPackage(path)
    found = PackageRegistry(ArchiveIndex(package))

    unplaced = [
        (iwaFile.name, archive.identifier)
        for iwaFile in package.iwaFiles
        if iwaFile is not found.metadataFile
        for archive in iwaFile.archives
        if found.componentFind(archive.identifier) is None
    ]
    assert unplaced == []


def testAnAllocatedIdentifierIsNewAndTheNextIsHigher() -> None:
    found = readRegistry()
    used = set(found.index.byIdentifier) | {found.metadata.last_object_identifier}

    first = found.identifierBuild()
    second = found.identifierBuild()

    assert first > max(used)
    assert second == first + 1


def testACreatedComponentSurvivesBeingWrittenAndRead(tmp_path: Path) -> None:
    found = readRegistry()
    identifier = found.identifierBuild()
    root = createArchive(buildTileInfo(identifier, [documentComponent]), [b""])

    found.componentAdd(root, "Tables/Tile")
    found.save()
    destination = tmp_path / "created.numbers"
    writePackage(found.package, destination)

    reread = PackageRegistry(ArchiveIndex(readPackage(destination)))
    component = reread.components[identifier]
    assert component.locator == f"Tables/Tile-{identifier}"
    assert reread.componentFind(identifier) == identifier
    assert reread.metadata.last_object_identifier == identifier
    assert reread.strongReferencesList(identifier) == {(documentComponent, 0)}
    assert [
        (reference.component_identifier, reference.object_identifier)
        for reference in component.external_references
    ] == [(documentComponent, 0)]


def testCreatingAComponentLeavesEveryOtherArchiveUnchanged(tmp_path: Path) -> None:
    source = findDocumentPath("00-baseline")
    found = readRegistry()
    root = createArchive(buildTileInfo(found.identifierBuild(), []), [b""])

    found.componentAdd(root, "Tables/Tile")
    found.save()
    destination = tmp_path / "created.numbers"
    writePackage(found.package, destination)

    metadataMember = found.metadataFile.name
    before = [
        body for body in readArchiveBodies(readPackage(source))
        if body[0] != metadataMember
    ]
    after = [
        body for body in readArchiveBodies(readPackage(destination))
        if body[0] != metadataMember and body[1] != root.identifier
    ]
    assert after == before


def testAnArchiveAddedToAnExistingComponentIsRegisteredThere() -> None:
    found = readRegistry()
    engine = next(
        identifier for identifier, component in found.components.items()
        if component.preferred_locator == "CalculationEngine"
    )
    identifier = found.identifierBuild()
    tile = next(
        identifier for identifier, component in found.components.items()
        if component.preferred_locator == "Tables/Tile"
    )

    found.archiveAdd(engine, createArchive(buildTileInfo(identifier, [tile]), [b""]))
    found.save()

    assert found.componentFind(identifier) == engine
    assert (tile, 0) in {
        (reference.component_identifier, reference.object_identifier)
        for reference in found.components[engine].external_references
    }


def testAWeakReferenceIsRecordedWeakAndNamesTheObject() -> None:
    found = readRegistry()
    engine = next(
        identifier for identifier, component in found.components.items()
        if component.preferred_locator == "CalculationEngine"
    )
    sheet = next(
        identifier for identifier in found.index.byIdentifier
        if found.componentFind(identifier) == documentComponent
        and identifier != documentComponent
    )

    found.weakReferenceAdd(engine, sheet)
    found.weakReferenceAdd(engine, sheet)

    matching = [
        reference for reference in found.components[engine].external_references
        if (reference.component_identifier, reference.object_identifier)
        == (documentComponent, sheet)
    ]
    assert len(matching) == 1
    assert matching[0].is_weak


def testAReferenceToAnObjectNoComponentHoldsIsRejected() -> None:
    found = readRegistry()

    with pytest.raises(MetadataError, match="belongs to no component"):
        found.weakReferenceAdd(documentComponent, 999_999_999)


def testAnArchiveIdentifierAlreadyHeldIsRejected() -> None:
    found = readRegistry()
    held = found.componentMemberFind(documentComponent).archives[0].identifier

    with pytest.raises(IWAError, match="already holds"):
        found.archiveAdd(
            documentComponent, createArchive(buildTileInfo(held, []), [b""])
        )


def testAMemberNameAlreadyTakenIsRejected() -> None:
    package = readPackage(findDocumentPath("00-baseline"))

    with pytest.raises(ContainerError, match="already holds"):
        package.iwaFileAdd(findMemberName("Document"))


def testAnArchiveGivenTheWrongNumberOfBodiesIsRejected() -> None:
    with pytest.raises(IWAError, match="declares 1 messages"):
        createArchive(buildTileInfo(1, []), [b"", b""])


bold: pybers.ParagraphStyle = pybers.ParagraphStyle(
    fontWeight=pybers.TypefaceWeight.BOLD
)


def applyReopenedEdit(document: pybers.Document, edit: str) -> None:
    """Apply one edit that writes new references to a reopened created document."""
    table = document.table("T")
    match edit:
        case "cell paragraph style":
            document.cellSet("::T::A1", paragraphStyle=pybers.ParagraphStyleApplied(
                "pybers-base", bold
            ))
        case "named paragraph style":
            document.paragraphStyleAdd("Heading Caps", bold, source="pybers-base")
            document.cellSet("::T::A1", paragraphStyle="Heading Caps")
        case "section paragraph style":
            table.tableStyleSet(bodyParagraphStyle=pybers.ParagraphStyleApplied(
                "pybers-base", bold
            ))
        case "cell style":
            document.cellStyleUpdate("::T::A1", pybers.CellStyle(
                background=pybers.Color.parse("#ffd60aff")
            ))
        case "borders":
            document.cellBordersSet("::T::A1", pybers.CellBorderPosition.ALL)
        case _:
            document.cellCharacterStyleUpdate(
                "::T::A1:slice(0:5)", pybers.CharacterStyle(
                    fontWeight=pybers.TypefaceWeight.BOLD
                )
            )


@pytest.mark.parametrize("edit", [
    "cell paragraph style", "named paragraph style", "section paragraph style",
    "cell style", "borders", "rich text",
])
def testASecondSaveDeclaresEveryReferenceItAdds(edit: str, tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("T", rows=1, cols=1)
    document.cellSet("::T::A1", "Lorem ipsum")
    path = tmp_path / "saved-twice.numbers"
    document.save(path)
    reopened = pybers.open(path)
    applyReopenedEdit(reopened, edit)
    reopened.save(path)
    assert listUndeclaredReferences(path) == []
