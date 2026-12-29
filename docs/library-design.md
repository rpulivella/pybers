# Library design

How pybers presents itself to Python: the shape every public call follows, its words defined in [the vocabulary](vocabulary.md), so that a script, an agent and the command line all meet one library. What a command adds on top of a call is in [the command-line design](cli-design.md). The reasoning behind either belongs in `decisions.md`. This is the shape pybers is built toward, and a part not yet built is built to it by its own ticket.

## Users

- **A script author** keeps a budget or a report in Numbers, has code read it and write values back, and still opens it in Numbers by hand.
- **An agent** reads, changes and creates Numbers documents for a person, on any system Python runs on, with neither Numbers nor a Mac.

The library offers everything pybers can do. The command line offers the transactions and conversions a person or an agent runs one at a time.

## Types

A document is a tree of mutable owners, and everything a caller holds as a value is frozen. Numbers shares a style between cells by reference, so a value that could change in a caller's hands would restyle cells the caller never touched.

| Type | What it is | Kind |
| ---- | ---------- | ---- |
| `Document` | The handle: its sheets, and the one place a save starts | Owner |
| `Sheet` | A tab, holding its tables in the order Numbers shows them and its drawables in z-order | Owner |
| `Drawable` | Something placed on a sheet: a `Table`, or one of the frozen `DrawableOther` family, one class per `DrawableType` under `DrawableBase`, `DrawableTextBox`, `DrawableShape`, `DrawableImage`, `DrawableLine`, `DrawableGroup`, `DrawableChart` and `DrawableUnknown`, each with its `drawableStyle` | Alias |
| `DrawableStyle` | The properties a drawable shows, by their CSS names: its frame, rotation, flip, opacity, locks, place in the z-order, box and border, and where its sheet shows it, None where a call leaves one unstated | Frozen |
| `DrawableReference` | A drawable by its sheet and its archive identifier, `Sheet 1::#907404` | Frozen |
| `DrawableChange`, `DrawableChanges` | A write's effect on one drawable, its style and text before and after, and on every drawable its selector matched, with each part it skipped | Frozen |
| `Table` | A grid of cells, with its size, its header and footer counts and its merges. `cells` is a read-only view, and a cell changes through the table | Owner |
| `TableHeaders` | How many header rows, header columns and footer rows a table holds | Frozen |
| `TableRows`, `TableRow` | The rows of a table, and one row's cells | View |
| `TrackStyle` | How one row or column shows: its `TrackVisibility`, and a row's `height` or a column's `width` | Frozen |
| `TrackChange`, `TrackChanges` | A write's effect on one row or column, its style before and after, and on every one its selector matched, with each part it skipped | Frozen |
| `Cell` | One cell: its value, kind, formula and presentation | Owner |
| `CellPresentation` | How a cell shows its value: its format and its control | Frozen |
| `CellControl` | The control a cell presents its value through, beside its format: one dataclass per control under `CellControlBase`, `CellControlUnknown` included | Frozen |
| `CellChange` | A write's effect on one cell: value and kind before and after, and how far the table grew | Frozen |
| `CellChanges` | A write's effect on every cell its selector matched, and each part it skipped | Frozen |
| `PartSkip` | A part a call matched and left as it was: its place as text that reads back, and why | Frozen |
| `ProgressStep` | A step a long call has started, its message and, when its total is known, the count completed | Frozen |
| `LocaleChange` | A region change's effect on a document: its locale before and after | Frozen |
| `CellValue` | `Decimal`, `CurrencyAmount`, `str`, `bool`, `datetime`, `timedelta` or `None`, never `float` | Value |
| `CellFormat` | How a cell shows its value: one dataclass per family, `CellFormatAutomatic` and `CellFormatUnknown` included, belonging to no document | Frozen |
| `Color` | A color in Numbers' own terms: its color space, its components, its alpha and its headroom, never converted | Frozen |
| `Stroke` | A line: its width in points, its `Color`, its pattern, cap, join and miter limit, shared by borders, gridlines, shapes and text outlines | Frozen |
| `CellBorders`, `CellBorder` | A cell's four sides, in CSS order, each the stroke the cell stores and the one its neighbor stores on the same edge, or `None` where neither stores one | Frozen |
| `TableStyle`, `TableLine`, `TableBand` | A table's lines, each whether it shows and its stroke, whether its outline outlines its title, its banded rows, whether they show and their color, and the `CellStyle` each section's cells inherit | Frozen |
| `TableStyleChange` | The effect of setting a table's lines: the lines it drew before and after | Frozen |
| `DocumentStyles` | A document's named paragraph and character styles, `document.styles` | Frozen |
| `ParagraphStyleNamed`, `CharacterStyleNamed` | A named style: its name, the properties it states, and whether Numbers lists it in its style menu | Frozen |
| `ParagraphStyleChange`, `CharacterStyleChange` | The effect of adding, updating or renaming a named style: the style before, `None` where the call created it, the style after, and each part a check skipped | Frozen |
| `ParagraphStyleApplied` | The named paragraph style a cell or a table section follows and the variation set on it alone, `cell.paragraphStyle` | Frozen |
| `ParagraphStyle`, `CharacterStyle` | The properties a paragraph or character style states, None where the text beneath decides and `INITIAL` where it is set explicitly to none. A paragraph style also holds every character property, and a property pybers does not model is kept by its archive field name | Frozen |
| `FontVariantValue`, `FontVariantAat` | One OpenType feature in a style's `fontVariant`: a `FontVariantValue` by its CSS keyword, or a `FontVariantAat` by its type and selector where CSS has no keyword | Value, frozen |
| `TextTransform` | A style's letter case, named by CSS's `text-transform`, with `title-case` added for Numbers' Title Case | Value |
| `Typefaces` | The fonts pybers knows, or the fonts of a font file or folder, selected as a document's parts are, with each font file it skipped | Frozen |
| `TypefaceFont` | One font: its typeface, its name, its PostScript name, its weight, its `TypefaceSlant`, its `TypefaceSource`, the catalog, this machine or a font file, and its `features`, `WITHHELD` until read | Frozen |
| `TypefaceFeatures`, `TypefaceStyleset` | What a font includes: the numerals it draws, whether its `case` raises punctuation, every `font-variant` value it can draw, and each stylistic set by its number and the name the font gives it | Frozen |
| `Formula` | A formula's tree of nodes, formatted as text only on request | Frozen |
| `CellAddress` | Where a cell is in any table: a row and a column, counted from one, with no table and no `$` | Frozen |
| `CellOffset` | A signed distance between two addresses, in rows and columns | Frozen |
| `CellReference` | How a part references a cell: an address, `$` per axis, and the table it specifies when its context needs one | Frozen |
| `TableReference`, `SheetReference` | A table by name, its sheet's name when the table's is shared, and a sheet by name | Frozen |
| `CellRange`, `CellRangeList` | A rectangle of cells, specifying its table when its context needs one, and several | Frozen |
| `MergeRange` | A merge | Frozen |
| `Selector` | What a caller selects with: groups of three positions and their conditions, the frozen form of the selector text | Frozen |
| `SelectionMatch` | One thing a selector matched: a `SheetReference`, a `TableReference`, a `CellRange`, a `CellReference` or a `DrawableReference`, qualified by its sheet and table | Alias |
| `CellReferenceLike`, `CellRangeLike`, `SelectorLike` | A reference, a range or a selector, or its text, wherever a call takes one | Alias |
| `TimeZoneLike` | A `tzinfo`, or a name `zoneinfo.ZoneInfo` knows, wherever a call takes a time zone | Alias |
| `MachineTimeZone` | The zone pybers is running in, a document's time zone unless `pybers.open` specifies another | Value |

