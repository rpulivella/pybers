# Structure: merges, tables and sheets

Merged cells, what structural edits do to them, and how tables and sheets are arranged
on a document.

Part of [FINDINGS.md](FINDINGS.md), which indexes every topic.

---

## Merges are stored as FORMULAS, which is not what anyone would guess

From `22-merge-2x2` and `22b-merge-unmerged`, a pair differing only by whether the merges
exist. That pairing is what made this findable: presence checks had already misled once.

**A merge lives in `TableModelArchive.merge_owner.formula_store.formulas[]`**, and each
one is a complete `TSCE.FormulaArchive`:

```
COLON_TRACT_NODE
  cross_table_reference_extra_info { table_id: <the table's UUID> }
  sticky_bits { all four absolute: true }
  colon_tract   { absolute_column {0..1}, absolute_row {0} }
FUNCTION_NODE   index=168  numArgs=1
```

Structurally that is `SUM($A$1:$B$1)`. Numbers expresses a merge by reusing the
reference machinery it already had, so merges participate in the same dependency and
reference system as real formulas rather than being a parallel mechanism.

Measured across the pair:

```
merged     5 formulas: columns [0..1] [2..3] [4..5] [6..7] [8..9], all row 0
unmerged   0 formulas, and next_formula_index STAYS 5
```

The five ranges match the five columns missing from the tile exactly. `next_formula_index` is
monotonic and does not reset, so merge indices are never reused.

### Covered cells do not exist

The cells a merge covers have **no record in the tile at all**, indistinguishable from empty.
`spanCellType` is defined in `CellType` and is not used for this. A reader cannot tell a
covered cell from an empty one by looking at the tile; it has to consult the merge ranges.
That makes merges essential to reading a table correctly, not an optional nicety.

**No gesture inside Numbers leaves a record at a covered position.** `22c-merge-overpaints`
tried four, measured 7 September 2026: content then merge, style then merge, a whole-row fill over
an existing merge, and a whole-column fill over one. Every uncovered empty cell a fill
touches gains a type-0 record with a style and no value; every covered one stays absent.
`22d` confirms it on the vertical axis.

**An import does leave one.** `22e-merge-imported` is converted from an `.xlsx`, which writes
a cell for every position of a merged range. Numbers keeps each covered cell's style-only
record, on import and across every later edit, and that record is what made a real document
fail to open. A covered cell given both a style and a value in Excel loses the value, so a
covered record never holds one.

### Merging is destructive, and unmerging does not undo it

When two cells that both hold content are merged, their values are **joined into a single
text cell separated by tab characters**:

```
"Hello" + "Hello Again"   ->   'Hello\tHello Again'
1 + 10                    ->   '1\t10'      a STRING, not a number
```

`22d` completes the rule on the second axis, measured 7 September 2026. The join is **row-major,
a tab between columns and a newline between rows**, so a two-by-two merge of cells holding their own addresses
produces `'two by two, anchor\td2\nc3\td3'`. Every merge in the documents was one
row tall until that fixture, which is why only the tab half was known.

Numbers coerces to text, so merging two numeric cells destroys both numbers. `22b` proves the
loss is permanent: after unmerging, the tab-joined strings remain and the original values are
gone. **Anything in pybers that merges cells is performing a destructive operation** and
should say so.

### A reference to a covered cell is an error, and it recovers on unmerge

In `22`, `=I1` reads the merge anchor and returns 391, while `=J1` points at a covered cell
and is a **type 8** error. In `22b` that same formula becomes an ordinary type 2 cell holding
`0`, because J1 exists again.

Merge state directly determines whether a formula resolves. The error is not recorded as a
kind (consistent with the finding that error kinds are not stored) it simply becomes an
error cell and un-becomes one.

**So merging is a recalculation event, and a writer that forgets this ships a wrong
number.** Added 2 September 2026 from PYB-16: writing the merge store alone leaves `L1` holding
whatever it resolved to before, so a file merged by this library displayed 0 where the
error belonged and an unmerged one displayed the error where 0 belonged. Numbers does not
notice on its own, for the same reason it does not notice an edited operand, see
`findings-02-formulas.md`. Every position whose merge state changed has to go into
`refs_to_dirty`, and then Numbers recomputes on open. Both directions are locked in by
`tests/golden/22b-merged-by-pybers.numbers` and its opposite.

### ANSWERED: Numbers rewrites merge ranges on a structural edit

`23-row-inserted` takes `22` and inserts rows around the merged row.

```
22 (before)    5 merges, all at row 0
23 (after)    15 merges, next_formula_index 5 -> 15
               merges 0-4   now at row 1     THE ORIGINALS, REWRITTEN
               merges 5-9       at row 0     new, on an inserted row
               merges 10-14     at row 2     new, on an inserted row
```

**"Absolute" means absolute with respect to dragging a formula, not immune to structural
change.** The original five moved from row 0 to row 1 when a row was inserted above them, and
row 1 still holds all of `22`'s content with the same covered-column gaps. Merges track edits
correctly.

**Inserted rows inherit the merge pattern of the row they were created from**, which is why
five became fifteen. Rows 0 and 2 carry merges and no content at all, so **a merge can cover
entirely empty cells**: "is merged" and "has content" are independent properties, and a reader
must not infer either from the other.

`next_formula_index` went 5 to 15, monotonic, never reusing an index.

### Rows and columns do NOT behave the same way

`24-column-inserted` repeats `23` sideways, and the results differ:

```
22 (before)   5 merges: cols [0..1] [2..3] [4..5] [6..7] [8..9]
24 (after)    5 merges: cols [0..1] [4..5] [8..9] [10..11] [12..13]
              next_formula_index STAYS 5
```

Existing merges shifted to their new columns correctly, but **no new merges were created**,
where inserting a row created ten. An inserted **row** inherits the merge pattern of its
neighbor and an inserted **column** does not.

Had only one of the two been tested, the wrong rule would have been generalized to both. Any
structural operation in pybers has to be verified in both axes rather than assumed symmetric.

### The asymmetry this creates, which is the important part

**Reading is safe.** Any file Numbers wrote has correct merge ranges, because Numbers
maintains them.

**Writing is not.** If pybers inserts or deletes a row, *nothing* updates the merge ranges for
us. They are stored as absolute coordinates in a separate structure from the cells, so a
structural edit that ignores them leaves merges pointing at the wrong rows, and a merge
pointing past the end of the table is precisely the "phantom merge anchor" that raised
`ValueError: Value out of range` at save time in the defect recorded in `CLAUDE.md`.

That bug is now explained: it was not a quirk of merged cells, it was a structural edit that
did not maintain the merge store. Any row or column operation in pybers must update
`merge_owner.formula_store` in the same pass, or it is incorrect.

