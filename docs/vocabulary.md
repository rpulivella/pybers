# Vocabulary

Each word pybers uses for an action or a part has one meaning, shared by the library and the command line. A new call reuses a word from this page, and a new word joins this page before any call relies on it. [`CLAUDE.md`](../CLAUDE.md) sets out how a name is built from these words, under House style. The [library design](library-design.md) and the [command-line design](cli-design.md) use them, and [the decisions](decisions.md) record why a contested word won. Review holds every new public name to this page, under naming in the [code review rubric](code-review-rubric.md).

## Verbs

A method ends in its verb, `rowAdd`, and a module-level function begins with it, `findCurrency`. An internal name may also use a verb this page does not define, from `leadingVerbs` in [the naming test](../tests/test_naming.py), which reads the verbs below from this page rather than listing them again. A verb joins either list only when no verb already there means the same. Of the internal verbs, `raise` always raises, so a call that answers without raising takes the yes-or-no form, `is…`, or `check`.

| Verb | Meaning | Follows | Example |
| ---- | ------- | ------- | ------- |
| Set | Replace a whole part with the value given | CSS `cssText` | `document.cellSet` |
| Update | Change each property given and keep every other | Python `dict.update` | `document.cellStyleUpdate` |
| Add | Insert a new part | Python `set.add` | `table.rowAdd` |
| Rename | Give a part a new name and keep everything else, its place among the others included | Numbers' Rename Style | `document.paragraphStyleRename` |
| Remove | Delete a part and return it, or the changes that record it | Python `dict.pop` | `table.rowRemove`, `document.cellStylePropertyRemove` |
| Copy | Duplicate a block of cells at another position, keeping the source | Python `shutil.copy` | `table.cellsCopy` |
| Move | Relocate a block of cells, emptying the source, or drawables into a sheet or a group, each keeping its position | Python `shutil.move` | `table.cellsMove`, `document.drawablesMove` |
| Fill | Repeat a block across a range | Numbers' Autofill | `table.cellsFill` |
| Find | Return the part, or every part, a key identifies | ECMAScript `Array.prototype.find`, Python `re.findall` | `findCurrency` |
| Iterate | Yield each part in order | Python `iter` | `document.cellsIterate` |
| Computed | Return a part's value with every layer applied: its style through its named styles, section and band, and its frame through its rotation and flip | CSS `getComputedStyle` and `getBoundingClientRect` | `table.cellFillComputed`, `sheet.drawableStyleComputed` |
| select | Return every part a selector matches | DOM `querySelectorAll` | `document.select` |
| parse | Read a value from its text form | ECMAScript `JSON.parse` | `parseCellValue` |
| format | Write a value as the text that `parse` reads back | `Intl.NumberFormat.format` | `formatFormula` |
| compose | Build a message for a person to read | Rust compiler diagnostics | `composeChoiceRejection` |
| escape | Mark each special character in a name so a selector reads it literally | CSS `CSS.escape` | `escapeSelectorName` |
| resolve | Turn a relative position or an unbounded range into a concrete one | Python `Path.resolve`, `slice.indices` | `coordinate.resolve`, `range.resolve` |
| shift | Move a position in place and report whether it moved | Python `list.sort` | `location.shift` |
| shifted | Return a moved copy and leave the original unchanged | Python `sorted` | `coordinate.shifted` |
| open | Read a document from a path | Python `open` | `pybers.open` |
| create | Make a new, empty document | Numbers' File > New | `pybers.create` |
| save | Write a document to a path | Numbers' File > Save | `document.save` |
| validate | Raise what a save would raise, or what makes one value invalid, and otherwise return nothing | Python `dataclasses`' `__post_init__` checks, JSON Schema validation | `document.validate` |
| check | Report whether pybers can read a document, and in a tool whether each condition it examines holds, as findings for a person | `cargo check` | `checkDocument` |
| show | Print a document, or what a selector matches, for a person to read | `git show` | `pybers show` |

## Verbs on the command line

