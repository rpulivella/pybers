#!/usr/bin/env python3
"""\
The typeface catalog's rows: read from the fonts macOS installs, written as a module,
and read back from the one committed.

The fonts are read by `pybers.typeface._files`, the reader pybers uses everywhere, so
the catalog and a machine's own fonts never disagree about the same file.

UPDATES
2026-12-01  Each row holds macOS's bold trait for its font, for PYB-268.
2026-11-24  Written for PYB-315.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/24"

import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path

from pybers.typeface._files import readFileFonts
from pybers.typeface.fonts import TypefaceSource, fontSuffixes

# What macOS installs, which is every Mac's whatever Font Book has turned off.
systemFonts: Path = Path("/System/Library/Fonts")

# PostScript name, typeface, font, weight, slant, file under `systemFonts`, and
# whether macOS calls the font bold.
type FontRow = tuple[str, str, str, int, str, str, bool]

# Asks AppKit's font manager for each named font's bold trait, the one Numbers stores.
boldTraitScript: str = """
ObjC.import("AppKit");
ObjC.import("Foundation");
function run(argv) {
  const text = $.NSString.stringWithContentsOfFileEncodingError(
    argv[0], $.NSUTF8StringEncoding, null).js;
  const manager = $.NSFontManager.sharedFontManager;
  const found = {};
  for (const name of text.split("\\n")) {
    const font = $.NSFont.fontWithNameSize(name, 12);
    if (font && !font.isNil() && font.fontName.js === name) {
      found[name] = (manager.traitsOfFont(font) & 2) !== 0;
    }
  }
  return JSON.stringify(found);
}
"""


def readMacBoldTraits(names: list[str]) -> dict[str, bool]:
    """Return macOS's bold trait for each font it resolves by PostScript name."""
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / "traits.js"
        listed = Path(directory) / "names.txt"
        script.write_text(boldTraitScript)
        listed.write_text("\n".join(names))
        answer = subprocess.run(
            ["osascript", "-l", "JavaScript", str(script), str(listed)],
            capture_output=True, text=True, check=True,
        )
    return {name: bool(bold) for name, bold in json.loads(answer.stdout).items()}


def readSystemRows() -> tuple[list[FontRow], list[str]]:
    """Return a row for every font macOS installs, in the order the catalog keeps.

    Each font's bold trait is macOS's, and a font macOS will not resolve by name keeps
    its file's bit. Also returns each static font whose bit disagrees with macOS.
    """
    fonts = [
        (font, path)
        for path in sorted(systemFonts.rglob("*"))
        if path.suffix.lower() in fontSuffixes
        for font in readFileFonts(path, TypefaceSource.CATALOG)
    ]
    traits = readMacBoldTraits([font.postScriptName for font, _ in fonts])
    disagreeing = sorted(
        font.postScriptName for font, _ in fonts
        if font.bold is not None and font.postScriptName in traits
        and traits[font.postScriptName] != font.bold
    )
    rows = [
        (
            font.postScriptName, font.typeface, font.name, font.weight,
            font.slant.value, path.relative_to(systemFonts).as_posix(),
            traits.get(font.postScriptName, bool(font.bold)),
        )
        for font, path in fonts
    ]
    ordered = sorted(rows, key=lambda row: (row[1].casefold(), row[3], row[4], row[0]))
    return ordered, disagreeing


def formatModule(rows: list[FontRow], macOS: str) -> str:
    """Return the module holding the catalog."""
    lines = [
        "#!/usr/bin/env python3",
        '"""\\',
        "Every font macOS installs, by typeface. Machine output, do not edit.",
        "",
        f"Written by tools/local/typefaces_extract.py from macOS {macOS}.",
        "A correction made here is destroyed by the next extraction; correct the",
        "extractor instead.",
        "",
        "Each row is a font's PostScript name, typeface, name, weight, slant, its",
        "file under /System/Library/Fonts, and whether macOS calls it bold.",
        "",
        f"{len(rows)} fonts.",
        '"""',
        "",
        "fonts: tuple[tuple[str, str, str, int, str, str, bool], ...] = (",
        *(f"    {row!r}," for row in rows),
        ")",
    ]
    return "\n".join(lines) + "\n"


def readCommitted(path: Path) -> list[FontRow] | None:
    """Return the committed catalog's rows, or None when there is none yet."""
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("committedTypefaces", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.fonts)
