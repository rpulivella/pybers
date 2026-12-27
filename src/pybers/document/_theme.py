# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Build a created document's theme and stylesheet: a preset of each kind a person adds.

Numbers fails when a person inserts a table, chart, shape, line, text box or image into
a document whose theme offers no preset for it, and a person's later actions fail on a
root style missing what Numbers states on every one of its type. Each root style states
those, from the generated `themestyles` table, every table text slot names
`pybers-base`, and the table preset carries the reset. A chart preset keeps the lengths
of Numbers' lists, one style shared along each, its text its own. Every style Numbers
looks up by key is created, so Numbers adds and rewrites no style on opening one.
Measured 2026-11-03 and 2026-11-16 in findings-10-creation.md.

Private. The document feature's archive half, reached by document creation.
"""

import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, cast

from google.protobuf.message import Message

from .._generated import TNArchives_pb2 as tn
from .._generated import TSAArchives_pb2 as tsa
from .._generated import TSCHArchives_Common_pb2 as tschStyles
from .._generated import TSCHArchives_pb2 as tsch
from .._generated import TSDArchives_pb2 as tsd
from .._generated import TSPMessages_pb2 as tsp
from .._generated import TSSArchives_pb2 as tss
from .._generated import TSTArchives_pb2 as tst
from .._generated import TSTStylePropertyArchiving_pb2 as tstStyles
from .._generated import TSWPArchives_pb2 as tswp
from .._generated.themestyles import (
    drawablePresets,
    keyedStyles,
    presetStyles,
    themeStyles,
)
from .._persistence.types import archiveTypes
from ..color._archive import buildColor
from ..color.colors import Color, ColorSpace
from ..drawable._read import readChainLook, readDrawableStyle
from ..drawable.drawables import DrawableTextBox
from ..richtext.edits import buildPlainRichText
from ..style._read import readCharacterStyle, readParagraphStyle
from ..style._write import (
    applyFontVariant,
    applyParagraphStyle,
    applyTextStyle,
    buildCellProperties,
    buildCellStyleArchive,
    buildCharacterStyleArchive,
    buildNumbersCharacterStyles,
    paragraphStyleKey,
)
from ..style.cells import CellStyleTextWrap, createdCellStyle
from ..style.typography import (
    CharacterStyle,
    CharacterStyleNamed,
    DocumentStyles,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleApplied,
    ParagraphStyleNamed,
    TextAlign,
    TextTransform,
    countStatedProperties,
)
from ..table._reset import (
    baseNumerals,
    baseStyleName,
    buildBaseStyle,
    buildResetText,
)
from ..table._tablestyle import applyTableStyle
from ..table.tablestyle import resetTableStyle

# Numbers looks each up by name, and cannot read a document missing either.
drawingLineStyle: str = "drawingline-0-drawinglineStyle"
# The key Numbers finds each drawable preset's style under. A text box inserted into a
# theme whose style lacks one is stored as a shape (findings-07-drawables.md).
presetStyleKeys: dict[str, str] = {
    "textbox": "textbox-0-shapestyle", "shape": "shape-0-shapestyle",
    "line": "line-0-shapestyle", "image": "image-0-imageStyle",
    "movie": "movie-0-movieStyle", "drawingLine": drawingLineStyle,
}
svgImportStyle: str = "svgimport-0-shapestyle"
# Keyed styles a created theme's presets name, from the generated `keyedStyles`.
listStyleKey: str = "text-0-liststyle-None"
sheetStyleKey: str = "sheet-0-sheetStyle"
dropCapStyleKey: str = "drop-cap-style-default"
defaultParagraphKey: str = "paragraph-style-default"
# The properties `Default` copies from `pybers-base`: font, size, color, spacing and
# indents, beside its numerals.
defaultCharacterFields: tuple[str, ...] = (
    "font_name", "font_size", "font_color", "tsd_fill",
)
defaultParagraphFields: tuple[str, ...] = (
    "line_spacing", "first_line_indent", "left_indent", "right_indent",
)

# The paragraph styles a created theme offers beside `pybers-base`, each its text with
# these properties in place of its own, and the character styles it offers.
proseStyleName: str = "pybers-prose"
labelStyleName: str = "pybers-label"
createdParagraphStyles: tuple[tuple[str, ParagraphStyle], ...] = (
    (proseStyleName, ParagraphStyle(fontVariant=[
        FontVariantValue.OLDSTYLE_NUMS, FontVariantValue.PROPORTIONAL_NUMS,
        FontVariantValue.COMMON_LIGATURES,
    ])),
    ("pybers-heading", ParagraphStyle(fontVariant=[
        FontVariantValue.LINING_NUMS, FontVariantValue.PROPORTIONAL_NUMS,
    ])),
    # A shape's text, white and centered as the Blank theme's `Label` is.
    (labelStyleName, ParagraphStyle(
        font="Seravek-Medium", textColor=Color.white, textAlign=TextAlign.CENTER,
        fontVariant=[
            FontVariantValue.LINING_NUMS, FontVariantValue.PROPORTIONAL_NUMS,
        ],
    )),
)
# The paragraph style each drawable preset gives its text, none for a drawing line.
presetTextStyles: dict[str, str] = {
    "textbox": proseStyleName, "shape": labelStyleName, "line": proseStyleName,
}
createdCharacterStyles: tuple[tuple[str, CharacterStyle], ...] = (
    ("pybers-all-caps", CharacterStyle(textTransform=TextTransform.UPPERCASE)),
    ("pybers-small-caps", CharacterStyle(
        fontVariant=[FontVariantValue.ALL_SMALL_CAPS]
    )),
)

# The lengths of the chart preset's lists in Numbers' Blank theme, kept in case a chart
# reaches an entry by position.
chartValueAxes: int = 2
chartCategoryAxes: int = 1
chartSeries: int = 6
chartParagraphs: int = 30

# The palette a created theme offers, see docs/decisions.md: six grays, then each hue
# light, as is and dark. Numbers rejects fewer than 27 slots.
themeGrays: tuple[float, ...] = (1.0, 0.9, 0.7, 0.5, 0.3, 0.0)
themeHues: tuple[str, ...] = (
    "C8553D", "D98E32", "D8B43A", "5E9E6E", "2F8F8C", "3F6FB5", "7A5BA6", "C4577E",
)
themeTintToWhite: float = 0.6
themeShadeToBlack: float = 0.3


@dataclass
class CreatedTheme:
    """A created theme's archives, by member, and the styles a created sheet names."""

    stylesheet: int
    theme: int
    sheetStyle: int
    baseStyle: int
    listStyle: int
    document: list[tuple[int, Message]] = field(default_factory=list)
    styles: list[tuple[int, Message]] = field(default_factory=list)


