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

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.losses import find_worst_scenario, measure_losses
from purecore_b3._internal.closeout.strategy import open_quantities
from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require
from purecore_b3.portfolio import Future, Position, Scenarios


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
        The flows, with every row of a set's contract equal to the set's worst row.
    """
    set_labels = {p.future.independent_set for p in positions} - {None}
    dict_worst = {
        str_set: find_worst_scenario(
            measure_losses(
                [
                    arr_flows
                    for p, arr_flows in zip(positions, list_flows, strict=True)
                    if p.future.independent_set == str_set
                ]
            )
        )
        for str_set in set_labels
    }
    return [
        arr_flows
        if p.future.independent_set is None
        else np.tile(arr_flows[dict_worst[p.future.independent_set]], (len(arr_flows), 1))
        for p, arr_flows in zip(positions, list_flows, strict=True)
    ]
