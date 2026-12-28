# Creation: what Numbers writes for a new sheet and a new table

Every archive this library wrote before PYB-63 already existed. A new sheet or table is
built from nothing, so each fact here decides what a created archive must carry for Numbers
to accept it. Measured for PYB-63 from `48-table-inserted` and the fixtures derived from it.

Part of [FINDINGS.md](FINDINGS.md), which indexes every topic.

---

## Every member is a component, and its strong references are derived

`Index/Metadata.iwa` holds one `TSP.PackageMetadata`. Each IWA member is a component in it,
named by `locator`, or by `preferred_locator` when the member carries no suffix, and the
component's identifier is its root archive's.

**A component's strong external references are exactly what its archives reference in other
components.** Measured across all 51 fixtures on 14 September 2026: collect each archive's
`ArchiveInfo.object_references`, keep the targets held by another component, and name the
object as 0 when it is that component's root. The result equals every component's stored
strong references, with no exception. Everything stored beyond that is marked `is_weak`, and
no schema marks a reference weak, so weak references cannot be derived. A table's `parent`
sheet, for one, never appears in `object_references`.

The same fixtures place every archive outside `Metadata.iwa` in exactly one component.
`tests/test_persistence_metadata.py` sweeps both properties.

## A new sheet

`48` → `49` adds nine archives, all in `Index/Document.iwa`: the `TN.SheetArchive`, a
`TSD.GuideStorageArchive`, six `TSWP.StorageArchive`s for the left, center and right headers
and footers, and a `TSWP.NumberAttachmentArchive` holding the page number Numbers puts in the
center footer. The document component gains a UUID for the sheet, the guides and the six
storages. `DocumentArchive.sheets` gains the sheet at its tab position, and the sidebar tree
gains a `TSK.TreeNode` specifying it.

A sheet Numbers creates carries different page setup from the template's first sheet:

```
                      first sheet    inserted sheet
is_autofit_on         false          true
content_scale         0.72           -1.0 (automatic)
print_margins         54 36 54 36    72 72 72 72
page_header_inset     20             18
```

The one engine owner `49` gained is left over from the default table Numbers put on the new
sheet, which was then deleted. An empty sheet itself registers nothing in the engine.

**Numbers cannot make a sheet without a background.** Confirmed in the interface on
14 September 2026: neither No Fill nor a transparent color is accepted. The theme's sheet style
fills white, and every sheet shares it by reference.

## A new table

`48` → `50` inserts a 3 by 4 table beside an existing one, and `51` pastes a copy.

**The inserted table is the existing one with every name changed.** Its 49 archives match
`Table 1`'s one for one. After renumbering, 41 of them are identical in content, and
the rest differ only in UUIDs, `table_id`, the name and the position. The member files are 2
tiles, 23 data lists and 4 header buckets, each a new component. Twenty archives join
`CalculationEngine.iwa`.

**Every owner UUID a table has is one base plus a fixed offset.** The engine registers 11
formula owners per table. The owner of kind 1 carries the base itself, and every other
owner carries the base plus its `owner_kind`. The model's `conditional_style_formula_owner_id` is base plus 3, `merge_owner`
base plus 5, the hidden states base plus 4, and `haunted_owner` base plus 35. The four-word
and two-half spellings are the same value.

**A table's styles come from the theme's first table style preset.** The 27 stylesheet
references of an inserted table are exactly the network of
`TN.ThemeArchive`'s first `TST.TableStylePresetArchive`, so a table can be created in a
document holding no table at all.

The header name manager gives each table a slot, `per_table_precedent.column`, one above the
highest in use, registered as a cell record on the owner of kind 200.

**A second table on a sheet turns on the first table's title.** Both `50` and `51` set
`table_name_enabled` on `Table 1`. A pasted table whose name clashes, ignoring case, is
suffixed `-1`, so `51` holds `Table 1` and `Table 1-1`.

Only four kinds of field depend on the table's size: `number_of_rows` and
`number_of_columns`, the column and row UID map, the stroke sidecar's counts, and the layout
hint on `TST.TableInfoArchive`.

