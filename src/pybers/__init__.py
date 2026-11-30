#!/usr/bin/env python3
"""pybers, a clean, round-trip-tested library for reading and writing Apple Numbers
documents.

Built in deep respect for Apple Numbers itself, and standing on the shoulders of
numbers-parser (https://github.com/masaccio/numbers-parser), whose reverse-engineering
of Apple's undocumented .numbers archive format is the foundation this project depends
on. The goal here is for editing a .numbers file programmatically to be as reliable as
using Numbers by hand, built as a clean, dataclass-based design with a
library-and-CLI/TUI split and first-class named styles from the start. See CLAUDE.md for
the full origin story and design contract.

UPDATES
2026-11-26  `ParagraphStyle`, `CharacterStyle` and a document's named styles, for
            PYB-268.
2026-11-24  `PartSkip` and `ProgressStep`, the status messages a call reports, for
            PYB-319.
2026-11-24  `openTypefaces`, `Typefaces` and the font types, for PYB-315.
2026-11-17  The stroke family, a cell's borders and a table's lines, for PYB-266.
2026-11-13  `parseCellStyle` and `CellStyleError`, a cell style read from its text
            form, for PYB-265.
2026-11-12  `CellStyle`, its values, its text form and the fill family re-exported,
            for PYB-265.
2026-11-10  UNCHANGED re-exported, a part of `cellSet` left as it was, for PYB-145.
2026-11-10  `CellFormatConflict` re-exported, for PYB-145.
2026-11-10  `formatCellControl`, `parseCellControl` and `CellControlError`, a
            control's text form, for PYB-145.
2026-11-10  `formatCellFormat`, `parseCellFormat` and `CellFormatError`, a format's
            text form, for PYB-145.
2026-11-09  The format family re-exported from `pybers.format`, `CellFormat` the
            union of its members and `CellFormatFamily` their enum, beside the
            control family moved there, for PYB-145.
2026-11-06  `Color`, `ColorError` and `ColorSpace` re-exported, for PYB-264.
2026-11-03  The selector, its matches, `TableHeaders`, `CellChanges` and `CellSkip`
            re-exported, for PYB-223.
2026-11-02  `create` re-exported, for PYB-261.
2026-10-28  `LocaleChange`, `LocaleError` and `locales` re-exported, for PYB-272.
2026-10-24  The unread style, rich text and drawable scaffold and `Size` removed,
            for PYB-259.
2026-10-24  `CellControlType` and the JSON form's names re-exported, for PYB-259.
2026-10-22  The cell controls and CellPresentation re-exported, replacing
            CellDescription, for PYB-255.
2026-10-22  The currency names re-exported, for PYB-220.
2026-10-20  MachineTimeZone, TimeZoneError, TimeZoneLike and formatCellValue
            re-exported, for PYB-144.
2026-10-20  `parseCellValue` re-exported, for PYB-217.
2026-10-20  `CellChange` re-exported, for PYB-217.
2026-10-12  NOT_REQUESTED, UNDETERMINED and WITHHELD re-exported, for PYB-190.
2026-10-09  Re-exports made lazy, so the command line skips protobuf, for PYB-181.
2026-10-07  checkDocument and what it reports re-exported, for PYB-169.
2026-10-01  CellKind, CellFormat and CellDescription re-exported, for PYB-141.
2026-09-29  CellValueFill re-exported, for PYB-118.
2026-09-23  FormulaReferenceRelocation re-exported, for PYB-18.
2026-09-21  FormulaReferenceLoss re-exported, for PYB-17.
2026-09-14  TableRow and TableRows re-exported (PYB-62).
2026-09-08  ReferenceLocation re-exported (#13).
2026-09-02  SelectionError re-exported (#14).
2026-08-12  Initial scaffold.
"""

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/08/12"

