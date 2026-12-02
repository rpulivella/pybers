# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The one walk over a table's stored rows, placing each row by its tile.
"""

from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence.rows import StoredTiles


def buildTile(*localRows: int) -> tst.Tile:
    """Return a tile storing an empty row at each local index given."""
    tile = tst.Tile()
    for local in localRows:
        tile.rowInfos.add(tile_row_index=local)
    return tile


def testARowIsPlacedByItsTileAndItsLocalIndex() -> None:
    tiles = StoredTiles(256, ((0, buildTile(3)), (2, buildTile(0, 5))))

    assert [walked.row for walked in tiles] == [3, 512, 517]


def testTilesAreWalkedInTheOrderTheListNamesThem() -> None:
    tiles = StoredTiles(256, ((1, buildTile(0)), (0, buildTile(0))))

    assert [walked.row for walked in tiles] == [256, 0]


def testATileHoldingNoRowsYieldsNothing() -> None:
    assert list(StoredTiles(256, ((0, buildTile()),))) == []