## The reset, as Numbers encodes it

`52-table-reset-styled` applies the pybers reset through the interface. Numbers writes three
variations and applies them cell by cell:

```
table style      parent: theme table style
                 v_strokes_visible false, h_strokes_visible false,
                 table_border_visible false
paragraph style  parent: Table Style 2
                 AvenirNext-Regular, 11 pt, kExactLineSpacing 15.5
cell style       parent: body cell style
                 text_wrap false
```

The table style variation is set in `TableModelArchive.table_style` itself. The text and cell
variations reach the cells only through each cell record, with 14 stroke layers alongside,
and the model's `body_text_style` and `body_cell_style` are left as they were. Row and column
sizes go into the header buckets, and `default_row_height` does not change.

`53-paragraph-style-named` names the text style `pybers-base`. Numbers replaces the
variation with a named root style, which carries every character and paragraph property
resolved and is listed in `TN.ThemeArchive.paragraph_style_presets`. All 12 cells then
name it directly.

**Numbers cannot create a table style or a cell style.** Only paragraph styles can be
created in the interface, so a table-level reset has no Numbers-made example to copy.

## What registering a created table touches beyond its own archives

Two of a table's references are weak, and neither shows in `object_references`:
`TableModelArchive.table_style_preset`, specifying the theme's preset, and
`TableInfoArchive.super.parent`, specifying the sheet. The calculation engine's component lists
both as weak external references.

The engine's owner of kind 8 records its edge to the owner of kind 35 as an integer,
`internal_owner_id_for_edge`, and each dependency tile specifies its owner the same way, so an
internal owner id appears inside archive bodies as well as in `owner_id_map`. Those
records are identical in every fixture whatever the table's size.

`number_of_formulas` grows by four per table: 7 for one, 15 for three, 39 for nine.

## What registering a created style touches

A style is appended to `StylesheetArchive.styles` and given a UUID in the stylesheet's
component. A variation also gets an entry in `parent_to_children_style_map`. A named style
also gets an `identifier_to_style_map` entry keyed by its `style_identifier`, which Numbers
wrote as `text-0-paragraphstyle`, and a place in the theme's
`TSWP.ThemePresetsArchive.paragraph_style_presets`. Numbers leaves entries in `styles` for
styles it has since culled, 58 added against 12 surviving in `28-style-fills`, so the list is
appended to and never read as an inventory. The `styles_for_*` lists do not change.

## A first value in an empty table

A created table stores no row and no record, so neither can be copied. Numbers' first row in
an empty tile carries 255 narrow offset slots at storage version 5, identical in
`01-text-plain`, `11-value-types-noformats` and `18-formula-literals`. Its plain number
record, `42` in `20-formula-shapes`, carries two trailing references, both keys into the
table's format list, and the automatic number format they name is the same `256` entry in
`11` and `20`: `decimal_places` 253, `negative_style` 0, no thousands separator.

## Row height as Numbers draws it

A created table stores 24 pt rows, one line of 11 pt text on exact 15.5 pt spacing inside
4 pt padding, 23.5 pt in all. Numbers draws those rows at its fitted height, about 24.43 pt,
and reports 0.34 in. `52-table-reset-styled` stored the same 24.43 as its fitting size. The
roughly 0.93 pt beyond 23.5 is Numbers' text layout rather than rounding. Whether a cell
border adds to the fit was unmeasured as of 14 September 2026, and belongs to PYB-87.

## The first formula in a table

`48` → `55-table-inserted-formula` types `2` into `A1` and `=A1*3` into `B1` of the
inserted table, whose owner of kind 1 held no dependency tile. Measured for PYB-86 on
15 September 2026.

**Numbers creates the tile.** One `TSCE.CellRecordTileArchive` joins
`CalculationEngine.iwa`, in the component already holding the owner, so no external
reference changes. It carries the owner's `internal_owner_id`, begins at column 0 and
row 0, and holds the same cell record as the owner's `cell_dependencies`. The owner lists
it in `tiled_cell_dependencies` and lists it as a strong object reference.