## Adding and removing rows and columns, measured against Numbers' own edits

From `56-structure-base` and six copies, each with one edit made in Numbers, measured
18 September 2026 for PYB-17. The base carries labeled formulas, merges before, across and
beyond each edit, a hidden row and column, and a second table reading the first.

**Numbers widens a selected row or column to cover every merge it touches**, and does
so transitively. "Add row above row 3" inserted two rows because `C2:D3` spans rows 2
and 3, and "add column before column E" inserted five because `D5:F5` touches
`C1:D1`'s column. An edit made from a selected row therefore never cuts a merge. One
made from a single selected cell does, which is what `56f` and `56g` were made from.

**An insertion inside a merge grows it** and does not copy into the new line, the
opposite of `23`, where rows inserted beside a merge inherited its pattern. A deletion
inside one shrinks it.

**A structural edit moves locked references too.** `$A$1:$A$10` became `$A$1:$A$12`
and `$A$8` became `$A$10`. Locking pins a reference against dragging, not against the
grid changing under it.

**A range keeps its first and last surviving lines.** An insertion before its far end
moves only that end, so `SUM(A2:A3)` with a row inserted at 3 became `SUM(A2:A4)`. A
deletion pulls the ends in: deleting row 3 made `SUM(A3:A4)` into `SUM(A3:A3)` and
`SUM(A2:A3)` into `SUM(A2:A2)`, each stored with `range_end` omitted.

**A reference losing every line becomes node type 46 carrying the lines it lost.**
Beside the sentinels sits an `AST_tract_list` holding the UUID of every row and column
it selected, as `21`'s deleted reference does too. A broken range specifies its own table
even from inside it. A single cell and a whole range both break this way; a range
losing only some lines shrinks instead.

**Every line keeps its UUID through an edit**, so a hidden row or column stays hidden
wherever it moves. An added line takes a fresh UUID, and the sorted list stays sorted.

**Numbers maintains the counts it keeps by index**: each header bucket re-indexes and
recounts `numberOfCells`, each tile row recounts `cell_count`, and the stroke sidecar
takes the new size. The layout cache's `rows_fitting_entries` hold column indices and
go stale; a created table carries no cache, which Numbers rebuilds.

**The engine moves every coordinate**, in the table's registers, its merge owner and its
`cell_errors`. A one-cell range such as `SUM(A2:A2)` is registered as a cell edge rather
than a rectangle. A formula newly broken is stored as an error cell with an error
entry, which pybers leaves to the recalculation it asks for.

## What else a structural edit carries, and how Numbers rewrites each

From the `57`, `58` and `59` measurements and `27b` and `27c`, measured 21 September 2026
for PYB-17. Each is one edit Numbers made to a document built for it.

**A merged value outlives its anchor's line.** Deleting the row a merge's anchor
sat on left the merge one row shorter, still holding its value at the top of what
remained. A merge left one cell is unmerged, and keeps its value.

**Headers and footers cover lines, not counts.** A line added inside the header rows
grows them, one removed shrinks them, and a line added at the footer's own first line
lands inside the footer rather than in the body.

**Borders are layers of runs.** Each row and each column owns one stroke layer,
holding runs along the other axis. A run spanning an insertion grows, and a run
beyond it shifts. **A deletion splits a run at the seam** rather than shortening
it: one run over six rows became two, carrying the same stroke. A line added takes
a copy of the layer of the line it displaced, so an inserted column arrives with
its neighbor's border.

**Tiles are sparse.** Only tiles holding rows exist: a table of 100,000 rows with
values scattered through it held tiles 0 to 7, then 15, 16, 24 and on. A tile is
created where a row lands, and removed when it empties. `rowTileTree` lists only
the tiles that exist, and `nextRowStripID` is the highest tile id plus one, not
the tile count. pybers creates the tile a written row needs the same way, since a
row in a tile the file lacks was dropped in silence until PYB-276.

**A wide row carries one offset slot per column through its last record.** With
values typed at `A1` and `KJ1` of a created 300-column table on 2 November 2026,
Numbers wrote 296 two-byte slots counting words, `has_wide_offsets` on the row and
`should_use_wide_rows` on the tile, and filled both pre-BNC fields with the four bytes
`f09fa4a0`, as every row of `45-columns-over-255` holds them. A narrow row keeps its
fixed 255 slots, and pybers rejects a record past them rather than drop it.

**Row headers are kept in buckets of 65,536 rows.** A table holds one bucket
until its row count is SET past 65,536, when it holds sixteen, and it keeps
sixteen after shrinking back. **Adding rows never creates buckets**: rows added to
a table of 65,536 left 65,537 rows in its one bucket. A header lands in the bucket
its index falls in, or in the only bucket there is.

**A tile's width flag says nothing about its rows.** Numbers set
`should_use_wide_rows` on a tile when its table reached 65,536 rows, over rows that
kept byte offsets. The row's own `has_wide_offsets` decides.

**An archive declares what it points at.** A created tile has to be added to the
table model's declared references, and a removed one dropped, or the model no
longer matches what Numbers writes. A reference the body already held undeclared
stays so, since Numbers omits some.

**Conditional highlighting is rewritten, not moved.** A rule is a rule set a cell
specifies by key, and its operands follow the formula rule axis by axis. A locked axis
holds a stored line, an unlocked one holds an offset from the cell the rule colors,
and a whole-column operand holds a column alone. Three things follow:

- A rule whose operand moves becomes a new rule under a new key, and the old
  entry is removed. Cells landing on the same result share it.
- A rule whose operand is removed breaks once per cell, never shared: the operand
  becomes `#REF!` carrying the lost lines, each axis's sentinel and sticky bit
  carrying that axis's lock, and a whole-column operand recording a zero identity
  for its row. The cell's cached match becomes 15, none.
- A line added takes empty records specifying the rules of the line it displaced.

**A spill is re-flowed, not moved.** A row added inside `SEQUENCE(3)` left the
spilled cells where they were and moved the row below them instead. Following
that means evaluating the formula, so pybers rejects an edit that cuts a spill.
One wholly outside a spill moves it as a block, which is ordinary movement, and a
moved spill is listed first.

## Moving a block of cells: dragging and cut and paste are two different rules

From `60-move-base`, which holds `B2:D5` with formulas pointing inside it, out of it,
locked, mixed and across tables, and `61-move-styles-base`, which holds a fill, a bold
font, a border and a highlighting rule in the same block. Each copy is one move made by
hand in Numbers 15.3.1, measured 23 September 2026 for PYB-18.

**Dragging preserves the cell each reference selects.** A reference inside the block to
another cell in it follows, `=B2+C2` becoming `=F8+G8`. One leaving the block keeps its
target, `=A3` staying `=A3` and `=$B2` becoming `=$F8`. A formula elsewhere selecting cells
wholly inside the block follows it, from another table too: `=SUM(B2:D5)` became
`=SUM(F8:H11)` and `Table 2::C2` became `Table 2::G8`.