def buildStyle[StyleT: Message](styleClass: type[StyleT], stylesheet: int) -> StyleT:
    """Return a style referring to its stylesheet and nothing else, at any depth."""
    style = styleClass()
    holder: Message = style
    while holder.DESCRIPTOR.full_name != "TSS.StyleArchive":
        holder = holder.super  # type: ignore[attr-defined]
    holder.stylesheet.identifier = stylesheet  # type: ignore[attr-defined]
    return style


def applyStyleValues(message: Message, values: Mapping[str, object]) -> None:
    """Set a message's fields from plain data, an extension named in brackets."""
    for name, value in values.items():
        extension = name.startswith("[")
        field = (
            message.DESCRIPTOR.file.pool.FindExtensionByName(name[1:-1]) if extension
            else message.DESCRIPTOR.fields_by_name[name]
        )
        # Only a message with an extension range carries `Extensions` at all.
        extensions: Any = message.Extensions if extension else None
        if field.message_type is None and not field.is_repeated:
            if extension:
                extensions[field] = value
            else:
                setattr(message, name, value)
            continue
        target: Any = extensions[field] if extension else getattr(message, name)
        if field.message_type is None:
            target.extend(value)
        elif field.is_repeated:
            for item in cast(tuple[Mapping[str, object], ...], value):
                applyStyleValues(target.add(), item)
        else:
            target.SetInParent()
            applyStyleValues(target, cast(Mapping[str, object], value))


