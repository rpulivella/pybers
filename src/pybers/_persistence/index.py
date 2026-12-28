# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every archive in a package, addressable by the identifier a reference carries.

Named for the `Index/` directory inside a `.numbers` package, which is where the
archives this walks actually live. It sits directly above `types`, which maps a
type identifier to a generated class, and below everything that turns an archive
into a model or back.

Both halves of the binding need it: each has to resolve a reference, find the one
root, and read a pooled data list, and neither owns those.

**A reference carries an identifier and nothing else.** There is no hint of which
member of which file holds the target, so resolving one means having the whole
package indexed up front, which is why the index is built eagerly and in full.
"""

import uuid
from collections.abc import Iterator

from google.protobuf.message import Message

from .._generated import TNArchives_pb2 as tn
from .._generated import TSPMessages_pb2 as tsp
from .._generated import TSTArchives_pb2 as tst
from ..errors import (
    ReadError,
    composeFault,
    composeRejection,
    nothingRead,
    nothingWritten,
)
from .container import NumbersPackage
from .iwa import Archive, IWAFile
from .types import findArchiveTypeId, parseArchive, readArchiveTypeId

# A `TSP.UUID` is two 64-bit halves and a formula's table identifier is four 32-bit
# words, so the same value is spelled two ways and has to be converted between them.
wordBits: int = 32
wordMask: int = 0xFFFFFFFF
halfBits: int = 64
halfMask: int = (1 << halfBits) - 1

# `TST.TableDataList.ListType` values, restated so that reading this file does not
# require the generated enum in hand.
stringListType: int = 1
formulaListType: int = 3
richTextListType: int = 8


class ArchiveIndex:
    """Every archive in a package, addressable by the identifier references use.

    A `TSP.Reference` carries only an identifier, with no hint of which member
    holds the target, so resolving one means having the whole package indexed
    first. Built once per read, and once per save.

    **Within one save the index is the only path to an archive, read or written.**
    Every archive resolves to one parsed message, so a pass that changes it hands
    the change to every later reader, and a write keeps that same message.
    """

    def __init__(self, package: NumbersPackage) -> None:
        """Index every archive in the package by identifier.

        Built eagerly and in full, because a reference gives no hint which member
        holds its target, so a lazy index would have to scan every member on the
        first miss anyway.
        """
        self.package = package
        self.byIdentifier: dict[int, Archive] = {}
        self.owners: dict[int, IWAFile] = {}
        self.parsed: dict[int, Message] = {}
        self.removed: set[int] = set()
        for iwaFile in package.iwaFiles:
            for archive in iwaFile.archives:
                self.byIdentifier[archive.identifier] = archive
                self.owners[archive.identifier] = iwaFile

    def archive(self, identifier: int) -> Archive:
        """Return the archive with this identifier, or raise identifying it."""
        found = self.byIdentifier.get(identifier)
        if found is None:
            if identifier in self.removed:
                raise ReadError(composeFault(
                    f"A reference to archive {identifier}", "remains after the save "
                    "removed that archive", nothingWritten,
                ))
            raise ReadError(composeRejection(
                f"A reference to archive {identifier}", "points at an archive the "
                "document does not hold", notDone=nothingRead,
            ))
        return found

    def identifierResolve[ArchiveT: Message](
        self, identifier: int, expected: type[ArchiveT]
    ) -> ArchiveT:
        """Return the one parsed message of an archive, as the class named."""
        message = self.parsed.get(identifier)
        if message is None:
            message = parseArchive(self.archive(identifier))
            self.parsed[identifier] = message
        if not isinstance(message, expected):
            raise ReadError(composeRejection(
                f"Archive {identifier}", "holds a different kind of record than the "
                f"document places here ({type(message).DESCRIPTOR.full_name} where "
                f"{expected.DESCRIPTOR.full_name} belongs)", notDone=nothingRead,
            ))
        return message

    # Every resolve specifies the archive class it expects, so the expectation is
    # checked rather than assumed, and Message bounds it because only a generated
    # class can be the target of a reference.
    def resolve[ArchiveT: Message](
        self, reference: tsp.Reference, expected: type[ArchiveT]
    ) -> ArchiveT:
        """Return the archive that a `TSP.Reference` specifies, as the class named.

        The expected class is required rather than inferred, and it is checked.
        A reference is a bare identifier with no type on it, so following the
        wrong field yields a real archive of the wrong kind, and reading a table
        model as a tile would produce a plausible empty table rather than an
        error. Naming the expectation turns that into a stop.
        """
        return self.identifierResolve(reference.identifier, expected)

    def referenceTypeFind(self, reference: tsp.Reference) -> int:
        """Return a reference target's type without parsing it.

        Needed for the drawable list, which mixes tables with shapes, images and
        text boxes. Those have their own tickets and are not in the registry yet,
        so they have to be recognized and skipped rather than parsed and rejected.
        """
        return readArchiveTypeId(self.archive(reference.identifier))

    def archiveWrite(
        self, identifier: int, body: Message, references: list[int] | None = None
    ) -> None:
        """Write an archive's own message, which every later read then returns.

        `references` replaces the strong references it declares, which a body
        gaining or losing one has to state.
        """
        self.archive(identifier)
        self.byIdentifier[identifier] = self.owners[identifier].messageSet(
            identifier, 0, body.SerializeToString(), references
        )
        self.parsed[identifier] = body

    def archiveAdd(
        self, member: IWAFile, archive: Archive, body: Message | None = None
    ) -> None:
        """Place a created archive in a member, `body` being its parsed message."""
        member.archiveAdd(archive)
        self.byIdentifier[archive.identifier] = archive
        self.owners[archive.identifier] = member
        if body is not None:
            self.parsed[archive.identifier] = body

    def archiveRemove(self, identifier: int) -> None:
        """Drop an archive from its member, so a later read raises identifying it."""
        self.archive(identifier)
        self.owners.pop(identifier).archiveRemove(identifier)
        del self.byIdentifier[identifier]
        self.parsed.pop(identifier, None)
        self.removed.add(identifier)


def readUuidValue(message: tsp.UUID) -> int:
    """Return a UUID's value from its two halves."""
    return (message.upper << halfBits) | message.lower


