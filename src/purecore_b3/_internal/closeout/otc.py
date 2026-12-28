"""Market value of over-the-counter contracts, and the flow of their closeout.

Every matrix has a row per scenario and a column per day, from today (D+0) to D+T. Values are in
reais for one contract, to the side that gains with the underlying; a swap leg is what that leg is
worth.

References
----------
.. [1] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026. Swap, forward and flexible
   option risk formulas, p. 22-26; pricing, p. 43-62.
.. [2] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.1 (c),
   p. 259-263. ``docs/method.md`` has the literal quote of each rule.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import inf

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.options import OptionTerms, option_premiums
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError


_FLOAT_MINIMUM = 1e-7
_INT_YEAR = 252
_INT_OPTION_MATURITY_LAG = 1
_DICT_FLEXIBLE = {181: 60, 182: 61, 183: 62, 184: 62, 185: 60}
_TUPLE_CONVERTED = (184, 185)
_INT_COMPOSED = 185
_INT_CALENDAR_BASE = 360


@dataclass(frozen=True, kw_only=True, eq=False)
class FlexOption(metaclass=TypeChecker):
    """A flexible option with no knock barrier.

    Attributes
    ----------
    spot : NDArray[np.float64]
        Price of the underlying.
    rate : NDArray[np.float64]
        Interest rate, annual and continuously compounded.
    carry : NDArray[np.float64]
        Cost of carry, annual and continuously compounded; only formula ``181`` uses it.
    volatility : NDArray[np.float64]
        Annual volatility.
    strike : float
        Exercise price.
    notional : float
        Notional, the ``N`` of the formulas.
    days_to_maturity : int
        Business days from today to maturity.
    is_call : bool
        A call or a put.
    exchange_rate : NDArray[np.float64] | None
        Exchange rate of formulas ``184`` and ``185``.
    spread : NDArray[np.float64] | None
        Spread between the two carry rates of formula ``185``, continuously compounded.
    limit_barrier : float | None
        The limit (simple) barrier ``B``: above the strike for a call, below it for a put.
    """

    spot: NDArray[np.float64]
    rate: NDArray[np.float64]
    carry: NDArray[np.float64]
    volatility: NDArray[np.float64]
    strike: float
    notional: float
    days_to_maturity: int
    is_call: bool
    exchange_rate: NDArray[np.float64] | None = None
    spread: NDArray[np.float64] | None = None
    limit_barrier: float | None = None


@dataclass(frozen=True, kw_only=True, eq=False)
class SwapLeg(metaclass=TypeChecker):
    """What the index and exchange rate legs of a swap share, formulas ``123`` to ``126``.

    Days are counted in the unit of the leg's curve: calendar days for a base of 360, and
    business days for a base of 252.

    Attributes
    ----------
    value : float
        Updated base value of the leg on the reference date, today.
    contract_rate : float
        Annual rate agreed, such as ``0.0638``.
    start_level : float
        Level agreed by the parties, ``S_start``; ``0`` when there is none.
    elapsed_days : tuple[int, ...]
        Days from today to each column, from ``0``.
    days_to_maturity : int
        Days from today to maturity.
    days_to_base : int
        Days from today to the base date; negative when it has passed.
    calendar_days_since_base : int
        Calendar days from the base date to today, ``T1``; ``0`` when it has not passed.
    carry : NDArray[np.float64]
        Carry factor for the leg's remaining term.
    base_carry : NDArray[np.float64]
        Carry factor for the term to the base date.
    base_rate : NDArray[np.float64]
        Interest factor for the term to the base date.
    """

    value: float
    contract_rate: float
    start_level: float
    elapsed_days: tuple[int, ...]
    days_to_maturity: int
    days_to_base: int
    calendar_days_since_base: int
    carry: NDArray[np.float64]
    base_carry: NDArray[np.float64]
    base_rate: NDArray[np.float64]


@type_checker
def index_leg_values(
    *,
    cls_leg: SwapLeg,
    index: NDArray[np.float64],
    day_base: int,
    is_linear: bool,
    accrual: NDArray[np.float64] | None = None,
) -> NDArray[np.float64]:
    """Return the value of a swap leg on an index, formula ``123``, or ``124`` with accrual.

    Parameters
    ----------
    cls_leg : SwapLeg
        The leg.
    index : NDArray[np.float64]
        The index; column 0 is the reference date.
    day_base : int
        Base of the carry curve, ``252`` or ``360``.
    is_linear : bool
        Whether the carry curve compounds linearly; otherwise exponentially.
    accrual : NDArray[np.float64] | None
        Pro-rata index ``I`` of formula ``124``.

    Returns
    -------
    NDArray[np.float64]
        ``VBA x r / c``.
    """
    arr_accrual = np.ones_like(index) if accrual is None else accrual
    _check_leg(cls_leg, index, arr_accrual, day_base=day_base)
    require(bool((index >= 0).all()), message="otc: an index cannot be negative")
    bool_ahead = cls_leg.days_to_base > 0
    float_growth = _contract_factor(
        cls_leg,
        day_base=day_base,
        is_linear=is_linear,
        since_base=cls_leg.calendar_days_since_base * (accrual is None),
    )
    arr_updated = _update_level(cls_leg, arr_level=index)
    arr_applied = 1.0 if bool_ahead and cls_leg.start_level == 0 else arr_accrual
    return cls_leg.value * arr_updated * arr_applied * float_growth * _discount(cls_leg)


@type_checker
def fx_leg_values(
    *,
    cls_leg: SwapLeg,
    spot: NDArray[np.float64],
    helper: NDArray[np.float64],
    spread: NDArray[np.float64],
    base_spread: NDArray[np.float64],
    is_inverse: bool,
) -> NDArray[np.float64]:
    """Return the value of a swap leg on a composed exchange rate, formula ``125`` or ``126``.

    Parameters
    ----------
    cls_leg : SwapLeg
        The leg, with days counted in calendar days.
    spot : NDArray[np.float64]
        Exchange rate ``S``; column 0 is the reference date.
    helper : NDArray[np.float64]
        Helper exchange rate ``M``.
    spread : NDArray[np.float64]
        Spread factor for the leg's remaining term.
    base_spread : NDArray[np.float64]
        Spread factor for the term to the base date.
    is_inverse : bool
        Formula ``126``, on ``M / S``, instead of ``125``, on ``S x M``.

    Returns
    -------
    NDArray[np.float64]
        ``VBA x r / (c x s)``.
    """
    _check_leg(cls_leg, spot, helper, spread, base_spread, day_base=_INT_CALENDAR_BASE)
    require(
        all(bool((arr > 0).all()) for arr in (spot, helper, spread, base_spread)),
        message="otc: an exchange rate or spread factor is not positive",
    )
    arr_level = helper / spot if is_inverse else spot * helper
    float_growth = _contract_factor(
        cls_leg,
        day_base=_INT_CALENDAR_BASE,
        is_linear=True,
        since_base=cls_leg.calendar_days_since_base,
    )
    arr_spread = _factor_from(spread, cls_leg=cls_leg)
    bool_forward_start = cls_leg.days_to_base > 0 and cls_leg.start_level == 0
    arr_base_spread = base_spread if bool_forward_start else 1.0
    arr_updated = _update_level(cls_leg, arr_level=arr_level)
    return (
        cls_leg.value
        * arr_updated
        * float_growth
        * _discount(cls_leg)
        * arr_base_spread
        / arr_spread
    )


@type_checker
def metal_forward_values(
    *,
    spot: NDArray[np.float64],
    rate: NDArray[np.float64],
    helper: NDArray[np.float64],
    notional: float,
    start_price: float,
    days_to_maturity: int,
) -> NDArray[np.float64]:
    """Return the value of a forward on metals, risk formula ``151``.

    Parameters
    ----------
    spot : NDArray[np.float64]
        Price of the underlying.
    rate : NDArray[np.float64]
        Interest factor for the contract's remaining term.
    helper : NDArray[np.float64]
        Exchange rate that converts into reais.
    notional : float
        Notional.
    start_price : float
        Price agreed by the parties.
    days_to_maturity : int
        Business days from today to maturity.

    Returns
    -------
    NDArray[np.float64]
        ``H x N x (S - K / i)``.
    """
    _check_matrices(spot, rate, helper)
    arr_rate = _factor_to_maturity(rate, days_to_maturity=days_to_maturity)
    return helper * notional * (spot - start_price / arr_rate)


@type_checker
def fx_forward_values(
    *,
    spot: NDArray[np.float64],
    rate: NDArray[np.float64],
    carry: NDArray[np.float64],
    notional: float,
    start_price: float,
    days_to_maturity: int,
) -> NDArray[np.float64]:
    """Return the value of a forward on an exchange rate, risk formula ``152``.

    Parameters
    ----------
    spot : NDArray[np.float64]
        Exchange rate.
    rate : NDArray[np.float64]
        Interest factor for the contract's remaining term.
    carry : NDArray[np.float64]
        Cost of carry factor for the same term.
    notional : float
        Notional.
    start_price : float
        Rate agreed by the parties.
    days_to_maturity : int
        Business days from today to maturity.

    Returns
    -------
    NDArray[np.float64]
        ``N x (S / c - K / i)``.
    """
    _check_matrices(spot, rate, carry)
    arr_rate = _factor_to_maturity(rate, days_to_maturity=days_to_maturity)
    arr_carry = _factor_to_maturity(carry, days_to_maturity=days_to_maturity)
    return notional * (spot / arr_carry - start_price / arr_rate)


@type_checker
def prefixed_leg_values(
    *, rate: NDArray[np.float64], value: float, contract_rate: float, days_to_maturity: int
) -> NDArray[np.float64]:
    """Return the value of a fixed swap leg, formula ``121``, with its base date not ahead.

    Parameters
    ----------
    rate : NDArray[np.float64]
        Interest factor for the swap's remaining term.
    value : float
        Updated base value of the leg today.
    contract_rate : float
        Annual rate agreed, such as ``0.12``.
    days_to_maturity : int
        Business days from today to maturity.

    Returns
    -------
    NDArray[np.float64]
        ``V0 x (1 + r) ^ (T / 252) / i``.
    """
    _check_matrices(rate)
    arr_rate = _factor_to_maturity(rate, days_to_maturity=days_to_maturity)
    float_growth = _grow(contract_rate, years=days_to_maturity / _INT_YEAR)
    return value * float_growth / arr_rate


@type_checker
def rate_leg_values(
    *,
    rate: NDArray[np.float64],
    index: NDArray[np.float64],
    value: float,
    contract_rate: float,
    percentage: float,
    days_to_maturity: int,
) -> NDArray[np.float64]:
    """Return the value of a swap leg on an interest rate, formula ``122``, base date not ahead.

    Parameters
    ----------
    rate : NDArray[np.float64]
        Interest factor for the swap's remaining term.
    index : NDArray[np.float64]
        Index that accumulates the rate; column 0 is the reference date of ``value``.
    value : float
        Updated base value of the leg today.
    contract_rate : float
        Annual rate agreed on top of the floating one.
    percentage : float
        Share of the floating rate, ``1`` for 100%.
    days_to_maturity : int
        Business days from today to maturity.

    Returns
    -------
    NDArray[np.float64]
        The accrued base value, carried to maturity and discounted.
    """
    _check_matrices(rate, index)
    require(percentage >= 0, message="otc: the percentage cannot be negative")
    arr_rate = _factor_to_maturity(rate, days_to_maturity=days_to_maturity)
    arr_passed = np.minimum(np.arange(rate.shape[1]), days_to_maturity)
    arr_left = days_to_maturity - arr_passed
    arr_start = np.where(index[:, :1] == 0, _FLOAT_MINIMUM, index[:, :1])
    arr_accrued = _scale_rate(
        index / arr_start, days=np.maximum(arr_passed, 1), percentage=percentage
    )
    arr_accrued[:, 0] = 1.0
    arr_projected = _scale_rate(arr_rate, days=np.maximum(arr_left, 1), percentage=percentage)
    arr_projected[:, arr_left == 0] = 1.0
    float_growth = _grow(contract_rate, years=days_to_maturity / _INT_YEAR)
    return value * arr_accrued * float_growth * arr_projected / arr_rate


@type_checker
def flexible_option_values(int_formula: int, *, cls_option: FlexOption) -> NDArray[np.float64]:
    """Return the premium of a flexible option, formulas ``181`` to ``185``.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option and its scenarios.

    Returns
    -------
    NDArray[np.float64]
        The premium on each day, and the intrinsic value from the maturity day on.

    Raises
    ------
    UncoveredPositionError
        If the formula is not one of the five.
    """
    _refuse_uncovered(
        dict_problems={
            f"flexible option formula {int_formula} is not covered": (
                int_formula not in _DICT_FLEXIBLE
            )
        }
    )
    _check_flex_inputs(int_formula, cls_option=cls_option)
    arr_premium = _plain_premiums(
        int_formula, cls_option=cls_option, strike=cls_option.strike
    ) - _barrier_premiums(int_formula, cls_option=cls_option)
    arr_rate = None if int_formula == _INT_COMPOSED else cls_option.exchange_rate
    return arr_premium * _or_ones(arr_rate, like=cls_option.spot)


@type_checker
def _barrier_premiums(int_formula: int, *, cls_option: FlexOption) -> NDArray[np.float64]:
    """Return what a limit barrier takes from the premium: the option struck at the barrier.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day; zero with no limit barrier.
    """
    if cls_option.limit_barrier is None:
        return np.zeros_like(cls_option.spot)
    return _plain_premiums(int_formula, cls_option=cls_option, strike=cls_option.limit_barrier)


@type_checker
def _plain_premiums(
    int_formula: int, *, cls_option: FlexOption, strike: float
) -> NDArray[np.float64]:
    """Return the Garman premium at one strike, on every day.

    Formula ``185`` prices the composed rate: spot ``S x H`` and carry ``c + s``.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.
    strike : float
        The strike or the limit barrier.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    arr_helper = cls_option.exchange_rate if int_formula == _INT_COMPOSED else None
    arr_spot = cls_option.spot * _or_ones(arr_helper, like=cls_option.spot)
    arr_carry = cls_option.carry + (0.0 if cls_option.spread is None else cls_option.spread)
    list_days = [
        option_premiums(
            _DICT_FLEXIBLE[int_formula],
            cls_terms=OptionTerms(
                spot=arr_spot[:, int_day],
                rate=cls_option.rate[:, int_day],
                carry=arr_carry[:, int_day],
                volatility=cls_option.volatility[:, int_day],
                strike=strike,
                multiplier=cls_option.notional,
                business_days=max(cls_option.days_to_maturity - int_day, 0),
                is_call=cls_option.is_call,
            ),
        )
        for int_day in range(arr_spot.shape[1])
    ]
    return np.stack(list_days, axis=1)


