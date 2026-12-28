# Message design

How every message pybers writes is built and worded: an error a call raises, a rejection a command prints, a step a long call reports, the outcome of a write, a part a call skipped, and the help a command gives. Each shape below has one composer, so a message's structure comes from the composer and its author supplies only the words. A composer returns a `Message`, and a `PybersError` accepts nothing else, so no error carries text a composer did not build. A feature that shows one place again and again wraps its shape's composer rather than writing beside it, as `composeFormRejection` places a path within a JSON form, and `pybers.nothingWritten` and `pybers.nothingRead` are the two sentences saying what was not done. The [library design](library-design.md) says which error a call raises, the [command-line design](cli-design.md) says where a command prints a message and how it looks, and [`CLAUDE.md`](../CLAUDE.md) holds the house style the words follow. The [vocabulary](vocabulary.md) supplies every word a message uses for an action or a part.

## Readers

- **A script author or an agent** reads a message as an exception, in a traceback or in `str(error)`.
- **A person at a terminal** reads the same message as one line on stderr, after the command's name.

Both read the same words, so a message serves whoever reads it without knowing the recipient. A status message, a step, an outcome or a skipped part, is as terse as it can be, since it reports and asks nothing of its reader.

## Structure

A rejection has up to four parts, always in this order:

1. **The place**, the subject of the first sentence: a cell, a table, a file, an option, or the text given.
2. **The cause**, the rest of that sentence, in the reader's terms.
3. **The fix**, a sentence of its own, apart from the cause, given only when one exists.
4. **What was not done**, a sentence of its own: `Nothing was written.` It is given wherever the call would have read or changed something, and a call that changes nothing, such as parsing a selector or building a color, ends at its fix.

```
Sheet 1::Table 1::B4 holds a formula. A value written there would discard it. Clear the formula first. Nothing was written.
└─ place ──────────┘ └─ cause ───────────────────────────────────────────┘ └─ fix ──────────────────┘ └─ not done ───────┘
```

Nothing precedes the place, so a reader scanning a column of rejections sees the subject of each first. The cause states what is so, never what went wrong inside pybers, and a value given is quoted exactly as given, so it pastes back.

## Grammar

