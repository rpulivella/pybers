# Text, styles and typography

How cell text is stored, how styles attach to runs and paragraphs, and the typography
traps worth knowing before writing any of it back.

Part of [FINDINGS.md](FINDINGS.md), which indexes every topic.

---

## How cell text is stored: three tiers, not two

| what the cell has | what the archive gains |
|---|---|
| plain text, no formatting | **nothing** |
| one formatting applied uniformly to the whole cell | +1 `TSWP.CharacterStyleArchive`, +1 `TSWP.ParagraphStyleArchive`, **no payload** |
| formatting that varies *within* the cell | +1 `TST.RichTextPayloadArchive`, +1 `TSWP.StorageArchive`, and **one `CharacterStyleArchive` per distinct run** |

The run count is exact: `02-text-rich` has four differently formatted stretches in one cell
and produces exactly four new character styles. `03-text-multiline` has two paragraphs and
produces exactly two new `ParagraphStyleArchive`.

This validates the split already present in `pybers.model.text`
(`RichText` → `Paragraph` → `TextRun`): the archive format is one-to-one with it.

## `ParagraphStyleArchive` carries character properties too

`TSWP.ParagraphStyleArchive` has **both** `para_properties` and `char_properties`. The
second is easy to miss and cost a wrong conclusion once: a search that looked at
`para_properties` on paragraph styles and `char_properties` only on character styles
reported that all-caps was stored nowhere.

Formatting applied to a whole cell lands on the **paragraph** style's `char_properties`.
Formatting applied to part of a cell lands on a **character** style. Both use the same
`CharacterStylePropertiesArchive` message, so the property list is identical either way,
only the owner differs.

## Text background is TWO different fields, chosen by scope

The Numbers UI has one control, labeled **Text Background**, in the character-level "More
Text Options" panel. It writes to two unrelated fields depending on what was selected:

| applied to | stored as |
|---|---|
| a whole paragraph | `TSWP.ParagraphStylePropertiesArchive.fill` (with `fill_null`) |
| selected characters | `TSWP.CharacterStylePropertiesArchive.background_color` (with `background_color_null`) |

Measured in `08-text-para-backgrounds`, which contains one of each and labels them in its
own text:

```
913191  para_properties.fill             = rgba(0.001, 0.301, 0.500)   the blue one
913502  char_properties.background_color = rgba(0.005, 0.443, 0.002)   the green one
```

**A model with one `backgroundColor` on a text run cannot round-trip this.** The two are not
the same property at different scopes. They are different fields with different names and
different companions, and writing a paragraph-scoped background into the character field
would change what Numbers displays. Both need representing.

Neither is `TST.CellStylePropertiesArchive.cell_fill`, which is the cell's own background,
a third thing again.

### Do not mistake `tsd_fill` for a background

`CharacterStylePropertiesArchive` also carries `tsd_fill`, and it is **not** a background: it
is the fill of the glyphs themselves, the gradient-capable successor to the flat
`font_color`. Nearly every inherited paragraph style in every fixture sets it to black or
white, so a search for "fills" returns hundreds of irrelevant hits. `font_color` and
`tsd_fill` are foreground; `background_color` and `para_properties.fill` are background.

There is also `tsd_fill_should_fill_text_container`, which looks like it might turn a glyph
fill into a container fill. Nothing observed sets it, so its behavior is **untested and
unknown**, recorded only so it is not assumed to be the background field.

### Numbers draws either color field alone

`00-created-style-color-fields-by-pybers` creates two character styles that each state one
field: `Font Color Only` states `font_color` red and `Fill Only` states `tsd_fill` blue.
Applied by hand to a run of text in Numbers 15.4 on 1 December 2026, each draws its color:
the run under `Font Color Only` is red and the run under `Fill Only` is blue, and the Text
Color well shows that color while the run is selected. With the cell selected the well
shows the paragraph style's black, since the color belongs to the run. Either field alone
is therefore a color Numbers reads, and pybers writes both with the same color, as Numbers
does whenever a person changes a color (findings-06-styles.md), so neither reading depends
on which field a later edit leaves behind.

## Synthetic typography sits right beside the real thing

`CharacterStylePropertiesArchive` offers both routes, and this is the single most important
thing in this document, because choosing wrongly produces output that looks amateur while
appearing to have worked:

```
enum CapitalizationType { kNoCaps=0; kAllCaps=1; kSmallCaps=2; kTitled=3; }
enum SuperscriptType    { kNoScript=0; kSuperscript=1; kSubscript=2; }
optional SuperscriptType    superscript    = 10;
optional CapitalizationType capitalization = 13;
repeated FontFeatureArchive font_features  = 34;
```

- `superscript = kSuperscript` / `kSubscript` **raises and shrinks the existing glyph.**
  Synthetic. Never write it.
- `capitalization = kSmallCaps` **scales down capitals.** Synthetic. Never write it.
- The real forms are OpenType features in `font_features`, using the font's own designed
  glyphs.
- `capitalization = kAllCaps` is legitimate. It is a genuine case transform, not a faked
  glyph, and is the one member of that enum pybers should write.

`07-text-superscript` contains both routes side by side, which is what makes this testable
rather than asserted: archive `912364` uses `superscript = kSuperscript`, while `912394`,
`912487`, `912545` and `912503` each use a `font_features` entry instead.

**All caps is two settings in two places.** `capitalization = kAllCaps` alone renders badly,
because capitals inherit lowercase sidebearings and lowercase-height punctuation. It needs
the two OpenType capital features alongside it. Visible in `09`: the style that looks right
(`914066`) carries two extra feature entries that the one that does not (`913544`) lacks.
pybers must carry both or it will produce ugly output while believing it matched.

## Ligatures live in two places, and the Ligatures menu decides what is drawn

Numbers keeps the Ligatures menu of the Format sidebar in its own field with its own
three-value enum, and the Typography panel's Common Ligatures and Rare Ligatures in
`font_features` as type 1 pairs, `(1, 3)` off and `(1, 4)` on:

```
enum LigaturesType { kRequiredLigatures=0; kStandardLigatures=1; kAllLigatures=2; }
optional LigaturesType ligatures = 16;
```

All four paragraph styles in `10-text-ligatures` carry *identical* `font_features`, which
proves the menu does not travel through the AAT list.

**Where the two disagree, the menu wins.** Measured for PYB-120 on 3 December 2026 in
`112b-font-variant-typography`, Numbers 15.4, Fira Sans Regular, by looking at each cell
in Numbers:

```
cell  stored                                  drawn
G1    kRequiredLigatures with (1, 4) rare on  no ligatures at all, not even ffi
H1    kAllLigatures with (1, 3) common off    ffi and ffl joined
```

**Use Default leaves every switch to its pair.** Measured for PYB-120 on 4 December 2026
in the probe `115-ligature-pairs-under-default`, which pybers wrote and Numbers 15.4 drew,
each cell under Use Default with every test string, in Fira Sans, Skolar Sans and Junicode:

```
pairs stored                 drawn
(1, 4) rare on               ft and fj in Fira, ct and st in Skolar and Junicode joined
(1, 3) (1, 4)                the same rare ligatures joined, ffi and fj apart in Fira and Skolar
(1, 3) common off            ffi and fj apart in Fira and Skolar
(1, 20) historical on        ch and ck joined in Junicode
(1, 20) under Use None       ch and ck apart, so Use None turns historical off too
```

Junicode seemed to keep `ffi` joined with common ligatures off. Its `liga` alone builds
`ffi`, but its `calt` swaps `f` and `i` for forms shaped to their neighbors, which Use
None does not turn off either, so the joining is the typeface's contextual alternates.

pybers therefore reads Use None as common, rare and historical ligatures off and Use All
as common and rare on, whatever the pairs say. It writes Use Default beside any ligature
value, so the pairs decide and every combination of the switches draws as stated.

`kStandardLigatures` **is written explicitly**. It is set on roughly 240 inherited styles in
every fixture. A paragraph set to "Use Default" therefore produces no *new* style, because an
existing one already carries that value and gets reused. That is style deduplication, not an
absent field, and the distinction matters: **do not read a missing `ligatures` field as
"default"**, because the field is present nearly everywhere. Only three styles are new in
`10`:

```
914611  ParagraphStyleArchive  kRequiredLigatures   the two "no ligatures" paragraphs
914725  ParagraphStyleArchive  kAllLigatures        the "all ligatures" paragraph
914565  CharacterStyleArchive  kRequiredLigatures   see the layered case below
```

Two paragraphs share `914611`, which is direct evidence that **styles are deduplicated by
value across the document** rather than created per use site.

### The layered case, and the capability it exposes

