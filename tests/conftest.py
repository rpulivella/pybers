# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Helpers shared by the tests that read a package rather than the model.

Comparing archive bodies is how the base contract is checked, and reading a
tile's own offsets is how a claim about what Numbers stored is separated from a
claim about what pybers decoded. Both had two copies before this module existed.
"""

import dataclasses
import io
import os
import pickle
import shutil
from collections.abc import Callable, Generator
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import cast

import pytest
from click.testing import CliRunner, Result
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

import pybers
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence import NumbersPackage, readPackage
from pybers._persistence.cells import chooseOffsetUnit, decodeRow
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.types import archiveTypes, readArchiveTypeId
from pybers.cli._app import app
from pybers.typeface import typefaces
from pybers.typeface._machine import findMachineFontFiles

testsDirectory: Path = Path(__file__).resolve().parent

# Bundled under the SIL Open Font License, so a test resolves fonts on any machine.
bundledFonts: tuple[Path, ...] = tuple(sorted(
    each for each in (testsDirectory / "fonts").rglob("*.[ot]tf")
))
firaSansDirectory: Path = testsDirectory / "fonts" / "fira-sans"
# Any text a test measures is set in this, so the test runs on every machine.
bundledFont: str = "FiraSans-Regular"
goldenDirectory: Path = testsDirectory / "golden"

# Origin and measurement differ in provenance only, so no test cares which holds a stem.
documentDirectories: tuple[Path, ...] = (
    testsDirectory / "fixtures",
    testsDirectory / "measurements",
)

allDocuments: list[Path] = sorted(
    (*directory.glob("*.numbers") for directory in documentDirectories),
    key=lambda path: path.name,
)
documentSet: frozenset[Path] = frozenset(allDocuments)


def findDocumentPath(stem: str) -> Path:
    """Return the one document named `stem`, failing rather than skipping."""
    found = [
        directory / f"{stem}.numbers"
        for directory in documentDirectories
        if (directory / f"{stem}.numbers").is_file()
    ]
    assert len(found) == 1, f"{stem}.numbers is in {len(found)} document directories"
    return found[0]



def findShownFamily(cell: pybers.Cell) -> pybers.CellFormatFamily | None:
    """Return the family a read cell is shown with, whoever chose its format."""
    found = cell.presentation.format
    assert found is not pybers.UNDETERMINED
    if found is None:
        return None
    shown = found.computed if isinstance(found, pybers.CellFormatAutomatic) else found
    assert shown is not pybers.UNDETERMINED
    return shown.formatFamily


def isReadFormatChosen(cell: pybers.Cell) -> bool:
    """Report whether a person chose a read cell's format, rather than Automatic."""
    found = cell.presentation.format
    assert found is not pybers.UNDETERMINED
    return found is not None and not isinstance(found, pybers.CellFormatAutomatic)


def readPlainText(text: str) -> str:
    """Return a command's output without terminal codes, its words joined by one space.

    Click colors and wraps a usage error to the terminal, which differs on CI, and Rich
    decodes every code it may write.
    """
    # Imported here, so a suite run without the `cli` extra still collects.
    from rich.text import Text

    return " ".join(Text.from_ansi(text).plain.split())


def renderPlain(renderable: object) -> str:
    """Return what a renderable prints on a terminal without color."""
    # Imported here, so a suite run without the `cli` extra still collects.
    import io

    from rich.console import Console

    from pybers.cli._console import theme

    buffer = io.StringIO()
    Console(file=buffer, width=100, no_color=True, theme=theme).print(renderable)
    return buffer.getvalue()


def removeGutter(text: str) -> str:
    """Return a command's report without its gutter, failing a line outside it."""
    lines = text.splitlines(keepends=True)
    assert all(line.startswith((" ", "▌")) or not line.strip() for line in lines), text
    return "".join(line.removeprefix(" ") for line in lines)