A reference is qualified only as far as its context needs, as a path is. `table.cell` takes `B3` alone or a qualifier naming that table. A table keys its cells by `CellAddress`, so iterating a table yields addresses, and anything gathered across tables, a selection included, yields qualified references.

## One handle

Every document starts at one of two calls. `pybers.create(locale)` returns a new `Document` of one sheet holding no table, in the language and region specified, and `pybers.open(path)` returns one read from a file. Every edit goes through the document either returns. Nothing reaches the disk until `Document.save`, which writes a complete package atomically, either over the file it came from or to a new path. A document never read from a file, a created one or one read from its JSON form, has its archives built on its first save, so it needs a path.

```python
document = pybers.open("budget.numbers")
table = document.sheet("Budget").table("Q3")
table.cell("B3").value = Decimal("1250.00")
table.cell("B4").formulaSet("=SUM(B1:B3)")
document.save()
```

## Addresses

**A reference is a path, and a selector is CSS.** A reference specifies one cell and resolves through the one resolver, qualified only as far as its context needs, as a path does. A selector matches sheets, tables, ranges and cells by pattern and returns references, as a CSS selector does: grouping with commas, wildcards, conditions on what pybers models, positions such as every nth row, and negation. Every way of selecting is one or the other, and one resolver reads both.

A selector has three positions, sheet, table and cells, joined by `::`, and an empty position means any. Written plainly its components fill the positions from the left, and after a leading `::` from the right, as the groups of an IPv6 address do, so a position always specifies the same part and no selector reads two ways:

| Form | Selects |
| ---- | ------- |
| `Budget` | A sheet |
| `Budget::Q3` | A table on it |
| `Budget::Q3::B3`, `Budget::Q3::B2:D9`, `Budget::Q3::B`, `Budget::Q3::3` | A cell, a range, a whole column, a whole row |
| `*::Q3`, `::Q3::B4`, `::B3` | Every table named `Q3`, then cell `B4` of each, then cell `B3` of every table |
| `Q*::*` | Every drawable, tables included, on the top level of every sheet whose name starts with `Q` |
| `Budget::Q*[kind=number]` | Every number in those tables, a condition applying to the cells of everything selected |
| `Budget::*:not(Notes)::B:nth-row(2n):not(:empty)` | Negation of a name or a condition, and a position by pattern |
| `Budget::*, Notes::Table 1` | Several selectors in one |
| `@paragraph-style::Body`, `@character-style::*:not([listed])`, `@paragraph-style` | A named style, every unlisted character style, every paragraph style |
| `@font`, `@font::AvenirNext-DemiBold`, `@font::Avenir*` | Every font the document's styles state, one font by its PostScript name, a pattern of them |
| `Budget::Q3::B4:text("ipsum")`, `Budget::Q3::B4:slice(6:13)` | Every occurrence of the text in a cell, ignoring case when `i` follows it, or the characters between two positions as a Python slice gives them |
| `Budget::@text-box`, `Budget::@drawable` | Every text box on a sheet's top level, and every drawable there, its tables included |
| `Budget::#907404`, `Budget::@shape:nth-of-type(2)` | One drawable by its identifier, and the second shape from the back |
| `Budget::@text-box:has(:text("Q3"))`, `Budget::@shape[shape=rounded-rectangle][background=#3a7bd5ff]` | Every text box whose text holds `Q3`, and every rounded rectangle filled that blue |
| `Budget::#907626::@image`, `Budget::**::@line` | Each image in one group, and every line at any depth |