One paragraph in `10` sets **None on the whole paragraph and Default on specific letters**
(`ff ffi ffl ct`). That is a paragraph-level value with a character-level override on top,
exactly the layering CLAUDE.md anticipates for named styles.

The data is consistent with the new character style `914565` (`kRequiredLigatures`) covering
the paragraph's ordinary text while the overridden letters reuse an existing
`kStandardLigatures` character style. **This is not confirmed.** Confirming it needs the
*style run table*, `StorageArchive.table_char_style`, which maps character ranges to style
identifiers, and that is not parsed yet.

That is the honest boundary of what the fixtures can currently prove: which styles exist and
what they contain, but not yet which characters they apply to. Parsing the run tables is the
next capability, and it is required before any claim about per-run formatting can be made
rather than inferred.

**This is a fidelity ceiling, and it is Numbers', not ours.** The OpenType tags `liga`,
`dlig`, `hlig` and `clig` are independently switchable in a real typesetting system.
Numbers collapses them into three choices, so **a caller cannot ask for discretionary
ligatures alone.** pybers should expose exactly the three states Numbers can store rather
than an API implying tag-level control it cannot honor.

pybers should expose exactly the three states Numbers can store, rather than an API implying
tag-level control it cannot honor.

## OpenType features are stored as AAT integer pairs

There are no `onum` / `pnum` tag strings anywhere. Numbers stores Apple Advanced Typography
pairs:

```
message FontFeatureArchive {
  required uint32 feature_type     = 1;
  required uint32 feature_selector = 2;
}
```

Each pair is the selector Apple's `SFNTLayoutTypes.h` names, read in the macOS 27.2 SDK,
and the pairs a Numbers document holds are measured too:

| pair | selector in `SFNTLayoutTypes.h` | CSS value | measured in |
|---|---|---|---|
| `(21, 0)` `(21, 1)` | lower and upper case numbers | `oldstyle-nums`, `lining-nums` | `05-opentype`, `112b` |
| `(6, 0)` `(6, 1)` | monospaced and proportional numbers | `tabular-nums`, `proportional-nums` | `32-named-styles`, `05-opentype` |
| `(10, 1)` to `(10, 4)` | superiors, inferiors, ordinals, scientific inferiors | `super`, `sub`, `ordinal`, none | `07-text-superscript` |
| `(11, 2)` | diagonal fractions | `diagonal-fractions` | `112b` |
| `(14, 4)` | slashed zero on | `slashed-zero` | `05-opentype` |
| `(33, 0)` `(33, 2)` | case-sensitive layout and spacing on | none, the `case` and `cpsp` features | `05-opentype`, `09-text-capitalization` |
| `(37, 1)` with `(38, 1)` | lower case and upper case small capitals, stored in either order | `all-small-caps` | `05-opentype`, `32-named-styles` |
| `(35, 2n)` | stylistic alternative n on | `styleset(n)` | `05-opentype`, set 3 |
| `(36, 1)` | contextual alternates off | `no-contextual` | `112b` |
| `(1, 3)` `(1, 4)` | common ligatures off, rare ligatures on | `no-common-ligatures`, `discretionary-ligatures` | `05-opentype`, `112b` |
| `(40, 0)` | none, since the header defines no type 40 | `historical-forms`, OpenType `hist` | `05-opentype`, its historical form in Skolar Sans |

**The panel writes a pair only for a choice away from the font's own default.** In `112b`,
Superiors then Normal Vertical Position, Lower Case on then off, and Capital Forms on then
off each leave no pair at all, rather than `(10, 0)`, `(37, 0)` or `(33, 1)`. Turning off a
feature the font applies by default is the one case that writes an off selector: Contextual
Alternates off stores `(36, 1)`. The panel's Default in each group is therefore CSS
`normal`, an absent pair.

**The panel lists only what the selected font carries**, and names each stylistic set as
the font does, such as "Stylistic variant ampersand" for Fira Sans. The pair a choice
stores does not depend on the font: Skolar Sans in `05-opentype` and Fira Sans in `112b`
store the same pairs for the choices both offer.

**Two structural facts, both certain and both consequential:**

1. **Several entries may share one `feature_type`.** `914066` carries `(33,2)` *and*
   `(33,0)`. This cannot be modeled as a `dict[featureType, selector]`. It is an
   ordered list, and pybers must treat it as one.
2. **`font_features_null` is a distinct state from an absent list.** One style in `05`
   carries `font_features_null` with no `font_features` at all, which reads as features
   explicitly cleared rather than unspecified.
3. **Numbers writes `font_features_null: false` beside every feature list it saves.** All
   82 lists in the documents Numbers saved carry it, and Numbers added it to each of
   the 7 lists pybers wrote without it when it saved `99b-created-document-saved-unedited`
   on 7 December 2026, so pybers writes it too. In the same save Numbers counted
   All Caps with its capital forms as 2 overrides, the capitalization and the list.

Callers think in features rather than pairs, so pybers names each one as CSS
`font-variant` does and translates to AAT pairs internally.

**`calt` is on by default** in effectively every font, so a feature record existing does not
mean the fixture's feature was applied.

---

## Capitalization, and the capital forms All Caps needs

Numbers' Capitalization menu, in the Text tab's Advanced Options, is enabled only once
the text itself is selected, not the cell. Selecting all of a cell's text stores the
choice in the cell's paragraph style variation, measured for PYB-120 on 3 December 2026
in `113b-text-capitalization`, Numbers 15.4:

```
menu choice    stored                                             overrides counted
Title Case     capitalization kTitled, capitalization_uses_linguistics true    2
Start Case     capitalization kTitled                                          1
None           no variation at all, after Title Case                          n/a
```

pybers names them as CSS's `text-transform` does: `uppercase` for All Caps,
`capitalize` for Start Case, the transform CSS's keyword applies, and `title-case`, a word
of its own, since CSS has none. Small Caps is the synthetic route this document already
forbids, so pybers never writes it, and real small capitals or any casing replace it.

**A variation's feature list replaces its named style's.** Measured in the probe
`114-initial-and-lists-probe`, which pybers wrote and Numbers 15.4 drew, a named
style stating oldstyle numerals and variations over it:

```
variation states                         numerals drawn
nothing, All Caps alone                  oldstyle
small-caps                               lining
aat(33 0) aat(33 2), All Caps            lining
```

Neither list touches numerals, and Fira Sans' `smcp` changes no digit, so the named
style's oldstyle numerals were dropped by the variation's list. pybers therefore writes
the capital forms All Caps needs beside the named style's features, restating them as
Numbers itself does.

**A font's `case` feature need not move punctuation.** In the same probe, All Caps with
`case` in Fira Sans raised parentheses, brackets and the hyphen to capital height. In
Avenir Next it did not. The OpenType registry defines `case` as
shifting punctuation for all-capital text. Whether a font raises punctuation is a
question about the glyphs its `case` substitutes, not whether it has the feature.

**Numbers keeps none of the three nones it never writes.** Opening the probe and saving
it unedited, as `114b-initial-and-lists-saved` holds, rewrote each variation:

```
114 states                       114b holds after Numbers saved it
font_name_null                   font_name Helvetica, Numbers' own default
font_color_null, tsd_fill_null   font_color and tsd_fill #00000000, drawn as No Fill
line_spacing_null                nothing, so the named style's double spacing holds
```

Before any save, `114` opened in Numbers draws its font stated as none in Helvetica
Regular, beside Fira Sans Regular in the cell stating nothing, as the maintainer read
from the Text tab on 3 December 2026. A font stated as none is therefore drawn in
Numbers' own default font, CSS's `initial`, rather than the named style's. No document in
the tests holds any of the three, so pybers reads them and carries them through a save,
and declines to write them.

---

## Seravek: the typeface every reader holds that draws every numeral

A document carries no font, so a style's typeface must already be on the reader's Mac,
iPad or iPhone. A survey on 4 December 2026, on macOS 27.2.1, read every font file with
fontTools and shaped numerals, case forms, small capitals and ligatures through CoreText.
Apple's System Fonts page (developer.apple.com/fonts/system-fonts) and its macOS font
lists (support.apple.com/122869, support.apple.com/127491) give what each platform holds.

**Seravek is a document-support font on macOS and iOS alike.** Apple defines those as
"available only to documents that already use the font, or to apps that request the font
by name." CoreText omits Seravek from the families it offers every app, and returns it
when a document names it. Athelas, Iowan Old Style, Marion, Superclarendon and Rockwell
are the same. SF Pro and New York cannot be named in a document: requesting either
returns Times New Roman.