**Cut and paste preserves each reference's position relative to its formula.** It
rewrites only a moved range that would reach past its table's edge, clamping it there:
`SUM(A1:A12)` pasted six rows lower in a twelve row table was stored as `SUM(E7:E12)`,
not `SUM(E7:E18)`, measured 24 September 2026. The engine registers every range the same way,
bounded by the table it reads, whether or not anything moved. `=A3` became `=E9`, the locked axis of `=$B2` stayed so it
became `=$B8`, and a formula elsewhere kept selecting the address the block left, reading
empty cells. An offset landing outside a table is stored as it is, `=I7` in an eight
column table and `Table 2::E7` in a one column table, and shows an error.

**Under both, a range covering only part of the block stays put**, so `SUM(B1:B6)` lost
the rows that moved. A reference to a destination cell keeps its address and reads what
arrived, never `#REF!`.

**A merge moves with a drag. Cut and paste copies it and leaves the empty source merge
behind**, which pybers does not reproduce, since a covered cell there then rejects a
write. Dragging onto occupied cells, `60e`, overwrote them without asking.

**Styles, borders and highlighting travel with their cells under both.** The records
kept pointing at the same style archives while Numbers renumbered the list keys. The
border on `C3` moved to `G9` with no layer left behind. The highlighting rule was
rebuilt as a new archive with identical contents, its operand still one column left,
because the cell it reads moved with it. No record remains at a vacated position.

**A drag rewrites highlighting as it rewrites formulas**, measured 24 September 2026 in
`62b-move-rules-dragged`. The rule on `C2` reading `A1` kept reading `A1` from `G8`, and
the rule on `E2` reading `C2`, outside the block, now reads `G8`. Each cell kept its
cached match. Numbers reused the two list keys, where a structural edit issues new ones.

## Filling a block of cells: what a drag and Autofill Down each write

Measured 29 September 2026 in Numbers 15.3.1 against `63-fill-base`, which
`golden-confirm.py measure` made from `61-move-styles-base` by pasting the rich text of
`02-text-rich` into `B3` and giving `D3` a checkbox. `63c` and `63e` are `B2:D3` dragged
down to row 7 by hand, `63d` is the base with a border added around `D3`, `63f` is `63e`
with `D5` unchecked, and `63b` is `Table > Autofill Cells > Autofill Down` over `B2:D7`.

**A drag repeats the block from its top-left corner, except a column that begins a
numeric series.** Column C, 22 over 32, continued as 42, 52, 62 and 72, each cell taking
`C2`'s record with a new value and a highlighting rule of its own. Columns B and D, a
number over rich text and a number over a checkbox, repeated with records byte-identical
to their sources.

**Autofill Down repeats the top row only**, overwriting every row below it, row 3 of the
block included.

**Neither copies a border.** The border storage of `63e` is identical to `63d`'s, though
`D3`, which carries one, repeated to `D5` and `D7`.

**A copied checkbox shares its control and keeps its own value.** Three cells name one
`control_cell_spec_table` entry, counted 3, and unchecking `D5` in `63f` changed only
`D5`'s record. An entry no cell specifies any more is removed, as `63b` shows.

**A copied rich-text cell gets an entry, a payload and a storage of its own**, each
beside the original and sharing its style sheet and styles. An overwritten one is removed
with its payload, its storage and the character styles only that storage specified.

**Styles are shared and counted**, as for any record: both style entries went from 1 to 3.

## Filling a series: what a drag continues and what it repeats

Measured 30 September 2026 in Numbers 15.3.1 for PYB-137. `65-series-base` is imported from
`65-series-base.csv` and `65b-series-dragged` is every column of it dragged down by hand.
`66-series-vertical-base` and `66-series-horizontal-base` are imported from the CSVs that
`66-series-directions.py` writes, twenty cases each with room on every side. `66b` and
`66c` are the vertical base dragged down and up, `66d` and `66e` the horizontal base
dragged right and left. Every case was dragged from its own seeds. `67b-series-rich-dragged` is
`67-series-rich-base`, which holds rich text and lines of three seeds, dragged down.
`68b-series-kinds-dragged` is `68-series-kinds-base`, twenty-one further kinds of seed.

**Every direction continues alike.** Right equals down and left equals up, value for
value, so a series is a function of the offset from the first seed, negative above or
left of it.

**A constant step continues, negative and fractional included.** `1, 2`, `5, 3` (through
zero and down to -17) and `0.1, 0.2` (0.3 to 1.2, exact) all continued. Up, `1, 2` gave
0 and then -1 to -7.

**Dates step by the interval between the seeds.** `2026-01-30, 2026-01-31` gave one day
per row across a month end, and `2026-01-01, 2026-02-01` one month, rolling into the next
year. A yearly pair gave twelve months, `2026-01-01, 2027-01-01` reaching 2037.

