# Command-line design

How pybers looks and reads in a terminal: the design system for its front ends. Every command follows it, and a new convention is added here before a second command needs it. A command and an option take their words from [the vocabulary](vocabulary.md). What a command calls in the library, and what that call returns, is in [the library design](library-design.md). The reasoning behind either belongs in `decisions.md`. This is the shape pybers is built toward, and a part not yet built is built to it by its own ticket.

## Users

- **A person at a shell** interrogates a document, converts it, views it, makes a spot change, or extracts part of it, without opening Numbers.
- **An agent** reads, changes and creates Numbers documents for a person, on any system Python runs on, and holds a dialog with the file. pybers is its conduit, not a server.

Repetitive or many-step work belongs in a script using the library, which offers everything. The command line covers transactions and conversions.

## Commands

Workflows are top-level verbs, each one the [vocabulary](vocabulary.md) defines, and the part a verb acts on is its SELECTOR, so one verb serves every kind of part. `set` replaces a part whole and `update` changes the properties given and keeps the rest, so a command's verb says which it does. Each command answers to one library call.

| Command | Effect |
| ------- | ------------ |
| `pybers FILE` | Runs `check --names FILE` when FILE exists or ends in `.numbers`, so a document always shows something and a mistyped command is told the closest one |
| `check FILE` | Whether pybers can read a document. It prints the tree of sheets and tables with each unrecognized cell badged, a count of each kind of named style such as `Paragraph styles: 12 (10 + 2 unlisted)`, and each font the document uses with where pybers finds it. The output is safe to post publicly. `--names` adds each sheet, table and named style's name, badges each unlisted style, and gives each unrecognized cell's address |
| `show FILE [SELECTOR]` | A whole document, or every part a selector matches, for reading. `show typefaces [SELECTOR]` shows the typefaces pybers knows, and a font file or a folder of them as FILE shows its own |
| `export FILE [SELECTOR]` | JSON, YAML, CSV or a new `.numbers` document, to stdout or `-o`, never changing FILE |
| `set FILE SELECTOR [VALUE] [--cell-format FORMAT] [--cell-control CONTROL] [--cell-style STYLE] [--paragraph-style STYLE] [--character-style STYLE] [--border POSITION ...]` | Replaces the value, the format, the control, the cell style, the paragraph style, the character style and the borders of every cell a selector matches, and the text and paragraph style of every text box and shape. Each part is optional, and each given is replaced whole. The character style also applies to a slice of a cell's or a drawable's text. `set FILE --locale LOCALE` changes a document's language and region instead |
| `update FILE SELECTOR [--cell-style STYLE] [--table-style STYLE] [--track-style STYLE] [--paragraph-style STYLE] [--character-style STYLE] [--drawable-style STYLE]` | Changes each property given on every part a selector matches and keeps every other |
| `create FILE [--locale LOCALE]` | Makes a new document of one empty sheet in LOCALE, the machine's when not given, and never replaces a file |
| `add FILE SELECTOR [VALUE] [--rows COUNT --columns COUNT] [--paragraph-style STYLE --source NAME] [--character-style STYLE] [--drawable-style STYLE]` | Creates the part a selector specifies |
| `rename FILE SELECTOR NEW-NAME` | Gives the one part a selector matches a new name and keeps everything else |
| `remove FILE SELECTOR [--cell-style-property PROPERTY] [--paragraph-style-property PROPERTY] [--character-style-property PROPERTY] [--replacement NAME]` | Removes every part a selector matches, or one property of each |
| `move FILE SELECTOR DESTINATION` | Moves every drawable a selector matches into a sheet or a group, each keeping its position |
| `import [FILE] DATA` | Data brought into FILE in place, into a changed copy at `-o`, or into a new document when no FILE is given |
| `diff A B` | The cells that differ between two documents |
| `visinum FILE [ADDRESS]` | The read-only terminal browser |

`check`, `show`, `set`, `update`, `add`, `rename`, `remove` and `visinum` are committed. The rest are the agreed vocabulary, and each gains its options in its own ticket. With no arguments, `pybers` prints its help.

