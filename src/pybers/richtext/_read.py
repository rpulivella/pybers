# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Reading a cell's rich text from its storage: the text, its paragraphs and its runs.

A paragraph entry with no style continues the paragraph before it, and a run entry with
none follows its paragraph (findings-04-text.md). Every other run table is left to the
storage, which a save mutates rather than rebuilds.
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
    """Return the storage of each rich-text payload, keyed as cell records address it.

    An entry holds its payload in `rich_text_payload`, and reading `reference`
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
    """Return a storage's text, which it holds in pieces."""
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


def readRichTexts(
    index: ArchiveIndex, dataStore: tst.DataStore,
    paragraphsRead: dict[int, ParagraphStyleApplied],
    charactersRead: dict[int, CharacterStyleApplied],
) -> dict[int, tuple[str, RichText]]:
    """Return each payload's text and rich text, keyed as cell records address it."""
    return {
        key: (
            readStorageText(storage),
            readRichText(index, storage, paragraphsRead, charactersRead),
        )
        for key, storage in readRichTextStorages(index, dataStore).items()
    }


__all__ = ["readRichText", "readRichTextStorages", "readRichTexts", "readStorageText"]
