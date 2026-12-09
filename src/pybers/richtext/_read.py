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
from pybers.richtext.runs import RichText, RichTextParagraph, RichTextRun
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
    """Return a storage's paragraphs and runs, each offset counted in characters."""
    text = readStorageText(storage)
    starts = [
        (toCharacterOffset(text, entry.character_index), entry)
        for entry in storage.table_para_style.entries
    ]
    paragraphs: list[RichTextParagraph] = []
    for position, (start, entry) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else len(text)
        if entry.HasField("object"):
            style = readAppliedParagraphStyle(
                index, int(entry.object.identifier), paragraphsRead
            )
        elif paragraphs:
            style = paragraphs[-1].paragraphStyle
        else:
            raise ReadError(composeFault(
                "A cell's rich text", "opens with a paragraph following no style",
                nothingRead,
            ))
        paragraphs.append(RichTextParagraph(start, end, style))
    if not paragraphs or paragraphs[0].start != 0:
        raise ReadError(composeFault(
            "A cell's rich text", "holds no paragraph style at its start", nothingRead
        ))
    bounds = [
        (toCharacterOffset(text, entry.character_index), entry)
        for entry in storage.table_char_style.entries
    ]
    runs: list[RichTextRun] = []
    if not bounds or bounds[0][0] != 0:
        runs.append(RichTextRun(0, bounds[0][0] if bounds else len(text)))
    for position, (start, entry) in enumerate(bounds):
        end = bounds[position + 1][0] if position + 1 < len(bounds) else len(text)
        characterStyle = readAppliedCharacterStyle(
            index, int(entry.object.identifier), charactersRead
        ) if entry.HasField("object") else None
        runs.append(RichTextRun(start, end, characterStyle))
    return RichText(tuple(paragraphs), tuple(runs))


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