@type_checker
def transfer_flows(
    values: NDArray[np.float64],
    *,
    days_to_maturity: int,
    minimum_closeout_day: int,
    settlement_days: int,
    is_option: bool,
) -> NDArray[np.float64]:
    """Return the one flow that closes a contract, on the day it is paid.

    A contract is transferred at market value on the first day it can be. One that matures first
    pays what it defines: a swap or a forward on the same day, a flexible option on the next.
    A payment after D+T stays on D+T.

    Parameters
    ----------
    values : NDArray[np.float64]
        Value of the contract, from D+0 to D+T.
    days_to_maturity : int
        Business days from today to maturity.
    minimum_closeout_day : int
        First day of the closeout on which it can be transferred.
    settlement_days : int
        Days between the transfer and its payment.
    is_option : bool
        A flexible option, which matures first whenever it matures by D+T.

    Returns
    -------
    NDArray[np.float64]
        A column per day from D+1.

    Raises
    ------
    UncoveredPositionError
        If it cannot be transferred by D+T, or a swap or forward matures after the transfer day
        and by D+T.
    """
    _check_matrices(values)
    require(
        days_to_maturity > 0 and minimum_closeout_day > 0 and settlement_days >= 0,
        message="otc: days must be positive, and the settlement lag cannot be negative",
    )
    int_horizon = values.shape[1] - 1
    bool_matures = days_to_maturity <= (int_horizon if is_option else minimum_closeout_day)
    _refuse_uncovered(
        dict_problems={
            "the contract can only be transferred after the last day": (
                minimum_closeout_day > int_horizon
            ),
            "a swap or forward that matures between the transfer day and D+T is not covered": (
                not bool_matures and days_to_maturity <= int_horizon
            ),
        }
    )
    int_priced = days_to_maturity if bool_matures else minimum_closeout_day
    int_lag = _INT_OPTION_MATURITY_LAG * is_option if bool_matures else settlement_days
    arr_flows = np.zeros((values.shape[0], int_horizon))
    arr_flows[:, min(int_priced + int_lag, int_horizon) - 1] = values[:, int_priced]
    return arr_flows


