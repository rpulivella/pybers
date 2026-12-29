# pybers

A clean, round-trip-tested Python library for reading and writing Apple Numbers
documents. Built in deep respect for Apple Numbers itself, the goal is for editing a
`.numbers` file programmatically to be as reliable as using Numbers by hand.

Two consumers, both from day one: a library (`import pybers`) and a CLI/TUI on top of
it. The command line lives at `pybers.cli`, built on Click from the `cli` extra, and
the terminal interface will live at `pybers.tui`. No other module under `src/pybers/`
prints or imports either of them, and both reach the library through `import pybers`
alone. `tests/test_library_boundary.py` enforces this.

Apache-2.0. Hatchling, not setuptools. Dependencies are declared as floors, never pins.
This is its own repository, on `develop`.

## The layout

A feature owns its whole vertical, so adding one adds a directory rather than editing
four. What more than one feature needs sits below them, and anything a caller has no
business reaching carries a leading underscore.

```
pybers/
  __init__.py     the public surface, and the only import a caller or a CLI needs
  __main__.py     python -m pybers, the same command as pybers
  addressing/     a cell's address and a rectangle of them, used by every feature
  check/          whether pybers can read a document, for a bug report
  color/          one color carrying its space, and both archive halves
  cli/            the pybers command, one module per command, a front end
  document/       Document and Sheet, the walk that reads one and the one that saves it
  format/         a cell's format and its control, one closed family each, both halves
  formula/        the node model, the function table, the text, and both archive halves
  table/          Cell, Table and merges, and both archive halves
  drawable.py     things that float on a sheet   style.py  text.py
  errors.py       PybersError roots every error this library raises
  status.py       a step a long call reports, and a part a call skipped
  _engine/        the calculation engine     _persistence/  the container and its index
  _generated/     protobuf                   protos/        the extracted schemas
```

A feature with no archive half yet is a module rather than a directory, and becomes a
directory the day it gains a `_read.py`. That is how `formula` and `table` grew.

The shape every public call and command follows is in `docs/library-design.md` and
`docs/cli-design.md`, the words every name is built from in `docs/vocabulary.md`, and
the reasoning for settled decisions in `docs/decisions.md`.
Format measurements live in `docs/findings/findings-*.md`.
**Read the findings index before designing anything**, because several of them
invalidate the obvious approach.

## Build and gates

```bash
.venv/bin/python3 -m pytest              # the suite, that exact spelling
.venv/bin/python3 -m tools.workflow.preflight   # all four gates, what CI runs
```

pytest alone is a partial answer. The preflight runs pytest, the prose gate, ruff and
mypy in one pass and reports all four.

## Agents

- Do not preserve backward compatibility. Remove obsolete paths rather than adding
  compatibility layers, fallbacks, or migrations.
- Choose the simplest implementation that fully meets the current requirements. Avoid
  speculative abstractions, configuration, and indirection.
- Grow the system in layers. Start from the smallest version that works end to end and
  add each feature on top of something that already works.
- Make architectural decisions for the long term. Do not accept a stopgap.
- Write no documentation unless asked.
- Keep no memory outside the repository. A decision or a preference is written where
  someone can see it: in this file, a doc or a ticket for everyone, or in the git-ignored
  `CLAUDE.local.md` for one person's own rules. Otherwise it is not kept.

## Engineering approach

- Understand the owning feature and trace the full path before editing: model, reader,
  writer, the archives touched, and the calculation engine.
- For a nontrivial change, identify the source of truth, the state owner, the
  invariants, the failure behavior, the file placement, and the call site each of the
  two consumers writes, before writing code.
- Keep one authoritative owner for mutable state. Derived state is computed, or cached
  with an explicit invalidation contract.
- **Search the tickets before proposing one**, closed ones included, since the work may
  already exist.
- **Measure in Numbers before building, and design before fixing.** A fix written before
  its cause is understood is a patch, and a patch is rejected like any stopgap.
- **Search before writing, and never write a second implementation.** Before adding a
  function, a constant or a loop, search for one that already does it. Reuse it as it
  stands, extend it with a parameter, extract the shared part from it and its sibling
  into one owner, or move it upstream to the module both callers reach. A copy must not
  be written, whether the caller is the reader, the writer, a CLI or a test, and whether
  it is the first copy or the third instance of a pattern.