def listShownFields(text: str) -> list[tuple[str, str]]:
    """Return each `Label: value` field a command printed, in order, folded or not."""
    return [
        (label, value)
        for line in text.splitlines()
        for field in line.strip().split("   ") if ": " in field
        for label, value in [field.split(": ", 1)]
    ]


# The digits of a font a test builds, and the widths its numeral sets take.
digitNames: tuple[str, ...] = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
)
tabularWidth: int = 600
proportionalWidths: tuple[int, ...] = (600, 400, 550, 560, 580, 570, 590, 520, 600, 590)


def buildNumeralFont(
    path: Path, sets: dict[str, tuple[int, ...]], features: str,
    defaultWidths: tuple[int, ...] = (tabularWidth,) * 10,
) -> Path:
    """Write a font holding the ten digits, a glyph set per suffix, and the features."""
    order = [".notdef", *digitNames]
    widths = dict(zip(digitNames, defaultWidths, strict=True))
    for suffix, setWidths in sets.items():
        names = [f"{name}.{suffix}" for name in digitNames]
        order += names
        widths |= dict(zip(names, setWidths, strict=True))
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap(
        {ord(str(digit)): name for digit, name in enumerate(digitNames)}
    )
    empty = TTGlyphPen(None).glyph()
    builder.setupGlyf({name: empty for name in order})
    builder.setupHorizontalMetrics(
        {name: (widths.get(name, 500), 0) for name in order}
    )
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "Probe", "styleName": "Regular",
                            "psName": "Probe-Regular"})
    builder.setupOS2()
    builder.setupPost()
    if features:
        addOpenTypeFeaturesFromString(builder.font, features)
    builder.save(path)
    return path


def findFiraSansBook() -> pybers.TypefaceFont:
    """Return Fira Sans Book, from the fonts the tests ship."""
    return pybers.openTypefaces(firaSansDirectory).font("Fira Sans", 350)


def runCommand(*arguments: str | Path) -> Result:
    """Return what `pybers` does with these arguments."""
    return CliRunner().invoke(app, [str(each) for each in arguments])


def runShowCommand(*arguments: str | Path) -> Result:
    """Return what `pybers show` does with these arguments."""
    return runCommand("show", *arguments)


def runSetCommand(*arguments: str | Path) -> Result:
    """Return what `pybers set` does with these arguments."""
    return runCommand("set", *arguments)


def listStyledSpans(richText: pybers.RichText | None) -> list[tuple[int, int, str]]:
    """Return each span carrying a character style: its start, end and style's name."""
    if richText is None:
        return []
    return [
        (where.start, where.stop, span.characterStyle.name)
        for paragraph, place in pybers.findParagraphSlices(richText)
        for span, where in pybers.findSpanSlices(paragraph, place.start)
        if span.characterStyle is not None
    ]


def listRichTextLines(result: Result) -> list[str]:
    """Return each line a command printed, without its indent."""
    return [each.strip() for each in removeGutter(result.stdout).splitlines()]


def findLines(result: Result, label: str) -> list[str]:
    """Return every field of a result under a label, as `Label: value`."""
    return [f"{each}: {value}" for each, value in listShownFields(result.stdout)
            if each == label]


def readRangeValues(table: pybers.Table, text: str) -> list[object]:
    """Return the value of each cell a bounded range covers, row by row."""
    return [table.cell(address).value for address in pybers.CellRange.parse(text)]


def copyDocument(stem: str, into: Path) -> Path:
    """Return a writable copy of a document, so a save never touches the original."""
    return Path(shutil.copy(findDocumentPath(stem), into / f"{stem}.numbers"))


tableModelType: int = next(
    key for key, value in archiveTypes.items() if value is tst.TableModelArchive
)

# TST.TableDataList, so a golden can be compared at its pooled lists rather than
# through the model, which would agree with itself while both halves were wrong.
dataListTypeId: int = 6005


def readDataListBytes(path: Path) -> dict[int, bytes]:
    """Return every pooled data list in a package, keyed by archive identifier."""
    package = readPackage(path)
    return {
        archive.identifier: b"".join(message.data for message in archive.messages)
        for iwaFile in package.iwaFiles
        for archive in iwaFile.archives
        if readArchiveTypeId(archive) == dataListTypeId
    }


