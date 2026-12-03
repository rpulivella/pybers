# Cell styling: borders, fills and alignment

How a cell gets its borders, its background and its alignment, three subsystems that turn
out to share almost nothing.

Part of [FINDINGS.md](FINDINGS.md), which indexes every topic.

---

## Alignment is split across TWO style types, and the STYLE list is heterogeneous

From `30-style-align`. The `STYLE` data list does not hold one kind of thing:

```
key 1  TSWP.ParagraphStyleArchive     key 2  TST.CellStyleArchive
key 3  TSWP.ParagraphStyleArchive     key 6  TST.CellStyleArchive
```

**Horizontal alignment is a paragraph property. Vertical alignment and text wrap are cell
properties.** A cell needing both references both, which is why cell records carry a variable
number of style references:

```
refs=(5,1)        all defaults, no style of its own
refs=(1,5,1)      one paragraph style      h: left
refs=(6,1,5,1)    a cell style AND a paragraph style    h: left, v: middle
```

This is what the flags bitmask on a cell record gates, not one style slot, but several, of
different kinds. That resolves the variable-length tail that had been unexplained since the
value fixtures.

### The alignment enum has NO usable names, so the fixture is the authority

Apple's compiled descriptor carries placeholders:

```
enum TextAlignmentType { TATvalue0 = 0; TATvalue1 = 1; TATvalue2 = 2; TATvalue3 = 3; TATvalue4 = 4; }
```

Established by measurement instead, from a fixture that labels each cell with what it shows:

```
alignment 0 = left      alignment 2 = center      alignment 4 = auto
alignment 1 = right     alignment 3 = justify
```

**1 is right and 2 is center**, although the Text inspector shows center before right. **4 is
auto**, which aligns by content: in `105-named-styles-base` `Table Style 2` stores 4, and
the Text inspector shows its fifth alignment button, auto, selected. Every theme paragraph
style there stores 4 but `Caption`, `Label`, `Label Dark`, `Object Title`, `Object Caption`
and `Table Title 1`, which store 2, center.

**Horizontal "auto" is the ABSENCE of a paragraph style**, not a value, the auto cells carry
no paragraph reference at all. Same for vertical top and wrap-on: they are defaults expressed
by omission.

Vertical alignment on the cell style:

```
0 = top (default, never written)    1 = middle    2 = bottom
```

**Where a schema gives placeholder names, only a labeled fixture can supply meaning.** That
makes fixtures the source of truth for parts of this format, not merely a check on it.

## The cell owns its box, the paragraph owns its text

`31-style-inset-2pt` adds insets and the indent controls sitting beside them in the UI, and the
split matches what `30` found for alignment:

```
key 2  CELL       padding  L2 T2 R2 B2
key 3  CELL       padding  L0 T0 R0 B0
key 4  PARAGRAPH  first_line_indent 18.0
key 1  PARAGRAPH  first_line_indent 18.0, left_indent 18.0
key 5  PARAGRAPH  first_line_indent 18.0, left_indent 18.0, right_indent 18.0
```

The rule that now covers every styling fixture:

| the CELL owns | the PARAGRAPH owns |
|---|---|
| `padding` (the inset) | `alignment` |
| `vertical_alignment` | `first_line_indent`, `left_indent`, `right_indent` |
| `text_wrap` | `fill` (the paragraph background) |
| `cell_fill` | |

**Everything is points.** An indent entered as `0.25in` stores as `18.0`, which is 0.25 x 72.
Inches, and any other unit the UI offers, are a display convenience with no presence in the
file.

**A 4pt inset is the default and needs no per-cell style**, the 4pt cell carries no cell
style key of its own, where the 2pt and 0pt cells do. The value is not absent from the
document, though: the built-in styles carry `L4 T4 R4 B4` explicitly, 3,366 times. The
default lives in the inherited style and the cell simply declines to override it.

**Setting a property back to what the cell inherits removes the override.** Measured for
PYB-265 on 12 November 2026 in `98c-cell-box-sections`: C1, a header cell given a 6pt inset and then
4pt again, and D1, its wrap cleared and checked again, each hold no cell style. **No Fill is stored where it overrides**: B1, a header cell
given No Fill, specifies a variation of the header row style holding an empty `cell_fill`, which
covers the header's gray.