**The record carries the precedent as an edge.** `B1`'s record holds
`edge_without_owner_rows: 0` and `edge_without_owner_columns: 0`, specifying `A1`. pybers
writes an empty edge set, as it does for every formula. Whether Numbers then recalculates
`B1` when `A1` is edited is what the golden `20-formulas-in-created-tables` settles.

## `table_id` is the table's identity, and the engine is reached through it

**`TableModelArchive.table_id` is the table's formula-owner identity, spelled as a
canonical uppercase UUID.** It matches in every table of every fixture: the identity's
four words, each written low byte first, are the UUID's sixteen bytes. pybers wrote a
fresh unrelated UUID there until 16 September 2026, and the cost was the whole calculation
engine registration.

Numbers opens such a document without a prompt, then **re-identifies the table**: it mints
a fresh owner base, creates new owners of kind 1, 6 and 8, rewrites the group-by and
tracked-reference UUIDs to that base, and drops every dependency tile, leaving pybers'
owners registered and inert. Nothing warns. A formula in the table is never evaluated and
shows a warning triangle with no message, a reference to the table from elsewhere reads
`The formula contains an invalid reference`, and re-entering the formula by hand makes
that one cell compute.

Measured for PYB-86 by bisection: a created table holding no formula is repaired the same
way, a formula pybers writes into a table Numbers made evaluates correctly, and the repair
is indifferent to the pybers reset styles, to row height and column width, and to the
table title. Everything else about the table under test matched a Numbers-inserted one,
archive for archive.

Two consequences follow. A table identity is a **version 4 UUID in file byte order**,
which is what `table_id` spells, and every identity in the fixtures reads as one. The
header name manager's slot record for a table carries an **edge on cell (0, 0)**, as every
slot Numbers writes does. Neither was the cause, and both are now what pybers writes.

The same save raises `number_of_formulas` from 7 to 8 and drops `owner_id_map` entry 34,
which no owner archive specifies. `49` and `50` drop it too, so it is a leftover Numbers culls
on any save rather than part of the edit.

## The least a created table and sheet hold

Found for PYB-276 on 2 November 2026 in Numbers 15.4, by removing one group at a time from
what pybers wrote and confirming each removal before the next. Every rung was
`20-formula-shapes` with two created tables holding cross-table formulas and two created
sheets. Numbers opened each rung, one value was typed, and the document was saved, then
the saved file was compared with what was sent: each created table's `table_id` and owner
family, the formulas' values before and after the edit, and every field of every created
archive.

**A field Numbers restores as it would write it is derivable, and pybers omits it. A field
Numbers leaves absent, or restores with another value, is state, and pybers writes it.**
Numbers raises no warning either way, so only the comparison tells them apart.

### What a created table holds

| archive or field | why it is written |
| --- | --- |
| `TableInfoArchive.super` and `tableModel` | required by the schema |
| `geometry.flags` 3 and `exterior_text_wrap` | restored at 0, and with a margin of 0 rather than 12 |
| the model's required fields, `table_name`, sizes and `table_id` | required, and `table_id` specifies the owner family |
| `header_rows_frozen`, `header_columns_frozen` and both `repeating_header_*_enabled` | left absent, so a header row added later would neither freeze nor repeat |
| every style slot the theme's preset fills | the category, label and pivot slots were left absent |
| `base_column_row_uids` and its map | pybers keys every line's identity on it |
| `table_style_preset`, weak | specifies the preset the reset styles vary |
| two header buckets and the first tile | required by the data store |
| the string, style, formula and pre-BNC format lists | required by the data store |
| the control-spec list | without it Numbers opened clean and dropped every formula in the table |
| the BNC format list | pybers specifies a value's Automatic format in it |
| the owner of kind 1: uid, internal id, kind and `formula_owner` | the identity `table_id` specifies |
| the three reset styles, whole | each property is the reset, and `pybers-base` without `tabs` was recounted to 56 overrides |

