"""What goes into a margin calculation and what comes out of it.

The fields of :class:`Future` follow the parameters B3 publishes for each instrument group, so a
caller can fill them from B3's daily files.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.1, p. 253
   (closeout parameters) and section 7.5.1, p. 333-337 (scenarios).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253

.. [2] B3, the same manual, section 7.6.5.1, p. 339-340 (liquidity resource), and 7.7.2,
   p. 347-348 (balance).

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from math import inf
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.levels import check_envelopes, copy_levels
from purecore_b3._internal.utils.typing import TypeChecker, type_checker, validate_type
from purecore_b3._internal.validation import (
    copy_risk_factor,
    require,
    require_amount,
    store_fields,
    validate_fields,
)


@dataclass(frozen=True)
class AccrualStarted(metaclass=TypeChecker):
    """A swap future of risk formula ``13`` or ``18`` already accruing, B3's ``T0 < 0``."""


_FLOAT_LOWEST_FACTOR = 0.5


@dataclass(frozen=True, kw_only=True)
class AccrualPending(metaclass=TypeChecker):
    """A swap future of risk formula ``18`` not yet accruing, B3's ``T0 >= 0``.

    Attributes
    ----------
    auction_factor : Decimal
        B3's ``c_start``: the coupon traded at the auction, as the factor for the term from the
        start of accrual to maturity, such as ``1.05``. At ``0.5`` or below it is
        refused as a rate.
    sessions_to_start : int
        B3 trading sessions until accrual starts, counted like the days of the scenarios. It is
        not ``T0``, which counts business days.
    """

    auction_factor: Decimal
    sessions_to_start: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a factor that is not positive."""
        validate_fields(self)
        store_fields(self, dict_values={"sessions_to_start": int(self.sessions_to_start)})
        require(
            self.auction_factor.is_finite()
            and _FLOAT_LOWEST_FACTOR < float(self.auction_factor) < inf,
            message="auction_factor must be a factor, such as 1.05, and not a rate",
        )
        require(self.sessions_to_start >= 0, message="sessions_to_start cannot be negative")


@type_checker
def _copy_int(value: int) -> int:
    """Return one element of a collection as a plain integer, refusing a float.

    The check of a whole collection only looks at some of its elements.

    Parameters
    ----------
    value : int
        The element, a Python or NumPy integer.

    Returns
    -------
    int
        The same number.
    """
    return int(value)


@type_checker
def _copy_day(int_day: int | None) -> int | None:
    """Return an optional day as a plain integer.

    Parameters
    ----------
    int_day : int | None
        The day.

    Returns
    -------
    int | None
        The same day.
    """
    return None if int_day is None else int(int_day)


@dataclass(frozen=True, kw_only=True)
class Future(metaclass=TypeChecker):
    """A listed futures contract, with the parameters B3 publishes for it.

    Attributes
    ----------
    symbol : str
        Trading code, such as ``DOLG27``.
    formula_id : int
        B3's risk formula: ``1`` to ``12``, ``15`` to ``17`` or ``20`` to ``22``.
    risk_factors : Mapping[int, str]
        The scenario of each term of the formula, by B3's qualifier. What a qualifier holds
        changes with the formula: ``0`` is the underlying price in most, and the coupon factor
        in 7, 9 and 17. ``docs/api/portfolio.md`` has one row per formula. Rates and carry are
        factors for the contract's remaining term, such as ``1.0133``.
    multiplier : Decimal
        Contract multiplier, the ``M`` of the formula.
    trading_unit : Decimal
        Trading unit or notional, the ``N`` of the formula; ``1`` when the formula has none.
    daily_liquidity_limit : Decimal
        Most contracts B3 assumes it can close in one day.
    minimum_closeout_day : int
        First day of the closeout on which the contract can be traded.
    days_to_maturity : int
        Trading sessions of B3 from today until the contract matures, B3's ``WRKG_DAYS``: not
        the business days of a rate. :func:`~purecore_b3.calendar.count_closeout_terms` gives it
        as ``trading_sessions[0]``. A reading no document states, see ``docs/decisions.md``.
    near_maturity_days : int
        A contract this many sessions from maturity, or fewer, is also left out in a second
        calculation. The same scale as ``days_to_maturity``. Which calendar B3 uses here is not
        known: sessions can put more contracts near maturity than business days would, which can
        raise or lower the margin, see ``docs/decisions.md``.
    optimized_closeout : bool
        Whether B3's parameter table puts the contract in a group with optimised closeout.
    closeout_group : str | None
        The group's principal risk factor (PFR), such as ``"USD"``: any label, the same for
        contracts of the same PFR. ``None`` when unknown, and then the contract is taken to
        be in any group. Only for a contract with ``optimized_closeout``.
    liquidity_transition_day : int | None
        Day of the closeout, D+t, from which ``daily_liquidity_limit`` no longer holds: the
        days to the first maturity minus B3's liquidity transition. ``1`` when it has already
        happened and the limit is not updated. ``None`` states that the limit holds on every
        day; it has no default, so that it is never forgotten.
    daily_liquidity_limit_after_transition : Decimal | None
        The limit from that day on. ``None`` when unknown, and then a closeout that reaches
        the day is refused.
    independent_factors : frozenset[int]
        Qualifiers of ``risk_factors`` whose factor B3 marks as independent: the rows of the
        session's ``MP`` file with ``INDICADOR_FPR_INDEPENDENTE_MODELO_GENERICO`` (ninth field)
        equal to ``1``. ``frozenset()`` states there is none; it has no default, so that it is
        never forgotten. A declared factor needs an entry in :attr:`Scenarios.envelopes`.
    independent_set : str | None
        Label of the independent set of factors the contract belongs to, the same for the
        contracts of one set: the eleventh field of ``MP`` where the tenth is ``2``. B3's layout
        does not describe these two fields. ``None`` states there is none; it has no default.
    start : AccrualStarted | AccrualPending | None
        Only for risk formulas ``13`` and ``18``: whether accrual has started. ``None`` says
        nothing, and those formulas are then not covered.
    """

    symbol: str
    formula_id: int
    risk_factors: Mapping[int, str]
    multiplier: Decimal
    trading_unit: Decimal
    daily_liquidity_limit: Decimal
    minimum_closeout_day: int
    days_to_maturity: int
    near_maturity_days: int
    optimized_closeout: bool
    liquidity_transition_day: int | None
    independent_factors: frozenset[int]
    independent_set: str | None
    closeout_group: str | None = None
    daily_liquidity_limit_after_transition: Decimal | None = None
    start: AccrualStarted | AccrualPending | None = None

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        validate_fields(self)
        store_fields(
            self,
            dict_values={
                "formula_id": int(self.formula_id),
                "risk_factors": MappingProxyType(
                    dict(
                        copy_risk_factor(int_qualifier, str_factor=str_factor)
                        for int_qualifier, str_factor in self.risk_factors.items()
                    )
                ),
                "minimum_closeout_day": int(self.minimum_closeout_day),
                "days_to_maturity": int(self.days_to_maturity),
                "near_maturity_days": int(self.near_maturity_days),
                "liquidity_transition_day": _copy_day(self.liquidity_transition_day),
                "independent_factors": frozenset(map(_copy_int, self.independent_factors)),
            },
        )
        _check_ranges(self)


_SET_ON_FUTURES = frozenset({62, 63, 65, 69})
_INT_DI_OPTION = 63


@type_checker
def _as_float(amount: Decimal) -> float:
    """Return an amount as a float, and a signalling NaN as NaN.

    Parameters
    ----------
    amount : Decimal
        A field of a contract.

    Returns
    -------
    float
        The same number. ``float`` alone raises on a signalling NaN, without naming the field.
    """
    return float("nan") if amount.is_snan() else float(amount)


@type_checker
def _check_ranges(cls_future: Future | Option) -> None:
    """Refuse a field of a future outside its range.

    Parameters
    ----------
    cls_future : Future | Option
        The contract, with its fields already stored.
    """
    dict_valid = {
        "multiplier must be positive and finite": 0 < _as_float(cls_future.multiplier) < inf,
        "trading_unit must be positive and finite": 0 < _as_float(cls_future.trading_unit) < inf,
        "daily_liquidity_limit must be zero or more, and finite": (
            _as_float(cls_future.daily_liquidity_limit) < inf
            and cls_future.daily_liquidity_limit >= 0
        ),
        "minimum_closeout_day must be positive": cls_future.minimum_closeout_day > 0,
        "days_to_maturity must be positive": cls_future.days_to_maturity > 0,
        "near_maturity_days cannot be negative": cls_future.near_maturity_days >= 0,
        "closeout_group cannot be blank": (
            cls_future.closeout_group is None or bool(cls_future.closeout_group.strip())
        ),
        "closeout_group cannot have surrounding spaces": (
            cls_future.closeout_group is None
            or cls_future.closeout_group == cls_future.closeout_group.strip()
        ),
        "closeout_group needs optimized_closeout": (
            cls_future.closeout_group is None or cls_future.optimized_closeout
        ),
        "liquidity_transition_day must be positive": (
            cls_future.liquidity_transition_day is None or cls_future.liquidity_transition_day > 0
        ),
        "daily_liquidity_limit_after_transition needs liquidity_transition_day": (
            cls_future.daily_liquidity_limit_after_transition is None
            or cls_future.liquidity_transition_day is not None
        ),
        "daily_liquidity_limit_after_transition must be zero or more, and finite": (
            0 <= _as_float(cls_future.daily_liquidity_limit_after_transition or Decimal(0)) < inf
            and (cls_future.daily_liquidity_limit_after_transition or 0) >= 0
        ),
        "independent_factors must be qualifiers of risk_factors": (
            cls_future.independent_factors <= set(cls_future.risk_factors)
        ),
        "independent_factors cannot share a factor with another qualifier": (
            len(
                {
                    (str_factor, int_qualifier in cls_future.independent_factors)
                    for int_qualifier, str_factor in cls_future.risk_factors.items()
                }
            )
            == len(set(cls_future.risk_factors.values()))
        ),
        "independent_set cannot have surrounding spaces": (
            cls_future.independent_set is None
            or cls_future.independent_set == cls_future.independent_set.strip()
        ),
        "independent_set cannot be blank": (
            cls_future.independent_set is None or bool(cls_future.independent_set.strip())
        ),
    }
    for str_message, bool_valid in dict_valid.items():
        require(bool_valid, message=f"{cls_future.symbol}: {str_message}")


@dataclass(frozen=True)
class Position(metaclass=TypeChecker):
    """Contracts held in one future.

    Attributes
    ----------
    future : Future
        The contract.
    quantity : int
        Contracts, positive when the holder gains with a higher settlement price and negative
        otherwise. For DI1 the settlement price is the unit price (PU), so a holder who gains
        with a higher *rate* has a negative quantity.
    """

    future: Future
    quantity: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a position with no contracts."""
        validate_fields(self)
        store_fields(self, dict_values={"quantity": int(self.quantity)})
        require(self.quantity != 0, message=f"{self.future.symbol}: quantity cannot be zero")

    @property
    def contract(self) -> Future:
        """The contract held, under the name options share.

        Returns
        -------
        Future
            :attr:`future`.
        """
        return self.future