**A variation never inherits from a variation.** None of the 275 cell style variations and
182 paragraph style variations in the documents Numbers made has a variation as its parent,
and a table whose section style is a variation flattens instead. Measured for PYB-265 on
13 November 2026 in `99-cell-fill-in-a-created-table`, a table pybers created, whose body style
is the reset's variation stating `text_wrap: false`: A1, filled by hand, specifies a variation
of the theme's root cell style stating the fill and `text_wrap: false` both, with an
`override_count` of 2. The same save dropped the five cells' styles pybers had written as
variations of the reset's variation, and their entries, and neither Numbers nor Quick Look
drew those fills.

**Numbers ignores the properties of a style whose `override_count` says it states none.**
Measured for PYB-265 on 13 November 2026. The root cell style `pybers.create` composed stated an
empty fill, 4pt padding, top alignment and no wrap with an `override_count` of 0, and every
cell inheriting it drew its text in the middle while the inspector and AppleScript reported
top. Raising the count to 4, the number of properties stated, drew the same cells at the top.
Each root and variation cell style Numbers writes states a count equal to its properties:
`tableCell-0-bodyStyle` 4, a fill alone 1, a fill copied beside a section's `nowrap` 2.

**A side of zero is omitted**, so `0/0/0/0` stores as an empty `padding {}`, which is how the
`0pt` cell of `31` holds it. A reader takes a missing side as zero.

**Padding Numbers writes is uniform; padding it imports need not be.** Measured for PYB-265 on
12 November 2026 across the 258 documents in the tests: 26,638 cell styles, 25,764 of them carrying
padding. Every style Numbers composed holds one value for all four sides, which is the single
value the UI offers. The 32 exceptions are the table styles of a table imported from Excel,
`22e-merge-imported` and the documents made from it, holding `L2 T0 R2 B2`.

That leaves an open **write** question rather than a read one. `PaddingArchive` has four
independent floats, so pybers is able to emit `L2 T0 R4 B8`; whether Numbers honors it,
normalizes it, or rejects the file cannot be known until such a file exists. It is recorded
here so the capability is not assumed in either direction.

## Borders: THREE separate mechanisms, and none is built on the others

`29-style-border` carries five tables, each using a different border feature. The result
contradicts the reasonable guess that the table-level controls are convenience wrappers that
write ordinary cell borders. They are not.

```
Table 1              per-cell borders     8 strokes in the sidecar
Table 1-1            table outline 2pt    0 strokes
Table 1-1-1          gridlines on         0 strokes
Table 1-1-1-1        gridlines off        0 strokes
Table 1-1-1-1-1      alternating rows     0 strokes
```

| mechanism | stored in |
|---|---|
| per-cell borders | `TableModelArchive.stroke_sidecar` |
| gridlines and outline | `TableStyleArchive.table_properties.{v,h}_strokes_visible`, `table_border_visible` |
| row and column banding | `TableStyleArchive.table_properties.banded_rows`, `banded_fill` |

**Cell styles carry no strokes at all.** `CellStylePropertiesArchive` defines `top_stroke`,
`right_stroke`, `bottom_stroke` and `left_stroke`, and not one cell style in this fixture sets
any of them. Borders do not travel with a cell's style.

### The stroke sidecar is run-length layers per side

```
left_column_stroke_layers    one layer per COLUMN, runs indexed by row
right_column_stroke_layers   one layer per COLUMN, runs indexed by row
top_row_stroke_layers        one layer per ROW,    runs indexed by column
bottom_row_stroke_layers     one layer per ROW,    runs indexed by column
```

Each run carries an origin, a length, an `order`, and a stroke with width, color and a dash
pattern. **The layers are sparse**: an edge no one has touched has no run, and a line with no
run has no layer, as `61-move-styles-base` holds four layers for one bordered cell. An edge
set to No Border holds a run of width `0` with a `TSDEmptyPattern`, which is a different state
from no run at all, because it hides what the table would draw there.

Verified against the fixture: a 3pt top border on B1 is `top_row` layer 0 at column 1; a 0.5pt
blue right border on C1 is `right_column` layer 2; a dashed bottom on D1 carries
`dash[1, 1]`; a dotted left on E1 carries `dash[0.001, 2]` with a round cap.

### Which line an edge displays

Measured 16 November 2026 from the preview each of these documents stores, which Numbers renders as
it saves, so it shows what Numbers drew rather than what pybers would.

**A run prevails over the gridline and the outline at its edge, an empty one included.**
The `Borders` table of `57-structure-refusals-base` covers every edge with empty runs and
shows no gridline, while its four siblings, sharing its table style and holding no runs,
show every one. All five tables of `29-style-border` descend from one whose every edge was
set to No Border, so the table labeled for a 2pt outline draws none, and the one labeled for
gridlines draws none either.