**A month step keeps the seed's day and ends a short month early.** `2026-01-31,
2026-03-31` is two months, and continued 31 May, 31 July, 30 September, 30 November, then
31 January, so the day is held and clamped to the month rather than carried forward.
Up, it gave 30 November 2025 and 30 September 2025.

**Weekday and month names continue at their own distance and wrap.** `Monday, Tuesday`
reached Sunday and began again, and `Monday, Wednesday` gave Friday, Sunday, Tuesday.
`January, February` passed December into January, and up gave December, November.

**Text ending in a number continues that number at its own step.** `Item 1, Item 2` gave
`Item 3` to `Item 12` and `Item 1, Item 3` gave 5, 7, 9. Up, the number goes negative:
`Item 0`, `Item -1`, `Item -7`.

**A padded number keeps its width, until it goes negative.** `Item 01, Item 02` gave
`Item 03` to `Item 09` and then `Item 10`. Up, it gave `Item 00` and then `Item -1` to
`Item -7`, unpadded.

**A source that begins no series repeats whole, in either direction.** `1, 2, 4`
repeated as `1, 2, 4, 1, 2, 4` and `alpha, beta` alternated, so up, the block ends on its
own last seed at the row above. Neither is rejected.

**A lone cell depends on what it holds.** A number repeats, `7` down to row 21. A date
steps one day, a weekday and a month name one name, and `Item 1` becomes `Item 2`.
Up, each steps back: 14 March, Sunday, December, `Item 0`.

**Rich text never continues.** In `67b`, dragged from `67-series-rich-base`, two rich cells
`Item 1` and `Item 2` alternated, each copy still a type 9 record, and a lone rich `Item 1`
repeated where a lone plain one steps. A plain pair beside them continued to `Item 12`.

**Three seeds continue at their constant step.** `1, 3, 5`, `Monday, Tuesday, Wednesday`,
three monthly dates, `Item 1, Item 3, Item 5` and `1, 2, 3` all continued as two seeds do.

**A formatted number continues as a number.** Percent (`10%, 20%`), currency, scientific
and fraction seeds each continued their step, and a lone percent repeated.

**A date with a time, and a time alone, step by the interval.** Hourly seeds gave one hour
per row, and a lone date with a time stepped one day and kept its time.

**Names continue in their own list, whatever their case.** `Mon, Tue` gave `Wed` to `Fri`
and `Jan, Feb` gave `Mar` to `Dec`, each wrapping. `monday, tuesday` and `MONDAY, TUESDAY`
both continued as `Wednesday`, so the case is not kept. A lone `Mon` stepped. Quarters
wrap at four: `Q1, Q2` gave `Q3, Q4, Q1, Q2`. Months in lowercase, a lone quarter and a
lone `May` were not measured.

**A duration continues at its step.** `1h, 2h` gave 3h to 12h, as a record of its own
type 7, and a lone duration was not measured.

**Text whose number is not last repeats.** `1st, 2nd`, `1 Item, 2 Item` and `Item 1 of 5,
Item 2 of 5` repeated as pairs, and a lone `1st` repeated. `A1, A2` and `1, 2` typed as
text continued, the second staying text.

**A value over an empty cell repeats the pair.** In `65b`, `7`, a date, `Monday` and
`Item 1` each selected with the empty cell beneath them gave the value and an empty cell
alternately. A lone cell in `66b` is a different case, and steps as above.

## Copying a block of cells: copy and paste keeps each offset and every border

Measured 29 September 2026 in Numbers 15.3.1 for PYB-136. `64-copy-pasted` is `60-move-base`
and `64b-copy-styles-pasted` is `61-move-styles-base`, each with `B2:D5` copied and
pasted at `F8` by `golden-confirm.py measure`.

**Each copied reference keeps its offset from its formula**, as cut and paste does.
`=B2+C2` became `=F8+G8`, `=A3` became `=E9`, `=$B2` became `=$B8` and `=$A$4` stayed.
`=E1` became `=I7` in an eight column table and `Table 2::A1` became `Table 2::E7` in a
one column table, each stored as it is and reading nothing.

**A copied range reaching past the table's edge ends at it**, the rewrite cut and paste
makes: `SUM(A1:A12)` pasted six rows lower in a twelve row table was stored as
`SUM(E7:E12)`.

**No formula outside the copy changed**, in either table. `=F8`, which read the empty
destination, read the copy of `B2` afterward.

**The merge `B5:C5` was copied to `F11:G11`**, and the source merge stayed.

**Borders are copied, unlike a fill's.** The border around `C3` was drawn around `G9`
too, and the one around `C3` stayed. The highlighting rule on `C2` was copied to `G8`
with its operand unchanged, one column left.

**Each destination cell takes exactly its source cell's borders**, removing any it had.
`64c` pasted `C3` at `G9`, so `G9` held 32 inside a border, and `64e` emptied it with
Edit, Delete, which removed its record and kept its border. Pasting `B2:D5` at `E8` then
landed `D3`, which has no border, on `G9`, and `G9` lost its border in both `64d`, from
`64c`, and `64f`, from `64e`. `F9`, where `C3` landed, gained one.

**A paste carries every position a merge covers**, whatever sits there. `64g` pasted
`A1:G2` of `22e-merge-imported` at `A5`, and the style-only records Excel left under
`B1`, `D1` and `E1` arrived under `B5`, `D5` and `E5`, with the borders drawn around each
covered cell. Selecting `A1:G1` alone left Paste disabled, so the recipe copies two rows.

## Styles exist per REGION, not per row or column

The header rows, the header columns and the footer rows are each a section of the table,
the three Numbers' Headers & Footer controls set. `TST.TableModelArchive` carries a style
reference for the body and for each section, and nothing else:

```
table_style          the whole table
body_cell_style      the default for every body cell
body_text_style      the default text for every body cell
header_row_style     the header rows     (+ header_row_text_style)
header_column_style  the header columns  (+ header_column_text_style)
footer_row_style     the footer rows     (+ footer_row_text_style)
```

### CORRECTED by `40-table-bands`: these are PARENT TEMPLATES, not applied styles

The reading above was from the schema and it was wrong in both halves. Measured against `40`:

**A section's style is only a parent.** `header_row_style` is a root `CellStyleArchive`
(`is_variation: False`, `override_count: 4`) that no cell references directly. Every styled
cell (header, footer **and body**) carries its own reference to an anonymous *variation*
whose `parent` is the appropriate template:

```
header cell   -> #911973  variation, parent = header_row_style,   overrides cell_fill
footer cell   -> #912075  variation, parent = footer_row_style,   overrides cell_fill
body cell     -> #928722  variation, parent = the BODY style,     overrides cell_fill
plain body    -> no style reference at all
```

Formatting a header row and formatting a body row are **the same operation against
different parents**. Neither is a single-property write to a section, and the earlier design
consequence (that `setHeaderRowStyle` round-trips as intent while `setRowStyle` is sugar)
does not hold. Both are N cell writes.

**And there IS a per-row and per-column style slot**, in a place the schema reading missed:

```protobuf
message HeaderStorageBucket {
  message Header {
    required uint32 index = 1;
    required float  size = 2;
    required uint32 hidingState = 3;
    required uint32 numberOfCells = 4;
    optional .TSP.Reference cell_style = 5;
    optional .TSP.Reference text_style = 6;
  }
}
```

It is **unused** in the documents: `40`'s deliberately-filled body row wrote per-cell styles and
left `cell_style` unset on the row. The slot exists, Numbers did not use it for that
operation, and a reader must not depend on it being populated.

**A plain body cell carries no style reference at all.** Default body appearance is the
*absence* of a style, not a reference to a body style.

## Header and footer membership: precedence, overlaps, and what survives un-setting

`40-table-bands` maxes every count, 5 header rows, 5 header columns, 5 footer rows on a
19x11 table, and labels the two overlap sections, so the corners can be attributed.

**Precedence is header row > header column > footer row.** Styling the header column left
the top-left corner on the header-**row** style; styling the footer left the bottom-left
corner on the header style. A corner belongs to the higher section, and styling a lower
section stops at the boundary rather than painting over it.

**Five is the maximum** for each of the three counts. Header rows always sit at the top,
header columns at the left and footer rows at the bottom, and none can be placed mid-table.

**At least one row and one column stay outside the headers and footers.** Header rows and
footer rows together never reach a table's row count, and header columns never reach its
column count.
Numbers disables every control and action that would break this: an eight-row table takes 3
header rows beside 4 footer rows, or 2 beside 5, and a four-column table at most 3 header
columns. Observed by the maintainer in Numbers 15.4 on 5 November 2026, on a copy of the
golden `00-created-headers-set-by-pybers`, whose counts Numbers read as pybers set them.

**Each section has TWO templates, not one:** `header_row_style` for cell appearance and
`header_row_text_style` for text, each acting as a parent for its own kind of variation.

**The four cell templates differ in exactly one property.** Body, header row, header column
and footer row all carry identical `padding` (4 on every side), `text_wrap: True` and
`vertical_alignment: 0`; only `cell_fill` differs, and the body and footer fills are empty.
That is why removing header or footer rows changes less than expected.

**Un-setting a section re-parents its cells and preserves their overrides.** Setting header rows
from 5 back to 0 leaves each cell's explicit fill intact but re-parents its style from
`header_row_style` to the body style. The appearance the user chose survives; the section's
own default fill, its text-style parent, and its effects (frozen, repeat-on-print) do not.
Whether a cell is a header or footer cell is **not** recoverable from its styling after the
fact.

### Freezing and repeat-on-print are independent fields

```
Table 1     header_rows_frozen UNSET   header_columns_frozen False
Table 1-1   header_rows_frozen True    header_columns_frozen True
BOTH        repeating_header_rows_enabled = True
            repeating_header_columns_enabled = True
