"""The one place that knows the calendar library, ``purecalendars``.

It brings ``pandas``, so ``import purecore_b3`` and ``purecore_b3.core0`` do not import this
module: only :mod:`purecore_b3.calendar` does.
"""

from __future__ import annotations

from datetime import date
from functools import cache, lru_cache
from itertools import chain

from purecalendars.br.anbima import DatesBRAnbima
from purecalendars.br.b3 import DatesBRB3

from purecore_b3._internal.utils.typing import type_checker


FIRST_YEAR = 2001
LAST_YEAR = 2099


@type_checker
def list_sessions(int_first_year: int, *, int_last_year: int) -> tuple[date, ...]:
    """Return the days on which B3 has a trading session.

    Parameters
    ----------
    int_first_year : int
        First year, from :data:`FIRST_YEAR`.
    int_last_year : int
        Last year, to :data:`LAST_YEAR`.

    Returns
    -------
    tuple[date, ...]
        The days, in order.
    """
    return _join_years("b3", int_first_year=int_first_year, int_last_year=int_last_year)


@type_checker
def list_rate_days(int_first_year: int, *, int_last_year: int) -> tuple[date, ...]:
    """Return the business days a Brazilian interest rate counts, ANBIMA's.

    Parameters
    ----------
    int_first_year : int
        First year, from :data:`FIRST_YEAR`.
    int_last_year : int
        Last year, to :data:`LAST_YEAR`.

    Returns
    -------
    tuple[date, ...]
        The days, in order.
    """
    return _join_years("anbima", int_first_year=int_first_year, int_last_year=int_last_year)


@lru_cache(maxsize=128)
@type_checker
def _join_years(str_calendar: str, *, int_first_year: int, int_last_year: int) -> tuple[date, ...]:
    """Return the working days of one calendar over some years.

    Parameters
    ----------
    str_calendar : str
        ``"b3"`` or ``"anbima"``.
    int_first_year : int
        First year.
    int_last_year : int
        Last year.

    Returns
    -------
    tuple[date, ...]
        The days, in order.
    """
    return tuple(
        chain.from_iterable(
            _list_year(str_calendar, int_year=int_year)
            for int_year in range(int_first_year, int_last_year + 1)
        )
    )


@cache
@type_checker
def _list_year(str_calendar: str, *, int_year: int) -> tuple[date, ...]:
    """Return the working days of one calendar in one year.

    The library walks day by day, so each year is asked for once.

    Parameters
    ----------
    str_calendar : str
        ``"b3"`` or ``"anbima"``.
    int_year : int
        The year.

    Returns
    -------
    tuple[date, ...]
        The days, in order.
    """
    cls_calendar = {"b3": DatesBRB3, "anbima": DatesBRAnbima}[str_calendar](
        int_year_start=int_year, int_year_end=int_year
    )
    return tuple(
        sorted(cls_calendar.working_days_range(date(int_year, 1, 1), date(int_year, 12, 31)))
    )