@dataclass(frozen=True, kw_only=True)
class DiTerms(metaclass=TypeChecker):
    """What an option on a DI1 future needs about that future, and the calendar days.

    Every tuple has today and each day D+1 to D+T, as :attr:`Option.rate_business_days`.

    Attributes
    ----------
    underlying_rate_factor : str
        Name in :attr:`Scenarios.levels` of the interest rate factor for the term of the
        underlying future, such as ``1.14``.
    underlying_rate_business_days : tuple[int, ...]
        Business days a rate counts, left to the maturity of the underlying future.
    calendar_days : tuple[int, ...]
        Calendar days left to the maturity of the option.
    underlying_calendar_days : tuple[int, ...]
        Calendar days left to the maturity of the underlying future.
    """

    underlying_rate_factor: str
    underlying_rate_business_days: tuple[int, ...]
    calendar_days: tuple[int, ...]
    underlying_calendar_days: tuple[int, ...]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)
        store_fields(
            self,
            dict_values={
                str_name: tuple(map(_copy_int, getattr(self, str_name)))
                for str_name in (
                    "underlying_rate_business_days",
                    "calendar_days",
                    "underlying_calendar_days",
                )
            },
        )


@dataclass(frozen=True, kw_only=True)
class Option(metaclass=TypeChecker):
    """A listed option with a premium, and the parameters B3 publishes for it.

    Attributes
    ----------
    symbol : str
        Trading code, such as ``DOLG27C006500``.
    formula_id : int
        B3's risk formula: ``60``, ``61``, ``62``, ``63``, ``64``, ``65``, ``69`` or ``71``. Only
        bought options of ``63`` and ``69`` are covered in CORE0, and only bought options of
        ``71``, whose ``risk_factors`` has the qualifier ``1``.
    strike : Decimal
        Exercise price, on the scale of the underlying level times ``trading_unit``. In ``63``, the
        exercise rate as an annual fraction below 1: ``0.125`` for 12.5%.
    is_call : bool
        A call or a put. In ``63``, on the rate.
    risk_factors : Mapping[int, str]
        The scenario of each term, by B3's qualifier: ``0`` price of the underlying (of the
        underlying future in ``62``, ``65`` and ``69``), ``1`` interest rate factor and ``2``
        carry factor
        for the term left (``2`` only in ``60`` and ``64``), ``3`` reais per unit of the foreign
        currency (only ``69``), and ``4`` the volatility of this
        option, annual, as a fraction. Its matrix holds the volatility of this strike on each
        scenario and day.
    multiplier : Decimal
        Contract multiplier, the ``M`` of the formula.
    trading_unit : Decimal
        The ``N`` of formula ``60``, and the notional of the future in ``63``; ``1`` in the others.
    daily_liquidity_limit : Decimal
        Most contracts B3 assumes it can close in one day.
    minimum_closeout_day : int
        First day of the closeout on which the option can be traded.
    days_to_maturity : int
        Trading sessions of B3 from today to maturity, as in :attr:`Future.days_to_maturity`.
    near_maturity_days : int
        As in :attr:`Future.near_maturity_days`.
    rate_business_days : tuple[int, ...]
        Business days a rate counts, left on today and on each day D+1 to D+T: the field of the
        same name of :func:`~purecore_b3.calendar.count_closeout_terms`. It is the term of the
        premium.
    optimized_closeout : bool
        Whether B3's parameter table puts the option in a group with optimised closeout.
    liquidity_transition_day : int | None
        As in :attr:`Future.liquidity_transition_day`.
    independent_factors : frozenset[int]
        As in :attr:`Future.independent_factors`. An option with any is not covered.
    independent_set : str | None
        As in :attr:`Future.independent_set`. An option in a set is not covered.
    closeout_group : str | None
        As in :attr:`Future.closeout_group`.
    daily_liquidity_limit_after_transition : Decimal | None
        As in :attr:`Future.daily_liquidity_limit_after_transition`.
    underlying_traded_spot : bool | None
        Whether the underlying is a stock, a unit or an ETF share, traded in the spot equity
        market. Needed only by an option that matures up to its ``minimum_closeout_day``: its
        exercise is paid two days after the maturity, and that of the others one day after. An
        option of formula ``62``, ``63``, ``65`` or ``69`` is on a future: ``None`` is stored
        as ``False``, and ``True`` is refused.
    di_terms : DiTerms | None
        The underlying future of formula ``63``, and ``None`` in the others. There,
        ``risk_factors`` has the qualifiers ``1``, the rate factor for the term of the option,
        and ``4``.
    """

    symbol: str
    formula_id: int
    strike: Decimal
    is_call: bool
    risk_factors: Mapping[int, str]
    multiplier: Decimal
    trading_unit: Decimal
    daily_liquidity_limit: Decimal
    minimum_closeout_day: int
    days_to_maturity: int
    near_maturity_days: int
    rate_business_days: tuple[int, ...]
    optimized_closeout: bool
    liquidity_transition_day: int | None
    independent_factors: frozenset[int]
    independent_set: str | None
    closeout_group: str | None = None
    daily_liquidity_limit_after_transition: Decimal | None = None
    underlying_traded_spot: bool | None = None
    di_terms: DiTerms | None = None

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        validate_fields(self)
        store_fields(
            self,
            dict_values={
                "formula_id": int(self.formula_id),
                "risk_factors": MappingProxyType(
                    dict(
                        copy_risk_factor(int_qualifier, str_factor=str_factor)
                        for int_qualifier, str_factor in self.risk_factors.items()
                    )
                ),
                "minimum_closeout_day": int(self.minimum_closeout_day),
                "days_to_maturity": int(self.days_to_maturity),
                "near_maturity_days": int(self.near_maturity_days),
                "liquidity_transition_day": _copy_day(self.liquidity_transition_day),
                "independent_factors": frozenset(map(_copy_int, self.independent_factors)),
                "rate_business_days": tuple(map(_copy_int, self.rate_business_days)),
            },
        )
        _check_ranges(self)
        _check_option_ranges(self)