def buildRootStyle[StyleT: Message](
    styleClass: type[StyleT], stylesheet: int, role: str
) -> StyleT:
    """Return a root style stating what Numbers states on every one of its type."""
    style = buildStyle(styleClass, stylesheet)
    applyStyleValues(style, themeStyles[role])
    return style


def buildPresetStyle(
    name: str, stylesheet: int, textStyles: Mapping[str, int]
) -> Message:
    """Return the style a new drawable of a kind follows, as in the Blank theme."""
    if name in ("image", "movie"):
        media = buildStyle(tsd.MediaStyleArchive, stylesheet)
        media.super.style_identifier = presetStyleKeys[name]
        applyStyleValues(media, presetStyles[name])
        return media
    style = buildStyle(tswp.ShapeStyleArchive, stylesheet)
    style.super.super.style_identifier = presetStyleKeys[name]
    applyStyleValues(style, presetStyles[name])
    if name in presetTextStyles:
        style.shape_properties.paragraph_style.identifier = textStyles[
            presetTextStyles[name]
        ]
    return style


def buildKeyedStyle(
    key: str, stylesheet: int, styleIds: Mapping[str, int], baseStyle: int
) -> Message:
    """Return a style Numbers looks up by key, valued as the Blank theme's.

    A reference to a style no created theme holds names `pybers-base`, as Numbers
    chose when it created these styles itself, findings-10-creation.md.
    """
    entry = keyedStyles[key]
    style = buildStyle(archiveTypes[cast(int, entry["type"])], stylesheet)
    applyStyleValues(style, cast(Mapping[str, object], entry["values"]))
    if key == defaultParagraphKey:
        # Numbers clears it on opening, measured 2026-11-16.
        paragraph = cast(tswp.ParagraphStyleArchive, style)
        paragraph.para_properties.show_in_bookmarks_list = False
        # Text with no style of its own then looks like text in a pybers table.
        reset = buildResetText(stylesheet, 0)
        copied: tuple[tuple[Message, Message, tuple[str, ...]], ...] = (
            (paragraph.char_properties, reset.char_properties, defaultCharacterFields),
            (paragraph.para_properties, reset.para_properties, defaultParagraphFields),
        )
        for stated, stating, names in copied:
            for name in names:
                value = getattr(stating, name)
                if isinstance(value, Message):
                    getattr(stated, name).CopyFrom(value)
                else:
                    setattr(stated, name, value)
        applyFontVariant(
            ParagraphStyle(fontVariant=baseNumerals), paragraph.char_properties
        )

    references = cast(tuple[tuple[tuple[str, ...], str], ...], entry["references"])
    for path, target in references:
        holder: Any = style
        for name in path:
            holder = getattr(holder, name)
        holder.identifier = styleIds.get(target, baseStyle)
    return style


def buildCreatedParagraphStyles(
    stylesheet: int, listStyle: int
) -> list[tswp.ParagraphStyleArchive]:
    """Return the created theme's paragraph styles after `pybers-base`, each keyed."""
    styles: list[tswp.ParagraphStyleArchive] = []
    for number, (name, properties) in enumerate(createdParagraphStyles, start=1):
        style = buildBaseStyle(
            paragraphStyleKey.format(number), stylesheet, listStyle
        )
        style.super.name = name
        # These state no archive field, so no style is ever found through them.
        applyTextStyle(properties, style.char_properties, lambda kind, key: None)
        applyParagraphStyle(properties, style.para_properties, lambda kind, key: None)
        styles.append(style)
    return styles


def buildCreatedCharacterStyles(stylesheet: int) -> list[tswp.CharacterStyleArchive]:
    """Return the created theme's character styles after `None`, as a person's are."""
    styles: list[tswp.CharacterStyleArchive] = []
    for name, properties in createdCharacterStyles:
        style = buildCharacterStyleArchive(
            name, countStatedProperties(properties), stylesheet
        )
        # These state no archive field, so no style is ever found through them.
        applyTextStyle(properties, style.char_properties, lambda kind, key: None)
        styles.append(style)
    return styles


