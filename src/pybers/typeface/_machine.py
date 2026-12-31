# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The font files the machine running pybers offers, found as its system finds them.

A Mac's are the ones CoreText offers, which is what Numbers offers: a folder scan on
24 November 2026 missed 284 fonts a font manager had activated and included 198 that
Font Book had turned off, and it never reaches Adobe Fonts or the fonts macOS
downloads on demand. CoreText is reached through `ctypes`, so no dependency is added.
Elsewhere the files are those in the system's own font folders.

Private. Part of the font feature's read half.
"""

import ctypes
import functools
import os
import platform
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pybers.errors import PybersError, composeFault
from pybers.typeface.fonts import fontSuffixes

coreFoundationPath: str = (
    "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
)
coreTextPath: str = "/System/Library/Frameworks/CoreText.framework/CoreText"
# A file path longer than this is not one macOS creates.
pathBufferSize: int = 4096
utf8Encoding: int = 0x08000100
# CoreText's bits for a font it calls italic and one it calls bold.
italicTrait, boldTrait = 1 << 0, 1 << 1


class FontMachineError(PybersError, RuntimeError):
    """CoreText answered in a way pybers did not expect."""


@functools.cache
def openMacLibraries() -> tuple[ctypes.CDLL, ctypes.CDLL]:
    """Return CoreFoundation and CoreText, each function pybers calls declared.

    `ctypes` cannot read a function's result and argument types itself.
    """
    pointer = ctypes.c_void_p
    coreFoundation = ctypes.CDLL(coreFoundationPath)
    coreText = ctypes.CDLL(coreTextPath)
    signatures: tuple[tuple[Any, Any, list[Any]], ...] = (
        (coreText.CTFontCollectionCreateFromAvailableFonts, pointer, [pointer]),
        (coreText.CTFontCollectionCreateMatchingFontDescriptors, pointer, [pointer]),
        (coreText.CTFontDescriptorCopyAttribute, pointer, [pointer, pointer]),
        (coreText.CTFontCreateWithName, pointer, [pointer, ctypes.c_double, pointer]),
        (coreText.CTFontGetSymbolicTraits, ctypes.c_uint32, [pointer]),
        (coreText.CTFontCreateCopyWithSymbolicTraits, pointer,
         [pointer, ctypes.c_double, pointer, ctypes.c_uint32, ctypes.c_uint32]),
        (coreText.CTFontCopyPostScriptName, pointer, [pointer]),
        (coreFoundation.CFArrayGetCount, ctypes.c_long, [pointer]),
        (coreFoundation.CFArrayGetValueAtIndex, pointer, [pointer, ctypes.c_long]),
        (coreFoundation.CFURLGetFileSystemRepresentation, ctypes.c_bool,
         [pointer, ctypes.c_bool, ctypes.c_char_p, ctypes.c_long]),
        (coreFoundation.CFStringCreateWithCString, pointer,
         [pointer, ctypes.c_char_p, ctypes.c_uint32]),
        (coreFoundation.CFStringGetCString, ctypes.c_bool,
         [pointer, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]),
        (coreFoundation.CFRelease, None, [pointer]),
    )
    for function, result, arguments in signatures:
        function.restype, function.argtypes = result, arguments
    return coreFoundation, coreText


def findMacTraitFont(
    postScriptName: str, bold: bool | None, slanted: bool | None
) -> str | None:
    """Return the font macOS draws in place of one, by its PostScript name.

    Numbers draws the same one: only a trait that differs from the font's own is
    changed, None leaving it, and a font macOS offers no other for draws itself
    (148b). None is returned for a font this Mac does not hold.
    """
    coreFoundation, coreText = openMacLibraries()

    def readName(font: int) -> str:
        name = coreText.CTFontCopyPostScriptName(font)
        buffer = ctypes.create_string_buffer(pathBufferSize)
        coreFoundation.CFStringGetCString(name, buffer, pathBufferSize, utf8Encoding)
        coreFoundation.CFRelease(name)
        return buffer.value.decode()

    asked = coreFoundation.CFStringCreateWithCString(
        None, postScriptName.encode(), utf8Encoding
    )
    font = coreText.CTFontCreateWithName(asked, 0.0, None)
    coreFoundation.CFRelease(asked)
    try:
        # macOS answers a name it does not know with a font of its own choice.
        if readName(font) != postScriptName:
            return None
        own, changed, wanted = coreText.CTFontGetSymbolicTraits(font), 0, 0
        for trait, stated in ((boldTrait, bold), (italicTrait, slanted)):
            if stated is not None and stated != bool(own & trait):
                changed |= trait
                wanted |= trait if stated else 0
        drawn = coreText.CTFontCreateCopyWithSymbolicTraits(
            font, 0.0, None, wanted, changed
        ) if changed else None
        if not drawn:
            return postScriptName
        try:
            return readName(drawn)
        finally:
            coreFoundation.CFRelease(drawn)
    finally:
        coreFoundation.CFRelease(font)


def findMacFontFiles() -> tuple[Path, ...]:
    """Return every font file CoreText offers, in its order, each once."""
    coreFoundation, coreText = openMacLibraries()
    urlKey = ctypes.c_void_p.in_dll(coreText, "kCTFontURLAttribute")
    collection = coreText.CTFontCollectionCreateFromAvailableFonts(None)
    if not collection:
        raise FontMachineError(composeFault(
            "CoreText", "returned no collection of the available fonts"
        ))
    found: dict[Path, None] = {}
    buffer = ctypes.create_string_buffer(pathBufferSize)
    descriptors = coreText.CTFontCollectionCreateMatchingFontDescriptors(collection)
    try:
        count = coreFoundation.CFArrayGetCount(descriptors) if descriptors else 0
        for index in range(count):
            descriptor = coreFoundation.CFArrayGetValueAtIndex(descriptors, index)
            url = coreText.CTFontDescriptorCopyAttribute(descriptor, urlKey)
            if not url:
                continue
            if coreFoundation.CFURLGetFileSystemRepresentation(
                url, True, buffer, pathBufferSize
            ):
                found[Path(os.fsdecode(buffer.value))] = None
            coreFoundation.CFRelease(url)
    finally:
        if descriptors:
            coreFoundation.CFRelease(descriptors)
        coreFoundation.CFRelease(collection)
    return tuple(found)


def listSystemFontFolders(system: str) -> tuple[Path, ...]:
    """Return the folders Linux or Windows installs fonts in, the user's last."""
    home = Path.home()
    if system == "Windows":
        windows = Path(os.environ.get("WINDIR", "C:/Windows"))
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        return windows / "Fonts", local / "Microsoft" / "Windows" / "Fonts"
    dataHome = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
    return (
        Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
        dataHome / "fonts", home / ".fonts",
    )


def findFolderFontFiles(folders: Iterable[Path]) -> tuple[Path, ...]:
    """Return every font file beneath the folders, each once, sorted within a folder."""
    found: dict[Path, None] = {}
    for folder in folders:
        if folder.is_dir():
            for path in sorted(folder.rglob("*")):
                if path.suffix.lower() in fontSuffixes and path.is_file():
                    found[path] = None
    return tuple(found)


def findMachineTraitFont(
    postScriptName: str, bold: bool | None, slanted: bool | None
) -> str | None:
    """Return the font this machine draws given traits in, None where it cannot say."""
    if platform.system() != "Darwin":
        return None
    return findMacTraitFont(postScriptName, bold, slanted)


def findMachineFontFiles() -> tuple[Path, ...]:
    """Return the font files the machine running pybers offers."""
    system = platform.system()
    if system == "Darwin":
        return findMacFontFiles()
    return findFolderFontFiles(listSystemFontFolders(system))


__all__ = [
    "FontMachineError", "findFolderFontFiles", "findMacFontFiles", "findMacTraitFont",
    "findMachineFontFiles", "findMachineTraitFont", "listSystemFontFolders",
]
