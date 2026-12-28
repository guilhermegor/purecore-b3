"""Daily adjustment of a futures contract in every scenario.

References
----------
.. [1] B3. *CORE – Fórmulas e Mapeamentos*, v1.19, March 2025. Risk formulas 1 (p. 4), 6 (p. 6),
   8 (p. 10) and 10 (p. 11); pricing formulas, p. 32-36.
   https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=4

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import Future, Scenarios


_INT_UNDERLYING = 0
_INT_RATE = 1
_INT_CARRY = 2
_INT_FORWARD = 7
_INT_SPOT_INDEX = 9
_FLOAT_MINIMUM = 1e-7
_TUPLE_POSITIVE = (_INT_RATE, _INT_CARRY)

_Levels = Mapping[int, NDArray[np.float64]]


@type_checker
def daily_adjustments(cls_future: Future, *, cls_scenarios: Scenarios) -> NDArray[np.float64]:
    """Return what one contract gains or loses on each day of the closeout.

    Parameters
    ----------
    cls_future : Future
        The contract.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        Reais per contract: a row per scenario, and a column per day from D+1.

    Raises
    ------
    UncoveredPositionError
        If this version does not have the contract's risk formula, or the contract declares
        independent a term that does not multiply the price.
    """
    check_coverage(cls_future)
    tuple_qualifiers, fn_adjust = _DICT_FORMULAS[cls_future.formula_id]
    dict_levels = {
        int_qualifier: _factor_levels(
            cls_future, int_qualifier=int_qualifier, cls_scenarios=cls_scenarios
        )
        for int_qualifier in tuple_qualifiers
    }
    _check_underlying_sign(cls_future, dict_levels=dict_levels)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        arr_adjustments = (
            fn_adjust(dict_levels) * float(cls_future.multiplier) * float(cls_future.trading_unit)
        )
    require(
        bool(np.isfinite(arr_adjustments).all()),
        message=f"{cls_future.symbol}: an amount is too large",
    )
    return arr_adjustments


@type_checker
def check_coverage(cls_future: Future) -> None:
    """Refuse a risk formula or an independent term this version does not have.

    Parameters
    ----------
    cls_future : Future
        The contract.

    Raises
    ------
    UncoveredPositionError
        If the formula is not covered, or an independent term does not multiply the price.
    """
    if cls_future.formula_id not in _DICT_FORMULAS:
        raise UncoveredPositionError(
            f"{cls_future.symbol}: risk formula {cls_future.formula_id} is not covered"
        )
    _check_independent_terms(cls_future)


@type_checker
def _check_independent_terms(cls_future: Future) -> None:
    """Refuse an independent factor in a term that does not multiply the price.

    Equation 7.45 gives a long position the inferior envelope, which is its losing side only when
    the price rises with the factor.

    Parameters
    ----------
    cls_future : Future
        The contract, of a covered formula.

    Raises
    ------
    UncoveredPositionError
        If a declared qualifier divides the price, or its effect is not known.
    """
    set_others = cls_future.independent_factors - _DICT_MULTIPLYING.get(
        cls_future.formula_id, frozenset()
    )
    if set_others:
        raise UncoveredPositionError(
            f"{cls_future.symbol}: an independent factor in a term that does not multiply the "
            f"price is not covered: qualifiers {sorted(set_others)}"
        )


@type_checker
def _check_underlying_sign(cls_future: Future, *, dict_levels: _Levels) -> None:
    """Refuse an independent rate on a negative underlying level.

    The rate then multiplies a negative price, and the price falls when the rate rises.

    Parameters
    ----------
    cls_future : Future
        The contract.
    dict_levels : _Levels
        The path of each term of its formula.

    Raises
    ------
    UncoveredPositionError
        If the rate is independent and some underlying level is below zero.
    """
    if _INT_RATE in cls_future.independent_factors and bool(
        (dict_levels.get(_INT_UNDERLYING, np.zeros(1)) < 0).any()
    ):
        raise UncoveredPositionError(
            f"{cls_future.symbol}: independent rate with a negative underlying is not covered"
        )


@type_checker
def _factor_levels(
    cls_future: Future, *, int_qualifier: int, cls_scenarios: Scenarios
) -> NDArray[np.float64]:
    """Return the path of one term of the contract's formula.

    Parameters
    ----------
    cls_future : Future
        The contract.
    int_qualifier : int
        B3's qualifier of the term.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario, and a column per day from today.
    """
    str_symbol = cls_future.symbol
    require(
        int_qualifier in cls_future.risk_factors,
        message=f"{str_symbol}: formula {cls_future.formula_id} needs qualifier {int_qualifier}",
    )
    str_factor = cls_future.risk_factors[int_qualifier]
    require(
        str_factor in cls_scenarios.levels,
        message=f"{str_symbol}: no scenario for risk factor {str_factor}",
    )
    arr_levels = cls_scenarios.levels[str_factor]
    require(
        int_qualifier not in _TUPLE_POSITIVE or bool((arr_levels > 0).all()),
        message=f"{str_symbol}: {str_factor}: a rate or carry factor is zero or negative",
    )
    return arr_levels


@type_checker
def _adjust_carried_price(dict_levels: _Levels) -> NDArray[np.float64]:
    """Return the daily change of a price carried to maturity, ``S * i / c``.

    Parameters
    ----------
    dict_levels : _Levels
        Underlying price, interest rate and cost of carry.

    Returns
    -------
    NDArray[np.float64]
        A column per day from D+1.
    """
    arr_price = dict_levels[_INT_UNDERLYING] * dict_levels[_INT_RATE] / dict_levels[_INT_CARRY]
    return np.diff(arr_price, axis=1)


@type_checker
def _adjust_forward_price(dict_levels: _Levels) -> NDArray[np.float64]:
    """Return the daily change of a price read from a forward curve.

    Parameters
    ----------
    dict_levels : _Levels
        Forward price.

    Returns
    -------
    NDArray[np.float64]
        A column per day from D+1.
    """
    return np.diff(dict_levels[_INT_FORWARD], axis=1)


@type_checker
def _adjust_di1(dict_levels: _Levels) -> NDArray[np.float64]:
    """Return the daily change of the DI1 unit price, per real of notional.

    Yesterday's unit price is first corrected by the day's change of the spot index.

    Parameters
    ----------
    dict_levels : _Levels
        Interest rate and spot index.

    Returns
    -------
    NDArray[np.float64]
        A column per day from D+1.
    """
    arr_unit_price = 1 / dict_levels[_INT_RATE]
    arr_index = dict_levels[_INT_SPOT_INDEX]
    arr_previous = np.where(arr_index[:, :-1] == 0, _FLOAT_MINIMUM, arr_index[:, :-1])
    return arr_unit_price[:, 1:] - arr_index[:, 1:] / arr_previous * arr_unit_price[:, :-1]


_TUPLE_CARRIED = (_INT_UNDERLYING, _INT_RATE, _INT_CARRY)
_DICT_MULTIPLYING = {
    1: frozenset({_INT_UNDERLYING, _INT_RATE}),
    8: frozenset({_INT_UNDERLYING, _INT_RATE}),
    10: frozenset({_INT_FORWARD}),
}
_DICT_FORMULAS: dict[int, tuple[tuple[int, ...], Callable[[_Levels], NDArray[np.float64]]]] = {
    1: (_TUPLE_CARRIED, _adjust_carried_price),
    6: ((_INT_RATE, _INT_SPOT_INDEX), _adjust_di1),
    8: (_TUPLE_CARRIED, _adjust_carried_price),
    10: ((_INT_FORWARD,), _adjust_forward_price),
}