```

`repeating_*` is `True` on both tables, including the one where `header_rows_frozen` is not
set at all. The freeze control does not touch it, **repeat-on-print is print state**, set
elsewhere in the print layout UI, and a reader must not infer one from the other.

Print settings generally, along with pagination and per-object page position, are **not
covered by any fixture** and are real document state a round trip could silently drop.

## Row heights and column widths live in `HeaderStorageBucket`

Not on the table model, which carries only `default_row_height` and `default_column_width`.
Per-row and per-column state sits in `TST.HeaderStorageBucket`, one `Header` entry each:

```
index          the row or column number
size           its height or width  -- 0.00 means USE THE DEFAULT, not zero
hidingState    0 when visible
numberOfCells  how many cells that row or column holds
cell_style     optional, unused in the documents
text_style     optional, unused in the documents
```

**The two axes are reached differently.** `rowHeaders` is an inline `TST.HeaderStorage`
message on the data store, while `columnHeaders` is a `TSP.Reference` to one. A walker that
assumes both are references finds only the columns, silently.

`size = 0.00` means "default", not "zero", and a reader that propagates it literally
collapses every row to nothing.

### A size a person sets prevails over the text, and a default row grows

Measured on 28 December 2026 in Numbers 15.4, by recipe, in `132` through `140`.

**A set size is stored whole and kept whatever the text needs.** `133` sets a row holding
48 pt text to 1 point through scripting, and it draws at 8. A row given no size stores 0
and draws at the height its cells need, whatever the table's default: `139` draws rows at
23.72 in tables whose default is 24.

**Wrapping never changes a set height.** `137` checks and clears Wrap Text in Cell before and
after setting a row to 30 points, and the row stays 30 while its text needs 55.72. At its
default height the same row draws at 20.07 without wrapping and 56.07 with it.

**The minimum is a constant.** Scripting stores 8 for a size below it, on both axes, at 10
and 48 pt text (`133`) and at insets of 0, 2, 4 and 6 pt (`134`). The inspector stores 8.35
(`135`), as scaling a table does (findings-07-drawables.md), in tables whose lines are
0.35 pt. Scripting stores 1,000,000 points whole, and the inspector's maximum is unmeasured.

**Such a row draws at its text and insets, plus half of the thickest line above it and
half of the thickest below.** `rows_fitting_entries` holds one entry per row, in order: the
column whose cell decided the height, and the height without lines. Numbers draws 18 of 18
rows across `132`, `133`, `134` and `29-style-border` at that height plus the two halves,
from 0 points where no line shows to 2 where a 3 pt and a 1 pt border do.

**Every visible cell counts toward its row, an empty one as one line of its paragraph
style.** A number, a currency, a date, a duration or a boolean is one line however narrow
its column (`139`), and so is a checkbox, a star rating, a slider, a stepper or a pop-up
menu (`140`, each enlarged to 30 pt type). A cell in a hidden column counts for nothing.

**A merge across columns wraps at their widths together, and one down rows grows its last
row.** In `139`, `A3:A4` needs 103.61 points: row 3 stays 23.72, and row 4 takes the
remaining 79.89.

**A column's width includes its insets and half of each side's border.** `136` narrows a
column until four characters 57.797 points wide wrap. With 4 pt insets and 0.35 pt lines
they wrap between 66.3 and 65.9, where half of each line predicts 66.15. With borders of 5
and 1 pt they wrap between 70 and 67, where it predicts 68.80. Whole borders and no borders
each predict a width outside those. Its third document, at an inset of 0, kept one height
at every width and shows nothing.

## A table over 256 rows splits into tiles, and both facts about tiles are traps

From `27-big-table`, 2001 rows imported from a CSV. `TileStorage.tile_size` is **256**, and the
table splits into **8 tiles**. Every fixture before this one was single-tile, so neither of the
following had ever been visible.

### `tile_row_index` is LOCAL to its tile

Every tile reports rows `0..255`, the index restarts in each one:

```
tile 905818   256 rows, index 0..255
tile 907996   256 rows, index 0..255
tile 907995   209 rows, index 0..208
```

The document row is `tileid * tile_size + tile_row_index`. **Anything that reads "row 0" from a
multi-tile table gets eight different rows and no error**, which is the same silent-wrongness
this format specializes in.

### Tile archive identifiers are NOT in row order

```
tileid=0 -> 905818     tileid=1 -> 907996     tileid=2 -> 907997     tileid=3 -> 907991
tileid=4 -> 907992     tileid=5 -> 907993     tileid=6 -> 907994     tileid=7 -> 907995
```

`tileid=3` has a *lower* archive identifier than `tileid=1`. Iterating tile archives in file
order scrambles the table. **`TileStorage.tiles` is the authoritative order**, and the `tileid`
on each entry is what maps a tile to its row range.

`maxRow` reads 0 on every tile here, confirming again that it is not maintained.

## A table declares its size, and it is often larger than its cells reach

From every document, measured 1 September 2026.

**`TableModelArchive.number_of_rows` and `number_of_columns` are explicitly set on all 74
tables**, and they are the table's real size. A Numbers table is a fixed grid rather than the
endless sheet Excel presents, so an address beyond it selects nothing at all rather than selecting
an empty cell.

Deriving the size from the cells that hold something instead returns a real rectangle that is
too small on **7 of those 74 tables**:

```
00-baseline                declared=(1, 1)   cells reach=(0, 0)
20-formula-shapes          declared=(10, 5)  cells reach=(1, 1)
20-formula-shapes          declared=(10, 5)  cells reach=(1, 1)
29-style-border            declared=(2, 9)   cells reach=(1, 8)
30-style-align             declared=(3, 9)   cells reach=(3, 8)
42-table-titles-captions   declared=(1, 1)   cells reach=(0, 0)
42-table-titles-captions   declared=(1, 1)   cells reach=(0, 0)
```

Every gap is ordinary: an empty trailing column, or a 10 by 5 table holding one value. The
derived rectangle is a perfectly plausible one, which is the usual shape of a mistake in this
format.

**No cell record anywhere in the documents falls outside its table's declared size**, so the
declaration and the tiles agree and the declaration can be read as authoritative rather than
as a hint to be checked against the data.

## Sheets hold ordered DRAWABLES, and a table is one of them

From `25-two-tables`, which puts three tables on one sheet.

```
SheetArchive {
  name: "Sheet 1"
  drawable_infos: [905855, 907691, 908588]      ordered references
  in_portrait_page_orientation, print_margins, page_order, content_scale,
  headers, footers, print_backgrounds, ...
}
```

A table is not a special child of a sheet. It is a **drawable**, and the same list will hold
shapes, images and text boxes. Order is recorded, so it is part of the document and must be
preserved. The sheet also owns all page setup: orientation, margins, page order, scale,
headers and footers.

### Print and page setup: unexercised, and MUST NOT BE BROKEN

No fixture tests any of this, and none is planned, Numbers' page-layout tools are a real
differentiator and reproducing them is out of scope. However, every sheet in every fixture already
carries the state, so a writer that does not round-trip it damages documents it never
intended to touch:

```
in_portrait_page_orientation   print_margins { top 54 left 36 bottom 54 right 36 }
content_scale 0.72             page_order          layout_direction
show_page_numbers              using_start_page_number / start_page_number
page_header_inset 20.0         page_footer_inset 20.0
uses_single_header_footer      print_backgrounds   should_print_comments
is_autofit_on                  userDefinedGuideStorage    style
headers: [3 references]        footers: [3 references]
```

**`headers` and `footers` are three references each** (left, center and right) and they
point at real `TSWP.StorageArchive`s. Those are the six otherwise-unexplained storages that
appear in every document. They hold **editable text**, so a writer that
regenerates storages rather than carrying them through can silently erase a document's page
headers.

Document-level metadata is the same category: `TN.DocumentArchive`, `TN.ThemeArchive`,
`TSP.DocumentMetadata`, `TSP.PackageMetadata`, `TSP.DataMetadata` / `DataMetadataMap`, and
`TSK.AnnotationAuthorStorageArchive` (comment authorship). None is decoded and none needs to
be, the requirement is only that they survive untouched.

This is the same duty the cell decoder already honors by preserving an unrecognized type byte
rather than rejecting it: **a library whose first job is not to damage documents must carry
through every archive it does not understand.**

## Table geometry: tables are positioned, sized and rotatable

`TST.TableInfoArchive` wraps each table and its `super` carries the drawable properties:

```
geometry { position { x, y }  size { width, height }  angle  flags }
parent, exterior_text_wrap, locked, aspect_ratio_locked,
title, caption, title_hidden, caption_hidden
```

Measured across the three tables in `25`:

```
position (0, 0)          size 494 x 233
position (0.175, 68)     size 98 x 20.07
position (165.175, 0)    size 102 x 60
```

Placement is in **points**, the same unit as every other coordinate, `41-table-geometry`
labels its tables and they read exactly: `(144, 144)` is "x2.0in y2.0in", `(-72, 360)` is
"x-1.0in y5.0in". **A table may sit at a negative position**, off the left edge of the sheet.
`angle` means a table can be rotated, and `locked` and `aspect_ratio_locked` are real state.

The `title` / `caption` / `title_hidden` / `caption_hidden` fields on the same block are the
settings switched off in every measurement made from `00-baseline`, which also has header rows,
header columns and footers set to zero. That is not the Numbers default, so those documents
are deliberately atypical, and `42-table-titles-captions` covers the default shape.

### A table's `geometry.size` is STALE and must never be used

The single most dangerous finding about tables. `41` builds a chain of eight tables, each
duplicated from the last and then resized, and every one of them stores a `geometry.size`
that describes the **previous** table:

```
table                  own content     geometry.size    predecessor content + 4
Table 1-1              216 x 112       220 x 116        220 x 116     MATCH
Table 1-1-1            360 x 180       220 x 116        220 x 116     MATCH
Table 1-1-1-1          360 x 72        364 x 184        364 x 184     MATCH
Table 1-1-1-1-1        360 x 360       364 x 76         364 x 76      MATCH
Table 1-1-1-1-1-1       72 x 216       364 x 364        364 x 364     MATCH
Table 1-1-1-1-1-1-1    360 x 216        76 x 220         76 x 220     MATCH
```

Six for six. `geometry.size` records the content size plus about 4 points of frame **at the
moment the table was created**, and is **never updated when rows or columns are resized**.

**The real size is `sum(row heights) x sum(column widths)`**, taking `default_row_height` and
`default_column_width` wherever a `size` reads `0.00`. A reader that trusts `geometry.size`
gets a plausible wrong number (off by a factor of five in the worst row above) with nothing
raising.

### Resizing a table distributes the stretch PROPORTIONALLY into rows and columns

Nothing about the stretch is recorded at the table level. Dragging a table's frame multiplies
every row height, or every column width, by the same factor and writes the results back into
`HeaderStorageBucket`:

```
12, 12, 24, 12, 12    sum  72
60, 60, 120, 60, 60   sum 360     every row x 5.0 exactly
36, 36, 72, 36, 36    sum 216     every row x 0.6 exactly
```

Afterwards a proportional stretch is **indistinguishable** from having typed those heights by
hand, so the operation cannot be recovered, only its result.

## A table's TITLE is its NAME, and names are forced unique per SHEET

From `42-table-titles-captions`. There is no separate title field: what the interface shows
above a table is **`table_name`**, and `table_name_enabled` is the checkbox that shows it.

```
table_name = 'I am a table Title'      table_name_enabled = True      title shown
table_name = 'I am a table Title-2'    table_name_enabled ABSENT      title hidden
```

The fixture's own cells state the constraint, and the eight table names confirm it:
**table names must be unique within a sheet, and uniqueness is enforced
case-insensitively**, `I am a Table` and `I AM a TAAble` are treated as the same. Numbers
appends `-1`, `-2`, `-1-1` to force it. A writer that renames a table has to enforce the same
rule or it will produce a document Numbers itself would not have written.

**Corrected 1 September 2026: the scope is the sheet, not the document.** This section read "unique
within a document", generalized from `42`, whose eight tables all sit on one sheet.
`20-formula-shapes` disproves that reading directly: it carries `Table 1` on Sheet 1 and
another `Table 1` on Sheet 2, in one document, with `Table 2` alongside the first. A name
identifies a table within its own sheet and nowhere wider, and a lookup that takes a table
name has to be reached through the sheet that holds it.

`table_name_height` is `0.0` throughout, the same "use the default" convention as row heights.

**The title sits in negative page space**, above the table's own origin, one fixture table
is at `y = -28.0` with the title rendered above it. A table's visible extent is larger
than its geometry when the name is shown.

### The title is a text container, styled like any other

```
table_name_style       -> TSWP.ParagraphStyleArchive  name='Table Title 1'
                          full char + para properties