**Seravek alone, among the typefaces every reader holds, draws all four numeral sets**,
lining and oldstyle, each proportional and tabular, and has small capitals and a `case` that
raises punctuation. Its default numerals are proportional, so a style for columns must state
`tnum`. It holds no `cpsp`, so text in
capitals gains no spacing from the font. Marion and Hoefler Text label their AAT numeral
selectors against what they draw, so a numeral set requested in CSS terms draws the
opposite in those two.

**Numbers draws Seravek and every feature pybers states for it.** `116-seravek-probe`,
which pybers wrote and Numbers 15.4 drew on this Mac, as the maintainer observed on
4 December 2026:

- No missing-font banner, and the Text tab's font menu shows Seravek with all ten faces.
- `tnum` aligns digits line by line, while a period, a comma or a parenthesis keeps its
  proportional width, so lines differing in punctuation drift apart in one cell.
- `liga` joins `fi`, `fl` and `ffi`, and `no-common-ligatures` separates them.
- All Caps with `case` raises every tested mark but the en dash, plainly even at a small
  size.
- `all-small-caps` and `small-caps` draw Seravek's own small capitals, with brackets and
  numerals of small-capital height: numerals neither lining nor oldstyle.
- A text box the maintainer inserted offered Seravek in its font menu, so the menu lists
  fonts the document already uses. A new Pages document did not list Seravek.

Saving the probe unedited, as `116b-seravek-probe-saved` holds, kept every style naming
Seravek and every feature it stated. Numbers on iPadOS was not measured.

### Numbers draws a paragraph style's numerals on every kind of cell

`00-created-numerals-set-on-a-range-by-pybers` gives one range of a number, a currency,
a date, a duration, a text and a formula cell `oldstyle-nums proportional-nums` over
`pybers-base`, beside the same cells left in its lining tabular numerals. Numbers 15.4
drew every cell as stated, as the maintainer confirmed on 11 December 2026: a value
Numbers formats from a number draws through the cell's paragraph style exactly as text
does. Quick Look drew the same for every cell but the formulas, whose value pybers does
not store, so a formula's numerals are confirmed in Numbers alone.

---

## Character spacing is `tracking`, a FRACTION of the font size

The Character Spacing control under the Font section's Advanced Options writes
`CharacterStylePropertiesArchive.tracking`, **stored as a fraction rather than points**. A
setting of +2% is `0.02`, so a reader must not report the stored number as a point value.

**The fraction is of the font size, the em, and not of a glyph's width.** `120-text-tracking`
sets ten `n` glyphs in Menlo and Helvetica at 12pt and 24pt, and its PDF export draws each
setting as the PDF character spacing operator `Tc` inside a text matrix scaled to the font
size, so the space added after each glyph is `tracking × font size`:

```
Menlo 12pt      0%   Tc 0.0001     10%  Tc 0.1001     added 0.1000 em = 1.2pt
Menlo 24pt      0%   Tc 0.0001     10%  Tc 0.1001     added 0.1000 em = 2.4pt
Helvetica 24pt  0%   Tc 0.0002     10%  Tc 0.1002     added 0.1000 em = 2.4pt
Menlo 12pt    -10%                      Tc -0.0999    removed 0.1000 em
```

Menlo's `n` and Helvetica's `n` differ in width and add the same space at one size, so the
glyph does not enter into it. That is CSS's `letter-spacing` percentage, which CSS Text
Level 4 (Working Draft, 14 August 2026) makes "relative to used font-size", so
`letter-spacing: 10%` is `tracking 0.1` with no conversion. An `em` is not the same value:
CSS resolves it "as an absolute length" that inherits unchanged, while a percentage
"inherits intact" and scales with each run's own size, as Numbers' fraction does. The
`0.0001` or `0.0002` at 0% is in the export alone, since nothing is stored for it.

Numbers adds the spacing after every glyph, the last one in a line included, as the PDF
operator `Tc` does. CSS adds none at either end of a line, so the two differ by one spacing
at a line's end. No right-aligned line has been measured to show Numbers' spacing there.

**The control stores whole percents only, and Numbers draws any fraction it is given.** The
field accepts a decimal and rounds it on entry, then shows the whole number:

```
typed 2.5%    stored 0.02
typed 0.25%   nothing stored
typed -10%    stored -0.1      negative spacing is accepted and keeps its sign
```

The field is a float32, so `10%` is stored as `0.1000000015` on a 24pt style and as
`0.0999999940` on a 12pt one in the same document. Two writes of one setting are not
bit-identical, and a comparison of stored tracking must allow for float32 rounding.

Measured across every document under `tests/fixtures/` and `tests/measurements/` before
`120`, there are exactly two non-zero values:

```
tracking = -0.01    in ALL 38 fixtures, including 00-baseline
tracking =  0.02    in 32-named-styles only, once
```

**Only the second one was set by anyone.** The `-0.01` belongs to the Blank template's
built-in `Title` paragraph style, at 24pt, and is present in the untouched baseline, which is
why a value appearing in a fixture is not evidence that the fixture's author put it there.

The `0.02` sits on the custom named paragraph style in `32`, not on any text box, so
character spacing is a *paragraph-reachable character property* like the rest, with nothing
text-box-specific about it.

`kerning` is a **separate field** on the same message, zero throughout, `120` included.
Tracking and kerning are distinct properties rather than one control under two names, even
though the UI exposes only one, and setting Character Spacing leaves kerning untouched.

`baseline_shift` is on every character style too, and the baseline shift section below
records its measured values.

## There is ONE place tabs live, and "cell level" writes the TABLE's text style

`39-text-tabs-indents` looks contradictory in the interface, the same cell shows three tab
stops when a paragraph is selected and an **empty** Tabs panel when the cell is selected,
and the archive explains it.

There is no cell-level tab storage at all. `tabs` exists only in `para_properties` on a
`ParagraphStyleArchive`. What differs is *which* paragraph style gets written:

```
cell selected        -> a variation of #903892, the table's BODY_TEXT_STYLE,
                        attached to every cell in the table
paragraph selected   -> a variation in that cell's rich-text table_para_style run
```

Setting tabs "on a cell" really sets them for **every paragraph in the table**, which is
why Numbers shows the table style as dirty (`Table Style 2*` with an Update button). The
cell-selected panel appears empty because it shows stops defined at that exact scope, and
they went one level up.

### Tab stops decode directly, in points

```
tabs { position: 7.2 }                                 0.1in, left, no leader
tabs { position: 36  leader: " " }                     0.5in
tabs { position: 108 alignment: kTabAlignmentCenter }  1.5in
tabs { position: 144 alignment: kTabAlignmentRight }   2.0in
tabs { position: 72  leader: "-" }                     1.0in with a dash leader
tabs { position: 72  alignment: kTabAlignmentDecimal } paired with decimal_tab "."
```

All four alignments are exercised. **`leader` is a single-character string**, and both an
unset field and `" "` mean no leader, so a reader must treat a space as absence, not as a
space-filled leader.

`default_tab_stops` is the fallback interval in points, `36.0` in the theme and changed to
`18.0` on one paragraph. `decimal_tab` is a separate string holding the decimal character.

### Indents: THREE point fields, plus a second mechanism with no length in points at all

```
first_line_indent = 18.0     left_indent = 18.0     right_indent = 18.0      (0.25in each)
```

Three independent floats, in points, exactly as labeled. However, the **indent button** writes
somewhere else entirely:

```
"indented using indent button"          table_para_data: @0  (1, 0)
"...using the indent button again"      table_para_data: @30 (2, 0)
all three indent fields                 0.0
```

`table_para_data.first` is an integer indent **level** (one press, then two) with **no point
value stored anywhere**. It is the first time that run table has carried anything but
`(0, 0)` in every document.

There are two independent indent mechanisms that look identical in the interface, and a
reader that consults only the paragraph style sees an unindented paragraph and renders it
flush left. The list style is `'None'` throughout, so this is not list indentation.

**Paragraph borders** are visible in the same panel and present in the schema,
`border_positions = 0` and `rule_width = 1.0` on the base style, but unexercised.

## `*_null` booleans mean "explicitly NONE", not "unspecified"

**Settled by `38-text-outline-shadow`, and it changes how the whole style chain resolves.**
`CharacterStylePropertiesArchive` is littered with paired fields, `shadow` / `shadow_null`,
`background_color` / `background_color_null`, `font_features` / `font_features_null` and
many more. The pair is a tri-state that protobuf cannot express on its own.

Two character runs in the same cell, both variations of the style named `'None'`, both with
`override_count = 1`:

```
#981307   set fields: ['shadow_null']   shadow_null = True    an override to NOTHING
#982958   set fields: ['shadow']        shadow = <blue>       an override to a VALUE
```

