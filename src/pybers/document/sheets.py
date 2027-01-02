# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A sheet holds tables, and a document is a list of sheets.

`Document` is the only handle a caller ever holds. It is what `pybers.open` returns,
what every edit reaches through, and what `save` writes back. See CLAUDE.md, "Document
is the single handle".

Two things about selecting by name or position that a caller would otherwise have to
learn by being wrong:

- **Position is a place in the file's own list, not a place on the page.** Sheets come
  from `TN.DocumentArchive.sheets`, which is the tab order a person sees, and tables
  from `TN.SheetArchive.drawable_infos`, which is not sorted by anything visible. The
  three tables of `25-multi-tables` arrive as `Table 1`, `Lower`, `Right`, so a caller
  reaching for the topmost table by position gets a real table that is the wrong one.
- **A table name is unique within its sheet and nowhere wider.** Numbers enforces it
  per sheet, case-insensitively, appending `-1` and `-2` to force it, so `Sheet.table`
  by name is unambiguous. It does not extend to the document: `20-formula-shapes`
  carries a `Table 1` on each of two sheets, which is why `Document.table` rejects a
  name two sheets share. Sheet names carry no such enforcement at all, so a duplicate
  is handled rather than assumed away.
"""

import datetime
import functools
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from pybers.absence import UNCHANGED
from pybers.addressing.identity import buildTableIdentity
from pybers.addressing.reference import (
    CellAddress,
    CellReference,
    DrawableReference,
    FontReference,
    NamedStyleKind,
    NamedStyleReference,
    SheetReference,
    TableReference,
    TextSliceReference,
)
from pybers.addressing.text import formatQuotedReferenceText
from pybers.color.colors import Color
from pybers.drawable.drawables import (
    DrawableOther,
    DrawableShape,
    DrawableStyle,
    DrawableTextBox,
    iterateDrawables,
    listDrawableReferences,
    listDrawableTexts,
)
from pybers.errors import (
    PybersError,
    WriteError,
    composeChoiceRejection,
    composeRejection,
    composeWithheldRejection,
    formatChoiceList,
    nothingWritten,
)
from pybers.format._check import (
    findControlRejection,
    findFormatMisfit,
    findFormatRejection,
)
from pybers.format.controls import CellControl
from pybers.format.formats import CellFormat, CellFormatAutomatic, CellFormatConflict
from pybers.formula.syntax import formulaQualifierSeparator
from pybers.richtext.edits import (
    SpanStyleBuilder,
    applyParagraphStyles,
    applySpanStyles,
    buildPlainRichText,
    isTextPlain,
    listStylesApplied,
)
from pybers.richtext.tree import (
    RichText,
    RichTextSpan,
    buildParagraph,
    findParagraphSlices,
    isPartReached,
)
from pybers.status import (
    PartSkip,
    ProgressListener,
    composeProgressStep,
    removeProgress,
)
from pybers.style.cells import (
    CellStyle,
    CellStyleProperty,
    findUnwritablePart,
)
from pybers.style.dependents import (
    PartDependent,
    PartDependentKind,
    formatPartDependents,
)
from pybers.style.merging import updateStyles
from pybers.style.strokes import StrokeError
from pybers.style.typography import (
    INITIAL,
    CharacterStyle,
    CharacterStyleApplied,
    CharacterStyleChange,
    CharacterStyleNamed,
    DocumentStyles,
    ParagraphStyle,
    ParagraphStyleApplied,
    ParagraphStyleChange,
    ParagraphStyleNamed,
    ParagraphStyleProperty,
    TextStyleBase,
    TextStyleError,
    TypefaceWeight,
    countStatedProperties,
    findAppliedNamed,
    findStyleNamed,
    findTextOverrides,
    isFollowingNamedStyle,
    noStyleName,
    removeStyleAppliedProperty,
    resolveFeaturesIncluded,
    resolveParagraphStyle,
    resolveRunStyle,
    toParagraphStyle,
    updateStyleApplied,
    updateTextStyle,
    validateNumeralsDrawn,
)
from pybers.table.borders import (
    CellBorderPosition,
    CellBorderStyle,
    borderWidthOffered,
    buildBorderStroke,
)
from pybers.table.bordersdraw import (
    applyBlockBorders,
    findBlockRing,
    findMergedBlock,
)
from pybers.table.bounds import findGridSizeRejection
from pybers.table.cell import Cell
from pybers.table.cells import Table
from pybers.table.changes import CellChange, CellChanges
from pybers.table.placement import TablePlacement
from pybers.table.tablestyle import (
    TableStyle,
    applyTableReset,
    blankTableStyle,
    resetParagraphStyleName,
    sectionFields,
)
from pybers.table.values import findWrittenValue
from pybers.timezone import TimeZoneLike, machineTimeZone, toTimeZone
from pybers.validation import Validated, findEnumMember

if TYPE_CHECKING:
    # Guarded so that importing the model never drags in the persistence layer.
    from pybers._persistence import NumbersPackage
    from pybers._persistence.index import ArchiveIndex
    from pybers.document.locale import LocaleChange
    from pybers.document.references import ReferenceLocation
    from pybers.drawable.changes import DrawableChanges
    from pybers.selection.matching import SelectionMatch
    from pybers.selection.selector import SelectorLike
    from pybers.style._dependents import ReferenceMap
    from pybers.table.trackchanges import TrackChanges
    from pybers.table.tracks import TrackStyle

# Given a cell's own style, the style a write assigns it.
type CellStyleBuilder = Callable[[CellStyle | None], CellStyle | None]
# Given a cell's own paragraph style and its section's, the one a write assigns it.
type ParagraphStyleBuilder = Callable[
    [ParagraphStyleApplied | None, ParagraphStyleApplied], ParagraphStyleApplied | None
]

# Sheets and tables both count from one, matching the rest of the model and matching
# what Numbers shows. The file counts from zero and the two meet only in the reader.
firstPosition: int = 1



def buildTextChange(
    cell: Cell, before: RichText | None, paragraphBefore: ParagraphStyleApplied | None
) -> CellChange:
    """Return the change styling a cell's text made: its rich text and paragraph style.

    Every text style call reports a cell's change through this function, so all
    report it alike.
    """
    shown = cell.presentation
    return CellChange(
        cell.reference, cell.value, cell.value, cell.kind, cell.kind, shown.format,
        shown.format, shown.control, shown.control,
        paragraphStyleBefore=paragraphBefore, paragraphStyleAfter=cell.paragraphStyle,
        richTextBefore=before, richTextAfter=cell.richText,
    )


def validateStyleStated(
    properties: object, styleClass: type[ParagraphStyle] | type[CharacterStyle],
    kind: str,
) -> None:
    """Reject anything an update of a paragraph or character style cannot apply.

    It must be a style of the kind given, state a property, and set no property to
    none.
    """
    if not isinstance(properties, styleClass):
        raise WriteError(composeRejection(
            f"A {type(properties).__name__}", f"is not a {kind} style",
            f"Give a `{styleClass.__name__}`", nothingWritten,
        ))
    if properties == styleClass():
        raise WriteError(composeRejection(
            f"The {kind} style given",
            "states no property",
            "State at least one property",
            nothingWritten,
        ))
    properties.validate()


def buildParagraphPropertyRemoval(styleProperty: object) -> ParagraphStyleBuilder:
    """Return the edit that clears one property from a paragraph's overrides."""
    removed = findEnumMember(
        styleProperty, ParagraphStyleProperty, "a paragraph style property"
    )
    return lambda own, section: removeStyleAppliedProperty(own, removed)


def buildCharacterPropertyRemoval(
    styleProperty: object,
) -> tuple[SpanStyleBuilder, ParagraphStyleBuilder]:
    """Return the edits that clear a character property from a span and a paragraph."""
    if not isinstance(styleProperty, ParagraphStyleProperty) or (
        not styleProperty.isCharacterProperty
    ):
        raise composeChoiceRejection(
            WriteError, styleProperty, "a character style property",
            [each.value for each in ParagraphStyleProperty
             if each.isCharacterProperty], nothingWritten,
        )
    return (
        lambda paragraph, style: removeStyleAppliedProperty(style, styleProperty),
        lambda own, section: removeStyleAppliedProperty(own, styleProperty),
    )


class SelectionError(PybersError, LookupError):
    """A name or a position selecting no sheet or table, or selecting more than one.

    A `LookupError` rather than a `KeyError`, because `KeyError` displays the repr of
    its argument in place of its message, which would swallow the list of what is
    actually present that these messages exist to give.
    """


class Named(Protocol):
    """Anything reachable by name: a sheet, or a table on one."""

    name: str


def selectByPosition[NamedT: Named](
    items: Sequence[NamedT], position: int, kind: str, within: str
) -> NamedT:
    """Return the item at a one-based position in the file's own order."""
    if position < firstPosition or position > len(items) + firstPosition - 1:
        raise SelectionError(composeRejection(
            f"Position {position}",
            f"does not exist in {within}. Position {len(items)} is the last {kind}",
        ))
    return items[position - firstPosition]


def validateNameOrPosition(nameOrPosition: object, kind: str) -> None:
    """Reject what is neither a name nor a position, a `bool` and `""` included."""
    if nameOrPosition is None or (isinstance(nameOrPosition, str) and nameOrPosition):
        return
    if isinstance(nameOrPosition, int) and not isinstance(nameOrPosition, bool):
        return
    raise SelectionError(composeRejection(
        repr(nameOrPosition), f"is neither a {kind}'s name nor its position",
        "Give a name as text, or a position as a whole number from one",
    ))


def findTableIdentities(
    sheets: Sequence[Sheet], local: Sheet
) -> frozendict[str, str]:
    """Return each table's identity under every name a formula on `local` uses.

    One owner for the naming rule, shared by `Sheet.tableIdentities` and by the JSON
    form, which must know the names a reader of only part of a document will have.
    """
    seen: Counter[str] = Counter(
        table.name for sheet in sheets for table in sheet.tables
    )
    names: dict[str, str] = {}
    for sheet in sheets:
        for table in sheet.tables:
            if not table.identifier:
                continue
            qualified = f"{sheet.name}{formulaQualifierSeparator}{table.name}"
            names[qualified] = table.identifier
            if seen[table.name] == 1:
                names[table.name] = table.identifier
    names |= {table.name: table.identifier for table in local.tables
              if table.identifier}
    return frozendict(names)