lazy from pybers.absence import MIXED, UNCHANGED, UNDETERMINED, WITHHELD
lazy from pybers.addressing import (
    CellAddress,
    CellOffset,
    CellRange,
    CellRangeLike,
    CellRangeList,
    CellReference,
    CellReferenceLike,
    ReferenceError,
    SheetReference,
    TableReference,
    escapeSelectorName,
    toCellRanges,
    toCellReference,
    toColumnLetter,
    toColumnNumber,
)
lazy from pybers.check import (
    Check,
    CheckCell,
    CheckEnvironment,
    CheckFailure,
    CheckFont,
    CheckSheet,
    CheckStyle,
    CheckTable,
    NumbersVersion,
    checkDocument,
)
lazy from pybers.color import Color, ColorError, ColorSpace
lazy from pybers.currency import (
    Currency,
    CurrencyAmount,
    CurrencyError,
    currencies,
    findCurrency,
)
lazy from pybers.document import (
    Document,
    LocaleChange,
    LocaleError,
    ReferenceLocation,
    SelectionError,
    Sheet,
    create,
    locales,
    open,
)
lazy from pybers.errors import (
    PybersError,
    ReadError,
    WriteError,
    composeChoiceRefusal,
    composeRefusal,
    nothingRead,
    nothingWritten,
)
lazy from pybers.format import (
    CellControl,
    CellControlBase,
    CellControlCheckbox,
    CellControlError,
    CellControlPopUpMenu,
    CellControlSlider,
    CellControlStarRating,
    CellControlStepper,
    CellControlType,
    CellControlUnknown,
    CellFormat,
    CellFormatAutomatic,
    CellFormatBase,
    CellFormatBoolean,
    CellFormatCheckbox,
    CellFormatConflict,
    CellFormatCurrency,
    CellFormatDateTime,
    CellFormatDuration,
    CellFormatError,
    CellFormatFamily,
    CellFormatFraction,
    CellFormatNumber,
    CellFormatNumberCustom,
    CellFormatNumeralSystem,
    CellFormatPercent,
    CellFormatScientific,
    CellFormatShown,
    CellFormatStarRating,
    CellFormatText,
    CellFormatUnknown,
    formatCellControl,
    formatCellFormat,
    parseCellControl,
    parseCellFormat,
)
lazy from pybers.formula import (
    ArgumentCountError,
    Coordinate,
    Formula,
    FormulaBinding,
    FormulaError,
    FormulaFunctionCall,
    FormulaGroup,
    FormulaLambda,
    FormulaNode,
    FormulaRange,
    FormulaReference,
    FormulaReferenceLoss,
    FormulaReferenceRelocation,
    FormulaSyntaxError,
    FormulaUnknownCall,
    FormulaVariable,
    NumbersFunction,
    Span,
    UnknownFunctionError,
    findFunction,
    findFunctionIndex,
    findFunctionName,
    findFunctionNamed,
    formatFormula,
    parseFormula,
)
lazy from pybers.geometry import Position
lazy from pybers.interchange import (
    JsonFormError,
    formatJsonForm,
    jsonFormVersion,
    parseJsonForm,
)
lazy from pybers.selection import (
    SelectionMatch,
    Selector,
    SelectorError,
    SelectorLike,
)
lazy from pybers.status import PartSkip, ProgressStep
lazy from pybers.style import (
    CellStyle,
    CellStyleError,
    CellStylePaddingSides,
    CellStyleProperty,
    CellStyleTextWrap,
    CellStyleVerticalAlign,
    CharacterStyle,
    CharacterStyleNamed,
    DocumentStyles,
    Fill,
    FillGradient,
    FillImage,
    FillNone,
    FillType,
    ParagraphStyle,
    ParagraphStyleNamed,
    Stroke,
    StrokeBrush,
    StrokeCap,
    StrokeDash,
    StrokeEmpty,
    StrokeError,
    StrokeFrame,
    StrokeJoin,
    StrokePattern,
    StrokePatterned,
    StrokePatternType,
    StrokeSolid,
    TextAlign,
    TextLineHeight,
    TextLineHeightMode,
    TextStyleBase,
    TextStyleError,
    TypefaceWeight,
    formatCellStyle,
    formatStroke,
    formatTextStyle,
    parseCellStyle,
    parseCharacterStyle,
    parseLength,
    parseParagraphStyle,
)
lazy from pybers.table import (
    Cell,
    CellBorder,
    CellBorderPosition,
    CellBorders,
    CellBorderSide,
    CellBorderStyle,
    CellChange,
    CellChanges,
    CellKind,
    CellPresentation,
    CellValue,
    CellValueFill,
    MergeRange,
    Table,
    TableBand,
    TableHeaders,
    TableLine,
    TableRow,
    TableRows,
    TableStyle,
    TableStyleChange,
    TableStyleError,
    formatCellBorders,
    formatCellValue,
    formatTableStyle,
    parseCellValue,
    parseTableStyle,
)
lazy from pybers.timezone import MachineTimeZone, TimeZoneError, TimeZoneLike
lazy from pybers.typeface import (
    TypefaceError,
    TypefaceFont,
    Typefaces,
    TypefaceSlant,
    TypefaceSource,
    fontSuffixes,
    openTypefaces,
)

