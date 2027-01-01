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


@type_checker
def _check_ranges(cls_future: Future | Option) -> None:
    """Refuse a field of a future outside its range.

    Parameters
    ----------
    cls_future : Future | Option
        The contract, with its fields already stored.
    """
    dict_valid = {
        "multiplier must be positive and finite": 0 < float(cls_future.multiplier) < inf,
        "trading_unit must be positive and finite": 0 < float(cls_future.trading_unit) < inf,
        "daily_liquidity_limit must be zero or more, and finite": (
            float(cls_future.daily_liquidity_limit) < inf and cls_future.daily_liquidity_limit >= 0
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
            0 <= float(cls_future.daily_liquidity_limit_after_transition or 0) < inf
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
class Option(metaclass=TypeChecker):
    """A listed option whose premium is paid on the trade, with the parameters B3 publishes.

    Attributes
    ----------
    symbol : str
        Trading code, such as ``DOLG27C006500``.
    formula_id : int
        B3's risk formula: ``60``, ``61``, ``62``, ``64`` or ``65``.
    strike : Decimal
        Exercise price, on the scale of the underlying level times ``trading_unit``.
    is_call : bool
        A call or a put.
    risk_factors : Mapping[int, str]
        The scenario of each term, by B3's qualifier: ``0`` price of the underlying (of the
        underlying future in ``62`` and ``65``), ``1`` interest rate factor and ``2`` carry factor
        for the term left (``2`` only in ``60`` and ``64``), and ``4`` the volatility of this
        option, annual, as a fraction. Its matrix holds the volatility of this strike on each
        scenario and day.
    multiplier : Decimal
        Contract multiplier, the ``M`` of the formula.
    trading_unit : Decimal
        The ``N`` of formula ``60``; ``1`` in the others.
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
        0 <= float(cls_option.strike) < inf,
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
    """

    option: Option
    quantity: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a position with no contracts."""
        validate_fields(self)
        store_fields(self, dict_values={"quantity": int(self.quantity)})
        require(self.quantity != 0, message=f"{self.option.symbol}: quantity cannot be zero")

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

    Amounts are truncated to cents.

    Attributes
    ----------
    balance : Decimal
        Excess of collateral when positive, and deficit when negative, B3's ``S``.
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