Both **count as one override**, which is the proof: `shadow_null = True` is not "I say
nothing about shadow", it is "I define shadow, and it is none". A property genuinely left
alone sets neither field and contributes nothing to `override_count`.

```
neither field set    inherit from the parent chain
value field set      use this value
*_null set True      explicitly NO value, cancelling anything inherited
```

A reader that treats `shadow_null` as noise will inherit a shadow onto text that Numbers
shows without one. A writer that omits it cannot express "remove the inherited shadow" at
all.

## Text shadow and outline exist at BOTH the cell and the character level

`38` demonstrates this by accident, and the fixture labels the accident, which is what makes
it usable. One cell was copied from another; the copy kept the source's **cell-level** style
archive (`c7` and `c8` share style key 4, carrying a black shadow) and then had a blue
shadow applied to part of its text:

```
cell style (shared with c7)          shadow: black, angle 46.98, offset 0, radius 3
  run [0:17]  'weak blue shadow '    shadow_null = True        -> no shadow
  run [17:41] 'only on these...'     shadow: blue              -> blue shadow
```

Resolving a character's effective shadow means walking the cell's style **and** the
character run, in that order, applying the `*_null` rule above at each step. The same is true
of the outline. Text typed into the cell that is not yet part of a run picks up the
cell-level value, which is exactly the black shadow the fixture's own label reports as
suspicious.

## Text outline is `tsd_stroke`, and it DECODES THE DASH ARRAY

The Outline checkbox writes a full `tsd_stroke` on the character properties, the same stroke
message shapes use for borders. `38` carries five outline styles and so resolves the dash
array that `34-shape` left completely unexercised:

```
                 pattern.type       count   pattern[0..1]      cap / join
solid            TSDSolidPattern      0     0, 0               ButtCap  MiterJoin
dotted           TSDPattern           2     1.0, 1.0           ButtCap  MiterJoin
dashed           TSDPattern           2     2.0, 2.0           ButtCap  MiterJoin
wide dashed      TSDPattern           2     6.0, 6.0           ButtCap  MiterJoin
circular dotted  TSDPattern           2     0.001, 2.0         RoundCap RoundJoin
```

Four things this settles. A solid stroke has its **own pattern type** and leaves the array
empty rather than filling it. `count` says how many of the six slots are live, and dashes use
**two**, dash length then gap length. **Circular dots are a zero-length dash with a round
cap**, the classic construction, not a distinct pattern kind: `0.001` is as close to zero as
Numbers writes. `cap` and `join` change with the preset, so they are part of the style
rather than constants.

Every outline in `38` has `width: 1.0`, so it cannot tell points from multiples of the
width. `43-stroke-dashes` settles it for shapes and `100b-lines` for cell borders: the dash
numbers are **multiples of the stroke width** ([drawables](findings-07-drawables.md),
[styles](findings-06-styles.md)).

### Cell borders use the SAME encoding, from a different menu

Checked against `29-style-border` rather than assumed. A cell border lives in
`TST.StrokeLayerArchive.stroke_runs`, each run carrying `origin`, `length` and a `stroke`
whose `pattern` is the identical `{ type, phase, count, pattern[6] }` message:

```
solid border    pattern { type: TSDSolidPattern }   cap ButtCap   join MiterJoin
dotted border   pattern { type: TSDPattern }        cap RoundCap  join RoundJoin
no border       pattern { type: TSDEmptyPattern }   width 0
```

One stroke encoding serves shape borders, cell borders and text outlines. **The menus
differ, not the format**: the cell Border Styles menu offers only solid, dashed, dotted and
No Border, while the text-outline menu offers about ten, including five brush strokes.

### Brush strokes are named, not described

The text-outline menu's five artistic strokes are **not** a dash array and not a raster
asset. `TSD.StrokeArchive` has a `smart_stroke` sub-message, and the brush is identified by a
plain string:

```protobuf
message SmartStrokeArchive {
  optional string stroke_name = 2;
  optional uint32 random_seed = 3;
  optional .TSP.ReferenceDictionary parameterValues = 4;
  optional double pattern_offset_distance = 5;
}
```

```
width 3.0  RoundCap  stroke_name 'Chalk2'
width 8.0  RoundCap  stroke_name 'Feathered Brush'
width 3.0  ButtCap   stroke_name 'Calligraphy'
width 8.0  RoundCap  stroke_name 'Dry Brush'
width 8.0  RoundCap  stroke_name 'Pen'
```

Four consequences. The `pattern` on these is an ordinary `TSDSolidPattern` with `count: 0`,
so **a reader checking only the pattern would call a chalk stroke solid**, `smart_stroke`
has to be checked before the pattern is believed. `stroke_name` is an internal identifier,
not a localized label: `'Chalk2'` carries a digit no menu shows. `cap` varies with the brush
(`Calligraphy` uses `ButtCap` where the others use `RoundCap`), so it is part of the preset
rather than a constant. `random_seed` exists because these strokes are randomized, and
none of the five in `38` stores one, so a seed is carried when present and never invented
when absent.

`parameterValues` is a `ReferenceDictionary` and is unset on all five, so per-brush tuning is
possible but unexercised. Brush strokes default to **8pt**; the fixture includes 3pt versions
of two of them to show the width is independent of the preset.

pybers can round-trip all of this faithfully without being able to render any of it, which is
the correct outcome, the geometry lives in Apple's renderer, keyed by that name.

## Baseline shift is the THIRD route to a raised character

`37-text-baselineshift` completes the set. Three different fields produce a similar look and
a reader must tell them apart, because only one of them is typographically real:

```
superscript      an enum on CharacterStylePropertiesArchive   SYNTHETIC, never write it
font_features    AAT sups / subs / ordn                       the real OpenType feature
baseline_shift   a float, SIGNED POINTS                       a manual nudge, no semantics
```

`baseline_shift` is plain signed points, `-1.0`, `3.0`, `-3.0`, `5.0`, `10.0` across the
fixture. `120-text-tracking` shows the Baseline control rounds to a whole point as Character
Spacing rounds to a whole percent: `1.5pt` typed is stored as `2.0`, and `0.25pt` stores
nothing. Its PDF export draws the shift as a vertical offset in the text matrix, positive
raising the text, as CSS `baseline-shift` does.

**A fraction pybers writes is drawn exactly, for both properties.** A PDF export of
`00-created-letter-spacing-baseline-shift-set-by-pybers` draws its 10%, -10% and 2.5% cells
with the same kerning and a `Tc` of 0.095, -0.105 and 0.020, so 2.5% sits exactly 7.5% below
10%, and raises its 1.5pt cell by exactly 1.5pt. At 11pt half a percent is 0.055pt a glyph, too little
to see, so only a measurement shows the difference.

**The shift is always stored and always drawn, and a taller line can hide it.** A PDF
export of `37` and of `120` shows each line spacing's effect on it:

```
uniform +3pt, multiple 1      line placed 3pt lower, glyphs land on the unshifted baseline
uniform +2pt, multiple 1      the same in 120, the 1.5pt cell drawing level with its 0pt neighbor
uniform -1pt, multiple 1      line not moved, glyphs drawn 1pt below the unshifted baseline
uniform ±3pt, fixed 15pt      line not moved, +3pt and -3pt drawn 6pt apart
partial +3pt, multiple 1      line placed 3pt lower, shifted run drawn 3pt above its neighbors
partial -3pt, multiple 1      line not moved, shifted run drawn 3pt below its neighbors
partial, fixed 15.5pt         shifted run drawn 10pt above the run beside it in the same line
partial, at least or between  line placed lower to make room, the run still 10pt above its neighbor
```

A positive shift over a whole line at the multiple `1` is therefore the one case that draws
level with unshifted text, because Numbers grows the line by the shift. A run shifted inside a
line always draws apart from its neighbors, at every line spacing `37` and `120` measure. At
the multiple `1`, a positive partial shift lowers the whole line, so its unshifted text sits
below where an unshifted line would. It carries no meaning about what the text *is*, unlike a real superscript feature,
so it must never be used to represent one and must never be mistaken for one on read.

### Uniform baseline shift puts a CHARACTER property on a PARAGRAPH style

The cells that shift the whole cell are **plain strings with no rich-text payload**. Their
value goes into the cell's own style reference, which resolves to a `ParagraphStyleArchive`
variation carrying `char_properties.baseline_shift`:

```
"Baseline shift -1pt of all text in this cell"   plain string
   -> ParagraphStyleArchive #964645 VARIATION ov=2   char.baseline_shift = -1.0
```