__all__ = [
    "MIXED",
    "UNCHANGED",
    "UNDETERMINED",
    "WITHHELD",
    "ArgumentCountError",
    "NumbersFunction",
    "UnknownFunctionError",
    "findFunction",
    "findFunctionIndex",
    "findFunctionNamed",
    "findFunctionName",
    "FormulaUnknownCall",
    "Span",
    "FormulaFunctionCall",
    "FormulaGroup",
    "FormulaReference",
    "FormulaReferenceLoss",
    "FormulaReferenceRelocation",
    "FormulaRange",
    "PybersError",
    "ReadError",
    "WriteError",
    "composeChoiceRefusal",
    "composeRefusal",
    "nothingRead",
    "nothingWritten",
    "PartSkip",
    "ProgressStep",
    "FormulaNode",
    "FormulaError",
    "FormulaSyntaxError",
    "FormulaBinding",
    "FormulaVariable",
    "FormulaLambda",
    "Formula",
    "formatCellBorders",
    "formatCellValue",
    "formatTableStyle",
    "formatJsonForm",
    "JsonFormError",
    "jsonFormVersion",
    "parseJsonForm",
    "parseCellValue",
    "parseTableStyle",
    "Color",
    "ColorError",
    "ColorSpace",
    "CellStyle",
    "CharacterStyle",
    "CharacterStyleNamed",
    "DocumentStyles",
    "ParagraphStyle",
    "ParagraphStyleNamed",
    "TextAlign",
    "TextLineHeight",
    "TextLineHeightMode",
    "TextStyleBase",
    "TypefaceWeight",
    "TextStyleError",
    "formatTextStyle",
    "parseCharacterStyle",
    "parseParagraphStyle",
    "CellStylePaddingSides",
    "CellStyleProperty",
    "CellStyleTextWrap",
    "CellStyleVerticalAlign",
    "Fill",
    "FillGradient",
    "FillImage",
    "FillNone",
    "FillType",
    "TypefaceError",
    "TypefaceFont",
    "TypefaceSlant",
    "TypefaceSource",
    "Typefaces",
    "Stroke",
    "StrokeBrush",
    "StrokeCap",
    "StrokeDash",
    "StrokeEmpty",
    "StrokeError",
    "StrokeFrame",
    "StrokeJoin",
    "StrokePattern",
    "StrokePatternType",
    "StrokePatterned",
    "StrokeSolid",
    "formatCellStyle",
    "formatStroke",
    "parseCellStyle",
    "parseLength",
    "CellStyleError",
    "Currency",
    "CurrencyAmount",
    "CurrencyError",
    "currencies",
    "findCurrency",
    "parseFormula",
    "formatFormula",
    "Coordinate",
    "Check",
    "CheckCell",
    "CheckEnvironment",
    "CheckFont",
    "CheckFailure",
    "CheckSheet",
    "CheckStyle",
    "CheckTable",
    "NumbersVersion",
    "checkDocument",
    "Cell",
    "CellBorder",
    "CellBorderPosition",
    "CellBorderSide",
    "CellBorderStyle",
    "CellBorders",
    "CellChange",
    "CellChanges",
    "CellControl",
    "CellControlBase",
    "CellControlCheckbox",
    "CellControlError",
    "CellControlPopUpMenu",
    "CellControlSlider",
    "CellControlStarRating",
    "CellControlStepper",
    "CellControlType",
    "CellControlUnknown",
    "CellReferenceLike",
    "CellPresentation",
    "CellFormat",
    "CellFormatAutomatic",
    "CellFormatBase",
    "CellFormatBoolean",
    "CellFormatCheckbox",
    "CellFormatConflict",
    "CellFormatCurrency",
    "CellFormatDateTime",
    "CellFormatDuration",
    "CellFormatError",
    "CellFormatFamily",
    "CellFormatFraction",
    "CellFormatNumber",
    "CellFormatNumberCustom",
    "CellFormatNumeralSystem",
    "CellFormatPercent",
    "CellFormatScientific",
    "CellFormatShown",
    "CellFormatStarRating",
    "CellFormatText",
    "CellFormatUnknown",
    "formatCellControl",
    "formatCellFormat",
    "parseCellControl",
    "parseCellFormat",
    "CellKind",
    "CellRange",
    "CellRangeList",
    "CellAddress",
    "CellOffset",
    "CellReference",
    "CellValue",
    "CellValueFill",
    "CellRangeLike",
    "ReferenceError",
    "SheetReference",
    "TableReference",
    "toColumnLetter",
    "toColumnNumber",
    "create",
    "open",
    "openTypefaces",
    "fontSuffixes",
    "toCellRanges",
    "toCellReference",
    "MergeRange",
    "Position",
    "SelectionError",
    "SelectionMatch",
    "Selector",
    "SelectorError",
    "SelectorLike",
    "escapeSelectorName",
    "TableHeaders",
    "TableBand",
    "TableLine",
    "TableStyle",
    "TableStyleChange",
    "TableStyleError",
    "Sheet",
    "Table",
    "TableRow",
    "TableRows",
    "Document",
    "LocaleChange",
    "LocaleError",
    "locales",
    "ReferenceLocation",
    "MachineTimeZone",
    "TimeZoneError",
    "TimeZoneLike",
]