**Of two disagreeing facing strokes, Numbers draws the one with the higher `order`.**
`63d-fill-border-base` stores C3's right edge as red 3pt at order 10 and D3's left edge as
green 5pt at order 13, and the shared edge is green. `order` rises with each border edit,
with gaps, and `StrokeSidecarArchive.max_order` holds the highest issued, so a stroke pybers
writes takes `max_order + 1` to prevail.

### One line between two cells is stored TWICE

This is the part worth knowing before writing anything.

The border between F1 and G1 appears as **both** F1's right stroke and G1's left stroke. The
border between H1 and H2 appears as **both** H1's bottom and H2's top. A single visual line is
two independent stored strokes on the facing edges.

**Numbers writes only the edges of the cells selected.** A border drawn around D3 in `63d`
left C3's facing edge as it was, so a disagreeing pair is an ordinary document state, settled
at draw time by `order`. Reading has the mirror problem: a border reported from one cell's
perspective may or may not be matched by its neighbor, and those are different document
states.

**A cell beside a bordered neighbor reads Multiple as its line style.** In `100b-lines`, C1
sat beside B1's dashed right edge and read Multiple, and one edit at 5 pt kept C1's left edge
dashed and made its other three solid, all at order 7. That the inspector reads the
neighbor's facing stroke as the cell's own is inferred from this one case, not measured.

### The Border control: nine positions, each a selection

Measured 17 November 2026 in `100b-lines`. A button chooses which edges the next line style,
width or color applies to, and writes nothing on its own. Each block was a 2×2 range given
the solid line, and each choice wrote one `order`:

```
Outline          the range's outer edges          Left Border     the left edges
Inside Borders   every inner line                 Center Borders  the inner vertical lines
All Borders      outer edges and inner lines      Right Border    the right edges
Top Border       the top edges                    Middle Borders  the inner horizontal lines
                                                  Bottom Border   the bottom edges
```

**An inner line is written to both facing edges, an outer edge to the selected cell only.**
Inside, Center, Middle and All Borders each wrote the pair at one order, and no button wrote
a cell outside the range.

### The stroke a line style takes

Measured 17 November 2026 in `100b-lines`. A cell with no border shows **No Border** as its line
style, and choosing the solid line with nothing else changed writes **0.35 pt, black, sRGB,
alpha 1, solid, butt cap, miter join**, the gridline's own stroke, so the cell looks
unchanged. A color with an opacity stores its alpha: `rgb 1, 0, 0, a 0.5` in `srgb`.

**Cell border dashes are multiples of the width**, as `43-stroke-dashes` measured for
shapes. Dashed stores `[2, 2]` at 1 pt and at 5 pt, and dotted `[0.001, 2]` with a round cap
and round join at both.

### The table style has more than sixty stroke slots

Beyond the visibility flags, `table_properties` carries header row, header column, footer,
body horizontal and vertical strokes, five levels of category strokes, and a set of pivot
variants. The border vocabulary is large and almost all of it is **band-level** rather than
cell-level, consistent with the earlier finding that styles exist per band and not per row
or column.

### What each Gridlines and Table Outline control sets

Measured 17 November 2026 in `100b-lines` and `101b-outline`, on tables with one header row, one
header column and one footer row. Each control writes a variation of the root table style
overriding only what it lists, and a choice equal to the root writes nothing.

| control, as its tooltip or menu names it | writes |
|---|---|
| Show or hide horizontal gridlines in body columns | `h_strokes_visible` |
| Show or hide vertical gridlines in body rows | `v_strokes_visible` |
| Show or hide horizontal gridlines in header columns | `table_hc_divider_visible` |
| Show or hide vertical gridlines in header rows | `table_hr_divider_visible` |
| Show or hide vertical gridlines in footer rows | `table_footer_divider_visible` |
| Table Outline, a line style or width | the five `*_border_stroke` |
| Table Outline, None | `table_border_visible` false, keeping the five strokes |
| Table Outline, Default Table Style | removes the variation, back to the root |
| Outline Table Title | `table_name_border_enabled` on `TableModelArchive` |