def validateStyleName(name: object, held: Sequence[str], kind: str) -> None:
    """Reject a style name that is not text, is blank, or another style of its kind has.
    """
    if not isinstance(name, str):
        raise WriteError(composeRejection(
            f"The {kind} style name {name!r}", "is not text",
            "Give the name as a string", nothingWritten,
        ))
    if not name.strip():
        raise WriteError(composeRejection(
            f"The {kind} style name {name!r}", "is blank",
            "Give a name holding at least one character", nothingWritten,
        ))
    if name in held:
        raise WriteError(composeRejection(
            f"The {kind} style name {name!r}", "is taken by another style",
            "Choose another name", nothingWritten,
        ))


def iterateTableCells(table: Table) -> Iterator[Cell]:
    """Yield a table's cells row by row, so a walk lists a style's users in order."""
    for _, cell in sorted(table.cells.items(), key=lambda each: each[0].asRowColumn()):
        yield cell


def countAddedProperties(before: TextStyleBase, after: TextStyleBase) -> int:
    """Return how many properties `after` states that `before` did not.

    An archive's `override_count` grows by one for each newly stated property, and a
    changed value leaves it as it was.
    """
    return countStatedProperties(after) - countStatedProperties(before)


@dataclass(slots=True)
class Sheet:
    """One sheet (tab) in a document, its tables, and its other drawables.

    `drawables` holds every drawable but the tables, back to front, each one's
    `zIndex` its place in the sheet's whole order.
    """

    name: str
    tables: list[Table] = field(default_factory=list)
    drawables: tuple[DrawableOther, ...] = ()
    # The archive this sheet was read from or saved as, and None until it has one.
    # Excluded from equality and `repr` for the reason `Document._package` is.
    _identifier: int | None = field(default=None, repr=False, compare=False)
    # The document holding this sheet, which a table added to it is linked to.
    document: Document | None = field(
        default=None, repr=False, compare=False, kw_only=True
    )

    def table(self, nameOrPosition: str | int | None = None) -> Table:
        """Return one of this sheet's tables by its name or position, or its only one.

        Position is the table's place in the sheet's drawable list, which says
        nothing about where the table sits on the page.
        """
        validateNameOrPosition(nameOrPosition, "table")
        if isinstance(nameOrPosition, int):
            return selectByPosition(
                self.tables, nameOrPosition, "table",
                formatQuotedReferenceText(str(SheetReference(self.name))),
            )
        from pybers.selection.matching import findTable

        return findTable(self, nameOrPosition)

    def drawable(self, reference: str | DrawableReference) -> DrawableOther:
        """Return the one drawable a reference selects, such as `#907404`.

        A selector matching anything but one drawable is rejected, listing its matches.
        """
        from pybers.selection.matching import findDrawable

        return findDrawable(self, reference)

    def drawableStyleComputed(
        self, reference: str | DrawableReference | TableReference
    ) -> DrawableStyle:
        """Return a drawable's or a table's style, with where its sheet shows it.

        Its edges and center include its rotation and its groups'. One that depends on
        an automatic size is `UNDETERMINED`.
        """
        from pybers.drawable.update import findComputedStyle

        return findComputedStyle(self, reference)

    def drawableParagraphStyleComputed(
        self, reference: str | DrawableReference | TextSliceReference
    ) -> ParagraphStyle:
        """Return the paragraph style of a drawable's text, every property resolved.

        Without a slice, the style is the first character's. A slice whose paragraphs
        have different styles is rejected.
        """
        from pybers.drawable.textedits import findDrawableParagraphStyle

        return findDrawableParagraphStyle(self, reference)

    def drawableCharacterStyleComputed(
        self, reference: str | DrawableReference | TextSliceReference
    ) -> CharacterStyle:
        """Return the character style of a drawable's text, every property resolved.

        Without a slice, the style is the first character's. A slice whose spans have
        different styles is rejected.
        """
        from pybers.drawable.textedits import findDrawableCharacterStyle

        return findDrawableCharacterStyle(self, reference)

    def drawablesIterate(self) -> Iterator[tuple[DrawableReference, DrawableOther]]:
        """Yield each drawable but a table with its reference, groups before members."""
        yield from listDrawableReferences(self.name, self.drawables)

    def select(self, selector: SelectorLike) -> tuple[SelectionMatch, ...]:
        """Return what a selector matches on this sheet, read from its tables."""
        from pybers.selection.matching import selectOwnerReferences

        return selectOwnerReferences(self, selector)

    @property
    def tableIdentities(self) -> frozendict[str, str]:
        """Return every table's identity under each name a formula on this sheet uses.

        Every table answers to `Sheet 2::Table 1`. A bare name reaches this sheet's
        table of that name, otherwise the document's only table of that name, which is
        how Numbers shows `Table 1::A1` on Sheet 1 when Sheet 2 holds one too.
        """
        sheets = [self] if self.document is None else self.document.sheets
        return findTableIdentities(sheets, self)

    def tableAdd(
        self, name: str, rows: int, cols: int,
        drawableStyle: DrawableStyle | None = None,
    ) -> Table:
        """Add an empty table of a size at the front, and return it.

        A `left` or `top` its style leaves unset is 0 or below everything on the sheet.
        A name the sheet carries, ignoring case, takes the first free `-1`, `-2` suffix.
        """
        if not isinstance(name, str) or not name:
            raise SelectionError(composeRejection(
                repr(name), "is not a table name", "Give a name of one character or "
                "more", nothingWritten,
            ))
        rejection = findGridSizeRejection(rows, cols)
        if rejection is not None:
            raise SelectionError(rejection)
        taken = {table.name.casefold() for table in self.tables}
        unique = name
        suffix = 0
        while unique.casefold() in taken:
            suffix += 1
            unique = f"{name}-{suffix}"
        table = Table(
            name=unique,
            rowCount=rows,
            colCount=cols,
            identifier=buildTableIdentity(),
            document=self.document,
            _placement=TablePlacement(
                DrawableStyle(
                    zIndex=len(self.tables) + len(self.drawables) + 1, lock=False
                )
            ),
            _tableStyle=applyTableReset(
                blankTableStyle if self.document is None
                else self.document._tableStyleTheme
            ),
        )
        self.tables.append(table)
        if drawableStyle is not None:
            from pybers.drawable.update import applyDrawableStyle, validateDrawableStyle

            try:
                validateDrawableStyle(drawableStyle)
                applyDrawableStyle(
                    [self], [(self, table, table.reference)], drawableStyle,
                    str(table.reference),
                )
            except PybersError:
                self.tables.remove(table)
                raise
        if self.document is not None:
            addTableTextStyle(self.document)
        return table

    def groupAdd(self, selector: SelectorLike) -> DrawableChanges:
        """Join the drawables matched into a new group at the frontmost one's place."""
        from pybers.drawable.grouping import addGroup

        if self.document is None:
            raise SelectionError(composeRejection(
                f"Sheet {self.name!r}", "belongs to no document", notDone=nothingWritten
            ))
        return addGroup(self.document, selector)

    def textBoxAdd(
        self, text: str, drawableStyle: DrawableStyle | None = None,
        paragraphStyle: str | None = None,
    ) -> DrawableTextBox:
        """Add a text box at the front, and return it, sized to its text or to a width.

        A `left` or `top` its style leaves unset is 0 or below everything on the sheet.
        Its text takes the named paragraph style given, or the one a text box inserted
        in Numbers takes.
        """
        from pybers.drawable.textbox import addTextBox

        return addTextBox(self, text, drawableStyle, paragraphStyle)


# The suffix of every Numbers document, a package or a single file alike.
documentSuffix: str = ".numbers"


def addTableTextStyle(document: Document) -> None:
    """Give a document the named style a new table's text follows, if it holds none."""
    from pybers.document._theme import readCreatedStyles

    held = document.styles.paragraphStyles
    if any(each.name == resetParagraphStyleName for each in held):
        return
    document.styles = replace(document.styles, paragraphStyles=(*held, *(
        each for each in readCreatedStyles().paragraphStyles
        if each.name == resetParagraphStyleName
    )))


