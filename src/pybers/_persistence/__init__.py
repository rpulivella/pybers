# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The persistence layer: reading and writing the `.numbers` file on disk.

Private, and named so: nothing here is part of the surface `import pybers` offers,
and a caller reaching past the underscore has left the supported API. Split by what
each part reads: `compression` decodes raw Snappy blocks, `iwa` turns a compressed
member into archives of raw protobuf messages, and `container` handles the zip that
holds them. Everything re-exports through here so that
`pybers._persistence.readPackage` stays stable regardless of which module a name
lives in.

`compression`, `iwa` and `container` stop at message boundaries on purpose. They
find every archive and every message body and parse none of them, because mapping
a type identifier to a generated protobuf class needs a source of truth none of
them owns. `types` is that source of truth, and parsing an archive is the one
thing it does, which keeps the boundary a module apart rather than absent.
"""

from .cells import (
    CellDecodeError,
    CellRecord,
    carriesFormula,
    chooseOffsetUnit,
    decodeCellValue,
    decodeRecord,
    decodeRow,
)
from .compression import SnappyError, compressRaw, decompressRaw
from .container import (
    ContainerError,
    MemberInfo,
    NumbersPackage,
    StoredMember,
    composeMemberInfo,
    isDocumentMember,
    readPackage,
    toZipInfo,
    writePackage,
)
from .decimal128 import Decimal128, Decimal128Error
from .iwa import (
    Archive,
    ArchiveMessage,
    IWAError,
    IWAFile,
    compressPayload,
    createArchive,
    decompressPayload,
    readArchives,
    readIWAFile,
    splitFrames,
    writeArchiveInfo,
    writeArchives,
    writeIWAFile,
)
from .metadata import MetadataError, PackageRegistry, composeArchive, findMemberName
from .varint import VarintError, readVarint, writeVarint

__all__ = [
    "carriesFormula",
    "Archive",
    "composeArchive",
    "composeMemberInfo",
    "createArchive",
    "MetadataError",
    "PackageRegistry",
    "findMemberName",
    "ArchiveMessage",
    "CellDecodeError",
    "CellRecord",
    "ContainerError",
    "Decimal128",
    "Decimal128Error",
    "IWAError",
    "IWAFile",
    "MemberInfo",
    "NumbersPackage",
    "SnappyError",
    "StoredMember",
    "VarintError",
    "compressPayload",
    "compressRaw",
    "decodeCellValue",
    "decodeRecord",
    "decodeRow",
    "decompressPayload",
    "decompressRaw",
    "isDocumentMember",
    "chooseOffsetUnit",
    "readArchives",
    "readIWAFile",
    "readPackage",
    "readVarint",
    "splitFrames",
    "toZipInfo",
    "writeArchiveInfo",
    "writeArchives",
    "writeIWAFile",
    "writePackage",
    "writeVarint",
]
