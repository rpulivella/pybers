# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The `.numbers` document container: a zip of IWA members and supporting files.

A `.numbers` file is a zip. `Index/*.iwa` members carry the document itself; the
rest (a preview image, metadata, asset files) are ordinary payloads this layer
carries through untouched.

Every member's storage method is recorded and replayed rather than assumed. In
every file examined so far each member is STORED, because the IWA payload is
already Snappy-compressed and deflating it again buys nothing. That is an
observation about the files seen, though, not a guarantee about the format, and
re-deflating a member Apple chose to store would change bytes for no reason.
The method travels with the member.

This is the deliberate opposite of how the IWA frame flag is handled one layer
down. There, an unknown value raises, because handling it would mean shipping an
untestable decoder. Here, the variation costs one field to carry and nothing to
support, and a reader that carries it survives a file this developer has not
seen yet. Record what varies; reject what cannot be verified.
"""

import zipfile
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..errors import (
    PybersError,
    composeFault,
    composeReadRejection,
    composeRejection,
    nothingRead,
    nothingWritten,
)
from ..status import ProgressListener, composeProgressCount, removeProgress
from .iwa import Archive, IWAFile, readIWAFile, writeIWAFile

# Members under this prefix, with this suffix, are the document. Everything else
# is carried through as opaque payload.
indexPrefix: str = "Index/"
iwaSuffix: str = ".iwa"


class ContainerError(PybersError, RuntimeError):
    """A `.numbers` file whose container could not be read or written."""


@dataclass(frozen=True)
class MemberInfo:
    """The zip-level metadata for one member, carried so the zip rewrites exactly.

    Every field here was found the hard way: the byte-identical round trip failed
    until each one was preserved. Python's own defaults disagree with what Numbers
    writes on three of them, it stamps `createSystem` 3 (Unix) where Numbers
    writes 0 (MS-DOS), `createVersion` 20 where Numbers writes 62, and an epoch
    date of 1980 where the file carries its real timestamp. None of those change
    whether the file opens; all of them change its bytes.
    """

    name: str
    compressType: int
    dateTime: tuple[int, int, int, int, int, int]
    createSystem: int
    createVersion: int
    extractVersion: int
    flagBits: int
    internalAttr: int
    externalAttr: int
    extra: bytes


@dataclass(frozen=True)
class StoredMember:
    """A zip member that is not part of the document, kept exactly as found.

    The preview image and metadata files travel unchanged, so they are held as
    bytes rather than modeled.
    """

    name: str
    data: bytes


# The pictures of a document Finder and Quick Look show, which only Numbers draws.
previewMembers: tuple[str, ...] = (
    "preview.jpg", "preview-web.jpg", "preview-micro.jpg",
)


@dataclass(frozen=True)
class PackageSnapshot:
    """The member lists and archive lists of a package at one moment."""

    iwaFiles: list[IWAFile]
    otherMembers: list[StoredMember]
    members: list[MemberInfo]
    states: list[tuple[IWAFile, list[Archive], bool]]


@dataclass
class NumbersPackage:
    """One `.numbers` document: its IWA members, its other files, and their order.

    `members` carries every member's zip metadata in the order the zip listed
    them, and is the single source of both ordering and header details. Zip has no
    required ordering, so rewriting alphabetically would still open in Numbers,
    and would still differ byte for byte from the input, which is the property this
    library is built to keep.
    """

    iwaFiles: list[IWAFile] = field(default_factory=list)
    otherMembers: list[StoredMember] = field(default_factory=list)
    members: list[MemberInfo] = field(default_factory=list)

    def iwaFileFind(self, name: str) -> IWAFile:
        """Return one IWA member by its full member name, or raise."""
        for candidate in self.iwaFiles:
            if candidate.name == name:
                return candidate
        raise ContainerError(composeRejection(
            "The document", f"holds no archive member {name!r}", notDone=nothingRead
        ))

    def snapshot(self) -> PackageSnapshot:
        """Return what `restore` needs to undo every change made after this call.

        Cheap, because an archive is immutable: only the lists holding them are copied.
        """
        return PackageSnapshot(
            iwaFiles=list(self.iwaFiles),
            otherMembers=list(self.otherMembers),
            members=list(self.members),
            states=[
                (iwaFile, list(iwaFile.archives), iwaFile.modified)
                for iwaFile in self.iwaFiles
            ],
        )

    def restore(self, snapshot: PackageSnapshot) -> None:
        """Return this package to the state a snapshot recorded."""
        self.iwaFiles[:] = snapshot.iwaFiles
        self.otherMembers[:] = snapshot.otherMembers
        self.members[:] = snapshot.members
        for iwaFile, archives, modified in snapshot.states:
            iwaFile.archives[:] = archives
            iwaFile.modified = modified

    def otherMemberRemove(self, name: str) -> None:
        """Remove a stored file, such as an image's data, and its zip metadata."""
        self.otherMembers[:] = [each for each in self.otherMembers if each.name != name]
        self.members[:] = [each for each in self.members if each.name != name]

    def iwaFileRemove(self, name: str) -> None:
        """Remove an IWA member and its zip metadata."""
        self.iwaFiles[:] = [each for each in self.iwaFiles if each.name != name]
        self.members[:] = [each for each in self.members if each.name != name]

    def iwaFileAdd(self, name: str) -> IWAFile:
        """Create an empty IWA member, listed after the last one the zip holds.

        Its zip header is copied from that last member, so a new member carries the
        same system, version and timestamp fields as the ones Numbers wrote.
        """
        if not isDocumentMember(name):
            raise ContainerError(composeFault(
                repr(name), "is not the name of an archive member", nothingWritten
            ))
        if any(member.name == name for member in self.members):
            raise ContainerError(composeFault(
                "The document", f"already holds a member {name!r}", nothingWritten
            ))
        positions = [
            position for position, member in enumerate(self.members)
            if isDocumentMember(member.name)
        ]
        if not positions:
            raise ContainerError(composeFault(
                "The document", "holds no archive member to copy a zip header from",
                nothingWritten,
            ))
        last = positions[-1]
        self.members.insert(last + 1, replace(self.members[last], name=name))
        created = IWAFile(name=name, modified=True)
        self.iwaFiles.append(created)
        return created