table_name_shape_style -> TSWP.ShapeStyleArchive
                          vertical_alignment, padding
```

Two styles, exactly as a text box has: a paragraph style for the text and a shape style for
the container. Note that `Table Title 1` exists as six separate archives, one per table slot,
and is **not** visible in the styles browser, see the registry finding in
[findings-06-styles.md](findings-06-styles.md).

## A caption IS a text box

`TSA.CaptionInfoArchive` sits in the drawable's `caption` slot, and its `super` is a
**`TSWP.ShapeInfoArchive`**, the same archive a floating text box uses, with `is_text_box`
and `owned_storage`:

```
CaptionInfoArchive {
  super: TSWP.ShapeInfoArchive     the text box itself
  placement: TSA.CaptionPlacementArchive
  childInfoKind: Caption           the SAME archive type also serves titles
}
```

An uncaptioned drawable carries `TSD.StandinCaptionArchive` in that slot instead, the empty
placeholder from `33`. The slot is always occupied and only its *type* says whether a
caption exists.

**Captions are NOT forced unique**, unlike table names; the fixture has three reading
`'I am a table caption'`.

Placement is anchor-based and identical on every caption measured,
`caption_anchor_location: 1`, `drawable_anchor_location: 7`, which matches the fixture's
observation that there is no way to set the gap between table and caption.

### Text inset lives on the SHAPE style, not the paragraph style

`42` proves this with a controlled pair: two captions sharing the paragraph style
`'Special Caption'` but differing in inset.

```
custom inset      para 'Special Caption'   shape #914776   padding 1/1/1/1
default inset     para 'Special Caption'   shape #904525   padding 4/4/4/4
```

Same named paragraph style, different shape styles. **An inset does not travel with a
named paragraph style**, applying that style elsewhere will not carry the inset with it, and
a model that folds padding into the text style will get this wrong.

`TSWP.ShapeStylePropertiesArchive` also carries `shrink_to_fit`, `vertical_alignment`, a
`paragraph_style` reference for the container default, and **`columns`**, text containers
support multiple text columns. Every instance in the documents reads
`equal_columns { count: 1 }`, so multi-column text is representable and **unexercised**.

## Hiding a row or column: by UUID, and not where the field name suggests

`41` hides one row and one column and labels both. Three things follow, none of them
guessable.

**`HeaderStorageBucket.hidingState` is NOT user hiding.** It reads `0` on the hidden row and
the hidden column alike, on every table in the documents. Whatever it is for, it is not this.

**Hidden state lives on the table model, addressed by UUID:**

```
TableModelArchive.hidden_states_owner.hidden_states[]
   .row_hidden_state_extent.base_hidden_states[]
        row_or_column_uid { lower, upper }
        user_hidden: true
   .column_hidden_state_extent.base_hidden_states[]   ... same shape