@type_checker
def _check_option_ranges(cls_option: Option) -> None:
    """Refuse a strike or a list of terms outside its range.

    Parameters
    ----------
    cls_option : Option
        The option, with its fields already stored.
    """
    require(
        0 <= _as_float(cls_option.strike) < inf,
        message=f"{cls_option.symbol}: strike must be zero or more, and finite",
    )
    tuple_days = cls_option.rate_business_days
    require(
        len(tuple_days) > 1
        and tuple_days[-1] >= 0
        and all(
            before >= after for before, after in zip(tuple_days, tuple_days[1:], strict=False)
        ),
        message=f"{cls_option.symbol}: rate_business_days counts down to zero, today first",
    )
    _check_maturity_day(cls_option)
    if cls_option.formula_id in _SET_ON_FUTURES:
        _set_on_future(cls_option)
    _check_di_terms(cls_option)


@type_checker
def _set_on_future(cls_option: Option) -> None:
    """Answer that the underlying of an option on a future is not traded in the spot market.

    Parameters
    ----------
    cls_option : Option
        An option of formula ``62``, ``63``, ``65`` or ``69``, with its fields already stored.
    """
    require(
        not cls_option.underlying_traded_spot,
        message=f"{cls_option.symbol}: formula {cls_option.formula_id} is an option on a future, "
        "so underlying_traded_spot cannot be True",
    )
    store_fields(cls_option, dict_values={"underlying_traded_spot": False})


