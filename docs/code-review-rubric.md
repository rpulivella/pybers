# Code review rubric

Eight questions, asked of **the change**, never of the repository around it. A problem in
a file this pull request did not touch is a ticket, not a review comment.

This file holds the **mindset**, deliberately not the rules. The laws live in
`CLAUDE.md`. No linting tooling is configured yet (see `CLAUDE.md`); if a violation keeps
recurring, the fix is real lint config, not a longer rubric.

The governing question, from which the rest follow: **would a skilled developer who knew
this codebase have built it this way?**

---

**Design**. Is the work at the right altitude? Does it belong to the feature that owns
it, to the persistence layer, or to the CLI/TUI layer, and does it stay there? Building
archive-format knowledge into a feature's model types, or vice versa, is the same defect
seen from opposite sides.

**Functionality**. Does it do what the acceptance criteria said, including the edge the
ticket named? Were edge cases and new ideas that surfaced during the work filed as new
tickets for follow-up, or did scope quietly change?

**Complexity**. Could a skilled developer have done this more simply? Is anything here
solving a problem nobody has yet?

**Tests**. Does new behavior have tests? Does a persistence-layer change have a round-trip
or golden-file test, not just a model-level equality check? Was the current coverage of
the modules this ticket touched actually assessed for thoroughness?

**Reuse**. Does anything here repeat logic the codebase already has: a function, a
lookup table, a loop over the same parts, a quoting or naming rule, a test helper? For
each, was it reused, extended, extracted into one owner or moved upstream, and does that
owner's docstring say it is the one place the concern is decided? A pattern the change
repeats a third time must be extracted in the same pull request.

**Consistency**. Does it look like the code around it? camelCase, full type hints,
dataclasses (not TypedDict), docstring-with-why on every function. Would someone reading
the file notice where this change starts?

**Naming and comments**. Do names say what a thing is, and do comments say *why* rather
than *what*? Do names follow the project convention of leading with the common word for a
module or feature, so a family sorts together in a list? Are scientific and geometric
values unambiguous? `x` and `y` say nothing, `mercatorX` and `mercatorY` say where they
live, and `cieX1931` beats `cieX` because it names the observer. Does every public name and
command take its words from `docs/vocabulary.md`, and does a new word join that page in
the same pull request? Bytes in uncompiled code are the cheapest thing we have. Name
things so they can be read in twenty-four months.

**Messages**. Is each new or changed message, an error, a rejection, a skipped part or a
command's help, built by the composer for its shape, and does it read as
`docs/message-design.md` says: the place first, the cause in the present tense, any fix
in the imperative, and what was not done in the past tense? Does it select or specify a
part rather than name it, promise no future work, and name no call or option only one
consumer has?