A command is a verb, and an option of `set` is the part it sets. A verb with no entry in this table has no command yet.

| Verb | Command line | Example |
| ---- | ------------ | ------- |
| Set | `pybers set`, one option for each part it replaces: `--cell-format`, `--cell-control`, `--cell-style`, `--paragraph-style`, `--character-style` and `--border` | `pybers set budget.numbers Summary::Costs::B4 --cell-format number` |
| Set, for a locale | `pybers set` given `--locale` and no `SELECTOR` | `pybers set budget.numbers --locale de_DE` |
| Update | `pybers update`, one option for each part it changes: `--cell-style`, `--table-style`, `--track-style`, `--drawable-style`, `--paragraph-style` and `--character-style` | `pybers update budget.numbers Summary::Costs::B4 --cell-style 'padding: 12pt'` |
| Add | `pybers add` | `pybers add report.numbers '@paragraph-style::Heading Fira' --paragraph-style 'font-weight: 600' --source pybers-base` |
| Rename | `pybers rename` | `pybers rename report.numbers '@character-style::Book Title' 'Title Italic'` |
| Remove | `pybers remove`, or one property of each part with `--cell-style-property`, `--paragraph-style-property` or `--character-style-property` | `pybers remove budget.numbers Summary::Costs::B4 --cell-style-property background` |
| Move | `pybers move` | `pybers move budget.numbers 'Summary::#907626::@drawable' Summary` |
| select | The `SELECTOR` argument of every command taking one | `pybers show budget.numbers Summary::Costs::B2:B9` |
| show, for typefaces | `pybers show` given `typefaces` or a font file as its `FILE` | `pybers show typefaces 'Avenir Next::*Demi*'` |
| parse | The text every option and `VALUE` argument reads | `--cell-style 'background: #ff0000ff'` |
| format | The text `pybers show` and `pybers set` print, which `parse` reads back | `pybers show budget.numbers Summary::Costs::B4` |
| open | The `FILE` argument of every command | `pybers check budget.numbers` |
| save | Every command that writes, unless given `--preview` | `pybers set budget.numbers Summary::Costs::B4 1250.00 --preview` |
| check | `pybers check` | `pybers check --names budget.numbers` |

## Names by Python's conventions

Python's own forms carry no verb from the table above. pybers writes each in camelCase, so Python's `as_posix` would be `asPosix` here. A name a framework calls by its spelling keeps that spelling, such as Python's `tzinfo.utcoffset`, a pytest hook or `main`.

| Form | Meaning | Follows | Example |
| ---- | ------- | ------- | ------- |
| `from` and a noun | Build an instance from another kind of value | Python `int.from_bytes` | `FormulaFunctionCall.fromName` |
| `as` and a noun | Return the same value as another type | Python `PurePath.as_posix` | `cellReference.asReference` |
| `to` and a noun | Convert a value into another kind | Python `int.to_bytes` | `toColumnLetter` |
| A class method named for its result | Build the instance its name describes | Python `datetime.today` | `Color.gray` |
| `is` and an adjective, or a verb in the third person | Answer a yes-or-no question | Python `str.isdigit`, `str.startswith` | `table.isAddressable`, `range.covers` |
| A noun alone | Return the part a name or a position identifies | Python `dict[key]` | `document.sheet`, `table.cell` |
| A pytest fixture named for its value | Supply the value a test receives under that name | pytest fixtures | `document`, `budgetPath` |

## Reserved nouns

Each noun below keeps one meaning across the library, the command line and the docs. A second meaning needs a second word.