- **`document.select`, `sheet.select` and `table.select` read a selector relative to their owner**, so a selector given to a table selects its cells alone. Each returns a tuple of `SelectionMatch`: a sheet as a `SheetReference`, a table as a `TableReference`, a range as a `CellRange` specifying its sheet and table, and a cell, or each cell a condition keeps, as a `CellReference`. A position by pattern, a header, a footer or a negation that covers whole rows returns each row, `Q3::3` for `Q3::*:nth-row(3)`, and one that covers whole columns each column, while a condition on what a cell holds always returns cells. Nothing is created or changed.
- **The typed lookups are one-group selections through the same resolver.** `document.sheet(reference)`, `document.table(reference)`, `sheet.table(reference)` and `table.cell(address)` take a reference, as a `SheetReference`, a `TableReference` or its text, so `document.table("Q3")` and `document.table("Budget::Q3")` both read, and given no name, `document.sheet()`, `document.table()` and `sheet.table()` return the only one there is, rejecting several by listing them. `document.sheet` and `sheet.table` also take a position, counted from one in the file's own list.
- **A condition selects by a field pybers models, never by a cell's value.** `[kind=duration]`, `[format=currency]` and `[control=slider]` each read one field, named once in one table in `pybers.selection.conditions`, and a bare `[kind]` matches any value. A property that is on or off, such as `[lock]` or `[listed]`, is matched by its presence, as CSS's `[disabled]` is, and `:not([lock])` matches the rest. `:empty`, `:formula`, `:merged`, `:conditional`, for conditional highlighting, `:header`, `:footer`, `:hidden-row` and `:hidden-column` read a cell's state, and `:nth-row(an+b)` and `:nth-column(an+b)` its place, counted from one.
- **A named style is selected outside the three positions**, after `@paragraph-style` or `@character-style`, as CSS marks its own named definitions with an at-rule such as `@counter-style`. `::` then separates the name as it separates every position, since a style's name may hold spaces, and `[listed]` is a condition on whether Numbers' menu lists it. A match is a `NamedStyleReference`, its kind and its name, and a sheet whose name starts with `@` is escaped as `\@`. A style's name matches with its case, as a sheet's does, since Numbers holds `Body` and `body` as two styles (findings-06-styles.md).
- **Part of a cell's text is selected by adding `:text("…")` or `:slice(START:END)` after the cells.** Each match is a `TextSliceReference`: the cell's reference plus a start and an end in characters. It always prints as `:slice(START:END)`, whichever form selected it. A slice reaching past the end of a cell's text is rejected rather than shortened.
- **`@` and a kind state what a name is**, `@sheet::Budget`, `Budget::@table::Q3` and `@paragraph-style::Body`, as CSS's `@counter-style` states what it names. A sheet or a table is selected by its name alone, since its place says which it is, so a selection rejects its stated form. Creating one takes that form, since nothing exists yet to tell them apart, and `pybers.findStatedPart` returns the part a selector states.
- **A drawable is selected in the table position by its type after `@`**: `@table`, `@text-box`, `@shape`, `@image`, `@line`, `@group`, or `@chart`, as Numbers' Insert menu labels them, and `@drawable` for every type. A table is still selected by its name too.
- **A drawable's identifier is its archive's, a plain number after `#`**, `Budget::#907404`, as CSS selects one element by its id. Numbers gives no drawable a name, and the identifier survives every save by pybers and by Numbers, and every edit but grouping or ungrouping in Numbers, which replaces a member's (findings-07-drawables.md). pybers keeps it through both, so a script's reference to a member still selects it. A match is a `DrawableReference`, which always prints in that form and so pastes back. CSS rejects an id opening with a digit, and pybers accepts one, since the file stores nothing else. `:nth-of-type(an+b)` filters by position among the drawables of one type in one sheet or group, counted from one at the back.
- **`:has(:text("…"))` keeps each drawable whose text holds a phrase**, as CSS's `:has()` keeps each element holding a match, while `:text("…")` and `:slice(START:END)` after a drawable narrow to part of its text, as after a cell.
- **A drawable's conditions read the properties Numbers' inspector shows**, each named as its property and given the value `show` prints: `[shape=rounded-rectangle]`, `[background=#3a7bd5ff]`, `[opacity=72%]` or `[opacity=0.72]`, as CSS writes either, `[lock]`, `[aspect-ratio-lock]`, `[file="logo.png"]` and `[description="Logo"]`. `:empty` matches a drawable holding no text, and `[paragraph-style=pybers-prose]` the cells and drawables whose text follows that style, as each condition reads the same field wherever a part holds it.
- **A group extends the path as a table does**, `::` separating each level as it separates a table from its cells, so `Budget::#907626::@shape` is each shape in that group, and `Budget::#907817` still reaches one member directly. A selector matches a sheet's top level alone, so `Budget::*` is every drawable there, its tables included, and `**` matches every depth, as a path glob does. Cells follow only a table, so `Budget::*::B3` and `Budget::*[kind=number]` read each table's cells. A table whose name starts with `@` is escaped as `\@`, as a sheet's is.
- **A font is selected as `@font::NAME`**, matching the PostScript names the document's styles state exactly, and a match is a `FontReference`.
- **`document.dependentsFind(reference)` returns every part relying on a named style or a font**, each a frozen `PartDependent`: its `PartDependentKind`, such as a cell, a span of text, a named style or a table, the reference of the part where one exists, and a text box's opening text. A font's dependents are the named styles stating it and the dependents of each variation stating it. The rejection of a style in use, `pybers check`'s fonts and `pybers show` all read this one call.
- **A selector is how text reaches a part.** A script holding the model reads its typed fields instead, `document.styles` for the named styles, and passes a name to the call that changes one, so no script parses a selector to filter parts it already holds.
- **A wildcard matches names in the shell's style**, with `*` and `?`, a table's name without regard to case and a sheet's with it. A backslash takes the next character literally, and `pybers.escapeSelectorName` writes any name so.
- **A reference prints as text every lookup reads back.** Each name is escaped as a selector writes it, so a sheet named `Budget, draft*` prints `Budget\, draft\*` and a table named `a::b` prints `a\:\:b`, and a plain name prints unchanged. Every printed reference is therefore an exact selector for what it selects, and a rejection quotes it verbatim so it pastes back. A reference to a part whose name holds an unescaped special character is rejected, giving the escaped form.
- **An exact name nothing carries is rejected**, listing each name of that kind the document holds, quoted, while a pattern or a condition matching nothing returns nothing. **A malformed selector is rejected**, specifying the part and the column where it sits.
- **Matching is apart from acting.** An action states the selections it accepts. An action on each cell, such as `document.cellSet`, applies to every matched cell it can and reports each one it did not, and why, and one needing one block or one table, such as a merge, rejects any other shape before writing anything, listing what matched.