@type_checker
def _check_di_terms(cls_option: Option) -> None:
    """Refuse an underlying future where none belongs, or a missing or wrong one.

    Parameters
    ----------
    cls_option : Option
        The option, with its fields already stored.
    """
    require(
        (cls_option.di_terms is not None) == (cls_option.formula_id == _INT_DI_OPTION),
        message=f"{cls_option.symbol}: di_terms goes with formula 63, and only with it",
    )
    if cls_option.di_terms is not None:
        _check_di_option(cls_option, cls_terms=cls_option.di_terms)


@type_checker
def _check_di_option(cls_option: Option, *, cls_terms: DiTerms) -> None:
    """Refuse an option on a DI1 future with a wrong strike, multiplier or days.

    Parameters
    ----------
    cls_option : Option
        The option, of formula ``63``.
    cls_terms : DiTerms
        Its underlying future.
    """
    require(
        float(cls_option.strike) < 1,
        message=f"{cls_option.symbol}: the strike of formula 63 is the exercise rate, a "
        "fraction below 1, such as 0.125 for 12.5%",
    )
    require(
        cls_option.multiplier == 1,
        message=f"{cls_option.symbol}: multiplier must be 1 in formula 63",
    )
    require(
        1 in cls_option.risk_factors,
        message=f"{cls_option.symbol}: formula 63 needs risk factor qualifier 1",
    )
    require(
        cls_terms.underlying_rate_factor != cls_option.risk_factors[1],
        message=f"{cls_option.symbol}: the option and its future need different rate factors",
    )
    _check_di_days(
        cls_option.symbol,
        tuple_option=cls_option.rate_business_days,
        tuple_future=cls_terms.underlying_rate_business_days,
        str_name="business days",
    )
    _check_di_days(
        cls_option.symbol,
        tuple_option=cls_terms.calendar_days,
        tuple_future=cls_terms.underlying_calendar_days,
        str_name="calendar days",
    )
    require(
        len(cls_terms.calendar_days) == len(cls_option.rate_business_days),
        message=f"{cls_option.symbol}: calendar_days needs today and every day of the scenarios",
    )
    require(
        all(
            before > after or before == 0
            for tuple_days in (cls_terms.calendar_days, cls_terms.underlying_calendar_days)
            for before, after in zip(tuple_days, tuple_days[1:], strict=False)
        ),
        message=f"{cls_option.symbol}: calendar days fall on every day until zero",
    )
    require(
        all(
            (business == 0) == (calendar == 0) and calendar >= business
            for business, calendar in zip(
                (*cls_option.rate_business_days, *cls_terms.underlying_rate_business_days),
                (*cls_terms.calendar_days, *cls_terms.underlying_calendar_days),
                strict=True,
            )
        ),
        message=f"{cls_option.symbol}: calendar days are at least the business days, and zero "
        "with them",
    )


@type_checker
def _counts_down(tuple_days: tuple[int, ...]) -> bool:
    """Return whether the days left never grow and never go below zero.

    Parameters
    ----------
    tuple_days : tuple[int, ...]
        Days left, today first.

    Returns
    -------
    bool
        Whether they count down.
    """
    return (
        len(tuple_days) > 0
        and tuple_days[-1] >= 0
        and all(before >= after for before, after in zip(tuple_days, tuple_days[1:], strict=False))
    )


@type_checker
def _check_di_days(
    str_symbol: str,
    *,
    tuple_option: tuple[int, ...],
    tuple_future: tuple[int, ...],
    str_name: str,
) -> None:
    """Refuse days of the option and of the future that do not count down together.

    Parameters
    ----------
    str_symbol : str
        The option.
    tuple_option : tuple[int, ...]
        Days left to the maturity of the option.
    tuple_future : tuple[int, ...]
        Days left to the maturity of the underlying future.
    str_name : str
        Which days, for the message.
    """
    require(
        len(tuple_future) == len(tuple_option)
        and _counts_down(tuple_option)
        and _counts_down(tuple_future),
        message=f"{str_symbol}: {str_name} of the option and of the future count down to zero, "
        "one per day",
    )
    int_end = next((day for day, left in enumerate(tuple_option) if left == 0), len(tuple_option))
    require(
        all(
            left > near
            for near, left in zip(
                tuple_option[: int_end + 1], tuple_future[: int_end + 1], strict=False
            )
        ),
        message=f"{str_symbol}: the underlying future must mature after the option, in {str_name}",
    )
    set_gaps = {
        tuple_future[day] - tuple_option[day] for day in range(min(int_end + 1, len(tuple_option)))
    }
    require(
        len(set_gaps) == 1,
        message=f"{str_symbol}: {str_name} of the option and of the future do not count down "
        "together",
    )


@type_checker
def _check_maturity_day(cls_option: Option) -> None:
    """Refuse terms that disagree with the days to maturity.

    Parameters
    ----------
    cls_option : Option
        The option, with its fields already stored.
    """
    tuple_days = cls_option.rate_business_days
    int_maturity = cls_option.days_to_maturity
    require(
        all(days > 0 for days in tuple_days[:int_maturity])
        and not any(tuple_days[int_maturity : int_maturity + 1]),
        message=f"{cls_option.symbol}: rate_business_days is positive before the maturity and "
        "zero on it",
    )