- **Verification dogfoods too.** A check of what a save wrote must go through
  `pybers show` or the public model, and may read archives directly only for what no
  public call shows.
- **pybers dogfoods its own public API.** The command line, `check`, the golden builders
  and the tools under `tools/` reach a capability through the same public call a script
  author uses. A private walk is the implementation behind one public call, never a
  second path to the same answer.
- **A function earns its place** by having two or more callers, by being an entry point a
  caller outside the package uses, through `import pybers`, the command line or an MCP
  server, by naming a step its one caller would otherwise need a comment for, or by being
  the designated place one concern is decided, which its docstring says. A single-caller
  function that only forwards one call, and is none of these, is inlined.
- **State a contract with a type, and with a test only where no type can enforce it**,
  because a type rejects a mistake as it is written and a test only once the suite runs.
  Declare a method every class must supply as abstract on the base of a closed family,
  which `validateFamily` checks at import, or in a `Supports…` protocol, as
  `SupportsDimensions` does, where the classes share no base. Never keep it in a
  dictionary or an `isinstance` check elsewhere, since nothing fails when a new control,
  drawable or cell kind is missing from one.
- **A feature creates, reads, updates and deletes what it adds, within its own ticket.**
  pybers can then create everything it edits, so a script and a golden start from a
  document pybers created rather than one Numbers made.
- Place code with the feature that owns it. `_persistence` and `_engine` are
  infrastructure used by more than one feature, never a dumping ground.
- **A feature's model types never import its archive halves at module scope.** A
  function-local import is the only form allowed, which is how `Document.save` reaches
  the writer, and `table/cells.py` guards its one type reference behind `TYPE_CHECKING`.
  `Document` carries archive state as well as model state, excluded from equality and
  `repr`, so saving mutates what was read.

## The format decides the design

Seven facts that make the obvious approach wrong. Each is measured; see the findings.

- **Numbers are decimal128, never `float`.** A binary float introduces rounding error
  into a document that never had any.
- **A formula is a postfix AST, not text.** There is no formula text anywhere in the
  package, so there is nothing to parse and nothing to regex.
- **A reference is a signed offset from the cell holding it**, and `$` is two booleans
  per axis. Moving a formula therefore rewrites nothing.
- **Merges are stored as formulas.** A structural edit that ignores the merge store is
  what caused the phantom-merge-anchor defect.
- **Color carries a color space**, and a **named style plus variation** is how all text
  formatting works.
- **Run indices count UTF-16 code units, not Python characters.** BMP text agrees
  exactly, which is why earlier fixtures validated and proved nothing.
- **Numbers shares style archives by reference.** Twelve styles back twenty-one shapes,
  so handing out a mutable decoded object turns one edit into a silent restyle of
  seven. The frozen-style contract holds on the READ path, not only when writing.

**A wrong offset yields a wrong number, not an exception.** That is why every claim
about the format is measured against a fixture that labels its own contents.

## References

Projects read for how others understood the format, and never a source of code. A claim from one
is measured against a fixture here before pybers relies on it, as the findings record.

