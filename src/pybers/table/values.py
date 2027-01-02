# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""What a cell may hold, never a `float`, and how a value given becomes one it holds."""

import datetime
from decimal import Context, Decimal

from pybers.addressing.reference import CellAddress
from pybers.currency import CurrencyAmount, CurrencyError, findCurrency
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.timezone import machineTimeZone, toWallClockTime

# IEEE-754 decimal128, which is exactly what Numbers stores a numeric cell as: 34
# significant digits with this exponent range. Declared here so that any arithmetic a
# caller performs through this library rounds the way Numbers itself rounds, rather
# than the way Python's 28-digit default happens to.
decimal128Context: Context = Context(prec=34, Emax=6144, Emin=-6143)

# What a cell may hold. Deliberately not `float` anywhere.
#
# Decimal is not a compromise here, it is the matching type. Verified 2026-08-17:
# Decimal("0.1") + Decimal("0.2") == Decimal("0.3") is True, and 1.1 * 1.1 is exactly
# 1.21, where float64 gets both wrong. Division still rounds (1/3 * 3 is 0.999...9)
# but that is inherent to decimal arithmetic and Numbers, using the same decimal128,
# behaves identically. Matching its rounding is the point.
#
# Scaled integers, the fixed-point trick from finance software, were considered and
# rejected: that works because money has a fixed scale, whereas a spreadsheet cell
# ranges from 1e-300 to 1e300. It would also mean converting between two number systems
# on every read and write, which reintroduces exactly the error being avoided.
#
# THE FAILURE THIS PREVENTS, and the reason to build values from strings:
# Decimal(0.1) carries the float's binary error straight in, yielding
# 0.1000000000000000055511151231257827...
# Decimal("0.1") does not. Never construct a cell value from a float.
CellValue = (
    Decimal
    | CurrencyAmount
    | str
    | bool
    | datetime.datetime
    | datetime.timedelta
    | None
)


def toCellValue(
    value: object, address: CellAddress, zone: datetime.tzinfo = machineTimeZone
) -> CellValue:
    """Return a value as a cell holds it: an `int` exact, a date as wall-clock time.

    A `date` is midnight and an aware `datetime` is converted to `zone`, since a
    cell stores wall-clock time alone. A `float` is rejected.
    """
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        raise WriteError(composeRejection(
            f"The float {value!r} given for {address}", "carries binary rounding "
            "error", f"Give Decimal({str(value)!r}) instead", nothingWritten,
        ))
    if isinstance(value, datetime.datetime):
        return toWallClockTime(value, zone)
    if isinstance(value, datetime.date):
        return datetime.datetime.combine(value, datetime.time())
    if isinstance(value, Decimal):
        # Local, so importing the model never loads the persistence layer.
        from pybers._persistence.decimal128 import Decimal128, Decimal128Error

        try:
            Decimal128(value)
        except Decimal128Error as exc:
            raise WriteError(composeRejection(
                str(address), f"cannot hold {value}, since Numbers stores a finite "
                "number of at most 34 significant digits", notDone=nothingWritten,
            )) from exc
        return value
    if isinstance(value, CurrencyAmount):
        try:
            findCurrency(value.currency)
        except CurrencyError as exc:
            raise WriteError(composeRejection(
                str(address), f"cannot hold {value}, since {value.currency!r} is not "
                "a currency Numbers offers", notDone=nothingWritten,
            )) from exc
        toCellValue(value.amount, address, zone)
        return value
    if isinstance(value, str | datetime.timedelta):
        return value
    raise WriteError(composeRejection(
        str(address), f"cannot hold a {type(value).__name__}", "Give a Decimal, a "
        "CurrencyAmount, an int, a str, a bool, a datetime, a date, a timedelta or "
        "None", nothingWritten,
    ))


def findWrittenValue(
    value: object, address: CellAddress, zone: datetime.tzinfo, current: CellValue
) -> CellValue:
    """Return the value a write leaves in a cell holding `current`.

    A number typed into a currency cell keeps its currency, as Numbers does.
    """
    written = toCellValue(value, address, zone)
    if isinstance(written, Decimal) and isinstance(current, CurrencyAmount):
        return CurrencyAmount(written, current.currency)
    return written


__all__ = ["CellValue", "decimal128Context", "findWrittenValue", "toCellValue"]