### What a created table leaves to Numbers

Each group was absent from the rung named, and Numbers rebuilt it on save on the table's
own owner base, adding no owner and changing no field pybers sent.

| rung | group |
| --- | --- |
| 1 | `field_infos` on every created archive |
| 2 | every optional nested message left empty |
| 3 | every optional scalar at its schema default, but those the table above holds and every coordinate's `row`, `column` and `owner_index` |
| 4 | the summary model and its 17 archives, rebuilt identical on the owner at base + 9 |
| 5 | the category order and its UID map |
| 6 | the category owner, group-by and group node, rebuilt as base + 8 onto the owner of kind 8 |
| 7 | the hidden states at base + 4 and base + 11, their formula owners and filter sets |
| 8 | the sort rule tracker and `sort_order` |
| 9 to 11 | the ten owners besides kind 1, their tiles, and every model field specifying them |
| 12 | the rich-text, comment, conditional-style, formula-error, import-warning and multiple-choice lists |
| 13 | the title and caption standins, the title still hidden |
| 14 | the layout cache |
| 15 | the stroke sidecar |
| 16 | the ranges and empty dependency sets of the owner of kind 1 |
| 17 | the header name manager's slot |
| 18 | the table's sidebar node |
| 21 | `storage_version_pre_bnc`, restored as 4 |