| Noun | Meaning | Follows |
| ---- | ------- | ------- |
| merge | Cells joined into one, their anchor holding the content | Numbers' Merge Cells |
| style | How a part looks: a cell's box, a table's lines, or a named style. `CellBorderStyle` and `--border-style` keep CSS's `border-style` name for a border's line: solid, dashed, dotted or hidden. | CSS style |
| named style | A style a document keeps by name and several parts share | CSS class |
| variation | A part's own changes to the named style beneath it | CSS inline style |
| listed | Offered in Numbers' paragraph or character style menu, which the theme's presets decide. An unlisted named style exists in the document, though no menu offers it | Numbers' style menus |
| property | One quality a style states, such as its background or padding, by its CSS name | CSS property |
| format | How a cell writes its value as text, such as currency or date | `Intl.NumberFormat` |
| family | One kind of format, such as number, currency or duration | Numbers' Format pop-up menu |
| typeface | A design, its fonts made together under one name, such as Helvetica | A typeface in metal type |
| font | One weight and slant of a typeface, such as Helvetica Bold, identified by its PostScript name | A font in metal type, one size and style of a typeface's sorts |
| font file | A file holding one or more fonts, `.otf`, `.ttf` or `.ttc` | OpenType's font file and font collection |
| weight | How heavy a font's strokes are, from 1 to 1000, 400 regular and 700 bold | CSS `font-weight` |
| slant | Whether a font is upright, italic or oblique | OpenType `slnt` and `ital` axes |
| feature | An alternative set of glyphs a font carries, such as oldstyle numerals or small capitals, named by its CSS `font-variant` keyword | OpenType features, CSS `font-variant` |
| choice | A group of mutually exclusive features, such as lining and oldstyle numerals | A group in Numbers' Typography panel |
| initial | A property set explicitly to none, so the text shows the property's default instead of what the text beneath specifies | CSS `initial` |
| control | The checkbox, slider or other device a person uses to change a cell's value | Numbers' Data Format controls |
| kind | The sort of value a cell holds, such as number, text or date | Numbers' cell types |
| fill | What paints an area: a color, a gradient or an image | CSS `background` |
| stroke | How a line is drawn: its width, color and pattern | SVG `stroke` |
| track | A row or a column of a table, either one | CSS Grid track |
| visibility | Whether a track shows, a property of its style beside its height or its width: `visible`, or `collapse` where a person hid it. A computed one is `filter`, `category` or `pivot` where that hides it, whether or not a person did too | CSS `visibility`, OpenDocument `table:visibility` |
| collapse | The visibility of a track that does not show and takes no space. A track whose computed visibility is anything but `visible` is called hidden, as Numbers' Hide Row calls it, since Numbers collapses only a category's group | CSS `visibility: collapse` |
| filter | What a table holds to decide which of its rows show: its filter columns, whether a row must match all of them or any, and whether it is on. It belongs to the table and is no part of a style, though the visibility it computes for a row is `filter` | Numbers' Filter tab |
| filter column | One column a filter judges, with its rules. A row matches the column when its cell matches any one of them | One column's block in Numbers' Filter tab |
| filter rule | One comparison a cell is judged by, for one kind of value: a number, text, a date, a duration or the cell itself | Numbers' Choose a Rule |
| order | A cell's value as it compares with any other, `cell.order`, so that cells of every kind sort together. A number comes first, then a duration, a date, text, a boolean, an empty cell and an error | Python `sorted`'s `key` |
| comparison | How a filter rule judges a cell, such as `greater-than`, `contains` or `in-this` | Numbers' rule names |
| operand | What a filter rule compares a cell with. A comparison decides how many it takes, `between` two and `today` none, and a `unit` says what an operand counts, such as 3 `values` or -3 `day` | Python `ast.Compare` comparators |
| category | A group of rows sharing a value, which a person collapses to hide its rows | Numbers' Categories |
| line | A stroke a table draws for itself, a gridline, a separator or its outline, or a drawable that is only a stroke, a line on a sheet | SVG `line` |
| border | A stroke a part draws along its edge: a cell on each of its sides apart, and a shape or a line as one stroke | CSS `border` |
| band | A color painted on every second body row | Numbers' Alternating Row Color |
| header, footer | Rows or columns at a table's edge that Numbers styles itself | Numbers' Headers & Footer |
| section | The body, header rows, header columns or footer rows of a table, and in a command's report, a titled part such as its sheets or its fonts | HTML table sections |
| address | A cell's row and column, counted from one, with no table | A1 notation |
| reference | An address with `$` on each axis and, where needed, its table | Numbers' cell reference |
| range | A rectangle of cells | Numbers' cell range |
| slice | Part of a cell's text a caller chooses, either by the text itself, `:text("…")`, or by a start and an end counted in Python characters, `:slice(START:END)` | Python `slice` |
| span | A stretch of one paragraph's text carrying one character style, each span ending where the next begins | HTML and CSS `<span>` |
| selector | Text choosing parts of a document, written as CSS writes one | CSS selector |
| dependent | A part relying on another, such as a cell set in a named style or a style stating a font. A dependent falls back rather than breaks when what it relies on goes, as a removed style's dependents take its replacement | CSS Variables' dependency, Excel's Trace Dependents |
| drawable | Something placed on a sheet: a table, a text box, a shape, an image, a line, a group or a chart | Numbers' drawables, the objects its Insert menu adds |
| type | Which member of a closed family a value or a part is, such as a control's type or a drawable's, which a drawable's selector states after `@` | CSS element type, as `:nth-of-type` counts it |
| drawable style | The properties a drawable shows by their CSS names: its frame, rotation, flip, opacity, locks, place in the z-order, box and border, each meaning what it means on a cell | CSS style |
| text box | A drawable holding only text, sized to its text unless given a width | Numbers' Text Box |
| group | A container of drawables on a sheet, which move, rotate and lock as one, each keeping its own order | Numbers' Arrange > Group |
| member | A drawable inside a group | Numbers' grouped objects |
| auto | A width or height a text box takes from its text rather than states, which makes it an auto-sized text box | CSS `auto` |
| edge, center | Where a drawable or a range shows on its sheet, from the sheet's origin, its rotation and its groups' included | `DOMRect`, as `getBoundingClientRect()` returns it |
| crop | The part of an image its drawable shows, stated by `object-view-box` as a rectangle in the image's own points. The rest of the image stays in the file. PDF calls the same rectangle a CropBox | CSS `object-view-box` |
| clip | A path cutting a drawable's visible area, `clip-path`, such as the shape an image is masked with | CSS `clip-path` |
| vertex, control point | Where two segments of a path meet, sharp as a corner or curved. A curved vertex has two control points, which need not mirror each other in angle or distance. A path has vertices, never points, since a point is a unit | SVG path `C` command |
| space before, space after | The room a paragraph keeps above and below it, and no other part's word. The larger of two neighboring spaces applies, as CSS margins collapse, and a paragraph's background fills its space, as CSS padding does, so neither CSS word is used | Numbers' Before Paragraph and After Paragraph |
| content width, content height | What a cell's insets and borders leave for its text, within its own `width` and `height` | CSS content box |
| dimensions | The width and height text takes, or that a font gives a character and a line, computed on the machine that asks | OpenType's font metrics |
| natural size | An image's own size in pixels, `naturalWidth` and `naturalHeight`, which pybers reads and never sets | DOM `HTMLImageElement.naturalWidth` |
| locale | The language and region whose conventions govern how a document writes its values | Numbers' Language & Region |
| region | The country or area a locale specifies, `DE` in `de_DE` | `Intl.Locale.region` |

## Name, select and specify

Only a part a person can give a name in Numbers has one: a sheet, a table and a named style. Every other part is reached by where it sits, so a cell, a range, a row, a column and a drawable are selected or specified, and never named.

| Word | Meaning | Example |
| ---- | ------- | ------- |
| name | The text a sheet, a table or a named style is known by | a table named Q3 |
| select | What a selector or a reference does to each part it reaches | `Q3::B3` selects cell B3 of table Q3 |
| specify | What an argument or a setting does to the value it gives | `--locale de_DE` specifies a region |

A noun can share its spelling with a verb, and the name's position tells them apart: `formatCellFormat` writes a format as text, and `cellsFill` repeats a block where `cellFillComputed` returns a fill.