- **numbers-parser** (https://github.com/masaccio/numbers-parser): the reverse
  engineering pybers stands on, credited in `README.md` and `docs/decisions.md`. Its
  class names were read for interpretation only.
- **cupertino-files** (https://github.com/den-frie-vilje/cupertino-files): a TypeScript
  library for all three iWork formats, MIT-licensed. Its `docs/FORMAT.md` is a second
  reading of the same format, and its guide a model for a documentation site. Not a
  source of pybers, so not credited in the README.

Standards read for how a public name and structure should feel to a developer, never a
source of code. The archive decides what pybers can store, and these decide what it is
called. A name is approved by the maintainer before a ticket relies on it.

- **CSS** (https://www.w3.org/TR/CSS/): the model for styles. A named style is a class,
  a variation an inline style, a resolved property the computed value, and its property
  names and declaration syntax are where a style's names start.
- **ECMA-402 `Intl`** (https://tc39.es/ecma402/): the model for formats.
  `Intl.NumberFormat`, `Intl.DateTimeFormat` and `Intl.DurationFormat` name the same
  choices Numbers offers, such as `currencySign` and `minimumFractionDigits`.

## Correctness

- Working on the happy path is not sufficient. Enumerate the boundary, lifecycle and
  failure cases, and decide which layer owns each.
- Validate empty, zero, negative, maximum, malformed, duplicated, missing and
  unsupported inputs as applicable.
- A no-op must report accurately and must not write anything.
- Preserve document invariants on every failure path. Partial success is either
  resumable and reported as such, or rolled back.
- **What a save writes must read back as the document that was saved**, its contents and
  its style alike, however many times it is opened and saved. Its bytes may change. A
  difference is a defect, or must be declared once with its reason, and a test must fail
  on a declared difference that no longer occurs.
- **An edit captures a decision, and a save only translates it and persists it to
  storage.** The model must answer every question about what it models, saved or not,
  and a save must choose nothing a caller could have requested. The package read from
  the file answers only for what the model lacks.
- Carry through what is not understood. An unrecognized cell type, node type or archive
  survives a round trip rather than being dropped or interpreted.
- Never damage a document to make an operation succeed. Reject and say exactly why.
- **A type a caller gives judges its own values**, in a `validate()` method, which a flat
  type gets by extending `Validated` in `pybers.validation` with a rule per field. No
  parser, edit or writer judges a value itself, and a check two types share is one
  function there. The save validates what changed, so a new feature's values join
  `document/_validate.py`.
- **`None` means nothing exists**, so a value that exists but is missing for a reason
  is one of the sentinels in `absence.py`.
- `RuntimeError` subclasses for internal failures, always `raise ... from exc`. No bare
  `except Exception: pass`, and no `try:`/`pass` at a boundary where failure changes the
  outcome.

## House style

- **camelCase** for functions, variables and parameters. Modules stay lowercase, and
  every type is PascalCase: a class, an enum, a protocol or a type alias. No linter
  checks names, since ruff's naming rules expect snake_case and remain disabled.
- **Method names are subject first, verb last**: `rowAdd`, `mergeRemove`,
  `cellBordersSet`, each verb one `docs/vocabulary.md` defines. Sorting then groups
  everything acting on a row together. The subject is as specific as the method.
  Module-level functions, test helpers included, keep verb-first names, which is why the entry point is `pybers.open`. **Every function
  name holds a noun and a verb**: `findDocumentPath`, never `documentPath`, except the
  forms `docs/vocabulary.md` takes from Python. No name ends in a preposition or holds
  an underscore but a leading one, tests included, and a property names a value, so it
  never ends in a verb. `tests/test_naming.py` enforces each of these rules.
- **Type names lead with the base noun**, so a family sorts together and builds on its
  atom: `Table`, `TableRow`, `TableRows`, never `RowOfTable`. A scientific or geometric
  value names what it is measured against: `mercatorX` rather than `x`, `cieX1931`
  rather than `cieX`.
- **Dataclasses, never `TypedDict`.** Frozen where immutability prevents a defect.
- Full type hints, modern syntax (`list[str]`, `X | None`), never `typing.List`.
- `pathlib.Path` exclusively, f-strings exclusively.
- Never shell out when a Python library can do the work.
- **Ticket prefix `PYB`.** `PYB-34` in prose, `PR #38` for pull requests, both parts
  always. Commit subjects keep the bare `[34]`; `Closes #34` keeps its `#`.
- **Every Python file opens with its license**: `# SPDX-License-Identifier: Apache-2.0`,
  then `# Copyright <year> Richard P Ulivella`, the year it was first written, then its
  docstring. A shebang opens only a file run directly. No module metadata such as
  `__author__` or `__date__`, no `from __future__ import annotations`, and no
  `# -*- coding: utf-8 -*-`. `tests/test_file_headers.py` enforces it.

## Command-line output

**Everything a command prints follows `docs/cli-design.md`**, the design system for
pybers in a terminal. Read it before writing a command, and add a convention there
before a second command needs it.

**Every message pybers writes follows `docs/message-design.md`**: an error, a
rejection, a skipped part and the help a command gives, each built by its shape's
composer. Read it before writing one.
The maintainer approves each new or changed message, read as a terminal shows it,
before it is committed.

## Comments and docstrings

Verbosity is this repository's standing failure. Prefer precise names and small
functions over explanation.

- **Public API, five lines maximum.** Anything re-exported through `pybers/__init__.py`
  is read in an editor tooltip: a one-line imperative summary, then at most a short why.
- **Internal, twelve lines soft limit**, and only to record a measurement, an invariant,
  or a format trap that would otherwise be rediscovered the hard way.
- **Longer than that belongs in `docs/findings/findings-*.md`** with a one-line pointer.
  A docstring is the wrong container for a survey across the documents.
- **A docstring is plain English, in the order a person would say it**: `An edit's change
  to any drawable, including tables, and its text if present.`, never `An edit's change to
  one drawable, a table included, its text where it holds any.`
- **Comments are one line, and say why.** Never narrate code, restate a name, describe
  the current patch, leave removal breadcrumbs, or comment out code.
- **A module docstring opens with one line stating what the module is**, followed only
  by what is true now. Git history and `CHANGELOG.md` record what changed. No
  contractions anywhere.
- Remove dead code, unused state and temporary diagnostics before finishing.
- **An untrue statement is rewritten to the current fact**, in a doc, a finding or a
  comment, never left under a "Superseded" note. Only an addressed item, an AC or a
  checklist line, is struck through or marked NA, because references point at it.
- **A statement describes only the current design**, never what it replaced: no "formerly",
  "renamed from" or "was". A breaking change that tells users what to do instead is the
  one exception.
- **A doc never states a version requirement**, a Python floor, a Numbers release or a
  tool version. It points at the file that owns it, such as `requires-python` in
  `pyproject.toml`, because a restated number goes stale.
- **Prose leaving this repository passes `/standards`, both passes, and the report says
  what the judgment read found**: tickets, pull request bodies, commit messages, docs,
  docstrings, and any sentence a tool prints or posts. A script result alone is one pass.

## Tests

- **The base test**: read a real fixture and write it back unchanged, and the archives
  are identical.
- **Every mutation earns a golden file**: a starting document, one mutation, built only
  by its builder in `tests/golden/builders.py`, confirmed once in real Numbers, then
  locked in as a permanent regression check. Numbers makes fixtures and measurements, and
  whatever pybers writes is a golden, never a measurement.
- **Every new golden starts from a document `pybers.create` made.** A golden starting
  from a fixture or measurement names the ticket that enables pybers to create what it
  edits, or a stated reason, and a test fails when it names neither.
- **Each feature earns a scenario test per consumer.** Write the few lines a script
  author would write, and the few a CLI or TUI would write, then test those. Both
  consumers exist from day one, so an API reading well from only one of them is
  unfinished, and a functional test alone never catches it.
- One test establishes one invariant or regression, with only the setup that makes it
  clear. Descriptive names, and no comments narrating arrange, act and assert.
- Every bug fix earns a regression test that fails for the original defect.
- Test negative paths: validation, no-op, partial failure, and invariant preservation.
- Unique temporary directories, each removed afterward. Never write into `tests/fixtures/` or
  `tests/measurements/`.
- pytest functions and fixtures, not `TestCase` classes.

### Who verifies what

- **The agent owns unit tests.** Write them, run them, and run the full preflight before
  claiming anything.
- **Only Numbers can confirm a golden.** Every other test checks pybers against pybers,
  which can agree with itself while both halves are wrong. **Do not claim a golden
  passed until a maintainer confirms it in Numbers**, and record the date and version in
  `tests/golden/README.md`.
- **Confirm with Quick Look AND Numbers.** Quick Look renders the STORED value and does
  not recalculate, so the pair separates what pybers wrote from what Numbers made of it.
  Numbers' own display can also lag its state; reselecting a cell refreshes it, so one
  screenshot is not proof.

## Writing a file

- Mutate the archives that were read rather than constructing new ones, so whatever the
  model does not yet represent survives untouched.
- **Build every field pybers writes from the model and the data it is measured
  against, never by copying bytes or captured archives from another document.** A cell's
  value, a formula and a locale are each built as Numbers builds them.
- Stage a complete package outside the destination and install it atomically. Unique
  temporary paths, cleaned on success and on failure alike.
- Never write into a `.numbers` file the user may have open.