No control sets `hr_separator_visible`, `hc_separator_visible` or `footer_separator_visible`.
The root style states a solid 0.35 pt outline with `table_border_visible` true and the menu
reads None over it, so choosing the solid line at 0.35 pt writes nothing. The dashed outline
stores `[2, 2]`, and the dotted one `[0.001, 2]` with a round cap and a **miter** join, where
a cell's dotted border has a round join.

`29-style-border` reads the same way: the table labeled for gridlines on holds the 2pt
outline with `table_border_visible` false, which is the outline set and then set to None.

**Three more lines draw inside a band and no control names them.** Seen 17 November 2026
in Numbers 15.4 rendering `00-created-table-lines-deep-bands-by-pybers`, a table of two
header rows, two header columns and two footer rows with one stroke set red at a time:
`header_row_horizontal_stroke` draws between two header rows across every column,
`footer_row_horizontal_stroke` between two footer rows, and
`header_column_vertical_stroke` between two header columns in the body rows. Each shows
in the reset, which hides the body's gridlines, so no visibility flag governs it. Where two
bands meet, the row band's lines prevail: a header row's vertical gridlines cross the
header columns' separator, and its horizontal ones cross the header columns.

Tables that only change a table-level setting show it as an override list on a variation
style, `Table 1-1-1-1` sets exactly `v_strokes_visible`, `h_strokes_visible` and
`table_border_visible`, the same parent-plus-override pattern seen in sheet tab colors.

## Banded rows paint the body, beneath every fill

Measured 18 November 2026 in Numbers 15.4 from `102b-bands-on` and
`103b-bands-one-header-on`, each `Alternating Row Color` turned on with its color as
offered, read from the preview Numbers saved with each.

- **Turning banding on writes a variation of the table's root style stating
  `banded_rows` true and nothing else.** `banded_fill` is inherited from the root, the
  Blank theme's sRGB 0.960 gray. Every table in every fixture stores a `banded_fill`
  beside `banded_rows` false, and `70-retirement-template-15-4` keeps its root's fill
  beneath a variation turning banding off, so banding turned off keeps its fill.
- **A band's fill is a color, its alpha included.** The `Alternating Row Color` well
  offers no gradient, image or None, as a person found in Numbers 15.4 on 18 November
  2026, and `103c-bands-translucent`, recolored to `#ff3b30` at 50% opacity, stores
  that color at alpha 0.5 in a variation stating `banded_rows` and `banded_fill`.
- **The band counts from the first body row**, which is unbanded, and every second body
  row is banded, with one header row in `103b` and with two in `102b`.
- **A merge shows its anchor's band across every row it spans.** In `104b-bands-merged-on`,
  B2:B3 and D4:D6, anchored on unbanded rows, show no band on their banded rows, and
  C3:C4, anchored on a banded row, shows the band on its unbanded one.
- **A footer row takes no band.** `102b` places its footer row where the band falls, and
  it shows none, though the footer section states `FillNone` exactly as the body does.
- **A cell's own fill prevails over the band**: a color and a gradient show unchanged on
  banded rows. The body section states `FillNone` and still bands, so a section's stated
  No Fill does not hide the band.
- **A header row or header column takes no band, filled or not.** In a Blank theme
  table each shows its own section fill. In `00-created-rows-banded-by-pybers`, whose
  created table fills no header, Numbers 15.4 draws no band in the header column or the
  footer row on a banded position, confirmed 18 November 2026.
- **No body cell states No Fill.** Choosing it on a cell holding a color removes the
  color and states nothing, E3:E8 of `102-bands-base`, and on a cell holding none it
  writes nothing, since the body section already states `FillNone`. pybers drops the
  same request, so a body cell beneath the band always shows it.

## A fill is a three-way union

From `28-style-fills`, which carries ten variants in one row. A cell's style reaches
`cell_properties.cell_fill`, a `TSD.FillArchive` holding exactly one of:

```
color       a single flat color
gradient    an ordered stop list
image       a reference to image data, plus placement and tint
```

The cell style itself is reached through the `STYLE` data list, `refs[0]` on the cell record
is the style key. The cell labeled "No fill" has **no style reference at all**: its record is
two references where the others are three. Absence of a style is how "no fill" is expressed,
not a fill archive saying nothing.

## Color carries a COLOR SPACE, and it varies within one gradient

This is the finding that changes the model:

```
stop 0    model: rgb   rgbspace: srgb   headroom: 1
stop 1    model: rgb   rgbspace: p3     headroom: 1
stop 2    model: rgb   rgbspace: p3     headroom: 1
```

