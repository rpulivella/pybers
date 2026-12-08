# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every function, method and nested function name follows the house style.

A method ends in its verb and a function opens with one, and the position of a word
decides whether it is read as a verb or a noun, so `formatCellFormat` passes. Only a
verb's position is checkable, and only against a list: the verbs `docs/vocabulary.md`
defines, and `leadingVerbs`, which an internal name alone may use. A one-word method
or property passes, since its instance is the noun. A property names a value, so a
longer one must not end in a verb.
"""

import ast
import inspect
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

import pybers

repositoryRoot: Path = Path(__file__).resolve().parent.parent
checkedDirectories: tuple[str, ...] = ("src", "tests", "tools")

# The verbs only internal names use; the public ones come from `docs/vocabulary.md`.
leadingVerbs: frozenset[str] = frozenset({
    "apply", "assert", "blank", "build", "choose", "claim", "clamp", "classify",
    "close", "compare", "compress", "count", "decode", "decompress", "encode", "expand",
    "hold", "list", "map", "match", "measure", "merge", "normalize", "post", "qualify",
    "raise", "read", "reduce", "release", "render", "reopen", "request", "run", "skip",
    "sort", "split", "validate", "wait", "write",
})


def readVocabularyVerbs() -> frozenset[str]:
    """Return each verb the Verbs table of `docs/vocabulary.md` defines."""
    text = (repositoryRoot / "docs" / "vocabulary.md").read_text()
    table = text.split("\n## Verbs\n", 1)[1].split("\n## ", 1)[0]
    return frozenset(
        verb.lower() for verb in re.findall(r"(?m)^\| ([A-Za-z]+) \|", table)
    ) - {"verb"}


vocabularyVerbs: frozenset[str] = readVocabularyVerbs()
verbs: frozenset[str] = vocabularyVerbs | leadingVerbs

# The first words of the forms `docs/vocabulary.md` takes from Python.
pythonForms: frozenset[str] = frozenset({"as", "from", "is", "to"})

prepositions: frozenset[str] = frozenset({
    "about", "after", "against", "as", "at", "before", "between", "by", "for", "from",
    "in", "into", "of", "off", "on", "onto", "out", "over", "per", "than", "through",
    "to", "under", "up", "via", "with", "within", "without",
})

# Names a framework calls by their spelling, as `docs/vocabulary.md` allows.
frameworkNames: frozenset[str] = frozenset({
    "dst", "format_help", "fromutc", "main", "normalize_choice", "redirect_request",
    "resolve_command", "tzname", "utcoffset",
})

# The public entry points `docs/vocabulary.md` defines as a bare verb.
entryPoints: frozenset[str] = frozenset({"create", "open"})

propertyDecorators: frozenset[str] = frozenset(
    {"cached_property", "functools.cached_property", "property"}
)


def splitNameWords(name: str) -> list[str]:
    """Return a camelCase name's words, lowercased, keeping the noun stand-in whole."""
    return [
        word.lower()
        for word in re.findall(
            r"StandIn|[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", name.lstrip("_")
        )
    ]


def isThirdPersonVerb(word: str) -> bool:
    """Report whether a word is a third-person verb, opening a yes-or-no question."""
    return word.endswith("s") and (word[:-1] in verbs or word[:-2] in verbs)


def findNameFaults(name: str, kind: str, decorators: list[str]) -> list[str]:
    """Return each house style fault of one name, the one place the rules live."""
    isFixture = any("fixture" in decorator for decorator in decorators)
    if re.fullmatch(r"__\w+__", name) or name in frameworkNames or isFixture:
        return []
    if name.startswith("pytest_"):
        return []
    faults = []
    if "_" in name.lstrip("_"):
        faults.append("holds an underscore")
    words = splitNameWords(name)
    if len(words) > 1 and words[-1] in prepositions:
        faults.append("ends in a preposition")
    isProperty = any(
        decorator in propertyDecorators or decorator.endswith(".setter")
        for decorator in decorators
    )
    if isProperty:
        if len(words) > 1 and words[-1] in verbs:
            faults.append("as a property, ends in a verb")
        return faults
    if kind == "method":
        if len(words) == 1 or words[0] in pythonForms or isThirdPersonVerb(words[0]):
            return faults
        if words[-1] not in verbs:
            faults.append("as a method, does not end in a verb")
        elif all(word in prepositions for word in words[:-1]):
            faults.append("holds a verb and no noun")
        return faults
    if len(words) > 1 and words[0] in pythonForms:
        return faults
    if words[0] != "test" and words[0] not in verbs:
        faults.append("as a function, does not open with a verb")
    elif all(word in prepositions for word in words[1:]) and not (
        kind == "function" and name in entryPoints
    ):
        faults.append("holds a verb and no noun")
    return faults


