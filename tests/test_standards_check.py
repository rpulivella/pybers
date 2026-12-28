# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The prose gate reads a Markdown line in full, whatever code span it holds.

A code span at the start of a line, blanked to spaces, once made the line read as an
indented code block, so the whole sentence escaped every check.
"""

from pathlib import Path

import pytest

repositoryRoot: Path = Path(__file__).resolve().parent.parent
from tools.workflow.lib import standards  # noqa: E402


def findMessages(text: str) -> list[str]:
    """Return every finding the gate reports for one Markdown text."""
    findings: list[standards.Finding] = []
    standards.checkFile(Path("sample.md"), findings, text)
    return [finding[3] for finding in findings if finding[0] == "FAIL"]


@pytest.mark.parametrize(
    "line",
    ["`x` is load-bearing here.\n", "`foo/bar/` is load-bearing here.\n"],
    ids=["short span", "path span"],
)
def testALineOpeningWithACodeSpanIsChecked(line: str) -> None:
    assert findMessages(line) != []


def testALineHoldingACodeSpanMidwayIsChecked() -> None:
    assert findMessages("See `a.py`, load-bearing here.\n") != []


@pytest.mark.parametrize(
    "line",
    ["`load-bearing` opens the line.\n", "A span, `load-bearing`, sits midway.\n"],
    ids=["span first", "span midway"],
)
def testTextInsideACodeSpanStaysExempt(line: str) -> None:
    assert findMessages(line) == []


def testAnIndentedCodeBlockStaysExempt() -> None:
    assert findMessages("A paragraph.\n\n    load-bearing in code\n") == []


bannedSamples: list[str] = [
    "Reading no longer is the hard part.",
    "Parsing is the hard part.",
    "Speed is the one that matters.",
    "Correctness is the part that matters.",
    "The corpus grew.",
    "Both corpora grew.",
    "We circle back.",
    "It is hand-coded.",
    "He hand-codes it.",
    "Hand-coding it took a week.",
    "It was built by hand.",
    "The call refuses the value.",
    "A refusal names the cell.",
    "Each value was refused outright.",
    "Provide a number of points.",
    "It read the degrees of a rotation.",
    "The opacity is not a percent.",
]


@pytest.mark.parametrize("sentence", [
    "It is 12 points wide.", "It is a length in points.",
    "Half a percent is too coarse.", "A percent format remembers a currency.",
    "It is rotated 30 degrees.",
])
def testAUnitBesideItsQuantityPasses(sentence: str) -> None:
    assert findMessages(f"{sentence}\n") == []


@pytest.mark.parametrize("sentence", bannedSamples)
def testABannedPhraseFailsOnOneLine(sentence: str) -> None:
    assert findMessages(f"{sentence}\n") != []


@pytest.mark.parametrize("sentence", [s for s in bannedSamples if s.count(" ") > 2])
def testABannedPhraseFailsAcrossAWrap(sentence: str) -> None:
    words = sentence.split(" ")
    middle = len(words) // 2
    wrapped = " ".join(words[:middle]) + "\n" + " ".join(words[middle:]) + "\n"
    assert findMessages(wrapped) != []


@pytest.mark.parametrize("opener", ["And", "But", "So", "Allow me", "Let us"])
@pytest.mark.parametrize(
    "shape",
    ["{opener} it ran.\n", "It stopped. {opener} it ran.\n", "- {opener} it ran.\n",
     "It stopped.\n{opener} it ran.\n"],
    ids=["line start", "after a sentence", "list item", "after a wrap"],
)
def testASentenceOpeningOnABannedWordFails(opener: str, shape: str) -> None:
    assert findMessages(shape.format(opener=opener)) != []


@pytest.mark.parametrize(
    "text",
    ["It ran and\nstopped.\n", "It ran, so it stopped.\n", "It ran but stopped.\n"],
    ids=["wrapped mid-sentence", "after a comma", "mid-sentence"],
)
def testTheSameWordInsideASentencePasses(text: str) -> None:
    assert findMessages(text) == []


def testLetUsIsNoLongerExemptFromTheWeakLetCheck() -> None:
    findings: list[standards.Finding] = []
    standards.checkFile(Path("sample.md"), findings, "This will let us ship.\n")
    assert any("weak" in finding[3] for finding in findings)


@pytest.mark.parametrize(
    "source",
    ["x = 1  # So it runs.\n", 'def f():\n    """And this opens badly."""\n',
     'def f():\n    """Run it.\n\n    But this opens badly.\n    """\n'],
    ids=["comment", "one-line docstring", "docstring paragraph"],
)
def testAPythonSentenceOpeningOnABannedWordFails(source: str) -> None:
    findings: list[standards.Finding] = []
    standards.checkFile(Path("sample.py"), findings, source)
    assert any("sentence opens" in finding[3] for finding in findings)


def testAOneLineDocstringIsChecked() -> None:
    findings: list[standards.Finding] = []
    source = 'def f():\n    """It is load-bearing."""\n'
    standards.checkFile(Path("sample.py"), findings, source)
    assert any("load-bearing" in finding[3] for finding in findings)


def testASentenceAfterAClosingQuoteIsChecked() -> None:
    assert findMessages('It ran." So it stopped.\n') != []


def testAHashInsideAStringIsNotAComment() -> None:
    findings: list[standards.Finding] = []
    standards.checkFile(Path("sample.py"), findings, 'label = "# So it runs."\n')
    assert findings == []


def testAFileThatCannotTokenizeKeepsItsEarlierComments() -> None:
    findings: list[standards.Finding] = []
    standards.checkFile(Path("sample.py"), findings, "# It is load-bearing.\nx = (\n")
    assert any("load-bearing" in finding[3] for finding in findings)


def findWarnings(text: str) -> list[str]:
    """Return every warning the gate reports for one Markdown text."""
    findings: list[standards.Finding] = []
    standards.checkFile(Path("sample.md"), findings, text)
    return [finding[3] for finding in findings if finding[0] == "WARN"]


@pytest.mark.parametrize("sentence", [
    "The table is currently sorted by name.\n",
    "The value was previously cached by Numbers.\n",
])
def testATimeAdverbInsideAVerbWarns(sentence: str) -> None:
    assert any(warning.startswith("split verb") for warning in findWarnings(sentence))


@pytest.mark.parametrize("sentence", [
    "A schema can only express what the file stores.\n",
    "The writer must never round a number.\n",
    "The cell is also shared by the formula.\n",
])
def testAnyOtherAdverbInsideAVerbPasses(sentence: str) -> None:
    warnings = findWarnings(sentence)
    assert not any(warning.startswith("split verb") for warning in warnings)


@pytest.mark.parametrize("sentence", [
    "It carries its line in `CHANGELOG.md`.\n",
    "The repository works on `develop`.\n",
])
def testAPrepositionWhoseObjectIsACodeSpanPasses(sentence: str) -> None:
    warnings = findWarnings(sentence)
    assert not any(warning.startswith("stranded preposition") for warning in warnings)


@pytest.mark.parametrize("sentence", [
    "Pick the file it came from.\n",
    "The license it is released under.\n",
])
def testASentenceEndingOnAPrepositionWarns(sentence: str) -> None:
    warnings = findWarnings(sentence)
    assert any(warning.startswith("stranded preposition") for warning in warnings)


def findChangelogMessages(text: str) -> list[str]:
    """Return every finding the gate reports for one changelog text."""
    findings: list[standards.Finding] = []
    standards.checkFile(Path("CHANGELOG.md"), findings, text)
    return [finding[3] for finding in findings if finding[0] == "FAIL"]


def testAChangelogKeepsATitleQuotingARetiredWord() -> None:
    assert findChangelogMessages("- [#36] Refuse a merge\n") == []


def testAChangelogTitleIsCheckedForEveryOtherBannedPhrase() -> None:
    assert findChangelogMessages("- [#37] Remove a load-bearing check\n") != []


@pytest.mark.parametrize(("text", "word"), [
    ("A record points at its style.\n", "references"),
    ("A range stands for each cell.\n", "represents"),
    ("It reads the escape as well.\n", "also"),
    ("The table has to be saved.\n", "must"),
    ("Name what the walk is for.\n", "purpose"),
    ("A merge lies beneath it.\n", "underlies"),
    ("It omits part of what the cell holds.\n", "contents"),
    ("The flag is named for what it does.\n", "effect"),
    ("A span ends with the value a style resolves.\n", "result"),
    ("Each cell ends up in the band's color.\n", "result"),
    ("It reads the values and changes none of them.\n", "positively"),
])
def testAPhraseDoingOneWordsJobWarnsWithThatWord(text: str, word: str) -> None:
    assert any(word in each for each in findWarnings(text))


def testAPhraseWrappedAcrossLinesStillWarns() -> None:
    assert any("also" in each for each in findWarnings("It reads as\nwell.\n"))


@pytest.mark.parametrize("text", [
    "The report leaves the dependents out.\n", "It was left\nout.\n",
    "A field a reader may leave out.\n",
])
def testLeavingOutFailsWithOmit(text: str) -> None:
    assert any("omit" in each for each in findMessages(text))


def testThePreciseWordRaisesNoWarning() -> None:
    assert findWarnings("The report omits each dependent.\n") == []


def testAnImprecisePhraseWarnsRatherThanFails() -> None:
    assert findMessages("A record points at its style.\n") == []


def testACodeSpanBetweenTwoWordsMakesNoPhrase() -> None:
    assert findWarnings("It restates it at `@31` once the paragraph ends.\n") == []


@pytest.mark.parametrize("sentence", [
    "The label names the type of drawable.\n",
    "A field naming each table is read.\n",
])
def testNamesAsAVerbWarnsWithSpecifies(sentence: str) -> None:
    assert any("prefer specifies" in each for each in findWarnings(sentence))


def testTheNounNamesMakesNoWarning() -> None:
    assert not any(
        "specifies" in each for each in findWarnings("It lists the names of sheets.\n")
    )


def testRejectTakingAnInfinitiveFails() -> None:
    assert any(
        "declines to" in each for each in findMessages("The writer rejects to save.\n")
    )


def testRejectTakingAnObjectPasses() -> None:
    assert not any(
        "declines to" in each
        for each in findMessages("The writer rejects the save and says why.\n")
    )


def findInSource(source: str, path: str = "src/sample.py") -> list[str]:
    """Return the findings of one Python source, as the gate reads the file."""
    findings: list[standards.Finding] = []
    standards.checkFile(Path(path), findings, source)
    return [finding[3] for finding in findings]


@pytest.mark.parametrize("source", [
    '"""The colour of a cell."""\n',
    'def f() -> None:\n    """Read the colour of a cell."""\n',
    "# The colour of a cell.\n",
    "x = 1  # the colour of a cell\n",
    'raise WriteError(composeRejection("B4", "takes the colour of a cell"))\n',
    'composeRejection("B4", "is wrong", fix="state the colour of a cell")\n',
    'click.option("--x", help="the colour of a cell")\n',
    'anyCallAtAll("the colour of a cell")\n',
    'label: str = "the colour of a cell"\n',
    'print(\n    "one line, then "\n    f"the colour of {cell}"\n)\n',
    'print("""\nthe colour of a cell\n""")\n',
])
def testEveryPlaceAPersonReadsIsChecked(source: str) -> None:
    assert any("colour" in finding for finding in findInSource(source))


@pytest.mark.parametrize("source", [
    'key = "colour"\n', 'path = "docs/colour/index.md"\n',
    'pattern = r"\\bcolour\\s+of a cell"\n',
    'query = "query { colour of a cell { id } }"\n',
])
def testAStringThatIsNotAPhraseIsNotChecked(source: str) -> None:
    assert findInSource(source) == []


@pytest.mark.parametrize("source", [
    'raise WriteError("the helper wrote no result; see the log")\n',
    'print("Is the helper on the path at all? It reads nothing")\n',
])
def testAMessageWithASemicolonOrAQuestionFails(source: str) -> None:
    assert "a message takes no semicolon and asks no question" in findInSource(source)


@pytest.mark.parametrize("source", [
    'click.option("--x", help="a style such as `left: 1pt; top: 2pt` in full")\n',
    'url = f"/issues/{number}/comments?per_page=100 for each page"\n',
    '# A comment may hold a semicolon; it is not a message.\n',
])
def testACodeSpanAQueryOrACommentKeepsItsMarks(source: str) -> None:
    assert "a message takes no semicolon and asks no question" not in findInSource(
        source
    )


def testATestsStringsAreSamplesAndItsCommentsAreProse() -> None:
    assert findInSource('x = "the colour of a cell"\n', "tests/test_x.py") == []
    assert findInSource("# The colour of a cell.\n", "tests/test_x.py") != []


def testAStringAfterAWideCharacterKeepsItsPlace() -> None:
    assert findInSource('x = "é", "the colour of a cell"\n') != []


@pytest.mark.parametrize(("sentence", "warned"), [
    ("The registry of the columns that hold them.\n", True),
    ("Each fact is checked against the runs\nthat produced it.\n", True),
    ("The registry of their columns.\n", False),
    ("A step that repeats it runs twice.\n", False),
], ids=["one line", "across a line break", "a possessive", "midway"])
def testASentenceClosingOnAClauseAndAPronounIsWarned(
    sentence: str, warned: bool
) -> None:
    findings: list[standards.Finding] = []
    standards.checkFile(Path("sample.md"), findings, sentence)
    assert any(
        "a possessive or the noun itself" in finding[3]
        for finding in findings if finding[0] == "WARN"
    ) is warned