```

A table Numbers saved holds the same structure with nothing hidden, `base_hidden_states`
**empty**, beside a `HiddenStateFormulaOwnerArchive` and a `FilterSetArchive` for each axis, so
their presence proves nothing, and only a non-empty `base_hidden_states` does. A table pybers
created holds none of them until Numbers saves it (`99b`).

**Rows and columns are identified by UUID, not index**, the same identity-based design that
makes cross-table formula references survive edits. Resolving a UUID to an index needs
`base_column_row_uids` -> `TST.ColumnRowUIDMapArchive`, and its `*_uid_for_index` is a
**permutation** into `sorted_*_uids`:

```
column uid_for_index = [1, 2, 0]                the hidden uid sits at sorted[2]
                                                which is column index 1, NOT 2
row    uid_for_index = [1, 6, 2, 3, 5, 4, 0]    the hidden uid is row index 3
```

Reading the sorted list positionally reports the wrong column. **Sorted order is not document
order** and the map has to be applied.

**Hiding adds one entry and showing removes it.** `129b` hides row 4, which adds one entry with
`user_hidden: true` to the row extent, and `129d` hides and shows a row and a column, which
leaves both extents empty. The table's two `HiddenStateFormulaOwnerArchive`s, the formula owners
of kinds 4 and 11, are identical in all three. A created table behaves alike (`129j`, `129l`).

**Every identifier the structure needs is the table's own plus an offset.** The owner, the
hidden states, the row extent and `TableInfoArchive.hidden_states_uuid` are the table's
identifier plus 4, and the column extent is the identifier plus 11.

**A filter sets `filtered` on the same entry a person sets `user_hidden` on.** `129g` filters
out rows 1 to 3, each an entry with `filtered: true`. `129h` hides row 3 first, and its one
entry then holds both flags. A hidden track keeps its `size`, and hiding does not zero it.

**Numbers applies a filter again on opening only where a cell is marked as edited.** `149` types
values into `129g` that its hidden rows contradict, and `150` writes formulas not yet
calculated there. Numbers corrected the hidden rows of both on opening (`149b`, `150b`). `151`
is `149` with `refs_to_dirty` emptied, and Numbers kept the contradicted rows (`151b`). A
filter set with no cell marked therefore shows exactly the rows the writer stored.

**A filter rule is a predicate type, up to two values and a formula Numbers builds from them.**
`152b` to `152f` hold all 57 rules Numbers 15.4 offers, each on its own table:

```
number     5 =    6 not =   7 >    8 >=   9 <    10 <=   13 between   32 not between
           57 positive   58 negative   11 above average   12 below   30 top   31 bottom
text       36 is   37 is not   1 starts with   61 not   2 ends with   62 not
           3 contains   4 not
date       18 yesterday   17 today   19 tomorrow   33 in this   24 in the next   25 in the last
           26 exactly   27 before   28 after   29 between   20 the date   21 before the date
           22 after the date   23 in the range
duration   38 =   39 not =   40 >   41 >=   42 <   43 <=   44 between   45 not between
           46 above average   47 below   48 top   49 bottom
cell       34 blank   35 not blank   16 unique   15 duplicate   52 distinct   55 checked
           56 not checked   59 TRUE   60 FALSE