def iterateFunctions(
    node: ast.AST, kind: str
) -> Iterator[tuple[ast.FunctionDef | ast.AsyncFunctionDef, str]]:
    """Yield each function under a node with its kind: function, method or nested."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            yield child, kind
            yield from iterateFunctions(child, "nested")
        elif isinstance(child, ast.ClassDef):
            yield from iterateFunctions(child, "method")
        else:
            yield from iterateFunctions(child, kind)


def findFileNameFaults(path: Path) -> list[str]:
    """Return each fault in a file as its path, line, name and fault."""
    return [
        f"{path}:{function.lineno} {function.name}: {fault}"
        for function, kind in iterateFunctions(ast.parse(path.read_text()), "function")
        for fault in findNameFaults(
            function.name, kind, [ast.unparse(each) for each in function.decorator_list]
        )
    ]


def testEveryNameFollowsTheHouseStyle() -> None:
    """PYB-334 AC 3. A new verb joins `docs/vocabulary.md` or `leadingVerbs`."""
    found = [
        finding
        for directory in checkedDirectories
        for path in sorted((repositoryRoot / directory).rglob("*.py"))
        if "_generated" not in path.parts
        for finding in findFileNameFaults(path)
    ]

    assert found == [], "rename these to the house style:\n  " + "\n  ".join(found)


@pytest.mark.parametrize(
    ("source", "fault"),
    [
        ("class Holder:\n    def valueRead(self):\n        pass\n"
         "    def valueSource(self):\n        pass\n",
         "4 valueSource: as a method, does not end in a verb"),
        ("def readValue():\n    pass\n\n\ndef valueRead():\n    pass\n",
         "5 valueRead: as a function, does not open with a verb"),
        ("def readValue():\n    def value():\n        pass\n",
         "2 value: as a function, does not open with a verb"),
        ("def readValue():\n    pass\n\n\ndef read():\n    pass\n",
         "5 read: holds a verb and no noun"),
        ("def readValue():\n    pass\n\n\ndef readValueFor():\n    pass\n",
         "5 readValueFor: ends in a preposition"),
        ("def readValue():\n    pass\n\n\ndef read_value():\n    pass\n",
         "5 read_value: holds an underscore"),
        ("def testValue():\n    pass\n\n\ndef test_value():\n    pass\n",
         "5 test_value: holds an underscore"),
        ("class Holder:\n    @property\n    def value(self):\n        pass\n"
         "    @property\n    def valueRead(self):\n        pass\n",
         "6 valueRead: as a property, ends in a verb"),
    ],
    ids=["method", "function", "nested", "verbOnly", "preposition", "underscore",
         "testUnderscore", "property"],
)
def testAPlantedFaultIsReportedWithItsFileAndLine(
    tmp_path: Path, source: str, fault: str
) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text(source)

    assert findFileNameFaults(sample) == [f"{sample}:{fault}"]


def testTheFormsTakenFromPythonPass(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text(
        "import pytest\n\n\n@pytest.fixture\ndef document():\n    pass\n\n\n"
        "def main():\n    pass\n\n\ndef toColumnLetter():\n    pass\n\n\n"
        "class Holder:\n    def __init__(self):\n        pass\n"
        "    def utcoffset(self):\n        pass\n    def cell(self):\n        pass\n"
        "    def save(self):\n        pass\n    def fromName(self):\n        pass\n"
        "    def showsValue(self):\n        pass\n"
    )

    assert findFileNameFaults(sample) == []


def testEveryPublicFunctionOpensWithAVocabularyVerb() -> None:
    publicVerbs = {
        splitNameWords(name)[0] for name in pybers.__all__
        if inspect.isfunction(getattr(pybers, name))
    }

    assert publicVerbs - vocabularyVerbs - pythonForms == set()


def testNoVocabularyVerbIsAlsoListedForInternalNames() -> None:
    assert leadingVerbs & vocabularyVerbs == frozenset()