def setUuid(message: tsp.UUID, value: int) -> None:
    """Set a UUID's two halves from a value."""
    message.lower = value & halfMask
    message.upper = value >> halfBits


def iterateMessages(message: Message) -> Iterator[Message]:
    """Yield every message inside one, at any depth."""
    for field, value in message.ListFields():
        if field.message_type is None:
            continue
        for each in value if field.is_repeated else (value,):
            if isinstance(each, Message):
                yield each
                yield from iterateMessages(each)


def readUuidWords(message: tsp.CFUUIDArchive) -> int:
    """Return a UUID's value from its four words, the lowest word first."""
    return (
        message.uuid_w0 | message.uuid_w1 << wordBits
        | message.uuid_w2 << 2 * wordBits | message.uuid_w3 << 3 * wordBits
    )


def setUuidWords(message: tsp.CFUUIDArchive, value: int) -> None:
    """Set a UUID's four words from a value, the lowest word first."""
    message.uuid_w0 = value & wordMask
    message.uuid_w1 = value >> wordBits & wordMask
    message.uuid_w2 = value >> 2 * wordBits & wordMask
    message.uuid_w3 = value >> 3 * wordBits & wordMask


def buildUuid() -> tsp.UUID:
    """Return a random UUID in the two-halves form the file stores."""
    message = tsp.UUID()
    setUuid(message, uuid.uuid4().int)
    return message


def findRootIdentifier(index: ArchiveIndex) -> int:
    """Return the identifier of the document's root `TN.DocumentArchive`.

    Found by type rather than by position or by member name. Exactly one archive
    in a document carries this type, verified across every document, so
    a count other than one means the file is not what this library thinks it is
    and is worth stopping on.
    """
    roots = [
        archive for archive in index.byIdentifier.values()
        if readArchiveTypeId(archive) == findArchiveTypeId(tn.DocumentArchive)
    ]
    if len(roots) != 1:
        raise ReadError(composeRejection(
            "The document", f"holds {len(roots)} document roots rather than one "
            "(TN.DocumentArchive)", notDone=nothingRead,
        ))
    identifier: int = roots[0].identifier
    return identifier


def findRoot(index: ArchiveIndex) -> tn.DocumentArchive:
    """Return the document's root `TN.DocumentArchive`."""
    return index.identifierResolve(findRootIdentifier(index), tn.DocumentArchive)


def readDataList(
    index: ArchiveIndex, reference: tsp.Reference, listType: int
) -> dict[int, tst.TableDataList.ListEntry]:
    """Return one pooled data list as key to entry.

    The entry rather than its payload, because the twelve list types keep theirs
    in different fields and only the caller knows which one it wants.
    """
    dataList = index.resolve(reference, tst.TableDataList)
    if dataList.listType != listType:
        raise ReadError(composeRejection(
            "A table data list", f"holds list type {dataList.listType} where type "
            f"{listType} belongs", notDone=nothingRead,
        ))
    return {entry.key: entry for entry in dataList.entries}


__all__ = [
    "ArchiveIndex",
    "setUuid",
    "findRoot",
    "findRootIdentifier",
    "iterateMessages",
    "readDataList",
    "readUuidValue",
]
