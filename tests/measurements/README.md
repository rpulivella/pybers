# Measurements: Numbers' behavior, labeled

A measurement is a document Numbers made from a fixture, by hand or by the helper following
a recipe beside it, whose cells label their own contents. It is evidence of Numbers'
behavior, so nothing pybers wrote is a measurement: that is a golden, in
[`tests/golden/`](../golden/README.md). Origins are in
[`tests/fixtures/`](../fixtures/README.md). What each established is indexed in
[FINDINGS.md](../../docs/findings/FINDINGS.md), and a measurement made for one golden to
edit names that golden below.

## Making one

- **By recipe where the helper can make it**:
  `.venv/bin/python3 -m tools.local.golden_confirm measure <name>` makes `<name>.numbers`
  from `<name>.recipe.toml`, so the document can be made again and its making is read in
  one file.
- **By hand, Save As from the origin, then make one change.** A new document renumbers
  every object identifier, so it cannot be compared; a Save As copy kept 36 of 37 members
  named alike.
- **A star, not a chain.** Derive from the origin directly, never from the previous
  measurement, or isolating one change means unpicking the ones before it.
- **Label what each cell displays**, in text beside it. What was typed cannot be recovered
  from the file, and `13-number-percent` showed the two can differ.
- Preview images and selection archives change on every save and mean nothing.
- Saved from the Numbers release `src/pybers/protos/README.md` records, or a later one pybers
  reads, which the catalog row then names.

## Catalog