## Headers and footers

A table's header rows, header columns and footer rows are `table.headers`, set by `table.headersSet(headerRows=1, footerRows=1)`, each from 0 to 5, the most Numbers accepts. Numbers styles headers and footers itself, and a structural edit moves them as Numbers does. A change Numbers would not make is rejected: a count past five, headers and footers leaving no row or no column outside them, whether set or reached by inserting or removing a line, and a change moving a cell read from a file into or out of them, since Numbers re-parents that cell's style and pybers does not.

## One call per command

Each command answers to one public call, and the call does the work.

- **A call returns data and prints nothing.** What it returns is a frozen dataclass, or the model itself, which the caller formats however it likes. `pybers.checkDocument` is the pattern.
- **Every call whose time grows with something other than what its caller passed takes `onProgress`**, a callback that hears each `ProgressStep`, so the caller decides how progress looks, if at all. A document's size decides how long `pybers.open`, `Document.save` and `checkDocument` take, and the fonts installed decide how long `pybers.openTypefaces` takes, so each takes one. A step whose total the call knows carries its count, and a call given no callback reports nothing.
- **Nothing waits for input.** A call that cannot proceed raises.

## Row heights and column widths

`document.trackStyleUpdate(selector, TrackStyle(height=30))` sets the height of every whole row a selector matches, and `TrackStyle(width=90)` the width of every column, in points. `height=AUTO` fits a row to its text, and a column's width is never automatic. A column skips a height, and a row a width. The minimum is 8.35pt, as in Numbers' inspector. `table.trackStyleFind("3").height` is the height a person set, or `AUTO`, and `table.trackStyleFind("B").width` always a length.

**Numbers' box model is CSS's `box-sizing: border-box` with `border-collapse: collapse`.** A row's height and a column's width each include the text, its insets, and half of each border, the neighbor holding the other half. Half of a table's outer border is drawn outside its size.

`table.rangePositionComputed("B2")` returns a cell's frame, with `contentWidth` and `contentHeight` beside its `width` and `height`: the box its insets and borders leave for text, and a merge's for the cell anchoring it.

**An automatic height is known only where the text's font is.** `table.trackStyleComputed("3").height` measures the row's text in the font installed on the machine running pybers, and no value read from a font is kept. It stays `AUTO` where a font is missing or its text needs shaping, as wrapped Arabic does, and pybers never presents an estimate. A height that was set is always known, and so is text on one line at a fixed line height. `table.drawableStyle.height` is `AUTO` while any visible row is, and `sheet.drawableStyleComputed("Costs")` gives the height drawn.

**Each part computes its own dimensions**, through the `SupportsDimensions` protocol: text, a control, a cell, a table and a drawable each return a `Dimensions`, asking whatever they hold.

## Paragraph spaces and indents

`spaceBefore` and `spaceAfter` are the space a paragraph keeps above and below it, in points. Between two paragraphs the larger applies alone, neither shows above the first or below the last, and a paragraph's background fills its space. `indentFirstLine` is measured from the text's edge, as `indentLeft` is, where CSS adds `text-indent` to the left margin, so a first line level with the rest states the same indent.

## Hidden rows and columns

A row or a column is a `CellRange` open on one axis, `3` or `B`, whose `isTrack` is true, so no other object stands for one. `table.trackStyleFind("3")` returns the `TrackStyle` a person set, and `table.trackStyleComputed("3")` how the row shows. A person sets `visible` or `collapse`, and the computed style is `filter`, `category` or `pivot` where one of those hides the row, since that must change before the row can show. `table.select(":hidden-row")` returns every hidden row, and each feeds either call. `document.trackStyleUpdate(selector, TrackStyle(TrackVisibility.COLLAPSE))` hides every whole row and column a selector matches, and `VISIBLE` shows each. A person's own hiding always changes, and what else hides the track keeps hiding it, so showing one that only a filter, a category or a pivot hides is rejected. A table keeps one row and one column outside its headers and footers visible, as Numbers does. A hidden track counts toward no size of its table, and its cells are read and edited as any other's.