def buildChartText(stylesheet: int, listStyle: int) -> tswp.ParagraphStyleArchive:
    """Return the reset's text centered, out of bookmarks, as Numbers sets chart text.

    Numbers rewrites the text style a chart preset refers to on opening a document, so a
    chart sharing `pybers-base` centered every table, findings-10-creation.md.
    """
    style = buildResetText(stylesheet, listStyle)
    style.para_properties.alignment = tswp.ParagraphStylePropertiesArchive.TATvalue2
    style.para_properties.show_in_bookmarks_list = False
    return style


def buildThemeColor(hue: str, toward: float, amount: float) -> Color:
    """Return an sRGB color mixed from a hex hue toward white (1) or black (0)."""
    channels = (int(hue[start:start + 2], 16) / 255 for start in range(0, 6, 2))
    mixed = tuple(each + (toward - each) * amount for each in channels)
    return Color(ColorSpace.SRGB, mixed, 1.0)


def listThemeColors() -> list[Color]:
    """Return the pybers palette: six grays, then each hue light, as is and dark."""
    grays = [Color.gray(level, 1.0) for level in themeGrays]
    tones = ((1.0, themeTintToWhite), (0.0, 0.0), (0.0, themeShadeToBlack))
    return grays + [
        buildThemeColor(hue, toward, amount)
        for toward, amount in tones for hue in themeHues
    ]


def writeColorSlots(theme: tn.ThemeArchive) -> None:
    """Fill a theme's 30 color slots with the pybers palette."""
    theme.super.color_presets.extend(buildColor(each) for each in listThemeColors())


def buildTableNetwork(
    tableStyle: int, cellStyle: int, textStyle: int, nameShapeStyle: int
) -> tst.TableStyleNetworkArchive:
    """Return a network referring to one table, cell and text style in every slot."""
    network = tst.TableStyleNetworkArchive(preset_id=0)
    for slot in tst.TableStyleNetworkArchive.DESCRIPTOR.fields:
        if slot.message_type is None:
            continue
        if slot.name == "table_style":
            target = tableStyle
        elif slot.name == "table_name_shape_style":
            target = nameShapeStyle
        elif slot.name.endswith("_text_style") or slot.name == "table_name_style":
            target = textStyle
        else:
            target = cellStyle
        getattr(network, slot.name).identifier = target
    return network


def buildChartPreset(
    chart: int, legend: int, axis: int, series: int, referenceLine: int, text: int
) -> tsch.ChartStylePreset:
    """Return a chart preset with Numbers' list lengths, one style shared along each."""
    preset = tsch.ChartStylePreset(uuid=uuid.uuid4().bytes)
    preset.chart_style.identifier = chart
    preset.legend_style.identifier = legend
    for target, count, style in (
        (preset.value_axis_styles, chartValueAxes, axis),
        (preset.category_axis_styles, chartCategoryAxes, axis),
        (preset.series_styles, chartSeries, series),
        (preset.paragraph_styles, chartParagraphs, text),
    ):
        for _ in range(count):
            target.add(identifier=style)
    lines = preset.Extensions[tsch.preset_reference_line_styles]
    lines.reference_line_styles.add(identifier=referenceLine)
    return preset