@type_checker
def _refuse_uncovered(*, dict_problems: dict[str, bool]) -> None:
    """Refuse a case the documents do not describe, or this version does not have.

    Parameters
    ----------
    dict_problems : dict[str, bool]
        Whether each problem was found.

    Raises
    ------
    UncoveredPositionError
        If any was.
    """
    list_found = [str_problem for str_problem, bool_found in dict_problems.items() if bool_found]
    if list_found:
        raise UncoveredPositionError("; ".join(list_found))


@type_checker
def _check_flex_inputs(int_formula: int, *, cls_option: FlexOption) -> None:
    """Refuse a missing or extra term, and a limit barrier on the wrong side of the strike.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.
    """
    require(
        (cls_option.exchange_rate is not None) == (int_formula in _TUPLE_CONVERTED),
        message="otc: the exchange rate goes with formulas 184 and 185, and only with them",
    )
    require(
        (cls_option.spread is not None) == (int_formula == _INT_COMPOSED),
        message="otc: the spread goes with formula 185, and only with it",
    )
    float_side = 1.0 if cls_option.is_call else -1.0
    float_barrier = cls_option.limit_barrier
    require(
        float_barrier is None or float_side * (float_barrier - cls_option.strike) > 0,
        message="otc: the limit barrier is above a call's strike and below a put's",
    )
    _check_matrices(
        cls_option.spot,
        cls_option.rate,
        cls_option.carry,
        _or_ones(cls_option.exchange_rate, like=cls_option.spot),
        _or_ones(cls_option.spread, like=cls_option.spot),
    )
    require(cls_option.days_to_maturity > 0, message="otc: days to maturity must be positive")


