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

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.options import OptionTerms, option_premiums
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError


_FLOAT_MINIMUM = 1e-7
_INT_YEAR = 252
_INT_OPTION_MATURITY_LAG = 1
_DICT_FLEXIBLE = {181: 60, 182: 61, 183: 62, 184: 62}


@dataclass(frozen=True, kw_only=True, eq=False)
class FlexOption(metaclass=TypeChecker):
    """A flexible option with no barrier.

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
        Exchange rate of formula ``184``.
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
    """Return the premium of a flexible option with no barrier, formulas ``181`` to ``184``.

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
        If the formula is not one of the four.
    """
    if int_formula not in _DICT_FLEXIBLE:
        raise UncoveredPositionError(f"flexible option formula {int_formula} is not covered")
    arr_converter = _converter(int_formula, cls_option=cls_option)
    _check_matrices(cls_option.spot, arr_converter)
    require(cls_option.days_to_maturity > 0, message="otc: days to maturity must be positive")
    list_days = [
        option_premiums(
            _DICT_FLEXIBLE[int_formula],
            cls_terms=OptionTerms(
                spot=cls_option.spot[:, int_day],
                rate=cls_option.rate[:, int_day],
                carry=cls_option.carry[:, int_day],
                volatility=cls_option.volatility[:, int_day],
                strike=cls_option.strike,
                multiplier=cls_option.notional,
                business_days=max(cls_option.days_to_maturity - int_day, 0),
                is_call=cls_option.is_call,
            ),
        )
        for int_day in range(cls_option.spot.shape[1])
    ]
    return np.stack(list_days, axis=1) * arr_converter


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
    _check_transfer(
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
def _check_transfer(*, dict_problems: dict[str, bool]) -> None:
    """Refuse a closeout the documents do not describe.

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
def _converter(int_formula: int, *, cls_option: FlexOption) -> NDArray[np.float64]:
    """Return what turns the premium into reais.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_option : FlexOption
        The option.

    Returns
    -------
    NDArray[np.float64]
        The exchange rate of formula ``184``, and one for the others.
    """
    require(
        (cls_option.exchange_rate is not None) == (int_formula == 184),  # noqa: PLR2004
        message="otc: the exchange rate goes with formula 184, and only with it",
    )
    if cls_option.exchange_rate is None:
        return np.ones_like(cls_option.spot)
    return cls_option.exchange_rate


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
