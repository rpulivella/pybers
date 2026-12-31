# pybers: Local tools

**Development tooling only pybers needs.** The extractors read the Numbers application on
this machine and write a committed artifact into `src/pybers/`, the golden confirmation
drives Numbers itself, and the merge readiness report runs in CI. None of them ships in
the wheel, and the extractors cannot run on a fresh clone, which is why their output is
committed rather than built.

Contrast [`tools/workflow/`](../workflow/README.md), the shared development workflow:
filing tickets, opening pull requests, running the gates. That folder may not depend on
this one, and its workflow rules govern both. Run a command from the repository root as
`.venv/bin/python3 -m tools.local.<command>`. What a command imports sits in `lib/`.

```
protos_extract.py    dump the iWork protobuf schemas pybers builds on, and diff them
                     against the vendored reference set. Writes src/pybers/protos/
                     and src/pybers/_generated/*_pb2.py. Needs protodump and protoc,
                     both obtained separately
functions_extract.py derive the table of formula functions, each with its index,
                     name and the argument counts it accepts. Writes
                     src/pybers/_generated/functions.py
locales_extract.py   read each region's formatting symbols from macOS's own ICU,
                     as Numbers reads them. Writes src/pybers/_generated/locales.py
typefaces_extract.py     read every font macOS installs, as pybers reads any font file.
                     Writes src/pybers/_generated/typefaces.py
themestyles_extract.py
                     read the properties Numbers states on every root style of each
                     type a created theme holds, the styles Numbers looks up by key,
                     and the gradient and shadow presets, valued as 00-baseline's
                     Blank theme states them. Writes src/pybers/_generated/themestyles.py
coverage_report.py   write the coverage badge and report the `health` workflow publishes
                     on the `coverage` branch. Runs in CI
locales_sweep.py     change a document to each region the locale table holds, open
                     it in Numbers through the golden-confirm helper, and check what
                     it shows. Writes workarea/locale-sweep/
golden_confirm.py    confirm a golden in running Numbers and write a report of what
                     Numbers shows, through a helper app that holds the permissions
                     so Terminal holds none. Backs `/golden-confirm`, and its
                     `measure` backs `/fixture-create`. Nothing in the preflight, CI
                     or the suite runs it
selection_benchmark.py
                     time the selector's one resolver on a simple, a typical and a
                     far larger document built in memory. Never in CI. Its runs
                     are recorded in docs/findings/findings-13-selection.md
jsonform_schema.py   generate the JSON Schema of pybers' JSON form from the model.
                     Writes src/pybers/interchange/schema.json, which a test holds
                     to the model
merge_readiness.py   gather a branch's facts, check a pull request, and post one
                     verdict as a comment. `collect` runs on the branch with no
                     write access, and `report` runs this repository's code over
                     those facts
```

## Reading a binary is not running one

The function and schema extractors open the application read-only and parse it as
data, and the locale extractor calls macOS's own ICU and Foundation for theirs. Nothing
loads, links, executes or modifies any part of Numbers, which is the line CLAUDE.md
draws when it rejects an approach that would execute an unsigned copy of the app.

The technique of finding values in compiled code rather than in a published table comes
from the numbers-parser project and from `protodump.py` by Peter Sobot, credited in each
extractor's docstring. Neither is vendored here.

## Why the output is committed

`pip install pybers` has no Numbers to read, and CI has none either. An artifact whose
generator is missing is the opacity this project rejected when it declined to vendor
another project's schema dump, so the generators are committed beside what they produce
even though nobody can run them without a local Numbers.

Every extractor writes nothing unless `--write` is passed. The default run is a
read-only report and the differential check at once, which is what makes regenerating on
a newer Numbers reviewable rather than a silent replacement.

## What a golden confirmation leaves behind

`golden_confirm.py run <golden>` writes its report into `workarea/golden-confirm/<ticket>/<golden>/`,
beside a copy of the golden that is safe to open and save. Its expected values are
generated from the golden's JSON form by `lib/golden_expected.py` on every run, every
filled cell of every table as pybers reads it back from that form, and written as
`expectations.md`, to read beside the copy, and `expectations.json`, the JSON form itself.

Every cell of every table is read through AppleScript for its value, formula, format,
fill and alignment, and a cell the expectations omit must be empty. A currency or a control is read in
the inspector too, since only the inspector shows its settings.

## A measurement's recipe

`golden_confirm.py measure <name>` makes `tests/measurements/<name>.numbers` in Numbers
from `<name>.recipe.toml` beside it: a copy of `base` and any `documents`, then each
`[[step]]` in order. Every step specifies its `document`, counted from 0, and the cell it
acts on by `sheet`, `table` and `range`, which a recipe may specify once at its top for every
step. A `dataFormatSet`, `customFormatEdit`, `cellFillSet`, `tableBandSet` or
`tableHeadersSet` step, and a `labelSet` step's wrap, read back what it changed, so a
control Numbers did not take stops the run, as does a `fontSet` font Numbers did not take.
A `trackSet` or `trackRead` step's sizes are written to `tracks.json` in
`workarea/golden-confirm/<ticket>/<name>/`, a stopped run's included.
`pdf = true` at a recipe's top also exports the saved document as a PDF into
`workarea/golden-confirm/<ticket>/<name>/`, to read which font each run embeds.

