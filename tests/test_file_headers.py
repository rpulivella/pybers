# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every Python file's header: a license, a copyright year, then a one-line summary.

Protobuf's own output, the `_pb2` modules, is written by `protoc` and exempt.
"""

import ast
import re
from pathlib import Path

import pytest

from conftest import testsDirectory

repositoryRoot: Path = testsDirectory.parent

licenseLine = "# SPDX-License-Identifier: Apache-2.0"
copyrightPattern = re.compile(r"# Copyright \d{4} Richard P Ulivella")
shebangLine = "#!/usr/bin/env python3"
# Python reserves every dunder name, and documents `__all__` as the one a module sets.
keptDunders = frozenset({"__all__"})
citedPathPattern = re.compile(
    r"(?<![\w./-])((?:[\w.-]+/)+[\w.-]+\.(?:md|py|pyi|toml|proto|json|swift|ya?ml|txt)"
    r"|findings-[\w-]+\.md)\b"
)
mainGuardPattern = re.compile(r"^if __name__ == [\"']__main__[\"']:", re.M)
# A tool writes under the git-ignored workarea, so a clone holds none of those paths.
writtenPrefix = "workarea/"
licensed = f"{licenseLine}\n# Copyright 2026 Richard P Ulivella\n"


def listPythonFiles() -> list[Path]:
    """Return every Python file a header rule covers."""
    return sorted(
        path
        for top in ("src", "tests", "tools")
        for path in (repositoryRoot / top).rglob("*.py")
        if "__pycache__" not in path.parts and not path.name.endswith("_pb2.py")
    )


def findDocstring(module: ast.Module) -> ast.Constant | None:
    """Return the module docstring's node, or None when the module has none."""
    first = module.body[0] if module.body else None
    if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)):
        return first.value
    return None


def isRunnable(path: Path, text: str) -> bool:
    """Return whether a file is meant to be run directly."""
    return path.name == "__main__.py" or mainGuardPattern.search(text) is not None


def isCitedPathFound(path: Path, cited: str) -> bool:
    """Return whether a cited path is found from the root, the package or the file."""
    bases = (repositoryRoot, repositoryRoot / "src", repositoryRoot / "src" / "pybers",
             path.parent, repositoryRoot / "docs" / "findings")
    return any((base / cited).exists() for base in bases)


def findHeaderFaults(path: Path, text: str) -> list[str]:
    """Return each way a file's header breaks the rule, empty when it keeps it."""
    faults: list[str] = []
    lines = text.split("\n")
    runnable = isRunnable(path, text)
    hasShebang = lines[0] == shebangLine
    if runnable and not hasShebang:
        faults.append("is run directly but has no shebang")
    if hasShebang and not runnable:
        faults.append("has a shebang but is not run directly")
    start = 1 if lines[0].startswith("#!") else 0
    if lines[start:start + 1] != [licenseLine]:
        faults.append("does not open with the SPDX license line")
    copyrightLine = lines[start + 1] if len(lines) > start + 1 else ""
    if not copyrightPattern.fullmatch(copyrightLine):
        faults.append("does not state its copyright year on the second line")
    module = ast.parse(text)
    docstring = findDocstring(module)
    if docstring is None or docstring.lineno != start + 3:
        faults.append("does not follow its license lines with its docstring")
    if docstring is not None:
        summary = str(docstring.value).split("\n")
        if not summary[0].strip() or (len(summary) > 1 and summary[1].strip()):
            faults.append("does not open its docstring with a one-line summary")
        if any(line.strip() == "UPDATES" for line in summary):
            faults.append("carries an UPDATES block")
        faults.extend(
            f"cites {cited}, which does not exist"
            for cited in citedPathPattern.findall(str(docstring.value))
            if not cited.startswith(writtenPrefix) and not isCitedPathFound(path, cited)
        )
    for node in module.body:
        if isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            faults.extend(
                f"assigns {target.id}"
                for target in targets
                if isinstance(target, ast.Name) and target.id not in keptDunders
                and target.id.startswith("__") and target.id.endswith("__")
            )
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            faults.append("imports from __future__")
    return faults


@pytest.mark.parametrize(
    ("fault", "text"),
    [
        ("does not open with the SPDX license line",
         '# License: MIT\n# Copyright 2026 Richard P Ulivella\n"""Summary."""\n'),
        ("does not state its copyright year on the second line",
         f'{licenseLine}\n# Copyright Richard P Ulivella\n"""Summary."""\n'),
        ("does not follow its license lines with its docstring",
         licensed + "import os\n"),
        ("does not open its docstring with a one-line summary",
         licensed + '"""\\\nOne\ntwo.\n"""\n'),
        ("carries an UPDATES block",
         licensed + '"""\\\nOne.\n\nUPDATES\n"""\n'),
        ("cites docs/findings/findings-99-none.md, which does not exist",
         licensed + '"""See docs/findings/findings-99-none.md."""\n'),
        ("assigns __date__",
         licensed + '"""One."""\n__date__ = "2026/12/01"\n'),
        ("assigns __usage__",
         licensed + '"""One."""\n__usage__ = "python3 tool.py"\n'),
        ("imports from __future__",
         licensed + '"""One."""\nfrom __future__ import annotations\n'),
        ("has a shebang but is not run directly",
         f"{shebangLine}\n{licensed}" + '"""One."""\n'),
        ("is run directly but has no shebang",
         licensed + '"""One."""\nif __name__ == "__main__":\n    pass\n'),
    ],
)
def testEachHeaderFaultIsFound(fault: str, text: str) -> None:
    assert findHeaderFaults(repositoryRoot / "tools" / "example.py", text) == [fault]


def testAKeptHeaderHasNoFault() -> None:
    text = (f"{shebangLine}\n{licensed}"
            '"""\\\nOne.\n\nSee docs/findings/findings-06-styles.md.\n"""\n'
            'if __name__ == "__main__":\n    pass\n')
    assert findHeaderFaults(repositoryRoot / "tools" / "example.py", text) == []


def testAPathAToolWritesIsNotACitation() -> None:
    text = licensed + '"""Write `workarea/nothing-here.md`."""\n'
    assert findHeaderFaults(repositoryRoot / "tools" / "example.py", text) == []


def testEveryPythonFileKeepsTheHeaderRule() -> None:
    faults = [
        f"{path.relative_to(repositoryRoot)} {fault}"
        for path in listPythonFiles()
        for fault in findHeaderFaults(path, path.read_text())
    ]
    assert not faults, "\n".join(faults)
