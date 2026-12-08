# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The pool through which each reference-counted list of a table keys, claims and releases.
"""

from collections.abc import Callable

import pytest

from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence.pool import EntryPool, ListEntry
from pybers._persistence.rows import StoredTiles
from pybers.errors import WriteError


def writeText(entry: ListEntry, text: str) -> None:
    """Put a string into its entry, as the string pool does."""
    entry.string = text


def buildPool(spend: Callable[[ListEntry], None] | None = None) -> EntryPool[str]:
    """Return an empty string pool over a list of its own."""
    dataList = tst.TableDataList(listType=tst.TableDataList.STRING, nextListID=1)
    return EntryPool(dataList=dataList, noun="string", write=writeText, spend=spend)


def findEntry(pool: EntryPool[str], key: int) -> ListEntry:
    """Return the entry a key names, failing the test when there is none."""
    entry = pool.entryFind(key)
    assert entry is not None
    return entry


def testTheSameValueSharesOneEntry() -> None:
    pool = buildPool()

    first = pool.keySet("Item")
    second = pool.keySet("Item")

    assert first == second
    assert findEntry(pool, first).refcount == 2


def testASharedEntryIsSplitRatherThanOverwritten() -> None:
    pool = buildPool()
    shared = pool.keySet("Item")
    pool.keySet("Item")

    changed = pool.keySet("Other", previous=shared)

    assert changed != shared
    assert findEntry(pool, shared).string == "Item"
    assert findEntry(pool, shared).refcount == 1


def testAnEntryOnlyOneCellNamesIsRewrittenInPlace() -> None:
    pool = buildPool()
    key = pool.keySet("Item")

    assert pool.keySet("Other", previous=key) == key
    assert findEntry(pool, key).string == "Other"


def testAClaimOnAKeyTheListDoesNotHoldIsRejected() -> None:
    pool = buildPool()

    with pytest.raises(WriteError, match="string 7, which its table does not hold"):
        pool.claim(7)

    assert not pool.touched


def testAReleaseNeverCountsBelowZero() -> None:
    pool = buildPool()
    key = pool.keySet("Item")

    pool.release(key, 3)

    assert findEntry(pool, key).refcount == 0


def testAReleasedEntryStaysShareableUntilTheSaveEnds() -> None:
    pool = buildPool()
    key = pool.keySet("Item")
    pool.release(key)

    assert pool.keySet("Item") == key
    assert findEntry(pool, key).refcount == 1


def testASpendHookEmptiesAnEntryReleasedToZero() -> None:
    pool = buildPool(spend=lambda entry: entry.ClearField("string"))
    key = pool.keySet("Item")

    pool.release(key)

    assert not findEntry(pool, key).HasField("string")
    assert pool.keySet("Item") != key


def testASpentEntryNoRecordNamesIsRemoved() -> None:
    pool = buildPool()
    key = pool.keySet("Item")
    pool.release(key)

    assert pool.spentRemove(StoredTiles(0, ()), lambda _: ()) == {key}
    assert pool.entryFind(key) is None
    assert pool.keyFind("Item") is None