This is the uniform-formatting tier again, and it confirms that a paragraph style is where
character properties live when the whole cell shares them. Only a cell with *mixed* baseline
shift produces a rich-text payload and a `table_char_style` run.

### A saved named character style is NOT a variation

`37` has both routes side by side and they are structurally different:

```
applied to selected text     #969015  name=''              is_variation=True   ov=1
                                      parent -> character style named 'None'
                             #969799  name=''              is_variation=True   ov=1

applied as a saved style     #974338  name='+5pt baseline' is_variation=False  ov=1
                                      no parent
```

An ad-hoc formatting change is an **anonymous variation of the character style named
`'None'`**, while a style the user saved and named is a **root** with no parent. This is the
third confirmation that there is no unparented text style: "no character style" is itself a
named style called `'None'`, exactly as "no list" is a list style called `'None'` in `33`.

`#969799` is shared by **three** cells, so text styles are shared by reference across cells
just as shape styles are across drawables. See the aliasing warning in
[findings-07-drawables.md](findings-07-drawables.md); it applies here too.

### Line spacing has four modes, and the labels identify three of them

```
kExactLineSpacing           amount 15.5     the UI's "Exactly" / fixed line height
kMinimumLineSpacing         amount 15.5     the UI's "At Least"
kSpaceBetweenLineSpacing    amount 15.5     the UI's "Between"
(field unset)                               the theme default
```

`37` labels these in its second row, which is what makes the mapping checkable: the cells
describing themselves as "fixed", "minimum" and "between" carry exactly
`kExactLineSpacing`, `kMinimumLineSpacing` and `kSpaceBetweenLineSpacing`, and the row-1
labels name the two ambiguous ones as the UI's `"at least"` and `"between"`.

Line spacing sits in `para_properties` and is a sub-message with a `mode` and an `amount`,
not a bare number, so a model storing line height as a float loses which mode it is.

**Read line spacing from the payload's paragraph style, not the cell's style reference.**
For a rich-text cell the two can disagree: `37`'s character-style cell has `kExactLineSpacing`
on its paragraph style inside the payload while its own cell-level style sets no
`line_spacing` at all. The paragraph style is the one that describes the paragraph.

### The values Numbers keeps and does not draw

pybers wrote a style at each limit on 16 December 2026, and Numbers 15.4 opened it, exported
it as a PDF and saved it:

| Value | Drawn | Saved |
| --- | --- | --- |
| a first line, left or right indent of -20 pt | as 0 | kept |
| a font size of 0 or -5 | at another size | kept |
| an exact line height of 0 or -5 | every line on top of the last | the property dropped |
| an at-least line height of 0, or 0 pt between lines | as stated | kept |
| -5 pt between lines | the lines overlapping | kept |

pybers therefore rejects a negative indent, a font size, an exact line height or a multiple
of lines that is not greater than 0, and a negative at-least or between height.

## `character_index` counts UTF-16 CODE UNITS, not Python characters

**Settled by `36-unicode-text`, and it was the last open question in the object model.**
pybers previously assumed these indices were Python offsets. That assumption is wrong.

The fixture puts a single astral character between two differently formatted runs, `AB`
bold, the astral `𠮟` (U+20B9F) left alone, `CD` carrying OpenType features:

```
text            A    B    𠮟         C    D
python scalar   0    1    2         3    4
utf-16 unit     0    1    2    3    4    5

table_char_style:   @0 -> bold      @2 -> inherit      @4 -> font_features
```

The third run begins at **4**. Under Python indexing it would begin at 3, so the two
readings reconstruct differently and only one of them is coherent:

```
utf-16    [0:2] 'AB' bold     [2:4] '𠮟'  inherit    [4:6] 'CD' features    correct
scalar    [0:2] 'AB' bold     [2:4] '𠮟C' inherit    [4:5] 'D'  features    WRONG
```

Note the failure mode. The scalar reading does not raise, does not produce an out-of-range
index, and does not yield an obviously broken result, it produces **three runs of plausible
text with the wrong boundaries**, which is unfalsifiable without an answer key. This is why
`02-text-rich` validated perfectly and proved nothing: it is entirely BMP, where the two
counts agree exactly.

### The scope of the problem, precisely

This affects **run-table indices only**. It is not a general Unicode defect:

- Plain string cells hold their text in a protobuf `string`, which is UTF-8, and Python
  decodes it natively. `36` has a cell containing 48 Python characters and 53 UTF-16 units
  of CJK including astral Extension B, stored as an ordinary string with no run tables, and
  it round-trips with no special handling.
- **Nineteen of the twenty-one run tables** key on `character_index`, so all nineteen are
  affected together: character and paragraph styles, language, bidi, drop cap, dictation,
  tracked insertions and deletions.

The conversion belongs at the boundary where a run table is read or written, not in the
text handling generally. A model holding Python strings with Python offsets is the right
shape; it just has to translate on the way in and out.

### Arabic-Indic digits in a NUMBER cell are not stored at all

`36` puts the same three characters in two adjacent cells and labels both:

```
r0c8   "Arabic-Indic digits as a cell type number"   type 2, Decimal('123')
r0c9   "Arabic-Indic digits as a cell type text"     string U+0661 U+0662 U+0663 U+0020
```

Typing `١٢٣` where Numbers infers a number **parses it and stores the decimal 123**. The
Arabic-Indic code points are gone from the value entirely; the numeral system is carried by
the format, consistent with the numeral-system discovery in `16-number-scientific-numeralsystems`.
The text cell keeps the characters exactly, trailing space included.

A value's digits are **presentation**, and a round trip that reads a number and rewrites
it must not attempt to preserve the digit characters. There are none to preserve.

### Skin-tone emoji are a BASE plus a SEPARATE modifier code point

The emoji cell in `36` is 16 code points and 29 UTF-16 units:

```
U+1F91E  astral   HAND WITH INDEX AND MIDDLE FINGERS CROSSED
U+1F3FC  astral   EMOJI MODIFIER FITZPATRICK TYPE-3      <- a separate code point
U+270A   BMP      RAISED FIST                            <- a BMP base ...
U+1F3FC  astral   EMOJI MODIFIER FITZPATRICK TYPE-3      <- ... with an ASTRAL modifier
U+2699   BMP      GEAR
U+FE0F   BMP      VARIATION SELECTOR-16
```

Three things follow. A skin-toned emoji is **two code points**, so a run boundary can legally
fall between the base and its modifier, which renders as an unmodified emoji followed by an
orphan modifier. The base is not always astral (`✊` is BMP) and the modifier is not always
astral (`U+FE0F` is BMP), so **neither half can be predicted from the other**. A
grapheme cluster here spans up to 4 UTF-16 units, so grapheme-safe editing is a separate
problem from the index conversion above.

No ZWJ sequence (a family or profession emoji) is present, so the multi-person case is still
untested.

### Numbers NORMALIZES to precomposed form on entry

`36` has a cell labeled "e typed with accent added by long-press of the e key to add the
accent after". It stores **one** character, `é` U+00E9, not the two-character decomposed
sequence:

```
stored          py 1     'é'  U+00E9
NFD would be    py 2     'e' + U+0301 COMBINING ACUTE ACCENT
```

The decomposed form did not survive entry. The accented-Latin cell tells the same story:
34 characters stored, 39 under NFD.

A reader should therefore expect NFC, and a **writer must not emit decomposed sequences**
expecting them to round-trip, Numbers would renormalize and the character indices in all
nineteen run tables would shift underneath.

### Right-to-left is still unresolved, and `36` cannot resolve it

`36` contains four RTL cells, plain Hebrew, Hebrew with niqqud, Arabic, and mixed-direction
text with both European and Arabic-Indic digits. **All of them are plain strings.** A plain
string cell has no `StorageArchive` and therefore no run tables at all, so
`table_para_bidi` remains `(0, 0)` everywhere and its two `uint32` fields are still unmapped.

Answering it needs an RTL cell with **mixed formatting**, which forces a rich-text payload
into existence. The same is true of `table_language`, which only ever shows `"en"` so far.

### `rich_text_payload` is field 9, and `reference` is field 4

Found while reading `36`, and worth recording because of how it fails. `TableDataList.
ListEntry` has both:

```protobuf
optional .TSP.Reference reference = 4;
optional .TSP.Reference rich_text_payload = 9;
```

A rich-text entry populates **`rich_text_payload`**. Reading `reference` instead returns an
unset message whose `identifier` is `0`, no exception, no missing-field error, just a
reference to nothing. The rich text then appears to be absent rather than misread.

## Rich text: a StorageArchive with TWENTY-ONE parallel run tables

