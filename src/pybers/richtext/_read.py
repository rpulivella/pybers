# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Reading a cell's rich text from its storage: the text, its paragraphs and its runs.

A paragraph entry with no style keeps the style of the paragraph before it, and a run
entry with no style uses its paragraph's (findings-04-text.md). The storage's other
tables are not read, since a save edits the storage in place rather than rebuilding it.
"""

from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex, readDataList, richTextListType
from pybers.errors import ReadError, composeFault, nothingRead
from pybers.richtext._units import toCharacterOffset
from pybers.richtext.slices import RichTextError
from pybers.richtext.tree import RichText, RichTextSpan, buildParagraph
from pybers.style._read import readAppliedCharacterStyle, readAppliedParagraphStyle
from pybers.style.typography import CharacterStyleApplied, ParagraphStyleApplied


def readRichTextStorages(
    index: ArchiveIndex, dataStore: tst.DataStore
) -> dict[int, tswp.StorageArchive]:
    """Return each rich-text payload's storage, keyed by the number in its record.

    An entry points at its payload through `rich_text_payload`, and reading `reference`
    instead returns a reference to nothing without failing (findings-04-text.md).
    """
    if not dataStore.HasField("rich_text_table"):
        return {}
    entries = readDataList(index, dataStore.rich_text_table, richTextListType)
    return {
        key: index.resolve(
            index.resolve(entry.rich_text_payload, tst.RichTextPayloadArchive).storage,
            tswp.StorageArchive,
        )
        for key, entry in entries.items()
    }


def readStorageText(storage: tswp.StorageArchive) -> str:
    """Return a storage's text, joining the pieces it is stored in."""
    return "".join(storage.text)


def readRichText(
    index: ArchiveIndex, storage: tswp.StorageArchive,
    paragraphsRead: dict[int, ParagraphStyleApplied],
    charactersRead: dict[int, CharacterStyleApplied],
) -> RichText:
    """Return a storage's paragraphs, each holding the spans of its text.

    Numbers stores runs that may cross a paragraph break, so each is cut at the breaks
    it crosses (docs/decisions.md). An entry with no paragraph style keeps the style
    of the paragraph before it (findings-04-text.md).
    """
    text = readStorageText(storage)
    starts: list[tuple[int, ParagraphStyleApplied]] = []
    for entry in storage.table_para_style.entries:
        if entry.HasField("object"):
            style = readAppliedParagraphStyle(
                index, int(entry.object.identifier), paragraphsRead
            )
        elif starts:
            style = starts[-1][1]
        else:
            raise ReadError(composeFault(
                "A cell's rich text", "opens with a paragraph following no style",
                nothingRead,
            ))
        starts.append((toCharacterOffset(text, entry.character_index), style))
    if not starts or starts[0][0] != 0:
        raise ReadError(composeFault(
            "A cell's rich text", "holds no paragraph style at its start", nothingRead
        ))
    runs: list[tuple[int, CharacterStyleApplied | None]] = [
        (toCharacterOffset(text, entry.character_index), readAppliedCharacterStyle(
            index, int(entry.object.identifier), charactersRead
        ) if entry.HasField("object") else None)
        for entry in storage.table_char_style.entries
    ]
    if not runs or runs[0][0] != 0:
        runs.insert(0, (0, None))
    runEnds = [each for each, _ in runs[1:]] + [len(text)]
    paragraphEnds = [each for each, _ in starts[1:]] + [len(text)]
    try:
        return RichText(tuple(
            buildParagraph(style, (
                RichTextSpan(text[max(start, runStart):min(end, runEnd)], runStyle)
                for (runStart, runStyle), runEnd in zip(runs, runEnds, strict=True)
                if max(start, runStart) < min(end, runEnd)
            ))
            for (start, style), end in zip(starts, paragraphEnds, strict=True)
        ))
    except RichTextError as exc:
        raise ReadError(composeFault(
            "A cell's rich text", f"does not read as paragraphs: {exc}", nothingRead
        )) from exc


def readRichTextTable(index: ArchiveIndex, dataStore: tst.DataStore) -> dict[int, str]:
    """Return each rich-text payload's plain text, keyed by the number in its record."""
    return {
        key: readStorageText(storage)
        for key, storage in readRichTextStorages(index, dataStore).items()
    }


def readRichTexts(
    index: ArchiveIndex, dataStore: tst.DataStore,
    paragraphsRead: dict[int, ParagraphStyleApplied],
    charactersRead: dict[int, CharacterStyleApplied],
) -> dict[int, RichText]:
    """Return the rich text of every rich-text cell in a table.

    Each is keyed by the number its cell's record stores.
    """
    return {
        key: readRichText(index, storage, paragraphsRead, charactersRead)
        for key, storage in readRichTextStorages(index, dataStore).items()
    }

__all__ = [
    "readRichText", "readRichTextStorages", "readRichTextTable", "readRichTexts",
    "readStorageText",
]