- **The command line is built on [Click](https://click.palletsprojects.com/)**, from the `cli` extra, and `decisions.md` records why.
- **The default action** comes from a Click `Group` subclass that routes a first argument naming no command to `check --names`. A file named like a command is reached as `./check`.
- **`python -m pybers`** runs the same command.

## What a command adds

A command parses its arguments, calls the library once, formats what comes back, and chooses the exit status. Nothing else, so a script and a command never disagree.

- **Selectors** are positional, quoted in the shell, and parsed by the library, the one syntax `library-design.md` sets out under Addresses. A reference a command prints is that syntax, each name escaped, so it pastes back as a selector. Tab completion offers the sheet, table and named style names of the file being typed.
- **A shell enables completion** through the environment variable Click reads, once in its startup file: `eval "$(_PYBERS_COMPLETE=zsh_source pybers)"` for zsh, after `autoload -Uz compinit && compinit` loads zsh's completion system, and `bash_source` or `fish_source` for bash or fish.
- **A command prints every part a selector matches, each as it prints alone.** `show` prints each part, and `set` each cell it wrote, exactly as `show` prints that part, so a part reads the same whatever reached it. A selector's JSON is always an array of those parts' forms, which `parseJsonForm` reads back.
- **JSON on stdout reads back, and a diagnostic goes to stderr.** A part a call skipped prints `Skipped:` and its reason on stderr, as `Written:` does, and a table whose JSON lacks something prints `Unsupported:` and what that is, so `--output-format json` never mixes a report into the data.
- **Each command has one default format** that does not change when its output is piped. A terminal only enables color. `--output-format` chooses another, and `-o FILE` infers it from the extension.
- **Every command offers `--output-format text`, its default, and `--output-format json`**, so an agent or a pipeline never parses a report. `pybers.cli._formats` chooses between them, and every JSON comes from `pybers.formatJsonForm`, the library's one serializer, so a command never builds JSON itself. Its keys are the library's own field names, a number is a JSON number with its exact digits, `None` is `null`, and a value missing for a reason is the name of its sentinel, such as `"UNDETERMINED"`. The rule each value follows is in `decisions.md`, under the JSON form.
- **`-` is stdin or stdout** for text formats. A `.numbers` document is never written to stdout.
- **Nothing prompts.** A command that would need an answer rejects instead.

## Writing

- **A writing verb changes FILE itself**, since the verb is the act, as `sqlite-utils insert` and `git commit` are. `-o NEW` writes a new document beside it instead and rejects a file that already exists, any file, and `--preview` writes nothing. The two together are rejected. `pybers.cli._common` owns the rule, both options and the report of what was written, so no command decides it.
- **`import` changes FILE in place, writes the changed document to `-o`, or creates a new document when given no FILE.** A new document is made by `pybers.create` in the region `--locale` specifies, the data is written into it, and it is saved to `-o`, as every new document starts there. `import` never needs a document Numbers made.
- **`export` never changes the document it reads.** It reads FILE and writes elsewhere, a new `.numbers` document included, so no `export` changes FILE.
- **`--preview`** shows the change and writes nothing, and a change that alters nothing writes nothing and says so.
- **`set` infers a value's kind** from the text given, and `--kind KIND` overrides the inference. A value that does not parse as the kind specified is rejected.
- **`set --cell-format FORMAT`** sets how the cells show their value, FORMAT being a format's text form, tagged by its family, with or without a VALUE. `--output-format` stays the output format every command offers. A format that cannot show a cell's value is rejected, specifying both, unless `--conflict automatic` gives that cell the Automatic format and prints why on stderr. A format applies to every cell a range holds, an empty one included. A formula takes its format whatever its result, which Numbers shows once the result is of the format's kind.
- **`set --border POSITION`** draws borders on one block of cells, POSITION specifying the part drawn: `all`, `outer`, `outer-top`, `outer-right`, `outer-bottom`, `outer-left`, `between`, `between-rows` or `between-columns`. `--border-style` is `solid`, `dashed`, `dotted` or `hidden`, `--border-width` a length such as `1pt`, and `--border-color` a color's text form, each a separate option, and a style given alone draws 0.35pt black. `hidden` draws nothing and hides the table's line there, and `none` removes the borders so the table's line shows, as CSS names the two for a table's borders.

  ```bash
  pybers set budget.numbers 'Budget::Q3::B2:D9' --border outer --border-style dashed --border-width 1pt --border-color black
  pybers set budget.numbers 'Budget::Q3::B2:D9' --border all --border-style none
  ```
- **`update --track-style STYLE`** sets a row's `height: 30pt` or `height: auto`, a column's `width: 90pt`, and `visibility: collapse` or `visibility: visible` on either. A cell, a range of cells and a table are skipped, as is a column given only a height or a row only a width. Showing one that only a filter, a category or a pivot hides is rejected, and so is hiding every row or every column outside a table's headers and footers, as Numbers declines both.
- **`update --table-style STYLE`** changes the lines of every table a selector matches, STYLE being CSS declarations, one per line a table draws: `body-horizontal-gridlines`, `body-vertical-gridlines`, `header-rows-horizontal-gridlines`, `header-rows-vertical-gridlines`, `header-columns-horizontal-gridlines`, `header-columns-vertical-gridlines`, `footer-rows-horizontal-gridlines`, `footer-rows-vertical-gridlines`, `header-rows-separator`, `header-columns-separator`, `footer-rows-separator` and `table-outline`, each `width style color` or `none`, and `table-title` and `table-outline-title`, each `true` or `false`, and `banded-rows`, a color or `none`, with `banded-rows-background` setting the color alone. The lines between two header rows, two header columns or two footer rows take a stroke but never `none`, since no Numbers control hides them. A longhand such as `table-outline-color` changes one part of a line. Each section, `body`, `header-rows`, `header-columns` and `footer-rows`, also takes its box as `-background`, `-padding`, `-vertical-align` and `-text-wrap`, and its paragraph style as `-paragraph-style` with each override beside it, such as `body-text-align`. `show` prints a table's style as these declarations, one per line, so a line pastes back, and `hidden` before a stroke or a band's color marks one set to none whose stroke or color is kept.

  ```bash
  pybers update budget.numbers 'Budget::Q3' --table-style 'body-vertical-gridlines: none; body-horizontal-gridlines: 0.5pt solid #8e8e93ff; table-outline: 1pt dashed black'
  ```
- **A cell outside its table** is rejected, specifying the table's size, unless `--extend` grows the table to hold it.

## Typefaces

A style specifies a font, and a person finds the font before writing the style, so `show` reads the typefaces pybers knows as it reads a document.

- **`typefaces` as FILE is every font pybers knows**: the catalog pybers ships, read from the fonts macOS installs, and the fonts installed on the machine running it. A font file, `.otf`, `.ttf` or `.ttc`, as FILE is that file's fonts alone, installed or not, and a folder of them is every font file directly inside it, as a typeface shipped in file form arrives. A file named `typefaces` is reached as `./typefaces`, as a file named like a command is.
- **A typefaces selector has two positions, typeface and font, joined by `::`**, with the wildcards, negation and grouping every selector has. `Avenir Next` selects a typeface, and `Avenir Next::*Demi*` its fonts whose names hold `Demi`.
- **A name matches ignoring case, spaces and hyphens**, so `AvenirNext`, `Avenir Next` and `avenir-next` each select Avenir Next, since a typeface's name is spelled many ways and only its letters specify it.
- **Conditions read what a font is**: `[weight=600]`, `[slant=italic]`, `[source=machine]` and `[postscript=AvenirNext-DemiBold]`. A weight also compares, as a CSS range query does, `[weight>=600]`.
- **A quoted value ending in `s` matches exactly**, case, spaces and hyphens included, as the `s` flag of a CSS attribute selector does: `[postscript="AvenirNext-DemiBold" s]`. No other flag exists.
- **The JSON is one form of the typefaces shown**, every font and each font file pybers could not read, rather than an array of each font's form, so thousands of fonts carry the form's version once. It reads back as a `Typefaces`.
- **Each typeface prints as a part, its fonts beneath it**, through the components a table and its cells print with: the typeface's line folds its font count, and each font is a part's line, its PostScript name and then its fields on the same line, its file left to the JSON.
- **Beneath each font, what it includes**, so a person sees what a font offers before styling with it. `Numerals:` comes first, each numeral case and spacing the font draws, with `Capital forms:` beside it saying whether the font's `case` raises punctuation or leaves it in place, absent where the font has no `case`. `Features:` follows, each other `font-variant` value the font can draw and each pair without a keyword as `aat(TYPE SELECTOR)`, omitting an off value its on value implies. `Stylesets:` comes last, each stylistic set by its number and the name the font gives it. A value only AAT tables decide reads `undetermined`. The JSON carries every value, off values included, in each font's `features`:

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

## Named styles

A named style is selected as `@paragraph-style::NAME` or `@character-style::NAME`, the form `library-design.md` sets out under Addresses, and the verbs act on it as on any other part.

```
pybers show   FILE '@paragraph-style'                                          every paragraph style
pybers show   FILE '@paragraph-style::Body'                                    one
pybers add    FILE '@paragraph-style::Heading Fira' --paragraph-style STYLE --source Body
pybers update FILE '@paragraph-style::Body' --paragraph-style STYLE
pybers rename FILE '@character-style::Book Title' 'Title Italic'
pybers remove FILE '@paragraph-style::Old Body' [--replacement Body]
```

- **STYLE is the style's CSS text form**, the declarations `show` prints, so a printed style pastes back: `'font-family: Fira Sans; font-weight: 600; font-size: 18pt'`. A font is chosen among the typefaces `show typefaces` lists, and `--typefaces PATH` chooses among the fonts of a font file or a folder instead, as `show` reads one as FILE.
- **Features are `font-variant` and letter case is `text-transform`**, as CSS names them. `show` prints the `font-variant` shorthand in the order Numbers stores the features, such as `font-variant: oldstyle-nums proportional-nums`. STYLE may also give a longhand, such as `font-variant-caps: small-caps`, which replaces only the choices it names. `show` prints `normal` for no features, as CSS does, and `initial` for a font, text color or line height Numbers stores set explicitly to none. pybers reads both, and declines to write `initial`. A longhand given `normal` is rejected, because clearing a longhand is `remove --paragraph-style-property`. A feature with no CSS keyword prints as `aat(TYPE SELECTOR)` and reads back. `letter-spacing` prints as a percentage of the font size and `normal` for none, as CSS reads a zero back, and `baseline-shift` as signed points.
- **The option is the part changed**, as on every verb, so `--paragraph-style` changes a named paragraph style's own declarations here and a cell's paragraph style where the selector matches cells.
- **`add` takes one exact name**, rejecting a pattern, and a paragraph style takes `--source NAME`, the named paragraph style supplying each property STYLE leaves unstated. A character style takes no source, since it states only what it changes.
- **`update` changes every style a pattern matches**, and reports each part matched that is not a style of that kind as skipped, as every verb reports a part outside its reach.
- **`rename` takes exactly one match**, and NEW-NAME is a name, never a selector.
- **`remove` without `--replacement` is rejected while the style is in use**, specifying each part using it, as the library rejects. Numbers asks for a replacement there, and a command never prompts. `--replacement` is a name of the same kind.
- **A style prints as a part**: `Paragraph style: @paragraph-style::Body`, its reference so it pastes back, an `UNLISTED` badge where Numbers' style menu does not list it, then each declaration under `Properties:`. A writing verb prints each style it changed, then `Written:`, and `remove` prints each style it removed.
- **`--output-format json`** prints an array of each style's own JSON form, which `parseJsonForm` reads back.
- **A style prints its dependents** after its properties, under `Dependents:`, one per line, so a person sees what relies on a style before removing it. A dependent a reference reaches prints as that reference, a `reference` that pastes back as a selector. One no reference reaches prints in words as a `note`, such as `the theme's table preset`, and a span of text as `a span of text in` its cell.

## Fonts in a document

`pybers show FILE '@font'` prints every font the document's styles state, and `'@font::AvenirNext-DemiBold'` or `'@font::Avenir*'` narrows it, so a person learns where a font is used before replacing it.

```
 Font: @font::AvenirNext-DemiBold   Typeface: Avenir Next   Weight: 600   Slant: normal   Source: catalog
   Dependents:
     @paragraph-style::Heading
     @character-style::Book Title
     Sheet 1::Table 1
     a span of text in Sheet 1::Table 1::C2
```

- **A font prints as a part**, its reference first and then the fields `show typefaces` prints, or an `UNKNOWN` badge where no typeface pybers knows has it. Beneath it print the `Numerals:`, `Features:` and `Stylesets:` lines `show typefaces` prints, where pybers knows the font, so a style states a stylistic set by number and the font gives its name.
- **Its dependents follow**, as a style's do.
- **`--output-format json`** prints each font's `FontDependents` form, its PostScript name and its dependents, which `parseJsonForm` reads back.

## Rich text

A cell holding rich text prints `Rich text:` with its counts, then each paragraph on a line of its own with its spans beneath it, and a plain cell prints `Rich text: none`. Each line opens with the node it prints and that node's text, `Paragraph:` or `Span:`, so the shape of the output carries the tree.

```
 Rich text: 1 paragraph, 3 spans
   Paragraph: "Lorem 😀 ipsum dolor"   Slice: Sheet 1::Table 1::I1:slice(0:19)   Paragraph style: Table Style 2
     Span: "Lorem "   Slice: Sheet 1::Table 1::I1:slice(0:6)   Character style: none
     Span: "😀 ipsum"   Slice: Sheet 1::Table 1::I1:slice(6:13)   Character style: Emphasis; font-weight: normal
     Span: " dolor"   Slice: Sheet 1::Table 1::I1:slice(13:19)   Character style: none
```

- **A text part opens with its text, then `Slice:`**, the part of the cell it covers, which pastes back as a selector. A paragraph and a span open with `Paragraph:` or `Span:` and their text, and a selected slice, which is not a node of the tree, opens with `Text:` and its text. Every other part opens with its label and its reference.
- **A paragraph and a span print their named style and its variation, not their computed style.** The report's closing `Named styles` section prints each named style the cells shown follow with its properties beneath it. It omits dependents, since the section reports each style's properties. A plain cell with no paragraph style of its own follows its table section's, which its line names in a field of its own, `Paragraph style: none   Inherits: pybers-base`, so `none` still pastes back, and which the section lists too. A plain cell prints `Paragraph style computed:` only where a variation, its own or its section's, changes a property its named style states, since the section prints that style otherwise. The JSON form carries `paragraphStyleComputed` on every cell, since a reader of the form has no closing section.
- **A paragraph holding one span with no character style prints no line for that span**, since the paragraph's line already holds its text. The counts still count it.
- **A paragraph's and a span's text print in quotes, in the form `:text("…")` reads**, with a paragraph break written `\A` as CSS writes one, so the text stays on one line and pastes back into a selector.
- **A cell's value holding a line break prints in quotes too**, as a span's text does, so the field stays on its line. A value with no line break prints as it is.
- **A selected slice prints its `Text:` and then `Slice:`**, followed by the paragraphs and spans it overlaps. In JSON a slice prints as its whole cell, whose rich text includes those spans.
- **A write that replaces whole cells skips a slice and says why**, so writing a value through a slice selector never replaces the cell's whole text.

## Drawables

A drawable is selected by its identifier, `SHEET::#ID`, or filtered by its type and conditions, `SHEET::@TYPE`, the forms `library-design.md` sets out under Addresses, and the verbs act on it as on any other part. A table is a drawable too, selected by its name as before or as `@table`.

```
pybers show   FILE 'Sheet 1::@drawable'                                         every drawable, back to front
pybers add    FILE '@sheet::Budget'
pybers add    FILE 'Budget::@table::Q3' --rows 4 --columns 3 --drawable-style 'left: 360pt; top: 180pt'
pybers add    FILE 'Sheet 1::@text-box' 'Lorem ipsum' --drawable-style 'left: 72pt; top: 72pt; width: auto'
pybers set    FILE 'Sheet 1::#907404' 'Dolor sit amet' --paragraph-style pybers-prose
pybers set    FILE 'Sheet 1::#907404:text("amet")' --character-style pybers-small-caps
pybers update FILE 'Sheet 1::@shape[shape=rounded-rectangle][background=#3a7bd5ff]' --drawable-style 'top: 0pt; lock: true'
pybers update FILE 'Sheet 1::Q3' --drawable-style 'left: 0pt; z-index: 1'
pybers add    FILE 'Sheet 1::@group' 'Sheet 1::@shape[background=#3a7bd5ff]'
pybers move   FILE 'Sheet 1::#907404' 'Sheet 1::#907626'                    into the group
pybers move   FILE 'Sheet 1::#907626::@drawable' 'Sheet 1'                  ungroup
pybers remove FILE 'Sheet 1::@line:nth-of-type(1)'                           the backmost line
```

- **STYLE is CSS declarations, and a property reads the same as on a cell**, so `background`, `padding`, `vertical-align`, `text-wrap` and `border` take the values `--cell-style` takes. Each part takes the properties Numbers offers it, which `library-design.md` lists under Drawables, and rejects any other, specifying the property and the part:

  | Property | Value |
  | -------- | ----- |
  | `left`, `top` | A length, the frame's corner before its rotation |
  | `left-edge`, `right-edge`, `center-x` | A length, where the sheet shows the drawable across, one of them or `left` |
  | `top-edge`, `bottom-edge`, `center-y` | A length, where the sheet shows the drawable down, one of them or `top` |
  | `width`, `height` | A length, or `auto` for a text box sized to its text |
  | `rotate` | An angle, such as `30deg`, rotating counterclockwise as Numbers' inspector does, where CSS rotates clockwise |
  | `scale` | `-1 1` for a horizontal flip, `1` for none |
  | `opacity` | A number from 0 to 1 or a percentage, in whole percent, such as `0.72` or `72%` |
  | `z-index` | A position in the order, counted from one at the back |
  | `lock`, `aspect-ratio-lock` | `true` or `false` |
  | `background`, `padding`, `vertical-align` | As `--cell-style` takes them |
  | `text-wrap` | On a text box, `nowrap` makes its width automatic, and `wrap` needs a `width`. A shape takes `wrap` alone |
  | `border` | A stroke, `width style color`, such as `1pt dashed #ff0000ff`, or `hidden` for none |
  | `object-view-box` | On an image, the part its crop shows, `xywh(x y width height)` in the image's own points, such as `xywh(100pt 50pt 400pt 200pt)`, or `none` for the whole image |
  | `natural-width`, `natural-height` | On an image, its own size, printed and never set |

- **`left`, `top`, `width` and `height` are the frame before rotation**, as CSS states a box before its `rotate`, so a rotated drawable's `left` and `top` differ from the X and Y Numbers' Arrange tab shows, which is its bounding box's corner. A drawable prints `Drawable style computed:` beneath its style, each edge and its center as its sheet shows them, rotation included, so a person or an agent places it against another part, and a cell or a range selected prints the same line. One that pybers cannot know prints `unknown`.
- **`add` with a type and no position creates a drawable at the front**: CONTENT is its content: a text box's text, its style named by `--paragraph-style`, or the drawables a group joins, selected as any part is, so `Sheet 1::@text-box:nth-of-type(odd)` groups every second text box.
- **A group is a container of drawables, as a sheet is.** `move` puts a drawable into a group or takes it out, each keeping its position, so moving every drawable out of a group ungroups it, and a group left empty goes, as Numbers removes one. `remove` deletes a group with its drawables, as it deletes a sheet with its tables. A table is never removed or grouped this way, and an unrecognized drawable is rejected.
- **A drawable prints as a part**: its type's label, its reference and its place in the order, `Text box: Sheet 1::#907404  z-index 2`, since the order is part of where a drawable sits rather than how it looks, and a table's line folds its `z-index` the same way. Beneath it, `Drawable style:` with `left`, `top`, `width` and `height` and each other property not at its initial value, `z-index` aside, so the line pastes into `--drawable-style`, then `Drawable style computed:`, where its sheet shows it, as a cell pairs `Cell style:` with `Cell style computed:`. The JSON form carries the same positions in every drawable's `drawableStyle`, and reading it back ignores them. A shape's line also folds its `shape`, an image's its file, and a group's its member count, and a group's members print beneath it. An image given a description prints it as `Description:` beneath its style, and `[description="…"]` matches that text. A text box's or a shape's text prints as a rich cell's does, each `Slice:` a selector under the drawable's reference. A table prints as before, with its `Drawable style:` line after its size.
- **A locked drawable is rejected by every edit but `lock: false`**, specifying the drawable and the unlocking declaration.
- **A whole document lists each sheet's drawables in its z-order, back to front**, tables among them, each printed as a part beneath its sheet with no section of its own, and a group's members beneath the group. A sheet's line counts each type, `Sheet: Sheet 1  1 table  4 shapes  1 group`. A report of a selector's matches prints a table under `Tables` and every other drawable under one `Drawables` section, whichever type matched.

## Formulas

A command shows a formula as the library returns it, stored and never recalculated. CSV holds one thing per cell, so `export` writes the cached values to CSV unless `--formulas` asks for the formulas.

## Report lines

- **Every command prints through the components in `pybers.cli._report`**, so everything shown has one layout, spacing and color. A command states the parts and fields it prints and the attention it asks of the reader, a `BadgeLevel`, and never builds Rich text or specifies a style, which `tests/test_cli_components.py` holds. Each component draws only through the styles below, so changing a style's look is one change.

  | Component | Built by | Styles |
  | --------- | -------- | ------ |
  | The help screen | `writeHelp` in `pybers.cli._help` | `heading`, `literal`, `placeholder`, `note` |
  | A section | `formatSection` | `heading`, `value` |
  | A part's line | `formatSegments` | `heading`, `reference`, `value` |
  | A line of fields | `formatLine`, `formatFields` | `label`, `value`, or its level's style |
  | A heading over a list | `formatHeading`, `formatListed` | `label`, `value` |
  | A part's dependents | `formatDependentsListed` | `label`, `reference`, `note` |
  | A tree and its nodes | `formatTree`, `formatTreeNode`, `formatBadgedNode` | `label`, `value`, `reference`, `note` |
  | A badge | `formatBadge` | `badge.info`, `badge.success`, `badge.warning`, `badge.failure` |
  | A report line | `composeOutcome`, `formatSkip`, `formatNote` | `label`, `value`, `note` |
  | A rejection | `formatRejection` | `failure` |
- **Everything a command reports sits one column in**, a result on stdout and a `Written:` or `Skipped:` line on stderr alike, through `Gutter` in `pybers.cli._report`. That gutter column holds only the half block `▌` opening a section of a document, such as its sheets or the fonts it uses, with the section's title in bold directly after it, so sections scan down the left edge with no blank lines added and each title aligns with the lines it heads. A part is never a section. Many terminals draw `▌`, a block element, themselves to fill one cell, as they draw the tree's box-drawing guides, where `■` comes from a font that can draw it two columns wide and push the title out of line. A rejection is a message rather than a report, and starts at column 0.

  ```
   Readable: true
   Unrecognized cell types: none
  ▌Sheets
   Sheet
   └ Table: 2 rows × 14 columns
  ▌Fonts
   HelveticaNeue: catalog
  ```
- **Each line opens with the shortest label that specifies its value**, then `: ` and the value: `Readable: true`, `OS: macOS-26.6.1`.
- **Labels that belong together match** in structure, wording and tense: `Unrecognized cell types` beside `Unrecognized cells`, never one of them a clause.
- **A value pybers could not determine reads `unknown`**, and an empty one reads `none`.
- **A value is a phrase, never a sentence, and takes no period**: `Nothing written: previewing only`, `Nothing written: already set`, `Nothing written: already de_DE`.
- **A part a call skipped prints its place, then two spaces and its `PartSkip` phrase**, through `formatSkip`: `Skipped: Sheet 1::Table 1::B4  holds a formula`, worded as [the message design](message-design.md) sets out for a skipped part.
- **A writing command closes with its outcome on stderr**, `Written: budget.numbers` or `Nothing written: already set`, which `composeOutcome` in `pybers.cli._report` builds. When a write changes nothing, the outcome says why: `already set` when the matched parts already hold the requested values, `every match skipped` when every match was skipped and each skip is printed above it, and `nothing matched` when the selector matched nothing. `findUnchangedReason` chooses the phrase.
- **A count states its noun in the number it agrees with**: `1 row`, `10 rows`, through `formatCount` in `pybers.cli._report`, which holds every line more than one command prints.
- **A boolean reads `true` or `false`**, as CSS writes a boolean and the JSON form does, through `pybers.formatBoolean`, so a printed style pastes back.
- **Several parts print consecutively, a blank line between each**, and each opens with a line specifying it in full, its label a `heading` and its reference a `reference`: `Table: Sheet 1::Table 2`, `Cell: Sheet 1::Table 2::B3`. A part's children are indented two spaces beneath it, and a part printed alone starts in the gutter's column. A line too long for the terminal wraps at its own indent, so the left edge stays even and only the right edge is ragged, and piped output never wraps, so a pasted fact stays on one line. `show` prints a whole document as its locale, then a `Sheets` section and a `Named styles` section. **Every other report of parts is made of sections too**: the parts a selector matched or a command changed print under a section titled by their kind, `Sheets`, `Tables`, `Ranges`, `Cells`, `Drawables`, `Slices`, `Named styles` or `Fonts`, in the order the kinds first appear, and a `Named styles` section of the styles the cells shown follow closes the report.
- **A row or a column selected alone prints its size and what hides it.** A row prints `Track style: height: 30pt`, or `height: auto` where no person set one, and a column `width: 90pt`. `visible` is the initial visibility, so it is omitted, and one a person hid prints `visibility: collapse` first. `Track style computed` prints only what differs from the line above: the height an automatic row takes, and `visibility: filter` where a filter hides the track, as `category` and `pivot` do. The JSON form carries both. A table's line folds the tracks it hides, consecutive ones as a range: `hidden rows 1:3, 7  hidden column B`.
- **A part's line folds what describes it after its name, two spaces apart**: `Table: Budget::Q1  5 rows × 3 columns  1 header row, 1 footer row  12 cells`. A count of zero or an empty list is omitted. A size reads `5 rows × 3 columns`, in a tree as on a line.
- **`show` prints a cell's fields in the order and under the names of its JSON form**, each key in words, so `formulaText` reads `Formula text`, folded three spaces apart onto fixed lines: its value, kind and formula, then its presentation, then its cell style, then its paragraph style and the one it computes, then its borders, then its unrecognized type code. A format prints as its text form, the format shown leading and `(automatic)` after one Automatic chose, `number (automatic)`, so it pastes into `set --cell-format`. A control prints as its text form too, `slider; minimum: 0; maximum: 100; increment: 1`, so it pastes into `set --cell-control`, and `none` removes one. A cell style prints as CSS declarations, `background: #ffd60aff; padding: 6pt`, so it pastes into `set --cell-style`, and `none` removes one. A paragraph style prints as the named style the cell follows, then the declarations its variation states, `Heading; font-weight: bold`, with a name holding `;`, `:` or a quotation mark written in quotes, so it pastes into `set --paragraph-style`, and `none` removes one. Borders print as CSS, `border: 1pt dashed #000000ff` where all four sides agree and a longhand per side otherwise, `border-top: 1pt dashed #000000ff; border-left: hidden`, omitting a side that stores none, and a side whose neighbor stores another stroke specifies that cell and its stroke in parentheses. **Wherever CSS has a shorthand for what prints, it is used.** A color prints exactly as stored, so a value pastes back as the same color, which is why one off the 255 grid prints in `color()` rather than hex. `tests/test_cli_show.py` fails for a format or a control that does not read back from its line.
- **A table's filter prints as declarations under its table style**, through `formatListed`. What describes the whole filter follows its label, `Filter: match: all; enabled: true`, and each filter column takes one line beneath it. `B: number less-than 5, number greater-than 15` gives column B two rules, and the comma joins rules a cell may match any of, as it joins CSS selectors. Text, a date and a duration are quoted. A table with no filter prints no `Filter:`.
- **A named style prints as a part, as a table does**: `Paragraph style: Body` or `Character style: Italic`. An `UNLISTED` info badge follows the name when Numbers' style menu does not list the style. Beneath it, each property the style states prints as a CSS declaration, one per line under `Properties:`, as a table's style does, or `Properties: none` when it states nothing. A document prints in the order of its JSON form: its locale, then its sheets with each table's style before the table, then its named styles. Listed paragraph styles come first, then listed character styles, then every unlisted style. A font prints as the fewest declarations that identify it: `font-family`, `font-weight` and `font-slant` when those identify exactly one font among the typefaces pybers knows, and otherwise `font` with its PostScript name.
- **A hierarchy is a tree under its section**, drawn with `TreeCompact` from `pybers.cli._console`: Rich's `Tree` with two-column guides rather than four, the guides in `label` style and the top level in the gutter's column.

  ```
  ▌Sheets
   Sheet1
   └ Table 1: 10 rows × 5 columns
     ├ B7  UNRECOGNIZED  cell type 4
     └ C9  UNRECOGNIZED  cell type 4
  ```

## Errors

- **A rejection is one line on stderr**, the command and then the reason the library's error gives, which specifies the file only where the file is at fault: `pybers check: /tmp/a.numbers does not exist.`, `pybers set: Numbers cannot band rows with a gradient.`
- **Every message follows [the message design](message-design.md)**, a usage error included, which `composeUsageRejection` in `pybers.cli._common` builds. Where a rejected choice names no choice, `formatRejectionText` appends `` `pybers set --help` lists every one.``, since `--help` lists every choice.
- **`--debug`, or `PYBERS_DEBUG=1`, replaces that line with the full traceback.** Tracebacks never show local variables, because one can hold a cell's value.

## Exit status

| Status | Meaning |
| ------ | ------- |
| `0` | The command did what was asked. |
| `1` | pybers rejected the file or could not read the document, or `diff` found a difference. |
| `2` | The command line itself was wrong, reported by Click. |

## Rich

- **Rich renders everything a command prints**, through the two consoles in `pybers.cli._console`: `console` on stdout for results, `statusConsole` on stderr for spinners, progress and rejections. A result piped to a file or pasted into an issue therefore never carries a spinner frame.
- **Rich drops color when the output is not a terminal**, so a pasted report is plain text and needs no flag.
- **Text from a document or an exception is escaped** with `rich.markup.escape`, or printed with `markup=False, highlight=False`, because Rich silently swallows a bracketed word such as a table named `[draft]`.
- **No borders.** A table is `Table(box=None)` and a section is a label, never a panel.

## Styles

Named styles in one Rich `Theme`, each named for the role its text plays and never for how it looks, so a command specifies a meaning and never a color. Each role is one style.

| Style | Rich style | Meaning | Example |
| ----- | ---------- | ------- | ------- |
| `heading` | `bold` | `Usage:`, a help section's title, a document section's title and a part's own label, never underlined | `Options` |
| `literal` | `bold cyan` | Text typed exactly as shown: a command's path, an option's name, a choice, and a span help quotes in backticks | `--output-format` |
| `placeholder` | `italic yellow` | Text a person replaces with their own | `FILE` |
| `label` | `dim` | The name of a field, a grid's header included | `Readable:` |
| `value` | `bold` | Data | `15.3.1` |
| `reference` | `cyan` | The address of a part of a document in a command's output | `Sheet 1::Table 2::B7` |
| `note` | `italic` | Secondary text that stays readable, never dimmed | `[default: text]` |
| `success` | `green` | A good outcome | `true` |
| `failure` | `red` | A rejection, an error, a failed read | `false, ReadError: …` |
| `warning` | `yellow` | Something to look at, such as a nonzero count of untested types | `3008 (x2)` |
| `badge.info` | `bold black on cyan` | A badge for a fact worth noticing | |
| `badge.success` | `bold black on green` | A badge for a good outcome | |
| `badge.warning` | `bold black on yellow` | A badge for something to look at | ` UNRECOGNIZED ` |
| `badge.failure` | `bold white on red` | A badge for a fault | |
| `logo.grid` | `dim` | The logo's gridlines | `╶─` |
| `logo.mark` | `bold` | The logo's selection ring and prompt | `┃ ❯❯❯` |
| `logo.caret` | `bold #ee9e10` | The logo's caret, its one brand color | `▌` |
| `logo.name` | `bold` | The name beside the logo | `pybers` |

**A badge sets one word apart** that the reader must not miss, such as a cell pybers does not recognize. Every command writes one through `formatBadge(word, BadgeLevel.WARNING)` in `pybers.cli._report`, which writes the word upper case and padded in its color, and styles it by its level: info, success, warning or failure. Where no color is drawn, piped or under `NO_COLOR`, the padding becomes marks, `‹UNRECOGNIZED›`, so the badge still stands out in a pasted report and no line ends in a space.

Bold rather than bright white, which nearly vanishes on a light terminal. A `placeholder` and a `literal` differ without color too, italic beside bold, and a placeholder is upper case, so `FILE` and `typefaces` never look alike. [clap](https://docs.rs/clap/), Rust's argument parser, is the model.

## Spinners and progress

- **Every command shows a call's progress on stderr while the call runs**, through `showProgress` in `pybers.cli._console`, which hands the call its `onProgress` and shows each `ProgressStep` it hears.
- **A step shows a spinner**, Rich's `dots3`, one column wide so it fits the gutter where a section's marker sits, beside the step's message, a lowercase gerund ending in `…`: `unpacking the document…`.
- **A step of a known total shows a progress bar**, and every one is built the same way:

  ```python
  Progress(
      SpinnerColumn("dots3", style="value"),
      TextColumn("{task.description}"),
      BarColumn(
          bar_width=24, style="label", complete_style="value",
          finished_style="value", pulse_style="value",
      ),
      TextColumn("{task.completed}/{task.total}", style="value"),
      console=statusConsole,
      transient=True,
  )
  ```

- **A spinner and a bar draw only in the theme's styles**, `value` for what has been done and `label` for what remains, so neither adds a color of its own.

- **A transient display disappears when it finishes**, so what remains on screen is the result alone, and off a terminal nothing is drawn at all.

## Help

- **Every usage line follows the [POSIX utility argument syntax](https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap12.html)**: a required argument bare and in capitals, `FILE`, an optional one in single brackets, `[SELECTOR]`, and `...` after one that repeats. Braces are never used, since a man page reads `{a|b}` as a choice, and no argument is wrapped twice. An option's alternatives are written `text|json`. `pybers set --help` opens with `Usage: pybers set [OPTIONS] FILE [SELECTOR] [VALUE]`.
- **The root command's help opens with the logo**, a selected cell between gridlines holding the Python prompt and a caret, beside the name, which `formatLogo` in `pybers.cli._logo` returns for any front end to print. The ring and prompt take the terminal's own color, so the logo reads on a light or a dark background, and only the caret keeps the logo's orange. No command's own help repeats it.
- **One renderer draws every help screen**, the root command's and each command's, in `pybers.cli._help`, with Rich and the theme's styles. A help screen is its usage line, its description indented two columns, then the sections `Arguments`, `Options` and `Commands`, each its title over its rows with no border, the rows indented two columns. A command is a `PybersCommand` and each argument a `PybersArgument`, which carries the help Click gives only to an option.
- **Help, a rejection and a usage error quote text a person types in backticks, as Markdown does**, `` `Budget::Q3` ``. In color the renderer shows it in the `literal` style without them, and where Click strips the color the backticks stay, so a pasted help or a piped error still marks it.
- **A usage line sets the command's path as a `literal` and each piece after it as a `placeholder`**: `pybers show` and then `[OPTIONS] FILE [SELECTOR]`. An argument's name is a `placeholder`, an option's name and its choices `text|json` are each a `literal`, a value an option takes such as `STYLE` is a `placeholder`, and `[default: text]` is a `note`.
- **A command's help is its docstring**, and each argument's and option's help is its `help=`, both worded by the rules of [the message design](message-design.md). An option shown with its default or environment variable closes with `[default: text]` or `[env var: PYBERS_DEBUG]`.
- **A usage error is Click's own**: the usage line, `Try 'pybers set --help' for help.`, then `Error:` and the message, with exit status 2.

## Terminal interface

`pybers visinum` is a second front end over the same library and the same addresses, built with Textual. A view model inside it holds what only a live view needs, such as the cursor and the scroll position, and the library holds the document.

## Inspiration

| Project | What pybers took |
| ------- | ---------------- |
| [sqlite-utils](https://sqlite-utils.datasette.io/en/stable/cli.html) | Each command mirrors one library call, output formats are flags, and a writing command changes the file it names |
| [uv](https://docs.astral.sh/uv/reference/cli/) | Workflows as top-level verbs, nouns only for resources |
| [pandoc](https://pandoc.org/MANUAL.html) | The output format inferred from `-o`, and binary output kept off stdout |
| [csvkit](https://csvkit.readthedocs.io/en/latest/scripts/in2csv.html) | stdin and stdout so commands combine, and one verb rather than a binary per job |
| [numbers-parser](https://github.com/masaccio/numbers-parser) | Formulas or values as a CSV choice |
| [openpyxl](https://openpyxl.readthedocs.io/en/stable/tutorial.html), [pandas](https://pandas.pydata.org/docs/reference/api/pandas.read_excel.html), [polars](https://docs.pola.rs/api/python/stable/reference/api/polars.read_excel.html) | Names rather than indices, whose bases they disagree on, and no silent overwrite |
| [jq and yq](https://jqlang.org/manual/) | A path syntax, and a lossless round trip, which yq's in-place mode lacks |
| [VisiData](https://www.visidata.org/docs/api/) | A browser over the same engine, opening at a given cell |
| [ruff](https://docs.astral.sh/ruff/linter/), [git diff](https://git-scm.com/docs/git-diff) | Exit status 1 for a finding, 2 for a usage error |
