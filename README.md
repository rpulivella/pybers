<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo/pybers-lockup-dark.svg">
  <img src="docs/logo/pybers-lockup-light.svg" alt="pybers: a selected spreadsheet cell holding the Python prompt and a cursor, beside the name" width="272">
</picture>

# pybers

Read and write Apple Numbers documents from Python, with the aim that an edit made by script is as reliable as one made in Numbers by hand.

[![health](https://github.com/rpulivella/pybers/actions/workflows/health.yml/badge.svg?branch=develop)](https://github.com/rpulivella/pybers/actions/workflows/health.yml)
[![coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/rpulivella/pybers/coverage/badge.json)](https://github.com/rpulivella/pybers/blob/coverage/README.md)
[![License](https://img.shields.io/github/license/rpulivella/pybers)](LICENSE)

> **Status, 1 December 2026:** pybers is early and unreleased. The Python library reads and writes real `.numbers` files, the command line has seven commands, `pybers check`, `pybers show`, `pybers set`, `pybers add`, `pybers update`, `pybers rename` and `pybers remove`, and nothing is on PyPI.

## Command line

`pybers check FILE` says whether pybers can read a document, what it is running on, the tree of its sheets and tables, each shown by its kind and size, and each font the document uses with where pybers knows it, in a form safe to paste into a public bug report. `--names` shows the name of each sheet and table and the address of each unrecognized cell, for the person holding the document.

`pybers set FILE SELECTOR [VALUE] [--cell-format FORMAT] [--cell-control CONTROL] [--cell-style STYLE] [--paragraph-style STYLE] [--character-style STYLE] [--border POSITION] [--locale LOCALE]` replaces the value, the format, the control, the cell style, the paragraph style, the character style and the borders of every cell a [selector](#selectors) matches, each part optional and a part not given left as it was. `pybers update` changes only the properties it is given and keeps the rest, and `pybers remove` clears one. It skips a cell a formula backs, and reads the value as a number, a currency amount, a boolean, a date, a duration or text unless `--kind` specifies it. It prints each cell it wrote as `pybers show` prints it, and each it skipped on stderr with the reason. It changes FILE itself, `-o NEW` writes the change to a new document instead, and `--preview` shows the change without writing it:

```bash
pybers set budget.numbers "Summary::Costs::B4" 1250.00
pybers set budget.numbers "Summary::Costs::G4" "1250.00 EUR"
pybers set budget.numbers "Summary::Costs::C4" "2026-10-20 09:30"
pybers set budget.numbers "Summary::Costs::D4" "1h 30m"
pybers set budget.numbers "Summary::Costs::E4" TRUE
pybers set budget.numbers "Summary::Costs::F4" 1:30 --kind duration
pybers set budget.numbers "Summary::Q*::B2" 0 --preview   # B2 of every quarter
```

`--cell-format` takes a format as `pybers show` prints one: its family, then each setting as a CSS declaration, `automatic` leaving the choice to Numbers. A value of the cell's kind keeps its format, and a value of another kind takes that kind's Automatic format, as typing does in Numbers. A format that cannot show a cell's value leaves the cell as it is, and pybers names both, unless `--conflict automatic` gives that cell the Automatic format and says why on stderr. `--cell-control none` removes a control:

```bash
pybers set budget.numbers "Summary::Costs::B4" --cell-format number      # chosen, not Automatic
pybers set budget.numbers "Summary::Costs::B2:B9" --cell-format automatic
pybers set budget.numbers "Summary::Costs::D4" 90 --kind number --cell-format number
pybers set budget.numbers "Summary::Costs::B2:F9" --cell-format number --conflict automatic
pybers set budget.numbers "Summary::Costs::H4" --cell-control none
```

`--cell-style` takes a cell's box as `pybers show` prints it: `background`, `padding`, `vertical-align` and `text-wrap` as CSS declarations, and `none` removes the cell's own style. The style given replaces the cell's whole box, so a property omitted returns to what the table gives the cell, and a property equal to what the table gives it is not stored. A merged block takes the style once:

```bash
pybers set budget.numbers "Summary::Costs::B2:B9" --cell-style "background: #ffd60aff; padding: 6pt"
pybers set budget.numbers "Summary::Costs::A1" --cell-style "vertical-align: middle; text-wrap: nowrap"
pybers set budget.numbers "Summary::Costs::B2:B9" --cell-style none
```

A background is a color in any form [Colors](#colors) lists, or `none` for no fill even where the table gives the cell one. A gradient or image background is read and kept but not yet written, and padding is one length for every side, since Numbers offers one. For either, pybers names what it cannot write and writes nothing.

`pybers update --cell-style` changes only the properties it states and keeps every other property each cell states, and `pybers remove --cell-style-property` clears one property, so the cell shows what its table gives it there. Each reports `Nothing written` when every cell already holds what it was given:

```bash
pybers update budget.numbers "Summary::Costs::B2:B9" --cell-style "padding: 12pt"
pybers remove budget.numbers "Summary::Costs::B2" --cell-style-property background
```

`--paragraph-style` takes the paragraph style a cell's text follows, as `pybers show` prints it: a named style's name, then any declarations overriding it, such as `Heading; font-weight: bold`. Declarations alone override the style of the cell's section, and `none` removes the cell's own style so it follows its section again. A name holding `;`, `:` or a quotation mark is written in quotes. Applying a named style replaces whatever the cell overrode, as Numbers does, and on a cell holding rich text it reaches every paragraph. `pybers update --paragraph-style` overrides only the properties it states and keeps the rest, the same option that updates a named style when the selector matches one, and `pybers remove --paragraph-style-property` clears one override, so the cell shows its named style's value:

```bash
pybers set report.numbers "Summary::Costs::A1" --paragraph-style Heading
pybers set report.numbers "Summary::Costs::A2:A9" --paragraph-style "Body; text-align: right"
pybers update report.numbers "Summary::Costs::A2:A9" --paragraph-style "font-weight: bold"
pybers update report.numbers "Summary::Costs::A2:A9" --paragraph-style "space-before: 6pt; space-after: 12pt"
pybers remove report.numbers "Summary::Costs::A2:A9" --paragraph-style-property text-align
```

Part of a cell's text is selected by adding `:text("…")` or `:slice(START:END)` to a cell: the first matches each occurrence of a text, and the second the characters between two positions, counted as Python counts them. `--character-style` takes a named character style, declarations or both, as `--paragraph-style` does, and `--paragraph-style` given part of a cell's text styles each paragraph it reaches. A cell becomes rich text only while part of its text looks different from the rest, and returns to plain text once none does, as Numbers stores it. `pybers show` prints a rich cell's paragraphs, each over its spans, every line with the slice it covers, which pastes back as a selector:

```bash
pybers update report.numbers 'Summary::Costs::A1:text("Total")' --character-style "font-weight: bold"
pybers set report.numbers "Summary::Costs::A1:slice(6:9)" --character-style Emphasis
pybers set report.numbers 'Summary::Costs::A1:text("note")' --paragraph-style Heading
pybers remove report.numbers 'Summary::Costs::A1:text("Total")' --character-style-property font-weight
pybers show report.numbers "Summary::Costs::A1"
```

pybers names a font's OpenType features with CSS's `font-variant` keywords. Each longhand takes these values:

| Longhand | Values |
| --- | --- |
| `font-variant-numeric` | `lining-nums` or `oldstyle-nums`, `proportional-nums` or `tabular-nums`, `diagonal-fractions` or `stacked-fractions`, `ordinal`, `slashed-zero` |
| `font-variant-caps` | `small-caps`, `all-small-caps`, `petite-caps`, `all-petite-caps` |
| `font-variant-position` | `super`, `sub` |
| `font-variant-ligatures` | `common-ligatures`, `discretionary-ligatures`, `historical-ligatures` and `contextual`, each also with `no-` before it |
| `font-variant-alternates` | `styleset(1)` to `styleset(20)`, `swash`, `historical-forms` |

The `font-variant` shorthand combines values from any longhand. `normal` requests no features, so the font draws its defaults. A feature Numbers stores that has no CSS keyword prints as `aat(TYPE SELECTOR)`. An update replaces only the choices it names: updating to `lining-nums` replaces `oldstyle-nums` and keeps `proportional-nums`. `pybers remove --paragraph-style-property` clears one longhand.

`text-transform` sets the letter case: `uppercase` is Numbers' All Caps, `capitalize` its Start Case and `title-case` its Title Case. `uppercase` also turns on the font's capital forms and capital spacing, so parentheses and dashes sit at capital height where the font has those glyphs. pybers never writes Numbers' Small Caps, which shrinks capitals rather than using the font's small capitals, and setting `font-variant-caps` or `text-transform` removes it:

```bash
pybers update report.numbers "Summary::Costs::B2:B9" --paragraph-style "font-variant: oldstyle-nums proportional-nums"
pybers update report.numbers "Summary::Costs::B2:B9" --paragraph-style "font-variant-caps: all-small-caps"
pybers update report.numbers "Summary::Costs::A1" --paragraph-style "text-transform: uppercase"
pybers remove report.numbers "Summary::Costs::B2:B9" --paragraph-style-property font-variant-caps
```

`letter-spacing` sets Numbers' Character Spacing as a percentage of the font size, `10%`, and `normal` or `0` is none. `baseline-shift` moves text up or down by a signed length in points, `3pt` raising it and `-3pt` lowering it. A baseline shift is never a superscript, which is `font-variant-position: super`. Numbers' own fields take whole numbers, and Numbers draws the fraction pybers writes, such as `2.5%` or `1.5pt`:

```bash
pybers update report.numbers "Summary::Costs::A1" --paragraph-style "letter-spacing: 5%"
pybers update report.numbers 'Summary::Costs::A1:text("2")' --character-style "baseline-shift: 3pt"
pybers remove report.numbers "Summary::Costs::A1" --paragraph-style-property letter-spacing
```

Numbers draws a paragraph style's numerals on every kind of cell, so numbers, currencies, dates, durations and formula results take them as text does. `pybers-prose` draws oldstyle proportional numerals, which do not align, so a column of amounts in it is aligned by giving its whole range lining tabular numerals in one call:

```bash
pybers set report.numbers "Summary::Costs::B2:B9" --paragraph-style "pybers-prose; font-variant-numeric: lining-nums tabular-nums"
```

pybers checks each feature against the font that draws it, because Numbers draws text as if a feature the font lacks were never stated. A feature a style states that its font lacks is rejected, naming the font and the value. Changing a style's font to one that lacks some of its features writes the font, drops those features and reports each style that loses them. An off value, such as `no-common-ligatures`, with nothing to turn off is dropped and reported the same way. A font pybers cannot find on the machine running it is written as given, and its features are reported as not validated:

```console
$ pybers set prices.numbers "::Prices::A1" --paragraph-style "font-family: Fira Sans; font-weight: 350; font-variant-numeric: oldstyle-nums" --typefaces fonts/
$ pybers set prices.numbers '::Prices::A1:text("Lorem")' --character-style "font-variant-caps: small-caps"
$ pybers set prices.numbers "::Prices::A1" --paragraph-style "font-family: Georgia; font-variant-caps: small-caps"
pybers set: 'small-caps' is not a feature the font Georgia includes. The choices are proportional-nums. Nothing was written.
$ pybers update prices.numbers "@paragraph-style::pybers-base" --paragraph-style "font-family: Georgia"
Skipped: @paragraph-style::pybers-base  states lining-nums and tabular-nums, which Georgia lacks, so they were dropped
```

`--border` draws borders on one block of cells, at a position named for the part of the block it draws: `all`, `outer`, `outer-top`, `outer-right`, `outer-bottom`, `outer-left`, `between`, `between-rows` or `between-columns`. `--border-style` is `solid`, `dashed` or `dotted`, `--border-width` a length such as `1pt` and `--border-color` a color, and a style given alone draws 0.35pt black, as Numbers does. `hidden` draws nothing and hides the table's line there, as Numbers' No Border does, and `none` removes the borders so the table's own lines show. A merged cell is bordered whole:

```bash
pybers set budget.numbers "Summary::Costs::B2:D9" --border outer --border-style dashed --border-width 1pt --border-color black
pybers set budget.numbers "Summary::Costs::B2:D9" --border between-rows
pybers set budget.numbers "Summary::Costs::B2:D9" --border all --border-style none
```

`pybers update --table-style` changes the lines a table draws, as `pybers show` prints them: `table-outline`, `table-title`, `table-outline-title`, and the gridlines and separators of its body, header rows, header columns and footer rows, each `width style color` or `none`. A line's `-width`, `-style` or `-color` changes one part of it, and updating a table to what it already draws writes nothing:

```bash
pybers update budget.numbers "Summary::Costs" --table-style "body-vertical-gridlines: none; table-outline: 1pt solid black"
pybers update budget.numbers "Summary::Costs" --table-style "table-outline-color: #ff3b30ff; table-outline-title: true"
```

`pybers update --track-style` sets a row's height, a column's width, and visibility. Select a row by number, a column by letter, or either by a pattern or by whether it is hidden:

```bash
pybers update budget.numbers "Summary::Costs::3" --track-style "height: 30pt"
pybers update budget.numbers "Summary::Costs::B:D" --track-style "width: 90pt"
pybers update budget.numbers "Summary::Costs::3" --track-style "height: auto"
pybers update budget.numbers "Summary::Costs::3" --track-style "visibility: collapse"
pybers update budget.numbers "Summary::Costs::B, Summary::Costs::*:nth-row(3n)" --track-style "visibility: collapse"
pybers update budget.numbers "Summary::Costs::*:hidden-row" --track-style "visibility: visible"
```

A set height is fixed, and `height: auto` fits the row to its text. A column's width is never automatic. The minimum is 8.35pt. Both sizes match Row & Column Size in Numbers' inspector, and include the insets and half of each border, as CSS's `box-sizing: border-box` with `border-collapse: collapse` does.

A hidden row keeps its contents, which are read and edited as any other's, and a formula still counts them. `pybers show` prints `visibility: filter` or `visibility: category` where a filter or a collapsed category hides a row, and only changing that in Numbers shows it. As in Numbers, a table keeps at least one row and one column outside its headers and footers visible.

`banded-rows` colors every second body row, counted from the first, beneath any fill a cell has of its own, and never a header or footer row. It takes a color, or `none` to turn banding off, which keeps the color for the next time it is on, and `banded-rows-background` changes the color alone. `pybers show` prints a band that is off as `hidden` and its color:

```bash
pybers update budget.numbers "Summary::Costs" --table-style "banded-rows: #f2f2f7ff"
pybers update budget.numbers "Summary::Costs" --table-style "banded-rows: none"
pybers show budget.numbers "Summary::Costs" | grep banded-rows   # banded-rows: hidden #f2f2f7ff
```

A table's style also holds the box each section's cells take unless they state their own: `body`, `header-rows`, `header-columns` and `footer-rows`, each with `-background`, `-padding`, `-vertical-align` and `-text-wrap`, written as `--cell-style` writes them. It holds the paragraph style each section's text follows too, `body-paragraph-style: Heading`, then each override as `body-text-align: center`, written as `--paragraph-style` writes them, and naming a style clears the section's overrides. A changed box is written for that table alone, so another table sharing its theme's style keeps its own, and `pybers show` prints each cell's own style beside the style it computes, every layer resolved:

```bash
pybers update budget.numbers "Summary::Costs" --table-style "header-rows-background: #ffd60aff; header-rows-vertical-align: middle"
pybers show budget.numbers "Summary::Costs::B1" | grep "Cell style"
#   Cell style: none
#   Cell style computed: background: #ffd60aff; padding: 4pt; vertical-align: middle; text-wrap: wrap
```

A named paragraph or character style is selected as `@paragraph-style::NAME` or `@character-style::NAME`, and the same verbs act on it. `--paragraph-style` and `--character-style` take a style's declarations as `pybers show` prints them, a font chosen among the typefaces pybers knows or, with `--typefaces PATH`, among a font file's. `pybers add` creates one, a paragraph style copying each property it leaves unstated from `--source`. `pybers update` changes the properties given on every style a selector matches, `pybers rename` gives one style a new name and keeps its place in Numbers' menu, and `pybers remove` removes each style matched, keeping one in use until `--replacement` names the style its users take, as Numbers asks:

```bash
pybers show report.numbers "@paragraph-style"                       # every paragraph style
pybers show report.numbers "@character-style::*:not([listed])"      # the ones no menu offers
pybers add report.numbers "@paragraph-style::Heading Fira" --paragraph-style "font-family: Fira Sans; font-weight: 600; font-size: 18pt" --source Body
pybers update report.numbers "@paragraph-style::Heading*" --paragraph-style "font-size: 20pt"
pybers rename report.numbers "@character-style::Book Title" "Title Italic"
pybers remove report.numbers "@paragraph-style::Old Body" --replacement Body
```

A document `pybers.create` makes offers pybers' own text styles in Seravek, each described under [The styles a created document offers](#the-styles-a-created-document-offers): `pybers-base` for numbers in tables, `pybers-prose` for written text, `pybers-heading` for headings, `pybers-label` for the text inside a shape, and the character styles `pybers-all-caps` and `pybers-small-caps`. A style stating numerals its font does not draw as stated is rejected, specifying the typeface and the combination:

```bash
pybers set notes.numbers "Sheet 1::Notes::A1" "Quarterly review" --paragraph-style pybers-heading
pybers set notes.numbers "Sheet 1::Notes::A2" "Revenue rose 12% (see note 3)." --paragraph-style pybers-prose
pybers show notes.numbers "@paragraph-style::pybers-*"             # what each states
```

`pybers show` prints each style's dependents, every cell, run of text and style relying on it, and `@font` shows each font the document's styles state, with its dependents, so a person learns where a font is used before replacing it:

```bash
pybers show report.numbers "@font"                         # every font, each with its dependents
pybers show report.numbers "@font::AvenirNext-DemiBold"    # one font
```

A format applies to every cell a range holds, an empty one included, as Numbers keeps it for whatever is typed in later. A formula takes its format whatever its result, and Numbers shows it whenever the result is of the format's kind. pybers sets each family the Data Format menu offers as its own ticket adds it, so for now a format is Automatic or the family Automatic picks for the value, and a control can be removed but not yet given. For anything else, pybers names what it cannot set and writes nothing.

A date is stored as wall-clock time, as Numbers stores it. One given with an offset, such as `2026-10-20T16:00Z`, is written as the time it was in the zone pybers is running in, or in the zone `--time-zone America/New_York` specifies.

`--kind` specifies one of these kinds:

- `number`: `1250.00`, `-3.5`, `1e3`
- `currency`: an amount and the ISO 4217 code of a currency Numbers offers, `1250.00 EUR`
- `boolean`: `TRUE` or `FALSE`, in any case
- `date`: a date or a date and time in ISO 8601, `2026-10-20` or `2026-10-20 09:30`
- `duration`: Numbers' own units, `1h 30m` or `2d 4h`, or a clock, `1:30`
- `text`: anything, kept exactly as given

`pybers show FILE` prints a whole document, and `pybers show FILE SELECTOR` prints every part a [selector](#selectors) matches, each in full and one after another. Each part opens with a line specifying it and folding what describes it, its children indented beneath it, and a count of zero is omitted. `pybers show` never writes to the document.

```console
$ pybers show shapes.numbers
Locale: en_US

▌Sheets
Sheet: Sheet 1  2 tables

  Table: Sheet 1::Table 1  z-index 1  12 rows × 8 columns  26 cells
    Drawable style: left: 0pt; top: 0pt; width: 784pt; height: auto
    Drawable style computed: height: 312.84pt; left-edge: 0pt; top-edge: 0pt; right-edge: 784pt; bottom-edge: 312.84pt; center-x: 392pt; center-y: 156.42pt
    Table style:
      table-outline: 0.35pt solid #000000ff
…
```

A cell folds the fields of its JSON form, in that form's order, and the named styles it draws with follow it:

```console
$ pybers show shapes.numbers "Sheet 1::Table 1::A11"
▌Cells
Cell: Sheet 1::Table 1::A11
  Value: 55   Kind: number   Formula text: =SUM(A1:A10)   Value cached: true
  Format: number (automatic)   Control: none
  Cell style: none
  Cell style computed: background: none; padding: 4pt; vertical-align: top; text-wrap: wrap
  Paragraph style: none   Inherits: Table Style 2
  Rich text: none
  Borders: none
  Unrecognized type code: none
  Drawable style computed: left-edge: 0pt; top-edge: 200.7pt; right-edge: 98pt; bottom-edge: 220.77pt; center-x: 49pt; center-y: 210.735pt; content-width: 89.65pt; content-height: 11.72pt

▌Named styles
Paragraph style: @paragraph-style::Table Style 2 ‹UNLISTED›
  Properties:
    font-family: Helvetica Neue
    font-weight: 400
    font-slant: normal
    font-size: 10pt
    text-color: #000000ff
    text-transform: none
    font-variant: normal
    letter-spacing: normal
    baseline-shift: 0pt
    text-align: auto
    line-height: 1
    indent-first-line: 0pt
    indent-left: 0pt
    indent-right: 0pt
    space-before: 0pt
    space-after: 0pt
```

Several matches print each part exactly as it prints alone:

```console
$ pybers show shapes.numbers "::A11, *::Table 2[kind=number]"
▌Cells
Cell: Sheet 1::Table 1::A11
  Value: 55   Kind: number   Formula text: =SUM(A1:A10)   Value cached: true
  Format: number (automatic)   Control: none
  Cell style: none
  Cell style computed: background: none; padding: 4pt; vertical-align: top; text-wrap: wrap
  Paragraph style: none   Inherits: Table Style 2
  Rich text: none
  Borders: none
  Unrecognized type code: none
  Drawable style computed: left-edge: 0pt; top-edge: 200.7pt; right-edge: 98pt; bottom-edge: 220.77pt; center-x: 49pt; center-y: 210.735pt; content-width: 89.65pt; content-height: 11.72pt

Cell: Sheet 1::Table 2::A1
  Value: 42   Kind: number   Formula text: none   Value cached: false
  Format: number (automatic)   Control: none
  Cell style: none
  Cell style computed: background: none; padding: 4pt; vertical-align: top; text-wrap: wrap
  Paragraph style: none   Inherits: Table Style 2
  Rich text: none
  Borders: none
  Unrecognized type code: none
  Drawable style computed: left-edge: 0pt; top-edge: 362.84003pt; right-edge: 98pt; bottom-edge: 382.91003pt; center-x: 49pt; center-y: 372.87503pt; content-width: 89.65pt; content-height: 11.72pt

▌Named styles
Paragraph style: @paragraph-style::Table Style 2 ‹UNLISTED›
  Properties:
    font-family: Helvetica Neue
    font-weight: 400
    font-slant: normal
    font-size: 10pt
    text-color: #000000ff
    text-transform: none
    font-variant: normal
    letter-spacing: normal
    baseline-shift: 0pt
    text-align: auto
    line-height: 1
    indent-first-line: 0pt
    indent-left: 0pt
    indent-right: 0pt
    space-before: 0pt
    space-after: 0pt
```

`--output-format json` prints the JSON form of what is selected, exactly as `pybers.formatJsonForm` writes it for a script, a selector's parts always as an array and a range as its table narrowed to it, and `pybers.parseJsonForm` reads it back, so a script and the command never disagree.

<details>
<summary>The JSON of the cell and of the table above</summary>

Each table's `tableStyle`, its lines, its band and the box each section shows, is abridged to `{ … }` here.

```console
$ pybers show shapes.numbers "Sheet 1::Table 1::A11" --output-format json
[
  {
    "jsonFormVersion": 31,
    "sheetName": "Sheet 1",
    "cell": "A11",
    "table": {
      "name": "Table 1",
      "identifier": "f3617f67f94a592f36e14fa6cc9846f8",
      "rowCount": 12,
      "colCount": 8,
      "headers": {
        "headerRows": 0,
        "headerColumns": 0,
        "footerRows": 0
      },
      "tableStyle": { … },
      "mergeRanges": [],
      "cells": [
        {
          "address": "A11",
          "value": 55,
          "kind": "number",
          "formulaText": "=SUM(A1:A10)",
          "valueCached": true,
          "presentation": {
            "format": {
              "formatFamily": "automatic",
              "computed": {
                "formatFamily": "number"
              }
            },
            "control": null
          },
          "cellStyle": null,
          "cellStyleComputed": {
            "background": {
              "fillType": "none"
            },
            "padding": 4,
            "verticalAlign": "top",
            "textWrap": "wrap"
          },
          "paragraphStyle": null,
          "paragraphStyleInherited": {
            "name": "Table Style 2",
            "variation": null
          },
          "paragraphStyleComputed": {
            "font": "HelveticaNeue",
            "fontWeight": "normal",
            "fontSlant": "normal",
            "fontSize": 10,
            "textColor": {
              "colorSpace": "srgb",
              "components": [
                0,
                0,
                0
              ],
              "alpha": 1,
              "headroom": 1
            },
            "textTransform": "none",
            "fontVariant": "INITIAL",
            "letterSpacing": 0,
            "baselineShift": 0,
            "archiveFields": {},
            "textAlign": "auto",
            "lineHeight": {
              "mode": "lines",
              "amount": 1
            },
            "indentFirstLine": 0,
            "indentLeft": 0,
            "indentRight": 0,
            "spaceBefore": 0,
            "spaceAfter": 0,
            "archiveParagraphFields": {}
          },
          "richText": null,
          "borders": {
            "top": null,
            "right": null,
            "bottom": null,
            "left": null
          },
          "unrecognizedTypeCode": null,
          "formula": "WITHHELD"
        }
      ],
      "defaultRowHeight": 19.929932,
      "defaultColumnWidth": 98,
      "trackStyles": {},
      "trackStylesComputed": {},
      "filter": null,
      "unsupported": [],
      "drawableStyle": {
        "left": 0,
        "top": 0,
        "width": 784,
        "height": "AUTO",
        "leftEdge": null,
        "rightEdge": null,
        "topEdge": null,
        "bottomEdge": null,
        "centerX": null,
        "centerY": null,
        "rotate": null,
        "scale": null,
        "zIndex": 1,
        "lock": false,
        "aspectRatioLock": null,
        "opacity": null,
        "background": null,
        "padding": null,
        "verticalAlign": null,
        "textWrap": null,
        "border": null,
        "markerStart": null,
        "markerEnd": null,
        "objectViewBox": null,
        "contentWidth": null,
        "contentHeight": null,
        "naturalWidth": null,
        "naturalHeight": null
      }
    },
    "documentTables": [
      {
        "sheetPosition": 1,
        "sheetName": "Sheet 1",
        "name": "Table 1",
        "identifier": "f3617f67f94a592f36e14fa6cc9846f8",
        "rowCount": 12,
        "colCount": 8
      },
      {
        "sheetPosition": 1,
        "sheetName": "Sheet 1",
        "name": "Table 2",
        "identifier": "7fc8ce14cf4a692b380f869beca4f9ce",
        "rowCount": 10,
        "colCount": 5
      },
      {
        "sheetPosition": 2,
        "sheetName": "Sheet 2",
        "name": "Table 1",
        "identifier": "25e772dc0a40af2e3961d79e7e3be9ad",
        "rowCount": 10,
        "colCount": 5
      }
    ]
  }
]
```

```console
$ pybers show shapes.numbers "*::Table 2" --output-format json
[
  {
    "jsonFormVersion": 31,
    "sheetName": "Sheet 1",
    "table": {
      "name": "Table 2",
      "identifier": "7fc8ce14cf4a692b380f869beca4f9ce",
      "rowCount": 10,
      "colCount": 5,
      "headers": {
        "headerRows": 0,
        "headerColumns": 0,
        "footerRows": 0
      },
      "tableStyle": { … },
      "mergeRanges": [],
      "cells": [
        {
          "address": "A1",
          "value": 42,
          "kind": "number",
          "formulaText": null,
          "valueCached": false,
          "presentation": {
            "format": {
              "formatFamily": "automatic",
              "computed": {
                "formatFamily": "number"
              }
            },
            "control": null
          },
          "cellStyle": null,
          "cellStyleComputed": {
            "background": {
              "fillType": "none"
            },
            "padding": 4,
            "verticalAlign": "top",
            "textWrap": "wrap"
          },
          "paragraphStyle": null,
          "paragraphStyleInherited": {
            "name": "Table Style 2",
            "variation": null
          },
          "paragraphStyleComputed": {
            "font": "HelveticaNeue",
            "fontWeight": "normal",
            "fontSlant": "normal",
            "fontSize": 10,
            "textColor": {
              "colorSpace": "srgb",
              "components": [
                0,
                0,
                0
              ],
              "alpha": 1,
              "headroom": 1
            },
            "textTransform": "none",
            "fontVariant": "INITIAL",
            "letterSpacing": 0,
            "baselineShift": 0,
            "archiveFields": {},
            "textAlign": "auto",
            "lineHeight": {
              "mode": "lines",
              "amount": 1
            },
            "indentFirstLine": 0,
            "indentLeft": 0,
            "indentRight": 0,
            "spaceBefore": 0,
            "spaceAfter": 0,
            "archiveParagraphFields": {}
          },
          "richText": null,
          "borders": {
            "top": null,
            "right": null,
            "bottom": null,
            "left": null
          },
          "unrecognizedTypeCode": null,
          "formula": null
        }
      ],
      "defaultRowHeight": 19.929932,
      "defaultColumnWidth": 98,
      "trackStyles": {},
      "trackStylesComputed": {},
      "filter": null,
      "unsupported": [],
      "drawableStyle": {
        "left": 0,
        "top": 362.84003,
        "width": 490,
        "height": "AUTO",
        "leftEdge": null,
        "rightEdge": null,
        "topEdge": null,
        "bottomEdge": null,
        "centerX": null,
        "centerY": null,
        "rotate": null,
        "scale": null,
        "zIndex": 2,
        "lock": false,
        "aspectRatioLock": null,
        "opacity": null,
        "background": null,
        "padding": null,
        "verticalAlign": null,
        "textWrap": null,
        "border": null,
        "markerStart": null,
        "markerEnd": null,
        "objectViewBox": null,
        "contentWidth": null,
        "contentHeight": null,
        "naturalWidth": null,
        "naturalHeight": null
      }
    },
    "documentTables": [
      {
        "sheetPosition": 1,
        "sheetName": "Sheet 1",
        "name": "Table 1",
        "identifier": "f3617f67f94a592f36e14fa6cc9846f8",
        "rowCount": 12,
        "colCount": 8
      },
      {
        "sheetPosition": 1,
        "sheetName": "Sheet 1",
        "name": "Table 2",
        "identifier": "7fc8ce14cf4a692b380f869beca4f9ce",
        "rowCount": 10,
        "colCount": 5
      },
      {
        "sheetPosition": 2,
        "sheetName": "Sheet 2",
        "name": "Table 1",
        "identifier": "25e772dc0a40af2e3961d79e7e3be9ad",
        "rowCount": 10,
        "colCount": 5
      }
    ]
  }
]
```

</details>

`pybers show typefaces` prints every font pybers knows: the fonts this machine offers, and a catalog of the fonts macOS installs. pybers ships that catalog, read from each macOS release, so a document built on any machine names fonts every Mac on that release carries. `pybers show FONTFILE` prints a font file's own fonts, installed or not, and a folder prints the fonts of every font file in it. A [selector](#selectors) narrows either list. Its two positions are a typeface and a font, a name is compared ignoring case, spaces and hyphens, and a quoted value ending in `s` is compared exactly. Each typeface prints as a part with one line per font beneath it, which shows the PostScript name a style needs before the style is written. Beneath each font, `Numerals:` lists each numeral case and spacing it draws, `Capital forms:` whether its `case` raises punctuation, `Features:` every other `font-variant` value it can draw and `Stylesets:` each stylistic set by number and name, so a person sees what a font offers without opening Numbers' Typography panel:

```console
$ pybers show fira-sans '::SemiBold*'
Typeface: Fira Sans  2 fonts
  Font: FiraSans-SemiBold   Name: SemiBold   Weight: 600   Slant: normal   Source: file
    Numerals: lining-nums tabular-nums, lining-nums proportional-nums, oldstyle-nums tabular-nums, oldstyle-nums proportional-nums   Capital forms: raises punctuation
    Features: diagonal-fractions ordinal slashed-zero small-caps all-small-caps super sub common-ligatures discretionary-ligatures contextual aat(17 1) aat(17 2) aat(17 3) aat(17 4) aat(17 5) aat(17 6) aat(17 7) aat(33 0)
    Stylesets: 1 'Stylistic variants Bulgarian, different African languages'; 2 'Stylistic variants Liberian'; 3 'Stylistic variant ampersand'; 4 'Stylistic variant a'; 5 'Stylistic variant g'; 10 'Stylistic variants Greek'
  Font: FiraSans-SemiBoldItalic   Name: SemiBold Italic   Weight: 600   Slant: italic   Source: file
    Numerals: lining-nums tabular-nums, lining-nums proportional-nums, oldstyle-nums tabular-nums, oldstyle-nums proportional-nums   Capital forms: raises punctuation
    Features: diagonal-fractions ordinal slashed-zero small-caps all-small-caps super sub common-ligatures discretionary-ligatures contextual aat(17 1) aat(17 2) aat(17 3) aat(17 4) aat(17 5) aat(17 6) aat(17 7) aat(33 0)
    Stylesets: 1 'Stylistic variants Bulgarian, different African languages'; 2 'Stylistic variants Liberian'; 3 'Stylistic variant ampersand'; 10 'Stylistic variants Greek'
```

A selector can also state a font's weight, slant or exact name:

```console
$ pybers show typefaces '*[weight>=800][slant=italic]'
$ pybers show BrandSans.otf
$ pybers show typefaces '*[postscript="AvenirNext-DemiBold" s]' --output-format json
```

`pybers show FILE` prints a document's language and region on its first line, and `pybers set FILE --locale LOCALE` changes it as Numbers' Language & Region does, printing the locale it holds afterward:

```console
$ pybers set budget.numbers --locale de_DE
Locale: de_DE
```

The document then shows its numbers, dates and currencies as Germany writes them, `1.234,50 €`, and Numbers recalculates every formula when it opens it, since a result such as `DOLLAR` follows the region. pybers builds each locale field from macOS's own locale data, read into pybers before a release, so it writes a region exactly as Numbers would, on any system that runs pybers.

A text box, a shape, an image, a line, a group or a chart floating on a sheet is a drawable, selected as `Summary::@text-box`, `Summary::@shape` or `Summary::@drawable` for every type, or by its identifier, `Summary::#907404`, which `pybers show` prints. `pybers add` creates a text box holding the text given, and `--drawable-style` places it with CSS declarations: `left`, `top`, `width` and `height`, or an edge or a center, such as `right-edge` or `center-y`, where the sheet shows it. `pybers set` replaces a text box's text, and `pybers update --drawable-style` changes only the properties it states, on every drawable a selector matches, so one condition reaches several drawables. `lock: true` locks one, which then rejects every edit until `lock: false`:

```bash
pybers add budget.numbers "Summary::@text-box" "Paid in full" --drawable-style "left: 360pt; top: 40pt; width: 200pt"
pybers set budget.numbers "Summary::@text-box:nth-of-type(1)" "Paid in full on 20 October"
pybers update budget.numbers "Summary::@text-box[paragraph-style=pybers-prose]" --drawable-style "background: #ffd60aff; padding: 8pt"
pybers update budget.numbers "Summary::@shape[background=#3a7bd5ff]" --drawable-style "lock: true"
pybers update budget.numbers "Summary::Costs" --drawable-style "top-edge: 300pt; width: 600pt"
```

`pybers add` also creates a group holding the drawables a second selector matches, each keeping its position and its order. `pybers move` puts a drawable into a group or takes it out, so moving everything out of a group ungroups it. An image's crop is `object-view-box`, the part of the image it shows in the image's own points, and `none` shows the whole image:

```bash
pybers add budget.numbers "Summary::@group" "Summary::@text-box:nth-of-type(-n+2)"
pybers move budget.numbers "Summary::@group::@drawable" Summary
pybers update budget.numbers "Summary::@image" --drawable-style "object-view-box: xywh(100pt 50pt 400pt 200pt)"
pybers show budget.numbers "Summary::@drawable"
```

All three install with the `cli` extra, `pip install -e ".[cli]"`. A selector completes to the sheets and tables of the file typed before it once a shell's startup file holds `eval "$(_PYBERS_COMPLETE=zsh_source pybers)"`, after `autoload -Uz compinit && compinit` in zsh, or the same line with `bash_source` or `fish_source`. Next in the [planned work](#planned), a command will export any document as JSON, for inspecting, diffing and scripting a file without opening Numbers ([PYB-142](https://github.com/rpulivella/pybers/issues/142)), and a terminal interface for browsing a document read-only is planned after it ([PYB-171](https://github.com/rpulivella/pybers/issues/171)).

## Python library

pybers needs the Python that `requires-python` in `pyproject.toml` specifies, and its runtime dependencies are `protobuf` and `fontTools`. Until the first release, install it from a clone:

```bash
pip install -e .
```

A new document starts with `pybers.create`, specifying its language and region, and holds one sheet and no table until a script adds its own. Its archives are built when it is first saved, so it holds nothing Numbers wrote:

```python
import pybers
from decimal import Decimal

document = pybers.create("en_US")
budget = document.sheet("Sheet 1").tableAdd("Budget", rows=4, cols=2)
budget.headersSet(headerRows=1)  # a header row, styled by Numbers
budget.cell("A1").value = "Rent"
budget.cell("B1").value = Decimal("1250.00")
budget.cell("B4").formulaText = "=SUM(B1:B3)"
document.save("budget.numbers")
```

An existing document opens with `pybers.open`, and every edit goes through it in the same way:

```python
import datetime
import pybers
from decimal import Decimal

document = pybers.open("budget.numbers", timeZone="America/New_York")

for sheet, table, cell in document.cellsIterate():
    print(sheet.name, table.name, cell.address, cell.value, cell.kind)

costs = document.sheet("Summary").table("Costs")
print(len(costs.cells), "cells hold something")
costs.cell("B4").value = Decimal("1250.00")
costs.cell("C4").value = datetime.datetime(2026, 10, 20, 9, 30)
costs.cell("D4").value = datetime.timedelta(hours=1, minutes=30)
costs.cell("E4").value = True
document.cellSet("Summary::Costs::B6", Decimal("300.00"))
costs.cell("B5").formulaText = "=SUM(B1:B4)"
costs.rowAdd(6)
document.localeSet("de_DE")  # Numbers' Language & Region, one of pybers.locales

document.save()
```

`document.validate()` raises the error `document.save()` would raise, without writing the file:

```python
costs.rowRemove(4)
document.validate()
```

Any document, sheet, table, range or cell has one JSON form, and reads back from it:

```python
import json

text = pybers.formatJsonForm(costs)
form = json.loads(text, parse_float=Decimal, parse_int=Decimal)  # every number exact
assert pybers.parseJsonForm(text) == costs
```

`unsupported` lists what a table holds that pybers cannot write. Saving the document keeps it. A document built from JSON does not have it, and pybers warns you:

```python
print(costs.unsupported)  # ("filter",) for a table with a filter
```

A cell's format is one of a closed family of types, so a `match` reaches every family and mypy reports one it misses. `CellFormatAutomatic` holds the format Numbers chose, and a format a person chose is its family's own type. `document.cellSet` sets a value, a format, a control, a cell style or any of them, a part not given left as it was:

```python
from pybers import CellFormatAutomatic, CellFormatNumber, CellFormatPercent

match costs.cell("B4").presentation.format:
    case CellFormatPercent() | CellFormatAutomatic(computed=CellFormatPercent()):
        print("shown as a percentage")
    case CellFormatAutomatic(computed=computed):
        print("Numbers chose", computed.formatFamily)

document.cellSet("Summary::Costs::B4", format=CellFormatNumber())  # value kept
document.cellSet("Summary::Costs::B2:B9", Decimal(0), format=CellFormatAutomatic())
document.cellSet("Summary::Costs::H4", control=None)  # its slider removed
shown = pybers.formatCellFormat(CellFormatNumber())  # "number", as pybers show prints it
assert pybers.parseCellFormat(shown) == CellFormatNumber()
```

A cell's style is the box around its value: its fill, padding, vertical alignment and wrap. `cell.cellStyle` reports what the cell's own style states, each property `None` where the cell takes it from its table, and is `None` when the cell has no style of its own. Cells styled alike share one stored style, as in Numbers:

```python
from pybers import CellStyle, CellStyleVerticalAlign, Color, FillNone

document.cellSet(
    "Summary::Costs::B2:B9",
    cellStyle=CellStyle(background=Color.parse("#ffd60aff"), padding=6),
)
document.cellSet("Summary::Costs::A1", cellStyle=CellStyle(  # a header cell
    verticalAlign=CellStyleVerticalAlign.MIDDLE, background=FillNone(),  # gray removed
))
print(pybers.formatCellStyle(costs.cell("B2").cellStyle))  # background: #ffd60aff; padding: 6pt
document.cellSet("Summary::Costs::B2:B9", cellStyle=None)  # each cell's own style removed
```

`cellSet` replaces a cell's whole style. `document.cellStyleUpdate` changes only the properties the style given states, and `document.cellStylePropertyRemove` clears one `CellStyleProperty`, each keeping the rest of every cell's own style:

```python
from pybers import CellStyle, CellStyleProperty

document.cellStyleUpdate("Summary::Costs::B2:B9", CellStyle(padding=12))  # fill kept
document.cellStylePropertyRemove("Summary::Costs::B2", CellStyleProperty.BACKGROUND)
print(pybers.formatCellStyle(costs.cell("B2").cellStyle))  # padding: 12pt
```

`cell.cellStyle` is only what a cell states itself, as CSS's inline style is. `table.cellStyleComputed(address)` is the box the cell displays, as CSS computes a value: its own style over the box its table's section gives it, with the band's fill on a banded row. The section boxes are part of `table.tableStyle`, `bodyCellStyle`, `headerRowsCellStyle`, `headerColumnsCellStyle` and `footerRowsCellStyle`, and `tableStyleSet` changes them:

```python
import dataclasses

style = costs.tableStyle
costs.tableStyleSet(dataclasses.replace(
    style, headerRowsCellStyle=dataclasses.replace(style.headerRowsCellStyle, padding=8)
))
print(pybers.formatCellStyle(costs.cellStyleComputed("B1")))  # its header's box, padding: 8pt
```

A cell's borders are `cell.borders`, each side the stroke the cell stores and the one its neighbor stores on the same edge. `document.cellBordersSet` draws them on one block, writing both sides of every edge, and `table.cellBorderComputed` says which line an edge displays: the later of two borders, or else the table's own line there. A table's lines are `table.tableStyle`, one `TableLine` per gridline, separator and the outline, set by `table.tableStyleSet`:

```python
from pybers import CellBorderPosition, CellBorderSide, CellBorderStyle, Color

document.cellBordersSet(
    "Summary::Costs::B2:D9", CellBorderPosition.OUTER,
    style=CellBorderStyle.DASHED, width=1, color=Color.black,
)
print(pybers.formatCellBorders(costs.cell("B2")))  # border-top: 1pt dashed #000000ff; border-left: …
costs.tableStyleSet(pybers.parseTableStyle("body-vertical-gridlines: none", costs.tableStyle))
costs.tableStyleSet(tableOutlineTitle=True)
print(costs.cellBorderComputed("C5", CellBorderSide.RIGHT))  # None: the vertical gridlines are hidden
```

A table's banded rows are `table.tableStyle.bandedRows`, a `TableBand` of whether it shows and its color, which a hidden band keeps. `table.cellFillComputed` says which fill a cell displays: its own, else the band on every second body row, else its section's, a merged cell showing what its first cell shows:

```python
from pybers import Color, TableBand

costs.tableStyleSet(bandedRows=TableBand(True, Color.parse("#f2f2f7ff")))
print(costs.cellFillComputed("B3"))  # #f2f2f7ff where B3 falls on a banded row
costs.tableStyleSet(bandedRows=TableBand(False, Color.parse("#f2f2f7ff")))  # off, color kept
```

A whole document read from its JSON form saves as a created document holding what the form describes. For a cell holding something pybers cannot yet create, a control or a format such as a percentage, pybers names it and writes nothing.

### Named styles

`document.styles` holds a document's named paragraph and character styles, each a `ParagraphStyleNamed` or a `CharacterStyleNamed`: its name, the properties it states, and whether Numbers lists it in its style menu. A `ParagraphStyle` states the paragraph properties and every character property together, and a `CharacterStyle` the character properties alone, a property left None leaving it to the text beneath:

```python
from pybers import CharacterStyle, ParagraphStyle, TextAlign, TypefaceSlant

fira = pybers.openTypefaces("FiraSans")  # a folder of Fira Sans font files
document.paragraphStyleAdd(
    "Heading Fira",
    ParagraphStyle(font=fira.font("Fira Sans", weight=600), fontSize=18, textAlign=TextAlign.CENTER),
    source="Body",
)
document.characterStyleAdd("Book Title", CharacterStyle(fontSlant=TypefaceSlant.ITALIC))
document.paragraphStyleUpdate("Body", ParagraphStyle(fontSize=13))   # restyles every cell using it
document.paragraphStyleUpdate("Body", ParagraphStyle(spaceBefore=6, spaceAfter=12))   # 12 between two
document.characterStyleRename("Book Title", "Title Italic")
document.paragraphStyleRemove("Old Body", replacement="Body")
document.save()
```

A created paragraph style copies each property it leaves None from `source`, and Numbers lists it in its paragraph menu. A style in use is removed only with a `replacement`, which every part using it then takes. A name several styles carry, such as the six `Table Title 1` styles a Numbers theme holds, specifies none of them, so pybers says so rather than guessing. `pybers.parseParagraphStyle` and `pybers.parseCharacterStyle` read the declarations `pybers show` prints, and `pybers.formatTextStyle` writes them. `document.dependentsFind` returns every part relying on a named style or a font, each a typed `PartDependent`:

```python
for font in document.select("@font"):
    shown = pybers.formatPartDependents(document.dependentsFind(font))
    print(font, [each.text for each in shown])
```

### The styles a created document offers

A document `pybers.create` makes offers six text styles, each in Seravek, a typeface every Mac, iPad and iPhone carries although no font menu lists it, so a person reaches it through these styles:

| Style | Kind | For | States |
| --- | --- | --- | --- |
| `pybers-base` | paragraph | numbers in tables, and the text of every table pybers creates | lining tabular numerals, so a column of numbers aligns |
| `pybers-prose` | paragraph | written text, easy to read at length | oldstyle proportional numerals and standard ligatures |
| `pybers-heading` | paragraph | headings and a table's header cells | lining proportional numerals |
| `pybers-label` | paragraph | the text inside a shape, which a shape inserted in Numbers takes | white, centered, medium weight, with lining proportional numerals |
| `pybers-all-caps` | character | text set in capitals | `text-transform: uppercase`, whose capital forms raise brackets, hyphens and guillemets to capital height |
| `pybers-small-caps` | character | abbreviations and emphasis in small capitals | `font-variant-caps: all-small-caps`, Seravek's own small capitals |

```python
document = pybers.create("en_US")
document.sheets[0].tableAdd("Notes", rows=3, cols=1)
document.cellSet("Sheet 1::Notes::A1", "Quarterly review", paragraphStyle="pybers-heading")
document.cellSet("Sheet 1::Notes::A2", "Revenue rose 12% (see note 3).", paragraphStyle="pybers-prose")
document.paragraphStyleUpdate("pybers-prose", ParagraphStyle(fontSize=12))   # a named style like any other
document.save("notes.numbers")
```

Each is an ordinary named style, so the calls above update, rename and remove it. Apply either to part of a cell's text with `document.cellCharacterStyleSet`, as [Part of a cell's text](#part-of-a-cells-text) shows. A style stating numerals its font does not draw as stated is rejected with a `WriteError` naming the typeface and the combination: Avenir Next, for one, draws oldstyle numerals only in proportional widths. pybers reads that from the font's own file on the machine it runs on, and rejects nothing for a font it cannot find there.

### A cell's paragraph style

`cell.paragraphStyle` is the named paragraph style a cell's text follows and the variation set on that cell alone, a `ParagraphStyleApplied`, or None where the cell follows its section's style. `document.cellSet` applies a named style by its name, a `ParagraphStyle` overrides the section's style, and a `ParagraphStyleApplied` gives both. Applying a named style replaces the cell's overrides, as Numbers does. `document.cellParagraphStyleUpdate` overrides only the properties it states, and `document.cellParagraphStylePropertyRemove` clears one. `table.cellParagraphStyleComputed` returns every property a cell's text shows, its overrides over its named style, and `pybers.parseParagraphStyleApplied` and `pybers.formatParagraphStyleApplied` read and write the text form `pybers show` prints:

```python
from pybers import ParagraphStyle, ParagraphStyleApplied, ParagraphStyleProperty, TextAlign, TypefaceWeight

document.cellSet("Summary::Costs::A1", paragraphStyle="Heading")
document.cellSet(
    "Summary::Costs::A2:A9",
    paragraphStyle=ParagraphStyleApplied("Body", ParagraphStyle(textAlign=TextAlign.RIGHT)),
)
document.cellParagraphStyleUpdate("Summary::Costs::A2:A9", ParagraphStyle(fontWeight=TypefaceWeight.BOLD))
document.cellParagraphStylePropertyRemove("Summary::Costs::A2:A9", ParagraphStyleProperty.TEXT_ALIGN)
print(document.table("Costs").cellParagraphStyleComputed("A2").fontSize)
document.save()
```

### Part of a cell's text

`cell.richText` holds a rich cell's text as a tree, or None where the cell is plain: a `RichText` of `RichTextParagraph`s, each with its paragraph style and its `RichTextSpan`s, and each span with its text and a `CharacterStyleApplied` or None. `pybers.findParagraphSlices` and `pybers.findSpanSlices` return each paragraph and each span with its position, counted in Python characters. A selector ending in `:text("…")` or `:slice(START:END)` reaches part of a cell's text: `document.cellCharacterStyleSet` applies a named character style there, `document.cellCharacterStyleUpdate` overrides the properties it states, and `document.cellCharacterStylePropertyRemove` clears one, while `document.cellSet` given a paragraph style styles each paragraph it reaches. `table.cellCharacterStyleComputed` returns every property a slice of text shows:

```python
from pybers import CharacterStyle, TypefaceWeight

document.cellCharacterStyleUpdate('Summary::Costs::A1:text("Total")', CharacterStyle(fontWeight=TypefaceWeight.BOLD))
document.cellCharacterStyleSet("Summary::Costs::A1:slice(6:9)", "Emphasis")
document.cellSet('Summary::Costs::A1:text("note")', paragraphStyle="Heading")
for paragraph in document.table("Costs").cell("A1").richText.paragraphs:
    print(paragraph.paragraphStyle.name, [span.text for span in paragraph.spans])
total = document.select('Summary::Costs::A1:text("Total")')[0]
print(document.table("Costs").cellCharacterStyleComputed(total).fontWeight)
document.save()
```

### OpenType features and casing

A style's `fontVariant` is a tuple of its OpenType features, in the order Numbers stores them. Each is a `FontVariantValue`, named by its CSS keyword, or a `FontVariantAat` for a feature with no CSS keyword. `pybers.INITIAL` requests no features, so the font draws its defaults, and two mutually exclusive values, such as `OLDSTYLE_NUMS` and `LINING_NUMS`, are rejected. `textTransform` takes a `TextTransform`, and `UPPERCASE` also turns on the font's capital forms and capital spacing. `letterSpacing` is a percentage of the font size and `baselineShift` signed points, each a `Decimal` or an `int`:

Numbers can also store a font, text color or line height set explicitly to none. pybers reads each as `INITIAL` and keeps it through a save, but declines to write one: Numbers draws such a font in its own default font, and rewrites the color and line height when it saves:

```python
from pybers import FontVariantValue, ParagraphStyle, ParagraphStyleProperty, TextTransform

numerals = ParagraphStyle(fontVariant=[FontVariantValue.OLDSTYLE_NUMS, FontVariantValue.PROPORTIONAL_NUMS])
document.cellParagraphStyleUpdate("Summary::Costs::B2:B9", numerals)
document.cellParagraphStyleUpdate(
    "Summary::Costs::B2:B9", ParagraphStyle(fontVariant=[FontVariantValue.ALL_SMALL_CAPS])
)  # keeps the numerals, since an update changes only the choices it states
document.cellParagraphStyleUpdate("Summary::Costs::A1", ParagraphStyle(textTransform=TextTransform.UPPERCASE))
document.cellParagraphStyleUpdate("Summary::Costs::A1", ParagraphStyle(letterSpacing=5))  # 5% of the font size
document.cellCharacterStyleUpdate('Summary::Costs::A1:text("2")', pybers.CharacterStyle(baselineShift=3))  # 3pt up
document.cellParagraphStylePropertyRemove("Summary::Costs::B2:B9", ParagraphStyleProperty.FONT_VARIANT_CAPS)
print(document.table("Costs").cellParagraphStyleComputed("B2").fontVariant)
document.save()
```

`pybers.parseParagraphStyleApplied` reads the text the command line takes, so a column of amounts in `pybers-prose` is aligned in one call:

```python
aligned = pybers.parseParagraphStyleApplied("pybers-prose; font-variant-numeric: lining-nums tabular-nums")
document.cellSet("Summary::Costs::B2:B9", paragraphStyle=aligned)
```

Each feature a call states is checked against the font that draws it, as at the command line. A feature the font lacks raises a `WriteError` and writes nothing. A feature a font change leaves behind, an off value with nothing to turn off, and a font pybers cannot find are each reported in the call's `skipped`, a `PartSkip` per style or cell. `pybers.findTypefaceFeatures(font)` returns what one font includes, and `typefaces.featuresFind()` reads it into each font's `features`:

```python
fira = pybers.openTypefaces("fonts/").font("Fira Sans", 350)
pybers.findTypefaceFeatures(fira).stylesets[2]      # TypefaceStyleset(number=3, name='Stylistic variant ampersand')
document.cellSet("::Prices::A1", paragraphStyle=ParagraphStyle(font=fira, fontVariant=[FontVariantValue.OLDSTYLE_NUMS]))
document.cellCharacterStyleUpdate('::Prices::A1:text("Lorem")', pybers.CharacterStyle(fontVariant=[FontVariantValue.SMALL_CAPS]))
change = document.paragraphStyleUpdate("pybers-base", ParagraphStyle(font="Georgia"))
print(change.skipped)   # the features Georgia lacks, dropped
```

Cells formatted alike share one stored variation, as in Numbers, and a variation several cells share is never edited in place. A cell follows a named style by its archive, so renaming the style keeps the cell on it, and removing it with a replacement moves the cell to the replacement, its overrides kept. `table.tableStyle` holds the paragraph style each section's cells follow, `bodyParagraphStyle` among them, and `tableStyleSet` changes it.

### Colors

A `Color` specifies its space and always includes an alpha (opacity). pybers does not convert it to another space. A cell's background, a border and a table's lines each take one, through `import pybers` or `pybers set`. Build one through `import pybers` or read one from its text:

| System | Through `import pybers` | As text |
| --- | --- | --- |
| sRGB | `pybers.Color(pybers.ColorSpace.SRGB, (1, 0.5, 0), 1)` | `#ff8000ff` or `color(srgb 1 0.5 0 / 1)` |
| Display P3 | `pybers.Color(pybers.ColorSpace.DISPLAY_P3, (1, 0.5, 0), 1)` | `color(display-p3 1 0.5 0 / 1)` |
| CMYK | `pybers.Color(pybers.ColorSpace.DEVICE_CMYK, (0, 0, 0, 1), 1)` | `device-cmyk(0 0 0 1 / 1)` |
| grayscale | `pybers.Color.gray(0.5, 1)` | `device-gray(0.5 / 1)` |
| `black` token | `pybers.Color.black` | `black` |
| `white` token | `pybers.Color.white` | `white` |

`pybers.Color.parse(text)` reads each form and `str(color)` prints it. pybers reads neither text omitting its alpha nor a model Numbers does not store, such as HSL or OKLCH, and names the form to write instead. Components run from 0.0 to 1.0. Numbers stores every color as RGB, so a gray is three equal sRGB components, and `device-gray(0.5 / 1)` prints back as `color(srgb 0.5 0.5 0.5 / 1)`, which is what pybers stores. A document pybers creates holds RGB alone, and pybers reads and prints a CMYK color but creates none. `pybers.formatJsonForm(color)` writes a color's fields, and `pybers.parseJsonForm` reads them back equal.

### Typefaces

A style stores its font as a PostScript name, such as `AvenirNext-DemiBold`. Few people know these names, so pybers finds one from what a designer specifies: a typeface, a weight and a slant. `pybers.openTypefaces()` returns the typefaces pybers knows, the catalog of fonts macOS installs and the fonts this machine offers. `pybers.openTypefaces(path)` returns the fonts of one font file, or of every font file in a folder. `typefaces.select` takes the same [selector](#selectors) a document does, and `typefaces.font` returns the one font a typeface, a weight and a slant specify:

```python
typefaces = pybers.openTypefaces()
typefaces.font("Avenir Next", weight=600).postScriptName   # AvenirNext-DemiBold
typefaces.select("AvenirNext[slant=italic][weight>=600]")   # three italic fonts
typefaces.font(postScriptName="BrandSans-Semibold")         # None where nobody here has it

brand = pybers.openTypefaces("BrandSans.otf")
brand.font("Brand Sans", weight=600, slant=pybers.TypefaceSlant.ITALIC)
```

`typefaces.font` answers a weight or a slant the typeface lacks by listing the fonts it has, because Numbers would silently draw a different font. When several fonts share one weight and slant, it lists each, so the caller chooses one by PostScript name. An unknown PostScript name returns `None` rather than raising, because a style stores only the name, so a server without the font can still write a style for a reader who has it.

### Drawables

`sheet.drawables` holds a sheet's drawables back to front, each a frozen `DrawableTextBox`, `DrawableShape`, `DrawableImage`, `DrawableLine`, `DrawableGroup` or `DrawableChart` with its `drawableStyle`, and `sheet.tables` its tables. `sheet.textBoxAdd` places a text box, `document.drawableSet` replaces its text, and `document.drawableStyleUpdate` changes only the properties a `DrawableStyle` states, on every drawable a selector matches. `sheet.drawableStyleComputed` and `table.rangePositionComputed` report where the sheet shows a drawable or a range, so one is placed against another. `sheet.groupAdd` groups the drawables matched, and `document.drawablesMove` moves drawables into a group or out of it, keeping their positions:

```python
from pybers import DrawableStyle

sheet = document.sheet("Summary")
note = sheet.textBoxAdd("Paid in full", DrawableStyle(left=360, top=40, width=200))
selector = f"Summary::#{note.identifier}"
document.drawableSet(selector, "Paid in full on 20 October")
row = document.table("Costs").rangePositionComputed("A9:C9")
document.drawableStyleUpdate(selector, DrawableStyle(topEdge=row.bottomEdge, centerX=row.centerX))
grouped = sheet.groupAdd("Summary::@text-box")
document.drawablesMove(f"{grouped.changes[0].reference}::@drawable", "Summary")
document.drawableStyleUpdate("Summary::@text-box[paragraph-style=pybers-prose]", DrawableStyle(rotate=15))
document.drawableStyleUpdate(selector, DrawableStyle(lock=True))
document.save()
```

A script sets the same through the document, and reads it from the table:

```python
from pybers import AUTO, TrackStyle, TrackVisibility

document.trackStyleUpdate("Summary::Costs::3", TrackStyle(height=30))
document.trackStyleUpdate("Summary::Costs::B:D", TrackStyle(width=90))
document.trackStyleUpdate("Summary::Costs::3", TrackStyle(height=AUTO))
print(document.table("Summary::Costs").trackStyleFind("B").width)  # 90
document.trackStyleUpdate("Summary::Costs::*:nth-row(3n)", TrackStyle(TrackVisibility.COLLAPSE))
costs = document.table("Summary::Costs")
for row in costs.select("*:hidden-row"):
    print(row, costs.trackStyleComputed(row).visibility)  # Summary::Costs::3 collapse
document.trackStyleUpdate("Summary::Costs::*:hidden-row", TrackStyle(TrackVisibility.VISIBLE))
```

### Selectors

One selector syntax reaches any sheet, table, range or cell, in the library, at the command line and for an agent alike, in the manner of CSS. It has three positions, sheet, table and cells, joined by `::`, and an empty position means any:

| Selector | Matches |
| -------- | ------- |
| `Budget` | The sheet `Budget` |
| `Budget::Q3` | The table `Q3` on `Budget` |
| `Budget::Q3::B2:D9` | A range of that table, and in the same place a cell `B3`, a column `B` or a row `3` |
| `*::Q3` | Every table named `Q3`, on any sheet |
| `::Q3::B4` | Cell `B4` of every table named `Q3`, filled from the right after a leading `::` |
| `::B3` | Cell `B3` of every table |
| `[kind=number]` | Every number in the document |
| `Budget::Q3::*:nth-row(3n)` | Every third row, each as a row, such as `Budget::Q3::3` |
| `Budget::Q*[kind=number]` | Every number in the tables on `Budget` whose names start with `Q` |
| `Budget::Q*:not(Q4)::B:nth-row(2n):not(:empty)` | Every second row of column `B` holding something, in each quarter but the fourth |
| `Budget::*`, `Budget::@table` | Everything placed on `Budget`, its tables included, and its tables alone |
| `Budget::*, Notes::Table 1` | Several selectors at once |
| `Budget::Q3::B4:text("Total" i)`, `Budget::Q3::B4:slice(6:13)` | Every `Total` in a cell's text, ignoring case, and the characters from position 6 to 13 |
| `@paragraph-style::Body`, `@character-style::*:not([listed])` | A named style, and every character style no menu lists |
| `@font`, `@font::Avenir*` | Every font the document's styles state, and those whose PostScript names start with `Avenir` |

A condition reads what pybers models, `[kind=duration]`, `[format=currency]` or `[control=slider]`, and a pseudo-class a cell's state or place: `:empty`, `:formula`, `:merged`, `:conditional`, `:header`, `:footer`, `:hidden-row`, `:hidden-column`, `:nth-row(2n+1)` and `:nth-column(3n)`. A property that is on or off is matched by its presence, `Budget::@shape[lock]` every locked shape and `Budget::@shape:not([lock])` every other. A backslash takes a character literally, so a sheet named `Q3, draft` is `Q3\, draft`. `document.select`, `sheet.select` and `table.select` read a selector relative to their owner, as a path is read, and return a tuple of references, changing nothing:

```python
for found in document.select("Summary::Costs[kind=number]"):
    print(found)  # Summary::Costs::B4, one reference per cell

print(document.sheet("Summary").select("Costs::B2:B6"))  # a tuple holding one CellRange
print(costs.select(":header"))  # each header row, as a CellRange
```

An exact name matching nothing lists what the document holds instead, while a pattern or a condition matching nothing returns nothing. The full rules are in [`docs/library-design.md`](docs/library-design.md), under Addresses.

A table's `cells` maps each address to its cell and is read-only: a cell changes through the table, as `costs.cell("B4")` does above, so no edit can leave a table holding something that is not one of its cells.

A cell takes a value of any kind, whatever it held, and reads it back as the same Python type: `Decimal` for a number, `str`, `bool`, `datetime` for a date and time, and `timedelta` for a duration. Numeric values are `Decimal`, never `float`, because Numbers stores them as decimal128 and a binary float would add rounding error the document never had. A date is read as a naive `datetime`, the wall-clock time Numbers stores, and an aware one is written as the time it was in the document's zone, the one pybers is running in unless `pybers.open` specifies another.

## Capabilities

- Creating a document from nothing, in any region, which Numbers opens and into which a person can add any kind of object
- Opening a document and saving it back, with everything pybers does not change left exactly as it was
- Reading every cell's value, its kind (number, currency, text, date, duration and more), its format as one of a closed family of types, and its control
- Setting a cell's value, format and control in one call or each alone, a format by its type or by the text `pybers show` prints, and removing a control
- Reading and setting a cell's box, its fill, padding, vertical alignment and wrap, through `import pybers` or as CSS at the command line
- Drawing and removing a cell's borders at any position Numbers' Border control offers, reading each side, and resolving the line an edge displays
- Reading and setting a table's gridlines, separators, outline and banded rows, through `import pybers` or as CSS at the command line
- Writing numbers, text, dates and times, durations and booleans into any cell, and formulas as the text Numbers shows
- Adding and deleting rows and columns, with every formula and merge following
- Moving, copying and filling blocks of cells, a fill continuing a series as Numbers does
- Merging and unmerging cells, and creating sheets and tables
- Selecting any sheet, table, range or cell by one selector syntax, in the manner of CSS, by name, wildcard, a cell's kind, format or state, position pattern and negation
- Reading and setting a table's header rows, header columns and footer rows
- Hiding and showing rows and columns, and reading whether a person, a filter or a collapsed category hides each, through `import pybers` or at the command line
- Showing any sheet, table, range or cell at the command line, as text or as its JSON form
- Changing a document's language and region as Numbers does, in any of 335 regions
- Writing a document or any part of one as JSON, and reading it back exactly
- Stating a color exactly as Numbers stores it, with its color space and alpha, in CSS syntax or as its fields
- Reading, creating, updating, renaming and removing named paragraph and character styles, through `import pybers` or at the command line
- Applying a named paragraph style to a cell or a table section, and overriding, updating and clearing its properties there, through `import pybers` or at the command line
- Reading and styling the paragraphs and spans of a cell's text, reached by the text itself or by position, through `import pybers` or at the command line
- Reading and setting a font's OpenType features, its letter case, its letter spacing and its baseline shift, named as CSS's `font-variant`, `text-transform`, `letter-spacing` and `baseline-shift` name them, through `import pybers` or at the command line, each feature checked against the font that draws it, and listing what each font includes
- Creating text boxes, and reading, moving, resizing, rotating, flipping, styling, locking, reordering and removing every drawable on a sheet, through `import pybers` or as CSS at the command line, each placed by the frame it stores or by where its sheet shows it
- Grouping and ungrouping drawables, cropping and uncropping an image, and resizing a table by its rows and columns, each as Numbers does
- Finding a typeface's font by weight and slant, in the catalog of fonts macOS installs, among this machine's fonts or in a font file, and listing the fonts a document uses

### Planned

- A command-line app that exports a document as JSON ([PYB-142](https://github.com/rpulivella/pybers/issues/142))
- A terminal interface for browsing a document read-only ([PYB-171](https://github.com/rpulivella/pybers/issues/171))
- Setting every family the Data Format menu offers, with each of its settings, and giving a cell a control ([PYB-231](https://github.com/rpulivella/pybers/issues/231) to [PYB-247](https://github.com/rpulivella/pybers/issues/247))
- Named cell styles ([PYB-128](https://github.com/rpulivella/pybers/issues/128))
- Calculating formula values, so a document read without opening Numbers shows what Numbers would ([PYB-196](https://github.com/rpulivella/pybers/issues/196), [PYB-197](https://github.com/rpulivella/pybers/issues/197), [PYB-198](https://github.com/rpulivella/pybers/issues/198))
- A release on PyPI ([PYB-148](https://github.com/rpulivella/pybers/issues/148))

### Not planned

- Creating a chart, or changing its data
- Pivot tables
- Password-protected documents

## Verification

Every claim about the format is measured against real `.numbers` files that label their own contents, because a misread offset yields a wrong number rather than an error. Each of those files reads and writes back unchanged, and every golden file in [`tests/golden/`](tests/golden/) was confirmed in Numbers before becoming a permanent check. The measurements are in [`docs/findings/`](docs/findings/FINDINGS.md).

## Contributing

[`CONTRIBUTING.md`](CONTRIBUTING.md) covers the setup, the four gates every pull request passes, the workflow and the repository layout.

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).

Contributing with an AI tool is welcome under the [AI policy](docs/ai-policy.md).

## Credits

pybers stands on [`numbers-parser`](https://github.com/masaccio/numbers-parser) by [masaccio](https://github.com/masaccio), which reverse-engineered Apple's undocumented archive format from nothing. No code from it is used here, and [`NOTICE`](NOTICE) records the debt.

## License

[Apache-2.0](LICENSE).

pybers is not affiliated with, endorsed by or sponsored by Apple Inc. Numbers is a trademark of Apple Inc.