def readArchiveBodies(package: NumbersPackage) -> list[tuple[str, int, bytes]]:
    """Return every archive body in a package, in the order it stores them."""
    return [
        (iwaFile.name, archive.identifier, archive.messages[0].data)
        for iwaFile in package.iwaFiles
        for archive in iwaFile.archives
    ]


# Each shared read, and a check that it is unchanged.
sharedReads: dict[tuple[str, Path], tuple[object, Callable[[], bool]]] = {}
# The shared reads the current test used.
sharedReadsReached: set[tuple[str, Path]] = set()


def readPackageState(package: NumbersPackage) -> tuple[object, ...]:
    """Return what a package holds, for comparison."""
    return (
        tuple(
            (each.name, each.modified, tuple(each.archives))
            for each in package.iwaFiles
        ),
        tuple(package.otherMembers),
        tuple(package.members),
    )


def reduceDocument(
    document: pybers.Document,
) -> tuple[Callable[..., object], tuple[object, ...], object]:
    """Reduce a document for pickling, omitting its package and reference cache."""
    state = tuple(
        getattr(document, each.name) for each in dataclasses.fields(document)
        if each.name not in ("_package", "_references")
    )
    return (object.__new__, (pybers.Document,), state)


def readDocumentState(document: pybers.Document) -> tuple[bytes, object]:
    """Return a document's state, for comparison."""
    buffer = io.BytesIO()
    pickler = pickle.Pickler(buffer, protocol=pickle.HIGHEST_PROTOCOL)
    pickler.dispatch_table = {pybers.Document: reduceDocument}
    pickler.dump(document)
    package = document._package
    return buffer.getvalue(), package and readPackageState(package)


def readShared[Read](
    kind: str, path: Path, read: Callable[[], Read], state: Callable[[Read], object]
) -> Read:
    """Read a test document once per worker, and any other path every time."""
    if path not in documentSet:
        return read()
    key = (kind, path)
    if key not in sharedReads:
        value = read()
        before = state(value)
        sharedReads[key] = (value, lambda: state(value) == before)
    sharedReadsReached.add(key)
    return cast(Read, sharedReads[key][0])


def openSharedDocument(path: Path) -> pybers.Document:
    """Open a test document once per worker."""
    return readShared("document", path, lambda: pybers.open(path), readDocumentState)


def readSharedPackage(path: Path) -> NumbersPackage:
    """Read a test package once per worker."""
    return readShared("package", path, lambda: readPackage(path), readPackageState)


@cache
def writeSharedForm(path: Path) -> str:
    """Write a test document's JSON form once per worker."""
    return pybers.formatJsonForm(openSharedDocument(path))


def parseSharedForm(path: Path) -> pybers.Document:
    """Parse a test document's JSON form once per worker."""
    def parseForm() -> pybers.Document:
        parsed = pybers.parseJsonForm(writeSharedForm(path))
        assert isinstance(parsed, pybers.Document)
        return parsed

    return readShared("form", path, parseForm, readDocumentState)


