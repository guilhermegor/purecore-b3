"""The term left to a maturity on each day of the closeout.

Day ``t`` of the scenarios is the ``t``-th trading session after the calculation date, while a
rate counts business days, and some business days have no session.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.1, p. 253,
   and section 7.6.8, p. 341-342.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253

   Neither names a calendar: counting sessions is a reading, see ``docs/decisions.md``.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import date, datetime

from purecore_b3._internal.utils.dates import (
    FIRST_YEAR,
    LAST_YEAR,
    list_rate_days,
    list_sessions,
)
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, validate_fields


_INT_FEWEST_SESSIONS_A_YEAR = 240
_STR_OUTSIDE = f"the calendars cover {FIRST_YEAR} to {LAST_YEAR}"


@dataclass(frozen=True)
class CloseoutTerms(metaclass=TypeChecker):
    """What is left to a maturity on each day of the closeout.

    Every field has one value per column of :class:`~purecore_b3.Scenarios`: position 0 is the
    calculation date and position ``t`` is D+t. From the maturity on, the terms are zero.

    Attributes
    ----------
    dates : tuple[date, ...]
        The calculation date and then each trading session of the closeout.
    trading_sessions : tuple[int, ...]
        Sessions of B3 left, B3's ``WRKG_DAYS``. Its first value is the ``days_to_maturity`` of
        :class:`~purecore_b3.Future`.
    rate_business_days : tuple[int, ...]
        Business days a rate counts, B3's ``WDRWL_DAYS``: the term of a curve on a 252 basis.
    calendar_days : tuple[int, ...]
        Calendar days left: the term of a curve on a 360 basis.
    """

    dates: tuple[date, ...]
    trading_sessions: tuple[int, ...]
    rate_business_days: tuple[int, ...]
    calendar_days: tuple[int, ...]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)


@type_checker
def count_closeout_terms(session_date: date, *, maturity: date, last_day: int) -> CloseoutTerms:
    """Count the terms left to a maturity, today and on each day of the closeout.

    A term counts the days after a date, up to and including the maturity.

    Parameters
    ----------
    session_date : date
        The calculation date, a day with a trading session.
    maturity : date
        Maturity of the contract, a business day of the rate. It may have no trading session.
    last_day : int
        Last day of the closeout, B3's ``T``: :attr:`~purecore_b3.Scenarios.horizon`.

    Returns
    -------
    CloseoutTerms
        The dates and the terms, for today and D+1 to D+``last_day``.

        A contract that matures inside the closeout has terms of 0 from then on, and
        :func:`~purecore_b3.curves.interpolate_curve` refuses a term of 0: interpolate the
        columns before the maturity and use a rate or carry factor of 1 after them. A position
        whose closeout runs past its maturity is refused by
        :func:`~purecore_b3.core0.calculate_risk` anyway.

    Raises
    ------
    TypeError
        If a date comes with a time.
    ValueError
        If the calculation date has no session, the maturity is not a business day of the rate or
        is before the calculation date, ``last_day`` is not positive, or a date falls outside the
        years of the calendars.
    """
    last_day = int(last_day)
    _check_inputs(session_date, maturity=maturity, last_day=last_day)
    int_last_year = min(
        max(maturity.year, session_date.year + 1 + last_day // _INT_FEWEST_SESSIONS_A_YEAR),
        LAST_YEAR,
    )
    tuple_sessions = list_sessions(session_date.year, int_last_year=int_last_year)
    tuple_dates = _closeout_dates(session_date, tuple_sessions=tuple_sessions, last_day=last_day)
    tuple_rate_days = list_rate_days(session_date.year, int_last_year=int_last_year)
    require(
        _is_listed(maturity, tuple_days=tuple_rate_days),
        message=f"{maturity}: the maturity is not a business day of the rate",
    )
    return CloseoutTerms(
        dates=tuple_dates,
        trading_sessions=_count_days(tuple_dates, tuple_days=tuple_sessions, maturity=maturity),
        rate_business_days=_count_days(tuple_dates, tuple_days=tuple_rate_days, maturity=maturity),
        calendar_days=tuple(max((maturity - date_day).days, 0) for date_day in tuple_dates),
    )


@type_checker
def _check_inputs(session_date: date, *, maturity: date, last_day: int) -> None:
    """Refuse dates with a time, out of order or outside the calendars.

    Parameters
    ----------
    session_date : date
        The calculation date.
    maturity : date
        Maturity of the contract.
    last_day : int
        Last day of the closeout.

    Raises
    ------
    TypeError
        If a date comes with a time.
    """
    if isinstance(session_date, datetime) or isinstance(maturity, datetime):
        raise TypeError("give each date without a time: a datetime.date")
    require(session_date.year >= FIRST_YEAR and maturity.year <= LAST_YEAR, message=_STR_OUTSIDE)
    require(maturity >= session_date, message="the maturity is before the calculation date")
    require(last_day > 0, message="last_day must be positive")


@type_checker
def _is_listed(date_day: date, *, tuple_days: tuple[date, ...]) -> bool:
    """Return whether a date is one of the days of a calendar.

    Parameters
    ----------
    date_day : date
        The date.
    tuple_days : tuple[date, ...]
        Working days covering the year of the date, in order.

    Returns
    -------
    bool
        Whether it is there.
    """
    int_day = bisect_left(tuple_days, date_day)
    return date_day in tuple_days[int_day : int_day + 1]


@type_checker
def _closeout_dates(
    session_date: date, *, tuple_sessions: tuple[date, ...], last_day: int
) -> tuple[date, ...]:
    """Return the calculation date and the sessions of the closeout.

    Parameters
    ----------
    session_date : date
        The calculation date.
    tuple_sessions : tuple[date, ...]
        Sessions from the year of the calculation date on.
    last_day : int
        Last day of the closeout.

    Returns
    -------
    tuple[date, ...]
        ``last_day + 1`` dates.
    """
    require(
        _is_listed(session_date, tuple_days=tuple_sessions),
        message=f"{session_date}: there is no trading session on the calculation date",
    )
    int_today = bisect_left(tuple_sessions, session_date)
    tuple_dates = tuple_sessions[int_today : int_today + last_day + 1]
    require(len(tuple_dates) == last_day + 1, message=_STR_OUTSIDE)
    return tuple_dates


@type_checker
def _count_days(
    tuple_dates: tuple[date, ...], *, tuple_days: tuple[date, ...], maturity: date
) -> tuple[int, ...]:
    """Count the days of one calendar after each date, up to the maturity.

    Parameters
    ----------
    tuple_dates : tuple[date, ...]
        The dates to count from.
    tuple_days : tuple[date, ...]
        The working days of the calendar, in order.
    maturity : date
        Maturity of the contract.

    Returns
    -------
    tuple[int, ...]
        One count per date, zero from the maturity on.
    """
    int_end = bisect_right(tuple_days, maturity)
    return tuple(max(int_end - bisect_right(tuple_days, date_day), 0) for date_day in tuple_dates)
