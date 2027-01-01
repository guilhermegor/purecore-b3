"""Losses of a closeout in every scenario.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, sections 7.6.4 to 7.6.6,
   p. 338-341, and 7.7.2, p. 347-348.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=338

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import reduce

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require


@dataclass(frozen=True, eq=False)
class Losses(metaclass=TypeChecker):
    """Losses per scenario, zero or negative as in B3's formulas.

    Attributes
    ----------
    permanent : NDArray[np.float64]
        What is lost when the closeout ends, equation 7.8.
    transitory : NDArray[np.float64]
        Cash needed along the way beyond the permanent loss, after the liquidity resource,
        equations 7.9 and 7.10.
    worst_positions : NDArray[np.float64]
        Worst accumulated flow of the positions alone, without the collateral.
    needed : NDArray[np.float64]
        Liquidity resource the eligible positions can use, zero or positive, before the limit.
    resource : NDArray[np.float64]
        Liquidity resource used, zero or positive, equation 7.14.
    balance : NDArray[np.float64]
        Collateral balance, equation 7.15 with cash collateral.
    """

    permanent: NDArray[np.float64]
    transitory: NDArray[np.float64]
    worst_positions: NDArray[np.float64]
    needed: NDArray[np.float64]
    resource: NDArray[np.float64]
    balance: NDArray[np.float64]


@type_checker
def measure_losses(
    list_flows: Sequence[NDArray[np.float64]],
    *,
    collateral: float | NDArray[np.float64] = 0.0,
    eligible: Sequence[NDArray[np.float64]] = (),
    limit: float | NDArray[np.float64] = 0.0,
) -> Losses:
    """Return the losses of a portfolio in every scenario.

    Parameters
    ----------
    list_flows : Sequence[NDArray[np.float64]]
        Cash flow of each position: a row per scenario, and a column per day. Gains and losses
        of the same scenario and day offset each other.
    collateral : float | NDArray[np.float64]
        What the collateral brings on the first day, in reais: one amount, or one per scenario.
    eligible : Sequence[NDArray[np.float64]]
        The flows, among ``list_flows``, of the positions eligible for the liquidity resource.
    limit : float | NDArray[np.float64]
        Largest liquidity resource available, in reais: one amount, or one per scenario.

    Returns
    -------
    Losses
        A value per scenario.
    """
    arr_accumulated = _accumulate(list_flows)
    with np.errstate(over="ignore"):
        arr_worst = np.minimum(arr_accumulated.min(axis=1), 0.0)
        arr_permanent = np.minimum(arr_accumulated[:, -1] + collateral, 0.0)
        arr_transitory = np.minimum(arr_worst + collateral, 0.0) - arr_permanent
        arr_needed = np.zeros_like(arr_worst)
        if eligible:
            arr_needed = np.minimum(
                -_measure_dip(_accumulate(eligible)), -_measure_dip(arr_accumulated)
            )
        arr_resource = np.minimum(arr_needed, limit)
        return Losses(
            permanent=arr_permanent,
            transitory=np.minimum(arr_transitory + arr_resource, 0.0),
            worst_positions=arr_worst,
            needed=arr_needed,
            resource=arr_resource,
            balance=collateral + arr_worst + arr_resource,
        )


@type_checker
def cap_illiquid(
    *,
    list_liquid: Sequence[NDArray[np.float64]],
    list_illiquid: Sequence[NDArray[np.float64]],
    scenarios: int,
    limit: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return what the collateral in assets brings, and the resource left for the positions.

    Illiquid collateral counts only up to the liquidity resource, which it uses, equations 7.6,
    7.7 and 7.14.

    Parameters
    ----------
    list_liquid : Sequence[NDArray[np.float64]]
        Value of each liquid asset in every scenario.
    list_illiquid : Sequence[NDArray[np.float64]]
        Value of each illiquid asset in every scenario.
    scenarios : int
        Number of scenarios.
    limit : float
        The liquidity resource of the customer.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64]]
        Reais the collateral brings, and reais of resource left, per scenario.

    Raises
    ------
    ValueError
        If the value of the collateral does not fit a ``float64``.
    """
    with np.errstate(over="ignore"):
        arr_liquid = np.sum([np.zeros(scenarios), *list_liquid], axis=0)
        arr_illiquid = np.sum([np.zeros(scenarios), *list_illiquid], axis=0)
        arr_used = np.minimum(arr_illiquid, limit)
        arr_held = arr_liquid + arr_used
    require(
        bool(np.isfinite(arr_held).all() and np.isfinite(arr_illiquid).all()),
        message="the value of the collateral is too large to add up",
    )
    return arr_held, limit - arr_used