Three stops of a **single gradient**, two color spaces. A model storing `(r, g, b, a)` floats
would silently shift color, because 0.5 red in sRGB is not 0.5 red in Display P3. `rgbspace`
and `headroom` are part of the value, not metadata about it, and `model` allows for
non-RGB spaces this fixture has not exercised.

Anything in pybers representing a color must carry the space, and must not convert between
spaces silently. Converting is a decision a caller makes, not a side effect of reading a file.

## Numbers stores RGB, whichever slider chose the color

`TSP.Color` defines three models, `rgb`, `cmyk` and `white`, and Numbers writes only the
first. `97b-color-panel-sliders` holds one fill per slider of the color panel, chosen by
hand in Numbers 15.4, and each row 1 cell stores:

| Cell | Chosen with | Stored model and space | Stored r, g, b | Alpha |
|---|---|---|---|---|
| `A1` | Gray Scale, Brightness 0% | `rgb`, `srgb` | 0, 0, 0 | 1 |
| `B1` | Gray Scale, Brightness 50% | `rgb`, `srgb` | 0.5, 0.5, 0.5 | 1 |
| `C1` | Gray Scale, Brightness 50%, Opacity 50% | `rgb`, `srgb` | 0.5, 0.5, 0.5 | 0.5 |
| `D1` | RGB, sRGB IEC61966-2.1, 0 0 0 | `rgb`, `srgb` | 0, 0, 0 | 1 |
| `E1` | RGB, sRGB IEC61966-2.1, 255 128 0 | `rgb`, `srgb` | 1, 0.501960814, 0 | 1 |
| `F1` | RGB, Display P3, 255 128 0 | `rgb`, `p3` | 1, 0.501960814, 0 | 1 |
| `G1` | RGB, Generic RGB, 255 128 0 | `rgb`, `srgb` | 1, 0.501960814, 0 | 1 |
| `H1` | CMYK, Generic CMYK, 0 0 0 100 | `rgb`, `srgb` | 0.103640832, 0.0991537645, 0.0975294784 | 1 |
| `I1` | CMYK, Generic CMYK, 100 0 0 0 | `rgb`, `srgb` | 0, 0.640511453, 0.855992138 | 1 |
| `J1` | HSB, 30 100 100 | `rgb`, `srgb` | 1, 0.5, 0 | 1 |

The table and two further checks establish:

- **A gray has no model of its own.** The Gray Scale sliders store three equal components,
  so `A1` and `D1` are the same color, and a gray in the file cannot be told from an RGB
  color with equal components.
- **A CMYK color is stored converted.** Its ink values are gone from the file,
  so `H1` is a dark gray rather than black, and it stays a different color from `A1`
  because their RGB values differ, never because their models do.
- **Of the three RGB profiles measured, sRGB and Display P3 are kept.** `F1` keeps its
  numbers and specifies `p3`. `G1`, labeled Generic RGB, holds the same bytes as `E1`.
- **Numbers holds a `cmyk` or `white` color as RGB by the time it exports or saves one.** On
  6 November 2026 a copy of `97b` had five fills rewritten by a script, `B1` to `white`
  `0.5`, `C1` to `white` `0.5` at alpha 0.5, `H1` to `cmyk` `0 0 0 1`, `I1` to `cmyk`
  `1 0 0 0` and `J1` to `white` `0`, then was exported to PDF and saved from Numbers 15.4.
  The PDF specifies only ICC profiles of three components and no `DeviceGray` or
  `DeviceCMYK`, drawing `cmyk` `0 0 0 1` as `0.1036408 0.09915376 0.09752948`
  and `white` `0.5` as `0.5 0.5 0.5`, the values the sliders store, and the save stores
  those RGB values. A Display P3 fill reaches the PDF with its own profile and numbers. The
  rewritten copy is pybers' work and so no measurement, and is not kept.
- **Every color in the archives pybers parses across the test documents is `rgb`**, in
  `srgb` or `p3`, with a headroom of 1, and every component and alpha lies from 0 to 1.
  Theme slots agree, which is why a created document's palette and sheet fill are stored
  the same way.

**AppleScript reads a cell's fill converted to Generic RGB, its alpha dropped.** Measured
for PYB-265 on 13 November 2026 against a copy of `97b` in Numbers 15.4. A cell's
`background color` is three integers from 0 to 65535, and its scripting dictionary states
no color space and no alpha for a cell, so `B1` and `C1` read alike. AppKit's conversion of
each stored color to `NSColorSpace.genericRGB` reproduces every row 1 reading within 1:
`B1` reads 27830 for sRGB 0.5, `E1` 64831, 27359, 2086, `F1` 65535, 24525, 0, and `K1`, no
fill, reads `missing value`. A check of a fill through AppleScript therefore converts the
stored color the same way, and leaves alpha to the eye.