@dataclass(frozen=True)
class OptionPosition(metaclass=TypeChecker):
    """Contracts held in one option.

    Attributes
    ----------
    option : Option
        The option.
    quantity : int
        Contracts, positive when bought and negative when written.
    unpaid_premium : Decimal
        Reais still to pay for the premium of the position, in total, not per contract. Zero or
        more, and zero in a written position. It is paid on D+1. A reading of this package of B3's
        risk manual of 30/11/2026, section 7.4.1, p. 275, which does not name the premium: see
        ``docs/decisions.md``. Left at zero for an option bought today, the margin can be below
        B3's, with no error.
    """

    option: Option
    quantity: int
    unpaid_premium: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a position with no contracts."""
        validate_fields(self)
        store_fields(self, dict_values={"quantity": int(self.quantity)})
        require(self.quantity != 0, message=f"{self.option.symbol}: quantity cannot be zero")
        require_amount(self.unpaid_premium, name=f"{self.option.symbol}: unpaid_premium")
        require(
            self.quantity > 0 or self.unpaid_premium == 0,
            message=f"{self.option.symbol}: unpaid_premium is only of a bought position",
        )

    @property
    def contract(self) -> Option:
        """The contract held, under the name futures share.

        Returns
        -------
        Option
            :attr:`option`.
        """
        return self.option


@dataclass(frozen=True, kw_only=True)
class MinimumMargin(metaclass=TypeChecker):
    """What the minimum margin of written options needs about one underlying.

    Attributes
    ----------
    underlying : str
        Name in :attr:`Scenarios.levels` of the underlying's price, qualifier ``0`` of the options.
    envelope_down : Decimal
        Smallest return of the envelope scenarios, such as ``Decimal("-0.15")``.
    envelope_up : Decimal
        Largest return of the envelope scenarios.
    neutral_price : Decimal
        Price in CORE's neutral scenario, on the scale of the strikes.
    minimum_delta : Decimal
        B3's minimum delta parameter, from 0 to 1.
    """

    underlying: str
    envelope_down: Decimal
    envelope_up: Decimal
    neutral_price: Decimal
    minimum_delta: Decimal

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type; the ranges are checked when the rule runs."""
        validate_fields(self)


@dataclass(frozen=True, eq=False)
class Scenarios(metaclass=TypeChecker):
    """The path of every risk factor in every scenario.

    Attributes
    ----------
    levels : Mapping[str, NDArray[np.float64]]
        One matrix per risk factor, all with the same shape: a row per scenario and a column per
        day. Column 0 is today's level and column ``t`` is the level on D+t, also after a contract
        matures: a rate or carry factor is always positive. These are levels,
        not shocks. The same row is the same scenario in every matrix. Scenarios 9999 and 10000 of
        B3's files are the ends of the envelope, not scenarios: left in, they give a wrong margin.
        In the outright positions measured it stayed equal or went up, by up to 73%; with an
        independent set it can go down. The object keeps its own read-only copy.
    envelopes : Mapping[str, tuple[NDArray[np.float64], NDArray[np.float64]]]
        For each independent risk factor, by the name it has in ``levels``: the inferior and the
        superior envelope, each with one level per day from D+1. Every scenario of the factor
        has to lie between them. Only the factors some contract declares independent are used.
    """

    levels: Mapping[str, NDArray[np.float64]]
    envelopes: Mapping[str, tuple[NDArray[np.float64], NDArray[np.float64]]] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:
        """Refuse matrices of different shapes, empty, or with a missing value."""
        validate_fields(self)
        dict_copies = {
            str_name: copy_levels(arr_level, str_factor=str_name)
            for str_name, arr_level in self.levels.items()
        }
        dict_envelopes = {
            str_name: (
                copy_levels(arr_inferior, str_factor=str_name),
                copy_levels(arr_superior, str_factor=str_name),
            )
            for str_name, (arr_inferior, arr_superior) in self.envelopes.items()
        }
        store_fields(
            self,
            dict_values={
                "levels": MappingProxyType(dict_copies),
                "envelopes": MappingProxyType(dict_envelopes),
            },
        )
        require(len(self.levels) > 0, message="scenarios need at least one risk factor")
        set_shapes = {arr_level.shape for arr_level in self.levels.values()}
        require(len(set_shapes) == 1, message="every risk factor needs the same shape")
        tuple_shape = set_shapes.pop()
        require(
            len(tuple_shape) == 2 and tuple_shape[0] >= 1 and tuple_shape[1] >= 2,  # noqa: PLR2004
            message="each risk factor needs scenarios in rows, and today plus a day in columns",
        )
        for str_name, arr_level in self.levels.items():
            require(
                bool((abs(arr_level) < inf).all()),
                message=f"{str_name}: every level must be a finite number",
            )
        check_envelopes(
            dict(self.envelopes), int_horizon=self.horizon, dict_levels=dict(self.levels)
        )

    @property
    def horizon(self) -> int:
        """Number of days after today.

        Returns
        -------
        int
            The last day of the closeout, B3's ``T``.
        """
        return next(iter(self.levels.values())).shape[1] - 1


@dataclass(frozen=True)
class RiskResult(metaclass=TypeChecker):
    """Margin of a portfolio, in reais. Every amount is zero or positive.

    Amounts are truncated to cents, so the two losses can add up to one cent less than the risk or,
    at the edge of a cent, one more.

    Attributes
    ----------
    risk : Decimal
        Margin the portfolio needs before any collateral, B3's residual risk.
    permanent_loss : Decimal
        Part of the risk still lost when the closeout ends.
    transitory_loss : Decimal
        Part of the risk that is only a temporary need of cash during the closeout.
    worst_scenario : int
        Row of the summed cash flows that gives this risk, counted from 0, in the portfolio
        that :attr:`left_out` describes. Without independent factors or sets, it is the row of
        :attr:`Scenarios.levels` behind the margin. With them, that row alone does not rebuild
        the margin: an independent factor takes its envelope level in every row, and a set
        brings the flows of its own worst row, which is not reported. A portfolio made only of
        sets and independent factors loses the same in every row, and then the row is 0.
    left_out : tuple[str, ...]
        Contracts near maturity that the worst portfolio leaves out; empty when it is the
        whole one.
    """

    risk: Decimal
    permanent_loss: Decimal
    transitory_loss: Decimal
    worst_scenario: int
    left_out: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)