This is the layer that several earlier findings missed by only reading a table's own
`styleTable`. A rich-text cell references a `TST.RichTextPayloadArchive`, which references a
`TSWP.StorageArchive`, and that carries the text plus a set of run tables indexed the same way.

Six of them appear in the cell fixtures, which is what this section originally recorded. The
schema defines **twenty-one**, and a text box in `33` sets three more that no cell does:

```
table_char_style    table_para_style    table_list_style    table_para_data
table_para_starts   table_language      table_para_bidi     table_drop_cap_style
table_dictation     table_attachment    table_smartfield    table_layout_style
table_bookmark      table_footnote      table_section       table_rubyfield
table_insertion     table_deletion      table_highlight     table_tatechuyoko
table_overlapping_highlight             table_pencil_annotation
```

`table_language` and `table_para_bidi` mean **language and text direction are RUN properties**,
not document or paragraph settings, relevant to the unresolved Unicode questions.
`table_insertion` and `table_deletion` are tracked changes; `table_tatechuyoko` is Japanese
horizontal-in-vertical text; `table_pencil_annotation` is Apple Pencil markup.

### The tables come in four shapes, and one of them can OVERLAP

```protobuf
ObjectAttributeTable             character_index + optional Reference
StringAttributeTable             character_index + optional string
ParaDataAttributeTable           character_index + required first, second   (both uint32)
OverlappingFieldAttributeTable   a TSP.Range + a Reference
```

Nineteen of the twenty-one key on a single `character_index`, so each is a **strict
non-overlapping partition** of the text: a run ends where the next begins. However,
`table_overlapping_highlight` and `table_pencil_annotation` use a `TSP.Range` instead,
**because highlights can overlap each other and character styles cannot**.

A model that represents every run as one ordered list of boundaries is therefore correct for
nineteen tables and wrong for those two, which need real intervals.

No cell holds either of those two. Across the 103 cell storages in the tests, measured on
9 December 2026, the only run tables are the paragraph and character styles,
`table_para_data`, `table_list_style`, `table_para_starts`, `table_para_bidi` and, in 32 of
them, `table_language`. Dictation and the overlapping tables appear only in text boxes.
pybers rewrites a cell's paragraph and character styles alone and carries every other
table through unchanged.

### `StorageArchive.kind` defaults to TEXTBOX, so a cell must set it explicitly

```protobuf
optional KindType kind = 1 [default = TEXTBOX];
// BODY, HEADER, FOOTNOTE, TEXTBOX, NOTE, CELL, UNCLASSIFIED, TABLEOFCONTENTS, UNDEFINED
```

None of the text boxes in `33` sets `kind` at all, because protobuf omits a field equal to its
default. **An absent `kind` means text box**, and a writer producing a cell's storage has
to set `CELL` explicitly or it silently becomes something else.

### `table_para_starts` marks where list numbering RESTARTS

The expanded `32-named-styles` gives this run table its first non-zero value anywhere in the
documents. Mapped against paragraph boundaries in a storage holding four different lists:

```
@0    para_starts (0,0)   list 'None'           "Hello I am set as the named style Text."
@40   para_starts (1,0)   list 'Bullet'         "...text with bullets."      <-- the ONLY 1
@93   para_starts (0,0)   list 'Bullet'         "Another bullet."
@337  para_starts (0,0)   list 'Named Bullet'   "I am a named bullet style..."
@389  para_starts (0,0)   list 'Numbered'       "I am a CONTINUOUSLY numbered list."
@424  para_starts (0,0)   list 'Numbered'       "number 2"
```

`first = 1` appears on exactly one paragraph, the first list item in the storage. Note that
the numbered list at `@389` begins a different list style and still reads `(0, 0)`, and the
fixture labels it "continuously numbered". This is **not** a "list begins here" marker; it
reads as a **restart-numbering flag**, which is why a continuing sequence leaves it at zero.

One observation only, so treat the reading as provisional. What is certain is that the field
is not always zero and therefore cannot be dropped.

### `table_dictation` carries a UUID per dictated word

`33`'s text boxes expose a run table no cell fixture has. Two of them carry:

```
entries { character_index: 0 }
entries { character_index: 16  object: "9640819A-4879-4687-9E93-F31D6DF1F40A" }
entries { character_index: 20 }
```

Characters 16 to 20 of that text are the word **"with"**. macOS tags dictated or
autocorrected text with a per-word UUID, and it persists in the saved document.

Two consequences. It is **user-provenance metadata that travels with any shared file**, which
is worth knowing before a library silently preserves or strips it. Because it is keyed by
character index, **any insertion or deletion must shift it exactly like a style run**, a
structural edit that reindexes only the style tables leaves the UUID pointing at the wrong
word.

### Absence is asserted POSITIVELY, not by omission

A text box with no list still carries a `table_list_style` entry pointing at a
`ListStyleArchive` **named `'None'`**. Likewise `table_drop_cap_style` is present on all
fifteen with an entry that has a `character_index` and no `object`.

"No list" and "no drop cap" are things Numbers writes down rather than omits, and a
writer that omits the table is not producing the same document. This matches the
`StandinCaptionArchive` pattern in
[findings-07-drawables.md](findings-07-drawables.md), where an empty message is written purely
to say the slot exists.

### A text box's paragraph style is a NAMED reference with no variation

Every text box in `33` points its `table_para_style` at a theme style, `'Body'` on fourteen
of them, `'Heading'` on the one labeled "this paragraph is a heading". Neither is a variation
and **neither has a parent**, so theme base styles are roots.

The two differ in exactly three properties:

```
                Body      Heading
char.bold       False     True
char.font_size  11.0      18.0
para.outline_style  1     2
```

**`table_char_style` is absent entirely** from every text box, because none has
character-level formatting. This is consistent with character styles applying to selected text
rather than to a container: with nothing selected and restyled, the table is simply not
written.

### A run with no object inherits from the paragraph

The character run table alternates styled and unstyled spans. An entry whose `object` field is
**absent** (`HasField("object")` is false, not an identifier of zero) carries no character
style, and the text there takes the paragraph's formatting:

```
character_index=0     hasObject=False        the paragraph's own formatting
character_index=380   hasObject=True   -> a named character style
character_index=390   hasObject=False        back to the paragraph
```

The table is a sequence of overrides over a paragraph baseline, and a reader must treat a
missing object as "inherit" rather than skipping the entry or treating it as an error.

### Character styles live HERE, not in the table's style list

A table's `styleTable` holds paragraph and cell styles. **Character styles appear only inside
rich-text storages**, reached through the run table. Any survey of "the styles in a table" that
reads `styleTable` alone will not see a single character style, which is what caused two
wrong attributions recorded and corrected earlier in this file.

This matches the behavior the fixture documents in its own text: a character style cannot be
applied by selecting a cell, only by selecting text. It is available to text anywhere, cells,
text boxes, shapes, but always to a *range*, never to a container.

### Named character styles carry real properties, including tracking

From `32-named-styles`, user-created styles alongside Apple's built-ins:

```
'tabular numbers (lining + monospaced)'   font_features [(6, 0)]
'smallcaps'                                font_features [(33, 2)]
'smallcaps +2%'                            font_features [(33, 2)] + tracking 0.02
'Emphasis'   built-in                      bold = True
'Italic'     built-in                      italic = True
```

Anonymous character **variations**, exactly as paragraph styles do:

```
font_color + tsd_fill        override_count = 1     a color change
font_name SkolarSansLatn-El  override_count = 1     a weight change
font_name + italic           override_count = 2
```

The reference-plus-variation model established for paragraph styles applies unchanged to
character styles. A color change again writes both `font_color` and `tsd_fill` and counts as
one override.

### Small capitals and tabular numerals in a named style

In `32-named-styles`, the `smallcaps` style stores five pairs and the `tabular numbers`
style three:

```
smallcaps          (33, 2) (37, 1) (38, 1) (21, 0) (14, 4) (6, 1)
                   capital spacing, all small capitals, oldstyle, slashed zero, proportional
tabular numbers    (6, 0) (21, 1) (14, 4)
                   tabular, lining, slashed zero
```

`09-text-capitalization` carries `(33, 2)` and `(33, 0)` with `capitalization = kAllCaps`,
case-sensitive spacing and layout, which is what makes its all-caps run render correctly.
`(6, 0)` is the counterpart of the `(6, 1)` that appears throughout, both type 6, number
spacing.

## A cell becomes rich text only while part of it differs

`117b-rich-text-styled` and `117c-rich-text-styles-chosen` style the cells of
`117-rich-text-base` through Numbers' menus and Text tab. Unless a row says otherwise, each
styles characters 6:13 of `Lorem 😀 ipsum dolor`, which are the emoji and `ipsum`.