## Gradients

```
type          Linear or Radial
stops[]       each with color, fraction, inflection
opacity
advancedGradient
anglegradient { gradientangle }     radians
```

`fraction` is the stop's position from 0 to 1. **`inflection` is the midpoint handle between
this stop and the next**, the control that makes a gradient non-uniform. It defaults to `0.5`,
and the "advanced" fixture carries `0.153` on its first stop. A reader that ignored
`inflection` would render every gradient as evenly distributed and look approximately right,
which is the worst kind of wrong.

Radial and linear share the same structure; only `type` and the angle differ.

## Supplied images become zip members, stored once and shared

`28` was extended with a real 1024x1024 PNG used across six fills. It appears as a **new zip
member**:

```
Data/tile-pattern-16.png    239,547 bytes
```

Three things follow, all verified.

**The bytes are stored unmodified.** The embedded member is byte-identical to the source PNG
by SHA-256, Numbers does not re-encode, resample or strip it. An image survives a round
trip exactly, provided the member is carried through untouched.

**The filename encodes the asset identifier.** `tile-pattern-16.png` is the original name plus
the `imagedata` identifier `16`. Every one of the six fills references `imagedata = 16`, and
there is exactly **one** `Data/` member, so image bytes are deduplicated across every use.

**Styles are deduplicated by value too.** Two cells given the identical fill share one style
archive with `refcount = 2`, exactly as formulas do. Changing only the scale produces a
different style.

### Technique and scale

`ImageFillTechnique` is a small enum, and `fillsize` carries the rendered tile size in points:

```
NaturalSize = 0     ScaleToFill = 3
Stretch     = 1     ScaleToFit  = 4
Tile        = 2
```

```
tile at 10%   technique=Tile          fillsize 102 x 102     1024 * 0.10 = 102.4
tile at 50%   technique=Tile          fillsize 512 x 512     1024 * 0.50 = 512
original      technique=NaturalSize   fillsize 102 x 102
scale to fit  technique=ScaleToFit
scale to fill technique=ScaleToFill
```

**Scale is not stored as a percentage.** It is expressed as the rendered `fillsize` in points,
which only means anything relative to the source image's own dimensions. Reporting a
percentage to a caller requires reading the image to learn its natural size.

## Image fills can reference data that is NOT in the document

```
technique      Tile, and other placements
tint           an optional color laid over the image
fillsize       { width, height }
imagedata      { identifier: 8 }
referencecolor
```

Before a real image was added, `28`'s fills pointed at `imagedata` identifier **8** with **no
archive 8 anywhere in the file**, the default image Numbers offers resolves to application
resources rather than to document content.

That state is worth remembering even now that supplied images are understood: **a reader must
tolerate an image reference that does not resolve**, because it is a legitimate document state
rather than corruption. A document using only Numbers' own default imagery carries no `Data/`
member at all.

## Only SOME style kinds can be named: and cell styles never are

Counted across `30-style-align`, `02-text-rich` and `10-text-ligatures`. `TSS.StyleArchive`,
the shared base of every style, carries `name`, `style_identifier`, `parent` and
`is_variation`, but only some kinds ever populate `name`.

| kind | named | anonymous |
|---|---|---|
| `TSWP.ParagraphStyleArchive` | 21, Body, Title, Heading, Caption, Table Style 1-7 | 667 |
| `TSWP.CharacterStyleArchive` | 8, Emphasis, Italic, Link, Underline, Strikethrough | 5 |
| `TSWP.ListStyleArchive` | 5, Bullet, Numbered, Lettered, Image, None | 0 |
| `TST.CellStyleArchive` | **0** | **309** |
| `TST.TableStyleArchive` | **0** | 18 |
| `TN.SheetStyleArchive` | **0** | 3 |

**Cell styles are never named**, in 309 instances. Nor are table or sheet styles. They exist
only as anonymous archives deduplicated by value and reached through a table's `STYLE` list.

Two details worth keeping. A **user-created** character style appears in the same registry as
Apple's own (`'smallcap'`, made while building `09-text-capitalization`) so named styles are
not a fixed built-in set. `Table Style 1` through `Table Style 7` are **paragraph** styles
despite the name, so the table styling vocabulary is expressed through named paragraph styles
rather than through named table styles.