@dataclass(frozen=True, kw_only=True)
class LiquidityLimit(metaclass=TypeChecker):
    """Liquidity resource of the customer, when no position is eligible for it.

    Illiquid collateral counts only up to this amount.

    Attributes
    ----------
    limit : Decimal
        The customer's ``VRL`` of CORE0, in reais, set by the participant up to B3's maximum.
    """

    limit: Decimal

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a bad limit."""
        validate_fields(self)
        require_amount(self.limit, name="limit")


@dataclass(frozen=True, kw_only=True)
class LiquidityResource(LiquidityLimit):
    """Liquidity resource (RL) available for one group of eligible positions.

    B3's risk model parameter table says which instruments are eligible, and in which group.
    Only one group is covered.

    Attributes
    ----------
    limit : Decimal
        The customer's ``VRL`` of CORE0, in reais, set by the participant up to B3's maximum.
    eligible : frozenset[str]
        Symbols of the positions in the eligible group.
    """

    eligible: frozenset[str]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type, a bad limit or an empty group."""
        super().__post_init__()
        for str_symbol in self.eligible:
            validate_type(str_symbol, expected_type=str, param_name="eligible")
        require(len(self.eligible) > 0, message="eligible cannot be empty")


@dataclass(frozen=True, kw_only=True)
class CollateralBalance(metaclass=TypeChecker):
    """Collateral balance of a customer, in reais.

    Amounts are truncated to cents, so ``permanent_loss`` and ``transitory_loss`` can add up to
    one cent less than ``margin_call`` or, at the edge of a cent, one more. That bound holds
    within ``float64`` precision, see ``docs/decisions.md``.

    Attributes
    ----------
    balance : Decimal
        Excess of collateral when positive, and deficit when negative, B3's ``S``. An excess
        includes the liquidity resource used during the closeout.
    margin_call : Decimal
        The deficit as a positive amount, zero when there is none. B3's residual risk.
    permanent_loss : Decimal
        Part of the margin call still lost when the closeout ends.
    transitory_loss : Decimal
        Part of the margin call that is only a temporary need of cash during the closeout.
    worst_scenario : int
        Row of the summed cash flows that gives this balance, counted from 0. With independent
        factors or sets it does not rebuild the balance on its own, as in
        :attr:`RiskResult.worst_scenario`.
    left_out : tuple[str, ...]
        Symbols of the contracts near maturity, and of the assets with a settlement on D+1, that
        the worst portfolio leaves out; empty when it is the whole one.
    """

    balance: Decimal
    margin_call: Decimal
    permanent_loss: Decimal
    transitory_loss: Decimal
    worst_scenario: int
    left_out: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)


@dataclass(frozen=True, kw_only=True)
class KnockBarrier(metaclass=TypeChecker):
    """A knock-in or knock-out barrier of a flexible option.

    Attributes
    ----------
    level : Decimal
        The barrier ``H``, as in the contract.
    is_down : bool
        Breached by a price at or below it, otherwise at or above.
    was_breached : bool
        Whether it was breached before today. There is no default.
    """

    level: Decimal
    is_down: bool
    was_breached: bool

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a level that is not positive."""
        validate_fields(self)
        _require_positive(self.level, name="barrier level")


@dataclass(frozen=True, kw_only=True)
class FixedLeg(metaclass=TypeChecker):
    """A swap leg on a fixed rate, formula ``121``.

    Attributes
    ----------
    value : Decimal
        Updated base value of the leg today, in reais.
    contract_rate : Decimal
        Annual rate agreed, such as ``0.12``.
    rate_factor : str
        Interest factor for the term left.
    days_to_base : int
        Days of saque to a base date still ahead; ``0`` or less once it has passed.
    """

    value: Decimal
    contract_rate: Decimal
    rate_factor: str
    days_to_base: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a value that is not positive."""
        validate_fields(self)
        store_fields(self, dict_values={"days_to_base": int(self.days_to_base)})
        _require_positive(self.value, name="leg value")


@dataclass(frozen=True, kw_only=True)
class FloatingLeg(metaclass=TypeChecker):
    """A swap leg on an interest rate, formula ``122``.

    Attributes
    ----------
    value : Decimal
        Updated base value of the leg today, in reais.
    contract_rate : Decimal
        Annual rate agreed on top of the floating one.
    percentage : Decimal
        Share of the floating rate, ``1`` for 100%.
    rate_factor : str
        Interest factor for the term left.
    index_factor : str
        Index that accumulates the rate.
    days_to_base : int
        Days of saque to a base date still ahead; ``0`` or less once it has passed.
    base_rate_factor : str | None
        Interest factor to a base date still ahead, and only then.
    """

    value: Decimal
    contract_rate: Decimal
    percentage: Decimal
    rate_factor: str
    index_factor: str
    days_to_base: int
    base_rate_factor: str | None

    def __post_init__(self) -> None:
        """Refuse a wrong field, or a base date factor that does not match the base date."""
        validate_fields(self)
        store_fields(self, dict_values={"days_to_base": int(self.days_to_base)})
        _require_positive(self.value, name="leg value")
        require(
            (self.base_rate_factor is not None) == (self.days_to_base > 0),
            message="floating leg: base_rate_factor goes with a base date ahead, and only then",
        )