# The zip header fields Numbers writes on every member, measured 2026-11-02 in
# `96-sheet-without-table`: stored uncompressed, by MS-DOS, at zip versions 6.2 and 2.0.
storedCompressType: int = 0
numbersCreateSystem: int = 0
numbersCreateVersion: int = 62
numbersExtractVersion: int = 20


def buildMemberInfo(
    name: str, moment: tuple[int, int, int, int, int, int]
) -> MemberInfo:
    """Return the zip header Numbers writes for a member saved at a moment."""
    return MemberInfo(
        name=name,
        compressType=storedCompressType,
        dateTime=moment,
        createSystem=numbersCreateSystem,
        createVersion=numbersCreateVersion,
        extractVersion=numbersExtractVersion,
        flagBits=0,
        internalAttr=0,
        externalAttr=0,
        extra=b"",
    )


def isDocumentMember(name: str) -> bool:
    """Report whether a zip member is one of the document's IWA files."""
    return name.startswith(indexPrefix) and name.endswith(iwaSuffix)


def readPackage(
    path: Path, onProgress: ProgressListener = removeProgress
) -> NumbersPackage:
    """Read a `.numbers` file into its members.

    Members are read in the order the zip lists them, and that order is kept,
    because reproducing it is part of writing the file back unchanged.
    """
    if path.is_dir():
        raise ContainerError(composeReadRejection(
            path, "is a directory, and pybers reads a document saved as a single file",
            "Save it in Numbers as a single file",
        ))
    if not path.is_file():
        raise ContainerError(composeReadRejection(path, "does not exist"))

    package = NumbersPackage()
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            for completed, info in enumerate(infos, 1):
                data = archive.read(info.filename)
                package.members.append(
                    MemberInfo(
                        name=info.filename,
                        compressType=info.compress_type,
                        dateTime=info.date_time,
                        createSystem=info.create_system,
                        createVersion=info.create_version,
                        extractVersion=info.extract_version,
                        flagBits=info.flag_bits,
                        internalAttr=info.internal_attr,
                        externalAttr=info.external_attr,
                        extra=info.extra,
                    )
                )
                if isDocumentMember(info.filename):
                    package.iwaFiles.append(readIWAFile(info.filename, data))
                else:
                    package.otherMembers.append(
                        StoredMember(name=info.filename, data=data)
                    )
                onProgress(composeProgressCount(
                    "unpacking the document", completed, len(infos)
                ))
    except zipfile.BadZipFile as exc:
        raise ContainerError(composeReadRejection(
            path, "is not a zip archive, so it is not a Numbers document"
        )) from exc
    except OSError as exc:
        raise ContainerError(
            composeReadRejection(path, f"cannot be read ({exc.strerror})")
        ) from exc
    if not package.iwaFiles:
        raise ContainerError(composeReadRejection(
            path, "holds none of the archives every Numbers document carries, so it "
            "is not a Numbers document",
        ))
    return package


def toZipInfo(member: MemberInfo) -> zipfile.ZipInfo:
    """Rebuild a `ZipInfo` carrying every header field the member was read with.

    Set field by field rather than through the constructor, which accepts only the
    name and date and silently supplies its own values for the rest.
    """
    info = zipfile.ZipInfo(member.name, date_time=member.dateTime)
    info.compress_type = member.compressType
    info.create_system = member.createSystem
    info.create_version = member.createVersion
    info.extract_version = member.extractVersion
    info.flag_bits = member.flagBits
    info.internal_attr = member.internalAttr
    info.external_attr = member.externalAttr
    info.extra = member.extra
    return info


def writePackage(
    package: NumbersPackage, path: Path, onProgress: ProgressListener = removeProgress
) -> None:
    """Write a package back to a `.numbers` file.

    Members go out in their original order, each with the storage method it was
    read with. An IWA member that has not been modified is written from the bytes
    it was read from, so a document read and written with no change is identical
    to its input.
    """
    iwaByName = {iwaFile.name: iwaFile for iwaFile in package.iwaFiles}
    otherByName = {member.name: member for member in package.otherMembers}

    try:
        with zipfile.ZipFile(path, "w") as archive:
            for completed, info in enumerate(package.members, 1):
                if info.name in iwaByName:
                    data = writeIWAFile(iwaByName[info.name])
                elif info.name in otherByName:
                    data = otherByName[info.name].data
                else:
                    raise ContainerError(composeFault(
                        f"The member {info.name!r}", "is listed and held as neither "
                        "an archive nor a stored file", nothingWritten,
                    ))
                archive.writestr(toZipInfo(info), data)
                onProgress(composeProgressCount(
                    "saving the document", completed, len(package.members)
                ))
    except OSError as exc:
        raise ContainerError(composeRejection(
            str(path), f"cannot be written ({exc.strerror})", notDone=nothingWritten
        )) from exc