### What this decides for the named-style question in CLAUDE.md

The layering machinery is real and already observed: a style may carry a `parent`, be marked
`is_variation`, and record an `override_count`, seen directly in the sheet tab colors of
`26-multi-sheets` and in the table-level border settings of `29-style-border`.

However, it applies to **paragraph, character and list** styles only. A `NamedStyle` registry that
covers those maps onto something Numbers really has. Extending it to cell styles would be
inventing a concept the format does not carry, and any such feature has to be labeled a
pybers concept rather than presented as a mapping, otherwise a round trip would promise a
persistence it cannot deliver.


## The theme's preset lists decide which named styles a person sees

Measured for PYB-268 on 25 November 2026 in `105-named-styles-base`, Numbers 15.4, by reading
the paragraph and character style menus beside the archive. **Each menu is the theme's
`TSWP.ThemePresetsArchive` list, in its order**: `paragraph_style_presets` for paragraph
styles and `character_style_presets` for character styles.

```
paragraph menu    Title, Subtitle, Heading, Heading Red, Body, Caption, Fixture Para, Unused Para
character menu    None, Unused Char, Fixture Char, Link, Italic, Emphasis, Strikethrough,
                  Underline, Gray
```

A stylesheet key is not what makes a style visible. `Label`, `Label Dark`, `Table Style 1`
to `7` and `Header & Footer` are keyed `text-<N>-paragraphstyle-<Name>` and hidden, since no
preset lists them, as are `Default`, `Object Title`, `Object Caption` and the six `Table
Title 1` archives. A person's new paragraph style is appended to the paragraph list, and a
new character style is inserted after `None`.

**A paragraph style Numbers lists takes three writes**: its archive with its `name`, a key in
`identifier_to_style_map`, and an entry in `paragraph_style_presets`. **A character style
takes two**, its archive with its `name` and an entry in `character_style_presets`. Only the
two system character styles are keyed: `None` as `character-style-null` and `Link` as
`character-style-hyperlink`.

### A created document holds no character style until a person adds one

`106b-created-character-style-added`: a document `pybers.create` made lists no character
style, its one character preset being an unnamed, empty style. Adding the first one, Numbers
wrote `None` and `Link` with their keys, beside the new style, and appended the new style to
`character_style_presets` after the unnamed one. Neither `None` nor `Link` joined the presets.

### A rename changes the name and nothing else

`105b`, `105c` and `105d` each rename one style: `Body`, a user paragraph style and a user
character style. Each keeps its archive identifier, its stylesheet key and its place in the
presets, so `Body Renamed` is still keyed `text-6-paragraphstyle-Body 1`. A key's name suffix
therefore records the name a style was created with, not its current one.

### Deleting a style removes it from every list but one

`105e` and `105f` delete a style nothing uses, and Numbers asks nothing. The archive, its key
and its preset entry are gone, while `StylesheetArchive.styles` still holds its identifier,
which now resolves to no archive. The keys that remain are not renumbered.

**Deleting a style in use requires a replacement.** `105g` and `105h` delete a used paragraph
and character style, and Numbers shows "The style you want to delete is used in the document.
Choose a style to replace it:" with an empty menu, and OK disabled until one is chosen.
Each cell or run that used the deleted style then names the replacement directly, with no
variation, so what the deleted style stated is not kept.

**A variation of the deleted style becomes a variation of its replacement.** `105i` makes
B1, in `Fixture Para`, red, so its style is a variation stating `font_color` and `tsd_fill`
over `Fixture Para`, then deletes `Fixture Para` with Body as its replacement. B1's style
is then a variation of Body still stating only the red, `override_count` 1, and the
inspector shows `Body*`. The bold `Fixture Para` stated is gone. A delete therefore swaps
the deleted style for its replacement wherever it is referenced, as a cell's style or as a
variation's parent, and each variation keeps exactly its own overrides.

### A style's name is case-sensitive

`105j` creates a paragraph style named `body` in a document holding `Body`. Numbers accepts it, and its paragraph menu lists both, so two styles of one kind may differ in case alone, and a name specifies a style only with its case.

### Applying a named paragraph style clears a cell's overrides

`111b-cell-paragraph-style-applied`, made by recipe in Numbers 15.4 on 3 December 2026,
gives cells overrides, then applies a named paragraph style through the Text tab's menu
with the cell selected. Each cell then names the style directly, with no variation:

```
cell  overrides made                       then          stored
C1    Bold                                 nothing       Table Style 2, bold
G1    Body, then Bold                      nothing       Body, bold
D1    Bold                                 Heading       Heading
E1    text color #FF0000                   Heading       Heading
F1    alignment Right                      Heading       Heading
H1    Body, then Bold                      Heading       Heading
I1    Body, then Bold                      Body again    Body
```

A character property, a color and a paragraph property are cleared alike, and applying
the style a cell already follows clears them too. Applying a named style is therefore a
set, which replaces the cell's whole paragraph style, and `document.cellSet` given a
style's name does the same.

### A run in a character style marks its paragraph style as changed

Once a run of text carries a character style, Numbers' paragraph style menu shows the paragraph's style with an asterisk and an Update button, `pybers-base*`, though the paragraph style itself is unchanged. The maintainer confirmed it on 1 December 2026 in Numbers 15.4, applying `Strong` and `No Shadow` in `00-created-named-styles-flags-by-pybers`, and it holds for every character style. The asterisk therefore does not mean a paragraph override was written.

### A character style made from selected text captures its font

`Fixture Char` in `105`, made after Format > Font > Italic on Helvetica Neue text, states
`font_name: HelveticaNeue-Italic` beside `italic`, with an `override_count` of 2. Applied to
text in another typeface it would change the typeface too. Numbers' own `Italic` states only
`italic`, which is what keeps it portable.

### How keys are allocated

```
theme paragraph styles     'text-<N>-paragraphstyle-<Name>'    Body 1, Heading 1, Title...
USER paragraph styles      'text-<N>-paragraphstyle'           NO name suffix
theme list styles          'text-<N>-liststyle-<Name>'
USER list styles           'text-<N>-liststyle'
per-table-slot title       'tableName-<N>-textStyle'           six of them, hidden
```

User styles are numbered **from 0 independently of the theme styles**, so `Text` holds
`'text-0-paragraphstyle'` while `Title` holds `'text-0-paragraphstyle-Title'` in the same
document. The name suffix is therefore part of the key, not decoration, and is what keeps the
two namespaces from colliding.

The stylesheet also carries `parent_to_children_style_map` and a long series of
`styles_for_<version>` lists, neither of which is decoded.

## Named styles: applying one writes a REFERENCE, overriding one writes a VARIATION

`32-named-styles` answers the open question in `CLAUDE.md` about how named styles and local
formatting relate. The design that document proposed, a style reference plus an optional
local override layered on top, is what Numbers actually does.

Applying a named style to a cell stores a **direct reference** to the shared style:

```
key 2  'Heading'   is_variation=False
key 3  'Title'     is_variation=False
key 4  'Body'      is_variation=False
key 5  'Text'      is_variation=False     a user-created named style
```

Formatting a cell that already carries a named style creates an **anonymous variation**:

```
key 6  variation of 'Heading'          override_count=1   char: font_color, tsd_fill
key 8  variation of 'Body'             override_count=3   char: bold, font_name, font_size
key 1  variation of 'Table Style 2'    override_count=1   para: alignment
```

The variation stores **only the overridden properties**. Everything else resolves through
`parent`. The chain is `cell -> variation -> named style`, and reading a cell's effective
formatting means walking it.

### `override_count` counts logical properties, not fields

Key 6 changed one thing (the color) and stores **two** fields, `font_color` and `tsd_fill`,
which are the legacy and modern spellings of the same property. `override_count` is 1. Key 8
changed three genuinely different things and reports 3.

The count cannot be derived by counting set fields, and should be preserved rather than
recomputed.

### There is no unparented text style

The cell in `32` labeled as manually styled, the fixture's own note says it was hard to
"remove all styling", is **still a variation of `Body`**. Nothing in the document carries text
formatting without a named parent.

**Manual formatting is not the absence of a named style; it is an anonymous variation of one.**
For the model this means a text style reference is never genuinely absent, and a design with
`styleRef: str | None` should treat `None` as "not yet resolved" rather than "has no style".

### Character styles cannot be applied to a cell

Recorded in the fixture's own text: a character style can only be applied to **selected text**,
never to a whole cell by clicking it. Paragraph styles can be applied either way.

That matches the earlier finding that the cell owns its box and the paragraph owns its text,
and it means a per-cell API for character styling would be offering something the application
cannot express.
