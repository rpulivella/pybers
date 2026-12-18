# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The package registry: which component holds each archive, and what it references.

`Index/Metadata.iwa` carries one `TSP.PackageMetadata`. Every IWA member is a
component in it, named by its locator, and each component lists the objects its
archives reference in OTHER components. A created archive that is missing from
either list is an object Numbers cannot place, so creating one goes through here.

**A strong external reference is derived, never chosen.** Measured across all 51
documents on 2026-09-14: every component's strong external references are exactly
the cross-component targets of its archives' `object_references`, identifying the
object as 0 when it is the target component's own root. Only weak references are
stored beyond that, and no schema marks a reference weak, so those are stated by
the caller. See findings-10-creation.md.
"""

from collections.abc import Collection

from google.protobuf.message import Message

from .._generated import TSPArchiveMessages_pb2 as tspArchive
from .._generated import TSPMessages_pb2 as tsp
from ..errors import PybersError, composeFault, composeRejection, nothingWritten
from .container import indexPrefix, iwaSuffix
from .index import ArchiveIndex
from .iwa import Archive, IWAFile, createArchive
from .types import archiveVersions, findArchiveTypeId, readArchiveTypeId

# The component every document roots at, whose version and save token a created
# component copies.
documentComponentId: int = 1
# Where the package stores each file an archive uses, such as an image's data.
dataPrefix: str = "Data/"


class MetadataError(PybersError, RuntimeError):
    """A package registry that is missing, or a registration it cannot make."""


def findMemberName(locator: str) -> str:
    """Return the zip member a component locator specifies."""
    return f"{indexPrefix}{locator}{iwaSuffix}"


class PackageRegistry:
    """The one `TSP.PackageMetadata`, and every archive's component found from it.

    Registrations accumulate and are written by `save`, because a created archive
    may reference another created after it, and its external references can only
    be derived once both are placed. It changes every archive through the save's
    one index.
    """

    def __init__(self, index: ArchiveIndex) -> None:
        """Find the registry, and map every member to the component it holds."""
        self.index = index
        self.package = index.package
        found = [
            archive for archive in index.byIdentifier.values()
            if readArchiveTypeId(archive)
            == findArchiveTypeId(tspArchive.PackageMetadata)
        ]
        if len(found) != 1:
            raise MetadataError(composeRejection(
                "The document", f"holds {len(found)} package records rather than one, "
                "so an archive it gains would belong to no component "
                "(TSP.PackageMetadata)", notDone=nothingWritten,
            ))
        self.metadataIdentifier = found[0].identifier
        self.metadata = index.identifierResolve(
            self.metadataIdentifier, tspArchive.PackageMetadata
        )
        self.components = {
            component.identifier: component for component in self.metadata.components
        }
        self.componentsByMember = {
            findMemberName(component.locator or component.preferred_locator):
                component.identifier
            for component in self.metadata.components
        }
        self.gained: set[int] = set()
        self.changed = False

    @property
    def metadataFile(self) -> IWAFile:
        """Return the IWA member holding the registry itself."""
        return self.index.owners[self.metadataIdentifier]

    def componentFind(self, identifier: int) -> int | None:
        """Return the component holding an archive, or None when none holds it."""
        member = self.index.owners.get(identifier)
        return None if member is None else self.componentsByMember.get(member.name)

    def component(self, identifier: int) -> int:
        """Return the component holding an archive, or raise."""
        componentId = self.componentFind(identifier)
        if componentId is None:
            raise MetadataError(composeFault(
                f"Archive {identifier}", "belongs to no component", nothingWritten
            ))
        return componentId

    def identifierBuild(self) -> int:
        """Return an object identifier no archive in this package has used."""
        self.metadata.last_object_identifier = self.identifierHighestFind() + 1
        self.changed = True
        return self.metadata.last_object_identifier

    def identifierHighestFind(self) -> int:
        """Return the highest object identifier this package has used."""
        return max(self.metadata.last_object_identifier, *self.index.byIdentifier)

    def identifiersAdd(self, identifiers: Collection[int]) -> None:
        """Count identifiers the model gave as used, so no other archive takes one."""
        if identifiers:
            self.metadata.last_object_identifier = max(
                self.identifierHighestFind(), *identifiers
            )
            self.changed = True

    def componentMemberFind(self, identifier: int) -> IWAFile:
        """Return the IWA member holding a component."""
        component = self.components.get(identifier)
        if component is None:
            raise MetadataError(composeFault(
                "The document", f"holds no component {identifier}", nothingWritten
            ))
        return self.package.iwaFileFind(
            findMemberName(component.locator or component.preferred_locator)
        )

    def componentAdd(
        self, root: Archive, preferredLocator: str, body: Message | None = None
    ) -> IWAFile:
        """Create a component whose root is an archive, in a member of its own.

        The locator carries the root's identifier, which no other member can, since
        identifiers are never reused.
        """
        document = self.components.get(documentComponentId)
        if document is None:
            raise MetadataError(composeRejection(
                "The document", "registers no document component",
                notDone=nothingWritten,
            ))
        locator = f"{preferredLocator}-{root.identifier}"
        component = self.metadata.components.add()
        component.identifier = root.identifier
        component.preferred_locator = preferredLocator
        component.locator = locator
        component.document_read_version.extend(document.document_read_version)
        component.document_write_version.extend(document.document_write_version)
        component.is_stored_outside_object_archive = False
        component.save_token = document.save_token
        self.components[root.identifier] = component
        member = self.package.iwaFileAdd(findMemberName(locator))
        self.componentsByMember[member.name] = root.identifier
        self.archiveAdd(root.identifier, root, body)
        return member

    def archiveAdd(
        self, componentId: int, archive: Archive, body: Message | None = None
    ) -> None:
        """Place a created archive in a component's member, `body` its message."""
        self.index.archiveAdd(self.componentMemberFind(componentId), archive, body)
        self.gained.add(componentId)
        self.changed = True

    def archiveRemove(self, identifier: int) -> None:
        """Remove an archive nothing references, its UUID, and data only it uses."""
        componentId = self.component(identifier)
        self.index.archiveRemove(identifier)
        recorded = self.components[componentId].object_uuid_map_entries
        for position in reversed(range(len(recorded))):
            if recorded[position].identifier == identifier:
                del recorded[position]
        self.dataUsesRemove(componentId, identifier)
        for component in self.components.values():
            references = component.external_references
            for position in reversed(range(len(references))):
                named = references[position]
                target = named.object_identifier or named.component_identifier
                if target == identifier:
                    del references[position]
        self.gained.add(componentId)
        self.changed = True

    def componentRemove(self, componentId: int) -> None:
        """Remove a component, its member, its root and every reference naming it.

        Numbers removes a component once it holds nothing but a root nothing refers
        to, as `70b` removes `ObjectContainer` with the chart whose objects it held.
        """
        member = self.componentMemberFind(componentId)
        self.archiveRemove(componentId)
        for component in self.components.values():
            references = component.external_references
            for position in reversed(range(len(references))):
                if references[position].component_identifier == componentId:
                    del references[position]
        listed = self.metadata.components
        for position in reversed(range(len(listed))):
            if listed[position].identifier == componentId:
                del listed[position]
        del self.components[componentId]
        del self.componentsByMember[member.name]
        self.gained.discard(componentId)
        self.package.iwaFileRemove(member.name)
        self.changed = True

    def dataUsesRemove(self, componentId: int, identifier: int) -> None:
        """Remove an archive's uses of stored files, and each file then unused.

        Numbers keeps an image's data until its last user goes (`35b`, `35c`).
        """
        uses = self.components[componentId].data_references
        unused: set[int] = set()
        for position in reversed(range(len(uses))):
            users = uses[position].object_reference_list
            kept = [each for each in users if each.object_identifier != identifier]
            if len(kept) == len(users):
                continue
            if kept:
                del users[:]
                users.extend(kept)
                continue
            unused.add(uses[position].data_identifier)
            del uses[position]
        unused -= {
            each.data_identifier for component in self.components.values()
            for each in component.data_references
        }
        datas = self.metadata.datas
        for position in reversed(range(len(datas))):
            if datas[position].identifier in unused:
                self.package.otherMemberRemove(
                    f"{dataPrefix}{datas[position].file_name}"
                )
                del datas[position]

    def locatorComponentFind(self, preferredLocator: str) -> int:
        """Return the one component a preferred locator specifies, or raise."""
        found = [
            identifier for identifier, component in self.components.items()
            if component.preferred_locator == preferredLocator
        ]
        if len(found) != 1:
            raise MetadataError(composeRejection(
                "The document", f"holds {len(found)} components at "
                f"{preferredLocator!r} rather than one", notDone=nothingWritten,
            ))
        return found[0]

    def archiveSet(
        self, identifier: int, body: Message, references: list[int] | None = None
    ) -> None:
        """Replace an existing archive's body, and its strong references if given.

        The component holding it is re-derived on `save`, since a body gaining a
        reference into another component has to be registered there.
        """
        componentId = self.component(identifier)
        self.index.archiveWrite(identifier, body, references)
        self.gained.add(componentId)
        self.changed = True

    def archiveReferencesSet(self, identifier: int, body: Message) -> None:
        """Replace an `Archive`'s body and declare everything it now references.

        This is the one way a write changes what an `Archive` references. On `save`,
        its component declares each object it reaches in another component, since
        Numbers reports a document as damaged when one is undeclared.
        """
        self.archiveSet(identifier, body, self.referencesUpdate(identifier, body))

    def strongReferencesRead(self, identifier: int) -> list[int]:
        """Return the strong references an existing archive declares."""
        self.component(identifier)
        info = tspArchive.ArchiveInfo()
        info.ParseFromString(self.index.archive(identifier).infoBytes)
        return list(info.message_infos[0].object_references)

    def referencesUpdate(self, identifier: int, body: Message) -> list[int]:
        """Return what an archive should declare once its body points elsewhere.

        A reference the body gained is added, after the ones it kept in their
        order, and one the body let go or to an archive this package no longer
        holds is dropped. A
        reference the body already held undeclared stays undeclared, since
        Numbers leaves some out on purpose. A created tile that went undeclared was
        a difference from what Numbers writes, measured 2026-09-21 against
        `27b-rows-inserted-into-a-new-tile`.
        """
        archive = self.index.archive(identifier)
        info = tspArchive.ArchiveInfo()
        info.ParseFromString(archive.infoBytes)
        declared = list(info.message_infos[0].object_references)
        stored = type(body)()
        stored.ParseFromString(archive.messages[0].data)
        held = set(listMessageReferences(stored))
        now = listMessageReferences(body)
        kept = [
            target for target in declared if self.componentFind(target) is not None
            and (target in now or target not in held)
        ]
        gained = [target for target in now if target not in held and target not in kept]
        return kept + gained

    def weakReferenceAdd(self, componentId: int, target: int) -> None:
        """Record a weak reference from a component to an object in another."""
        self.referenceAdd(componentId, target, weak=True)

    def objectUuidAdd(self, componentId: int, objectId: int, uuid: tsp.UUID) -> None:
        """Record the UUID an object is known by across saves."""
        entry = self.components[componentId].object_uuid_map_entries.add()
        entry.identifier = objectId
        entry.uuid.CopyFrom(uuid)
        self.changed = True

    def strongReferencesList(self, componentId: int) -> set[tuple[int, int]]:
        """Return the external references a component's archives make, as stored.

        Each is (component, object), the object 0 when it is that component's root.
        A target in no component is rejected, since nothing could resolve it.
        """
        derived: set[tuple[int, int]] = set()
        for archive in self.componentMemberFind(componentId).archives:
            info = tspArchive.ArchiveInfo()
            info.ParseFromString(archive.infoBytes)
            for target in (
                *message.object_references for message in info.message_infos
            ):
                derived.add(self.externalReferenceFind(target))
        return {pair for pair in derived if pair[0] != componentId}

    def externalReferenceFind(self, target: int) -> tuple[int, int]:
        """Return how another component specifies an object, as (component, object)."""
        targetComponent = self.componentFind(target)
        if targetComponent is None:
            raise MetadataError(composeFault(
                f"Object {target}", "belongs to no component, so a reference to it "
                "cannot be registered", nothingWritten,
            ))
        return (targetComponent, 0 if target == targetComponent else target)

    def referenceAdd(self, componentId: int, target: int, weak: bool) -> None:
        """Add one external reference to a component unless it is already listed."""
        pair = self.externalReferenceFind(target)
        if pair[0] != componentId:
            self.referencePairAdd(componentId, pair, weak)

    def referencePairAdd(
        self, componentId: int, pair: tuple[int, int], weak: bool
    ) -> None:
        """Add a (component, object) reference, making a weak one strong if need be."""
        component = self.components[componentId]
        for existing in component.external_references:
            if (existing.component_identifier, existing.object_identifier) == pair:
                if not weak:
                    existing.ClearField("is_weak")
                return
        reference = component.external_references.add()
        reference.component_identifier = pair[0]
        if pair[1]:
            reference.object_identifier = pair[1]
        if weak:
            reference.is_weak = True
        self.changed = True

    def save(self) -> None:
        """Register what every gained component references, and write the registry.

        Writes nothing when nothing was registered, so an unchanged document still
        writes back byte for byte.
        """
        if not self.changed:
            return
        for componentId in sorted(self.gained):
            for pair in sorted(self.strongReferencesList(componentId)):
                self.referencePairAdd(componentId, pair, weak=False)
        self.gained.clear()
        self.index.archiveWrite(self.metadataIdentifier, self.metadata)


