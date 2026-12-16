# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A document's language and region: the regions pybers offers, and a change's effect.

A region is offered when the locale table holds its formatting symbols, read from
macOS's own ICU by `tools/local/locales_extract.py`, so a region pybers offers is one
it can write as Numbers writes it. See findings-12-language-and-region.md.
"""

import os
from dataclasses import dataclass

from pybers._generated.locales import locales as localeTable
from pybers.errors import PybersError, composeChoiceRejection, nothingWritten

locales: tuple[str, ...] = tuple(sorted(localeTable))


class LocaleError(PybersError, ValueError):
    """A language and region pybers does not offer."""


@dataclass(frozen=True, slots=True)
class LocaleChange:
    """A region change's effect on a document."""

    localeBefore: str | None
    localeAfter: str

    @property
    def changed(self) -> bool:
        """Report whether the document's region changes."""
        return self.localeBefore != self.localeAfter


# The region of a machine whose environment states none, such as a server set to `C`.
fallbackLocale: str = "en_US"


def findLocaleSymbols(identifier: object) -> frozendict[str, object]:
    """Return a region's formatting symbols, rejecting one pybers does not offer."""
    if not isinstance(identifier, str) or identifier not in localeTable:
        # A region sharing the language asked for is the likeliest one meant.
        language = f"{str(identifier).partition('_')[0]}_"
        candidates = [each for each in locales if each.startswith(language)] or locales
        raise composeChoiceRejection(
            LocaleError, identifier, "a region pybers offers", candidates,
            nothingWritten,
        )
    symbols: frozendict[str, object] = localeTable[identifier]
    return symbols


def findMachineLocale() -> str:
    """Return the region this machine's environment states, or `en_US` for none.

    Read from `LC_ALL`, `LC_NUMERIC` and `LANG` in turn, as POSIX orders them.
    """
    stated = next((
        value for name in ("LC_ALL", "LC_NUMERIC", "LANG")
        if (value := os.environ.get(name))
    ), "")
    region = stated.partition(".")[0].partition("@")[0]
    return region if region in localeTable else fallbackLocale


__all__ = [
    "LocaleChange", "LocaleError", "findLocaleSymbols", "findMachineLocale", "locales",
]
