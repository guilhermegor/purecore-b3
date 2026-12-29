"""Levels of a risk factor that does not move with the others.

A contract takes these levels only for the factors it declares: another contract may use the
same factor with the others.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.10.2.1,
   p. 362-363.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=362

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.losses import measure_losses
from purecore_b3._internal.closeout.strategy import open_quantities
from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import Future, Position, Scenarios


_FLOAT_CENT = 0.01


@type_checker
def measure_exposure(list_quantities: Sequence[NDArray[np.float64]]) -> NDArray[np.float64]:
    """Return the net exposure of a portfolio to one independent factor on each day.

    Parameters
    ----------
    list_quantities : Sequence[NDArray[np.float64]]
        One array per instrument mapped to the factor, with an amount per day from D+1. For a
        future, the contracts that take that day's adjustment, positive when long. For any other
        instrument or collateral, the net quantity sold that day, negative when bought.

    Returns
    -------
    NDArray[np.float64]
        The sum per day, with 8 decimals.

    Raises
    ------
    ValueError
        If there is no quantity, the arrays do not have the same days, or a value is missing or
        too large.
    """
    require(
        len({np.shape(arr_quantity) for arr_quantity in list_quantities}) == 1
        and np.ndim(list_quantities[0]) == 1
        and len(list_quantities[0]) > 0
        and not any(np.ma.is_masked(arr_quantity) for arr_quantity in list_quantities),
        message="quantities need one amount per day, the same days in every instrument",
    )
    with np.errstate(invalid="ignore", over="ignore"):
        arr_exposure = np.round(np.sum(list_quantities, axis=0), 8)
    require(
        bool(np.isfinite(arr_exposure).all()),
        message="quantities must be finite, and small enough to add up",
    )
    return arr_exposure


@type_checker
def fix_levels(
    arr_exposure: NDArray[np.float64],
    *,
    arr_inferior: NDArray[np.float64],
    arr_superior: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Return the level an independent factor takes on each day, in every scenario.

    Equation 7.45: the inferior envelope on a day with exposure above zero, and the superior one
    otherwise.

    Parameters
    ----------
    arr_exposure : NDArray[np.float64]
        Net exposure per day from D+1, as :func:`measure_exposure` returns it.
    arr_inferior : NDArray[np.float64]
        Lowest level of the factor per day from D+1.
    arr_superior : NDArray[np.float64]
        Highest level of the factor per day from D+1.

    Returns
    -------
    NDArray[np.float64]
        A level per day from D+1. Today's level is not part of it.

    Raises
    ------
    ValueError
        If the three arrays do not have the same days, a value is missing or not finite, or the
        inferior envelope is above the superior one.
    """
    tuple_arrays = (arr_exposure, arr_inferior, arr_superior)
    require(
        arr_exposure.ndim == 1
        and arr_exposure.size > 0
        and len({arr_values.shape for arr_values in tuple_arrays}) == 1
        and not any(np.ma.is_masked(arr_values) for arr_values in tuple_arrays)
        and bool(np.isfinite(tuple_arrays).all())
        and bool((arr_inferior <= arr_superior).all()),
        message="each envelope needs a finite level per day of the exposure, inferior first",
    )
    return np.where(arr_exposure > 0, arr_inferior, arr_superior)


@type_checker
def check_same_statements(positions: Sequence[Position]) -> None:
    """Refuse contracts that say different things about a factor they share.

    Parameters
    ----------
    positions : Sequence[Position]
        The whole portfolio.

    Raises
    ------
    UncoveredPositionError
        If a factor is independent for one contract and not for another, or the contracts that
        use it are not all in the same independent set, or all in none.
    """
    set_statements = {
        (
            str_factor,
            str_factor in _independent_names(p.future),
            p.future.independent_set,
        )
        for p in positions
        for str_factor in p.future.risk_factors.values()
    }
    dict_count = Counter(str_factor for str_factor, _, _ in set_statements)
    list_found = sorted(str_factor for str_factor, count in dict_count.items() if count > 1)
    if list_found:
        raise UncoveredPositionError(
            "contracts disagree on whether these factors are independent or in a set: "
            f"{', '.join(list_found)}"
        )


