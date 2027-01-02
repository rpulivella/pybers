# Decisions and their reasoning

The long form of settled calls. `CLAUDE.md` states each decision in a line or two
and refers here. This file keeps the reasoning, so a settled call is not
re-litigated from scratch. Nothing here is a rule. The rules are in `CLAUDE.md`.

Moved out of `CLAUDE.md` on 4 September 2026, which had grown to 357 lines with two
history sections making up 40% of it.

---

## Why this exists

`pybers` stands on the shoulders of
[`numbers-parser`](https://github.com/masaccio/numbers-parser) by
[masaccio](https://github.com/masaccio), an open-source project that reverse-engineered
Apple's entirely undocumented `.numbers` archive format (the protobuf schemas, the
compression, the formula AST) from nothing. That is a rare, substantial piece of software
archaeology, and it is the actual foundation of everything here. Real thanks are
owed for it existing and being open source at all, and nothing below should read as a
complaint about that project.

A renovation-budget project used a fork of `numbers-parser` extended with
formula-writing support, to edit real `.numbers` files directly. Pushing that young
feature branch further, on real files, surfaced some real correctness bugs, ordinary
friction from extending a young branch, not a reflection on the project as a whole
(that fork is a separate checkout kept outside this repository, see the note below):

1. `Table.write()` silently dropped a cell's `Style` (alignment, fill, font) unless a
   `preserve_format=True` flag was passed, and even then only worked after a deeper fix.
2. `set_cell_style()` assigned a `Style` object by raw Python reference, so two cells
   could share the identical mutable object, mutating one cell's style at save time
   silently corrupted an unrelated cell's formatting.
3. The row-insert helper's reference-shift regex moved *both* ends of a range token
   (`C3:C25` → `C4:C26`) when only the end nearer the insertion point should move,
   silently dropping rows from the start of `SUMIFS`-style ranges.
4. A number-format decoder crashed (`TypeError`) on certain `None`-valued fields instead
   of defaulting them.

Plus a couple of known, unaddressed gaps hit along the way: fragile merged-cell handling
(a phantom merge-anchor could throw `ValueError: Value out of range` at save time), and no
way to relocate a block of cells as a unit. Two of the four bugs above were actually
diagnosed, fixed, and committed back into that fork (see its own git history, and the
patch set kept with it). The intent was always to leave things better, not just extract
value.

`pybers` exists for reasons independent of any of that: this developer wanted dataclasses
instead of the existing object model, a library-and-CLI/TUI split, and first-class named
styles from the start, things worth a clean design rather than retrofitting onto
someone else's architecture. **New project, not a fork, decided.** A GitHub-style fork
carries git lineage and implies staying API-compatible with upstream, and neither fits an
approach this different (dataclasses, camelCase, a dual-consumer library/CLI split, named
styles). numbers-parser is **not vendored here** (see the note below), and it is not a
dependency this project extends. Some of the fixes documented above may be worth proposing
back upstream at some point, separate from this project's own direction.

**Python, not Rust, decided.** The reverse-engineered iWork archive protobuf schemas
already exist in Python, and rebuilding that reverse-engineering in Rust would re-derive
the schemas for no functional gain. The actual use case (Python scripts driving real
`.numbers` edits end-to-end) and the stated goal (`pip install pybers`) are both
Python-ecosystem targets, and `.numbers` files are small enough that this is not a
performance-bound workload. If a Rust core is ever wanted, PyO3 bindings are the path,
not a rewrite.

### numbers-parser is NOT vendored here: removed 27 August 2026

It was, under `reference/`: 353 files, 31 MB, committed. That was a mistake and the whole
path has been **purged from git history**, not merely untracked, because this repository is
going open source and a rewrite is cheap now and impossible later.

**What it was actually used for was one lookup table.** Every decode in this project needs
`typeId` -> archive class name, and that came from numbers-parser's generated `mapping.py`.
That table was extracted into a local file (581 entries) that is git-ignored, read only by
local audit tools, and never imported by anything under `src/`. Nothing else in the
checkout was in use.

If that table is ever lost, regenerate it from
[`numbers-parser`](https://github.com/masaccio/numbers-parser), which is where it
originated and which remains the place to look when studying how upstream solved
something.

**Do not re-vendor it.** If a future need seems to call for it, extract the specific data
into `workarea/` as data, the way the type map was.

---

## Document is the single handle, decided 31 August 2026

`pybers.open(path)` returns a `Document`, and that one object is the whole public surface.
It holds the entire document in memory, it is what `document.save()` writes back, and
every edit a developer makes is a method on it or on something reached through it. There
is no session, no workbook, and no second noun to learn.

The alternative considered was a separate object owning the package while `Document`
stayed pure data. It buys layering purity at the price of handing the caller two things
that are always used together, which is the wrong trade for a library meant to make
editing a `.numbers` file as ordinary as opening one.

Two consequences that are easy to get wrong:

- **`Document` carries archive state, not only model state.** Saving mutates the archives
  that were read rather than constructing new ones, so that whatever the model does not
  yet represent survives untouched. That state is private, and excluded from equality and
  `repr`, so `Document` still reads as a dataclass to a caller.
- **A feature's model types never import its archive halves at module scope.**
  Whatever mechanism `Document.save()` uses to reach the writer, a function-local import
  is the only form allowed, and `sheet.py` guards its one type reference behind
  `TYPE_CHECKING`. Stated as a rule about the model's own modules because that is what is
  enforceable: importing a feature runs `pybers/__init__.py` first, which imports
  `pybers.reader`, so the persistence layer arrives regardless. The earlier wording said
  the model stays importable without it, which was never true through the ordinary path.

---

## A created sheet or table starts from the pybers reset, decided 14 September 2026

A spreadsheet built by a program serves a different purpose from one built in the
interface, so pybers does not start from Numbers' own new sheet or table. It starts from a
reset, in the sense of a CSS reset: every value stated, nothing inherited from a theme by
accident. The measurements behind it are in `docs/findings/findings-10-creation.md`.

A created **sheet** prints 1:1, with autofit off and a content scale of 1.0, because
printing at true size is Numbers' strongest use. Its margins are 1 in at top and bottom and
0.75 in at left and right, and its headers and footers are empty, with no page number. Its
background is the theme's sheet style, which fills white: a sheet without a fill was the
intent, and Numbers cannot make one, so pybers does not write one either.

A created **table** has no gridlines and no border, no header rows, columns or footer, and
no title or caption. Its text is Seravek Regular at 11 pt on exactly 15.5 pt with lining
tabular numerals, a typeface every Mac, iPad and iPhone carries although no font menu
lists it (findings-04-text.md), with wrapping off so written output never reflows a row. Cells
keep Numbers' 4 pt padding, rows are 24 pt, one exact line plus the padding with half a
point to spare, and columns are 72 pt, exactly 1 in, so a table's printed width is simple
arithmetic.

The text style is a named paragraph style, `pybers-base`, created once per document and
found again by name, so a Numbers user restyles every pybers table by editing one style.
The name leads with `pybers` so later styles sort beside it, and carries no leading `.` or
`_`, since Numbers hides neither.

---

## Dependabot advises and opens no pull request, decided 5 October 2026

Dependabot alerts report an advisory against a dependency `pyproject.toml` declares, or
against an action a workflow uses, and each alert reaches a maintainer by email.
Dependabot opens no pull request of either kind, a version update or a security update.

A version update has almost nothing to raise. `pyproject.toml` declares floors and the
repository holds no lockfile, so a new release already satisfies every requirement
without an edit. Security updates are off because each would arrive as a pull request
with no ticket, no template body and no CHANGELOG entry, which every other change
carries and the `readiness` check expects.

The per-pull-request scan PYB-76 landed already reports an advisory against the resolved
environment in the `readiness` comment, so alerts cover the time between pull requests.
An action that falls behind with no advisory against it goes unreported, which costs
nothing while it carries no vulnerability.

`/pr-review-code` opens with `deps report`, which lists the open alerts and every
declared package installed at less than its newest release. It informs and blocks
nothing, so the `readiness` scan stays the only dependency check that gates a merge.

No rule auto-dismisses an alert, because the dev dependencies run in CI with the
repository's token and an alert nobody reads defeats advising. Automatic dependency
submission stays off: it spends Actions minutes to find the indirect dependencies, which
the per-pull-request scan already resolves.

---

## Writing values and formats, decided 16 October 2026

Settled for PYB-217, PYB-144 and PYB-145 across three users simultaneously: a person at the
command line, a script through `import pybers`, and an agent holding several documents
open. Whatever serves one of them must read the same way to the other two.

**A value's kind follows its Python type.** `Decimal` is a number, `str` text, `bool` a
boolean, `datetime` a date and time, and `timedelta` a duration. An `int` is accepted as the
exact number it holds, and a `date` as midnight, which is how Numbers stores a date typed
without a time. A `float` is rejected with a message naming `Decimal`, because Numbers keeps
numbers as decimal128 and a binary float carries rounding error into a document that never
had any.

**A date is wall-clock time with no zone**, because that is all Numbers stores, as PYB-218
measured. pybers reads one as a naive `datetime` and writes a naive one as it is. An aware
`datetime` is converted to the document's time zone and its wall-clock time written, so a
caller holding real moments never strips zones by hand. The document's time zone is a
`tzinfo`, or a name handed unchanged to `zoneinfo.ZoneInfo`, so Python and not pybers decides
which names are valid. It defaults to the zone pybers is running in, is set once with
`pybers.open(path, timeZone=...)` for a result that does not depend on where the code runs,
and lives only for the session, since the file has nowhere to keep it. Rejecting an aware
`datetime`, as openpyxl and pandas do for Excel, was weighed and rejected for the friction
it puts on every caller.

**A cell that changes kind takes Numbers' Automatic format for its new kind**, as a value
typed into a fresh cell does. A boolean therefore shows TRUE or FALSE, and a checkbox is
chosen as a format and a control together.

**A format is a member of one closed family, `CellFormat`**, with one frozen dataclass per
family: `CellFormatNumber`, `CellFormatNumberCustom`, `CellFormatDuration`,
`CellFormatCurrency` and the rest. `CellFormatAutomatic` and `CellFormatUnknown` are
members too, so a format nobody chose and a format pybers cannot decode are explicit values
rather than `None`, and a `match` over a cell's format is exhaustive. The names lead with
`CellFormat` so the family sorts together and never collides with text or table
formatting. An abstract base gives every member what it shares, its discriminator
`formatFamily` among it, a `CellFormatFamily` listing the families, and `CellFormat` is the
union a `match` uses. `CellFormatAutomatic` holds the format Numbers chose, so whether a
person chose a format is the member a cell reads as, with no flag beside it.
Typed objects were chosen over the alternatives other libraries take, a format string as in
openpyxl or keyword options as in numbers-parser, because Numbers has no format syntax to
borrow and a misspelled keyword fails late or not at all.

**A control is a closed family of its own beside the format.** A slider, a stepper and a
pop-up menu show their value through an ordinary format, so none of them is a format. A
checkbox and a star rating are a format and a control both, since Numbers stores a format
entry for each and also its editing control. `CellControl` is the union of
`CellControlCheckbox`, `CellControlStarRating`, `CellControlSlider` and
`CellControlStepper` with the minimum, maximum and increment each specifies,
`CellControlPopUpMenu` with its items, and `CellControlUnknown`. A control answers itself
whether it can show a value, and a value write consults it to decide whether a cell keeps
the control.

**Each family rejects a malformed member at import.** `pybers/_family.py` holds both to
one shape. A member extending another raises when its class is created, and a
member that is not a frozen, slotted dataclass, that the union omits, or whose
discriminator is missing or repeated stops the import. Each member is `@final`, so mypy
holds the same line, and the structure holds by construction rather than by review.

**A format belongs to no document.** One read from a cell in one document applies to a
cell in another, and the writer finds or adds the matching entry in that table's format
list. Every format has one text form tagged by its family, which `pybers set
--cell-format` reads and `pybers show` prints, and the JSON form carries the same setting
names as an object, so a machine reads one grammar and a person another.

**A value's kind and format always agree.** A write that would leave a format on a value it
cannot show, such as a duration format on text, is rejected, specifying both, unless the caller
passes `CellFormatConflict.AUTOMATIC`, which falls back to the Automatic format and reports
it. The policy is a parameter of the library and of an agent's calls, and other writes can
take it later, an import or a fill among them. A formula and an empty cell are not judged:
Numbers displays a cell through the format slot of its value's kind, so a format given to either
waits in its family's slot, chosen, until a result or a value of that kind arrives, as
findings-11-formats.md measures.

**A write reports each cell whose kind or format it changed**, before and after, and a
preview reports the same without writing. Nothing about a column or a row is special:
a write touches the cells it selects, and a caller reads any pattern across them from the
cells themselves.

**One call sets every part of a cell, and each part alone.**
`document.cellSet(selector, value, format=..., control=...)` sets any of a cell's value,
format and control on every cell the selector matches, a part not given `UNCHANGED` and
a control of `None` removing one, and the style tickets add a cell's styles to the same
call. A control is its own part rather than a format, as a control family beside the
format records, and each of PYB-240 to PYB-244 teaches the writer one. Setting only a format is that call given no value, so no second call does it. The call
sits on the document because its selector selects the tables, writes every cell the
selector matches, and returns each change it made and each part it skipped, and why.

**A custom number format is a structured value** holding its positive, negative and zero
forms, the shape Numbers stores. A shorthand parser may later build one, and the structured
value stays the form pybers stores.

**Currency has one home** that the format code and the formula code share, since a
formula's result can be a currency amount, and so can a cell's value (PYB-220). A currency
amount is one value, a `CurrencyAmount` holding a `Decimal` and an ISO 4217 code, because
a Python caller expects an amount to carry its currency, as `py-moneyed`'s `Money` does.
The code has one owner, the format entry Numbers stores it in, so the value is built from
that entry on read rather than holding a copy.

**No format bit is written before it is decoded.** PYB-219 decodes each family's archive
and flag bits, and the format work splits by family on its findings.

**On the command line, the verb comes first**: `pybers set FILE SELECTOR VALUE`. A file
first would leave `diff A B`, `import` and `export -o` without a consistent place, and the
bare `pybers FILE` already covers looking at one document. `set` infers a value's kind and
`--kind` overrides the inference. Should inference prove unreliable, `set` falls back to text
unless `--kind` specifies a kind. The inference is one table of parsers built on the standard
library, tried in order, rather than a chain of conditions. `set --cell-format` sets a
format by its text form, with or without a value, since `--output-format` chooses every command's
output. A writing verb changes FILE itself, since the verb states the act, as a
database tool changes the database it is given. `--preview` writes nothing, the flag named
for its effect, and `-o NEW` writes a new document instead, rejecting any file that
exists, so no option changes its meaning with the file it is given.

---

## A cell's position, how it is referenced, and how far apart two are, decided 19 October 2026

Three types, each one idea. **`CellAddress`** is where a cell sits in any table: a row and a
column counted from one, bounded by the largest table Numbers holds, with no table and no
`$`. **`CellReference`** is how a part references a cell: an address, a lock on each axis,
and the table it specifies when its context needs one. **`CellOffset`** is a signed distance in
rows and columns.

**A lock belongs to the reference, never to the address.** `B3`, `$B3`, `B$3` and `$B$3` all
reference one address and differ only in how they move when a formula is copied, so every
formula reference carries both locks, each set or cleared. Keeping the lock out of the address
is also what enables a table to key its cells by address with no normalizing step: two spellings
of one position are always one key.

**A reference is qualified only as far as its context needs**, the model of a path or a
URL. `B3`, `Q3::B3` and `Budget::Q3::B3` are one type, its table and that table's sheet
given by `TableReference` and `SheetReference`, typed rather than bare strings. A
reference's text is the cell it selects, and finding that cell from a document is a
selection, which reads text by its positions as the next decision records. `table.cell`
takes `B3` alone or a qualifier naming that table. A qualified and an unqualified
reference compare unequal, as two paths do. Merging position and qualification into one
type was weighed and kept apart from the address, because every lookup would first strip
a qualified key.

**An offset is its own type**, because an address is counted from one and bounded, and an
offset is signed and may be zero. An address plus an offset is an address, an address
minus an address is an offset, and two offsets add, which is the `datetime` and
`timedelta` algebra. A formula stores a relative axis as exactly this signed distance and a
locked axis as a position, so the three types meet what Numbers keeps.

**Iterating a table yields addresses**, portable to any table, which is what a template, a
move within one table or a conversion wants. Anything gathered across tables, a search, a
change report or a document-wide walk, yields qualified references, since a result that
leaves its loop must say where it was.

**The input aliases are named for what they accept**, `CellReferenceLike` and
`CellRangeLike`, in the style of `os.PathLike`, so the word address specifies one type and the
text syntax, never an alias.

---

## A reference is a path, and a selector is CSS, decided 20 October 2026

Selecting cells borrows two models a developer already knows, one for specifying a single
cell and one for matching many.

**A reference follows `pathlib.Path`.** It is qualified only as far as its context needs,
the way a path is relative or absolute, and every lookup resolves through the one
resolver, as a path resolves against its working directory. `cell.address` and `cell.reference` are a path's
name and its resolved form, and an offset between two addresses is a relative path.

**A selector follows CSS.** It matches sheets, tables, ranges and cells by pattern and
returns their references. The `::` chain is the descendant combinator, `Budget::*, Notes::Table 1` is
grouping, and `Q*::*` is a partial match on names. CSS also offers what an agent asking for
cells by meaning rather than by position needs: a condition on a cell's kind or format,
in the manner of an attribute selector (`[kind=duration]`), a state, in the manner of a
pseudo-class (`:empty`, `:formula`, `:header`), a position by pattern, in the manner of
`:nth-child` (every second row, every third column), and negation, in the manner of
`:not()`. One string can then ask for every duration in every quarterly table that is not
a header, and the table-structure read and JSON export answer to the same selectors.

**A position always specifies the same part**, so no selector reads two ways, as
`library-design.md` sets out under Addresses. Reading a name as the widest part it could name, a sheet before a table, was weighed and
rejected, because a table sharing a sheet's name is then reachable only by accident, and an
agent cannot tell from the text alone what it will select.

**A reference has one text form, which every reader reads.** `pybers.addressing.text` escapes each name and joins the names with `::`, and every reference type, the selector parser and the typed lookups read that text through it. A path reads back from its own string, and a reference printed in one form and read in another drifted once: `document.table` rejected the `Sheet 1::Table 1` its own rejection offered, and a sheet named `Budget, draft*` printed text that read as two selector groups. Escaping every character the selector treats specially, rather than `::` alone, makes a printed reference an exact selector too, so one text serves a script, a command and an agent. Numbers' formula text is a grammar of its own and keeps Numbers' form.

**One resolver, written in its simplest form.** It walks the sheets, tables and cells a
selector reaches and parses the text on each call. The typed lookups, `document.sheet`,
`document.table`, `sheet.table` and `table.cell`, are one-group selections through it,
and there is no other lookup by name or address. An index is added only where
`findings-13-selection.md` measures the walk too slow, and every call changing the parts it
indexes then updates it.

**Matching is apart from acting**, as in CSS, where a property that does not apply to an
element is ignored. A selection returns references and changes nothing. An action states
the selections it accepts: one acting on each cell, as `cellSet` does, applies to every
cell it can and reports each it did not, and why, and one needing one block or one table,
as a merge does, rejects any other shape before writing, listing what matched.

pybers borrows from CSS elsewhere too: a created table starts from a reset in the sense of
a CSS reset, and an item on a sheet is placed by the anchor names of `background-position`.

**A preview is a change left unsaved.** No call takes a `preview` argument: a script
makes the change in memory and does not save, and every command's `--preview` does
exactly that, so a preview reports the change's effect because it is the change.

## The JSON form, decided 24 October 2026

One JSON structure for a document and each part of it, which every tool reading or
writing pybers' data agrees on, built in PYB-259. `pybers.formatJsonForm` writes it and
`pybers.parseJsonForm` reads it back into an equal model. A model with unsaved edits
reads back with the same form but compares unequal, since equality includes the stored
record a save replaces, and the form carries a cell's displayed value rather than that record.
It is the only serializer pybers holds: `--output-format json` in every command, the golden
confirmations and any script reach it, so no two of them can disagree. A `Color` writes
its own form too and reads back equal, its fields rather than its text, and fonts
write one form holding every font shown, so a list of thousands carries its version
once.
`src/pybers/interchange/schema.json` describes it, generated from the model.

**What a command prints as JSON reads back.** A command's stdout under `--output-format json`
is a JSON form `parseJsonForm` reads, never a report shaped for one command: `show` and
`set` print the parts they reach, a selector's parts always as an array, and a part a
write skipped is a diagnostic on stderr, as `Written:` is. A `Check` and the region
`locale` prints are the exceptions: the first describes the file and the machine, and
the second is the document's `localeIdentifier` under the key its form gives it.

**A key is the model's own public name.** `Cell` writes `value`, `kind`, `formulaText`,
`valueCached`, `presentation`, `cellStyle`, `unrecognizedTypeCode` and `formula`, in the order
`pybers show` prints them. What describes where a value sits rather than what it is,
such as `Cell.table` or `Cell.reference`, is omitted, and so is the session's time
zone, which the file has nowhere to keep. A document carries its language and region as
its `localeIdentifier`, rather than as the currency symbols pybers reads from it. Each feature owns the form of its own types,
beside its archive halves, and the mechanism in `pybers/interchange` knows no feature.

**Each value follows one rule.**

| kind | value |
|---|---|
| number | a bare JSON number with its exact digits, read back with `parse_float=Decimal` and `parse_int=Decimal`, never a string and never a float |
| currency | `{"amount": …, "currency": "CHF"}`, the amount as a number is |
| text, rich text | its plain text |
| date and time | ISO 8601 with no offset, `2026-10-24T13:45:00`, since a cell stores wall-clock time |
| duration | ISO 8601 in days, hours, minutes and seconds, `P1DT2H30M`, since a month has no fixed length |
| boolean | `true` or `false` |
| empty, error, unknown | `null`, an unknown cell carrying its `unrecognizedTypeCode` |

A formula's `value` is the one Numbers last cached, and `valueCached` says so. It is
read-only, so a reader may omit it, and a reader rejects one contradicting the
formula. A formula given no value is held uncalculated. A sentinel is its name, an
address its text, and a member of a closed family carries its discriminator first, a
public property of the family's base named for its subject: `controlType` for a control,
and `formatFamily` for the format family PYB-145 builds.

**A formula is its text, and its nodes too where the text loses them.** `formulaText`
is the text Numbers displays. Where it would not parse back to the stored nodes, such as a
formula holding typed whitespace or a broken reference, `formula` carries the nodes by
their type codes, and otherwise `"WITHHELD"`. A reader uses the nodes only when they show
as the text, and rejects the cell otherwise. A formula that has no text, such as a pivot
table's total, reads `"UNDETERMINED"` beside its nodes, so one cell never keeps the rest
of its document from being read.

**A part carries its document's table directory.** A sheet, table, range or cell lists
every table of its document, with its sheet and size, and reading the part back rebuilds
the rest as empty stand-ins. Whether Numbers writes a table's name bare or with its sheet
depends on every table in the document, so a part read alone parses its formulas exactly
as the whole document would.

**A form builds a document through the calls a script makes.** A table's headers, merges,
sizes and styles each go through the model's own call, so a form reaches no state a script
cannot, and the reader holds no rule of its own. A row or a column is keyed by its address,
`"3"` or `"B"`, as a cell is, since an address of row 0 cannot exist where a number can. A
style is held as given, since a document Numbers made may hold one pybers would not set,
and the save judges it.

**A track is rebuilt by what a person set, never by what a filter did.** `trackStyles`
holds each track a person hid or sized, and `trackStylesComputed` is read-only and holds
each one not showing, by what hides it.
The form rebuilds no filter and no category, so a row only one of those hid is rebuilt visible: recording it as
hidden by a person would be untrue, and a filter applied again hides it again.

**A filter belongs to its table, and is no part of a style.** Numbers keeps one filter for a
table's rows, beside its hidden states, and a cell, a column or a range holds none of it. It
judges what cells hold, so `table.filter` and the JSON form's `filter` stand apart from
`tableStyle` and `trackStyles`, and only its effect on a row, the computed visibility `filter`,
reads as a style does. A group of rules for each column is kept, since rules on one column match
any of them whichever way the columns are joined.

**A form lists what pybers cannot write, and never holds it.** A table's `unsupported` is
its model's own property, such as `filter` or `conditional highlighting`. Raw archive data
in the form would tie a reader to one version of Numbers. `pybers show` prints the list
beside its JSON, and rebuilding a document from the form warns of each, through Python's
`warnings`, which a script already knows how to silence or raise.

**A table that something unsupported relies on keeps its rows, columns and headers.** A
filter finds its column by position, so removing a column to its left would leave it
filtering another. Following the change means understanding the feature, and rejecting it
needs only its presence, so pybers rejects it until it supports the feature.

**Automatic is a member of the format family, holding the format it chose.** The chosen
bit and a format's settings are independent in the file, and an Automatic format holds
settings of its own, so a bare `automatic` would lose both. `CellFormatAutomatic` carries
the format Numbers picked in `computed`, a `CellFormatShown`, which is every member but
Automatic, so a format a person chose stays distinct from the same one Automatic picked.

**Styles, rich text and drawables follow the same rules, built by their own tickets.**
A cell carries `cellStyle`, the properties set on the cell alone, since Numbers never
names a cell style, and `paragraphStyle`, the named style it follows and the variation
set on the cell alone. The document carries its named styles once, in `styles`, and a
cell specifies the one it uses. Rich text carries each paragraph with its paragraph style and
each run with its character style, its offsets counted in Python characters, converted
from the UTF-16 code units the file stores where pybers reads and writes them. A text box
carries its text by the same rules, and a sheet its `drawables` in z-order. A cell's
borders are `borders`, and a table's lines and banding its `tableStyle`. The form never
carries a style, text or drawable pybers did not read.

**Any change to the form's shape is a new version.** `jsonFormVersion` opens every form
and is a whole number. Adding, removing or renaming a key, or changing the rule a value
follows, changes the generated schema, which a test holds to the committed one, and moves
the version by one. A reader rejects any version but its own.

---

## A document's language and region, decided 27 October 2026

A document is changed to a language and region as Numbers changes it, for PYB-272, and
`docs/findings/findings-12-language-and-region.md` records what Numbers rewrites.

**Formula text stays in its English, `en_US` form** whatever the document's language and
region. Numbers stores the same formula nodes in every locale and only displays them with
the region's separators and the language's function names, so the text pybers reads and
writes specifies the formula exactly, and one form serves every document.

**A region's locale fields are built from macOS's locale data, never copied.** Numbers
takes them from macOS's ICU, so a local extractor reads that data on a Mac into a table
committed to the package, as `functions_extract.py` reads the Numbers app, and a release
ships whatever table is committed. pybers builds each field from it as it builds any
other, and copies no bytes from another document, here or anywhere. Babel was the other
candidate, and its CLDR, a release behind macOS's and without Apple's tailoring, disagrees
with Numbers in 5 of 96 measured fields. A test holds the fields built for each
measured region equal to those Numbers wrote. Once, and again when the extracted data
changes or a new major version of Numbers ships, every region the table holds is tried in
Numbers, and a region Numbers does not accept is rejected.

**A region change marks every formula for recalculation**, as an edit marks the cells it
changes. A result such as `DOLLAR` or `FIXED` depends on the region, and pybers calculates
nothing, so Numbers recalculates them when it opens the document. The golden for each
region confirms that Numbers does.

---

## A formula's nodes have no one visitor, decided 29 October 2026

Four operations walk a formula's nodes: reading them from the archive, encoding them back
into it, and two rewrites, restructuring after a row or column edit and relocating after
a move, fill or paste. For PYB-278 they were weighed as one visitor and are kept apart.

**Reading and encoding translate, and a visitor would hide the translation.** Reading
dispatches on the stored node type, an integer, to build a node's content, and encoding
matches on that content to patch the stored node. The two run in opposite directions over
different types, so a visitor over one would describe neither. Each keeps one exhaustive
dispatch, and mypy checks that encoding's `match` covers every kind of content.

**The rewrites share one walk, `mapFormulaNodes`.** Restructuring, relocating and
clamping a pasted range to its table's edge each rewrite a node's reference or range and
leave every other node alone. The walk returns the formula it was given when no node
changed, which is how a caller tells that nothing moved. Each rewrite then describes only
its effect on one node.

---

## A document created from nothing, decided 2 November 2026

`pybers.create(locale)` builds a document from the least Numbers both opens and enables a
person to extend, which PYB-261 measured (findings-10-creation.md), rather than from a
template Numbers made. A template would carry Numbers' bytes into every created document,
and more than 500 archives a script never requested. The less a created document holds, the less a
future Numbers can find wrong with it, but a document Numbers opens and then crashes on
the first inserted table is damaged, so the floor is set by what a person can add.

**The region is the one decision a creation makes.** It is written as a person choosing
it in Numbers writes it, `has_user_defined_locale` true, so the document keeps its region
on a Mac set to another. The creation region is the same one.

**One sheet holding no table is the floor, and pybers keeps it.** Numbers opened and
saved a document holding no sheet, so the rule is pybers' own: a person deleting the last
sheet in Numbers gets a new one, and whatever works with a created document builds its
tables. The sheet is created as every created sheet is, in the reset's page setup with
fit to page off, and the page size is left to Numbers.

**The theme offers one preset of each kind a person adds, in the pybers reset.** Each
root style states the properties Numbers states on every root style of its type, valued as the
Blank theme states it and read into a generated table rather than copied, every text slot
of the table preset names `pybers-base`, and the table preset has no gridlines, outline or
banding and does not wrap while every stroke choice stays offered. The chart preset names
centered text of its own, since Numbers centers whatever text style a chart names, and
every style Numbers looks up by key is built as the Blank theme states it, so Numbers
adds and rewrites no style on opening a created document (findings-10-creation.md). The rest stay as Numbers' Blank theme
values them until a ticket gives them a reset value. A chart preset keeps
Numbers' list lengths. When PYB-268 brings named paragraph and character styles, and
PYB-265 to PYB-267 cell and table styling, each builds these from its model's defaults in
place of the constants `document/_theme.py` holds.

**The theme offers 30 color slots of pybers' own.** Numbers reads the count, rejecting
fewer than 27, and not the colors, so the slots are a palette rather than Numbers'
Blank theme: white, four grays and black, then red, orange, yellow, green, teal, blue,
purple and pink, each light, as is and dark. Each hue sits a step from the saturated
defaults of desktop and web palettes. Every slot is an sRGB `Color`, a gray holding three
equal components, as Numbers stores one.

**A document built in memory is created on its first save.** `pybers.create` returns
one, and so does reading a JSON form, so the save gives it a created package in its own
region, its first sheet the created one, and writes the rest as a script's additions.
There is one creation path. The table writer rejects a cell whose new record would lose
part of its contents, specifying it before anything is written: the format it keeps is the
one its record builder writes for the value, so a format the builder learns to write is
accepted without the check changing, and rich text and controls are rejected until pybers
creates them. A test saves all 188 fixtures and measurements through their JSON form, and
each keeps every cell or is rejected.

**A `Metadata/DocumentIdentifier` holding a fresh UUID is the member outside `Index/`**
that Numbers requires. Any member there satisfies it, and this one is the identity
Numbers writes there, so two documents created alike differ only in it, in the UUIDs
their objects are known by, and in their timestamps.

---

## A color carries its space and its alpha, decided 6 November 2026

`pybers/color/` is the one home of color, for PYB-264, and
`docs/findings/findings-06-styles.md` records the color archives Numbers stores.

**A color carries its space because the numbers mean nothing without it.** A single
gradient mixes sRGB and Display P3 stops, so the space belongs to each color rather than
to a document or a fill, and two colors with equal components in different spaces compare
unequal. pybers converts no color, whether reading, writing or comparing, since a
conversion would write a value the document never held.

**A color carries its alpha, and no call assumes one.** `TSP.Color` defaults alpha to 1
when a writer omits it, so a reader cannot tell an omission from a choice. `Color` therefore
takes alpha as a required argument, the text form always states it, and the archive half
always writes it. A drawable's opacity is a separate value from its color's alpha.

**A component is the float32 the file stores, held as a `Decimal`, from 0 to the color's
headroom.** With the headroom of 1 every measured color holds, that is 0.0 to 1.0. `Color`
rounds what it is given to a float32 and keeps the shortest `Decimal` that reads back to
it, one for each float32, so `0.1` prints as `0.1`, and equality compares stored values
rather than the decimals a person typed. A `float` is accepted, unlike a
cell's value, since it loses nothing that the float32 keeps.

**Text is CSS syntax, and the JSON form carries fields.** `str` prints the one form a
color has and `Color.parse` reads it back equal. `device-gray` is pybers' own, modeled on
CSS Color 5's `device-cmyk`, since CSS has no grayscale syntax. A headroom other than 1 has
no CSS syntax, so such a color has no text form and keeps its JSON form.

**A color holds one `colorSpace`, and no separate model.** `srgb`, `display-p3`,
`device-cmyk` and `device-gray` each decide how many components a color has, so an RGB
color with no space cannot exist. The JSON form follows the Design Tokens Color Module's
`colorSpace`, `components` and `alpha`, adding `headroom`, and it requires the alpha that
module permits a writer to omit. JSON has no color type, so a color is an object wherever a part
holds one.

**pybers creates only the color model Numbers stores, which is RGB.** Every slider of the color panel
stores RGB, in sRGB or Display P3, and Numbers holds a `cmyk` or `white` color as RGB by
the time it exports or saves one, so a PDF it exports holds neither ink nor gray. A stored CMYK or grayscale color
is still read, survives a round trip, appears in the JSON form and prints as `device-cmyk`
or `device-gray`, and a document pybers creates holds neither. The `black` and `white`
tokens are therefore opaque sRGB, and the print path decides what ink they become.

**`Color.gray` is a convenience for a common case.** One level is easier
to state than three equal components, and the Gray Scale sliders store exactly those, so
no color math is involved. Text `device-gray(0.5 / 1)` reads the same way and prints what
will be stored, `color(srgb 0.5 0.5 0.5 / 1)`. Only a gray stored in a file prints as
`device-gray`, which `Color.parse` then reads as sRGB, the one form that does not read
back equal.

---

## A table's lines: borders, gridlines and the outline, decided 17 November 2026

A table's lines are read and set for PYB-266, and `docs/findings/findings-06-styles.md`
records the line archives Numbers stores and which line an edge displays.

**A stroke is one value shared by everything with a line.** `Stroke` holds a width in
points, a `Color`, a pattern, a cap, a join and a miter limit, so a cell border, a table's
gridline and later a shape or a text outline are the same type. Its pattern is a closed
family: `StrokeSolid`, `StrokeDash` carrying its lengths in multiples of the width,
`StrokeEmpty`, and `StrokeBrush`, `StrokeFrame` and `StrokePatterned`, read and carried as
stored. A dash carries its array rather than a name, because Numbers 15.4 stores the cell
menu's dashed line as `[2, 2]` where an earlier save stored `[1, 1]`.

**A border position specifies the part of a range it draws, and is never stored.** Numbers
keeps four strokes per cell, and its nine Border buttons only choose the edges that receive
the next stroke. pybers names the nine for what they draw, `all`, `outer`, `outer-top`,
`outer-right`, `outer-bottom`, `outer-left`, `between`, `between-rows` and
`between-columns`, which sort into their groups and never read two ways on one cell.

**pybers writes both facing edges of every edge it sets.** Numbers writes only the
selected cells' edges and draws the stroke with the higher `order`, so the same picture
can be stored several ways. Writing both sides at `max_order + 1` leaves the stored result
depending on the picture rather than on the route, and Numbers draws the stroke pybers
wrote, whichever side it reads.

**A border's style follows CSS's table borders: `none` is no border of the cell's own,
`hidden` draws nothing.** Under `border-collapse`, `none` shows the neighbor's or the
table's line, and `hidden` suppresses every line at that edge, which is exactly
Numbers' No Border, an empty stroke that prevails over the gridline and the outline. In
Python a side holding nothing is `None` and `style=None` removes, as `cellSet` removes a
control. The CLI's `--border-style none` removes, as `--cell-style none` does, so one word
means removal in every option. A fill keeps `background: none` for its stated No Fill,
because CSS gives backgrounds no `hidden`.

**A border is given as separate settings, and a table's lines as CSS declarations.** A
border is one stroke at one position, so `--border`, `--border-style`, `--border-width`
and `--border-color` say it plainly. A table's lines are a stylesheet of twelve lines and two flags, so
`--table-style` takes declarations, `show` prints the same text, and a longhand such as
`table-outline-color` changes one part of a line, where separate flags would number
fifty.

**A merged cell's borders are its merge's four sides.** A side is one stroke where every
position along it stores the same one, and `MIXED` where they differ, which pybers never
creates and Numbers' Border control cannot, since each draws a merge's whole side. Drawing on
a block widens it to whole merges and never draws a merge's interior. The table's store keeps
every position's stroke, so a `.numbers` save loses nothing. A document rebuilt from the JSON
form keeps a merge's uniform outer sides and drops its interior strokes and any `MIXED` side,
since the form reports the strokes a merge draws rather than how each position stores them.

**A table's outline is one stroke.** Numbers stores it in five slots, one per band, and
its control always writes them equal, so a document whose slots differ cannot be made or
edited in Numbers. Five that differ read as `MIXED` and survive untouched, and a write
over them sets all five.


## A table's style holds each section's box, decided 22 November 2026

PYB-291 found that the JSON form lost a table's section styles, so a document rebuilt
from it showed its text as pybers' reset rather than as its source did.

**The box a section's cells inherit is part of the table's style.** Numbers keeps four
slots in every table, `body_cell_style`, `header_row_style`, `header_column_style` and
`footer_row_style`, each the style its section's cells take unless they state their own,
as `findings-03-structure.md` measured. `TableStyle` holds them as `bodyCellStyle`,
`headerRowsCellStyle`, `headerColumnsCellStyle` and `footerRowsCellStyle`, beside its
lines, as Numbers' Table Style keeps both, so one type owns everything a table's look
holds and the JSON form carries it without a second structure.

**A box stays in its section, never copied into each cell.** A cell with no style of its
own stores none, so a pasted cell takes its new table's look and a changed section reaches
every cell in it, as in Numbers. `cellStyleComputed` resolves the box a cell displays from its
own style, its section's box and the band, as CSS computes a value.

**A changed box is written as a variation for that table alone.** Numbers shares a
section's style between tables through the theme's preset, so a style is never edited
in place. A cell stating its own style copies its section's properties, so each such cell
in a changed section is written again, as `98c-cell-box-regions` measured.
---

## Update is a verb of its own, decided 1 December 2026

PYB-268 gives named styles their commands, and testing a noun group, `pybers
paragraph-style update`, against the verbs pybers already had showed that the
command line held two updates: `set --cell-style-update` and `set --table-style`,
which merges declarations over a table's lines. **`set` replaces and `update` changes
the properties it states**, the rule of 18 November below, so each became a verb. `pybers update`
takes `--cell-style` and `--table-style`, `pybers remove` takes
`--cell-style-property`, and a named style is selected as any part is, so one verb
serves every kind of part and no noun groups verbs. `--border` stays on `set`, since
it replaces the borders at each position it is given.

## Changing part of a style is an update, decided 18 November 2026

PYB-290 chooses the word for an operation that changes some properties of a cell's style
and keeps the rest.

**A set replaces, and an update changes only the properties it states.** `document.cellSet` given a
`cellStyle`, and `pybers set --cell-style`, replace a cell's whole style, as CSS `cssText`
replaces an inline style. An update writes each property it states and leaves every other
property as the cell had it, as Python's `dict.update` does and as assigning one property
of a CSS `element.style` does. The method is `cellStyleUpdate`, and `docs/vocabulary.md`
defines Update.

**Merge and add were rejected because pybers already uses both.** A merge joins cells into
one, as `mergeAdd`, `mergeRemove` and `MergeRange` do, so `cellStyleMerge` would read as
styling a merged cell. An add inserts something new, as `rowAdd` and `sheetAdd` do, and an
update changes what exists.

**The words are vocabulary for the whole API, not one method's name.** Every operation
combining stated properties with existing ones is an update, internal functions included,
and merge refers only to merged cells.

**Clearing a property is a removal, not a value.** `cellStylePropertyRemove` takes a
`CellStyleProperty` and clears it from each cell's own style, as CSS `removeProperty`
clears an inline declaration and the stylesheet's value returns. CSS `inherit` was
rejected, since it takes the parent element's value, and a cell's parent here is its
section's style. A `CellStyle` field of None already means not stated, so an update
cannot also carry a clear.

**A format is never combined.** A `CellFormat` is one choice from one closed family, its
options belonging to that family, as `Intl.NumberFormat` takes its options together, so a
format is always set whole. Changing one option within a family, such as its decimal
places alone, would be a format update of its own ticket.

**A paragraph style takes the same word once pybers writes one.** PYB-268 to PYB-270 add
named paragraph and character styles, each a named style beneath a variation, the model a
cell's box already follows. An update to a variation will change the properties it states and keep
the rest, and each style's method belongs to its own ticket.

**A named set of cell formatting is applied whole.** PYB-128 names a set of box
formatting and a paragraph style, a pybers concept Numbers lacks. Applying one is a set,
as assigning a CSS class is, and an update is the cell's own change over it, as an inline
style overrides a class. Whether applying a set again after its definition changes keeps
each cell's updates is PYB-128's to decide, and PYB-290 neither depends on it nor
constrains it.

---

## The command line is built on Click, decided 23 November 2026

`pybers` began on Typer, chosen on 8 October 2026 for PYB-169 without a recorded
comparison. PYB-304 weighed it against Click, Cyclopts, and argparse with rich_argparse,
and moved to Click.

**Typer had stopped matching the design pybers overrode it to follow.** Since 0.27.0 (15 July
2026, its PR #1863) Typer writes a required argument in braces, `{FILE}`, where POSIX and
man pages write it bare and use braces for a choice. Typer carries a private copy of Click
as `typer._click` rather than depending on Click, so `PybersGroup` subclassed a copy that
no extension reaches, and Typer requires pydantic, a heavy install for a command line.
pybers already replaced Typer's help panels to remove their borders, so a third override
for the usage line would have worked against where Typer is heading.

**Click writes POSIX usage and leaves help to pybers.** A required argument prints bare
and an optional one in brackets. Click writes plain help with no argument help, so one
renderer in `pybers.cli._help` draws every help screen in the layout
`docs/cli-design.md` specifies, and the borders are never drawn rather than removed.
Click has no dependencies, completes a parameter through `shell_complete`, and keeps
`Group.resolve_command`, which routes `pybers FILE` to `check --names`.

**argparse with rich_argparse has no completion.** It would put the command line on the
stack `tools/` uses, but completing SELECTOR to a document's sheets and tables needs the
`argcomplete` package, and `tools/` never ships, so the two stacks never meet a user.

**Cyclopts keeps parameters declared by type hint**, which Click gives up for decorators.
Cyclopts draws its own help, so matching `docs/cli-design.md` means configuring or
replacing that renderer, and it brings four dependencies where Click brings none.

---

## A font is found before a style names it, decided 24 November 2026

PYB-315 decides how a script or a person reaches the font a style names. A style stores a
font as its PostScript name, `AvenirNext-DemiBold`, which nobody types from memory, and
`AvenirNext`, `Avenir Next` and `Avenir-Next-Regular` each look right and reach different
things or nothing. An error is the wrong moment to learn the right one.

**Typefaces are shown, as a document is.** `pybers show typefaces` reads the typefaces
pybers knows as `show` reads a document, so the selector, its conditions and the JSON form
serve both. A `find` command was rejected because a command is a verb, and `font find`
because a noun groups verbs only once a resource needs several. A file named `typefaces`
is reached as `./typefaces`, a small cost beside a command and a syntax of its own.

**A typeface is the design and a font one weight and slant of it**, as metal type names
them: Helvetica, and Helvetica Bold, a font then being one size and style of a typeface's
sorts. A font file holds one or more fonts, as OpenType's collections do. CSS's
`font-family` and `@font-face` were rejected, since "font family" and "face" read as
nebulous in a message, and a style's text form keeps `font-family` only because CSS
names its property so.

**pybers ships a catalog and reads the machine.** The catalog holds every font macOS
installs, read on a Mac before a release, so a document built on a server without those
fonts still names fonts every Mac on that macOS carries. The machine's fonts are found as its system
offers them, a Mac's through CoreText, and every font is read from its font file by
fontTools, the same way everywhere. A scan of a Mac's font folders was rejected: on
24 November 2026 it missed 284 fonts a font manager had activated and included 198 that
CoreText did not offer, so it disagreed with Numbers' own font menu.

**A name matches loosely, and `s` matches it exactly.** A typeface's name is spelled many
ways, so a typefaces selector ignores case, spaces and hyphens, as a table's name already
ignores case. A quoted value ending in `s` matches exactly, the flag a CSS attribute
selector takes. A flag per loosening, or an option such as `--ignore-case`, was rejected:
no use for ignoring spaces alone was found, and quotes cannot carry a flag through a shell.

**A font is a design pybers has read, and a style holds only its PostScript name.** A
`TypefaceFont` comes from the catalog, this machine or a font file, and a name nobody here
knows finds no font rather than a font of unknown design. Editing a document therefore
never needs its fonts installed: a style the file holds specifies its font, and applying it,
changing its size or color, or copying a new style from it carries that name through
unchanged. pybers must know a font only when a person chooses one by typeface,
weight and slant, and a server can still write a name it lacks for a reader who has it.

---

## Coverage is measured through `sys.monitoring`, decided 2 December 2026

PYB-326 ran the suite once under each of coverage.py's two cores on 2 December 2026. The
C tracer and the `sys.monitoring` core, `sysmon`, reported the same total of 95.3 percent,
and the same 460 uncovered lines and 395 missing branches in every file. The C tracer
took 1,803 CPU seconds and `sysmon` took 762.

**`pyproject.toml` sets `core = "sysmon"`** rather than relying on coverage.py's default,
so a change of default cannot slow the suite unnoticed.

---

## A cell follows a named paragraph style by its archive, decided 3 December 2026

PYB-269 applies PYB-268's named paragraph styles to cells, and settles how a cell holds one.

**A cell's paragraph style is a named style and the variation set on it alone.**
`ParagraphStyleApplied` holds both, as a CSS class and an inline style, and a cell with
none of its own reads `None` and follows its section's. Every cell in every document the
tests hold is one of these, a variation never sitting on another variation. Each section's
paragraph style lives in `TableStyle` beside its box, for the reason a table's style holds
each section's box above.

**The archive decides which named style a cell follows, and the name is for reading.** A
cell keeps the archive its style was read from, so renaming the style keeps the cell on it
and two styles sharing a name stay apart. A rename or a removal with a replacement moves
every cell and section in the model that follows the style, this session's edits included,
and `dependentsFind` lists those and also the archives' users.

**Applying a named style is a set, since Numbers clears a cell's overrides when a person
applies one.** `111b-cell-paragraph-style-applied` measured it for a character property,
a color and a paragraph property, and for applying the style a cell already follows.
Overriding part of a style is an update and clearing one property a removal, as decided
18 November.

**Only a caller's variation has its font flags resolved.** A flag a run inherits overrules
the font a style specifies (findings-04-text.md), so a variation a caller gives that specifies a
font states both flags, from the document's evidence or the typefaces pybers knows, and
keeps them even where the named style states the same. A variation Numbers wrote is saved
back with exactly the flags it stated, since a flag filled in from pybers' guess could
change which font Numbers draws.

**Named styles are written before the tables only when a cell needs one no archive holds
yet.** A cell specifies its style by archive, so a style created in the same session must
exist first. Every other save writes them after the tables, as before, so documents
already confirmed in Numbers keep their identifiers.

---

## A feature is named as CSS's `font-variant` names it, decided 3 December 2026

PYB-120 names OpenType features and letter case with CSS's keywords, which most people
already know, rather than with the integer pairs Numbers stores.

**Features take one form and its shorthand.** The five `font-variant-*` longhands name
every feature Numbers can store, and the `font-variant` shorthand combines them, as
`table-outline` combines a line's width, style and color. CSS's `font-feature-settings`,
which takes raw OpenType tags, was rejected as a second form. A feature with no CSS keyword
prints as `aat(TYPE SELECTOR)`, so every stored feature can still be read and written. A
stylistic set is chosen by its number, `styleset(4)`, because CSS names one through an
`@font-feature-values` rule, which a Numbers document cannot hold.

**An update replaces a choice, not a longhand.** Numbers stores each choice separately,
numeral case apart from numeral spacing, so updating to `lining-nums` replaces
`oldstyle-nums` and keeps `proportional-nums`. Common, rare and historical ligatures are
separate choices, as the Typography panel's switches are. Clearing a longhand is a removal, as
decided 18 November: `remove --paragraph-style-property` clears one, and a longhand given
`normal` is rejected.

**A property set explicitly to none is `INITIAL`, CSS's `initial`.** `None` already
means not stated, so a second value was needed, and one sentinel serves every property.
pybers writes it only for features, which Numbers itself writes as none. Numbers draws a
font set to none in its own default font and, on saving, rewrites a color or line height
set to none (findings-04-text.md), so pybers keeps those three through a save but declines
to write them.

**Where Numbers' own settings contradict each other, pybers writes them consistently.**
Numbers' Ligatures menu overrides the Typography panel's ligature switches unless it is
set to Use Default, so a ligature value also sets the menu to Use Default and its pairs
decide, which draws every combination of the switches. All Caps needs the
font's capital forms and capital spacing, so `uppercase` enables them. Because a
variation's feature list replaces its named style's, pybers repeats the named style's
features in the variation beside them. Numbers' Small Caps shrinks capitals instead of
using the font's small capitals, so pybers never writes it, and setting real small
capitals or any letter case removes it. CSS has no keyword for Title Case, so pybers adds
one, `title-case`, and `capitalize` keeps its CSS meaning, Numbers' Start Case.

---

## Part of a cell's text is selected by its text or by its position, decided 9 December 2026

PYB-270 styles part of a cell's text. Every other part of a document is reached through a
selector, so part of a cell's text is reached that way too, rather than through an option
beside the selector.

**`:text("ipsum")` selects each occurrence of a text in a cell**, left to right and never
overlapping, and `:text("Ipsum" i)` ignores case, as the `i` flag of a CSS attribute
selector does. Agents and people think of the word they want styled, and both miscount
characters, most of all around emoji. A cell that does not contain the text adds no match,
as with any pattern, so one selector can cover many cells: `Q3::B:text("Total")` is every
`Total` in column B.

**`:slice(6:13)` selects characters by position**, counted as Python's `text[6:13]`
counts them. Every match prints in this form, so `--preview` shows exactly which
characters were matched, and a printed span pastes back as a selector even when its text
repeats or contains nothing distinctive to search. A match is a `TextSliceReference`: the
cell's reference plus the start and end of the slice. An option such as `--text-slice`
was rejected as a second way of reaching a part, and regular expressions as a grammar CSS
lacks.

**Both narrow a cell to part of its text rather than filter cells**, which is what a CSS
pseudo-element such as `::highlight()` does. Because `::` already separates a selector's
positions, both are written as pseudo-classes after the cells.

## A cell's rich text is a tree of paragraphs and spans, decided 10 December 2026

PYB-270 reads and styles the paragraphs and spans of a cell's text. **`cell.richText` is a
tree of frozen dataclasses: a `RichText` holds `RichTextParagraph`s, and each paragraph
holds its paragraph style and its `RichTextSpan`s, each span its text and character
style.** The nodes own the text, so a rich cell's value is the text its spans hold, and
every position is computed by walking them rather than stored. A list of starts and ends
duplicated the text's paragraph breaks: every paragraph begins after a `\n` in
all 103 rich cells in the tests. Storing the positions also cost a plain cell ending
in `\n` the empty paragraph Numbers keeps after it, and no check compared the two.

**A span never crosses a paragraph break, although Numbers' runs do.** 37 of the 308
runs Numbers stored in those cells cross one. Numbers never restates an unchanged style,
in none of 205 run boundaries, so the reader cuts each run at the breaks it crosses and
the writer merges neighboring spans of one style, and the file matches Numbers' output.

**The piece is a span, as HTML calls the inline element inside a paragraph**, which
suits styles modeled on CSS classes. Run was Numbers' and Word's word, and partition
means the whole division rather than one of its pieces. `pybers show` labels each line
with the node it prints, `Paragraph:` or `Span:` followed by its text, so the shape of
the output carries the tree.

---

## A feature is checked against the font that draws it, decided 10 December 2026

PYB-129 checks each OpenType feature against its font, since Numbers draws text as if a
feature the font lacks were never stated, and keeps the pair through a save
(findings-04-text.md). A feature asked for should be a feature shown.

**A feature a call states that its font lacks is rejected**, specifying the font and the
value, and nothing is written. That is the one case where the caller asked for something
the document cannot show.

**A font change drops the features the new font lacks, and reports them.** Numbers
enables a person to change a font at any time without friction, and the features the new
font lacks simply stop drawing. Rejecting the change until the caller restated every
feature was rejected as too rigid, so pybers writes the font, removes what the new font
cannot draw, numerals it cannot draw together included, and reports each style or cell
that loses a feature as a skipped part.

**An off value with nothing to turn off follows the same rule**: `no-common-ligatures` on
a font without common ligatures is dropped and reported rather than rejected, since it
asks for nothing the text would otherwise show.

**A font pybers cannot find is written as given, and reported.** Its features go
unvalidated rather than assumed, and a font a caller gave from a file is found through that
file, so the check reaches it too.

**Only the font and features a call states are checked.** A document Numbers saved may
already hold a feature its font lacks, and changing anything else on that cell or style
leaves it alone.

---

## A style pybers chooses comes from the document, decided 16 December 2026

A style the caller names must exist in the document, and a name it lacks is rejected. A
style pybers chooses for a new drawable is the one the document's own preset for that type
takes, which is the one Numbers gives a drawable a person inserts. `pybers-prose` as a
fixed default would have been rejected in 259 of the 265 test documents, since only a
document pybers creates holds it. `Default` stands in where a preset states no style.

A new table is the exception. It is written in the pybers reset, whose text style,
`pybers-base`, `tableAdd` adds it to a document without one.

---

## A drawable is selected by its type and position, decided 14 December 2026

PYB-271 reads, places and edits the drawables on a sheet. Its first draft gave them a
command of their own, written before the decision of 1 December made every verb act on
whatever a selector matches, so drawables follow named styles and become selected parts.

**A drawable is reached by its archive identifier, since Numbers gives it no name.**
`Sheet 1::#907404` follows CSS's `#id`, the one form CSS gives a single element. The
identifier survives every save by pybers and by Numbers and every edit but grouping,
which replaces a member's (findings-07-drawables.md), so it holds through a long pybers
session. A position was rejected as the identity, both Numbers' scripting's `text item 2
of sheet 1` and CSS's `:nth-of-type`, because sending one drawable backward renumbers
the ones it passes, and a text excerpt because two drawables can share one and an edit
changes it. The identifier is a plain number, since a reference stores nothing else,
and pybers accepts the leading digit CSS would reject. The type follows `@`, as a named
style's kind does, and `:nth-of-type` filters as CSS counts elements of one type.

**A selector reaches a drawable by the properties a person sees.** `:has(:text("…"))` keeps the
drawables whose text holds a phrase, and conditions read the properties Numbers' inspector shows,
such as a shape's outline, its fill and whether it is locked, so drawables that differ
only slightly are selected together.

**Every property is one CSS declaration under `--drawable-style`.** CSS states a box's
`top`, `left`, `width`, `height`, `rotate` and `opacity` as separate properties of one
block, with no noun grouping them, so pybers sends each to where Numbers stores it, the
drawable's geometry or a variation over its shared style, and the caller never sees the
difference. `left`, `top`, `width` and `height` are the frame before rotation, as CSS
states a box before its `rotate` and as Numbers stores it, where Numbers' Arrange tab
mixes that frame's size with the rotated bounding box's corner (findings-07-drawables.md).

**A positive `rotate` rotates counterclockwise, the one exception to CSS.** CSS rotates a
positive angle clockwise, and Numbers rotates it counterclockwise, both in its inspector and
in the file. pybers keeps Numbers' direction, so an angle read in the inspector is the
angle written here.

**Where a part shows is computed, as `getBoundingClientRect()` computes it.** Placing a
rotated drawable against a table row needs the edges each shows, so `DrawableBounds` gives
a drawable's or a range's `left`, `top`, `right` and `bottom` as drawn, and a script moves
a drawable by the distance between two bounds. The bounds are computed, since they are the
frame with its rotation and flip applied, as a computed style is the style with its layers
applied. `right` and `bottom` therefore live only in
the bounds, since in a style they would state the frame before rotation and mislead.

**A table resize moves no other drawable.** Dragging a table's corner in Numbers pushes
the drawables beside it along (findings-07-drawables.md), which a script cannot see coming,
so pybers scales the table's columns or rows as the drag does and leaves every other
drawable where it is.

**A group is a container, as a sheet is**, both an `iWork container` in Numbers'
scripting dictionary, so a group extends the selector's path and `**` reaches every
depth.

**A property means the same on every part.** A person who learns `padding` or `border`
on a cell uses the same declaration on a text box, as CSS gives one property one meaning
on every element. A shape's style stores its padding in the same `TSWP.PaddingArchive`
a cell's does, and its own vertical alignment beside it, so a cell and a drawable share each property's one definition, and a part rejects a
property Numbers does not offer it rather than ignoring it. A shape's stroke is therefore
`border`, a single stroke along its outline.

**A table is a drawable.** Its `TableInfoArchive` holds the same geometry, lock and
place in the z-order a shape's does, so a table takes the frame properties every drawable
takes, its size the sum of its columns and rows, and its lines and sections stay in its
table style.

**No property spaces drawables apart.** CSS spaces items through `gap` on a flex
container, and Numbers' Distribute moves drawables once and stores nothing, so a layout
option would be a pybers invention with nothing in the file to keep it.

---

## When an edit fails, decided 28 December 2026

A script or an agent may hold one document open through hundreds of edits, so an error is
raised where it helps the caller most, and no path writes a broken file.

**What can never be right fails as it is given**: an address that cannot exist, a negative
padding, one call hiding every row. The error then points at its own line.

**What a later edit may put right fails on saving.** Numbers never deletes a table's last
visible row, yet a script removing it may be about to add another, and rejecting it midway
would decline work that ends well. The save is the only door to a file, so it judges where every edit led.

**A rejected save writes nothing and loses nothing.** The document stays in memory as it
was, to be put right and saved again.

**`document.validate()` is the save, stopped before the file.** A long session asks it at
any time. It takes the save's own path, since a second list of rules would drift from the
first, and leaves the document unchanged.

**Only a value already in the document's file is exempt**, since Numbers stores values
pybers would not write. A document read from no file holds nothing in one, so everything in
it is judged.

## One path to each selection, decided 28 December 2026

PYB-349 compared every form of the selector with the others, and kept a second path to a
result only where the language produces it on its own, as `odd` and `2n+1` do in CSS.

**A whole row or column is a range open on one axis, however it was selected.**
`Q3::3` and `Q3::*:nth-row(3)` both return it. An `@row` form was rejected, since the
language already selected a row, and a row object for the API, since `CellRange` is one.

**`*` is `**` at one depth, as in a path glob.** Both match every drawable, tables
included, and `@table` matches tables alone.

**A property that is on or off is matched by its presence**, as CSS's `[disabled]` is, so
`[lock]` and `:not([lock])` are its two states and neither takes a value. What a cell is,
rather than a property it states, is a pseudo-class, as `:formula` and `:conditional` are.

**`@sheet::` and `@table::` state a part to create.** A selection rejects them, since a
name alone selects the part.

**A boolean in text is `true` or `false`.** CSS gives a property its own keywords where it
has more to say than on or off, and writes its one plain boolean, `inherits` in
`@property`, as `true` or `false`, which JSON writes too.

## Deliberately not here

**The protobuf-extraction and named-styles rationale was deleted, not moved**, on
4 September 2026. Every fact in it already lived somewhere better: the named-style rules in
`docs/findings/findings-06-styles.md`, and the schema provenance in
`src/pybers/protos/README.md`. A third copy would have gone stale against both.