@dataclass(frozen=True, kw_only=True)
class IndexLeg(metaclass=TypeChecker):
    """A swap leg on an index, formula ``123``, or ``124`` with an accrual factor.

    Attributes
    ----------
    value : Decimal
        Updated base value of the leg today, in reais.
    contract_rate : Decimal
        Annual rate agreed.
    start_level : Decimal
        Level agreed by the parties, ``S_start``; ``0`` when there is none.
    index_factor : str
        The index.
    carry_factor : str
        Carry factor for the term left.
    base_carry_factor : str
        Carry factor to the base date.
    base_rate_factor : str
        Interest factor to the base date.
    accrual_factor : str | None
        Pro-rata index ``I`` of formula ``124``.
    day_base : int
        Base of the carry curve, ``252`` or ``360``.
    is_linear : bool
        Simple capitalisation, otherwise compound.
    days_to_base : int
        Days to the base date, in days of ``day_base``; negative once it has passed.
    calendar_days_since_base : int
        Calendar days from the base date to today; ``0`` while it has not passed.
    """

    value: Decimal
    contract_rate: Decimal
    start_level: Decimal
    index_factor: str
    carry_factor: str
    base_carry_factor: str
    base_rate_factor: str
    accrual_factor: str | None
    day_base: int
    is_linear: bool
    days_to_base: int
    calendar_days_since_base: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a value that is not positive."""
        validate_fields(self)
        store_fields(
            self,
            dict_values={
                "day_base": int(self.day_base),
                "days_to_base": int(self.days_to_base),
                "calendar_days_since_base": int(self.calendar_days_since_base),
            },
        )
        _require_positive(self.value, name="leg value")
        require_amount(self.start_level, name="start_level")


@dataclass(frozen=True, kw_only=True)
class ExchangeLeg(metaclass=TypeChecker):
    """A swap leg on a composed exchange rate, formula ``125``, or ``126`` inverted.

    Attributes
    ----------
    value : Decimal
        Updated base value of the leg today, in reais.
    contract_rate : Decimal
        Annual rate agreed, linear on 360 calendar days.
    start_level : Decimal
        Level agreed by the parties; ``0`` when there is none.
    spot_factor : str
        Exchange rate ``S``.
    helper_factor : str
        Helper exchange rate ``M``.
    carry_factor : str
        Carry factor for the term left.
    base_carry_factor : str
        Carry factor to the base date.
    base_rate_factor : str
        Interest factor to the base date.
    spread_factor : str
        Spread factor for the term left.
    base_spread_factor : str
        Spread factor to the base date.
    is_inverse : bool
        Formula ``126``, on ``M / S``.
    days_to_base : int
        Calendar days to the base date; negative once it has passed.
    calendar_days_since_base : int
        Calendar days from the base date to today; ``0`` while it has not passed.
    """

    value: Decimal
    contract_rate: Decimal
    start_level: Decimal
    spot_factor: str
    helper_factor: str
    carry_factor: str
    base_carry_factor: str
    base_rate_factor: str
    spread_factor: str
    base_spread_factor: str
    is_inverse: bool
    days_to_base: int
    calendar_days_since_base: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a value that is not positive."""
        validate_fields(self)
        store_fields(
            self,
            dict_values={
                "days_to_base": int(self.days_to_base),
                "calendar_days_since_base": int(self.calendar_days_since_base),
            },
        )
        _require_positive(self.value, name="leg value")
        require_amount(self.start_level, name="start_level")


@dataclass(frozen=True, kw_only=True)
class OtcForward(metaclass=TypeChecker):
    """A forward with financial settlement: metals ``151``, exchange rate ``152`` to ``154``.

    In ``151`` and ``152`` a positive quantity gains when the underlying rises. In ``153`` and
    ``154`` it receives the notional, in the helper currency, and pays the foreign one, so it
    gains when the foreign currency weakens: when the rate falls in ``153``, quoted as helper
    currency per foreign unit, and when it rises in ``154``, quoted the other way.

    Attributes
    ----------
    symbol : str
        The caller's label of the contract.
    formula_id : int
        B3's risk formula.
    spot_factor : str
        Price of the underlying, or the exchange rate.
    rate_factor : str | None
        Interest factor for the term left, of ``151`` and ``152``; ``None`` in the others.
    helper_factor : str | None
        Exchange rate into reais, of ``151``, ``153`` and ``154``.
    carry_factor : str | None
        Carry factor for the term left, of ``152``, ``153`` and ``154``; in the last two, that
        of the helper currency.
    notional : Decimal
        Notional; in ``153`` and ``154``, in the helper currency.
    start_price : Decimal
        Price agreed by the parties.
    days_to_maturity : int
        Trading sessions of B3 from today to maturity.
    rate_business_days : tuple[int, ...]
        Days of saque left on today and on each day D+1 to D+T: the field of the same name of
        :func:`~purecore_b3.calendar.count_closeout_terms`.
    full_guarantee : bool
        Registered at B3 ``com garantia``, both sides guaranteed. There is no default, and
        any other contract is not covered.
    minimum_closeout_day : int
        First day of the closeout on which it can be transferred.
    settlement_days : int
        Days from the transfer to its payment, B3's ``PRAZO_DE_LIQUIDACAO``.
    spread_factor : str | None
        Spread factor of the foreign currency over the helper one, of ``153`` and ``154``.
    """

    symbol: str
    formula_id: int
    spot_factor: str
    rate_factor: str | None = None
    helper_factor: str | None
    carry_factor: str | None
    notional: Decimal
    start_price: Decimal
    days_to_maturity: int
    rate_business_days: tuple[int, ...]
    full_guarantee: bool
    minimum_closeout_day: int
    settlement_days: int
    spread_factor: str | None = None

    def __post_init__(self) -> None:
        """Refuse a wrong field, or a factor the formula does not take."""
        validate_fields(self)
        _store_terms(self)
        _require_positive(self.notional, name=f"{self.symbol}: notional")
        require_amount(self.start_price, name=f"{self.symbol}: start_price")
        _check_forward_factors(self)


@dataclass(frozen=True, kw_only=True)
class FlexibleOption(metaclass=TypeChecker):
    """A flexible option, formulas ``181`` to ``185``.

    Attributes
    ----------
    symbol : str
        The caller's label of the contract.
    formula_id : int
        B3's risk formula.
    strike : Decimal
        Exercise price.
    is_call : bool
        A call or a put.
    notional : Decimal
        The ``N`` of the formulas.
    spot_factor : str
        Price of the underlying.
    rate_factor : str
        Interest rate, annual and continuously compounded.
    carry_factor : str | None
        Cost of carry, annual and continuously compounded, of ``181`` and ``185`` only.
    volatility_factor : str
        Annual volatility of this option on each scenario and day.
    exchange_factor : str | None
        Exchange rate of ``184`` and ``185``.
    spread_factor : str | None
        Spread between the two carry rates of ``185``.
    limit_barrier : Decimal | None
        The limit barrier: above the strike for a call, below it for a put.
    knock_in : KnockBarrier | None
        The barrier that brings the option into being.
    knock_out : KnockBarrier | None
        The barrier that ends it.
    rebate : Decimal
        B3's ``R``; only accepted with a notional of ``1``.
    days_to_maturity : int
        Trading sessions of B3 from today to maturity.
    rate_business_days : tuple[int, ...]
        As in :attr:`OtcForward.rate_business_days`.
    full_guarantee : bool
        As in :attr:`OtcForward.full_guarantee`.
    minimum_closeout_day : int
        First day of the closeout on which it can be transferred.
    settlement_days : int
        Days from the transfer to its payment.
    """

    symbol: str
    formula_id: int
    strike: Decimal
    is_call: bool
    notional: Decimal
    spot_factor: str
    rate_factor: str
    carry_factor: str | None
    volatility_factor: str
    exchange_factor: str | None
    spread_factor: str | None
    limit_barrier: Decimal | None
    knock_in: KnockBarrier | None
    knock_out: KnockBarrier | None
    rebate: Decimal
    days_to_maturity: int
    rate_business_days: tuple[int, ...]
    full_guarantee: bool
    minimum_closeout_day: int
    settlement_days: int

    def __post_init__(self) -> None:
        """Refuse a wrong field, or a carry factor the formula does not take."""
        validate_fields(self)
        _store_terms(self)
        _require_positive(self.notional, name=f"{self.symbol}: notional")
        require_amount(self.strike, name=f"{self.symbol}: strike")
        require_amount(self.rebate, name=f"{self.symbol}: rebate")
        bool_carry = self.carry_factor is not None
        require(
            bool_carry
            == {181: True, 182: False, 183: False, 184: False, 185: True}.get(
                self.formula_id, bool_carry
            ),
            message=f"{self.symbol}: carry_factor goes with 181 and 185, and only with them",
        )


