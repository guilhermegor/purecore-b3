"""Market value of over-the-counter contracts, and the flow of their closeout.

Every matrix has a row per scenario and a column per day, from today (D+0) to D+T. Values are in
reais for one contract, to the side that gains with the underlying; a swap leg is what that leg is
worth.

References
----------
.. [1] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026. Swap, forward and flexible
   option risk formulas, p. 22-26; pricing, p. 43-62; barrier adjustment, p. 99-100.
.. [2] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.1 (c),
   p. 259-263. ``docs/method.md`` has the literal quote of each rule.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import inf, log

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.options import OptionTerms, _normal_cdf, option_premiums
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
_FLOAT_BETA = 0.5826
_FLOAT_EXPONENT = 300 * log(10)


@dataclass(frozen=True, kw_only=True)
class Barrier(metaclass=TypeChecker):
    """A knock-in or knock-out barrier.

    Attributes
    ----------
    level : float
        The barrier ``H``, as in the contract.
    is_down : bool
        Breached by a price at or below it (B3's ``eta = 1``), otherwise at or above.
    was_breached : bool
        Whether it was breached before today. It has no default, so that it is never forgotten.
    """

    level: float
    is_down: bool
    was_breached: bool


@dataclass(frozen=True, kw_only=True, eq=False)
class KnockMarket(metaclass=TypeChecker):
    """What a barrier price depends on, apart from the contract.

    Attributes
    ----------
    spot : NDArray[np.float64]
        Price of the underlying.
    rate : NDArray[np.float64]
        Interest rate, annual and continuously compounded: B3's ``i``.
    dividend : NDArray[np.float64]
        Yield, continuously compounded: the ``c`` of B3's Garman formula, p. 38.
    volatility : NDArray[np.float64]
        Annual volatility.
    years : float
        Term to maturity, in years of 252 business days.
    """

    spot: NDArray[np.float64]
    rate: NDArray[np.float64]
    dividend: NDArray[np.float64]
    volatility: NDArray[np.float64]
    years: float


@dataclass(frozen=True, kw_only=True, eq=False)
class FlexOption(metaclass=TypeChecker):
    """A flexible option.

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
        Trading sessions from today to maturity: the column of the maturity.
    rate_business_days : tuple[int, ...]
        Days of saque left to maturity on each column, as
        :attr:`~purecore_b3.calendar.CloseoutTerms.rate_business_days`. It has no default:
        around a holiday of the exchange only it is not the count of trading sessions.
    is_call : bool
        A call or a put.
    exchange_rate : NDArray[np.float64] | None
        Exchange rate of formulas ``184`` and ``185``.
    spread : NDArray[np.float64] | None
        Spread between the two carry rates of formula ``185``, continuously compounded.
    limit_barrier : float | None
        The limit (simple) barrier ``B``: above the strike for a call, below it for a put.
    knock_in : Barrier | None
        The barrier that brings the option into being.
    knock_out : Barrier | None
        The barrier that ends it.
    rebate : float
        B3's ``R``, paid by a knock barrier; only accepted with a notional of ``1``.
    """

    spot: NDArray[np.float64]
    rate: NDArray[np.float64]
    carry: NDArray[np.float64]
    volatility: NDArray[np.float64]
    strike: float
    notional: float
    days_to_maturity: int
    rate_business_days: tuple[int, ...]
    is_call: bool
    exchange_rate: NDArray[np.float64] | None = None
    spread: NDArray[np.float64] | None = None
    limit_barrier: float | None = None
    knock_in: Barrier | None = None
    knock_out: Barrier | None = None
    rebate: float = 0.0


@dataclass(frozen=True, kw_only=True, eq=False)
class BaseAhead(metaclass=TypeChecker):
    """A base date that has not come yet, for legs ``121`` and ``122``.

    Attributes
    ----------
    days : int
        Days of saque from today to the base date.
    rate : NDArray[np.float64]
        Interest factor for the term to the base date.
    """

    days: int
    rate: NDArray[np.float64]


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
    rate_business_days: tuple[int, ...],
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
    rate_business_days : tuple[int, ...]
        Days of saque left to maturity on each column, as
        :attr:`~purecore_b3.calendar.CloseoutTerms.rate_business_days`. It has no default:
        around a holiday of the exchange only it is not the count of trading sessions.

    Returns
    -------
    NDArray[np.float64]
        ``H x N x (S - K / i)``.
    """
    _check_matrices(spot, rate, helper)
    _check_forward(spot, helper, notional=notional, start_price=start_price)
    arr_left = _find_days_left(rate_business_days, columns=rate.shape[1])
    arr_rate = _factor_to_maturity(rate, days_left=arr_left)
    return helper * notional * (spot - start_price / arr_rate)


@type_checker
def fx_forward_values(
    *,
    spot: NDArray[np.float64],
    rate: NDArray[np.float64],
    carry: NDArray[np.float64],
    notional: float,
    start_price: float,
    rate_business_days: tuple[int, ...],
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
    rate_business_days : tuple[int, ...]
        Days of saque left to maturity on each column, as
        :attr:`~purecore_b3.calendar.CloseoutTerms.rate_business_days`. It has no default:
        around a holiday of the exchange only it is not the count of trading sessions.

    Returns
    -------
    NDArray[np.float64]
        ``N x (S / c - K / i)``.
    """
    _check_matrices(spot, rate, carry)
    _check_forward(spot, notional=notional, start_price=start_price)
    arr_left = _find_days_left(rate_business_days, columns=rate.shape[1])
    arr_rate = _factor_to_maturity(rate, days_left=arr_left)
    arr_carry = _factor_to_maturity(carry, days_left=arr_left)
    return notional * (spot / arr_carry - start_price / arr_rate)


@type_checker
def composed_forward_values(
    *,
    spot: NDArray[np.float64],
    helper: NDArray[np.float64],
    carry: NDArray[np.float64],
    spread: NDArray[np.float64],
    notional: float,
    start_price: float,
    rate_business_days: tuple[int, ...],
    is_inverse: bool,
) -> NDArray[np.float64]:
    """Return the value of a forward on a composed exchange rate, formula ``153`` or ``154``.

    It is the value to the side that receives the notional in the helper currency and pays the
    foreign one: formulas 2.5 c and d, p. 22-23, and 3.4 c and d, p. 54.

    Parameters
    ----------
    spot : NDArray[np.float64]
        Exchange rate ``S``: helper currency per foreign unit in ``153``, the inverse in ``154``.
    helper : NDArray[np.float64]
        Helper exchange rate ``H``, into reais.
    carry : NDArray[np.float64]
        Carry factor of the helper currency for the term left, ``c``.
    spread : NDArray[np.float64]
        Spread factor for the same term, ``s``.
    notional : float
        Notional, in the helper currency.
    start_price : float
        Rate agreed by the parties, ``S_start``.
    rate_business_days : tuple[int, ...]
        Days of saque left to maturity on each column.
    is_inverse : bool
        Formula ``154``.

    Returns
    -------
    NDArray[np.float64]
        ``H x N x (1/c - S / (S_start x c x s))``, or with ``S_start / S`` when inverse.
    """
    _check_matrices(spot, helper, carry, spread)
    _check_forward(spot, helper, notional=notional, start_price=start_price)
    require(start_price > 0, message="otc: a composed forward needs an agreed price above zero")
    arr_left = _find_days_left(rate_business_days, columns=spot.shape[1])
    arr_carry = _factor_to_maturity(carry, days_left=arr_left)
    arr_spread = _factor_to_maturity(spread, days_left=arr_left)
    arr_ratio = start_price / spot if is_inverse else spot / start_price
    return helper * notional * (1 - arr_ratio / arr_spread) / arr_carry


@type_checker
def prefixed_leg_values(
    *,
    rate: NDArray[np.float64],
    value: float,
    contract_rate: float,
    rate_business_days: tuple[int, ...],
    days_to_base: int = 0,
) -> NDArray[np.float64]:
    """Return the value of a fixed swap leg, formula ``121``.

    Parameters
    ----------
    rate : NDArray[np.float64]
        Interest factor for the swap's remaining term.
    value : float
        Updated base value of the leg today.
    contract_rate : float
        Annual rate agreed, such as ``0.12``.
    days_to_base : int
        Business days from today to a base date still ahead; ``0`` or less when it has passed.
    rate_business_days : tuple[int, ...]
        Days of saque left to maturity on each column, as
        :attr:`~purecore_b3.calendar.CloseoutTerms.rate_business_days`. It has no default:
        around a holiday of the exchange only it is not the count of trading sessions.

    Returns
    -------
    NDArray[np.float64]
        ``V0 x (1 + r) ^ ((T - T0) / 252) / i``.
    """
    _check_matrices(rate)
    arr_left = _find_days_left(rate_business_days, columns=rate.shape[1])
    _check_base_date(days_to_base, days_left=arr_left)
    arr_rate = _factor_to_maturity(rate, days_left=arr_left)
    int_term = int(arr_left[0]) - max(days_to_base, 0)
    float_growth = _grow(contract_rate, years=int_term / _INT_YEAR)
    return value * float_growth / arr_rate


@type_checker
def rate_leg_values(
    *,
    rate: NDArray[np.float64],
    index: NDArray[np.float64],
    value: float,
    contract_rate: float,
    percentage: float,
    rate_business_days: tuple[int, ...],
    base: BaseAhead | None = None,
) -> NDArray[np.float64]:
    """Return the value of a swap leg on an interest rate, formula ``122``.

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
    base : BaseAhead | None
        A base date still ahead; ``index`` is not read in that case. ``None`` once it has
        passed.
    rate_business_days : tuple[int, ...]
        Days of saque left to maturity on each column, as
        :attr:`~purecore_b3.calendar.CloseoutTerms.rate_business_days`. It has no default:
        around a holiday of the exchange only it is not the count of trading sessions.

    Returns
    -------
    NDArray[np.float64]
        The accrued base value, carried to maturity and discounted.
    """
    _check_matrices(rate, index)
    require(percentage >= 0, message="otc: the percentage cannot be negative")
    arr_left = _find_days_left(rate_business_days, columns=rate.shape[1])
    arr_rate = _factor_to_maturity(rate, days_left=arr_left)
    if base is not None:
        require(base.days > 0, message="otc: a base date ahead is after today")
        _check_base_date(base.days, days_left=arr_left)
        _check_matrices(rate, base.rate)
        require(bool((base.rate > 0).all()), message="otc: a rate or carry factor is not positive")
        int_term = int(arr_left[0]) - base.days
        arr_forward = _scale_rate(
            arr_rate / base.rate, days=np.asarray(int_term), percentage=percentage
        )
        return value * _grow(contract_rate, years=int_term / _INT_YEAR) * arr_forward / arr_rate
    arr_passed = arr_left[0] - arr_left
    arr_start = np.where(index[:, :1] == 0, _FLOAT_MINIMUM, index[:, :1])
    arr_accrued = _scale_rate(
        index / arr_start, days=np.maximum(arr_passed, 1), percentage=percentage
    )
    arr_accrued[:, 0] = 1.0
    arr_projected = _scale_rate(arr_rate, days=np.maximum(arr_left, 1), percentage=percentage)
    arr_projected[:, arr_left == 0] = 1.0
    float_growth = _grow(contract_rate, years=int(arr_left[0]) / _INT_YEAR)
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
    _check_knock_inputs(int_formula, cls_option=cls_option)
    arr_premium = _plain_premiums(
        int_formula, cls_option=cls_option, strike=cls_option.strike
    ) - _barrier_premiums(int_formula, cls_option=cls_option)
    if cls_option.knock_in is not None or cls_option.knock_out is not None:
        arr_premium = cls_option.notional * _knock_values(
            int_formula,
            cls_option=cls_option,
            arr_vanilla=arr_premium / cls_option.notional,
        )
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
    arr_left = _find_days_left(cls_option.rate_business_days, columns=arr_spot.shape[1])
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
                business_days=int(arr_left[int_day]),
                is_call=cls_option.is_call,
            ),
        )
        for int_day in range(arr_spot.shape[1])
    ]
    return np.stack(list_days, axis=1)


@type_checker
def adjust_barrier(
    level: float, *, spot: NDArray[np.float64], volatility: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return B3's ``H'``: the barrier moved away from the spot, for daily observation.

    Parameters
    ----------
    level : float
        The barrier ``H``.
    spot : NDArray[np.float64]
        Price of the underlying.
    volatility : NDArray[np.float64]
        Annual volatility.

    Returns
    -------
    NDArray[np.float64]
        ``H x e ^ (+-0.5826 x sigma x sqrt(1 / 252))``.
    """
    arr_shift = _FLOAT_BETA * volatility * np.sqrt(1 / _INT_YEAR)
    return level * np.exp(np.where(level > spot, arr_shift, -arr_shift))


@type_checker
def knock_premiums(
    cls_market: KnockMarket,
    *,
    strike: float,
    level: NDArray[np.float64],
    is_down: bool,
    is_call: bool,
    rebate: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return the knock-in and knock-out premiums of one unit, with the barrier not breached.

    The barrier is used as given: B3's adjustment is :func:`adjust_barrier`.

    Parameters
    ----------
    cls_market : KnockMarket
        The market on one day.
    strike : float
        Exercise price.
    level : NDArray[np.float64]
        The barrier in each scenario.
    is_down : bool
        A barrier below the spot.
    is_call : bool
        A call or a put.
    rebate : float
        B3's ``R``.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64]]
        Knock-in and knock-out.
    """
    with np.errstate(divide="ignore", invalid="ignore", over="ignore", under="ignore"):
        dict_terms = _knock_terms(
            cls_market,
            strike=strike,
            level=level,
            float_eta=1.0 if is_down else -1.0,
            float_phi=1.0 if is_call else -1.0,
            rebate=rebate,
        )
        arr_beyond = (1.0 if is_down else -1.0) * (strike - level) > 0
        return _select_knock(dict_terms, arr_beyond=arr_beyond, is_same=is_down == is_call)


@type_checker
def _select_knock(
    dict_terms: dict[str, NDArray[np.float64]], *, arr_beyond: NDArray[np.bool_], is_same: bool
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return the sums of B3's table, p. 57.

    Parameters
    ----------
    dict_terms : dict[str, NDArray[np.float64]]
        The variables ``A`` to ``F``.
    arr_beyond : NDArray[np.bool_]
        Whether ``eta x (K - H)`` is positive.
    is_same : bool
        Whether ``eta`` equals ``phi``.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64]]
        Knock-in and knock-out.
    """
    arr_a, arr_b, arr_c, arr_d, arr_e, arr_f = (dict_terms[str_name] for str_name in "ABCDEF")
    if is_same:
        return (
            np.where(arr_beyond, arr_c + arr_e, arr_a - arr_b + arr_d + arr_e),
            np.where(arr_beyond, arr_a - arr_c + arr_f, arr_b - arr_d + arr_f),
        )
    return (
        np.where(arr_beyond, arr_b - arr_c + arr_d + arr_e, arr_a + arr_e),
        np.where(arr_beyond, arr_a - arr_b + arr_c - arr_d + arr_f, arr_f),
    )


@type_checker
def _knock_terms(
    cls_market: KnockMarket,
    *,
    strike: float,
    level: NDArray[np.float64],
    float_eta: float,
    float_phi: float,
    rebate: float,
) -> dict[str, NDArray[np.float64]]:
    """Return B3's auxiliary variables, p. 57-58, with ``c`` as the yield.

    Parameters
    ----------
    cls_market : KnockMarket
        The market on one day.
    strike : float
        Exercise price.
    level : NDArray[np.float64]
        The barrier.
    float_eta : float
        ``1`` down, ``-1`` up.
    float_phi : float
        ``1`` call, ``-1`` put.
    rebate : float
        B3's ``R``.

    Returns
    -------
    dict[str, NDArray[np.float64]]
        ``A`` to ``F``.
    """
    arr_deviation = cls_market.volatility * np.sqrt(cls_market.years)
    arr_mu = (cls_market.rate - cls_market.dividend - cls_market.volatility**2 / 2) / (
        cls_market.volatility**2
    )
    dict_points = _knock_points(cls_market, strike=strike, level=level)
    dict_points = {
        str_name: arr_point + (1 + arr_mu) * arr_deviation
        for str_name, arr_point in (
            (str_name, arr_log / arr_deviation) for str_name, arr_log in dict_points.items()
        )
    }
    arr_ratio = level / cls_market.spot
    arr_mu_lim, arr_lambda_lim, arr_lambda = _limit_exponents(
        cls_market, arr_mu=arr_mu, arr_log=np.log(arr_ratio), rebate=rebate
    )
    dict_values = {
        "forward": float_phi * cls_market.spot * np.exp(-cls_market.dividend * cls_market.years),
        "strike": float_phi * strike * np.exp(-cls_market.rate * cls_market.years),
        "high": arr_ratio ** (2 * (arr_mu_lim + 1)),
        "low": arr_ratio ** (2 * arr_mu_lim),
        "deviation": arr_deviation,
    }
    arr_z = np.log(arr_ratio) / arr_deviation + arr_lambda * arr_deviation
    arr_e = (
        rebate
        * np.exp(-cls_market.rate * cls_market.years)
        * (
            _normal_cdf(float_eta * (dict_points["x2"] - arr_deviation))
            - dict_values["low"] * _normal_cdf(float_eta * (dict_points["y2"] - arr_deviation))
        )
    )
    arr_f = rebate * (
        arr_ratio ** (arr_mu_lim + arr_lambda_lim) * _normal_cdf(float_eta * arr_z)
        + arr_ratio ** (arr_mu_lim - arr_lambda_lim)
        * _normal_cdf(float_eta * (arr_z - 2 * arr_lambda * arr_deviation))
    )
    return {
        **_premium_terms(dict_points, dict_values=dict_values, eta=float_eta, phi=float_phi),
        "E": arr_e,
        "F": arr_f,
    }


@type_checker
def _knock_points(
    cls_market: KnockMarket, *, strike: float, level: NDArray[np.float64]
) -> dict[str, NDArray[np.float64]]:
    """Return the logarithms of ``x1``, ``x2``, ``y1`` and ``y2``.

    Parameters
    ----------
    cls_market : KnockMarket
        The market on one day.
    strike : float
        Exercise price.
    level : NDArray[np.float64]
        The barrier.

    Returns
    -------
    dict[str, NDArray[np.float64]]
        ``ln(S / K)``, ``ln(S / H)``, ``ln(H^2 / (S K))`` and ``ln(H / S)``.
    """
    arr_spot = cls_market.spot
    return {
        "x1": np.log(arr_spot / strike),
        "x2": np.log(arr_spot / level),
        "y1": np.log(level**2 / (arr_spot * strike)),
        "y2": np.log(level / arr_spot),
    }


@type_checker
def _premium_terms(
    dict_points: dict[str, NDArray[np.float64]],
    *,
    dict_values: dict[str, NDArray[np.float64]],
    eta: float,
    phi: float,
) -> dict[str, NDArray[np.float64]]:
    """Return ``A`` and ``B``, at the price, and ``C`` and ``D``, reflected on the barrier.

    Parameters
    ----------
    dict_points : dict[str, NDArray[np.float64]]
        ``x1``, ``x2``, ``y1`` and ``y2``.
    dict_values : dict[str, NDArray[np.float64]]
        Discounted spot and strike, the two powers of ``H / S``, and ``sigma x sqrt(T)``.
    eta : float
        ``1`` down, ``-1`` up.
    phi : float
        ``1`` call, ``-1`` put.

    Returns
    -------
    dict[str, NDArray[np.float64]]
        The four.
    """
    arr_deviation = dict_values["deviation"]
    return {
        str_name: dict_values["forward"] * arr_high * _normal_cdf(float_sign * dict_points[str_x])
        - dict_values["strike"]
        * arr_low
        * _normal_cdf(float_sign * (dict_points[str_x] - arr_deviation))
        for str_name, str_x, float_sign, arr_high, arr_low in (
            ("A", "x1", phi, 1.0, 1.0),
            ("B", "x2", phi, 1.0, 1.0),
            ("C", "y1", eta, dict_values["high"], dict_values["low"]),
            ("D", "y2", eta, dict_values["high"], dict_values["low"]),
        )
    }


@type_checker
def _limit_exponents(
    cls_market: KnockMarket,
    *,
    arr_mu: NDArray[np.float64],
    arr_log: NDArray[np.float64],
    rebate: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    """Return ``mu_lim``, ``lambda_lim`` and ``lambda``, which keep the powers finite, p. 58.

    Parameters
    ----------
    cls_market : KnockMarket
        The market on one day.
    arr_mu : NDArray[np.float64]
        ``mu``.
    arr_log : NDArray[np.float64]
        ``ln(H / S)``.
    rebate : float
        B3's ``R``; only its terms use ``lambda``.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]
        The three.
    """
    arr_square = arr_mu**2 + 2 * cls_market.rate / cls_market.volatility**2
    _refuse_uncovered(
        dict_problems={
            "a rebate with a rate so negative that lambda has no value is not covered": (
                rebate != 0 and bool((arr_square < 0).any())
            )
        }
    )
    arr_lambda = np.sqrt(np.maximum(arr_square, 0.0))
    arr_up = (arr_log > 0) & (arr_mu > 0)
    arr_down = (arr_log < 0) & (arr_mu < 0)
    arr_cap = _FLOAT_EXPONENT / (2 * arr_log)
    arr_mu_lim = np.where(arr_up, np.minimum(arr_mu, arr_cap), arr_mu)
    arr_mu_lim = np.where(arr_down, np.maximum(arr_mu, arr_cap), arr_mu_lim)
    arr_bound = np.abs(_FLOAT_EXPONENT / arr_log)
    arr_lambda_lim = np.minimum(arr_lambda, arr_bound)
    arr_tighter = np.minimum(arr_lambda_lim, np.abs(_FLOAT_EXPONENT / arr_log - arr_mu_lim))
    return arr_mu_lim, np.where(arr_up | arr_down, arr_tighter, arr_lambda_lim), arr_lambda


@type_checker
def _knock_values(
    int_formula: int, *, cls_option: FlexOption, arr_vanilla: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the value of one unit of an option with a knock barrier, on every day.

    Once the knock-out is breached the value is the rebate. Before the knock-in is breached it
    is the waiting value, and after it the active one.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.
    arr_vanilla : NDArray[np.float64]
        Value of one unit with no knock barrier.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    arr_spot = _underlying(int_formula, cls_option=cls_option)
    arr_out = _breached(cls_option.knock_out, arr_spot=arr_spot, is_absent=False)
    arr_in = _breached(cls_option.knock_in, arr_spot=arr_spot, is_absent=True)
    list_days = [
        _knock_day(
            int_formula,
            cls_option=cls_option,
            arr_vanilla=arr_vanilla[:, int_day],
            arr_spot=arr_spot[:, int_day],
            int_day=int_day,
        )
        for int_day in range(arr_spot.shape[1])
    ]
    arr_active = np.stack([tuple_day[0] for tuple_day in list_days], axis=1)
    arr_waiting = np.stack([tuple_day[1] for tuple_day in list_days], axis=1)
    arr_values = np.where(arr_out, cls_option.rebate, np.where(arr_in, arr_active, arr_waiting))
    require(bool(np.isfinite(arr_values).all()), message="otc: a barrier price is not finite")
    return arr_values


@type_checker
def _underlying(int_formula: int, *, cls_option: FlexOption) -> NDArray[np.float64]:
    """Return the price the option and its barriers are on: ``S x H`` in formula ``185``.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    arr_helper = cls_option.exchange_rate if int_formula == _INT_COMPOSED else None
    return cls_option.spot * _or_ones(arr_helper, like=cls_option.spot)


@type_checker
def _dividend(int_formula: int, *, cls_option: FlexOption) -> NDArray[np.float64]:
    """Return the yield each formula passes to Garman's, p. 24-26.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.

    Returns
    -------
    NDArray[np.float64]
        ``c``, zero, ``i``, or ``c + s``.
    """
    arr_spread = 0.0 if cls_option.spread is None else cls_option.spread
    dict_yields = {
        181: cls_option.carry,
        182: np.zeros_like(cls_option.carry),
        183: cls_option.rate,
        184: cls_option.rate,
        _INT_COMPOSED: cls_option.carry + arr_spread,
    }
    return dict_yields[int_formula]


@type_checker
def _breached(
    cls_barrier: Barrier | None, *, arr_spot: NDArray[np.float64], is_absent: bool
) -> NDArray[np.bool_]:
    """Return whether the barrier has been breached by each day, p. 57.

    Parameters
    ----------
    cls_barrier : Barrier | None
        The barrier.
    arr_spot : NDArray[np.float64]
        Price of the underlying.
    is_absent : bool
        The answer when there is no such barrier.

    Returns
    -------
    NDArray[np.bool_]
        A row per scenario and a column per day.
    """
    if cls_barrier is None:
        return np.full(arr_spot.shape, is_absent)
    arr_beyond = reaches_barrier(arr_spot, level=cls_barrier.level, is_down=cls_barrier.is_down)
    return np.logical_or.accumulate(arr_beyond, axis=1) | cls_barrier.was_breached


@type_checker
def reaches_barrier(
    arr_price: NDArray[np.float64], *, level: float, is_down: bool
) -> NDArray[np.bool_]:
    """Return where a price is at or beyond a barrier, p. 57.

    Parameters
    ----------
    arr_price : NDArray[np.float64]
        Price the barrier is on.
    level : float
        The barrier.
    is_down : bool
        At or below it, otherwise at or above.

    Returns
    -------
    NDArray[np.bool_]
        The shape of the prices.
    """
    return arr_price <= level if is_down else arr_price >= level


@type_checker
def _knock_day(
    int_formula: int,
    *,
    cls_option: FlexOption,
    arr_vanilla: NDArray[np.float64],
    arr_spot: NDArray[np.float64],
    int_day: int,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return the active and waiting values of one day.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.
    arr_vanilla : NDArray[np.float64]
        Value of one unit with no knock barrier.
    arr_spot : NDArray[np.float64]
        Price of the underlying.
    int_day : int
        Column.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64]]
        Active and waiting; at maturity the payoff and the rebate of an unbreached knock-in.
    """
    int_left = int(
        _find_days_left(cls_option.rate_business_days, columns=cls_option.spot.shape[1])[int_day]
    )
    if int_left <= 0:
        return arr_vanilla, np.full_like(arr_vanilla, cls_option.rebate)
    cls_market = KnockMarket(
        spot=arr_spot,
        rate=cls_option.rate[:, int_day],
        dividend=_dividend(int_formula, cls_option=cls_option)[:, int_day],
        volatility=cls_option.volatility[:, int_day],
        years=int_left / _INT_YEAR,
    )
    return (
        _active_value(cls_option, cls_market=cls_market, arr_vanilla=arr_vanilla),
        _waiting_value(cls_option, cls_market=cls_market),
    )


@type_checker
def _knock_quote(
    cls_market: KnockMarket,
    *,
    cls_barrier: Barrier,
    strike: float,
    is_call: bool,
    rebate: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return knock-in and knock-out at the adjusted barrier.

    Parameters
    ----------
    cls_market : KnockMarket
        The market on one day.
    cls_barrier : Barrier
        The barrier.
    strike : float
        Exercise price.
    is_call : bool
        A call or a put.
    rebate : float
        B3's ``R``.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64]]
        Knock-in and knock-out.
    """
    return knock_premiums(
        cls_market,
        strike=strike,
        level=adjust_barrier(
            cls_barrier.level, spot=cls_market.spot, volatility=cls_market.volatility
        ),
        is_down=cls_barrier.is_down,
        is_call=is_call,
        rebate=rebate,
    )


@type_checker
def _active_value(
    cls_option: FlexOption, *, cls_market: KnockMarket, arr_vanilla: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the value once the knock-in no longer matters, formulas 3.5 c and e.

    Parameters
    ----------
    cls_option : FlexOption
        The option.
    cls_market : KnockMarket
        The market on one day.
    arr_vanilla : NDArray[np.float64]
        Value of one unit with no knock barrier.

    Returns
    -------
    NDArray[np.float64]
        The option with no knock barrier, or the knock-out less the one struck at the limit.
    """
    if cls_option.knock_out is None:
        return arr_vanilla
    return _knock_quote(
        cls_market,
        cls_barrier=cls_option.knock_out,
        strike=cls_option.strike,
        is_call=cls_option.is_call,
        rebate=cls_option.rebate,
    )[1] - _limit_part(cls_option, cls_market=cls_market, cls_barrier=cls_option.knock_out, side=1)


@type_checker
def _limit_part(
    cls_option: FlexOption, *, cls_market: KnockMarket, cls_barrier: Barrier, side: int
) -> NDArray[np.float64]:
    """Return what the limit barrier takes away: the same option struck at it, with no rebate.

    Parameters
    ----------
    cls_option : FlexOption
        The option.
    cls_market : KnockMarket
        The market on one day.
    cls_barrier : Barrier
        The knock barrier.
    side : int
        ``0`` for knock-in, ``1`` for knock-out.

    Returns
    -------
    NDArray[np.float64]
        Zero with no limit barrier.
    """
    if cls_option.limit_barrier is None:
        return np.zeros_like(cls_market.spot)
    return _knock_quote(
        cls_market,
        cls_barrier=cls_barrier,
        strike=cls_option.limit_barrier,
        is_call=cls_option.is_call,
        rebate=0.0,
    )[side]


@type_checker
def _waiting_value(cls_option: FlexOption, *, cls_market: KnockMarket) -> NDArray[np.float64]:
    """Return the value while the knock-in has not been breached, formulas 3.5 c, d, f and g.

    With a knock-out on the other side of the knock-in, B3's formula leaves the knock-out out.

    Parameters
    ----------
    cls_option : FlexOption
        The option.
    cls_market : KnockMarket
        The market on one day.

    Returns
    -------
    NDArray[np.float64]
        The waiting value; zero when there is nothing to wait for.
    """
    cls_in = cls_option.knock_in
    if cls_in is None or cls_in.was_breached:
        return np.zeros_like(cls_market.spot)
    arr_value = _knock_quote(
        cls_market,
        cls_barrier=cls_in,
        strike=cls_option.strike,
        is_call=cls_option.is_call,
        rebate=cls_option.rebate,
    )[0] - _limit_part(cls_option, cls_market=cls_market, cls_barrier=cls_in, side=0)
    return arr_value - _knock_out_of_a_knock_in(cls_option, cls_market=cls_market, cls_in=cls_in)


@type_checker
def _knock_out_of_a_knock_in(
    cls_option: FlexOption, *, cls_market: KnockMarket, cls_in: Barrier
) -> NDArray[np.float64]:
    """Return what a knock-out on the same side takes from a waiting knock-in, p. 60-61.

    Parameters
    ----------
    cls_option : FlexOption
        The option.
    cls_market : KnockMarket
        The market on one day.
    cls_in : Barrier
        The knock-in.

    Returns
    -------
    NDArray[np.float64]
        The three terms of B3's formula after the first; with no rebate, the last two cancel.
        Zero with no knock-out on the side of the knock-in.
    """
    cls_out = cls_option.knock_out
    if cls_out is None or cls_out.is_down != cls_in.is_down:
        return np.zeros_like(cls_market.spot)
    float_phi = 1.0 if cls_option.is_call else -1.0
    float_shifted = cls_option.strike + cls_option.rebate * float_phi
    require(float_shifted > 0, message="otc: the strike moved by the rebate is not positive")
    dict_terms = {
        str_name: _knock_quote(
            cls_market, cls_barrier=cls_out, strike=strike, is_call=is_call, rebate=0.0
        )[0]
        for str_name, strike, is_call in (
            ("first", float_shifted, cls_option.is_call),
            ("second", float_shifted, not cls_option.is_call),
            ("third", cls_option.strike, not cls_option.is_call),
        )
    }
    return (
        dict_terms["first"]
        - _limit_part(cls_option, cls_market=cls_market, cls_barrier=cls_out, side=0)
        - dict_terms["second"]
        + dict_terms["third"]
    )


@type_checker
def _check_knock_inputs(int_formula: int, *, cls_option: FlexOption) -> None:
    """Refuse barriers that make no sense, and a rebate B3's pages do not agree on.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.
    """
    cls_in, cls_out = cls_option.knock_in, cls_option.knock_out
    list_barriers = [cls_barrier for cls_barrier in (cls_in, cls_out) if cls_barrier is not None]
    bool_knock = bool(list_barriers)
    dict_valid = {
        "otc: a barrier level must be positive and finite": all(
            0 < cls_barrier.level < inf for cls_barrier in list_barriers
        ),
        "otc: the rebate must be zero or more, and finite": 0 <= cls_option.rebate < inf,
        "otc: a rebate needs a knock barrier": bool_knock or cls_option.rebate == 0,
        "otc: a barrier price needs a positive volatility": (
            not bool_knock or bool((cls_option.volatility > 0).all())
        ),
        "otc: a barrier price needs a positive strike": not bool_knock or cls_option.strike > 0,
        "otc: the underlying must be positive": bool(
            (_underlying(int_formula, cls_option=cls_option) > 0).all()
        ),
    }
    for str_message, bool_valid in dict_valid.items():
        require(bool_valid, message=str_message)
    bool_waiting_limit = (
        cls_option.limit_barrier is not None and cls_in is not None and not cls_in.was_breached
    )
    _refuse_uncovered(
        dict_problems={
            "a rebate with a notional other than 1 is not covered": (
                cls_option.rebate != 0 and cls_option.notional != 1
            ),
            "a rebate with a limit barrier and a knock-in not yet breached is not covered": (
                cls_option.rebate != 0 and bool_waiting_limit
            ),
            "a knock-out reached before the knock-in of the same side is not covered": (
                _is_out_first(cls_in, cls_out=cls_out)
            ),
        }
    )


@type_checker
def _is_out_first(cls_in: Barrier | None, *, cls_out: Barrier | None) -> bool:
    """Return whether the price reaches the knock-out before the knock-in of the same side.

    Parameters
    ----------
    cls_in : Barrier | None
        Knock-in.
    cls_out : Barrier | None
        Knock-out.

    Returns
    -------
    bool
        ``False`` unless both exist, on the same side.
    """
    if cls_in is None or cls_out is None or cls_in.is_down != cls_out.is_down:
        return False
    return (1 if cls_in.is_down else -1) * (cls_in.level - cls_out.level) <= 0


@type_checker
def transfer_flows(
    values: NDArray[np.float64],
    *,
    days_to_maturity: int,
    rate_business_days: tuple[int, ...],
    minimum_closeout_day: int,
    settlement_days: int,
    is_option: bool,
    reaches_maturity: bool = True,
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
    rate_business_days : tuple[int, ...]
        Days of saque left to maturity on each column.
    minimum_closeout_day : int
        First day of the closeout on which it can be transferred.
    settlement_days : int
        Days between the transfer and its payment.
    is_option : bool
        A flexible option, which matures first whenever it matures by D+T.
    reaches_maturity : bool
        ``False`` when a barrier ends the contract first in every scenario, so that the payoff
        of the maturity is never read.

    Returns
    -------
    NDArray[np.float64]
        A column per day from D+1.

    Raises
    ------
    UncoveredPositionError
        If it cannot be transferred by D+T, or a swap or forward matures after the transfer day
        and by D+T, or the maturity is paid and has no trading session.
    """
    _check_matrices(values)
    require(
        days_to_maturity > 0 and minimum_closeout_day > 0 and settlement_days >= 0,
        message="otc: days must be positive, and the settlement lag cannot be negative",
    )
    int_horizon = values.shape[1] - 1
    bool_matures = _is_paid_at_maturity(
        days_to_maturity,
        horizon=int_horizon,
        minimum_closeout_day=minimum_closeout_day,
        is_option=is_option,
    )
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
    arr_left = _find_days_left(rate_business_days, columns=values.shape[1])
    _refuse_uncovered(
        dict_problems={
            "a maturity with no trading session, whose payoff is not on a column, "
            "is not covered": bool_matures
            and reaches_maturity
            and bool(arr_left[days_to_maturity] > 0)
        }
    )
    int_priced, int_paid = find_closing_days(
        days_to_maturity,
        horizon=int_horizon,
        minimum_closeout_day=minimum_closeout_day,
        settlement_days=settlement_days,
        is_option=is_option,
    )
    arr_flows = np.zeros((values.shape[0], int_horizon))
    arr_flows[:, int_paid - 1] = values[:, int_priced]
    return arr_flows


@type_checker
def _is_paid_at_maturity(
    days_to_maturity: int, *, horizon: int, minimum_closeout_day: int, is_option: bool
) -> bool:
    """Return whether the maturity comes before the contract is transferred.

    Parameters
    ----------
    days_to_maturity : int
        Business days from today to maturity.
    horizon : int
        Last day of the closeout.
    minimum_closeout_day : int
        First day of the closeout on which it can be transferred.
    is_option : bool
        A flexible option, which matures first whenever it matures by D+T.

    Returns
    -------
    bool
        It does.
    """
    return days_to_maturity <= (horizon if is_option else minimum_closeout_day)


@type_checker
def find_closing_days(
    days_to_maturity: int,
    *,
    horizon: int,
    minimum_closeout_day: int,
    settlement_days: int,
    is_option: bool,
) -> tuple[int, int]:
    """Return the day a contract is priced to be closed, and the day that is paid.

    Parameters
    ----------
    days_to_maturity : int
        Business days from today to maturity.
    horizon : int
        Last day of the closeout.
    minimum_closeout_day : int
        First day of the closeout on which it can be transferred.
    settlement_days : int
        Days between the transfer and its payment.
    is_option : bool
        A flexible option.

    Returns
    -------
    tuple[int, int]
        The column of the value, and the day of the payment. One after D+T stays on D+T.
    """
    bool_matures = _is_paid_at_maturity(
        days_to_maturity,
        horizon=horizon,
        minimum_closeout_day=minimum_closeout_day,
        is_option=is_option,
    )
    int_priced = days_to_maturity if bool_matures else minimum_closeout_day
    int_lag = _INT_OPTION_MATURITY_LAG * is_option if bool_matures else settlement_days
    return int_priced, min(int_priced + int_lag, horizon)


@type_checker
def flexible_option_flows(
    int_formula: int,
    *,
    cls_option: FlexOption,
    minimum_closeout_day: int,
    settlement_days: int,
) -> NDArray[np.float64]:
    """Return the one flow that closes a flexible option in each scenario, p. 260-263.

    A knock-out reached by the day the contract would otherwise be priced ends it there, and the
    rebate is paid on the next day. Without one, :func:`transfer_flows` applies: the maturity,
    paying the intrinsic value or the rebate of a knock-in never reached, or the transfer.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option, with scenarios from D+0 to D+T.
    minimum_closeout_day : int
        First day of the closeout on which it can be transferred.
    settlement_days : int
        Days between the transfer and its payment.

    Returns
    -------
    NDArray[np.float64]
        A column per day from D+1.

    Raises
    ------
    UncoveredPositionError
        If the knock-out was breached before today: the rebate was due by today, and the
        contract has nothing left to close.
    """
    cls_out = cls_option.knock_out
    _refuse_uncovered(
        dict_problems={
            "an option knocked out before today is not covered: leave it out": (
                cls_out is not None and cls_out.was_breached
            )
        }
    )
    arr_values = flexible_option_values(int_formula, cls_option=cls_option)
    arr_out = _breached(
        cls_option.knock_out,
        arr_spot=_underlying(int_formula, cls_option=cls_option),
        is_absent=False,
    )
    int_horizon = arr_values.shape[1] - 1
    int_maturity = cls_option.days_to_maturity
    int_priced = int_maturity if int_maturity <= int_horizon else minimum_closeout_day
    arr_rows = np.flatnonzero(arr_out[:, : int_priced + 1].any(axis=1))
    arr_days = arr_out[arr_rows].argmax(axis=1)
    arr_paid = np.minimum(arr_days + _INT_OPTION_MATURITY_LAG, int_horizon)
    arr_flows = transfer_flows(
        arr_values,
        days_to_maturity=int_maturity,
        rate_business_days=cls_option.rate_business_days,
        minimum_closeout_day=minimum_closeout_day,
        settlement_days=settlement_days,
        is_option=True,
        reaches_maturity=len(arr_rows) < len(arr_values),
    )
    arr_flows[arr_rows] = 0.0
    arr_flows[arr_rows, arr_paid - 1] = arr_values[arr_rows, arr_days]
    return arr_flows


@type_checker
def _check_forward(*arr_prices: NDArray[np.float64], notional: float, start_price: float) -> None:
    """Refuse prices, exchange rates or a notional that would erase or reverse a forward.

    Parameters
    ----------
    *arr_prices : NDArray[np.float64]
        Price of the underlying, and the helper exchange rate when there is one.
    notional : float
        Notional.
    start_price : float
        Price agreed by the parties.
    """
    require(
        all(bool((arr_price > 0).all()) for arr_price in arr_prices),
        message="otc: a price or exchange rate is not positive",
    )
    require(
        0 < notional < inf and 0 <= start_price < inf,
        message="otc: the notional must be positive, and the agreed price zero or more",
    )


@type_checker
def _check_base_date(days_to_base: int, *, days_left: NDArray[np.int64]) -> None:
    """Refuse a base date after maturity, or one that falls inside the closeout.

    Parameters
    ----------
    days_to_base : int
        Business days from today to the base date.
    days_left : NDArray[np.int64]
        Days of saque left on each column.
    """
    require(
        bool(days_to_base < days_left[0]),
        message="otc: the maturity comes after the base date",
    )
    _refuse_uncovered(
        dict_problems={
            "a swap whose base date falls inside the closeout is not covered": (
                0 < days_to_base <= int(days_left[0] - days_left[-1])
            )
        }
    )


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
        cls_option.volatility,
    )
    require(cls_option.days_to_maturity > 0, message="otc: days to maturity must be positive")
    require(
        bool((_or_ones(cls_option.exchange_rate, like=cls_option.spot) > 0).all()),
        message="otc: an exchange rate is not positive",
    )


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
        and list(tuple_days) == sorted({252: tuple_days}.get(day_base, set(tuple_days))),
        message="otc: elapsed days need one number per column, from 0, that grows on 360 days "
        "and does not fall on 252",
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
def _find_days_left(rate_business_days: tuple[int, ...], *, columns: int) -> NDArray[np.int64]:
    """Return the days of saque left to maturity on each column, once checked.

    Parameters
    ----------
    rate_business_days : tuple[int, ...]
        The caller's count.
    columns : int
        Days of the scenarios, from D+0.

    Returns
    -------
    NDArray[np.int64]
        A number per column, zero from the maturity on.
    """
    arr_left = np.asarray(rate_business_days, dtype=np.int64)
    require(
        len(rate_business_days) == columns
        and rate_business_days[0] > 0
        and bool((arr_left >= 0).all())
        and bool((np.diff(arr_left) <= 0).all()),
        message="otc: days of saque need one number per column, from a positive one, not rising",
    )
    return arr_left


@type_checker
def _factor_to_maturity(
    arr_factor: NDArray[np.float64], *, days_left: NDArray[np.int64]
) -> NDArray[np.float64]:
    """Return a rate or carry factor, which is one once no term is left.

    Parameters
    ----------
    arr_factor : NDArray[np.float64]
        Factor for the remaining term.
    days_left : NDArray[np.int64]
        Days of saque left on each column.

    Returns
    -------
    NDArray[np.float64]
        The factor, one from the maturity day on.
    """
    require(bool((arr_factor > 0).all()), message="otc: a rate or carry factor is not positive")
    return np.where(days_left == 0, 1.0, arr_factor)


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
