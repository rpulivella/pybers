#!/usr/bin/env python3
"""\
Remove a named style, pointing each of its dependents at a replacement.

When a person deletes a style in use, Numbers asks for a replacement. Every reference
to the deleted style then points at the replacement, and a variation of it keeps
exactly its own overrides. Numbers removes the style's archive, stylesheet key and menu
entry, and leaves its identifier in the stylesheet's `styles` list (105e to 105i,
findings-06-styles.md).

Private. The archive half of the style feature, used by a save.

UPDATES
2026-12-01  The walk finding dependents moved to `_dependents`, for PYB-268.
2026-11-30  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/30"



from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSSArchives_pb2 as tss
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.metadata import PackageRegistry
from pybers._persistence.types import archiveTypes, readArchiveTypeId
from pybers.errors import WriteError, composeFault, composeRefusal, nothingWritten
from pybers.style._dependents import findHolders, iterateReferences


def formatStylePlace(index: ArchiveIndex, target: int) -> str:
    """Return a style as a refusal's place, `The paragraph style 'Body'`."""
    paragraph = archiveTypes[readArchiveTypeId(index.byIdentifier[target])] is (
        tswp.ParagraphStyleArchive
    )
    if paragraph:
        name = index.identifierResolve(target, tswp.ParagraphStyleArchive).super.name
        return f"The paragraph style {name!r}"
    name = index.identifierResolve(target, tswp.CharacterStyleArchive).super.name
    return f"The character style {name!r}"


def removeStyle(
    index: ArchiveIndex, registry: PackageRegistry, target: int,
    replacement: int | None,
) -> None:
    """Remove a style, pointing every reference to it at `replacement`.

    Its archive, stylesheet key and menu entries are removed. Its identifier stays
    in the stylesheet's `styles` list, where Numbers also leaves it (105e).
    """
    root = findRoot(index)
    stylesheetId = int(root.stylesheet.identifier)
    holders, unreadable = findHolders(index, target)
    if unreadable:
        raise WriteError(composeRefusal(
            formatStylePlace(index, target), "is used by a part pybers cannot read, "
            "so its replacement cannot be written there", notDone=nothingWritten,
        ))
    for identifier, holder in holders.items():
        if identifier == stylesheetId:
            continue
        if isinstance(holder, tn.ThemeArchive):
            # The menus drop the style, and every other theme reference is swapped.
            presets = holder.super.Extensions[tswp.ThemePresetsArchive.extension]
            for listed in (
                presets.paragraph_style_presets, presets.character_style_presets
            ):
                kept = [each.identifier for each in listed if each.identifier != target]
                del listed[:]
                listed.extend(tsp.Reference(identifier=each) for each in kept)
        elif replacement is None:
            raise WriteError(composeFault(
                formatStylePlace(index, target), "is still used after the check that "
                "refuses a style in use with no replacement", nothingWritten,
            ))
        for reference in iterateReferences(holder):
            if reference.identifier == target and replacement is not None:
                reference.identifier = replacement
    stylesheet = index.resolve(root.stylesheet, tss.StylesheetArchive)
    for position in reversed(range(len(stylesheet.identifier_to_style_map))):
        if stylesheet.identifier_to_style_map[position].style.identifier == target:
            del stylesheet.identifier_to_style_map[position]
    for entry in stylesheet.parent_to_children_style_map:
        children = [
            each.identifier for each in entry.children if each.identifier != target
        ]
        if entry.parent.identifier == target and replacement is not None:
            entry.parent.identifier = replacement
        del entry.children[:]
        entry.children.extend(tsp.Reference(identifier=each) for each in children)
    # Removed first, so reconciling each holder drops its declared reference.
    registry.archiveRemove(target)
    for identifier, holder in {**holders, stylesheetId: stylesheet}.items():
        registry.archiveReplace(
            identifier, holder, registry.referencesReconcile(identifier, holder)
        )


__all__ = ["removeStyle"]