@dataclass(frozen=True, kw_only=True)
class Swap(metaclass=TypeChecker):
    """A swap: what the active leg is worth less what the passive one is.

    Attributes
    ----------
    symbol : str
        The caller's label of the contract.
    active : FixedLeg | FloatingLeg | IndexLeg | ExchangeLeg
        The leg received.
    passive : FixedLeg | FloatingLeg | IndexLeg | ExchangeLeg
        The leg paid.
    days_to_maturity : int
        Trading sessions of B3 from today to maturity.
    rate_business_days : tuple[int, ...]
        As in :attr:`OtcForward.rate_business_days`.
    calendar_days : tuple[int, ...] | None
        Calendar days left on the same days, for a leg on 360 days; ``None`` otherwise.
    full_guarantee : bool
        As in :attr:`OtcForward.full_guarantee`.
    minimum_closeout_day : int
        First day of the closeout on which it can be transferred.
    settlement_days : int
        Days from the transfer to its payment.
    """

    symbol: str
    active: FixedLeg | FloatingLeg | IndexLeg | ExchangeLeg
    passive: FixedLeg | FloatingLeg | IndexLeg | ExchangeLeg
    days_to_maturity: int
    rate_business_days: tuple[int, ...]
    calendar_days: tuple[int, ...] | None
    full_guarantee: bool
    minimum_closeout_day: int
    settlement_days: int

    def __post_init__(self) -> None:
        """Refuse a wrong field, or day counts of different lengths."""
        validate_fields(self)
        _store_terms(self)
        tuple_calendar = self.calendar_days
        if tuple_calendar is not None:
            store_fields(
                self, dict_values={"calendar_days": tuple(map(_copy_int, tuple_calendar))}
            )
        require(
            tuple_calendar is None or len(tuple_calendar) == len(self.rate_business_days),
            message=f"{self.symbol}: calendar_days needs one number per day of the closeout",
        )
        require(
            all(int_day >= 0 for int_day in self.calendar_days or ()),
            message=f"{self.symbol}: calendar_days cannot be negative",
        )


@dataclass(frozen=True)
class OtcPosition(metaclass=TypeChecker):
    """Contracts held over the counter.

    Attributes
    ----------
    contract : OtcForward | FlexibleOption | Swap
        The contract.
    quantity : int
        Contracts. Positive holds the contract as described; negative holds the other side.
    """

    contract: OtcForward | FlexibleOption | Swap
    quantity: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a position with no contracts."""
        validate_fields(self)
        store_fields(self, dict_values={"quantity": int(self.quantity)})
        require(self.quantity != 0, message=f"{self.contract.symbol}: quantity cannot be zero")


@type_checker
def _check_forward_factors(cls_forward: OtcForward) -> None:
    """Refuse a factor the formula does not take, and the lack of one it does.

    A formula this version does not know is only asked for its interest factor.

    Parameters
    ----------
    cls_forward : OtcForward
        The contract.
    """
    tuple_given = (
        cls_forward.rate_factor is not None,
        cls_forward.helper_factor is not None,
        cls_forward.carry_factor is not None,
        cls_forward.spread_factor is not None,
    )
    dict_wanted = {
        151: (True, True, False, False),
        152: (True, False, True, False),
        153: (False, True, True, True),
        154: (False, True, True, True),
    }
    require(
        dict_wanted.get(cls_forward.formula_id, (True, *tuple_given[1:])) == tuple_given,
        message=f"{cls_forward.symbol}: 151 takes rate_factor and helper_factor; 152 takes "
        "rate_factor and carry_factor; 153 and 154 take helper_factor, carry_factor and "
        "spread_factor, and no rate_factor",
    )


@type_checker
def _require_positive(decimal_amount: Decimal, *, name: str) -> None:
    """Refuse an amount that would make a contract count as nothing.

    Parameters
    ----------
    decimal_amount : Decimal
        The amount.
    name : str
        The field, for the message.
    """
    require(
        decimal_amount.is_finite() and 0 < float(decimal_amount) < inf,
        message=f"{name} must be positive and finite",
    )


@type_checker
def _store_terms(cls_contract: OtcForward | FlexibleOption | Swap) -> None:
    """Store the day counts of a contract as plain integers and refuse impossible ones.

    Parameters
    ----------
    cls_contract : OtcForward | FlexibleOption | Swap
        The contract.
    """
    tuple_names = (
        "days_to_maturity",
        "minimum_closeout_day",
        "settlement_days",
    )
    store_fields(
        cls_contract,
        dict_values={
            **{name: int(getattr(cls_contract, name)) for name in tuple_names},
            "rate_business_days": tuple(map(_copy_int, cls_contract.rate_business_days)),
        },
    )
    require(
        len(cls_contract.rate_business_days) > 0
        and cls_contract.days_to_maturity > 0
        and cls_contract.minimum_closeout_day > 0
        and cls_contract.settlement_days >= 0,
        message=f"{cls_contract.symbol}: the days of saque and of closeout must be given",
    )