@dataclass(slots=True)
class Document:
    """The root of the model, and the single handle: every edit is reached through it.

    Named for `TN.DocumentArchive` rather than "workbook", a concept absent from the
    format. The private fields carry the archives this was read from, excluded
    from equality and `repr`, because `save` mutates those rather than rebuilding.
    """

    sheets: list[Sheet] = field(default_factory=list)
    # Frozen, since Numbers shares a named style among every part that uses it.
    styles: DocumentStyles = field(default_factory=DocumentStyles)
    _package: NumbersPackage | None = field(default=None, repr=False, compare=False)
    _sourcePath: Path | None = field(default=None, repr=False, compare=False)
    # Lives for the session alone, since the file has nowhere to keep a zone.
    _timeZone: datetime.tzinfo = field(
        default=machineTimeZone, repr=False, compare=False
    )
    # The document's own locale, which a currency's symbol and placement follow.
    _currencySymbols: frozendict[str, str] = field(
        default_factory=frozendict, repr=False, compare=False
    )
    _currencyPattern: str = field(default="", repr=False, compare=False)
    _localeIdentifier: str | None = field(default=None, repr=False, compare=False)
    # The lines the theme's table preset draws, where a table added here starts.
    _tableStyleTheme: TableStyle = field(
        default=blankTableStyle, repr=False, compare=False
    )
    # Applied by the next save, which holds the archives a removal must rewrite.
    # The package's referrers, read once for every dependents walk until it changes.
    _references: tuple[
        NumbersPackage, ArchiveIndex, ReferenceMap
    ] | None = field(default=None, repr=False, compare=False)
    _styleRemovals: list[tuple[int, str | None]] = field(
        default_factory=list, repr=False, compare=False
    )

    @property
    def localeIdentifier(self) -> str | None:
        """Return the language and region this document shows its values in, `en_IT`.

        None for a document built in memory, which has none until it is saved.
        """
        return self._localeIdentifier

    def localeSet(self, identifier: str) -> LocaleChange:
        """Change the language and region this document shows its values in, `de_DE`.

        The save writes the region as Numbers writes it and marks every formula, so
        Numbers recalculates a result such as `DOLLAR` that depends on it.
        """
        from pybers.document.locale import LocaleChange, findLocaleSymbols

        findLocaleSymbols(identifier)
        change = LocaleChange(self._localeIdentifier, identifier)
        if change.changed:
            self._localeSet(identifier)
        return change

    def _localeSet(self, identifier: str | None) -> None:
        """Hold a region, with the currency symbols and placement pybers has for it.

        A region the table does not hold, read from a file or a JSON form, keeps the
        identifier alone, since only its own document knows its symbols.
        """
        from pybers.document.locale import findLocaleSymbols, locales

        self._localeIdentifier = identifier
        if identifier not in locales:
            return
        symbols = findLocaleSymbols(identifier)
        currencySymbols = symbols["currency_symbols"]
        assert isinstance(currencySymbols, tuple)
        self._currencySymbols = frozendict(currencySymbols)
        self._currencyPattern = str(symbols["currency_pattern"])

    @property
    def currencyPattern(self) -> str:
        """Return where this document's locale places a symbol, `¤` marking it."""
        return self._currencyPattern

    def currencySymbolFind(self, code: str) -> str | None:
        """Return the symbol this document's locale writes a currency with, if any."""
        return self._currencySymbols.get(code)

    @property
    def timeZone(self) -> datetime.tzinfo:
        """Return the zone an aware `datetime` written here is converted to."""
        return self._timeZone

    @timeZone.setter
    def timeZone(self, zone: TimeZoneLike) -> None:
        """Set that zone, as a `tzinfo` or a name `zoneinfo.ZoneInfo` knows."""
        self._timeZone = toTimeZone(zone)

    def sheet(
        self, nameOrPosition: str | int | SheetReference | None = None
    ) -> Sheet:
        """Return a sheet by its name or position, or this document's only sheet.

        Position is the sheet's place in the document's own list, the tab order a
        person sees.
        """
        if not isinstance(nameOrPosition, SheetReference):
            validateNameOrPosition(nameOrPosition, "sheet")
        if isinstance(nameOrPosition, int):
            return selectByPosition(
                self.sheets, nameOrPosition, "sheet", "this document"
            )
        from pybers.selection.matching import findSheet

        return findSheet(self, nameOrPosition)

    def table(self, name: str | TableReference | None = None) -> Table:
        """Return the one table of a name on any sheet, or the document's only table.

        A name two sheets share is rejected, listing both. A `TableReference` naming
        its sheet reaches it.
        """
        from pybers.selection.matching import findTable

        return findTable(self, name)

    def select(self, selector: SelectorLike) -> tuple[SelectionMatch, ...]:
        """Return what a selector matches in this document, as qualified references.

        `Budget::Q*[kind=number]` is every number in the tables on Budget whose
        names start with Q. Nothing is created or changed.
        """
        from pybers.selection.matching import selectOwnerReferences

        return selectOwnerReferences(self, selector)

    def sheetAdd(self, name: str, position: int | None = None) -> Sheet:
        """Add an empty sheet, last or at a position counted from one, and return it.

        Numbers enforces nothing about sheet names, so a duplicate is accepted. The
        sheet reaches the file when the document is saved.
        """
        if not isinstance(name, str) or not name:
            raise SelectionError(composeRejection(
                repr(name), "is not a sheet name", "Give a name of one character or "
                "more", nothingWritten,
            ))
        last = len(self.sheets) + firstPosition
        if position is None:
            position = last
        if (
            not isinstance(position, int)
            or isinstance(position, bool)
            or not firstPosition <= position <= last
        ):
            raise SelectionError(composeRejection(
                f"Position {position!r}",
                "is not valid for a new sheet",
                f"Specify a position from 1 to {last}",
                nothingWritten,
            ))
        sheet = Sheet(name=name, document=self)
        self.sheets.insert(position - firstPosition, sheet)
        return sheet

    def cellSet(
        self,
        selector: SelectorLike,
        value: object = UNCHANGED,
        *,
        format: CellFormat | UNCHANGED = UNCHANGED,
        control: CellControl | None | UNCHANGED = UNCHANGED,
        cellStyle: CellStyle | None | UNCHANGED = UNCHANGED,
        paragraphStyle: (
            str | ParagraphStyle | ParagraphStyleApplied | None | UNCHANGED
        ) = UNCHANGED,
        conflict: CellFormatConflict = CellFormatConflict.REJECT,
        extend: bool = False,
    ) -> CellChanges:
        """Set a value, format, control, cell style or paragraph style on every match.

        A part not given stays as it was, and a style of None removes the cell's own. A
        paragraph style is a named style's name, or a variation over the section's.
        A format that cannot show a value is rejected unless `conflict` says otherwise.
        """
        parts = (value, format, control, cellStyle, paragraphStyle)
        for given in (format, control, paragraphStyle):
            if isinstance(given, Validated):
                given.validate()
        if all(part is UNCHANGED for part in parts):
            raise WriteError(composeRejection(
                "No value, format, control, cell style or paragraph style",
                "was given", "Provide at least one", nothingWritten,
            ))
        if cellStyle is not UNCHANGED and cellStyle is not None:
            if not isinstance(cellStyle, CellStyle):
                raise WriteError(composeRejection(
                    f"A {type(cellStyle).__name__}", "is not a cell style",
                    "Give a `CellStyle`, or None to remove one", nothingWritten,
                ))
            cellStyle.validate()
        return self._cellsWrite(
            selector, value, format=format, control=control,
            cellStyleBuilder=(
                UNCHANGED if cellStyle is UNCHANGED else lambda own: cellStyle
            ),
            paragraphStyleBuilder=self._paragraphStyleSetBuild(paragraphStyle),
            paragraphStated=(
                paragraphStyle if isinstance(paragraphStyle, ParagraphStyle)
                else paragraphStyle.variation
                if isinstance(paragraphStyle, ParagraphStyleApplied) else None
            ),
            conflict=conflict, extend=extend,
        )

    def _paragraphStyleSetBuild(
        self, paragraphStyle: object
    ) -> ParagraphStyleBuilder | UNCHANGED:
        """Return what gives each cell the paragraph style a set asks, or reject it.

        A name follows that named style alone, and a bare variation is stated over the
        section's style and any variation the section holds.
        """
        if paragraphStyle is UNCHANGED:
            return UNCHANGED
        match paragraphStyle:
            case None:
                return lambda own, section: None
            case str():
                applied = ParagraphStyleApplied(paragraphStyle)
            case ParagraphStyleApplied(variation=None | ParagraphStyle()):
                applied = paragraphStyle
            case ParagraphStyle():
                variation = self._variationFontResolve(paragraphStyle)
                return lambda own, section: ParagraphStyleApplied(
                    section.name, resolveParagraphStyle(
                        section.variation or ParagraphStyle(), variation
                    ),
                )
            case _:
                raise WriteError(composeRejection(
                    f"A {type(paragraphStyle).__name__}", "is not a paragraph style",
                    "Give a style's name, a `ParagraphStyle`, a "
                    "`ParagraphStyleApplied`, or None to remove one", nothingWritten,
                ))
        findStyleNamed(self.styles.paragraphStyles, applied.name, "paragraph")
        if applied.variation is not None:
            applied = replace(
                applied, variation=self._variationFontResolve(applied.variation)
            )
        return lambda own, section: applied

    def _cellsWrite(
        self,
        selector: SelectorLike,
        value: object,
        *,
        format: CellFormat | UNCHANGED,
        control: CellControl | None | UNCHANGED,
        cellStyleBuilder: CellStyleBuilder | UNCHANGED,
        paragraphStyleBuilder: ParagraphStyleBuilder | UNCHANGED = UNCHANGED,
        paragraphStated: ParagraphStyle | None = None,
        conflict: CellFormatConflict,
        extend: bool,
    ) -> CellChanges:
        """Write each part given to every matched cell, its styles built per cell.

        The one write path of `cellSet` and the style updates, so each finds its
        cells, skips a formula and reports its changes alike. Where `paragraphStated`,
        what the caller gives, sets a font or features, each cell keeps only those its
        font includes.
        """
        from pybers.selection.matching import findCellTargets, findExtendTarget

        statedBuilder = paragraphStyleBuilder
        if paragraphStyleBuilder is not UNCHANGED and paragraphStated is not None:
            # The validation below reports each cell's skip, so these are not kept.
            paragraphStyleBuilder = self._paragraphFeaturesBuild(
                paragraphStyleBuilder, paragraphStated, "", {}
            )
        targets, skipped = (
            ([findExtendTarget(self, selector)], []) if extend
            else findCellTargets(
                self, selector, slicesSkipped=paragraphStyleBuilder is UNCHANGED
            )
        )
        writing: list[tuple[Table, CellAddress, CellFormat | UNCHANGED]] = []
        for table, address in targets:
            cell = table.cells.get(address)
            if value is not UNCHANGED and cell is not None and cell.formula is not None:
                skipped.append(PartSkip(str(cell.reference), "holds a formula"))
                continue
            asked = format
            current = None if cell is None else cell.value
            after = current if value is UNCHANGED else findWrittenValue(
                value, address, self.timeZone, current
            )
            where = CellReference(address.row, address.col, table=table.reference)
            if control is not UNCHANGED and control is not None:
                raise WriteError(
                    findControlRejection(cell, where, control, asked, after)
                )
            controlAfter = (
                (None if cell is None else cell.presentation.control)
                if control is UNCHANGED else control
            )
            if asked is not UNCHANGED:
                misfit = findFormatMisfit(cell, where, asked, after)
                if misfit is not None and conflict is CellFormatConflict.REJECT:
                    raise WriteError(misfit)
                if misfit is not None:
                    asked = CellFormatAutomatic()
                    skipped.append(PartSkip(
                        str(where), "takes automatic, as the format given cannot show "
                        "its value",
                    ))
                rejection = findFormatRejection(cell, where, asked, after, controlAfter)
                if rejection is not None:
                    raise WriteError(rejection)
            if cellStyleBuilder is not UNCHANGED:
                built = cellStyleBuilder(None if cell is None else cell.cellStyle)
                part = None if built is None else findUnwritablePart(built)
                if part is not None:
                    raise WriteError(composeRejection(
                        str(where), f"holds {part}, and writing it is not supported",
                        "Set its whole style instead", nothingWritten,
                    ))
            if statedBuilder is not UNCHANGED:
                applied = statedBuilder(
                    None if cell is None else cell.paragraphStyle,
                    table.cellParagraphStyleInheritedFind(address),
                )
                skip = None if paragraphStated is None else (
                    self._paragraphFeaturesReduce(
                        applied, paragraphStated, str(where)
                    )[1]
                )
                if skip is not None:
                    skipped.append(skip)
            writing.append((table, address, asked))
        if (
            statedBuilder is not UNCHANGED and paragraphStated is not None
            and not extend
        ):
            skipped += self._paragraphSlicesValidate(
                selector, statedBuilder, paragraphStated
            )
        changes: list[CellChange] = []
        for table, address, asked in writing:
            rowsAdded = max(0, address.row - table.rowCount)
            colsAdded = max(0, address.col - table.colCount)
            if rowsAdded:
                table.rowAdd(table.rowCount + 1, rowsAdded)
            if colsAdded:
                table.columnAdd(table.colCount + 1, colsAdded)
            cell = table.cell(address)
            change = (
                cell._valueSet(value) if value is not UNCHANGED
                else CellChange(
                    cell.reference, cell.value, cell.value, cell.kind, cell.kind,
                    cell.presentation.format, cell.presentation.format,
                    cell.presentation.control, cell.presentation.control,
                )
            )
            styleBefore, paragraphBefore = cell.cellStyle, cell.paragraphStyle
            if control is not UNCHANGED:
                cell._controlRequest(control)
            if asked is not UNCHANGED:
                cell._formatRequest(asked)
            if cellStyleBuilder is not UNCHANGED:
                cell._cellStyleRequest(cellStyleBuilder(cell.cellStyle))
            richBefore = cell.richText
            if paragraphStyleBuilder is not UNCHANGED:
                section = table.cellParagraphStyleInheritedFind(address)
                own = cell.paragraphStyle
                if richBefore is not None:
                    self._richTextApply(
                        cell, section, None, paragraphStyleBuilder, None
                    )
                else:
                    cell._paragraphStyleRequest(self._paragraphStyleReduce(
                        paragraphStyleBuilder(own, section), own, section
                    ))
            changes.append(replace(
                change, formatAfter=cell.presentation.format,
                controlAfter=cell.presentation.control,
                cellStyleBefore=styleBefore, cellStyleAfter=cell.cellStyle,
                paragraphStyleBefore=paragraphBefore,
                paragraphStyleAfter=cell.paragraphStyle,
                richTextBefore=richBefore, richTextAfter=cell.richText,
                rowsAdded=rowsAdded, colsAdded=colsAdded,
            ))
        if paragraphStyleBuilder is not UNCHANGED and not extend:
            sliced = self._paragraphSlicesWrite(selector, paragraphStyleBuilder)
            changes += sliced
        return CellChanges(tuple(changes), tuple(skipped))

    def _paragraphFeaturesBuild(
        self, build: ParagraphStyleBuilder, stated: ParagraphStyle, place: str,
        found: dict[PartSkip, None],
    ) -> ParagraphStyleBuilder:
        """Return `build` keeping only the features each font includes, noting skips."""
        def applyParagraphFeatures(
            own: ParagraphStyleApplied | None, section: ParagraphStyleApplied
        ) -> ParagraphStyleApplied | None:
            applied, skip = self._paragraphFeaturesReduce(
                build(own, section), stated, place
            )
            if skip is not None:
                found[skip] = None
            return applied
        return applyParagraphFeatures

    def _spanFeaturesBuild(
        self, build: SpanStyleBuilder, stated: CharacterStyle, place: str,
        found: dict[PartSkip, None],
    ) -> SpanStyleBuilder:
        """Return `build` keeping only the features each span's font includes."""
        def applySpanFeatures(
            paragraph: ParagraphStyleApplied, style: CharacterStyleApplied | None
        ) -> CharacterStyleApplied | None:
            applied, skip = self._spanFeaturesReduce(
                paragraph, build(paragraph, style), stated, place
            )
            if skip is not None:
                found[skip] = None
            return applied
        return applySpanFeatures

    def _paragraphFeaturesReduce(
        self, applied: ParagraphStyleApplied | None, stated: ParagraphStyle, place: str
    ) -> tuple[ParagraphStyleApplied | None, PartSkip | None]:
        """Return a part's paragraph style keeping only the features its font includes.

        A feature `stated` gives that the font lacks is rejected, and the skip reports
        any dropped, at `place`.
        """
        if applied is None or applied.variation is None:
            return applied, None
        variation = applied.variation
        shown = resolveParagraphStyle(
            findAppliedNamed(self.styles, applied).properties, variation
        )
        included = resolveFeaturesIncluded(shown, stated, place)
        validateNumeralsDrawn(replace(shown, fontVariant=included.fontVariant), stated)
        if included.fontVariant is shown.fontVariant:
            return applied, included.skipped
        kept = replace(variation, fontVariant=included.fontVariant or INITIAL)
        return replace(applied, variation=kept), included.skipped

    def _spanFeaturesReduce(
        self, paragraph: ParagraphStyleApplied, style: CharacterStyleApplied | None,
        stated: CharacterStyle, place: str,
    ) -> tuple[CharacterStyleApplied | None, PartSkip | None]:
        """Return a span's character style keeping only the features its font includes.

        As `_paragraphFeaturesReduce` decides for a paragraph, with the span's font
        found through its paragraph and named style.
        """
        if style is None or style.variation is None:
            return style, None
        beneath = resolveParagraphStyle(
            findAppliedNamed(self.styles, paragraph).properties, paragraph.variation
        )
        named = findStyleNamed(self.styles.characterStyles, style.name, "character")[1]
        shown = resolveRunStyle(beneath, named.properties, style.variation)
        included = resolveFeaturesIncluded(shown, stated, place)
        validateNumeralsDrawn(replace(shown, fontVariant=included.fontVariant), stated)
        if included.fontVariant is shown.fontVariant:
            return style, included.skipped
        kept = replace(style.variation, fontVariant=included.fontVariant or INITIAL)
        return replace(style, variation=kept), included.skipped

    def _paragraphSlicesWrite(
        self, selector: SelectorLike, build: ParagraphStyleBuilder
    ) -> list[CellChange]:
        """Give each paragraph that a selected slice overlaps the style `build` returns.

        Plain text becomes rich text where its paragraphs then differ, as `117c` J
        shows (findings-04-text.md).
        """
        changes: list[CellChange] = []
        for cell, section, textSlice in self._paragraphSlicesFind(selector):
            before, paragraphBefore = cell.richText, cell.paragraphStyle
            self._richTextApply(cell, section, textSlice, build, None)
            changes.append(buildTextChange(cell, before, paragraphBefore))
        return changes

    def _paragraphSlicesFind(
        self, selector: SelectorLike
    ) -> Iterator[tuple[Cell, ParagraphStyleApplied, slice]]:
        """Yield each slice of text a selector selects, with its cell and section style.

        The one choice of the slices a paragraph style reaches, for its validation and
        its write alike.
        """
        from pybers.selection.matching import findTextTargets

        for table, address, textSlice in findTextTargets(self, selector)[0]:
            cell = table.cells.get(address)
            if textSlice is None or cell is None or cell.formula is not None or (
                not isinstance(cell.value, str)
            ):
                continue
            yield cell, table.cellParagraphStyleInheritedFind(address), textSlice

    def _paragraphSlicesValidate(
        self, selector: SelectorLike, build: ParagraphStyleBuilder,
        stated: ParagraphStyle,
    ) -> list[PartSkip]:
        """Return the skips the features of each selected slice's paragraphs report.

        Run before any slice is written, so a rejection leaves every cell as it was,
        and each skip names the slice whose paragraph lost a feature.
        """
        found: dict[PartSkip, None] = {}
        for cell, section, textSlice in self._paragraphSlicesFind(selector):
            text = cell.value if isinstance(cell.value, str) else ""
            richText = cell.richText or buildPlainRichText(
                text, cell.paragraphStyle or section
            )
            place = str(TextSliceReference(
                cell.reference, textSlice.start, textSlice.stop
            ))
            for paragraph, where in findParagraphSlices(richText):
                if not isPartReached(where, textSlice):
                    continue
                skip = self._paragraphFeaturesReduce(
                    build(paragraph.paragraphStyle, section), stated, place
                )[1]
                if skip is not None:
                    found[skip] = None
        return list(found)

    def trackStyleUpdate(
        self, selector: SelectorLike, trackStyle: TrackStyle
    ) -> TrackChanges:
        """Set the height, width or visibility of every row and column matched.

        `TrackStyle(height=30)` sizes each row and `TrackStyle(width=90)` each column.
        `TrackStyle(TrackVisibility.COLLAPSE)` hides each. Showing one that only a
        filter, a category or a pivot hides is rejected, and any other part skipped.
        """
        from pybers.table.trackedits import updateTrackStyles

        return updateTrackStyles(self, selector, trackStyle)

    def drawableStyleUpdate(
        self, selector: SelectorLike, drawableStyle: DrawableStyle
    ) -> DrawableChanges:
        """Change each property `drawableStyle` states on every matched drawable.

        A property a drawable's type lacks is reported as skipped, and the others still
        apply to it.
        """
        from pybers.drawable.update import updateDrawableStyles

        return updateDrawableStyles(self, selector, drawableStyle)

    def drawableRemove(self, selector: SelectorLike) -> DrawableChanges:
        """Remove every matching drawable except tables, a group with its members.

        Saving then removes an image's file once no other drawable uses it.
        """
        from pybers.drawable.removal import removeDrawables

        return removeDrawables(self, selector)

    def drawablesMove(
        self, selector: SelectorLike, destination: SelectorLike
    ) -> DrawableChanges:
        """Move each matching drawable into a sheet or a group, keeping its position.

        Moving every drawable out of a group ungroups it, and a group left empty goes.
        """
        from pybers.drawable.grouping import moveDrawables

        return moveDrawables(self, selector, destination)

    def drawableSet(
        self, selector: SelectorLike, text: str | UNCHANGED = UNCHANGED, *,
        paragraphStyle: (
            str | ParagraphStyle | ParagraphStyleApplied | UNCHANGED
        ) = UNCHANGED,
    ) -> DrawableChanges:
        """Set the text or paragraph style, or both, of matching text boxes and shapes.

        New text keeps the style of the first paragraph it replaces. Provide a paragraph
        style by name, or as properties that override each paragraph's named style.
        """
        from pybers.drawable.textedits import setDrawables

        return setDrawables(self, selector, text, paragraphStyle)

    def drawableParagraphStyleUpdate(
        self, selector: SelectorLike, properties: ParagraphStyle
    ) -> DrawableChanges:
        """Change the given properties on every matching paragraph.

        Each property overrides the paragraph's named style.
        """
        from pybers.drawable.textedits import applyTextStyles

        build, stated = self._paragraphUpdateBuild(properties)
        return applyTextStyles(
            self, selector, buildParagraphStyle=build, paragraphStated=stated
        )

    def drawableParagraphStylePropertyRemove(
        self, selector: SelectorLike, styleProperty: ParagraphStyleProperty
    ) -> DrawableChanges:
        """Clear one overridden property from every matching paragraph."""
        from pybers.drawable.textedits import applyTextStyles

        return applyTextStyles(
            self, selector,
            buildParagraphStyle=buildParagraphPropertyRemoval(styleProperty),
        )

    def drawableCharacterStyleSet(
        self, selector: SelectorLike,
        characterStyle: str | CharacterStyle | CharacterStyleApplied | None,
    ) -> DrawableChanges:
        """Replace the character style of the matching text, or remove it with None."""
        from pybers.drawable.textedits import applyTextStyles

        return applyTextStyles(
            self, selector, buildSpan=self._characterSetBuild(characterStyle)
        )

    def drawableCharacterStyleUpdate(
        self, selector: SelectorLike, properties: CharacterStyle
    ) -> DrawableChanges:
        """Change the given character properties on the matching text."""
        from pybers.drawable.textedits import applyTextStyles

        span, paragraph, stated = self._characterUpdateBuild(properties)
        return applyTextStyles(
            self, selector, buildSpan=span, buildWholeStyle=paragraph,
            characterStated=stated,
        )

    def drawableCharacterStylePropertyRemove(
        self, selector: SelectorLike, styleProperty: ParagraphStyleProperty
    ) -> DrawableChanges:
        """Clear one character property from the matching text."""
        from pybers.drawable.textedits import applyTextStyles

        span, paragraph = buildCharacterPropertyRemoval(styleProperty)
        return applyTextStyles(
            self, selector, buildSpan=span, buildWholeStyle=paragraph
        )

    def cellStyleUpdate(
        self, selector: SelectorLike, cellStyle: CellStyle, *, extend: bool = False
    ) -> CellChanges:
        """Change each property `cellStyle` states on every matched cell, and no other.

        Where `cellSet` replaces a cell's whole style, a property None here keeps what
        each cell states, as `dict.update` keeps a key it is not given.
        """
        if not isinstance(cellStyle, CellStyle):
            raise WriteError(composeRejection(
                f"A {type(cellStyle).__name__}", "is not a cell style",
                "Give a `CellStyle`", nothingWritten,
            ))
        if cellStyle == CellStyle():
            raise WriteError(composeRejection(
                "The cell style given",
                "states no property",
                "State at least one property",
                nothingWritten,
            ))
        cellStyle.validate()
        return self._cellsWrite(
            selector, UNCHANGED, format=UNCHANGED, control=UNCHANGED,
            cellStyleBuilder=lambda own: (
                cellStyle if own is None else updateStyles(cellStyle, own)
            ),
            conflict=CellFormatConflict.REJECT, extend=extend,
        )

    def cellStylePropertyRemove(
        self, selector: SelectorLike, styleProperty: CellStyleProperty,
        *, extend: bool = False,
    ) -> CellChanges:
        """Clear one property from every matched cell's own style, keeping the rest.

        The cell then shows what its table states for that property.
        """
        styleProperty = findEnumMember(
            styleProperty, CellStyleProperty, "a cell style property"
        )
        return self._cellsWrite(
            selector, UNCHANGED, format=UNCHANGED, control=UNCHANGED,
            cellStyleBuilder=lambda own: (
                None if own is None else replace(own, **{styleProperty.fieldName: None})
            ),
            conflict=CellFormatConflict.REJECT, extend=extend,
        )

    def _variationFontResolve[StyleT: (ParagraphStyle, CharacterStyle)](
        self, variation: StyleT
    ) -> StyleT:
        """Return a caller's variation stating both flags of any font it names.

        An inherited flag would overrule the font otherwise (findings-04-text.md), so
        each comes from this document's evidence, else the typefaces pybers knows.
        Only a caller's variation is resolved, never one Numbers wrote.
        """
        # Imported here, as `save` imports the writer, so the model loads alone.
        from pybers.style._write import resolveStyleFont

        try:
            return resolveStyleFont(self._fontBoldApply(variation))
        except TextStyleError as exc:
            raise WriteError(
                composeWithheldRejection(exc.message, nothingWritten)
            ) from exc

    def _paragraphStyleReduce(
        self, asked: ParagraphStyleApplied | None, own: ParagraphStyleApplied | None,
        section: ParagraphStyleApplied,
    ) -> ParagraphStyleApplied | None:
        """Return what a cell must state to show `asked`, keeping what shows it already.

        The one place a variation loses what its named style already states, and a cell
        showing the same properties through the same named style keeps its own, so
        setting what a cell shows writes nothing.
        """
        if asked is None:
            return None
        named = findAppliedNamed(self.styles, asked)
        reduced = ParagraphStyleApplied(
            named.name, findTextOverrides(asked.variation, named.properties),
            named._identifier,
        )
        shown = resolveParagraphStyle(named.properties, reduced.variation)
        for held, kept in ((own, own), (section, None)):
            if held is not None and held.name == named.name and (
                shown == resolveParagraphStyle(
                    findAppliedNamed(self.styles, held).properties, held.variation
                )
            ):
                return kept
        return reduced

    def cellParagraphStyleUpdate(
        self, selector: SelectorLike, properties: ParagraphStyle, *,
        extend: bool = False,
    ) -> CellChanges:
        """Change each property `properties` states on every matched cell, and no other.

        Each becomes an override of the named style the cell follows, its own or its
        section's, and every other property still follows that style.
        """
        build, stated = self._paragraphUpdateBuild(properties)
        return self._cellsWrite(
            selector, UNCHANGED, format=UNCHANGED, control=UNCHANGED,
            cellStyleBuilder=UNCHANGED, paragraphStyleBuilder=build,
            paragraphStated=stated,
            conflict=CellFormatConflict.REJECT, extend=extend,
        )

    def _paragraphUpdateBuild(
        self, properties: ParagraphStyle
    ) -> tuple[ParagraphStyleBuilder, ParagraphStyle]:
        """Return the edit that changes the given properties, and those properties."""
        validateStyleStated(properties, ParagraphStyle, "paragraph")
        stated = self._variationFontResolve(properties)
        return lambda own, section: updateStyleApplied(own or section, stated), stated

    def cellParagraphStylePropertyRemove(
        self, selector: SelectorLike, styleProperty: ParagraphStyleProperty,
        *, extend: bool = False,
    ) -> CellChanges:
        """Clear one property from every matched cell's variation, keeping the rest.

        The cell then shows what its named style states for that property.
        """
        return self._cellsWrite(
            selector, UNCHANGED, format=UNCHANGED, control=UNCHANGED,
            cellStyleBuilder=UNCHANGED,
            paragraphStyleBuilder=buildParagraphPropertyRemoval(styleProperty),
            conflict=CellFormatConflict.REJECT, extend=extend,
        )

    def cellCharacterStyleSet(
        self, selector: SelectorLike,
        characterStyle: str | CharacterStyle | CharacterStyleApplied | None,
    ) -> CellChanges:
        """Give the text a selector reaches a character style, replacing its old one.

        A name applies that named style with no variation. A `CharacterStyle` is applied
        as a variation of the style `None`. None returns the text to its paragraph's
        style.
        """
        return self._textWrite(selector, self._characterSetBuild(characterStyle))

    def _characterSetBuild(self, characterStyle: object) -> SpanStyleBuilder:
        """Return the edit that applies a character style to a span."""
        match characterStyle:
            case None:
                applied = None
            case str():
                applied = CharacterStyleApplied(characterStyle)
            case CharacterStyle():
                characterStyle.validate()
                applied = CharacterStyleApplied(
                    noStyleName, self._variationFontResolve(characterStyle)
                )
            case CharacterStyleApplied():
                characterStyle.validate()
                applied = characterStyle
                if characterStyle.variation is not None:
                    applied = replace(applied, variation=self._variationFontResolve(
                        characterStyle.variation
                    ))
            case _:
                raise WriteError(composeRejection(
                    f"A {type(characterStyle).__name__}", "is not a character style",
                    "Give a style's name, a `CharacterStyle`, a "
                    "`CharacterStyleApplied`, or None to remove one", nothingWritten,
                ))
        if applied is not None:
            findStyleNamed(self.styles.characterStyles, applied.name, "character")
        return lambda paragraph, style: applied

    def cellCharacterStyleUpdate(
        self, selector: SelectorLike, properties: CharacterStyle
    ) -> CellChanges:
        """Change each property given on the text a selector reaches, and no other.

        Set over a cell's whole text, a property changes its paragraphs' variation,
        as Numbers stores it (findings-04-text.md).
        """
        return self._textWrite(selector, *self._characterUpdateBuild(properties))

    def _characterUpdateBuild(
        self, properties: CharacterStyle
    ) -> tuple[SpanStyleBuilder, ParagraphStyleBuilder, CharacterStyle]:
        """Return the edits for a span and a paragraph, and the resolved properties."""
        validateStyleStated(properties, CharacterStyle, "character")
        stated = self._variationFontResolve(properties)
        return (
            lambda paragraph, style: updateStyleApplied(
                style or CharacterStyleApplied(noStyleName), stated
            ),
            lambda own, section: updateStyleApplied(
                own or section, toParagraphStyle(stated)
            ),
            stated,
        )

    def cellCharacterStylePropertyRemove(
        self, selector: SelectorLike, styleProperty: ParagraphStyleProperty
    ) -> CellChanges:
        """Clear one character property from the text a selector reaches.

        The text then shows its named styles' value for that property.
        """
        return self._textWrite(
            selector, *buildCharacterPropertyRemoval(styleProperty)
        )

    def _textWrite(
        self, selector: SelectorLike, buildSpan: SpanStyleBuilder,
        buildParagraphStyle: ParagraphStyleBuilder | None = None,
        stated: CharacterStyle | None = None,
    ) -> CellChanges:
        """Style the text each target holds, and return each cell's change.

        Every character style call writes through here. A property changed over a
        cell's whole text changes its paragraphs, and text left uniform is plain again.
        Where `stated` gives a font or features, each span keeps only those its font
        includes.
        """
        from pybers.selection.matching import findTextTargets

        targets, skipped = findTextTargets(self, selector)
        changes: list[CellChange] = []
        for table, address, textSlice in targets:
            cell = table.cells.get(address)
            where = CellReference(address.row, address.col, table=table.reference)
            if cell is not None and cell.formula is not None:
                skipped.append(PartSkip(str(where), "holds a formula"))
                continue
            if cell is None or not isinstance(cell.value, str) or not cell.value:
                skipped.append(PartSkip(str(where), "holds no text"))
                continue
            text = cell.value
            start, end = (0, len(text)) if textSlice is None else (
                textSlice.start, textSlice.stop
            )
            section = table.cellParagraphStyleInheritedFind(address)
            before, paragraphBefore = cell.richText, cell.paragraphStyle
            whole = (start, end) == (0, len(text))
            found: dict[PartSkip, None] = {}
            self._richTextApply(
                cell, section, slice(start, end),
                None if not whole or buildParagraphStyle is None
                else buildParagraphStyle if stated is None
                else self._paragraphFeaturesBuild(
                    buildParagraphStyle, toParagraphStyle(stated), str(where), found
                ),
                buildSpan if stated is None
                else self._spanFeaturesBuild(buildSpan, stated, str(where), found),
            )
            skipped += found
            changes.append(buildTextChange(cell, before, paragraphBefore))
        return CellChanges(tuple(changes), tuple(skipped))

    def _richTextApply(
        self, cell: Cell, section: ParagraphStyleApplied, within: slice | None,
        buildParagraphStyle: ParagraphStyleBuilder | None,
        buildSpan: SpanStyleBuilder | None,
    ) -> None:
        """Restyle the paragraphs and spans of a cell's text that a slice reaches.

        Every text styling call ends here. Each span keeps only the overrides that
        change its appearance. Text left with no styled span and one paragraph style is
        plain again, as Numbers stores it (findings-04-text.md). No slice means the
        whole text.
        """
        text = cell.value if isinstance(cell.value, str) else ""
        richText = cell.richText or buildPlainRichText(
            text, cell.paragraphStyle or section
        )
        styled = self._richTextStylesApply(
            richText, within, buildParagraphStyle, buildSpan, section
        )
        if isTextPlain(styled):
            cell._richTextRequest(None, self._paragraphStyleReduce(
                styled.paragraphs[0].paragraphStyle, cell.paragraphStyle, section
            ))
        else:
            cell._richTextRequest(styled, None)

    def _richTextStylesApply(
        self, richText: RichText, within: slice | None,
        buildParagraphStyle: ParagraphStyleBuilder | None,
        buildSpan: SpanStyleBuilder | None,
        section: ParagraphStyleApplied | None = None,
    ) -> RichText:
        """Return rich text with new styles for the paragraphs and spans in a slice.

        Cells and drawables share this implementation. `section` is the style a cell
        inherits from its table, and is omitted for a drawable, which inherits none.
        With no slice, all of the text is styled.
        """
        if buildParagraphStyle is not None:
            build = buildParagraphStyle

            def applyStyle(style: ParagraphStyleApplied) -> ParagraphStyleApplied:
                base = section or replace(style, variation=None)
                return self._paragraphStyleReduce(
                    build(style, base), None, base
                ) or base

            richText = applyParagraphStyles(richText, within, applyStyle)
        if buildSpan is not None:
            richText = applySpanStyles(
                richText, within or slice(0, len(richText.text)), buildSpan
            )
        return self._spansReduce(richText)

    def _spansReduce(self, richText: RichText) -> RichText:
        """Return rich text in which each span keeps only the overrides that change it.

        This is the one place an override equal to what underlies it is dropped.
        Setting a style the text already displays therefore changes nothing.
        """

        def reduceStyle(
            paragraph: ParagraphStyleApplied, style: CharacterStyleApplied | None
        ) -> CharacterStyleApplied | None:
            if style is None:
                return None
            named = findStyleNamed(
                self.styles.characterStyles, style.name, "character"
            )[1]
            shown = resolveParagraphStyle(
                findAppliedNamed(self.styles, paragraph).properties,
                paragraph.variation,
            )
            beneath = resolveRunStyle(shown, named.properties, None)
            variation = findTextOverrides(style.variation, beneath)
            if variation is None and style.name == noStyleName:
                return None
            return CharacterStyleApplied(style.name, variation, named._identifier)

        return applySpanStyles(richText, slice(0, len(richText.text)), reduceStyle)

    def cellBordersSet(
        self,
        selector: SelectorLike,
        position: CellBorderPosition,
        *,
        style: CellBorderStyle | None = CellBorderStyle.SOLID,
        width: Decimal | int | None = None,
        color: Color | None = None,
    ) -> CellChanges:
        """Draw borders at a position of one block of cells, or remove them with None.

        A style given alone draws 0.35pt black, as Numbers does, and `HIDDEN` draws
        nothing and hides the table's line. Both facing sides of every edge are set.
        """
        from pybers.selection.matching import findBlockTarget

        stroke = None
        position = findEnumMember(position, CellBorderPosition, "a border position")
        if style is not None:
            style = findEnumMember(style, CellBorderStyle, "a border style")
        if style in (None, CellBorderStyle.HIDDEN) and (
            width is not None or color is not None
        ):
            effect = "removes the borders" if style is None else "draws no line"
            raise WriteError(composeRejection(
                f"A style of {style}",
                f"{effect}. It takes no width or color",
                "Omit the width and the color",
                nothingWritten,
            ))
        if isinstance(width, bool) or not isinstance(width, Decimal | int | None):
            raise WriteError(composeRejection(
                repr(width), "is not a border width",
                "Provide a width in points as a `Decimal` or an `int`", nothingWritten,
            ))
        if style is not None:
            try:
                stroke = buildBorderStroke(
                    style, borderWidthOffered if width is None else width,
                    Color.black if color is None else color,
                )
            except StrokeError as exc:
                raise WriteError(
                    composeWithheldRejection(exc.message, nothingWritten)
                ) from exc
        table, block = findBlockTarget(self, selector, "border")
        block = findMergedBlock(table, block)
        before = {
            address: table._bordersRead(address)
            for address in findBlockRing(table, block) if table.isAddressable(address)
        }
        drawn = set(applyBlockBorders(table, block, position, stroke))
        changes = []
        for address, held in before.items():
            cell = table.cell(address) if address in drawn or block.covers(
                address
            ) else None
            if cell is None or (not block.covers(address) and cell.borders == held):
                continue
            changes.append(CellChange(
                cell.reference, cell.value, cell.value, cell.kind, cell.kind,
                cell.presentation.format, cell.presentation.format,
                cell.presentation.control, cell.presentation.control,
                bordersBefore=held, bordersAfter=cell.borders,
            ))
        return CellChanges(tuple(changes))

    def paragraphStyleAdd(
        self, name: str, properties: ParagraphStyle, *, source: str
    ) -> ParagraphStyleChange:
        """Create a named paragraph style from the named paragraph style `source`.

        Each property `properties` leaves None is copied from `source`, and
        Numbers lists the new style in its paragraph style menu.
        """
        if not isinstance(properties, ParagraphStyle):
            raise WriteError(composeRejection(
                f"A {type(properties).__name__}", "is not a paragraph style",
                "Give a `ParagraphStyle`", nothingWritten,
            ))
        properties.validate()
        properties = self._fontBoldApply(properties)
        held = self.styles.paragraphStyles
        validateStyleName(name, [each.name for each in held], "paragraph")
        _, base = findStyleNamed(held, source, "paragraph")
        merged, skipped = self._namedFeaturesReduce(
            updateTextStyle(base.properties, properties), properties,
            NamedStyleKind.PARAGRAPH, name,
        )
        named = ParagraphStyleNamed(name, merged, True, _overrideCount=(
            base._overrideCount + countAddedProperties(base.properties, merged)
        ))
        self.styles = replace(self.styles, paragraphStyles=(*held, named))
        return ParagraphStyleChange(None, named, skipped)

    def characterStyleAdd(
        self, name: str, properties: CharacterStyle
    ) -> CharacterStyleChange:
        """Create a named character style stating only `properties`.

        Each property it leaves None comes from the text it is applied to, and
        Numbers lists the new style in its character style menu.
        """
        if not isinstance(properties, CharacterStyle):
            raise WriteError(composeRejection(
                f"A {type(properties).__name__}", "is not a character style",
                "Give a `CharacterStyle`", nothingWritten,
            ))
        properties.validate()
        properties = self._fontBoldApply(properties)
        held = self.styles.characterStyles
        validateStyleName(name, [each.name for each in held], "character")
        stated, skipped = self._namedFeaturesReduce(
            properties, properties, NamedStyleKind.CHARACTER, name
        )
        named = CharacterStyleNamed(
            name, stated, True, _overrideCount=countStatedProperties(stated)
        )
        self.styles = replace(self.styles, characterStyles=(*held, named))
        return CharacterStyleChange(None, named, skipped)

    def paragraphStyleUpdate(
        self, name: str, properties: ParagraphStyle
    ) -> ParagraphStyleChange:
        """Change the properties `properties` states on a named paragraph style.

        A property it leaves None is kept, and every cell and paragraph using
        the style shows the change.
        """
        if not isinstance(properties, ParagraphStyle):
            raise WriteError(composeRejection(
                f"A {type(properties).__name__}", "is not a paragraph style",
                "Give a `ParagraphStyle`", nothingWritten,
            ))
        properties.validate()
        properties = self._fontBoldApply(properties)
        held = self.styles.paragraphStyles
        position, before = findStyleNamed(held, name, "paragraph")
        merged, skipped = self._namedFeaturesReduce(
            updateTextStyle(before.properties, properties), properties,
            NamedStyleKind.PARAGRAPH, name,
        )
        after = replace(before, properties=merged, _overrideCount=(
            before._overrideCount + countAddedProperties(before.properties, merged)
        ))
        self.styles = replace(
            self.styles, paragraphStyles=(*held[:position], after, *held[position + 1:])
        )
        return ParagraphStyleChange(before, after, skipped)

    def characterStyleUpdate(
        self, name: str, properties: CharacterStyle
    ) -> CharacterStyleChange:
        """Change the properties `properties` states on a named character style.

        A property it leaves None is kept, and every span of text using the style
        shows the change.
        """
        if not isinstance(properties, CharacterStyle):
            raise WriteError(composeRejection(
                f"A {type(properties).__name__}", "is not a character style",
                "Give a `CharacterStyle`", nothingWritten,
            ))
        properties.validate()
        properties = self._fontBoldApply(properties)
        held = self.styles.characterStyles
        position, before = findStyleNamed(held, name, "character")
        merged, skipped = self._namedFeaturesReduce(
            updateTextStyle(before.properties, properties), properties,
            NamedStyleKind.CHARACTER, name,
        )
        after = replace(before, properties=merged, _overrideCount=(
            before._overrideCount + countAddedProperties(before.properties, merged)
        ))
        self.styles = replace(
            self.styles, characterStyles=(*held[:position], after, *held[position + 1:])
        )
        return CharacterStyleChange(before, after, skipped)

    def paragraphStyleRename(self, name: str, newName: str) -> ParagraphStyleChange:
        """Rename a named paragraph style, keeping its properties and its menu position.
        """
        held = self.styles.paragraphStyles
        position, before = findStyleNamed(held, name, "paragraph")
        if newName != name:
            validateStyleName(newName, [each.name for each in held], "paragraph")
        after = replace(before, name=newName)
        self.styles = replace(
            self.styles, paragraphStyles=(*held[:position], after, *held[position + 1:])
        )
        self._textStyleUsersSet(before, after)
        return ParagraphStyleChange(before, after)

    def characterStyleRename(self, name: str, newName: str) -> CharacterStyleChange:
        """Rename a named character style, keeping its properties and its menu position.
        """
        held = self.styles.characterStyles
        position, before = findStyleNamed(held, name, "character")
        if newName != name:
            validateStyleName(newName, [each.name for each in held], "character")
        after = replace(before, name=newName)
        self.styles = replace(
            self.styles, characterStyles=(*held[:position], after, *held[position + 1:])
        )
        self._textStyleUsersSet(before, after)
        return CharacterStyleChange(before, after)

    def paragraphStyleRemove(
        self, name: str, replacement: str | None = None
    ) -> ParagraphStyleNamed:
        """Remove a named paragraph style and return it.

        A style in use needs `replacement`, another paragraph style that each
        user of the removed one then takes, as Numbers requires. Without one,
        the call is rejected and names each user.
        """
        held = self.styles.paragraphStyles
        position, removed = findStyleNamed(held, name, "paragraph")
        self._styleRemoveValidate(removed, replacement, [each.name for each in held])
        self.styles = replace(
            self.styles, paragraphStyles=(*held[:position], *held[position + 1:])
        )
        if replacement is not None:
            _, taking = findStyleNamed(
                self.styles.paragraphStyles, replacement, "paragraph"
            )
            self._textStyleUsersSet(removed, taking)
        if removed._identifier is not None:
            self._styleRemovals.append((removed._identifier, replacement))
        return removed

    def characterStyleRemove(
        self, name: str, replacement: str | None = None
    ) -> CharacterStyleNamed:
        """Remove a named character style and return it.

        A style in use needs `replacement`, another character style that each
        span of text using the removed one then takes, as Numbers requires.
        Without one, the call is rejected and lists each span of text using it.
        """
        held = self.styles.characterStyles
        position, removed = findStyleNamed(held, name, "character")
        self._styleRemoveValidate(removed, replacement, [each.name for each in held])
        self.styles = replace(
            self.styles, characterStyles=(*held[:position], *held[position + 1:])
        )
        if replacement is not None:
            _, taking = findStyleNamed(
                self.styles.characterStyles, replacement, "character"
            )
            self._textStyleUsersSet(removed, taking)
        if removed._identifier is not None:
            self._styleRemovals.append((removed._identifier, replacement))
        return removed

    def _styleRemoveValidate(
        self, removed: ParagraphStyleNamed | CharacterStyleNamed,
        replacement: str | None, held: Sequence[str],
    ) -> None:
        """Reject a removal that Numbers would not allow.

        `replacement` must be another style of the same kind. A theme style of a
        document never saved cannot be removed, since its archive does not exist
        until the first save, and a style in use cannot be removed without a
        replacement.
        """
        kind = "paragraph" if isinstance(removed, ParagraphStyleNamed) else "character"
        if replacement is not None:
            if replacement == removed.name:
                raise WriteError(composeRejection(
                    f"The {kind} style {removed.name!r}", "cannot replace itself",
                    f"Give another {kind} style as its replacement", nothingWritten,
                ))
            if replacement not in held:
                raise composeChoiceRejection(
                    WriteError, replacement, f"a {kind} style in this document",
                    [each for each in held if each != removed.name], nothingWritten,
                )
        if self._package is None:
            # Imported here, as `save` imports the writer, so the model loads alone.
            from pybers.document._theme import readCreatedStyles

            created = readCreatedStyles()
            themed = {each.name for each in created.paragraphStyles} | {
                each.name for each in created.characterStyles
            }
            if removed.name in themed:
                raise WriteError(composeRejection(
                    f"The {kind} style {removed.name!r}",
                    "cannot be removed from a document that was never saved",
                    "Save the document first",
                    nothingWritten,
                ))
        if replacement is not None:
            return
        reference = NamedStyleReference(
            NamedStyleKind.PARAGRAPH if kind == "paragraph"
            else NamedStyleKind.CHARACTER, removed.name,
        )
        dependents = self.dependentsFind(reference)
        if dependents:
            raise WriteError(composeRejection(
                f"The {kind} style {removed.name!r}",
                "is used by " + formatChoiceList(
                    [each.text for each in formatPartDependents(dependents)]
                ),
                f"Give another {kind} style as its replacement, as Numbers requires",
                nothingWritten,
            ))

    def _namedFeaturesReduce[StyleT: (ParagraphStyle, CharacterStyle)](
        self, style: StyleT, stated: StyleT, kind: NamedStyleKind, name: str
    ) -> tuple[StyleT, tuple[PartSkip, ...]]:
        """Return a named style keeping only the features its font includes, and skips.

        A feature `stated` gives that the font lacks is rejected, as are numerals the
        font does not draw as stated.
        """
        included = resolveFeaturesIncluded(
            style, stated, str(NamedStyleReference(kind, name))
        )
        kept = replace(style, fontVariant=included.fontVariant or None)
        validateNumeralsDrawn(kept, stated)
        skipped = () if included.skipped is None else (included.skipped,)
        return (style if included.fontVariant is style.fontVariant else kept), skipped

    def _fontBoldApply[StyleT: (ParagraphStyle, CharacterStyle)](
        self, properties: StyleT
    ) -> StyleT:
        """Return properties whose guessed bold flag takes the one the document states.

        A flag guessed from a font's weight yields to one Numbers already wrote beside
        that font in this document, which is macOS's verdict (findings-04-text.md).
        """
        if not properties._boldGuessed or not isinstance(properties.font, str) or (
            self._package is None
        ):
            return properties
        # Imported here, as `save` imports the writer, so the model loads alone.
        from pybers._persistence.index import ArchiveIndex
        from pybers.style._dependents import findFontBoldInUse

        bold = findFontBoldInUse(ArchiveIndex(self._package), properties.font)
        if bold is None:
            return properties
        return replace(
            properties,
            fontWeight=TypefaceWeight.BOLD if bold else TypefaceWeight.NORMAL,
        )

    def dependentsFind(
        self, reference: NamedStyleReference | FontReference, *,
        onProgress: ProgressListener | None = None,
    ) -> tuple[PartDependent, ...]:
        """Return every part relying on a named style or a font, each once.

        A style or a font no saved archive holds yet has only the named styles of the
        model as dependents. `onProgress` hears the walk when the package is read.
        """
        # Imported here, as `save` imports the writer, so the model loads alone.
        from pybers._persistence.index import ArchiveIndex
        from pybers.style._dependents import (
            listFontDependents,
            listStyleDependents,
            readReferenceMap,
        )

        index = references = None
        if self._package is not None:
            if self._references is None or self._references[0] is not self._package:
                (onProgress or removeProgress)(
                    composeProgressStep("finding what relies on each part")
                )
                read = ArchiveIndex(self._package)
                self._references = (self._package, read, readReferenceMap(read))
            _, index, references = self._references
        found: list[PartDependent] = []
        carried: list[PartDependent] = []
        users: list[PartDependent] = []
        if isinstance(reference, FontReference):
            for kind, held in (
                (NamedStyleKind.PARAGRAPH, self.styles.paragraphStyles),
                (NamedStyleKind.CHARACTER, self.styles.characterStyles),
            ):
                found += [
                    PartDependent(
                        PartDependentKind.NAMED_STYLE,
                        NamedStyleReference(kind, each.name),
                    )
                    for each in held if each.properties.font == reference.postScriptName
                ]
            if index is not None and references is not None:
                carried += listFontDependents(
                    index, reference.postScriptName, references
                )
            users += self._textStyleUsersFind(
                lambda applied: applied.variation is not None
                and applied.variation.font == reference.postScriptName
            )
        else:
            held = (
                self.styles.paragraphStyles
                if reference.kind is NamedStyleKind.PARAGRAPH
                else self.styles.characterStyles
            )
            for each in held:
                if each.name != reference.name:
                    continue
                if each._identifier is not None and references is not None and (
                    index is not None
                ):
                    carried += listStyleDependents(
                        index, each._identifier, references
                    )
                users += self._textStyleUsersFind(
                    functools.partial(isFollowingNamedStyle, named=each)
                )
        # The model answers for the text it holds, and the file for every other part.
        texts = {
            text for sheet in self.sheets
            for text, _ in listDrawableTexts(sheet.name, sheet.drawables)
        }
        found += [
            each for each in carried
            if each.kind not in (PartDependentKind.CELL, PartDependentKind.TEXT_SPAN)
            and each.reference not in texts
        ]
        return tuple(dict.fromkeys([*found, *users]))

    def _paragraphStylesIterate(
        self,
    ) -> Iterator[tuple[Table, str | Cell, ParagraphStyleApplied]]:
        """Yield each section's, cell's and paragraph's paragraph style, and its place.

        A section's place is its `TableStyle` field, and a cell's or a rich paragraph's
        place is the cell. The walk includes edits not yet saved. A style's dependents
        and the save's check for styles not yet stored both read it.
        """
        for sheet in self.sheets:
            for table in sheet.tables:
                for name in (each.paragraphStyle for each in sectionFields.values()):
                    yield table, name, getattr(table.tableStyle, name)
                for cell in iterateTableCells(table):
                    if cell.paragraphStyle is not None:
                        yield table, cell, cell.paragraphStyle
                    for paragraph in cell.richText.paragraphs if cell.richText else ():
                        yield table, cell, paragraph.paragraphStyle

    def _characterStylesIterate(
        self,
    ) -> Iterator[tuple[Table, Cell, CharacterStyleApplied]]:
        """Yield each span's character style and the cell holding it.

        The walk includes edits not yet saved. A style's dependents and the save's
        check for styles not yet stored both read it.
        """
        for sheet in self.sheets:
            for table in sheet.tables:
                for cell in iterateTableCells(table):
                    for paragraph in cell.richText.paragraphs if cell.richText else ():
                        for each in paragraph.spans:
                            if each.characterStyle is not None:
                                yield table, cell, each.characterStyle

    def _stylesAppliedIterate(
        self,
    ) -> Iterator[ParagraphStyleApplied | CharacterStyleApplied]:
        """Yield each style applied to a table's text and to a drawable's."""
        for _, _, paragraph in self._paragraphStylesIterate():
            yield paragraph
        for _, _, character in self._characterStylesIterate():
            yield character
        for sheet in self.sheets:
            for _, richText in listDrawableTexts(sheet.name, sheet.drawables):
                yield from listStylesApplied(richText)

    def _textStyleUsersFind(
        self, isUser: Callable[[ParagraphStyleApplied | CharacterStyleApplied], bool]
    ) -> list[PartDependent]:
        """Return each table, cell, span and drawable whose applied style is a match."""
        found: list[PartDependent] = []
        users: tuple[tuple[
            Table, str | Cell, ParagraphStyleApplied | CharacterStyleApplied
        ], ...] = (*self._paragraphStylesIterate(), *self._characterStylesIterate())
        for table, place, applied in users:
            if not isUser(applied):
                continue
            if isinstance(place, str):
                found.append(PartDependent(PartDependentKind.TABLE, table.reference))
            else:
                found.append(PartDependent(
                    PartDependentKind.CELL if place.richText is None
                    else PartDependentKind.TEXT_SPAN, place.reference,
                ))
        found += [
            PartDependent(PartDependentKind.DRAWABLE, reference)
            for sheet in self.sheets
            for reference, richText in listDrawableTexts(sheet.name, sheet.drawables)
            if any(isUser(each) for each in listStylesApplied(richText))
        ]
        return list(dict.fromkeys(found))

    def _textStyleUsersSet(
        self, named: ParagraphStyleNamed | CharacterStyleNamed,
        taking: ParagraphStyleNamed | CharacterStyleNamed,
    ) -> None:
        """Point every section, cell, paragraph and span following `named` at `taking`.

        After a rename, each user follows the style under its new name. After a removal,
        each follows the replacement. Every user keeps its variation, as Numbers does
        (`105i`). A cell's stored and requested styles both move, so neither refers to
        a style the document no longer holds.
        """

        def setStyle[Applied: (ParagraphStyleApplied, CharacterStyleApplied)](
            applied: Applied,
        ) -> Applied:
            if not isFollowingNamedStyle(applied, named):
                return applied
            return replace(applied, name=taking.name, _identifier=taking._identifier)

        def setRichText(richText: RichText) -> RichText:
            # A replacement can give neighboring spans one style, so they merge.
            return RichText(tuple(
                buildParagraph(setStyle(paragraph.paragraphStyle), (
                    RichTextSpan(each.text, None if each.characterStyle is None
                                 else setStyle(each.characterStyle))
                    for each in paragraph.spans
                ))
                for paragraph in richText.paragraphs
            ))

        # Imported here, since the update module reads this one.
        from pybers.drawable.update import buildReplacedDrawables

        for sheet in self.sheets:
            sheet.drawables = buildReplacedDrawables(sheet.drawables, {
                id(each): replace(each, richText=setRichText(each.richText))
                for each, _ in iterateDrawables(sheet.drawables)
                if isinstance(each, DrawableTextBox | DrawableShape)
                and any(isFollowingNamedStyle(applied, named)
                        for applied in listStylesApplied(each.richText))
            })
            for table in sheet.tables:
                for name in (each.paragraphStyle for each in sectionFields.values()):
                    repointed: dict[str, Any] = {
                        name: setStyle(getattr(table.tableStyle, name))
                    }
                    table._tableStyle = replace(table._tableStyle, **repointed)
                for cell in table.cells.values():
                    stored = cell._stored
                    cell._stored = replace(
                        stored,
                        paragraphStyle=None if stored.paragraphStyle is None
                        else setStyle(stored.paragraphStyle),
                        richText=None if stored.richText is None
                        else setRichText(stored.richText),
                    )
                    if isinstance(cell._paragraphStyleAsked, ParagraphStyleApplied):
                        cell._paragraphStyleAsked = setStyle(cell._paragraphStyleAsked)
                    if isinstance(cell._richTextAsked, RichText):
                        cell._richTextAsked = setRichText(cell._richTextAsked)

    def tableFind(self, identity: str) -> Table:
        """Return the table a formula reaches by identity, or raise saying which.

        The reverse of `Sheet.tableIdentities`, and the reason renaming a table cannot
        break a formula pointing into it: the archive stores this, never the name.
        """
        # Imported inside for the reason `save` is: `references` builds on this
        # module, so reaching it from here at module scope would close a cycle.
        from pybers.document.references import mapTablesByIdentity

        table = mapTablesByIdentity(self).get(identity)
        if table is None:
            raise SelectionError(composeRejection(
                f"The identity {identity!r}", "belongs to no table in this document"
            ))
        return table

    def _ownersSet(self) -> None:
        """Point every sheet and table at this document, once all of them are present.

        Linked only then, so a cell can name another table without the caller
        passing the names, and so `Table.document` is never half a document.
        """
        for sheet in self.sheets:
            sheet.document = self
            for table in sheet.tables:
                table.document = self

    def cellsIterate(self) -> Iterator[tuple[Sheet, Table, Cell]]:
        """Yield every STORED cell with the sheet and table holding it.

        Sheets, then tables, then rows left to right. A Numbers table is sparse, so
        an empty cell and one swallowed by a merge have no record and never appear
        here; `Table.gridIterate` walks the declared grid instead.
        """
        for sheet in self.sheets:
            for table in sheet.tables:
                # Sorted so the order is this method's guarantee rather than a
                # property of files Numbers is not obliged to keep writing that way.
                for reference in sorted(
                    table.cells, key=lambda address: address.asRowColumn()
                ):
                    yield (sheet, table, table.cells[reference])

    def referencesIterate(self) -> Iterator[ReferenceLocation]:
        """Yield every reference and range in every formula, as a movable location.

        Cells in `cellsIterate` order, then nodes in the order the formula stores
        them. A location is a view of one reference, so shifting one writes through to
        the cell holding it.
        """
        from pybers.document.references import iterateReferences

        yield from iterateReferences(self)

    def save(
        self,
        path: Path | str | None = None,
        *,
        onProgress: ProgressListener | None = None,
    ) -> None:
        """Write this document back to a `.numbers` package, in place by default.

        Repeatable, so there is no `close`, and `onProgress` hears each table and member
        written. **pybers never evaluates a formula**: a formula reading an edited cell
        reads stale here until Numbers recalculates it on open.
        """
        # Imported here rather than at module scope, because the writer reaches into
        # `pybers._persistence` and the model layer must stay importable without it.
        from pybers.document._write import writeDocument

        writeDocument(self, path, onProgress or removeProgress)

    def validate(self, *, onProgress: ProgressListener | None = None) -> None:
        """Raise what saving now would raise, writing nothing and changing nothing.

        For a script or an agent making many edits before it saves. An edit that can
        never be right is rejected as it is made, and this judges where they all lead.
        """
        from pybers.document._write import applySave

        applySave(self, None, onProgress or removeProgress)