@type_checker
def settle_next_day(arr_flows: NDArray[np.float64]) -> NDArray[np.float64]:
    """Move each flow to the day after, when it settles.

    Parameters
    ----------
    arr_flows : NDArray[np.float64]
        A row per scenario, and a column per day from D+1.

    Returns
    -------
    NDArray[np.float64]
        The same shape. What would settle after the last day stays on the last day.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.1 (a),
       p. 255: the adjustment of a day is paid on the next one. Section 7.4.1, p. 253: what would
       settle after the last day may be represented on it.
       https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255
    """
    arr_settled = np.zeros_like(arr_flows)
    arr_settled[:, 1:] = arr_flows[:, :-1]
    with np.errstate(over="ignore", invalid="ignore"):
        arr_settled[:, -1] += arr_flows[:, -1]
    return arr_settled


@type_checker
def _accumulate(list_flows: Sequence[NDArray[np.float64]]) -> NDArray[np.float64]:
    """Return the accumulated flow of some positions.

    Parameters
    ----------
    list_flows : Sequence[NDArray[np.float64]]
        Cash flow of each position: a row per scenario, and a column per day.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario, and a column per day. The positions are added one at a time, so that
        their matrices are not stacked. A single scenario and day keeps ``np.sum``, which adds
        those pairwise and can differ in the last digit.
    """
    with np.errstate(invalid="ignore", over="ignore"):
        arr_total = (
            reduce(np.add, list_flows) if list_flows[0].size > 1 else np.sum(list_flows, axis=0)
        )
        arr_accumulated = np.cumsum(arr_total, axis=1)
    require(
        bool(np.isfinite(arr_accumulated).all()),
        message="the portfolio's amounts are too large to add up",
    )
    return arr_accumulated


@type_checker
def _measure_dip(arr_accumulated: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return the transitory loss of some positions alone, equation 7.9.

    Parameters
    ----------
    arr_accumulated : NDArray[np.float64]
        Accumulated flow: a row per scenario, and a column per day.

    Returns
    -------
    NDArray[np.float64]
        A value per scenario, zero or negative.
    """
    arr_worst = np.minimum(arr_accumulated.min(axis=1), 0.0)
    return arr_worst - np.minimum(arr_accumulated[:, -1], 0.0)


@type_checker
def find_worst_scenario(cls_losses: Losses) -> int:
    """Return the scenario with the largest aggregate loss, equations 7.11 and 7.13.

    Among losses equal to 8 decimals, the scenario with the smallest balance is returned. The
    balance keeps 10 decimals, because collateral with more than 8 can turn a smaller difference
    into a cent.

    Parameters
    ----------
    cls_losses : Losses
        The losses per scenario.

    Returns
    -------
    int
        Its row, counted from 0.
    """
    arr_aggregate = _drop_noise(cls_losses.permanent + cls_losses.transitory, int_decimals=8)
    arr_balance = _drop_noise(cls_losses.balance, int_decimals=10)
    return int(np.lexsort((arr_balance, arr_aggregate))[0])


@type_checker
def _drop_noise(arr_amounts: NDArray[np.float64], *, int_decimals: int) -> NDArray[np.float64]:
    """Return the amounts rounded, except those whose float steps are coarser than the rounding.

    Rounding scales the amount first, which on a coarse one loses digits or overflows.

    Parameters
    ----------
    arr_amounts : NDArray[np.float64]
        Reais, a value per scenario.
    int_decimals : int
        Decimals kept.

    Returns
    -------
    NDArray[np.float64]
        A new array.
    """
    arr_rounded = arr_amounts.copy()
    with np.errstate(over="ignore", under="ignore"):
        arr_fine = np.spacing(np.abs(arr_amounts)) < 10.0**-int_decimals
        arr_rounded[arr_fine] = np.round(arr_amounts[arr_fine], int_decimals)
    return arr_rounded
