"""Daily adjustment of a futures contract in every scenario.

Every price of the document is a product of terms over a product of terms, so each formula is a row
of ``_DICT_FORMULAS``, and the same function calculates them all.

References
----------
.. [1] B3. *CORE – Fórmulas e Mapeamentos*, v1.19, March 2025. Risk formulas, p. 4-14; pricing
   formulas, p. 32-37.
   https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=4
.. [2] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.10.2.1,
   p. 362-363 (independent factors, equation 7.45), behind the refusals of an independent term.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=362

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import reduce
from operator import mul

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import Future, Scenarios


_TUPLE_RATES = (1, 2)
_TUPLE_ALWAYS_POSITIVE = (*_TUPLE_RATES, 3, 5, 6, 8)
_TUPLE_INDICES = (9, 10)
_FLOAT_MINIMUM = 1e-7
_INT_UNDERLYING = 0
_INT_RATE = 1
_INT_FORWARD = 7
_DICT_MULTIPLYING = {
    1: frozenset({_INT_UNDERLYING, _INT_RATE}),
    8: frozenset({_INT_UNDERLYING, _INT_RATE}),
    10: frozenset({_INT_FORWARD}),
}

_Levels = Mapping[int, NDArray[np.float64]]


@dataclass(frozen=True, kw_only=True)
class _Formula(metaclass=TypeChecker):
    """One risk formula of B3, by the qualifiers of its terms.

    Attributes
    ----------
    numerator : tuple[int, ...]
        Terms multiplied into the price.
    denominator : tuple[int, ...]
        Terms that divide the price.
    converter : tuple[int, ...]
        Exchange rate of the day applied to the whole adjustment: none, ``H``, or ``H_BRL``
        followed by ``H_M1``, which divides.
    indices : tuple[int, ...]
        Indices that correct yesterday's price before it is subtracted.
    positive : tuple[int, ...]
        Terms that must be positive in this formula, besides those that always must.
    nonnegative : tuple[int, ...]
        Terms that cannot be negative in this formula.
    has_unit : bool
        Whether the document multiplies by ``N``; without it the trading unit must be 1.
    """

    numerator: tuple[int, ...] = ()
    denominator: tuple[int, ...] = ()
    converter: tuple[int, ...] = ()
    indices: tuple[int, ...] = ()
    positive: tuple[int, ...] = ()
    nonnegative: tuple[int, ...] = ()
    has_unit: bool = True


_CLS_CARRIED = _Formula(numerator=(0, 1), denominator=(2,))
_DICT_FORMULAS: dict[int, _Formula] = {
    1: _CLS_CARRIED,
    2: _Formula(numerator=(3, 0, 1), denominator=(2, 5), positive=(0,)),
    3: _Formula(numerator=(3, 1), denominator=(0, 2, 5), positive=(0,)),
    4: _Formula(numerator=(0, 1), positive=(0,)),
    5: _Formula(numerator=(0, 2), converter=(3,), positive=(0,)),
    6: _Formula(denominator=(1,), indices=(9,)),
    7: _Formula(numerator=(3,), denominator=(0,), indices=(9,), positive=(0,)),
    8: _CLS_CARRIED,
    9: _Formula(numerator=(6,), denominator=(0,), indices=(9,), positive=(0,)),
    10: _Formula(numerator=(7,), has_unit=False),
    11: _Formula(numerator=(7,), converter=(3,)),
    12: _Formula(numerator=(7, 5), positive=(7,), has_unit=False),
    15: _Formula(numerator=(7, 5), converter=(3,), positive=(7,), has_unit=False),
    16: _Formula(denominator=(1, 5), indices=(9, 10)),
    17: _Formula(numerator=(3,), denominator=(0, 5), indices=(9, 10), positive=(0,)),
    20: _Formula(numerator=(7,), converter=(3, 8)),
    21: _Formula(numerator=(7, 0, 1), denominator=(2,), positive=(0, 7)),
    22: _Formula(numerator=(0, 1), denominator=(2, 7), positive=(0,), nonnegative=(7,)),
}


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
    cls_formula = _DICT_FORMULAS[cls_future.formula_id]
    require(
        cls_formula.has_unit or cls_future.trading_unit == 1,
        message=f"{cls_future.symbol}: formula {cls_future.formula_id}: trading_unit must be 1",
    )
    dict_levels = {
        int_qualifier: _factor_levels(
            cls_future, int_qualifier=int_qualifier, cls_scenarios=cls_scenarios
        )
        for int_qualifier in (
            *cls_formula.numerator,
            *cls_formula.denominator,
            *cls_formula.converter,
            *cls_formula.indices,
        )
    }
    _check_underlying_sign(cls_future, dict_levels=dict_levels)
    arr_adjustments = _scale_price(cls_future, cls_formula=cls_formula, dict_levels=dict_levels)
    require(
        bool(np.isfinite(arr_adjustments).all()),
        message=f"{cls_future.symbol}: an amount is too large",
    )
    return arr_adjustments


@type_checker
def check_source_levels(cls_future: Future, *, cls_scenarios: Scenarios) -> None:
    """Check the caller's own matrices of the terms an envelope is going to replace.

    Parameters
    ----------
    cls_future : Future
        The contract, of a covered formula.
    cls_scenarios : Scenarios
        The scenarios as the caller gave them.

    Raises
    ------
    ValueError
        If a factor is missing, or has a level its term cannot take.
    """
    for int_qualifier in sorted(cls_future.independent_factors):
        _factor_levels(cls_future, int_qualifier=int_qualifier, cls_scenarios=cls_scenarios)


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
def _scale_price(
    cls_future: Future, *, cls_formula: _Formula, dict_levels: _Levels
) -> NDArray[np.float64]:
    """Return the daily change of the price times ``M`` and ``N``.

    An overflow or underflow on the way is refused: a product that becomes infinite in a divisor,
    or zero in a factor, would otherwise end as a margin of zero.

    Parameters
    ----------
    cls_future : Future
        The contract.
    cls_formula : _Formula
        The formula.
    dict_levels : _Levels
        The path of each of its terms, by qualifier.

    Returns
    -------
    NDArray[np.float64]
        A column per day from D+1.

    Raises
    ------
    ValueError
        If an intermediate amount is outside the range of a float.
    """
    try:
        with np.errstate(divide="ignore", invalid="ignore", over="raise", under="raise"):
            return (
                _adjust_price(cls_formula, dict_levels=dict_levels)
                * float(cls_future.multiplier)
                * float(cls_future.trading_unit)
            )
    except FloatingPointError as err:
        raise ValueError(
            f"{cls_future.symbol}: an amount is too large or too small to calculate"
        ) from err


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
    _check_sign(
        arr_levels,
        int_qualifier=int_qualifier,
        cls_formula=_DICT_FORMULAS[cls_future.formula_id],
        str_name=f"{str_symbol}: {str_factor}",
    )
    return arr_levels


@type_checker
def _check_sign(
    arr_levels: NDArray[np.float64], *, int_qualifier: int, cls_formula: _Formula, str_name: str
) -> None:
    """Refuse a level that would give a zero or a wrong sign with no error.

    Parameters
    ----------
    arr_levels : NDArray[np.float64]
        A row per scenario, and a column per day from today.
    int_qualifier : int
        B3's qualifier of the term.
    cls_formula : _Formula
        The formula that reads the term.
    str_name : str
        Contract and risk factor, for the message.
    """
    str_kind = "a rate or carry factor" if int_qualifier in _TUPLE_RATES else "the level"
    require(
        int_qualifier not in {*_TUPLE_ALWAYS_POSITIVE, *cls_formula.positive}
        or bool((arr_levels > 0).all()),
        message=f"{str_name}: {str_kind} is zero or negative",
    )
    require(
        int_qualifier not in cls_formula.nonnegative or bool((arr_levels >= 0).all()),
        message=f"{str_name}: the level is negative",
    )
    require(
        int_qualifier not in _TUPLE_INDICES
        or bool((arr_levels[:, 0] >= 0).all() and (arr_levels[:, 1:] > 0).all()),
        message=f"{str_name}: an index is negative, or zero after today",
    )


@type_checker
def _adjust_price(cls_formula: _Formula, *, dict_levels: _Levels) -> NDArray[np.float64]:
    """Return the daily change of the price, before the multiplier and the trading unit.

    Parameters
    ----------
    cls_formula : _Formula
        The formula.
    dict_levels : _Levels
        The path of each of its terms, by qualifier.

    Returns
    -------
    NDArray[np.float64]
        A column per day from D+1.
    """
    arr_ones = np.ones_like(next(iter(dict_levels.values())))
    arr_price = reduce(
        mul, [dict_levels[int_term] for int_term in cls_formula.numerator], arr_ones
    ) / reduce(
        mul, [_replace_zero(dict_levels[int_term]) for int_term in cls_formula.denominator], 1.0
    )
    arr_growth = reduce(
        mul,
        [
            dict_levels[int_term][:, 1:] / _replace_zero(dict_levels[int_term][:, :-1])
            for int_term in cls_formula.indices
        ],
        1.0,
    )
    arr_rate = reduce(
        mul,
        [
            dict_levels[int_term][:, 1:] ** int_power
            for int_term, int_power in zip(cls_formula.converter, (1, -1), strict=False)
        ],
        1.0,
    )
    return (arr_price[:, 1:] - arr_growth * arr_price[:, :-1]) * arr_rate


@type_checker
def _replace_zero(arr_divisor: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return a divisor with B3's minimum value where it is zero.

    Parameters
    ----------
    arr_divisor : NDArray[np.float64]
        An index, or the forward value of formula 22; every other divisor is positive.

    Returns
    -------
    NDArray[np.float64]
        The same levels, without zeros.
    """
    return np.where(arr_divisor == 0, _FLOAT_MINIMUM, arr_divisor)