```
select           select the range
menuPress        press menuItem: copy, paste, delete, autofillDown, undo, bold
                 or italic
menuPathPress    press the menu path in setting, such as `Insert > Shape > Oval`,
                 listing the titles beside any one it cannot find
formatSet        set the range's format kind through AppleScript
valueSet         type value into one cell, as a person would
labelSet         type the label in value into one cell and wrap the cell, so it reads in full
tableExtend      grow the table until it reaches the cell in range
tableAdd         add the table named by table to sheet, reaching the cell in range
tableDelete      delete the table named by table from sheet
drawableAdd      add a drawable to sheet: text item, shape, line, chart, or an image
                 from the PNG or SVG in value, a file in tests/measurements the run
                 copies to the helper's temporary folder, a shape or text item holding value
                 as its text, at left and top with any width, height, rotation,
                 opacity and locked given, each read back
drawableSet      give the one drawable in items any left and top, width, height,
                 rotation, opacity, an image's description and locked given, each
                 read back, and widthRead and heightRead for a size Numbers clamps
drawableDelete   delete the one drawable in items
sheetAdd         add the sheet named by sheet, its table holding no header
dataFormatSet    set one Data Format control, named by setting, to value
customFormatEdit build a custom format, one part per step, named by setting
cellFillSet      set one Fill control of the range's cells, named by setting, to value
cellBackgroundSet give the range's cells the opaque color in value, such as #FF3B30
tableBandSet     turn the table's Alternating Row Color on or off, as value says
tableHeadersSet  set header row count, header column count or footer row count,
                 named by setting, to the count in value
tableControlSet  set one Table tab control of the range's cells, named by setting, to value,
                 and valueRead for what the field shows when Numbers clamps it
filterControlSet set one Filter tab control, named by setting, to value
sortControlSet   set one Sort tab control, named by setting, to value
trackSet         set the row in range, such as 3, to height, or the column, such as B, to
                 width, recording the size Numbers then reads, and heightRead or
                 widthRead to require one
trackRead        record the height of every row and the width of every column of the table
cellsMerge       merge the range, as Table, Merge Cells does
fontSet          set the range's font to the PostScript name in value, read back
fontSizeSet      set the range's type size to the points in value, read back
textControlSet   set one Text tab control of the range's cells, named by setting, to value
textColorSet     give the range's text the opaque color in value, such as #FF0000
textSelect       open the cell in range for editing and select the characters given
                 in value, such as 6:13, counted as `:slice()` counts them, then
                 copy them and stop if they are not the characters expected
textType         type value at the end of the cell in range, \n as a paragraph
                 break and \u2028 as a line break, then stop if the cell does not
                 hold the text expected
```

A drawable in `items` is `{ drawable = "shape", index = 2, text = "B" }`: its AppleScript
class, `text item`, `shape`, `line`, `chart`, `image`, `group`, `table`, `movie` or
`audio clip`, its position among that class counted from one, and the text its object text
must begin with, which stops the run on any other drawable. `group = 1` finds it inside
the sheet's first group instead. A table is named instead,
`{ drawable = "table", name = "Table 1" }`. A frame is in points, a rotation in degrees and
an opacity in percent, and Numbers' scripting rounds a frame to whole points, so a frame
reads back within one point. Numbers Creator Studio 15.4 fails both reading and setting a
document's `selection` through AppleScript and exposes no drawable through Accessibility,
so no step selects a drawable, and grouping, reordering and flipping are made by hand.
It reads every group's position as 0, 0, so moving a group is made by hand too.

`filterControlSet` and `sortControlSet` act on the newest rule in the Organize panel's Filter
or Sort tab. The first step of a table's rules gives a `range`, and each step after it must
omit one, since selecting cells discards a rule Numbers is still waiting to finish. A filter
takes `Add a Filter` with a column such as `Column A`, then `Predicate type` with a kind and
a rule such as `Number > Greater than` or `Text > Contains`, then `Value 1` and `Value 2`
where the rule shows them. A pop-up beside them is `Units`, `Units 1` or `Value`, such as
`values` or `percent` for `In the top`, and `valueRead` gives what a field shows when Numbers
rewrites the value typed. `Filter` is `Match All Filters` or `Match Any Filters`, and
`Filters` is `1` for on and `0` for off. A sort takes `Add a Column`, then `Direction`, such
as `Descending (3, 2, 1...)`. A step with a name or a rule Numbers does not offer stops and
lists those it does.

`dataFormatSet` and `cellFillSet` name a control by the label Numbers shows beside it, such as
`Decimals`, or by its caption, such as `Minimum`. A control with neither is
`Unlabeled PopUpButton 1`, counted in screen order. A menu that titles two items alike
takes ` #2` after the title for the second. `customFormatEdit` parts are `Open`, `Name`,
`Type`, `Clear`, `Text`, `TextBefore`, `Token` for the last token's menu, `Rule`,
`RuleValue` and `OK`, and any other setting drags the palette token it names into the
newest format field. `textControlSet` names a control as `cellFillSet` does, such as
`right` for an alignment, and `Paragraph Style` chooses a style from the menu heading the
Text tab. Numbers draws each style's name in the style itself and exposes no text for it,
so `measure` reads the style's row from the document's listed paragraph styles, the menu's
own order, and the helper rejects a menu holding another number of rows. `Character Style`
chooses a character style the same way. A `textControlSet` or `menuPress` step with no
range acts on the characters a `textSelect` step selected, and the next step that selects
a range first ends the editing with Command-Return.