@type_checker
def fix_scenarios(positions: Sequence[Position], *, cls_scenarios: Scenarios) -> list[Scenarios]:
    """Return the scenarios each position of one portfolio is calculated in.

    The exposure to an independent factor is netted over the positions of this portfolio that
    declare it, under the factor's name in the scenarios.

    Parameters
    ----------
    positions : Sequence[Position]
        The portfolio.
    cls_scenarios : Scenarios
        The scenarios, with the envelopes of the independent factors.

    Returns
    -------
    list[Scenarios]
        One per position: the independent factors of its contract take the envelope level of the
        day in every scenario.

    Raises
    ------
    ValueError
        If a declared factor has no scenario or no envelope for every day.
    """
    set_factors = set().union(*(_independent_names(p.future) for p in positions))
    dict_fixed = {
        str_factor: _fix_factor(str_factor, positions=positions, cls_scenarios=cls_scenarios)
        for str_factor in sorted(set_factors)
    }
    return [
        _replace_levels(p.future, cls_scenarios=cls_scenarios, dict_fixed=dict_fixed)
        for p in positions
    ]


@type_checker
def _independent_names(cls_future: Future) -> set[str]:
    """Return the names, in the scenarios, of the factors a contract declares independent.

    Parameters
    ----------
    cls_future : Future
        The contract.

    Returns
    -------
    set[str]
        The names.
    """
    return {cls_future.risk_factors[q] for q in cls_future.independent_factors}


@type_checker
def _fix_factor(
    str_factor: str, *, positions: Sequence[Position], cls_scenarios: Scenarios
) -> NDArray[np.float64]:
    """Return the levels of one independent factor for a portfolio.

    Parameters
    ----------
    str_factor : str
        Name of the factor in the scenarios.
    positions : Sequence[Position]
        The portfolio.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        Today's level of each scenario, and the same envelope level in all of them from D+1.
    """
    _check_same_sensitivity(str_factor, positions=positions)
    require(
        str_factor in cls_scenarios.levels and str_factor in cls_scenarios.envelopes,
        message=f"{str_factor}: an independent factor needs a scenario and an envelope",
    )
    list_quantities = [
        open_quantities(p, int_horizon=cls_scenarios.horizon)
        for p in positions
        if str_factor in _independent_names(p.future)
    ]
    arr_inferior, arr_superior = cls_scenarios.envelopes[str_factor]
    arr_levels = cls_scenarios.levels[str_factor].copy()
    arr_levels[:, 1:] = fix_levels(
        measure_exposure(list_quantities),
        arr_inferior=arr_inferior,
        arr_superior=arr_superior,
    )
    return arr_levels


@type_checker
def _check_same_sensitivity(str_factor: str, *, positions: Sequence[Position]) -> None:
    """Refuse to net contracts that gain or lose different amounts with the same factor.

    Equation 7.45 nets quantities. With unequal contracts the sign of the count can be the
    opposite of the sign of the money exposure, and the end chosen would be the gaining one.

    Parameters
    ----------
    str_factor : str
        Name of the factor in the scenarios.
    positions : Sequence[Position]
        The portfolio.

    Raises
    ------
    UncoveredPositionError
        If the contracts that declare the factor do not have the same formula, size and other
        terms.
    """
    list_futures = [p.future for p in positions if str_factor in _independent_names(p.future)]
    set_kinds = {
        (
            cls_future.formula_id,
            Fraction(cls_future.multiplier) * Fraction(cls_future.trading_unit),
            frozenset(cls_future.risk_factors.items()),
        )
        for cls_future in list_futures
    }
    if len(set_kinds) > 1:
        raise UncoveredPositionError(
            f"{str_factor}: contracts of different sizes or terms on one independent factor are "
            "not covered"
        )