## Writing a cell

A value's kind follows its Python type, as the table above lists. A currency amount is a `CurrencyAmount`, a `Decimal` amount with the ISO 4217 code of its currency, `CurrencyAmount(Decimal("1250.00"), "EUR")`, which adds, subtracts and compares only with an amount in the same currency. A number written into a currency cell keeps that cell's currency, as typing into one in Numbers does, and `pybers.currencies` lists the 37 currencies Numbers offers. A currency's symbol and where it sits come from the document's own locale, `document.localeIdentifier` such as `en_IT`, through `document.currencySymbolFind("EUR")` and `document.currencyPattern`, never from a table pybers keeps. An `int` is written as that exact number and a `date` as midnight, and a `float` is rejected in favor of `Decimal`. A date is read as a naive `datetime`, the wall-clock time Numbers stores, and an aware one written is converted to the document's time zone, which `pybers.open(path, timeZone=...)` sets and which defaults to the zone of the machine running pybers.

- **A cell that changes kind takes the Automatic format** for its new kind, as a value typed into a fresh cell does, and loses any control the old value had.
- **A value write never fails because of the cell's format.** A value of the cell's kind keeps its format, and keeps its control while the control can show it; a control that cannot, such as a slider given a number outside its range, is dropped with its format.
- **A value's kind and format always agree.** A format applied that cannot show a cell's value is rejected, specifying both, unless the call passes `CellFormatConflict.AUTOMATIC`. A formula and an empty cell take any format pybers can write, which waits in its family's slot until a result or a value of that kind arrives.
- **One call sets a value, a format, a control or any of them**: `document.cellSet(selector, value, format=..., control=...)` sets every cell a selector matches, each part not given `UNCHANGED` and a control of `None` removing one, and returns `CellChanges`: each change, its format and control before and after, and each part skipped and why, such as a cell a formula backs. Setting only a format is the same call given no value.
- **A cell style is set whole or changed in part**: `cellSet(selector, cellStyle=...)` replaces each cell's own style, `document.cellStyleUpdate(selector, cellStyle)` changes only the properties given, and `document.cellStylePropertyRemove(selector, styleProperty)` clears one, each returning `CellChanges`.
- **A write reports each cell whose kind or format it changed.** A preview is the same write left unsaved, as every command's `--preview` is, so no call takes a `preview` argument.

The reasoning is in `decisions.md`, under writing values and formats.

## A document's language and region

`document.localeIdentifier` is the language and region a document shows its values in, such as `de_DE`, and `document.localeSet("de_DE")` changes it as Numbers' Language & Region does, returning a `LocaleChange`. `pybers.locales` lists the regions offered, and any other is rejected with a `LocaleError` specifying the closest. The save builds each locale field from a table pybers reads from macOS's own locale data before a release, and marks every formula for recalculation, since a result such as `DOLLAR` follows the region. The reasoning is in `decisions.md`, under a document's language and region.

## The JSON form

`pybers.formatJsonForm(subject)` returns a document, a sheet, a table, a table narrowed to one range, or a cell as JSON text, and a list of them as an array, a `(table, range)` pair being that table narrowed. `pybers.parseJsonForm(text)` reads either back into an equal model. It is the one serializer, so a command's `--output-format json` and a script's output are the same text, and any other value a call returns, a `Check` or a `CellChange`, is written by the same rules. Every number is a JSON number with its exact digits, read back exactly with `json.loads(text, parse_float=Decimal, parse_int=Decimal)`. The rule each value follows is in `decisions.md`, and `pybers/interchange/schema.json` describes the form.

## Colors