@type_checker
def _or_ones(
    arr_term: NDArray[np.float64] | None, *, like: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return an optional term, or ones when the formula has none.

    Parameters
    ----------
    arr_term : NDArray[np.float64] | None
        The term.
    like : NDArray[np.float64]
        Matrix of the wanted shape.

    Returns
    -------
    NDArray[np.float64]
        The term.
    """
    return np.ones_like(like) if arr_term is None else arr_term


@type_checker
def _check_leg(cls_leg: SwapLeg, *arr_matrices: NDArray[np.float64], day_base: int) -> None:
    """Refuse days that do not fit the columns, and a base date inside the closeout.

    Parameters
    ----------
    cls_leg : SwapLeg
        The leg.
    *arr_matrices : NDArray[np.float64]
        The other matrices of the leg.
    day_base : int
        Base of the carry curve.

    Raises
    ------
    UncoveredPositionError
        If the base date falls after today and by the last day.
    """
    _check_matrices(cls_leg.carry, cls_leg.base_carry, cls_leg.base_rate, *arr_matrices)
    tuple_days = cls_leg.elapsed_days
    int_columns = cls_leg.carry.shape[1]
    require(day_base in {252, _INT_CALENDAR_BASE}, message="otc: the day base is 252 or 360")
    require(
        len(tuple_days) == int_columns
        and tuple_days[0] == 0
        and list(tuple_days) == sorted(set(tuple_days)),
        message="otc: elapsed days need one increasing number per column, from 0",
    )
    require(
        day_base == _INT_CALENDAR_BASE or tuple_days == tuple(range(int_columns)),
        message="otc: with a base of 252 the elapsed days are the columns",
    )
    require(
        0 < cls_leg.days_to_maturity > cls_leg.days_to_base,
        message="otc: the maturity comes after today and after the base date",
    )
    require(
        cls_leg.calendar_days_since_base >= 0
        and (cls_leg.calendar_days_since_base > 0) == (cls_leg.days_to_base < 0),
        message="otc: days since the base date are positive only when it has passed",
    )
    require(
        0 <= cls_leg.start_level < inf and bool(np.isfinite(cls_leg.value)),
        message="otc: the value must be finite, and the start level zero or more",
    )
    require(
        all(bool((arr > 0).all()) for arr in (cls_leg.carry, cls_leg.base_carry))
        and bool((cls_leg.base_rate > 0).all()),
        message="otc: a rate or carry factor is not positive",
    )
    if 0 < cls_leg.days_to_base <= tuple_days[-1]:
        raise UncoveredPositionError(
            "a swap whose base date falls inside the closeout is not covered"
        )


@type_checker
def _update_level(cls_leg: SwapLeg, *, arr_level: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return how much the base value moves with the level, the ``VBA / V0`` of the formulas.

    Parameters
    ----------
    cls_leg : SwapLeg
        The leg.
    arr_level : NDArray[np.float64]
        Index, or composed exchange rate.

    Returns
    -------
    NDArray[np.float64]
        Level over the reference level, or over the start level when the base date is ahead;
        one when it is ahead and there is no start level.
    """
    bool_ahead = cls_leg.days_to_base > 0
    if bool_ahead and cls_leg.start_level == 0:
        return np.ones_like(arr_level)
    arr_start = np.asarray(cls_leg.start_level) if bool_ahead else arr_level[:, :1]
    return arr_level / np.where(arr_start == 0, _FLOAT_MINIMUM, arr_start)


@type_checker
def _contract_factor(
    cls_leg: SwapLeg, *, day_base: int, is_linear: bool, since_base: int
) -> float:
    """Return the factor of the agreed rate over ``T + H - T0``.

    That term is the days to maturity, less the days to a base date still ahead.

    Parameters
    ----------
    cls_leg : SwapLeg
        The leg.
    day_base : int
        Base of the carry curve.
    is_linear : bool
        Simple or compound capitalisation.
    since_base : int
        ``T1`` when the rate is first divided by its accrual to today, otherwise ``0``.

    Returns
    -------
    float
        The factor, or B3's minimum when the rate would make it zero or less.
    """
    float_rate = cls_leg.contract_rate
    require(bool(np.isfinite(float_rate)), message="otc: the contract rate must be finite")
    int_term = cls_leg.days_to_maturity - max(cls_leg.days_to_base, 0)
    if not is_linear:
        return _grow(float_rate, years=int_term / day_base)
    float_accrued = _floor(1 + since_base * float_rate / day_base)
    return _floor(1 + float_rate / float_accrued * int_term / day_base)


@type_checker
def _floor(float_factor: float) -> float:
    """Return a factor, or B3's minimum when it is not positive.

    Parameters
    ----------
    float_factor : float
        The factor.

    Returns
    -------
    float
        The factor.
    """
    return float_factor if float_factor > 0 else _FLOAT_MINIMUM


@type_checker
def _factor_from(arr_factor: NDArray[np.float64], *, cls_leg: SwapLeg) -> NDArray[np.float64]:
    """Return a factor of the remaining term, which is one once no term is left.

    Parameters
    ----------
    arr_factor : NDArray[np.float64]
        The factor.
    cls_leg : SwapLeg
        The leg.

    Returns
    -------
    NDArray[np.float64]
        The factor, one from the maturity day on.
    """
    arr_over = np.asarray(cls_leg.elapsed_days) >= cls_leg.days_to_maturity
    return np.where(arr_over, 1.0, arr_factor)


@type_checker
def _discount(cls_leg: SwapLeg) -> NDArray[np.float64]:
    """Return ``1 / c``, or ``c0 / (c x i0)`` for a base date ahead with no start level.

    Parameters
    ----------
    cls_leg : SwapLeg
        The leg.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    arr_discount = 1 / _factor_from(cls_leg.carry, cls_leg=cls_leg)
    if cls_leg.days_to_base > 0 and cls_leg.start_level == 0:
        return arr_discount * cls_leg.base_carry / cls_leg.base_rate
    return arr_discount


@type_checker
def _check_matrices(*arr_matrices: NDArray[np.float64]) -> None:
    """Refuse matrices that would broadcast, or hold what is not a positive number.

    Parameters
    ----------
    *arr_matrices : NDArray[np.float64]
        Scenarios by days.
    """
    set_shapes = {arr_matrix.shape for arr_matrix in arr_matrices}
    require(
        len(set_shapes) == 1 and arr_matrices[0].ndim == 2,  # noqa: PLR2004
        message="otc: every matrix needs the same rows of scenarios and columns of days",
    )
    for arr_matrix in arr_matrices:
        require(
            not np.ma.is_masked(arr_matrix) and bool(np.isfinite(arr_matrix).all()),
            message="otc: every value must be a finite number",
        )


@type_checker
def _factor_to_maturity(
    arr_factor: NDArray[np.float64], *, days_to_maturity: int
) -> NDArray[np.float64]:
    """Return a rate or carry factor, which is one once no term is left.

    Parameters
    ----------
    arr_factor : NDArray[np.float64]
        Factor for the remaining term.
    days_to_maturity : int
        Business days from today to maturity.

    Returns
    -------
    NDArray[np.float64]
        The factor, one from the maturity day on.
    """
    require(days_to_maturity > 0, message="otc: days to maturity must be positive")
    require(bool((arr_factor > 0).all()), message="otc: a rate or carry factor is not positive")
    arr_days = np.arange(arr_factor.shape[1])
    return np.where(arr_days >= days_to_maturity, 1.0, arr_factor)


@type_checker
def _scale_rate(
    arr_factor: NDArray[np.float64], *, days: NDArray[np.int64], percentage: float
) -> NDArray[np.float64]:
    """Return an accumulated factor at a percentage of its daily rate.

    Parameters
    ----------
    arr_factor : NDArray[np.float64]
        Factor of the whole period.
    days : NDArray[np.int64]
        Business days of each column's period.
    percentage : float
        Share of the daily rate.

    Returns
    -------
    NDArray[np.float64]
        ``(1 + (f ^ (1 / n) - 1) x p) ^ n``.
    """
    require(bool((arr_factor >= 0).all()), message="otc: an index cannot be negative")
    arr_daily = 1 + (arr_factor ** (1 / days) - 1) * percentage
    require(bool((arr_daily > 0).all()), message="otc: the percentage takes a daily rate below -1")
    return arr_daily**days


@type_checker
def _grow(float_rate: float, *, years: float) -> float:
    """Return the factor of the agreed rate, with B3's minimum for a rate of -100% or less.

    Parameters
    ----------
    float_rate : float
        Annual rate.
    years : float
        Term, in years of 252 business days.

    Returns
    -------
    float
        ``(1 + r) ^ years``.
    """
    require(
        bool(np.isfinite(float_rate)), message="otc: the contract rate must be a finite number"
    )
    if float_rate <= -1:
        return _FLOAT_MINIMUM
    return float((1 + float_rate) ** years)