```
117b A  6:13 Bold                       rich   char: @0 none, @6 None+bold, @13 none
117b B  6:13 Bold, then Bold again      plain  no storage, no paragraph slot
117b C  6:13 Bold, then the cell Bold   plain  record slot: Table Style 2 + bold
117b D  6:13 Bold, then cell Italic     rich   para @0: Table Style 2 + italic, runs as A
117b E  Heading, then 6:13 Bold         rich   char @6: None + bold false
117b F  the cell Bold, then 6:13 Bold   rich   char @6: None + bold false
117c G  6:13 Emphasis                   rich   char @6: Emphasis itself
117c H  Heading, cell Bold, 6:13 Emph.  rich   para @0: Heading + bold false; char @6: Emphasis
117c I  6:13 Emphasis, then 6:13 Bold   rich   char @6: Emphasis + bold false
117c J  14:20 Heading, three paragraphs rich   para @0 Table Style 2, @14 Heading, @31 Table Style 2
117b K  6:13 Bold, three paragraphs     rich   para @0 Table Style 2, @14 none, @31 none
117b L  6:13 Bold, a line break         rich   para @0 Table Style 2, @14 none
```

**The smallest storage Numbers writes is `A`'s.** It has `kind` CELL and one paragraph
entry referencing the section's stored style with no variation. Its `table_para_data`,
`table_para_starts` and `table_para_bidi` each hold `(0, 0)`, its `table_list_style`
references the list style `None`, and it has three character entries. It has no language
table.

**Uniform text is plain text.** Once no run differs, as in `B` and `C`, Numbers stores a
plain string again, and formatting that covers the whole cell is stored in the
record's paragraph slot.

**Formatting a whole rich cell changes its paragraph's variation** and leaves every run
alone, as `D` shows.

`118b-rich-text-collapsed` makes text uniform again in seven ways, on `Lorem 😀 ipsum
dolor` and on the three paragraphs of `117`.

```
A  0:6, 6:13, then 13:19 Bold               rich   char: @0 None+bold, one run
B  0:19, the whole text, Bold               plain  record slot: Table Style 2 + bold
C  0:19 Emphasis                            rich   char: @0 Emphasis, one run
D  6:13 Emphasis, then 6:13 None            plain  no paragraph slot
E  cell Body, 14:20 Heading, then 14:20 Body plain record slot: Body
F  6:13 Bold, then Bold again, 3 paragraphs plain  no paragraph slot
G  0:46, the whole text, Bold, 3 paragraphs plain  record slot: Table Style 2 + bold
```

**A cell is plain exactly when no run carries a character style and every paragraph
follows one paragraph style.** `D`, `E` and `F` return to plain text. A single run styled
over the whole text keeps the cell rich, whether its style is a variation, as in `A`, or a
named style, as in `C`. Adjacent runs of one style merge, as `A`'s three runs did.

**Formatting the whole text in one selection formats its paragraph.** Selecting the whole text,
as in `B` and `G`, stores the same thing as selecting the cell: a variation in the
record's paragraph slot. Styling the same text in pieces, as in `A`, stores a run.

**A run that overrides its paragraph stores the value explicitly**: `bold: false` in `E`
and `F`, as a variation of the character style named `None`. Over a named character
style, the override is a variation of that style instead, as in `I`.

**A property resolves through the run's variation, its named character style, its
paragraph's variation, then that paragraph's named style.** Quick Look draws `ipsum`
plain in `E`, `F` and `I`, and bold in `G` and `H`. In `H`, Emphasis wins over a Heading
whose variation sets `bold: false`.

**Every paragraph after the first has an entry, and an entry with no style keeps the
style of the paragraph before it.** `K`'s three paragraphs of one style hold `@14 none` and
`@31 none`, and in `J` Numbers restates `Table Style 2` at `@31` once the paragraph
before it is a Heading.

**A line break is not a paragraph.** Shift-Option-Return stores `U+2028`, and `L` holds
no paragraph entry for it. Option-Return stores `\n` and begins one.

**The record's paragraph slot references the same stored style as the first paragraph**
in 12 of the 14 rich cells across `03`, `32`, `36` and `117b`. A cell that follows its
section's style has an empty slot. The two exceptions, `03` A1 and `32` N1, still hold the
slot from before their first paragraph was restyled.

## Bold and italic choose the typeface's own font, never a synthetic one

`font_name` holds a PostScript name, and `bold` and `italic` are traits Numbers resolves
against the typeface of that font, drawing the font that carries them. Measured for PYB-268
on 25 November 2026 in `107-font-bold-italic`, Numbers 15.4, by reading which font each run
of its PDF export embeds and whether a run is sheared or stroked:

```
font_name stored          flags stored     font drawn
AvenirNext-UltraLight     italic           AvenirNext-UltraLightItalic
AvenirNext-Medium         italic           AvenirNext-MediumItalic
AvenirNext-DemiBold       bold, italic     AvenirNext-DemiBoldItalic
AvenirNext-Medium         bold             AvenirNext-Bold
Baskerville-SemiBold      bold, italic     Baskerville-SemiBoldItalic
IowanOldStyle-Roman       bold             IowanOldStyle-Bold
Papyrus-Condensed         italic           Papyrus-Condensed, upright, unsheared
AvenirNext-MediumItalic   italic           AvenirNext-MediumItalic
```

- **Italic keeps the weight** and draws the italic of the stored font, Ultra Light to Ultra
  Light Italic. A character style setting only `italic` is therefore portable across
  typefaces, which is how Numbers' own `Italic` style works.
- **Bold jumps to the typeface's Bold**, Medium to Bold rather than Demi Bold, so the flag
  offers two weights. Any other weight is a change of `font_name`.
- **A typeface lacking the trait draws its upright font.** No run in the export is sheared,
  and none is drawn with a stroke, so Numbers fakes neither bold nor italic.
- **Numbers writes the flags as the font's own traits.** Setting `AvenirNext-DemiBold`
  stores `bold` beside it, and `AvenirNext-MediumItalic` stores `italic`, so one drawn font
  has two encodings: an upright name with a flag, or the font's own name with its flag.

`32-named-styles` holds the same pairs a person made by hand, `HelveticaNeue-Bold` with
`bold` and `SkolarSansLatn-ElIt` with `italic`, which are the second encoding.

### The flags a run inherits overrule the font a style names

`00-created-style-postscript-alone-by-pybers` creates two character styles that name a font
and state no flag. Applied by hand in Numbers 15.4 on 1 December 2026:

```
style           font_name stated       flag inherited    font drawn
Demi Alone      AvenirNext-DemiBold    bold: false       Avenir Next Regular
Regular Alone   AvenirNext-Regular     bold: true        Avenir Next Bold
```

`bold` and `italic` are traits, not weights. When they agree with the named font's own
traits, Numbers draws that font exactly: `AvenirNext-DemiBold` with `bold` draws Demi
Bold, which is why Numbers writes `bold` beside every font macOS calls bold. When one
disagrees, inherited or stated, Numbers draws the typeface's font with the flagged traits
instead. A PostScript name alone therefore does not choose a font: a style naming one must
state both flags, `false` included, each as the font's own trait, or the paragraph beneath
decides. Width and optical size have no flag, so the name alone chooses them. Every
property that does not choose the font, OpenType features among them, applies to the font
drawn, so it reaches the named font only when the flags agree with it.

### macOS chooses the font a flag calls for, and Numbers draws that one

`148-trait-fonts-probe` states a bold or an italic that disagrees with the font, in 28 styles
over 19 typefaces, and `148b` is the PDF Numbers 15.4 exported from it on 31 December 2026.
All 28 are the font CoreText's `CTFontCreateCopyWithSymbolicTraits` returns when only the
disagreeing trait is changed, and the font itself where CoreText returns none.

The choice follows no weight or name a file states. An optical size can be lost, as bold on
`AJensonPro-Capt` draws `AJensonPro-Bold`, or kept, as on `MinionPro-Capt`. Italic on
`Gotham-Thin` draws `Gotham-BlackItalic`, since those fonts all state one weight. Archer's
Bold does not state a bold one, so bold on `Archer-Book` changes nothing. A rule by
typeface, weight and slant answered wrongly for one font in five, so pybers asks macOS, and
reports the font as unknown on any other machine.

### The bold flag is macOS's verdict on the font, which no file states