@type_checker
def _replace_levels(
    cls_future: Future,
    *,
    cls_scenarios: Scenarios,
    dict_fixed: dict[str, NDArray[np.float64]],
) -> Scenarios:
    """Return the scenarios with the contract's independent factors fixed.

    Parameters
    ----------
    cls_future : Future
        The contract.
    cls_scenarios : Scenarios
        The scenarios.
    dict_fixed : dict[str, NDArray[np.float64]]
        The fixed levels of every independent factor of the portfolio.

    Returns
    -------
    Scenarios
        The same object when the contract has no independent factor, and otherwise one with only
        the contract's factors, because the constructor copies every matrix it receives.
    """
    set_names = _independent_names(cls_future)
    if not set_names:
        return cls_scenarios
    dict_own = {
        str_name: cls_scenarios.levels[str_name]
        for str_name in cls_future.risk_factors.values()
        if str_name in cls_scenarios.levels
    }
    dict_own.update({str_name: dict_fixed[str_name] for str_name in set_names})
    return Scenarios(dict_own)


@type_checker
def fix_set_flows(
    positions: Sequence[Position], *, list_flows: Sequence[NDArray[np.float64]]
) -> list[NDArray[np.float64]]:
    """Return the flows of a portfolio with each independent set at its own worst scenario.

    A set picks the scenario with its largest aggregate loss, on the flows of its contracts alone,
    Manual section 7.10.2.2, p. 364. Those flows then enter every scenario of the rest.

    Parameters
    ----------
    positions : Sequence[Position]
        The portfolio.
    list_flows : Sequence[NDArray[np.float64]]
        Cash flow of each position, in the same order: a row per scenario, a column per day.

    Returns
    -------
    list[NDArray[np.float64]]
        The flows of the contracts in no set, and one array per set, with its worst path in
        every row.
    """
    return pick_set_paths([p.future.independent_set for p in positions], list_flows=list_flows)


@type_checker
def pick_set_paths(
    list_labels: Sequence[str | None], *, list_flows: Sequence[NDArray[np.float64]]
) -> list[NDArray[np.float64]]:
    """Return flows with each independent set at its own worst scenario.

    Parameters
    ----------
    list_labels : Sequence[str | None]
        The set of each flow, or ``None``.
    list_flows : Sequence[NDArray[np.float64]]
        Cash flows, in the same order.

    Returns
    -------
    list[NDArray[np.float64]]
        The flows in no set, and one array per set, with its worst path in every row.
    """
    list_pairs = list(zip(list_labels, list_flows, strict=True))
    list_sets = [
        _worst_path([arr_flows for label, arr_flows in list_pairs if label == str_set])
        for str_set in sorted({label for label in list_labels if label})
    ]
    return [arr_flows for label, arr_flows in list_pairs if label is None] + list_sets


@type_checker
def _worst_path(list_flows: Sequence[NDArray[np.float64]]) -> NDArray[np.float64]:
    """Return the flows of one set at its largest loss, in every scenario.

    Scenarios whose loss is within a cent of the largest one have that loss: sums of binary
    fractions that are equal on paper differ by far less. The lowest accumulated amount of each
    day among them is taken, so that neither rounding nor order can lower the margin. A set that
    never loses a cent adds nothing: a gain picked among equal losses of zero would pay for
    losses elsewhere.

    Parameters
    ----------
    list_flows : Sequence[NDArray[np.float64]]
        Cash flow of each contract of the set.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario, all equal, and a column per day.
    """
    cls_losses = measure_losses(list_flows)
    arr_total = cls_losses.permanent + cls_losses.transitory
    float_worst = float(np.min(arr_total))
    arr_tied = np.cumsum(np.sum(list_flows, axis=0), axis=1)[
        arr_total <= float_worst + _FLOAT_CENT
    ]
    arr_path = np.where(round(float_worst, 8) <= -_FLOAT_CENT, np.min(arr_tied, axis=0), 0.0)
    return np.tile(np.diff(arr_path, prepend=0.0), (len(arr_total), 1))