A `Color` specifies its space and always includes an alpha (opacity). pybers does not convert it to another space. `pybers.Color.parse(text)` reads its one text form and `str(color)` prints it, as the [README](../README.md#colors) shows for each color system.

## Typefaces

A style stores its font as a PostScript name, and a script finds that name before it writes the style. `pybers.openTypefaces()` returns the typefaces pybers knows, the catalog it ships and the fonts installed on the machine running it. `pybers.openTypefaces(path)` returns the fonts of one font file, or of every font file in a folder. `typefaces.select(selector)` returns every `TypefaceFont` a selector matches, as `document.select` does, through the typefaces selector that [the command-line design](cli-design.md#typefaces) defines. `typefaces.font("Avenir Next", weight=600)` returns the one font a typeface, a weight and a slant specify. It rejects a weight or slant the typeface lacks and lists the fonts it has, because Numbers would silently draw a different font, such as an upright one for a missing italic. `typefaces.font(postScriptName="BrandSans-Semibold")` returns the font pybers knows by that name, or `None` when neither the catalog nor this machine knows it, since a style holds only the name and needs no font to write it. `typefaces.featuresFind()` returns the same fonts with the features each includes read from its file into `font.features`, which is otherwise `WITHHELD`, since reading every font takes seconds, and `pybers.findTypefaceFeatures(font)` reads one font's.

## OpenType features and casing

A style's `fontVariant` is a tuple rather than a set, because Numbers stores features as an ordered list and a save must keep the order. It is `INITIAL` when set explicitly to none. Two mutually exclusive values are rejected, and an update replaces only the choices it names, so updating to `lining-nums` replaces `oldstyle-nums` and keeps `proportional-nums`. A variation's feature list replaces its named style's list entirely, as Numbers draws it. Removing `ParagraphStyleProperty.FONT_VARIANT_CAPS`, or another longhand, clears only that longhand's values. A ligature value also sets Numbers' Ligatures menu to Use Default, the one setting that leaves each ligature to its pair, so every combination draws as stated. Reading folds Use None and Use All into the values they draw, and the value is the menu's one owner, so an update or a removal changes both together. `UPPERCASE` turns on the font's capital forms and capital spacing, and in a variation repeats the named style's features beside them. A font, text color or line height set explicitly to none reads as `INITIAL` and is kept through a save, and pybers declines to write one, as [findings-04-text.md](findings/findings-04-text.md) measures.

## Lines

### A cell's borders

`cell.borders` holds a cell's borders, and `document.cellBordersSet(selector, position, style=..., width=..., color=...)` draws them on one block of cells.

- **The position** is a `CellBorderPosition`, the part of the block drawn: `ALL`, `OUTER`, `OUTER_TOP`, `OUTER_RIGHT`, `OUTER_BOTTOM`, `OUTER_LEFT`, `BETWEEN`, `BETWEEN_ROWS` or `BETWEEN_COLUMNS`.
- **The style** is a `CellBorderStyle`: `SOLID`, `DASHED`, `DOTTED` or `HIDDEN`. `None` removes the borders, so the table's own lines show. A style given alone draws 0.35pt black, as Numbers does.
- **Both facing sides of every edge are written**, so a border reads the same from either cell.
- **A merged cell's sides run along the whole merge.** A side reads `MIXED` where positions along it store different strokes, and a block drawn on widens to cover each merge it touches.
- **`table.cellBorderComputed(address, side)`** returns the line an edge displays: the border stored there, the later of two that disagree, or else the table's line for that edge.

### A table's lines and bands

`table.tableStyle` holds a table's lines, and `table.tableStyleSet(...)` sets them, one `TableLine` each:

| Part | Lines |
| ---- | ----- |
| Body | `bodyHorizontalGridlines`, `bodyVerticalGridlines` |
| Header rows | `headerRowsHorizontalGridlines`, `headerRowsVerticalGridlines`, `headerRowsSeparator` |
| Header columns | `headerColumnsHorizontalGridlines`, `headerColumnsVerticalGridlines`, `headerColumnsSeparator` |
| Footer rows | `footerRowsHorizontalGridlines`, `footerRowsVerticalGridlines`, `footerRowsSeparator` |
| The whole table | `tableOutline`, with `tableTitle` and `tableOutlineTitle` beside it |

- **`bandedRows`** is a `TableBand`: whether the table bands its rows, and the band's color, which a hidden band keeps.
- **A band colors every second body row**, from the first, and never a header or footer row. A band of any fill but a color is rejected, since Numbers offers none.
- **A band's gridlines are the lines inside it.** Where two bands meet, the row band's lines prevail.
- **`table.cellFillComputed(address)`** returns the fill a cell displays: its own, else its row's band, else its section's. A merged cell displays its anchor's fill across every row it spans.

### A section's box and paragraph style

`table.tableStyle` also holds the style each section's cells inherit, since Numbers keeps one in each table, and `tableStyleSet` writes a changed one for that table alone.

- **The box** is `bodyCellStyle`, `headerRowsCellStyle`, `headerColumnsCellStyle` or `footerRowsCellStyle`. `table.cellStyleComputed(address)` returns the box a cell displays: its own `cellStyle` over its section's, with the band's fill on a banded row.
- **The paragraph style** is `bodyParagraphStyle` or its counterpart for each other section, each a `ParagraphStyleApplied`. `table.cellParagraphStyleComputed(reference)` returns every property a cell's text displays, including those it inherits from its section, and `table.cellParagraphStyleInheritedFind(reference)` the paragraph style a cell follows from its section. `cell.paragraphStyleInheritedFind()` returns that style only where a plain cell states none of its own, as its JSON form's `paragraphStyleInherited` carries it. `cell.paragraphStylesFind()` returns every paragraph style a cell's text follows: each paragraph's in a rich cell, and otherwise its own or its section's. `[paragraph-style=…]` matches a cell following any of them.

## Rich text

`cell.richText` holds a rich cell's text as a tree, and None where the cell is plain:

```
RichText
└ RichTextParagraph   its ParagraphStyleApplied
  └ RichTextSpan      its text, and a CharacterStyleApplied or None
```

- **The nodes own the text.** `pybers.findParagraphSlices(richText)` and `pybers.findSpanSlices(paragraph, start)` return each node with its position, and a tree that disagrees with its text cannot be built.
- **A rich cell's paragraph styles live in its tree alone**, so its `paragraphStyle` and `paragraphStyleComputed()` are None. A plain cell's `cell.paragraphStyleComputed()` returns every property its text displays.
- **Given a `TextSliceReference`**, `table.cellParagraphStyleComputed` returns the style of the slice's paragraph, and `table.cellCharacterStyleComputed` returns the style of its characters.
- **A span resolves each property** through its variation, its named character style, its paragraph's variation, then that paragraph's named style.
- **A cell reference reports its first character.** A slice reaching parts with different styles is rejected.

## Drawables

`sheet.drawables` holds a sheet's drawables other than its tables, back to front, and `sheet.tables` its tables. A `Drawable` is either: a `Table`, which stays the owner it is and gains `drawableStyle`, or a frozen value of the closed `DrawableOther` family, `drawable.drawableType` saying which, as `ParagraphStyleNamed` is a frozen value the document changes through its calls. Each one's `drawableStyle.zIndex` gives its position in the sheet's whole order, tables counted, so tables and other drawables interleave by it, and a group's `members` hold its own order. A text box or a shape also holds its `text`, a `str` as a cell's value is, and its `richText`, the tree a rich cell holds. A drawable stores its text as rich text whatever its styles, so `richText` is never None. `sheet.drawable(reference)` returns one drawable, as `sheet.table` returns one table.

```python
document = pybers.create("en_US")
sheet = document.sheet()
note = sheet.textBoxAdd("Lorem ipsum", DrawableStyle(left=Decimal(72), top=Decimal(72)))
document.drawableStyleUpdate("Sheet 1::@text-box", DrawableStyle(rotate=Decimal(15), lock=True))
document.drawableCharacterStyleSet(f'{note.reference}:text("ipsum")', "pybers-small-caps")
```

**A property means the same on every part.** A cell's box, a table's sections and a drawable state their properties under CSS's names, and each property has one definition, its name, its value and its text form, wherever it appears. A part takes the properties Numbers offers for it and rejects any other, specifying the property and the part, and `show` prints only the properties a part takes.

| Property | Meaning | Parts taking it |
| -------- | -------------- | --------------- |
| `left`, `top` | Where the drawable's frame sits before its rotation | Every drawable |
| `width`, `height` | Its frame's size before its rotation, or `AUTO` for a text box sized to its text | Every drawable, a table's read from its columns and rows |
| `rotate`, `scale` | Its rotation in degrees, counterclockwise, and `(-1, 1)` for a horizontal flip | Every drawable but a table |
| `opacity` | How opaque it is, in whole hundredths | Every drawable but a table |
| `zIndex` | Its position in its sheet's or group's order | Every drawable |
| `lock`, `aspectRatioLock` | Whether Numbers keeps it from being edited, and from being resized out of proportion | Every drawable, `aspectRatioLock` but a table |
| `background`, `padding`, `verticalAlign`, `textWrap` | Its box, as `CellStyle` states a cell's | A cell, a text box and a shape |
| `border` | The stroke along its edge | A cell, each side apart, and a text box, a shape, an image and a line, as one stroke. `border: hidden` removes it |
| `objectViewBox` | The part of the image its crop shows, a `DrawableViewBox` in the image's own points, or `INITIAL` uncropped | An image |
| `naturalWidth`, `naturalHeight` | The image's own size, read and never set | An image |

- **A length is in points and an angle in degrees, each a `Decimal`**, as every length a style states is, and an opacity is a `Decimal` from 0 to 1.
- **A text box sized to its text reads its width or height as `AUTO`**, never as zero, and its `textWrap` reads `NOWRAP` while its width is `AUTO`. Setting either one sets the other, and changes nothing else. `WRAP` on an automatic text box must come with a `width`, since the layout Numbers stores can be older than the text (findings-07-drawables.md). A shape always wraps its text, so its `textWrap` reads `WRAP` and rejects `NOWRAP`.
- **The frame is the drawable's before rotation**, rotated about its center, as CSS's `left`, `top`, `width` and `height` describe a box before its `rotate`, and as Numbers stores it. Numbers' Arrange tab shows a rotated drawable's X and Y as its bounding box's corner instead (findings-07-drawables.md).
- **A table's `width` and `height` are the sums of its columns' widths and rows' heights**, since Numbers does not keep the frame it stores current (findings-07-drawables.md). Setting either one scales its columns or rows in proportion, as dragging a table's corner does, and moves no other drawable, though Numbers' drag pushes the drawables beside the table along.
- **A group's frame is the box around its members**, each as rotated, since Numbers does not keep the frame it stores current (findings-07-drawables.md). Each member's `left` and `top` start at that box. A group holding a text box sized to its text reads the frame it stores.
- **An image's frame is the part its crop shows**, and `objectViewBox` states that part within the whole image in the image's own points, as CSS's `object-view-box` does, so the frame's size over the view box's is the image's scale. A new view box keeps the whole image where it is and moves the frame to the part it shows, and `INITIAL` shows the whole image. A new size scales the image and its crop together, keeping the frame's top left corner, as Numbers does (findings-07-drawables.md). A crop to a shape reads the box around the shape.
- **A width or a height given alone keeps a locked aspect**: while `aspectRatioLock` holds, the other scales by the same factor, as Numbers keeps a locked image's proportions.
- **A flip is `scale`**, and a vertical flip reads as a horizontal one rotated 180 degrees further, as Numbers stores it.
- **Opacity, a box and a border live in the style several drawables share**, so a change writes a variation over that style, as Numbers does, and leaves the shared style unchanged. An opacity Numbers would not store, finer than a whole percent, is rejected, specifying the nearest it would.
- **`zIndex` counts from one at the back of the drawable's sheet or group**, tables included. Setting it moves the drawable there and keeps the others' order, as Numbers' Arrange buttons do. One call moves one drawable in each sheet or group.
- **A locked drawable rejects every edit but its unlocking**, its text, style, order and removal included, and a locked group every edit to its members, specifying the drawable, as Numbers declines to edit a locked object until it is unlocked.
- **Text wrapping around another drawable is kept as Numbers wrote it.** Every drawable stores Pages' exterior text wrap, and Numbers writes one value for it on all 546 drawables the tests hold and offers no control, so pybers writes that value on a drawable it creates and models none.

**A drawable is also placed by its position on the sheet**: `leftEdge`, `topEdge`, `rightEdge`, `bottomEdge`, `centerX` and `centerY`, each a distance from the sheet's origin, with the drawable's rotation and its groups' included. `left` and `top` place its frame before its rotation, so the two agree only on a drawable that is not rotated. They say "edge" because CSS's `right` and `bottom` count from a container's far side, which a sheet lacks. `sheet.drawableStyleComputed(reference)` fills them in, and `table.rangePositionComputed(range)` does for a cell, a row or any range, so a script puts a rotated shape under a row in one step:

```python
row = table.rangePositionComputed("A3:C3")
document.drawableStyleUpdate(
    "Sheet 1::#907404", DrawableStyle(topEdge=row.bottomEdge, centerX=row.centerX)
)
```

- **An axis takes one position.** `rightEdge` with `centerX` is rejected, and so is `left` with `leftEdge`. Nothing is stored but the `left` and `top` they come to.
- **A size given with no position keeps the drawable's own top left corner where it shows**, as Numbers does, which changes the `left` and `top` of a rotated drawable. A position given with the size is met instead.
- **A position that depends on an automatic size is `UNDETERMINED` where that size is unknown**, as where its font is not on the machine, and setting it is rejected. pybers takes no size from the layout Numbers stores, which can be older than the text (findings-07-drawables.md).
- **A member's `left` and `top` start at its group, and its edges at the sheet.** In a rotated or flipped group the two cannot be given together.

Each edit is one call, named as a cell's is, returning `DrawableChanges`, and `sheet.textBoxAdd` returns the text box it added, as `sheet.tableAdd` returns its table:

- **`sheet.textBoxAdd(text, drawableStyle=None, paragraphStyle=None)`** adds a text box at the front, sized to its text unless given a `width`. A `left` not given is 0, and a `top` not given is below everything on the sheet. `paragraphStyle` is a named style's name, and without one the text takes the style the document's text box preset takes, as a text box inserted in Numbers does: `pybers-prose` in a document pybers created, and normally `Body` in one Numbers made. The text box has its identifier immediately, so a script selects and edits it before saving.
- **`document.drawableSet(selector, text, paragraphStyle=...)`** sets the text, the paragraph style, or both, of every matching text box and shape. New text keeps the style of the first paragraph it replaces. Text in a drawable always follows a named paragraph style, so there is none to remove.
- **`document.drawableStyleUpdate(selector, drawableStyle)`** changes each property given on every drawable matched and keeps every other.
- **`document.drawableParagraphStyleUpdate`, `drawableParagraphStylePropertyRemove`, `drawableCharacterStyleSet`, `drawableCharacterStyleUpdate` and `drawableCharacterStylePropertyRemove`** style a drawable's text and its slices, as their `cell` counterparts style a cell's, through the one implementation both share. `sheet.drawableParagraphStyleComputed(reference)` and `sheet.drawableCharacterStyleComputed(reference)` return what a slice of it shows.
- **`sheet.groupAdd(selector)`** joins the drawables matched, none a table and all on one level of that sheet, into a new group at the place of its frontmost member, so a member further back moves forward as in Numbers, and **`document.drawablesMove(selector, destination)`** moves drawables into a group or a sheet, each keeping its position, so moving every drawable out of a group ungroups it and a group left empty goes. A group's frame is its members' bounding box, each member placed relative to it, and resizing a group resizes its members, as Numbers stores both.
- **`document.drawableRemove(selector)`** removes each drawable matched except a table, a group with its members, and an image's file only once no other drawable uses it. Its `DrawableChange` has no `drawableStyleAfter`. A group whose last member is removed goes with it, and a line connected to a removed drawable stays. A chart takes its formulas with it, and an unrecognized drawable is rejected.

No property spaces drawables apart. Numbers' Distribute moves drawables once and stores nothing, so spacing is a script's arithmetic over `left` and `width`.

## What is stored

pybers reports stored values and never calculates. A formula is returned as its formula, with the value Numbers last cached beside it, marked stale once an edit has changed a cell the formula reads. Numbers recalculates it on next opening.

## Errors

**A value is judged in one place, whichever way it arrives.** A parser rejects only text it cannot read, and the check every edit shares judges the value, so a script's `ParagraphStyle(fontSize=-5)` and the command line's `font-size: -5pt` get the same message. A limit written in a parser never reaches a script. `tests/test_style_parity.py` gives every style property's limit to every call that takes it, and fails when a property is missing from its list.

**A type owns the rules for its values.** A type an edit takes has a `validate()` method, which the `SupportsValidate` protocol states for the type checker, and how it judges is its own affair. A flat type extends `Validated` and lists a rule for each field, and one with a field and no rule fails as the class is defined. A value that could never be valid, such as a range running backward or a stroke with no color, is rejected as it is built, in `__post_init__`. Every check two types share is one function in `pybers.validation`.

**Values are validated twice, and reading never validates.** An edit calls `validate()` so a script's error specifies its causing line. The save validates everything that changed before it touches an archive, so no path around the edits reaches a file. A value the document's file already holds is kept and not judged, since Numbers stores values it does not draw and a document holding one must still open and save. A state that a later edit may put right, such as a table whose last visible row is removed, is judged on saving alone. `document.validate()` raises what a save would raise and changes nothing, so a long session asks it at any time.

Every error is a `PybersError`, and its message is built and worded by the rules of [the message design](message-design.md). A document pybers cannot read raises `ReadError`, a write it cannot complete `WriteError`, and a feature's own errors live with that feature. A call never prints an error. It returns a failure only when examining one is its purpose, as `checkDocument` does, and raises every other.