`110-font-bold-threshold` sets three fonts weighing between 511 and 589 through Numbers
15.4, on 1 December 2026: SF Pro Condensed Medium (540) and New York Semibold (568) are
stored with `bold`, and SF Compact Medium (556) without. No weight threshold separates
them. Asked of AppKit's font manager on macOS 27.2.1, each font's bold trait matches what
Numbers stored, and across 97 variable instances macOS resolves by name the trait is set
exactly when CoreText's weight trait is 0.24 or more. That weight trait does not follow
from the file: New York's instances carry Apple's standard values with no `STAT` weight
records, Bitter's Medium is 0.2 and its Black 0.8, and SF Pro's Condensed Medium crosses
the line at 540 where its Medium, 510, does not.

Static fonts are no better. Of 663 static fonts macOS installs, a weight class of 600 or
more is bold for 637, and the 26 others include Impact, Krungthep and Silom, regular at
class 400 with no bold bit yet bold to macOS, and Bodoni 72 Oldstyle Bold, whose bits are
all set and which macOS calls not bold. The `fsSelection` bold bit disagrees with macOS
for 101 of them. pybers therefore records macOS's verdict for every font in its catalog,
read when the catalog is extracted, and takes weight 600 as the dividing line only for a
font whose verdict is unrecorded.

### A feature the font lacks is ignored, never faked

`119-feature-font-lacks-probe`, which pybers wrote, states one feature per cell, each
on a font that carries it beside one that lacks it, read with fontTools on 10 December
2026. Numbers Creator Studio 15.4 opened it with no warning, and saving it unedited,
`119b-feature-font-lacks-saved`, kept every pair as stated. The PDF it exported shows
what it drew:

```
feature              font that carries it            font that lacks it
small-caps           Avenir Next, Baskerville (AAT)  Georgia, Helvetica Neue: lowercase
lining-nums                                          Georgia: its own oldstyle digits
oldstyle-nums                                        Helvetica Neue: its own lining digits
super                Avenir Next: superiors only     Arial: unchanged, nothing raised
                     for 1, 2, 3 and o
diagonal-fractions   Avenir Next: 1/2 as one glyph   Arial: unchanged
styleset(3)                                          Arial: unchanged
```

Numbers neither fakes a missing feature, as its synthetic Small Caps and Superscript
do, nor rejects the document. The text is drawn as if the feature were never stated, and
the pair stays in the file. A feature drawn only for the glyphs the font has a form for,
as Avenir Next's superiors are, is a fact about the font rather than about Numbers.

### A font no Mac carries opens, and Numbers asks the person to replace it

`00-created-style-missing-font-by-pybers` creates a character style naming
`PybersMissing-Regular`, which no Mac carries, and no text uses it. Opened in Numbers 15.4
on 1 December 2026, the document opens normally and shows a banner, "This spreadsheet has
a missing font.", at once, so Numbers warns about any style naming a missing font, used
or not. Its arrow opens "Choose which fonts to replace.", listing `PybersMissing-Regular`
with a warning beside every other font the document holds, each "(Don't Replace)". Numbers  <!-- standards-ok: Numbers' own button label, quoted -->
neither rejects the document nor substitutes a font on its own. A PostScript name pybers
does not know is therefore safe to write: the person is told and chooses.

Accepting Avenir Next Regular as the replacement and saving, `109-missing-font-replaced`,
rewrites the style's own `font_name` to `AvenirNext-Regular`, its `override_count` still
1, with no variation or override added, as the dialog's "affects the entire spreadsheet,
including paragraph styles" says.

### A font that one weight and slant do not choose has a PostScript name of its own

`108-font-optical-width-variable` sets each font through AppleScript, and Numbers stores
its PostScript name and nothing else: Adobe Jenson Pro's Caption, Subhead and Display at
weight 400 as `AJensonPro-Capt`, `-Subh` and `-Disp`, `AvenirNextCondensed-DemiBold`, and
SF Pro's named instances as `SFPro-Medium`, `SFPro-Semibold` and `SFPro-CondensedSemibold`.
SF Pro Semibold also stores `bold`, and SF Pro Medium does not, each as macOS calls it. The
optical size and the width are therefore chosen by the font's name, and no field records
either. Numbers 15.4 offers a variable font's named instances and nothing between them. On
25 November 2026 the Text inspector's font menu listed every SF Pro instance, Ultralight to
Black at each width, Regular, Expanded, Condensed and Compressed, with their italics, while
neither it nor the Fonts panel showed a weight slider. A style therefore only ever names an
instance, by that instance's PostScript name.

## Lists are nine-level arrays

Every list property is an array with one entry per nesting level, nine of them, whether or
not the text nests:

```
label_types    0 = none,  2 = bullet from `strings`,  3 = number
strings        the glyph per level, e.g. ['■','•','•','•','•','•','•','•','•']
indents        per level in points, e.g. [0, 11, 22, 33, 44, 55, 66, 77, 88]
text_indents   per level
geometries     scale, baseline_offset, scale_with_text
number_types   for numbered lists
tiered_numbers whether a level shows its ancestors' numbers
```

A bullet's size is `geometries[level].scale` and its vertical nudge is
`geometries[level].baseline_offset` in points. Measured across `32`, and unambiguous:

```
200%              scale = 2.0     baseline_offset =  0.0
100%, -2pt        scale = 1.0     baseline_offset = -2.0
100%, +10pt       scale = 1.0     baseline_offset = 10.0
'Named Bullet'    scale = 1.35    baseline_offset =  1.0
```

`scale` is a multiplier where 1.0 is 100%, so the UI percentage divided by a hundred.

List styles follow the same reference-and-variation model as everything else: named ones,
`'None'`, `'Bullet'`, `'Numbered'`, and a user-created `'Named Bullet'`, plus anonymous
variations carrying only what differs, such as a single overridden `strings` array to change
one glyph.

## The height and width text takes

Measured in Numbers 15.4 from 28 to 29 December 2026 in `132` and `138` to `147`, most of it
against predictions saved before Numbers opened the document. pybers reads each value from
the font on the machine, and `tests/test_row_heights.py` compares every row Numbers saved.

**A line is its font's ascent, descent and gap, each scaled to the type size and rounded to
a whole point, a half upward.** They are the `hhea` table's. The last line omits its gap,
unrounded. In a line of several fonts the ascent and the descent are each the greatest, and
the gap is the tallest font's.

**A font whose accented capitals rise past its stated ascent gains a fifth more.** Where its
gap rounds to nothing at the type size, each line but the last gains a fifth of the ascent and
descent, each rounded first, and the fifth is rounded in turn. The height of `É` separates 69
of the 70 fonts measured in `142` to `145` that draw one, as Helvetica, Times and Palatino gain
it and Georgia and Verdana do not. Three fonts without an `É` gain nothing. The rule was found
by searching those fonts, so `146` tested it on 40 others drawn at random, each predicted
first: all 40 were right, six of them fonts that a rule of reaching no further than one em gets
wrong.

**No rule is known where `É` exactly meets the ascent and the font states a gap.** Didot gains
the fifth and Big Caslon does not, so pybers reports such a font's height as unknown.

**Of the 2,158 fonts with Latin letters on the measuring Mac, pybers measures 2,059.** The rest
are 75 whose shape changes with type size (`opsz`), 17 kerned only by Apple's `kerx`, 5 at the
tie above, one that substitutes by context in a way pybers does not follow, and one without
widths. Numbers ignores Apple's `trak` spacing table, so pybers does too.

**Line spacing applies to every line but the last:**

```
lines, m          natural + (m - 1) x (natural - gap)
exactly, p        p, and the last line 0.8 x p + its own font's descent
at least, p       the greater of p and natural
between, p        natural + p
```

A fixed height therefore hides every font but the last line's, whose descent remains.

**A baseline shift makes its line taller** by the shift, above for raised text and below for
lowered, except at a fixed line height.

**Lines break by Unicode's UAX #14.** A hyphen or a slash breaks after it unless a digit
follows, so `2026-10-21` stays whole, a dash breaks after it, Japanese breaks between
characters but not before closing punctuation, and a word wider than the line breaks within.
A character advances by its font's width, its kerning with the next, and the letter spacing.

**The larger of two paragraphs' spaces applies**, `141` drawing 20 points between one stating
20 after and one stating 20 before, and 30 between 30 and 8. Neither shows above the first
paragraph or below the last. Quick Look draws a paragraph's background over its space.

**Numbers fits a row as though unindented when the first line has no indent.** It draws a
left or a right indent, but a row of text indented 40 points on the right alone is fitted to
two lines and cuts off its third. Indents typed in Numbers' own Layout tab do the same, 0.35 in
on the left and 0.14 in on the right cutting off a fifth line. A first line indent is measured
from the text's edge.

**A text box as wide as its text ignores a right indent.** Its width is its widest line with
that line's own first or left indent, so a right indent of 24 points adds nothing (`147`).