```

- **The column is stored counted from column B.** A rule on column A holds -1, on B 0 and on D 2.
- **`qualifier1` is the unit of a rule that takes one**: 9 percent and 10 values for top and
  bottom, and 2 day, 3 week, 4 month, 8 quarter and 5 year for a relative date. `qualifier2` is
  6 for `ago` and 7 for `from now`.
- **Rules on one column match any of them, and `type` joins the columns.** `154f` gives column B
  two rules and column C one. `filter_offsets` holds 0, 2 and 3, the first rule of each column's
  group and then the count. The pre-pivot copy lists each rule as a group of its own.
- **A percentage is rounded down to a count of values, and ties are kept.** Of eight values, 20,
  30 and 40 percent keep one, two and three (`154c`). The top four of them keep five, since two are
  20.
- **A number rule reads a currency as its amount.** No other kind passes an ordering rule, and
  every other kind passes not equal to and not between (`154b`).
- **A text rule searches a value as a formula joins it to text**, `=""&B1`, and not as its cell
  shows it (`156b`). `157b` holds each text in `en_US` and `157c` in `de_DE`: `1234.5` and
  `1234,5` with no grouping, `€20.00` and `20,00 €` with two decimals, `2026-12-31`, and
  `2026-12-31 09:05` in both. The language writes `TRUE` as `WAHR` and a day as `T`, and the
  region the decimal separator. A date before 1582 is written in the Julian calendar.
- **This week begins on Sunday** in the `en_US` document of `154e`.
- **A header row and a footer row are never hidden, and a header column filters as any other**
  (`156c`).
- **A number rule that excludes keeps empty cells and text**: not equal to and not between.
  A duration rule that excludes hides both an empty cell and a number.
- **An ordering rule reads an empty cell as 0**, so less than 20 keeps one, and so does less than
  or equal to 20.
- **The formula states the rule exactly.** Between accepts its bounds in either order, as
  `IF(10<=30,AND(X>=10,X<=30),AND(X>=30,X<=10))`, and `is` compares lengths before it searches,
  as `IF(LEN("apple")=LEN(X),FIND.CASEINSENSITIVE("apple",X)=1)`.
- **A text rule ignores case**, so `is apple` keeps `Apple`.
- **A relative date is a formula over today**, so the rows it hides depend on the day.
- **An average, top or bottom rule keeps its threshold in `threshold_value`**, 15.0625 for the
  average of `152b`, or a duration's seconds (`154d`). A column mixing kinds with no common
  average, as in `152e` and `154b`, gives a nil threshold, and the rule hides no row.

**A filter runs in an owner of its own in the calculation engine.** It is the owner of kind 4,
whose identifier is the table's plus 4. Each row has a cell there, in column index 1, whose
record lists the cells the filter reads, which is why a rule counts its column from B. `158`
writes one filter five ways into tables pybers created, which hold no such owner. Numbers kept
all five rules (`158b`), and applied only the two with an owner. It wrote each rule's formula
itself where pybers wrote none, and `needs_formula_rewrite_for_import` changed nothing.

**Sorting moves the rows, and a filter does not.** `153` sorts `129` by column A, descending. Each
row is stored in its new place and keeps its UUID, where `129g` keeps every row in place. The
formula of C1 moved to C6 and kept its offsets, so `=SUM(A3:A6)` reads `=SUM(A8:A11)`, past the
table's last row, and no longer has a value. The rule stays in the model's `sort_order`, as a
column's position and a direction.

**Numbers does not sort again on opening, even where a cell is marked as edited.** `153b` types a
value into `153` that breaks its order, and Numbers left the rows as they were (`153c`).

**Numbers sorts every value, of any kind.** `155b` sorts ascending and `155c` descending:

```
ascending    number and currency, duration, date, text, FALSE, TRUE, empty, error
descending   TRUE, FALSE, text, date, duration, currency and number, empty, error
```

- **Empty cells and errors come last in both directions**, empty before error.
- **Currencies sort by amount alone**, whatever the currency, among plain numbers.
- **Equal values keep their order in both directions**, so a descending sort is not an ascending
  one reversed.
- **A heading in an ordinary row is sorted as text**, rich text alike. A header row and a footer
  row stay in place (`155d`), and the empty cell above that footer sorts last in the body.
- **Text ignores case and compares letters before accents**: `Äpfel`, `apple`, and `eclair`,
  `éclair`, while `banana` and `Banana` are equal. A space comes before `_`, digits and letters,
  and `10` comes before `9`.

**Collapsing a category marks its group, and none of its rows.** `131b` groups `Table 1-1` by
Region and collapses West, which adds West's group UUID to the row extent's
`collapsed_group_uids` and leaves `base_hidden_states` empty. The table's `category_owner`
reaches a `GroupByArchive`, whose group tree gives West's `row_lookup_uids` as positions in
its `row_uid_lookup`, a list of row UUIDs, which give rows 4 and 5. A table without categories
holds the same archives with `is_enabled` false.

**A collapsed pivot group is recorded alike and hides none of the table's own rows.** The
pivot in `131b` collapses East, its group is absent from the pivot's own group tree, and
Numbers draws 11 rows, totals included, where the table model holds 7. No document sets
`pivot_hidden`. Each of the pivot's totals is a formula of the one node type 66,
`CATEGORY_REF_NODE`, which has no text.

**Any header or footer can be hidden, and the body cannot be hidden whole.** `130b` hides one
header row, one header column and one footer row, and `130c` hides all six, each an entry as a
body track's is. Numbers disables Hide Row while the selection holds every visible body row,
and Hide Column while it holds every body column, even where headers would remain. Numbers
Creator Studio 15.4 showed both on 28 December 2026, which leaves no document to keep. Every
other way there is closed too: with rows 1 to 5 of six hidden, Numbers disables Delete Row on
row 6, where with rows 1 to 4 hidden it deletes it, and with rows 2 to 6 hidden it rejects
making row 1 a header, as an "Invalid header row count".

**A sum counts a hidden track.** In `129b` and `129c` `=SUM(A3:A6)` stays 100 and `=SUM(A1:B1)`
stays 3, and `129g` keeps both with rows 1 to 3 filtered out.

## Headers, footers and frozen panes are plain scalars

Also on `TST.TableModelArchive`, and simple enough to need no modeling beyond the values:

```
number_of_header_rows = 9      header_rows_frozen = 12
number_of_header_columns = 10  header_columns_frozen = 13
number_of_footer_rows = 11
repeating_header_rows_enabled = 29
repeating_header_columns_enabled = 32
```

**Freezing and repeating-on-print are different fields.** They are easy to conflate because
the Numbers UI presents both near each other, and conflating them would silently change print
behavior while appearing to set a view preference.

The presence of `HeaderStorageBucket-*.iwa` members in every fixture confirms headers
have their own storage, not merely a count.

---