def buildArchive(
    identifier: int,
    body: Message,
    weak: Collection[int] = (),
    version: tuple[int, ...] | None = None,
) -> Archive:
    """Return an archive built from its body, every reference strong but `weak`.

    It carries no `field_infos`: they describe Apple's schema rather than the
    archive, and Numbers needs none on a created one, measured 2026-11-02 for
    PYB-276. See findings-10-creation.md.
    """
    info = tspArchive.ArchiveInfo(identifier=identifier)
    message = info.message_infos.add(type=findArchiveTypeId(type(body)), length=0)
    message.version.extend(version or archiveVersions[type(body)])
    message.object_references.extend(
        target for target in listMessageReferences(body) if target not in weak
    )
    return createArchive(info, [body.SerializeToString()])


def createSiblingArchive(
    registry: PackageRegistry, sibling: int, body: Message
) -> int:
    """Create an archive shaped like an existing one, beside it, and return its id.

    The sibling's archive info carries the message version and the field infos
    this library does not model, so a created archive takes it with a fresh
    identifier rather than building one. It joins the sibling's component, and
    `body` is what a later read of it returns.
    """
    info = tspArchive.ArchiveInfo()
    info.ParseFromString(registry.index.archive(sibling).infoBytes)
    info.identifier = registry.identifierBuild()
    del info.message_infos[1:]
    archive = createArchive(info, [body.SerializeToString()])
    registry.archiveAdd(registry.component(sibling), archive, body)
    return archive.identifier


def listMessageReferences(message: Message) -> list[int]:
    """Return every archive a message points at, in the order its fields hold them."""
    found: list[int] = []
    for descriptor, value in message.ListFields():
        if descriptor.message_type is None:
            continue
        for item in (list(value) if descriptor.is_repeated else [value]):
            if item.DESCRIPTOR.full_name == "TSP.Reference":
                if item.identifier not in found:
                    found.append(item.identifier)
                continue
            found.extend(
                target for target in listMessageReferences(item)
                if target not in found
            )
    return found


__all__ = [
    "MetadataError",
    "PackageRegistry",
    "buildArchive",
    "createSiblingArchive",
    "findMemberName",
    "listMessageReferences",
]