def buildTheme(identifiers: Iterator[int]) -> CreatedTheme:
    """Return a theme of 30 color slots and one preset of each kind, with its styles."""
    stylesheet = next(identifiers)
    styleIds: dict[str, int] = {}

    def addStyle(name: str, body: Message) -> int:
        identifier = next(identifiers)
        styleIds[name] = identifier
        created.styles.append((identifier, body))
        return identifier

    created = CreatedTheme(
        stylesheet=stylesheet, theme=next(identifiers), sheetStyle=0, baseStyle=0,
        listStyle=0,
    )
    # Keyed styles name one another, so each is numbered before any is created.
    for key in keyedStyles:
        styleIds[key] = next(identifiers)
    created.listStyle = styleIds[listStyleKey]
    created.sheetStyle = styleIds[sheetStyleKey]
    created.baseStyle = addStyle(
        "base",
        buildBaseStyle(paragraphStyleKey.format(0), stylesheet, created.listStyle),
    )
    paragraphs = [created.baseStyle] + [
        addStyle(f"paragraph{number}", style) for number, style in enumerate(
            buildCreatedParagraphStyles(stylesheet, created.listStyle), start=1
        )
    ]
    created.styles += [
        (styleIds[key],
         buildKeyedStyle(key, stylesheet, styleIds, created.baseStyle))
        for key in keyedStyles
    ]
    addStyle("chartText", buildChartText(stylesheet, created.listStyle))
    # Numbers' own themes list `None` first and key `Link` without listing it.
    (noneKey, none), (linkKey, link) = buildNumbersCharacterStyles(stylesheet)
    styleIds[noneKey] = addStyle("character", none)
    styleIds[linkKey] = addStyle("characterLink", link)
    characters = [styleIds[noneKey]] + [
        addStyle(f"character{number}", style)
        for number, style in enumerate(buildCreatedCharacterStyles(stylesheet), 1)
    ]
    textStyles = {
        name: identifier for (name, _), identifier in zip(
            createdParagraphStyles, paragraphs[1:], strict=True
        )
    }
    for name in ("line", "shape", "textbox"):
        addStyle(name, buildPresetStyle(name, stylesheet, textStyles))
    addStyle("tableName", buildStyle(tswp.ShapeStyleArchive, stylesheet))
    addStyle("drawingLine", buildPresetStyle("drawingLine", stylesheet, textStyles))
    addStyle("svgImport", buildStyle(tswp.ShapeStyleArchive, stylesheet))
    for name in ("image", "movie"):
        addStyle(name, buildPresetStyle(name, stylesheet, textStyles))
    rootStyles: tuple[tuple[str, type[Message], str], ...] = (
        ("chart", tschStyles.ChartStyleArchive, "chart"),
        ("legend", tschStyles.LegendStyleArchive, "legend"),
        ("axis", tschStyles.ChartAxisStyleArchive, "axis"),
        ("series", tschStyles.ChartSeriesStyleArchive, "series"),
        ("referenceLine", tschStyles.ReferenceLineStyleArchive, "referenceLine"),
    )
    for name, rootClass, role in rootStyles:
        addStyle(name, buildRootStyle(rootClass, stylesheet, role))
    tableStyle = buildRootStyle(tst.TableStyleArchive, stylesheet, "table")
    applyTableStyle(tableStyle.table_properties, resetTableStyle)
    addStyle("table", tableStyle)
    addStyle("cell", buildCellStyleArchive(stylesheet, buildCellProperties(
        createdCellStyle, tstStyles.CellStylePropertiesArchive()
    )))

    sheet = tss.StylesheetArchive(is_locked=False, can_cull_styles=True)
    # Numbers keeps the list in identifier order and the maps in key order.
    for identifier, _ in sorted(created.styles, key=lambda each: each[0]):
        sheet.styles.add(identifier=identifier)
    styleIds |= {key: styleIds[name] for name, key in presetStyleKeys.items()}
    styleIds[svgImportStyle] = styleIds["svgImport"]
    styleIds |= {
        paragraphStyleKey.format(number): identifier
        for number, identifier in enumerate(paragraphs)
    }
    paragraphKeys = [paragraphStyleKey.format(each) for each in range(len(paragraphs))]
    maps = {key: "identifier_to_style_map"
            for key in (*presetStyleKeys.values(), svgImportStyle, noneKey, linkKey,
                        *paragraphKeys)}
    maps |= {key: cast(str, entry["map"])
             for key, entry in keyedStyles.items() if entry["map"] is not None}
    for key in sorted(maps):
        holder: Any = sheet
        if maps[key] != "identifier_to_style_map":
            holder = getattr(sheet, maps[key])
            holder.styles.add(identifier=styleIds[key])
        holder.identifier_to_style_map.add(identifier=key).style.identifier = (
            styleIds[key]
        )
    created.styles.insert(0, (stylesheet, sheet))

    network = next(identifiers)
    tablePreset = next(identifiers)
    chartPreset = next(identifiers)
    created.document += [
        (network, buildTableNetwork(
            styleIds["table"], styleIds["cell"], created.baseStyle,
            styleIds["tableName"],
        )),
        (tablePreset, tstStyles.TableStylePresetArchive(
            style_network=tsp.Reference(identifier=network)
        )),
        (chartPreset, buildChartPreset(
            styleIds["chart"], styleIds["legend"], styleIds["axis"], styleIds["series"],
            styleIds["referenceLine"], styleIds["chartText"],
        )),
    ]

    theme = tn.ThemeArchive()
    theme.super.document_stylesheet.identifier = stylesheet
    writeColorSlots(theme)
    drawables = theme.super.Extensions[tsd.ThemePresetsArchive.extension]
    applyStyleValues(drawables, drawablePresets)
    for presets, name in (
        (drawables.line_style_presets, "line"),
        (drawables.shape_style_presets, "shape"),
        (drawables.textbox_style_presets, "textbox"),
        (drawables.image_style_presets, "image"),
        (drawables.movie_style_presets, "movie"),
        (drawables.drawing_line_style_presets, "drawingLine"),
    ):
        presets.add(identifier=styleIds[name])
    text = theme.super.Extensions[tswp.ThemePresetsArchive.extension]
    text.list_style_presets.add(identifier=created.listStyle)
    for identifier in characters:
        text.character_style_presets.add(identifier=identifier)
    for identifier in paragraphs:
        text.paragraph_style_presets.add(identifier=identifier)
    text.dropcap_style_presets.add(identifier=styleIds[dropCapStyleKey])
    theme.super.Extensions[tsch.ChartPresetsArchive.extension].chart_presets.add(
        identifier=chartPreset
    )
    theme.super.Extensions[tstStyles.ThemePresetsArchive.extension].table_style_presets.add(
        identifier=tablePreset
    )
    numbersPresets = theme.super.Extensions[tsa.ThemePresetsArchive.extension]
    numbersPresets.caption_style_presets.add(identifier=created.baseStyle)
    numbersPresets.svg_import_style_presets.add(identifier=styleIds["svgImport"])
    created.document.insert(0, (created.theme, theme))
    return created