**An absent default is not the schema's default to Numbers.** With `row: 0` and `column:
0` absent from the group-by's coordinates, Numbers rebuilt the whole registration onto
other coordinates, so a coordinate is always written.

**A merge pybers writes into a created table states the merge owner.** The model carries
no `merge_owner` until a table holds a merge, and `merge_owner.owner_id` is required, so
the merge writer states it at base + 5 with the first merge. Numbers kept it and the merge
with no owner of kind 5 registered.

### What a created sheet holds

The name, the style, the reset's page setup and six empty header and footer storages.
`is_autofit_on` and `show_page_numbers` are written although false, since Numbers read
either absent as true and printed the sheet scaled with page numbers. The storages are
written because Numbers rebuilding them put a page number in the center footer. The
guides (rung 19), and `page_order`, `layout_direction`, `uses_single_header_footer` and
`should_print_comments` at their defaults (rung 3), are left to Numbers.

**A created archive takes the version Numbers writes its type at**, one per type across
all 187 documents, measured on 2 November 2026, with two exceptions. A BNC data list, the
control-spec and format lists, carries (3, 2, 10) where the others carry (1, 0, 5). The
model carries (10, 0, 3) in the six documents built from `45-columns-over-255`, 300
columns, and `58-buckets-base`, 100,000 rows, and (3, 2, 10) everywhere else. pybers
writes (3, 2, 10) for every created model. Numbers opened a created table of 300 columns
and one of 100,000 rows written so, computed the formulas typed into each, kept both
identities, and saved both models at (10, 0, 3) itself, measured on 2 November 2026.

`tests/test_creation_floor.py` compares a created table with `48-table-inserted` and a
created sheet with `49-sheet-inserted`, field for field, and pins every omission above.

## The least a document holds

Found for PYB-261 on 2 November 2026 in Numbers 15.4, from `96-sheet-without-table`, one
sheet and no table in 13 members and 548 archives. A candidate holding the fewest that
might suffice was built first, then each item left in it was removed alone. Every
reference to a removed archive was stripped from the bodies holding it, the archives
nothing reached were collected, and the package metadata was rebuilt to match. A rejection
is an alert that the document cannot be opened right now because Numbers could not read
it.

**Opening a document is not using it.** The least document Numbers opens, below, crashed
Numbers the moment a person inserted a table or a text box. The floor a created
document holds is therefore the one in which a table, a text box, a shape, a line, a chart, a PNG
image and an SVG can each be inserted through the helper's `drawableAdd` and `tableAdd`
steps and the document saved, with no alert and no crash.

### What opening needs

**A document of 8 archives in 4 members opens, 2,485 bytes.**

| member, archive or field | why it is kept |
| --- | --- |
| `TN.DocumentArchive` and its four references | required by the schema |
| `TN.SheetArchive`, its name alone | pybers' floor of one sheet holding no table, since Numbers opened and saved a document holding none |
| `TN.ThemeArchive` and 27 `color_presets` | rejected with 26 or fewer, and opened with 27 all black, so the count is read and the colors are not |
| one empty `TSK.TreeNode` | `sidebar_order` is required by the schema |
| `TSS.StylesheetArchive` and `is_locked` | Numbers crashed when `is_locked` was absent |
| two empty `TSWP.ShapeStyleArchive`s, `drawingline-0-drawinglineStyle` and `svgimport-0-shapestyle` | rejected when either is absent, or absent from `identifier_to_style_map`, so Numbers looks each up by that name |
| `TSP.PackageMetadata`: `last_object_identifier`, two components and `read_version` | rejected when `read_version` is absent |
| one member outside `Index/` | rejected when every member is under `Index/` |

The member outside `Index/` can be anything. Numbers opened `DocumentIdentifier` holding a
fresh UUID, the same file empty, an empty `Metadata/Placeholder` and an empty `Placeholder`
at the root, first in the zip or last, and rejected an empty `Index/Placeholder`.

Numbers opened each of these absent: the previews, `Properties.plist`,
`BuildVersionHistory.plist`, the view state, annotation author storage, document metadata
and calculation engine components, the custom format list, the function browser state,
every theme preset and every style nothing references, the sheet's guides, headers and
footers, every print setting on the document and the sheet, the document's flags,
`template_identifier` and `document_language`, the theme's identifier, the stylesheet's
other flags, every field of both shape styles, and the metadata's `write_version`,
revision, file format version, save tokens and UUID maps. Three locale fields,
`locale_identifier`, `creation_locale_identifier` and `formatting_symbols`, each opened
absent too, and are kept because a creation states its region.

On save Numbers rebuilt 79 archives in 13 members, and chose US Letter, 72 pt margins,
automatic scaling and page numbers for a sheet holding no print setting. pybers writes
the reset's page setup instead, with fit to page off, and leaves the page size to
Numbers.

### What inserting needs

Each insertion draws on the theme's presets. With none, inserting a table, text box,
shape or line crashed Numbers, and a chart was rejected. Removing one kind of preset at a
time from a floor holding all of them:

| preset kind | without it |
| --- | --- |
| table style | inserting a table crashed Numbers |
| chart | inserting a chart was rejected, `AppleEvent handler failed` |
| shape, line and text box style | inserting that object crashed Numbers |
| image style | inserting an image was rejected, `Unsupported item` |
| SVG import style | an SVG was inserted and saved, so it is not kept |

Movie, caption, list, character, paragraph and drop cap presets passed when removed, but
nothing the helper does exercises them, so a created theme keeps one of each.

**One preset of each kind is enough**, against Numbers' six of most. Every style stripped
to its references, its identifier and its name gone too, passed every insertion, but a
person's later actions need more, below. The table preset's 34 slots
may name one table, one cell and one paragraph style between them, Numbers itself sharing
one paragraph style across three header and footer slots, and one paragraph style may
serve every text slot of the table preset. A chart's text is never one a table shares,
below. A chart preset keeps Numbers' list lengths, two value axes, one category axis,
six series and 30 paragraph styles, one style shared along each. Cutting each list to one also passed, but a chart may reach an
entry by position, and no insertion here turns on a title or adds a seventh series.

**A created document offering one preset of each kind is 57 archives**, 41 of them
styles. pybers builds it in `document/_theme.py`: the table preset carrying the reset
with every text slot naming `pybers-base`, the chart preset centered text of its own,
and every style Numbers looks up by key, below. Numbers 15.4 inserted a table, a shape,
a text box and a line into one through AppleScript on 16 November 2026, and the
maintainer inserted a chart, an image and an SVG by hand the same day.

**Each drawable preset states the look the Blank theme's first one does**, read into
`presetStyles` by `tools/local/themestyles_extract.py`: 14 properties for a text box and
a shape, 10 for a line, 7 for a drawing line, 4 for an image and 1 for a movie. Each
count includes the preset's paragraph style, which a new drawable's text takes, so pybers
gives a text box and a line `pybers-prose` and a shape `pybers-label`. Numbers saved all
six unchanged (99b, remade 16 December 2026).
The maintainer inserted a text box, a shape and a line into a created document by hand
the same day, and each took its preset's look and text style.

### What a person's later actions need

**A root style states what Numbers states on every root style of its type.** Measured on
3 November 2026 across every fixture and measurement:

| style | properties every root style states |
| --- | --- |
| sheet | 2, its fill and tab color |
| table | 62, the strokes and layout of every section |
| chart series | 113 in its properties extension, and two flags |
| chart | 22, and one flag |
| list | 4 |
| chart axis, legend and reference line | 3, 4 and 4 |
| media | 1, its stroke |
| paragraph | 59 on nearly every one, which `pybers-base` states |
| shape, character, cell and drop cap | none |

A created sheet stating no fill opened and took insertions, then drew dark under the dark
appearance and crashed Numbers when a person changed its background and undid the change.
Filled white, it did neither. A table style stating only the reset's three properties
showed alternating rows ticked and an empty outline menu. Stating all 62, valued as the
Blank theme states them, with the reset's visibility and banding off, it showed no
banding, an outline of None and every outline choice.
`tools/local/themestyles_extract.py` reads these from the documents into
`src/pybers/_generated/themestyles.py`, and a test holds the two together.

The table network is written as one message at version (2, 4, 0). Numbers writes a
second message beside it, the first 11 slots at (2, 0, 0), and field infos marking the
newer slots, and needs neither.

**A created document's first table creates its calculation engine.** A document holding
no table needs none, and Numbers builds one on save. pybers writes an engine holding an
empty dependency tracker and an empty dirty list, in a component of its own named
`CalculationEngine`, with the document root specifying it, before registering the table's
owner. Numbers opened a created document holding a table so made, kept the table's
identity, and computed `=A1*3` as 6 and `=SUM(A1:B1)` as 8 from the 2 in `A1`,
measured on 2 November 2026. Numbers itself names that member `CalculationEngine-<id>` in 16 of
the 188 documents.

**A created document's archives start at identifier 100.** Numbers-made documents use
nothing between 3 and 999 but 71, the document metadata. A created theme at 4 and
stylesheet at 6 opened, and Numbers saved them renumbered from 100, the stylesheet's
component becoming `DocumentStylesheet-102`. Numbered from 100 they were kept, and only
the empty sidebar root was replaced, as Numbers rebuilds the sidebar.

**Removing every optional member at once is rejected even though each opens alone.** It is
the one member outside `Index/` that was missing, since keeping any of the three
`Metadata` files restored it.

**The stylesheet lists styles it does not declare.** Its `styles` held five character
styles that only the theme's presets declare in `object_references`, so dropping the
presets left those entries specifying nothing. Numbers opened that without complaint, which is
why only the comparison of every body reference found it.

## What Numbers adds or rewrites on opening a created document

Measured for PYB-292 on 16 November 2026 in Numbers 15.4, by opening a created document,
reading `alignment of cell` through AppleScript, saving it with no edit, and comparing
every archive. `99-cell-fill-in-a-created-table` holds what Numbers added to a created
theme whose chart preset named `pybers-base`, and `99b-created-document-saved-unedited`
the composition below, saved with nothing added or rewritten.

**Numbers centers the text style a chart preset names.** On opening, it sets that
paragraph style's `alignment` to center (2) and `show_in_bookmarks_list` to false. The
change lands on the style rather than the slot, so a created theme whose chart preset
named `pybers-base` drew every table cell centered, and saved `pybers-base` at alignment
2. Every cell of such a document read `center`, and read `auto align` once the chart
preset named a style of its own. Numbers' Blank theme gives its chart preset 30 such
styles, `chart-0-paragraphStyle_0` to `_29`, each centered. A created chart preset names
one, the reset's text centered and out of the bookmarks list, which Numbers keeps.

**Numbers looks up 17 styles by key and builds each one missing.** They are
`text-0-liststyle-None`, `paragraph-style-default`, nine
`stickyComment-0-paragraphstyle-<size>` styles at 12, 13, 14, 15, 16, 18, 22, 24 and 28
pt, `stickyComment-0-shapeStyle`, `equation-0-imageStyle`,
`captions-0-shapestyle-Object Title` and `captions-0-shapestyle-Object Caption`, all in
the stylesheet's `identifier_to_style_map`, and `drop-cap-style-default` and
`sheet-0-sheetStyle` in its `styles_for_10_0` map. A style holding one of the last two
keys but listed in the top-level map is not found, and Numbers adds another. What
Numbers builds is not what its Blank theme holds: `paragraph-style-default` is
Helvetica 12 pt named `Free Form` where Blank's is Helvetica Neue 11 pt named `Default`,
the list indents by 18 pt rather than 36, and each caption names `pybers-base`, since
the caption paragraph styles Blank's name are absent. pybers builds each as the Blank
theme states it, read into `keyedStyles` by `tools/local/themestyles_extract.py`, and a
caption's paragraph style as `pybers-base`, except that `paragraph-style-default` states
the font, size, color, line spacing and indents `pybers-base` states, so text with no
style of its own looks like text in a pybers table. Numbers keeps all 17, `Default`'s
values included (99b, remade 16 December 2026), but clears `show_in_bookmarks_list` on
`paragraph-style-default`, which pybers builds cleared.

**Numbers recounts a root style's `override_count` from the properties it states.** A
media style stating its stroke alone with a count of 4 was saved at 1, and the table
style stating 62 properties with a count of 63 at 62. Each count in `themeStyles` is
therefore the number of properties pybers keeps, not the Blank theme's.

**Numbers drops a variation stating only what its parent states.** The reset's table
and cell variations restated a created theme's root styles, which carry the reset
already, so Numbers removed both and pointed the table model's slots at the roots. A
table pybers adds names the root style wherever the variation would restate it.

**Numbers completes the theme and the stylesheet.** It adds six `gradient_fill_presets`
and eight `shadow_presets` of its own, gives the theme an `svg_import_style_presets`
entry naming `svgimport-0-shapestyle`, the chart preset a `uuid`, the table network
`preset_id: 0` and the stylesheet `can_cull_styles: true`, and keeps the stylesheet's
`styles` in identifier order and each map in key order. pybers builds each, the
presets as the Blank theme states them. A created document saved unedited then differs
only in what the sections above record Numbers rebuilds on every save: the sidebar,
the calculation engine's owners and tiles, the data lists, the view state and the
document's own flags.

`tests/test_document_create.py` fails when a created document lacks a key
`99-cell-fill-in-a-created-table` holds, or when `99b-created-document-saved-unedited`
holds any style, stylesheet, theme, preset or network the golden it was saved from does
not hold identically.

## A created theme's own text styles, each in Seravek

`pybers-base` is Seravek Regular stating `lining-nums tabular-nums`. Seravek's own
numerals are lining and proportional, so numerals in a column align only when `tnum` is
stated, and `Default` states the same pair beside the font it copies from `pybers-base`.
`pybers-prose` states `oldstyle-nums proportional-nums common-ligatures` and
`pybers-heading` states `lining-nums proportional-nums`, each otherwise `pybers-base`'s
text. `pybers-label` is white, centered Seravek Medium with the heading's numerals, as the
Blank theme's `Label` is white, centered and medium. The theme offers all four as
paragraph presets, and `pybers-all-caps` and
`pybers-small-caps` as character presets after `None`. findings-04-text.md records why
Seravek, and what Numbers drew of each style.