def findChangedSharedReads() -> list[tuple[str, Path]]:
    """Return the shared reads the current test changed, and stop sharing them."""
    changed = [key for key in sharedReadsReached if not sharedReads[key][1]()]
    for key in changed:
        del sharedReads[key]
    sharedReadsReached.clear()
    return changed


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item: pytest.Item) -> Generator[None]:
    """Fail a test that changed a shared read."""
    try:
        yield
    finally:
        if changed := findChangedSharedReads():
            names = ", ".join(f"{kind} {path.name}" for kind, path in changed)
            pytest.fail(f"{item.nodeid} changed the shared {names}. Open a copy.")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Run all tests of a document on the same worker."""
    for item in items:
        callspec = getattr(item, "callspec", None)
        path = callspec.params.get("path") if callspec else None
        if isinstance(path, Path) and path in documentSet:
            item.add_marker(pytest.mark.xdist_group(path.stem))


def readRecordedRows(path: Path) -> dict[int, set[int]]:
    """Return the zero-based columns holding a record, per row of the first table."""
    index = ArchiveIndex(readPackage(path))
    for identifier in index.byIdentifier:
        archive = index.archive(identifier)
        if readArchiveTypeId(archive) != tableModelType:
            continue
        model = tst.TableModelArchive()
        model.ParseFromString(archive.messages[0].data)
        store = model.base_data_store
        recorded: dict[int, set[int]] = {}
        for entry in store.tiles.tiles:
            tile = index.resolve(entry.tile, tst.Tile)
            for info in tile.rowInfos:
                row = entry.tileid * store.tiles.tile_size + info.tile_row_index
                unit = chooseOffsetUnit(
                    info.has_wide_offsets, tile.should_use_wide_rows
                )
                recorded[row] = {
                    record.column
                    for record in decodeRow(
                        info.cell_offsets, info.cell_storage_buffer, unit
                    )
                }
        return recorded
    raise AssertionError(f"No table model in {path.name}.")


def readRecordedColumns(path: Path, row: int) -> set[int]:
    """Return the zero-based columns holding a record in one row of one table."""
    recorded = readRecordedRows(path)
    if row not in recorded:
        raise AssertionError(f"No table in {path.name} holds row {row}.")
    return recorded[row]


@pytest.hookimpl(tryfirst=True)
def pytest_xdist_auto_num_workers(config: pytest.Config) -> int:
    """Use every core on CI, and leave one free elsewhere."""
    cores = os.process_cpu_count() or 1
    return max(2, cores if os.environ.get("CI") == "true" else cores - 1)


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add `--golden-write`, which writes each golden from its builder."""
    parser.addoption(
        "--golden-write", action="store_true",
        help="write each selected golden from tests/golden/builders.py",
    )


def readOverrides(path: Path, table: str) -> list[str]:
    """Return the fields a table's own style variation states, none for the root."""
    index = ArchiveIndex(readPackage(path))
    for identifier, archive in index.byIdentifier.items():
        if readArchiveTypeId(archive) != 6001:
            continue
        model = index.identifierResolve(identifier, tst.TableModelArchive)
        if model.table_name == table:
            style = index.resolve(model.table_style, tst.TableStyleArchive)
            if not style.super.is_variation:
                return []
            stated = style.table_properties.ListFields()
            return sorted(field.name for field, _ in stated)
    raise AssertionError(f"{path.name} holds no table named {table}")


def findOfferedFontFiles() -> tuple[Path, ...]:
    """Return the machine's font files and the bundled ones, which every test finds."""
    return (*findMachineFontFiles(), *bundledFonts)


# For the whole run, so a test in a bundled font measures its text on any machine.
setattr(typefaces, "findMachineFontFiles", findOfferedFontFiles)  # noqa: B010


@pytest.fixture
def withoutFonts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave no font but the bundled ones, as on a machine that is no Mac.

    The catalog still names what macOS installs, and none of those files is there.
    """
    named = tuple(
        dataclasses.replace(each, file=Path("/absent") / each.file.name)
        for each in typefaces.readCatalogFonts()
    )
    for lookup in (
        typefaces.readKnownTypefaces, typefaces.findKnownFont, typefaces.findTraitFont,
    ):
        # A fresh cache, so nothing found before this test or during it is shared.
        monkeypatch.setattr(typefaces, lookup.__name__, cache(lookup.__wrapped__))
    monkeypatch.setattr(typefaces, "readCatalogFonts", lambda: named)
    monkeypatch.setattr(typefaces, "findMachineFontFiles", lambda: bundledFonts)
    monkeypatch.setattr(typefaces, "findMachineTraitFont", lambda *traits: None)


def readKnownSize(size: object) -> Decimal:
    """Return a size pybers computed, failing where its text is in no bundled font."""
    assert isinstance(size, Decimal), "set this text in a bundled font"
    return size