- **The cause is in the present tense**: `holds a formula`, `is not a color`, `is not supported`.
- **The fix is in the imperative**: `Clear the formula first.`, `Write it as #rrggbbaa.` A rejected choice states its closest as a fact, `The closest is table-outline.`, since the reader picks it.
- **What was not done is in the past tense**: `Nothing was written.`, `Nothing was read.`
- **Every part is a complete sentence ending in a period**, except a status message, which is a phrase opening in lowercase and taking no period.
- **A limit of pybers reads `is not supported`**, and a fact about Numbers names Numbers: `Numbers allows at most five header rows.`
- **A message promises no future work.** `yet`, `not yet`, `for now` and `currently` describe a plan, and a plan belongs in a ticket. A message states the behavior pybers has today.
- **A message names `pybers`**, never "this library", and cuts any clause the reader does not need.
- **A value that breaks a rule is told the rule, in its own short sentence**: `A drawable's width cannot be negative.`, never `A width of -5pt is negative, and a drawable's width is not.` A clause that explains the rule after stating it is cut.
- **One fact per sentence.** A part and its limit are two: `` `Sheet 1::#155` is a text box. Its width cannot be zero. `` A semicolon joins two facts, so no message holds one outside a code span.
- **A message states and never asks.** `Is protoc-gen-mypy on PATH?` becomes the fix it implies, `Put protoc-gen-mypy on PATH.`
- **A comparison reads `greater than` or `less than`**, never `above` or `below`, which state a place on the sheet.
- **A message quotes the value at fault, never the whole input around it.** The reader searches their own input for that value, so a long selector or style is not repeated, and a short message stays helpful however long the input is: `'wavy' is not a line style.`
- **A fix says `Provide`**, never `Give` or `Specify`, and repeats each property by its name, `` Provide `left` instead, or `left` with a `width` ``, never `with it`.
- **A state takes the word of the property that sets it**: a drawable is `rotated`, after `rotate`, never `turned`.
- **A position is relative to the sheet's coordinates**, and an axis is named as one: `since each sets the same axis`.
- **A part is selected or specified, and only a sheet, a table or a named style is named**, as [the vocabulary](vocabulary.md#name-select-and-specify) defines each word: `'Q3::B3' selects a table`, never `names a table`.

## Both consumers

A message both consumers show names no call, argument or option that only one of them has. `cellStyleUpdate` means nothing at a shell, and `--cell-style` means nothing in a script. A fix that needs one consumer's own name is added by that consumer: a rejected choice carries its choices on the error, and the command line appends `` `pybers set --help` lists every one.`` where the message names none, while the library's message ends before it. A message only one consumer shows, such as a command-line usage error, names that consumer's options freely.

## Shapes

| Shape | When | Composer |
| ----- | ---- | -------- |
| Rejection | A call or a command declines what it was given | `composeRejection` |
| Values that exclude each other | One call gives two values of which only one can hold | `composeTogetherRejection` |
| Unsupported action | pybers does not support an action on a kind of part | `composeUnsupportedRejection` |
| Rejected choice | A value given is not among a closed set of choices | `composeChoiceRejection` |
| Malformed text | Text pybers parses, a selector, a formula, a format or a color, does not read | `composeTextRejection` |
| Unreadable document | A file is not a Numbers document pybers can read | `composeReadRejection` |
| Fault in pybers | pybers reaches a state it should never reach | `composeFault` |
| Progress step | A long call starts a step whose total it does not know | `composeProgressStep` |
| Progress count | A long call counts a step whose total it knows | `composeProgressCount` |
| Outcome | A writing command wrote, or wrote nothing and why | `composeOutcome` |
| Skipped part | A call matched a part and left it as it was | `PartSkip` |
| Usage error | A command line itself is wrong | `composeUsageRejection` |
| Help | A command or an option states its effect | the docstring, and `help=` |

### Rejection

The default shape, for every rejection no other shape covers.

```
Sheet 1::Table 1::B4 holds a formula. A value written there would discard it. Clear the formula first. Nothing was written.
```

### Rejected choice

The place is the value given, the cause says what it is not, and the fix specifies the closest valid choice. Where no choice is close, the message lists every choice when there are five or fewer, and otherwise ends at the cause, the error carrying its choices for the consumer to say where the list is.

```
'table-border' is not a table style property. The closest is table-outline. Nothing was written.
```

### Malformed text

The place is the text and the column where the fault sits, counted from one, so the reader finds it without counting characters.

```
`Budget::Q3::B0`, column 13, selects row 0. Row 1 is the first row.
```

### Unreadable document

The place is the file. The cause says in the reader's terms what the file lacks, and never specifies an archive the reader cannot see. `pybers check` and `pybers.checkDocument` report the archive for a bug report.

```
/Documents/budget.numbers holds no table identities, which every Numbers document carries. Open it in Numbers and save it again. Nothing was read.
```

### Fault in pybers

A state pybers should never reach, so the reader cannot fix it and reports it. The cause states the state found, and the fix asks for a report. It is a `RuntimeError` subclass, raised `from` the exception that revealed it.

```
Sheet 1::Table 1 holds a formula key past the end of its cell record. Report this at https://github.com/rpulivella/pybers/issues. Nothing was written.
```

### Progress step

A gerund phrase in lowercase, ending in `…`, which the composer adds. A call reports it as a `ProgressStep` given to its `onProgress`, and a command shows it beside a spinner.

```
reading the catalog…
```

### Progress count

A progress step with the count completed and its total, which a command shows as a bar. The phrase states what is counted, so the count needs no noun.

```
reading the fonts on this machine… ━━━━━━━━━━━━╺━━━━━━━━━━━ 1204/2411
```

### Outcome

A writing command's last line, saying where it wrote or, as a phrase, why it wrote nothing.

```
Written: budget.numbers
Nothing written: previewing only
Nothing written: already set
Nothing written: every match skipped
Nothing written: nothing matched
```

### Skipped part

A `PartSkip`: the part's place as text that reads back, a reference or a path, and a phrase in the present tense, with no capital and no period, since the line printing it specifies the part first. A cell a write could not change and a font file a read could not parse are both skipped parts.

```
Skipped: Sheet 1::Table 1::B4  holds a formula
Skipped: /Library/Fonts/broken.otf  is not a font file pybers can read
```

### Usage error

A command line that cannot run, shown only at a shell, so it names options freely. The place is the option or argument at fault.

```
-o and --preview cannot be given together. Give one of them. Nothing was written.
```

### Help

- **A command's help is one imperative sentence**, its docstring: `Show a document, or every part a selector matches.`
- **An option's or an argument's help is one sentence**, in the imperative for an option that acts, `Show the change and write nothing.`, and a noun phrase for a value it takes, `The .numbers document.`

## Inspiration

| Project | What pybers took |
| ------- | ---------------- |
| [The Rust compiler](https://rustc-dev-guide.rust-lang.org/diagnostics.html) | The standard for every message: one that stands on its own, the place it identifies, and a fix offered apart from the fault |