| Document | Origin | The one change | Finding |
| --- | --- | --- | --- |
| `01-text-plain` | `00-baseline` | a plain string, which creates no archives | [text](../../docs/findings/findings-04-text.md) |
| `02-text-rich` | `00-baseline` | four differently formatted runs in one cell | [text](../../docs/findings/findings-04-text.md) |
| `03-text-multiline` | `00-baseline` | two paragraphs in one cell | [text](../../docs/findings/findings-04-text.md) |
| `04-text-monospace` | `00-baseline` | a font change over a whole cell | [text](../../docs/findings/findings-04-text.md) |
| `05-opentype` | `00-baseline` | ten character styles carrying OpenType features | [text](../../docs/findings/findings-04-text.md) |
| `06-strikethrough` | `00-baseline` | strikethrough over a whole cell | [text](../../docs/findings/findings-04-text.md) |
| `07-text-superscript` | `00-baseline` | synthetic superscript beside the real OpenType feature | [text](../../docs/findings/findings-04-text.md) |
| `08-text-para-backgrounds` | `00-baseline` | a text background at paragraph and at character scope | [text](../../docs/findings/findings-04-text.md) |
| `09-text-capitalization` | `00-baseline` | all caps | [text](../../docs/findings/findings-04-text.md) |
| `10-text-ligatures` | `00-baseline` | ligatures off on a paragraph, overridden on some letters | [text](../../docs/findings/findings-04-text.md) |
| `11-value-types-noformats` | `00-baseline` | one cell of every value type, labeled | [values](../../docs/findings/findings-01-values.md) |
| `12-number-currency` | `00-baseline` | nine currency formats beside a plain number | [values](../../docs/findings/findings-01-values.md) |
| `13-number-percent` | `00-baseline` | percent formats | [values](../../docs/findings/findings-01-values.md) |
| `14-number-date` | `00-baseline` | date and time formats | [values](../../docs/findings/findings-01-values.md) |
| `15-number-duration-formats` | `00-baseline` | one duration in every duration format | [values](../../docs/findings/findings-01-values.md) |
| `16-number-scientific-numeralsystems` | `00-baseline` | scientific notation and numeral systems | [values](../../docs/findings/findings-01-values.md) |
| `17-number-custom` | `00-baseline` | a custom format with positive, negative and zero forms | [values](../../docs/findings/findings-01-values.md) |
| `18-formula-literals` | `00-baseline` | formulas computed from literals only | [formulas](../../docs/findings/findings-02-formulas.md) |
| `19-formula-dragged` | `00-baseline` | relative, locked and mixed references, dragged down a row | [formulas](../../docs/findings/findings-02-formulas.md) |
| `20-formula-shapes` | `00-baseline` | ranges, nesting, whole columns, and references across tables and sheets | [formulas](../../docs/findings/findings-02-formulas.md) |
| `21-formula-errors` | `00-baseline` | broken references, an unknown function, and circularity | [formulas](../../docs/findings/findings-02-formulas.md) |
| `22-merge-2x2` | `00-baseline` | five merges, two over content, read by formulas | [structure](../../docs/findings/findings-03-structure.md) |
| `22b-merge-2x2-unmerged` | `22-merge-2x2` | every merge removed | [structure](../../docs/findings/findings-03-structure.md) |
| `23-row-inserted` | `22-merge-2x2` | rows inserted around the merged row | [structure](../../docs/findings/findings-03-structure.md) |
| `24-column-inserted` | `22-merge-2x2` | columns inserted through the merges | [structure](../../docs/findings/findings-03-structure.md) |
| `25-multi-tables` | `00-baseline` | more tables on one sheet | [structure](../../docs/findings/findings-03-structure.md) |
| `26-multi-sheets` | `00-baseline` | three sheets, with a tab color and a background | [structure](../../docs/findings/findings-03-structure.md) |
| `28-style-fills` | `00-baseline` | ten fills, including three image fills of `tile-pattern.png` | [styles](../../docs/findings/findings-06-styles.md) |
| `29-style-border` | `00-baseline` | cell borders, a table outline, gridlines and banding | [styles](../../docs/findings/findings-06-styles.md) |
| `30-style-align` | `00-baseline` | horizontal and vertical alignment and wrap | [styles](../../docs/findings/findings-06-styles.md) |
| `31-style-inset-2pt` | `00-baseline` | cell insets and paragraph indents | [styles](../../docs/findings/findings-06-styles.md) |
| `32-named-styles` | `00-baseline` | a named style applied, and formatting over it | [styles](../../docs/findings/findings-06-styles.md) |
| `33-textbox` | `00-baseline` | text boxes nudged, flipped and rotated | [drawables](../../docs/findings/findings-07-drawables.md) |
| `34-shape` | `00-baseline` | nine shape kinds sharing styles | [drawables](../../docs/findings/findings-07-drawables.md) |
| `34b-shape-opacity-changed` | `34-shape` | the shape already at 72% opacity set to 30% through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35-image` | `00-baseline` | `orientation-test.png` and `tile-pattern.png` in thirteen placements | [drawables](../../docs/findings/findings-07-drawables.md) |
| `36-unicode-text` | `00-baseline` | accented, CJK, astral, emoji and right-to-left text | [text](../../docs/findings/findings-04-text.md) |
| `37-text-baselineshift` | `00-baseline` | baseline shift, and line spacing modes | [text](../../docs/findings/findings-04-text.md) |
| `38-text-outline-shadow` | `00-baseline` | text outlines in every dash and brush, and shadows | [text](../../docs/findings/findings-04-text.md) |
| `39-text-tabs-indents` | `00-baseline` | tab stops and indents on a cell and on a paragraph | [text](../../docs/findings/findings-04-text.md) |
| `40-table-bands` | `00-baseline` | header, footer and frozen bands, set and unset | [structure](../../docs/findings/findings-03-structure.md) |
| `41-table-geometry` | `00-baseline` | tables resized, moved, and a row and a column hidden | [structure](../../docs/findings/findings-03-structure.md) |
| `41b-table-height-shrunk` | `41-table-geometry` | `Table 1-1-1-1`'s height, rows of 12, 12, 24, 12 and 12 points, set to 20 points through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `41c-table-width-shrunk` | `41-table-geometry` | `Table 1`'s width, one 216 point column, set to 5 points through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `42-table-titles-captions` | `00-baseline` | table titles and captions | [structure](../../docs/findings/findings-03-structure.md) |
| `43-stroke-dashes` | `00-baseline` | every dash preset at 1pt and 5pt | [drawables](../../docs/findings/findings-07-drawables.md) |
| `44-line-ends` | `00-baseline` | connectors attached to shapes | [drawables](../../docs/findings/findings-07-drawables.md) |
| `46-formula-rare-functions` | `27-big-table` | rare functions typed over labels rewritten by a script | [formula text](../../docs/findings/findings-08-formula-text.md) |
| `49-sheet-inserted` | `48-table-inserted` | a sheet inserted | [creation](../../docs/findings/findings-10-creation.md) |
| `50-table-inserted-beside` | `48-table-inserted` | a table inserted beside the existing one | [creation](../../docs/findings/findings-10-creation.md) |
| `51-table-pasted-name-clash` | `48-table-inserted` | the table copied and pasted | [creation](../../docs/findings/findings-10-creation.md) |
| `54-format-star-rating` | `00-baseline` | a star-rating control and a label | [values](../../docs/findings/findings-01-values.md) |
| `54b-format-star-rating-released` | `54-format-star-rating` | the control's format set to Text, and the label retyped | [values](../../docs/findings/findings-01-values.md) |
| `54c-format-star-rating-cleared` | `54-format-star-rating` | Clear All on `A1:A2` | [values](../../docs/findings/findings-01-values.md) |
| `55-table-inserted-formula` | `48-table-inserted` | `2` in `A1` and `=A1*3` in `B1` | [creation](../../docs/findings/findings-10-creation.md) |
| `56-structure-base` | `00-baseline` | labeled formulas, five merges, a second table reading the first, built by a script, then row 9 and column H hidden by hand | [structure](../../docs/findings/findings-03-structure.md) |
| `56b-row-inserted` | `56-structure-base` | Add Row Above row 3 through AppleScript, which Numbers widened to two rows over the merge `C2:D3` | [structure](../../docs/findings/findings-03-structure.md) |
| `56c-row-deleted` | `56-structure-base` | Delete Row 3 through AppleScript, widened to rows 2 and 3 | [structure](../../docs/findings/findings-03-structure.md) |
| `56d-column-inserted` | `56-structure-base` | Add Column Before column E through AppleScript, widened to five columns over the merges | [structure](../../docs/findings/findings-03-structure.md) |
| `56e-column-deleted` | `56-structure-base` | Delete Column E through AppleScript, widened to columns C to G | [structure](../../docs/findings/findings-03-structure.md) |
| `56f-row-inserted-in-merge` | `56-structure-base` | `A3` selected alone, then Add Row Above, cutting through `C2:D3` | [structure](../../docs/findings/findings-03-structure.md) |
| `56g-row-deleted-in-merge` | `56-structure-base` | `A3` selected alone, then Delete Row, cutting through `C2:D3` | [structure](../../docs/findings/findings-03-structure.md) |
| `56h-row-8-deleted` | `56-structure-base` | Delete Row 8 through AppleScript, which breaks the locked `$A$8` and the unlocked `A8` | [structure](../../docs/findings/findings-03-structure.md) |
| `56i-table-widened` | `56-structure-base` | `Table 1`'s width set to 600 points through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `56j-table-heightened` | `56-structure-base` | `Table 1`'s height set to 400 points through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `56k-table-height-shrunk` | `56-structure-base` | `Table 1`'s height set to 40 points through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `27b-rows-inserted-into-a-new-tile` | `27-big-table` | 60 rows added above row 100 through AppleScript, which pushes the last rows into a ninth tile | [structure](../../docs/findings/findings-03-structure.md) |
| `27c-rows-deleted-emptying-a-tile` | `27-big-table` | rows 1 to 300 deleted through AppleScript, which leaves the last tile empty | [structure](../../docs/findings/findings-03-structure.md) |
| `57-structure-rejections-base` | `00-baseline` | six tables, one per kind of state a structural edit has to carry: borders, conditional highlighting, bands, volatile formulas and spills, and merges to cut. Built by a script, then the borders and the highlighting added by hand | [structure](../../docs/findings/findings-03-structure.md) |
| `57-borders-*` | `57-structure-rejections-base` | a row and a column added and removed in `Borders`, which carries a border on every edge | [structure](../../docs/findings/findings-03-structure.md) |
| `57-conditions-*` | `57-structure-rejections-base` | the same four edits in `Conditions`, whose second rule reads `$C$1`, the cell the column deletion takes | [structure](../../docs/findings/findings-03-structure.md) |
| `57-bands-*` | `57-structure-rejections-base` | six edits in `Bands`, inside and beside its two header rows, its header column and its footer | [structure](../../docs/findings/findings-03-structure.md) |
| `57-engine-*` | `57-structure-rejections-base` | four edits in `Engine`, which holds `NOW()`, `RAND()` and two spills | [structure](../../docs/findings/findings-03-structure.md) |
| `57-anchors-*`, `57-collapse-*` | `57-structure-rejections-base` | a merge losing its anchor's line, and one left a single cell, each from a single selected cell so Numbers does not widen the selection | [structure](../../docs/findings/findings-03-structure.md) |
| `58-buckets-base` | `27-big-table` | the row count set to 100,000 through AppleScript and values written at twelve rows either side of 65,536, giving sixteen row-header buckets and a sparse run of tiles | [structure](../../docs/findings/findings-03-structure.md) |
| `58-buckets-row-inserted` | `58-buckets-base` | a row added above row 1, which carries row 65,536 into the second bucket | [structure](../../docs/findings/findings-03-structure.md) |
| `58-buckets-row-deleted` | `58-buckets-base` | row 1 deleted, which carries row 65,537 back into the first bucket | [structure](../../docs/findings/findings-03-structure.md) |
| `58-buckets-at-limit` | `27-big-table` | the row count set to 65,536, the most one bucket holds. Numbers marks the tile wide and leaves its rows narrow | [structure](../../docs/findings/findings-03-structure.md) |
| `58-buckets-created` | `58-buckets-at-limit` | a row added above row 1, which leaves 65,537 rows in the one bucket where setting the count would have made sixteen | [structure](../../docs/findings/findings-03-structure.md) |
| `59-conditions-relative-base` | `00-baseline` | column A rising, B falling and C constant, built by a script, then three highlighting rules added by hand: A reading `B1` unlocked, B reading `$C1`, and D reading the whole column A | [structure](../../docs/findings/findings-03-structure.md) |
| `59-conditions-relative-*` | `59-conditions-relative-base` | a row added and removed, a column added before B, and columns A, B and C each removed, which moves or breaks each rule in turn | [structure](../../docs/findings/findings-03-structure.md) |
| `60-move-base` | `00-baseline` | the block `B2:D5` holding a merge and formulas pointing inside it, out of it, locked, mixed and across tables, with formulas outside pointing into it, partly over it and at the two destinations. Built by a script | [structure](../../docs/findings/findings-03-structure.md) |
| `60b-move-cut-pasted` | `60-move-base` | `B2:D5` cut, then pasted at `F8` | [structure](../../docs/findings/findings-03-structure.md) |
| `60c-move-dragged` | `60-move-base` | `B2:D5` dragged so its top-left lands on `F8` | [structure](../../docs/findings/findings-03-structure.md) |
| `60d-move-overlapping` | `60-move-base` | `B2:D5` dragged down one row, onto itself | [structure](../../docs/findings/findings-03-structure.md) |
| `60e-move-overwrite` | `60-move-base` | `B2:D5` dragged one column right, over the formulas in `E2:E5` | [structure](../../docs/findings/findings-03-structure.md) |
| `61-move-styles-base` | `00-baseline` | twelve numbers in `B2:D5`, built by a script, then a fill on `B2`, bold on `D2`, a border on every edge of `C3` and highlighting on `C2` reading `B2` added by hand | [structure](../../docs/findings/findings-03-structure.md) |
| `61b-move-styles-cut-pasted`, `61c-move-styles-dragged` | `61-move-styles-base` | `B2:D5` moved to `F8`, by cut and paste and by dragging | [structure](../../docs/findings/findings-03-structure.md) |
| `62-move-rules-base` | `00-baseline` | `A1`, `E2` and twelve numbers in `B2:D5`, built by a script, then highlighting on `C2` reading `A1` and on `E2` reading `C2` added by hand | [structure](../../docs/findings/findings-03-structure.md) |
| `62b-move-rules-dragged` | `62-move-rules-base` | `B2:D5` dragged so its top-left lands on `F8` | [structure](../../docs/findings/findings-03-structure.md) |
| `72b-date-time-zones-region` | `72-date-time-zones` | the document's language and region set to English (Italy), saved by Numbers 15.4 | [values](../../docs/findings/findings-01-values.md) |
| `73-values-typed-over-controls` | `11-value-types-noformats` | a date, a duration and TRUE typed into plain cells, and a value outside each control typed into it, saved by Numbers 15.4 from its recipe | [values](../../docs/findings/findings-01-values.md) |
| `74-number-negatives` | `00-baseline` | each negative style on a number, the thousands separator, and the red styles on a currency and a percentage, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `75-fraction-accuracy` | `00-baseline` | 1.3141 in every fraction accuracy, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `76-custom-number-scales` | `00-baseline` | a custom format for every scale, a suffix and a prefix, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `77-duration-units` | `00-baseline` | one duration in days only and in seconds only, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `78-custom-number-digits` | `00-baseline` | a custom format for each option of the Integer and Decimal tokens, and for every fraction accuracy, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `79-date-time-formats` | `00-baseline` | one moment under every Date item and every Time item, and two joined, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `80-numeral-systems` | `00-baseline` | bases from 2 to 36, places, and both ways of writing a negative, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `81-control-formats` | `00-baseline` | a slider and a stepper over custom ranges in each format they offer, a pop-up menu that starts blank, a star rating and a checkbox, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `82-currencies` | `00-baseline` | one amount in currencies whose customary decimals differ, a negative in accounting style and one in red parentheses, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `84-custom-date-tokens` | `00-baseline` | a custom Date & Time format for every style of each date token, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `85-custom-time-tokens` | `00-baseline` | a custom Date & Time format for every style of each time token, and one joining tokens with text, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `86-custom-text-and-currency` | `00-baseline` | custom Text formats with a suffix and a prefix, and custom number formats holding the Currency token, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `87-custom-number-rules` | `00-baseline` | a custom number format for every rule condition, and one with two rules, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `88-formula-currency-results` | `00-baseline` | a euro and a dollar amount, and formulas over them and the currency functions, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `89-currency-formats` | `00-baseline` | one amount under each currency format `12-number-currency` covers, labeled with what was typed and chosen, and an empty column, saved by Numbers 15.4 from its recipe | [formats](../../docs/findings/findings-11-formats.md) |
| `90-values-for-booleans` | `00-baseline` | two numbers, a checked checkbox, a star rating and an empty cell, each labeled, for `11-booleans-written-by-pybers`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `90b-values-for-dates` | `00-baseline` | two numbers, a date and an empty cell, each labeled, for `11-dates-written-by-pybers`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `90c-values-for-durations` | `00-baseline` | a number, a duration and an empty cell, each labeled, for `11-durations-written-by-pybers`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `90d-values-for-literal-text` | `00-baseline` | two numbers and an empty cell, each labeled, for `11-text-literal-written`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `90e-values-for-text-and-retyping` | `00-baseline` | two numbers, a star rating, text and an empty cell, each labeled, for `11-text-written-and-retyped`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `90f-number-for-an-edit` | `00-baseline` | one labeled number, for `11-value-types-noformats-A1-edited`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `91-controls-for-values` | `00-baseline` | one cell under each control, each labeled, for `11-controls-written-by-pybers`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `92-values-for-currency` | `00-baseline` | a number, dollars, accounting-style dollars and an empty cell, each labeled, for `12-currency-written-by-pybers`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `93-formulas-for-attaching` | `00-baseline` | a formula, text and a second formula, each labeled, for `18-formula-attached-and-detached`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `93b-empty-for-a-formula` | `00-baseline` | one labeled empty cell, for `18-formula-created-in-empty-cell`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `93c-formula-for-a-literal-change` | `00-baseline` | one labeled formula, for `18-formula-literals-A1-changed`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `93d-formulas-for-a-merge` | `00-baseline` | two labeled formulas side by side, for `18-merged-over-a-formula`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `94-values-for-a-named-fill` | `00-baseline` | a labeled sum over three numbers beside three labeled empty cells, for `20-cells-filled-named-by-pybers`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `94b-values-for-a-relative-fill` | `00-baseline` | the same, with numbers under each empty cell, for `20-cells-filled-relative-by-pybers`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `94c-references-for-a-retarget` | `00-baseline` | references into its own table, a second table and a second sheet, beside eight labeled empty cells and the numbers they read, for `20-formula-retargeted`, saved by Numbers 15.4 from its recipe | [goldens](../golden/README.md) |
| `95-region-base` | `00-baseline` | a number, two currencies, a date, a percentage and six formulas whose text or result depends on the region, each labeled with what it was input as, under `en_US`, saved by Numbers Creator Studio 15.4 from its recipe | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `95b-region-de-de` | `95-region-base` | Language & Region set to German, Germany, saved by Numbers Creator Studio 15.4 | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `95c-region-en-gb` | `95-region-base` | Language & Region set to System – English, United Kingdom, saved by Numbers Creator Studio 15.4 | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `95d-region-language-english` | `95-region-base` | Language & Region set to English, United States, saved by Numbers Creator Studio 15.4 | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `95e-region-ja-jp` | `95-region-base` | Language & Region set to Japanese, Japan, saved by Numbers Creator Studio 15.4 | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `95f-region-en-za` | `95-region-base` | Language & Region set to System – English, South Africa, saved by Numbers Creator Studio 15.4 | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `95g-region-pt-br` | `95-region-base` | Language & Region set to Portuguese, Brazil, saved by Numbers Creator Studio 15.4 | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `95h-region-en-au` | `95-region-base` | Language & Region set to System – English, Australia, saved by Numbers Creator Studio 15.4 | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `95i-region-en-in` | `95-region-base` | Language & Region set to System – English, India, saved by Numbers Creator Studio 15.4 | [language and region](../../docs/findings/findings-12-language-and-region.md) |
| `96-sheet-without-table` | `00-baseline` | its one table deleted, leaving one sheet holding no table, saved by Numbers Creator Studio 15.4 from its recipe | [creation](../../docs/findings/findings-10-creation.md) |
| `97-color-panel-base` | `00-baseline` | eleven columns, ten labeled with the color panel slider a fill awaits and one `empty`, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `97b-color-panel-sliders` | `97-color-panel-base` | each row 1 cell filled by hand with the color its label specifies, through the Gray Scale, RGB, CMYK and HSB sliders, saved by Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `98-cell-box-base` | `00-baseline` | ten columns holding `1`, each labeled with the box or text styling it awaits, and one `empty`, saved by Numbers Creator Studio 15.4 from its recipe | [cell records](../../docs/findings/findings-09-cell-records.md) |
| `98b-cell-box-styles` | `98-cell-box-base` | each row 1 cell styled by hand as its label specifies: fill, vertical alignment, wrap, inset, horizontal alignment, bold and conditional highlighting, saved by Numbers Creator Studio 15.4 | [cell records](../../docs/findings/findings-09-cell-records.md) |
| `98c-cell-box-regions` | `98-cell-box-base` | row 1 made a header row and the table cut to five columns, A1 left at the header's own style, B1 given No Fill, C1 an inset of 6pt set back to 4pt, and D1 Wrap Text in Cell cleared and checked again, saved by Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `99-cell-fill-in-a-created-table` | `00-created-cell-fills-colored-by-pybers`, the golden, so Numbers saves a table pybers created | A1 filled by hand with the RGB sliders, sRGB IEC61966-2.1, 255 128 0, as its label states, saved by Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `99b-created-document-saved-unedited` | `00-created-tables-added-by-pybers`, the golden, so Numbers saves a document pybers created | opened and saved with no edit, saved by Numbers Creator Studio 15.4 from its recipe, remade 2026-12-16 from the golden regenerated for PYB-271, its drawable presets stating a look and its `pybers-label` listed | [creation](../../docs/findings/findings-10-creation.md) |
| `99c-cell-fill-in-a-created-table` | `pybers.create("en_US")` with a table `Fills` holding 1 at A1, unfilled and labeled with the color it awaits, its table naming the theme's root cell style | A1 filled by hand with the RGB sliders, sRGB IEC61966-2.1, 46 139 87, as its label states, saved by Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `100-lines-base` | `00-baseline` | `Table 1` holding six entries labeled with the cell border each awaits and one `empty`, three `Positions` tables holding one 2×2 block per Border button, and eleven tables each labeled with the gridline or Table Outline control it awaits, saved by Numbers Creator Studio 15.4 from its recipe, then 1 header row, 1 header column and 1 footer row set by hand on those eleven | [styles](../../docs/findings/findings-06-styles.md) |
| `100b-lines` | `100-lines-base` | each entry, block and table changed by hand as its label specifies, saved by Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `101-outline-base` | `00-baseline` | three tables, each labeled with the Table Outline change it awaits, saved by Numbers Creator Studio 15.4 from its recipe, then 1 header row, 1 header column and 1 footer row set by hand on each | [styles](../../docs/findings/findings-06-styles.md) |
| `101b-outline` | `101-outline-base` | each table's outline set by hand as its label specifies: solid at 2 pt, then None, then Default Table Style, saved by Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `102-bands-base` | `00-baseline` | `Table 1` of 2 header rows, 2 header columns, 5 body rows and 1 footer row, its columns holding no fill, a stated No Fill, a color, a color then No Fill and a gradient as each label specifies, and a table with no headers, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `102b-bands-on` | `102-bands-base` | Alternating Row Color turned on in both tables, its color as offered, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `103-bands-one-header-base` | `00-baseline` | a table of 1 header row and 5 body rows, labeled, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `103b-bands-one-header-on` | `103-bands-one-header-base` | Alternating Row Color turned on, its color as offered, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `104-bands-merged-base` | `00-baseline` | a table of 1 header row and 6 body rows, B2:B3, C3:C4, D4:D6 and E5:F5 merged as each label specifies, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `104b-bands-merged-on` | `104-bands-merged-base` | Alternating Row Color turned on, its color as offered, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `103c-bands-translucent` | `103b-bands-one-header-on` | the Alternating Row Color set by hand with the RGB sliders, sRGB IEC61966-2.1, Hex Color FF3B30 at Opacity 50%, saved by Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `105-named-styles-base` | `00-baseline` | headers removed, Body applied to A1, `Fixture Para` and `Unused Para` created from Body with Bold, `Fixture Char` and `Unused Char` created from Italic text, both unused ones then left unapplied, by hand in Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `105b-rename-theme-para` | `105-named-styles-base` | Body renamed `Body Renamed`, by hand | [styles](../../docs/findings/findings-06-styles.md) |
| `105c-rename-user-para` | `105-named-styles-base` | `Fixture Para` renamed `Fixture Para Renamed`, by hand | [styles](../../docs/findings/findings-06-styles.md) |
| `105d-rename-user-char` | `105-named-styles-base` | `Fixture Char` renamed `Fixture Char Renamed`, by hand | [styles](../../docs/findings/findings-06-styles.md) |
| `105e-delete-unused-para` | `105-named-styles-base` | `Unused Para` deleted, by hand, with no prompt | [styles](../../docs/findings/findings-06-styles.md) |
| `105f-delete-unused-char` | `105-named-styles-base` | `Unused Char` deleted, by hand, with no prompt | [styles](../../docs/findings/findings-06-styles.md) |
| `105g-delete-used-para` | `105-named-styles-base` | `Fixture Para` deleted, by hand, Body chosen as its replacement | [styles](../../docs/findings/findings-06-styles.md) |
| `105h-delete-used-char` | `105-named-styles-base` | `Fixture Char` deleted, by hand, Gray chosen as its replacement | [styles](../../docs/findings/findings-06-styles.md) |
| `105i-delete-used-para-with-override` | `105-named-styles-base` | B1, in `Fixture Para`, made red, then `Fixture Para` deleted with Body chosen as its replacement, by hand in Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `105j-style-name-case` | `105-named-styles-base` | A1 made bold and saved as a new paragraph style named `body` beside `Body`, by hand in Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `106b-created-character-style-added` | `pybers.create("en_US")` with a table of 2 rows and 2 columns, A1 holding Lorem ipsum dolor sit amet and its label wrapped beneath | `dolor` made Italic and saved as the character style `Fixture Char`, by hand in Numbers Creator Studio 15.4 | [styles](../../docs/findings/findings-06-styles.md) |
| `107-font-bold-italic` | `00-baseline` | Lorem ipsum in ten fonts, each made italic or bold through Format > Font or set to an italic font directly, headers removed, saved by Numbers Creator Studio 15.4 from its recipe and exported as a PDF | [text](../../docs/findings/findings-04-text.md) |
| `108-font-optical-width-variable` | `00-baseline` | Lorem ipsum in Adobe Jenson Pro's optical sizes at one weight, Avenir Next Condensed and three of SF Pro's named instances, headers removed, saved by Numbers Creator Studio 15.4 from its recipe | [text](../../docs/findings/findings-04-text.md) |
| `109-missing-font-replaced` | `00-created-style-missing-font-by-pybers`, the golden | `PybersMissing-Regular` replaced with Avenir Next Regular through the missing-font banner's Replace Fonts, then saved, by hand in Numbers Creator Studio 15.4 | [text](../../docs/findings/findings-04-text.md) |
| `110-font-bold-threshold` | `00-baseline` | Lorem ipsum in SF Pro Condensed Medium, SF Compact Medium and New York Semibold, each weighing between 511 and 589, headers removed, saved by Numbers Creator Studio 15.4 from its recipe | [text](../../docs/findings/findings-04-text.md) |
| `111-cell-paragraph-style-base` | `00-baseline` | Lorem ipsum in A1 to I1, each labeled beneath with the paragraph styling `111b` gives it, and J1 left empty, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `111b-cell-paragraph-style-applied` | `111-cell-paragraph-style-base` | each row 1 cell styled as its label specifies, in its order: Heading, Bold, text color and right alignment, Body, and Heading or Body applied over them, saved by Numbers Creator Studio 15.4 from its recipe | [styles](../../docs/findings/findings-06-styles.md) |
| `112-font-variant-base` | `00-baseline` | `Lorem (ipsum) 1/2 0123456789 office—fluffy` in FiraSans-Regular in A1 to J1, each labeled beneath with the Typography panel or Ligatures choice `112b` makes, headers removed and K2 labeled empty, saved by Numbers Creator Studio 15.4 from its recipe | [text](../../docs/findings/findings-04-text.md) |
| `112b-font-variant-typography` | `112-font-variant-base` | each row 1 cell given the choices its label specifies in the Typography panel Fira Sans Regular offers and the Ligatures menu, by hand in Numbers Creator Studio 15.4 | [text](../../docs/findings/findings-04-text.md) |
| `113-text-capitalization-base` | `00-baseline` | English with minor words in A1 to C1, each labeled beneath with the Capitalization choice `113b` makes, headers removed and D2 labeled empty, saved by Numbers Creator Studio 15.4 from its recipe | [text](../../docs/findings/findings-04-text.md) |
| `113b-text-capitalization` | `113-text-capitalization-base` | each row 1 cell's text selected and given the Capitalization its label specifies in the Text tab's Advanced Options, by hand in Numbers Creator Studio 15.4 | [text](../../docs/findings/findings-04-text.md) |
| `114-initial-and-lists-probe` | none, written by pybers from `114-initial-and-lists-probe.py` beside it, which states the three nones by archive field name since pybers declines to write them | a named style stating Fira Sans, red, double spacing and oldstyle numerals, and over it variations stating the font, text color and line height as none, small capitals, and All Caps with and without capital forms, each labeled beneath; what Numbers Creator Studio 15.4 drew was observed on screen by the maintainer | [text](../../docs/findings/findings-04-text.md) |
| `114b-initial-and-lists-saved` | `114-initial-and-lists-probe` | opened and saved unedited by Numbers Creator Studio 15.4, which rewrote the font stated as none as Helvetica, the text color stated as none as `#00000000` and removed the line height stated as none | [text](../../docs/findings/findings-04-text.md) |
| `115-ligature-pairs-under-default` | none, written by pybers from `115-ligature-pairs-under-default.py` beside it, which states the ligature pairs by archive field name | a table each for Fira Sans, Skolar Sans and Junicode, every cell holding `loft office fjord fluffy act fast check` under Use Default with no pairs, rare on, common off and rare on, common off and historical on, and under Use None with historical on; what Numbers Creator Studio 15.4 drew was observed on screen by the maintainer | [text](../../docs/findings/findings-04-text.md) |
| `116-seravek-probe` | none, written by pybers from `116-seravek-probe.py` beside it | `pybers-base`, `pybers-prose` and `pybers-heading` in Seravek and the character styles `pybers-all-caps` and `pybers-small-caps`, over twelve cases of numeral sets, ligatures, All Caps with capital forms, text typed in capitals, all small capitals and small capitals, each labeled beneath; what Numbers Creator Studio 15.4 drew was observed on screen by the maintainer | [text](../../docs/findings/findings-04-text.md) |
| `116b-seravek-probe-saved` | `116-seravek-probe` | opened and saved unedited by Numbers Creator Studio 15.4, which kept every style naming Seravek and every feature it stated | [text](../../docs/findings/findings-04-text.md) |
| `119-feature-font-lacks-probe` | none, written by pybers from `119-feature-font-lacks-probe.py` beside it | eleven cells of Lorem ipsum, digits, a fraction and two ordinals, each in one font with one feature stated: small capitals in Avenir Next, Georgia, Baskerville and Helvetica Neue, lining numerals in Georgia, oldstyle numerals in Helvetica Neue, superiors and diagonal fractions in Avenir Next and Arial, and stylistic set 3 in Arial, each labeled with whether its font carries the feature | [text](../../docs/findings/findings-04-text.md) |
| `119b-feature-font-lacks-saved` | `119-feature-font-lacks-probe` | opened and saved unedited by Numbers Creator Studio 15.4 from its recipe, which kept every feature stated and exported the PDF that shows what it drew | [text](../../docs/findings/findings-04-text.md) |
| `120-text-tracking` | `00-baseline` | fifteen cells of ten `n` glyphs in Menlo or Helvetica, written by recipe, then each given by hand the size, Character Spacing, Baseline on all or part of its text, or fixed line height its label names, and exported as a PDF that showed the spacing is a fraction of the font size | [text](../../docs/findings/findings-04-text.md) |
| `117-rich-text-base` | `00-baseline` | twelve cells of Lorem ipsum containing the emoji `😀`, three typed with paragraph breaks and a line break, each labeled with the styling it waits for, made by recipe | [text](../../docs/findings/findings-04-text.md) |
| `117b-rich-text-styled` | `117-rich-text-base` | cells A1 to F1, K1 and L1 styled from the menus as each label describes, each selection made by `textSelect` and checked by copying it | [text](../../docs/findings/findings-04-text.md) |
| `117c-rich-text-styles-chosen` | `117-rich-text-base` | cells G1 to J1 styled as each label describes, each style chosen from the Text tab while the cell is being edited | [text](../../docs/findings/findings-04-text.md) |
| `118-rich-text-collapse-base` | `00-baseline` | seven cells of Lorem ipsum containing the emoji `😀`, three typed with paragraph breaks, each labeled with styling that leaves its text uniform again, made by recipe | [text](../../docs/findings/findings-04-text.md) |
| `118b-rich-text-collapsed` | `118-rich-text-collapse-base` | each cell styled as its label describes, leaving its text uniform in a different way | [text](../../docs/findings/findings-04-text.md) |
| `121-drawables-base` | `00-baseline` | `Table 1` grown to 2 rows and 3 columns of 98 points, then six 120 by 80 point shapes, A, B and C overlapping in a stack from back to front, D and E apart and F overlapping the table, each holding text saying where it was input, made by recipe in Numbers Creator Studio 15.4 | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121b-drawables-sent-backward` | `121-drawables-base` | C selected and Arrange, Send Backward chosen once, by hand in Numbers Creator Studio 15.4 | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121c-drawables-brought-forward` | `121-drawables-base` | A selected and Arrange, Bring Forward chosen once, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121d-drawables-sent-to-back` | `121-drawables-base` | E selected and Arrange, Send to Back chosen, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121e-drawables-brought-to-front` | `121-drawables-base` | A selected and Arrange, Bring to Front chosen, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121f-drawables-grouped` | `121-drawables-base` | B, C and D selected and Arrange, Group chosen, by hand, after observing that Group is disabled with `Table 1` and F selected | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121g-drawables-group-reordered` | `121-drawables-base` | B, C and D grouped, then C selected inside the group and Arrange, Send Backward chosen once, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121h-drawables-group-rotated` | `121-drawables-base` | B, C and D grouped, then the group's Angle set to 30 degrees in the Arrange tab, its Width, Height, X and Y read before and after, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121i-drawables-group-flipped` | `121-drawables-base` | B, C and D grouped, then Arrange, Flip Horizontally chosen, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121j-drawables-group-resized` | `121-drawables-base` | B, C and D grouped, then the group's Width set from 5 to 10 inches in the Arrange tab with Constrain proportions off, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121k-drawables-group-locked` | `121-drawables-base` | B, C and D grouped, then Arrange, Lock chosen, and selecting, moving, editing and deleting the group and its members tried and undone, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121p-drawables-grouped-apart` | `121-drawables-base` | A and E, with B, C and D between them in the order, selected and Arrange, Group chosen, by hand in Numbers Creator Studio 15.4 | [drawables](../../docs/findings/findings-07-drawables.md) |
| `122-shapes-inserted` | `00-baseline` | each of the twelve shapes Insert, Shape offers inserted once in its order and moved onto a grid of four columns, made by recipe in Numbers Creator Studio 15.4 | [drawables](../../docs/findings/findings-07-drawables.md) |
| `122b-shapes-edited` | `122-shapes-inserted` | the rounded rectangle's corner radius dragged to 0, the arrow's shaft thickened, both tails moved, the polygon set to 8 sides and the star to 7 points, then the toolbar palette's parallelogram and capsule inserted in that order, by hand in Numbers Creator Studio 15.4 | [drawables](../../docs/findings/findings-07-drawables.md) |
| `122c-shapes-resized` | `122-shapes-inserted` | each shape set to 150 by 60 points, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `123-lines-inserted` | `00-baseline` | each of the six lines Insert, Line offers inserted once in its order and moved onto a grid of four columns, made by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `124-images-described` | `00-baseline` | `orientation-test.png` and `tile-pattern.png` inserted and placed apart, the first given the description `Orientation test, described by recipe` through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `124b-image-faded` | `124-images-described` | the first image set to 40% opacity through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `125-text-boxes-inserted` | `00-baseline` | three text boxes: one sized to its text at 300, 40, one 160 points wide at 300, 120, both through Numbers' scripting, and one from Insert, Text, left empty, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `126-drawables-in-a-created-document` | `00-created-tables-added-by-pybers`, the golden, so Numbers inserts into a document pybers created | a text box through scripting, then a text box, an oval and a line from the Insert menu, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `34c-shape-deleted` | `34-shape` | the shape at 72% opacity deleted, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35b-image-sharing-data-deleted` | `35-image` | one of the twelve images sharing one file deleted, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35c-image-alone-deleted` | `35-image` | the only image using the tile pattern deleted, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35d-cropped-image-rotated` | `35-image` | a cropped image rotated 30 degrees, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35e-cropped-image-resized` | `35-image` | a cropped image's width set to 400 points, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35f-image-cropped` | `35-image` | the image at the sheet's corner, unmasked, cropped by hand in Edit Mask, its right and bottom edges dragged in | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35g-image-uncropped` | `35-image` | the image cropped at its corner given Reset Mask by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35h-image-masked-oval` | `35-image` | the image at the sheet's corner masked by hand with Mask with Shape, Oval | [drawables](../../docs/findings/findings-07-drawables.md) |
| `35i-offset-crop-resized` | `35-image` | an image cropped from inside its edges, its width set to 400 points, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `44b-connected-shape-deleted` | `44-line-ends` | the shape five connection lines join deleted, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121q-drawables-group-deleted` | `121f-drawables-grouped` | the group of B, C and D deleted, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121r-drawables-group-member-deleted` | `121f-drawables-grouped` | D deleted from the group, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121s-drawables-group-left-with-one` | `121f-drawables-grouped` | D and C deleted from the group, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121t-drawables-group-emptied` | `121f-drawables-grouped` | D, C and B deleted from the group, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121u-drawables-rotated-group-member-deleted` | `121h-drawables-group-rotated` | D deleted from the group, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121v-drawables-flipped-group-member-deleted` | `121i-drawables-group-flipped` | D deleted from the group, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121w-drawables-group-member-deleted-moved` | `121f-drawables-grouped` | D deleted from the group, then X set to 10 inches and Y to 5 in Format, Arrange, by hand in Numbers Creator Studio 15.4 | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121x-drawables-group-flipped-rotated-member-deleted` | `121i-drawables-group-flipped` | the group rotated 30 degrees, then D deleted from it, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121y-drawables-rotated-member-grouped` | `121l-drawables-rotated` | D, rotated 30 degrees, and E selected and Arrange, Group chosen, by hand in Numbers Creator Studio 15.4 | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121z-drawables-rotated-shape-resized` | `121l-drawables-rotated` | D, rotated 30 degrees, set to 240 by 160 points, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `70b-chart-deleted` | `70-retirement-template-15-4` | its one chart deleted, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `70c-text-box-own-style-deleted` | `70-retirement-template-15-4` | the text box whose character style nothing else uses deleted, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `70d-chart-moved` | `70-retirement-template-15-4` | its chart moved to 100, 900, through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121l-drawables-rotated` | `121-drawables-base` | D's rotation set to 30 degrees through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121m-drawables-locked` | `121-drawables-base` | E locked through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121n-drawables-table-resized` | `121-drawables-base` | `Table 1`'s width set to 600 points through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `121o-drawables-table-dragged` | `121-drawables-base` | column A widened by its header, then `Table 1` dragged wider by its corner handle, and E's ordering tried while locked and unlocked again, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `127a-drawables-ungrouped` | `121f-drawables-grouped` | the group of B, C and D selected and Arrange, Ungroup chosen, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `127b-drawables-rotated-group-ungrouped` | `121h-drawables-group-rotated` | the group, rotated 30 degrees, selected and Arrange, Ungroup chosen, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `127c-drawables-flipped-group-ungrouped` | `121i-drawables-group-flipped` | the group, flipped horizontally, selected and Arrange, Ungroup chosen, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `127d-drawables-group-nested` | `121f-drawables-grouped` | the group of B, C and D and shape F selected and Arrange, Group chosen, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `127e-drawables-rotated-member-group-resized` | `121y-drawables-rotated-member-grouped` | the group holding D, rotated 30 degrees, and E, its width set to 288 points through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `127f-drawables-text-boxes-grouped` | `125-text-boxes-inserted` | the auto-sized text box and the 160 point wide one selected and Arrange, Group chosen, by hand | [drawables](../../docs/findings/findings-07-drawables.md) |
| `128-chart-inserted` | `00-baseline` | one chart added at 540, 40 through Numbers' scripting, by recipe, a small document holding a chart | [drawables](../../docs/findings/findings-07-drawables.md) |
| `128b-chart-deleted` | `128-chart-inserted` | the chart deleted through Numbers' scripting, by recipe | [drawables](../../docs/findings/findings-07-drawables.md) |
| `129-tracks-base` | `00-baseline` | values in rows and columns, a sum over each, nothing hidden, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `129b-row-hidden` | `129-tracks-base` | row 4 hidden from the Table menu, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `129c-column-hidden` | `129-tracks-base` | column B hidden from the Table menu, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `129d-row-and-column-shown` | `129-tracks-base` | row 4 and column B hidden, then every row and column shown again, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `129g-filter-hides-rows` | `129-tracks-base` | a filter keeping column A greater than 15, by hand | [structure](../../docs/findings/findings-03-structure.md) |
| `129h-filter-and-person-hide-a-row` | `129-tracks-base` | row 3 hidden from the Table menu, then the same filter, by hand | [structure](../../docs/findings/findings-03-structure.md) |
| `129j-row-hidden-in-a-created-table` | `00-created-tables-added-by-pybers`, the golden, so Numbers hides tracks in a table pybers created | row 2 hidden from the Table menu, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `129k-column-hidden-in-a-created-table` | `00-created-tables-added-by-pybers`, the golden, so Numbers hides tracks in a table pybers created | column B hidden from the Table menu, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `129l-row-and-column-shown-in-a-created-table` | `00-created-tables-added-by-pybers`, the golden, so Numbers hides tracks in a table pybers created | row 2 and column B hidden, then every row and column shown again, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `130-header-tracks-base` | `00-baseline` | two header rows, two header columns and two footer rows, nothing hidden, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `130b-one-header-and-footer-hidden` | `130-header-tracks-base` | header row 2, header column B and footer row 8 hidden from the Table menu, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `130c-every-header-and-footer-hidden` | `130-header-tracks-base` | every header row, header column and footer row hidden from the Table menu, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `131-pivot-source-base` | `00-baseline` | one header row naming three columns over six rows, for a pivot to group, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `131b-pivot-tracks-hidden` | `131-pivot-source-base` | a pivot of the table with its East group collapsed, and a copy of the table grouped into categories by Region with West collapsed, by hand | [structure](../../docs/findings/findings-03-structure.md) |
| `132-row-fits` | `00-baseline` | a row per type size and font, one wrapped and one empty, each at its default height, by recipe. Entries run down, since a row fits its tallest cell, with their labels in a second table | [structure](../../docs/findings/findings-03-structure.md) |
| `133-track-limits` | `00-baseline` | rows and columns set from 1 to 1,000,000 points through scripting, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `134-inset-minimums` | `31-style-inset-2pt` | columns at insets of 4, 2 and 0 pt, and their row, set to 1 point, reading `98b-cell-box-styles` and `29-style-border` beside it, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `135-track-sizes-typed` | `00-baseline` | a row height and a column width of 5 points typed in the Table tab, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `136-box-model` | `00-baseline` | a column narrowed until its text wraps, repeated in `100b-lines` and `31-style-inset-2pt` beside it, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `137-wrap-and-height` | `00-baseline` | text wrapped and unwrapped in the Text tab, before and after its row is set to 30 points, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `138-text-dimensions` | `00-created-text-dimensions-by-pybers`, the golden, so Numbers fits every case pybers can write | each row's height read, by recipe | [text](../../docs/findings/findings-04-text.md) |
| `139-cell-dimensions` | `00-created-cell-dimensions-by-pybers`, the golden, so Numbers fits every feature and kind of value | each row's height read, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `140-control-sizes` | `91-controls-for-values` | each control's cell enlarged to 30 point type in turn, its row read each time, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `141-paragraph-spaces` | `00-created-paragraph-spaces-by-pybers`, the golden, so Numbers fits spaces pybers wrote | each row's height and each text box's size read, by recipe | [text](../../docs/findings/findings-04-text.md) |
| `142-font-lines` | `00-baseline` | one line of text in each of 36 fonts at 24 points, by recipe | [text](../../docs/findings/findings-04-text.md) |
| `143-font-coverage` | `00-baseline` | a wrapped sentence at 20 points in each of 36 fonts pybers could not yet measure, by recipe | [text](../../docs/findings/findings-04-text.md) |
| `144-font-widths` | `00-baseline` | wrapped text at 8 points in 27 fonts, each height predicted first, and a sentence at 20 points in ten whose added leading was unknown, by recipe | [text](../../docs/findings/findings-04-text.md) |
| `145-line-sizes` | `00-baseline` | one line in each of eight fonts at 14 sizes from 6 to 30 points, a table a font, by recipe | [text](../../docs/findings/findings-04-text.md) |
| `146-font-sample` | `00-baseline` | a wrapped sentence at 13 points in 40 fonts drawn at random, each height predicted first, by recipe | [text](../../docs/findings/findings-04-text.md) |
| `147-mixed-paragraphs` | `00-created-mixed-paragraphs-by-pybers`, the golden, so Numbers fits paragraphs pybers styled apart | each row's height and each text box's size read, by recipe | [text](../../docs/findings/findings-04-text.md) |
| `148-trait-fonts-probe` | none, written by pybers from `148-trait-fonts-probe.py` beside it | 28 styles, one a row, each stating a bold or an italic that disagrees with the font it specifies | [text](../../docs/findings/findings-04-text.md) |
| `148b-trait-fonts-saved` | `148-trait-fonts-probe` | opened and saved unedited by its recipe, which exported the PDF that shows which font Numbers drew for each style | [text](../../docs/findings/findings-04-text.md) |
| `149-filter-stale-values-probe` | `129g-filter-hides-rows`, edited by pybers from `149-filter-stale-values-probe.py` beside it | A3 typed as 50 and A5 as 5, which the filter's hidden rows contradict, and no formula reading either | [structure](../../docs/findings/findings-03-structure.md) |
| `149b-filter-stale-values-saved` | `149-filter-stale-values-probe` | opened and saved unedited by its recipe, and Numbers showed row 3 and hid row 5 | [structure](../../docs/findings/findings-03-structure.md) |
| `150-filter-stale-formulas-probe` | `129g-filter-hides-rows`, edited by pybers from `150-filter-stale-formulas-probe.py` beside it | A3 as `=B1*25` and A5 as `=B1*1`, neither calculated | [structure](../../docs/findings/findings-03-structure.md) |
| `150b-filter-stale-formulas-saved` | `150-filter-stale-formulas-probe` | opened and saved unedited by its recipe, and Numbers calculated both, showed row 3 and hid row 5 | [structure](../../docs/findings/findings-03-structure.md) |
| `151-filter-stale-unmarked-probe` | `149-filter-stale-values-probe`, edited by pybers from `151-filter-stale-unmarked-probe.py` beside it | every mark for recalculation removed | [structure](../../docs/findings/findings-03-structure.md) |
| `151b-filter-stale-unmarked-saved` | `151-filter-stale-unmarked-probe` | opened and saved unedited by its recipe, and Numbers kept rows 1 to 3 hidden | [structure](../../docs/findings/findings-03-structure.md) |
| `152-filter-rules-probe` | none, written by pybers from `152-filter-rules-probe.py` beside it | 57 unfiltered tables, one for each filter rule Numbers offers, on a sheet for each kind of rule, the dates counted from 31 December 2026 | [structure](../../docs/findings/findings-03-structure.md) |
| `152b-filter-rules-number` | `152-filter-rules-probe` | the 14 number rules, each applied to the table named for it, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `152c-filter-rules-text` | `152-filter-rules-probe` | the 8 text rules, each applied to the table named for it, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `152d-filter-rules-date` | `152-filter-rules-probe` | the 14 date rules, each applied to the table named for it, by recipe, saved on 31 December 2026, the day its relative dates count from | [structure](../../docs/findings/findings-03-structure.md) |
| `152e-filter-rules-duration` | `152-filter-rules-probe` | the 12 duration rules, each applied to the table named for it, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `152f-filter-rules-cell` | `152-filter-rules-probe` | the 9 cell rules, each applied to the table named for it, by recipe, after rows 7 and 8 of each were made checkboxes | [structure](../../docs/findings/findings-03-structure.md) |
| `153-sort-descending` | `129-tracks-base` | the entire table sorted by column A, descending, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `153b-sort-stale-values-probe` | `153-sort-descending`, edited by pybers from `153b-sort-stale-values-probe.py` beside it | A3 typed as 5, which breaks the order the sort left | [structure](../../docs/findings/findings-03-structure.md) |
| `153c-sort-stale-values-saved` | `153b-sort-stale-values-probe` | opened and saved unedited by its recipe, and Numbers left the rows as they were | [structure](../../docs/findings/findings-03-structure.md) |
| `154-filter-variants-probe` | none, written by pybers from `154-filter-variants-probe.py` beside it | 38 unfiltered tables, each named for what its recipe filters by, the dates counted from 31 December 2026 | [structure](../../docs/findings/findings-03-structure.md) |
| `154b-filter-variants-mixed` | `154-filter-variants-probe` | nine number and text rules, each over a column of every kind, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `154c-filter-variants-rank` | `154-filter-variants-probe` | top and bottom rules by percent and by count, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `154d-filter-variants-duration` | `154-filter-variants-probe` | the average, top and bottom rules over durations alone, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `154e-filter-variants-date` | `154-filter-variants-probe` | fifteen date rules across every unit, saved on 31 December 2026, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `154f-filter-variants-grouped` | `154-filter-variants-probe` | two rules on column B, alone and with a rule on column C, matching all and any, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `155-sort-kinds-probe` | none, written by pybers from `155-sort-kinds-probe.py` beside it | ten unsorted tables on each of two sheets, one for each kind of value or special case, and two tables with a header and a footer row | [structure](../../docs/findings/findings-03-structure.md) |
| `155b-sort-ascending` | `155-sort-kinds-probe` | each table of the Ascending sheet sorted by column B, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `155c-sort-descending` | `155-sort-kinds-probe` | each table of the Descending sheet sorted by column B, descending, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `155d-sort-headers` | `155-sort-kinds-probe` | one table with a header and a footer row sorted, and another filtered, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `156-filter-text-and-headers-probe` | none, written by pybers from `156-filter-text-and-headers-probe.py` beside it | fifteen unfiltered tables of one value of each kind, each named for a text to search, and two tables with a header row, a header column and a footer row | [structure](../../docs/findings/findings-03-structure.md) |
| `156b-filter-text-searched` | `156-filter-text-and-headers-probe` | each table of the Searched sheet keeping the rows that contain its name, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `156c-filter-headers` | `156-filter-text-and-headers-probe` | one table filtered by a body column and one by its header column, by recipe | [structure](../../docs/findings/findings-03-structure.md) |
| `157-value-text-probe` | none, written by pybers from `157-value-text-probe.py` beside it | 29 values, each joined to empty text by a formula, in `en_US` | [structure](../../docs/findings/findings-03-structure.md) |
| `157-value-text-de` | none, written by pybers from `157-value-text-probe.py` beside it | the same values and formulas in `de_DE` | [structure](../../docs/findings/findings-03-structure.md) |
| `157b-value-text-saved` | `157-value-text-probe` | opened and saved unedited by its recipe, and Numbers calculated each text | [structure](../../docs/findings/findings-03-structure.md) |
| `157c-value-text-de-saved` | `157-value-text-de` | opened and saved unedited by its recipe, and Numbers calculated each text | [structure](../../docs/findings/findings-03-structure.md) |
| `158-filter-written-probe` | none, written by pybers from `158-filter-written-probe.py` beside it | one filter written five ways into tables pybers created, each hiding no row | [structure](../../docs/findings/findings-03-structure.md) |
| `158b-filter-written-saved` | `158-filter-written-probe` | opened and saved unedited by its recipe, and Numbers hid the rows of the two tables whose filter has an owner in the calculation engine | [structure](../../docs/findings/findings-03-structure.md) |

`tile-pattern.png` and `orientation-test.png` are the source images, each generated by a
script.