def readCreatedTextBoxPreset() -> DrawableTextBox:
    """Return the empty text box a created document's theme offers."""
    style = buildPresetStyle("textbox", 0, dict.fromkeys(presetTextStyles.values(), 0))
    assert isinstance(style, tswp.ShapeStyleArchive)
    return DrawableTextBox(
        readDrawableStyle(
            tsd.DrawableArchive(), 0,
            readChainLook([style], CellStyleTextWrap.NOWRAP),
        ),
        buildPlainRichText("", ParagraphStyleApplied(presetTextStyles["textbox"])),
    )


def readCreatedStyles() -> DocumentStyles:
    """Return the named styles a created document's theme holds, as `open` reads them.

    They are created apart from the theme, whose chart preset draws a UUID and
    would shift every UUID drawn after it. Only pybers' own styles and `None` are
    presets, so Numbers lists them and not `Default` or `Link`.
    """
    listStyle = cast(tswp.ListStyleArchive, buildKeyedStyle(listStyleKey, 0, {}, 0))
    listId, baseId = 1, 2
    names = {listId: listStyle.super.name, baseId: baseStyleName}
    default = buildKeyedStyle(defaultParagraphKey, 0, {listStyleKey: listId}, baseId)
    base = buildBaseStyle(paragraphStyleKey.format(0), 0, listId)
    (_, none), (_, link) = buildNumbersCharacterStyles(0)
    return DocumentStyles(
        paragraphStyles=tuple(
            ParagraphStyleNamed(
                archive.super.name, readParagraphStyle(archive, names.get), listed,
                _overrideCount=archive.override_count,
            )
            for archive, listed in (
                (cast(tswp.ParagraphStyleArchive, default), False), (base, True),
                *((each, True) for each in buildCreatedParagraphStyles(0, listId)),
            )
        ),
        characterStyles=tuple(
            CharacterStyleNamed(
                each.super.name, readCharacterStyle(each, names.get), listed,
                _overrideCount=each.override_count,
            )
            for each, listed in (
                (none, True), (link, False),
                *((each, True) for each in buildCreatedCharacterStyles(0)),
            )
        ),
    )


__all__ = ["CreatedTheme", "buildTheme", "readCreatedStyles"]
