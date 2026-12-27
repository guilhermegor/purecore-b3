"""Losses of a closeout in every scenario.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, sections 7.6.4 to 7.6.6,
   p. 338-341.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=338

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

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
        Cash needed along the way beyond the permanent loss, equation 7.9.
    """

    permanent: NDArray[np.float64]
    transitory: NDArray[np.float64]


@type_checker
def measure_losses(list_flows: Sequence[NDArray[np.float64]]) -> Losses:
    """Return the losses of a portfolio with no collateral and no liquidity resource.

    Parameters
    ----------
    list_flows : Sequence[NDArray[np.float64]]
        Cash flow of each position: a row per scenario, and a column per day. Gains and losses
        of the same scenario and day offset each other.

    Returns
    -------
    Losses
        A value per scenario.
    """
    with np.errstate(invalid="ignore", over="ignore"):
        arr_accumulated = np.cumsum(np.sum(list_flows, axis=0), axis=1)
    require(
        bool(np.isfinite(arr_accumulated).all()),
        message="the portfolio's amounts are too large to add up",
    )
    arr_permanent = np.minimum(arr_accumulated[:, -1], 0.0)
    arr_worst = np.minimum(arr_accumulated.min(axis=1), 0.0)
    return Losses(permanent=arr_permanent, transitory=arr_worst - arr_permanent)


@type_checker
def find_worst_scenario(cls_losses: Losses) -> int:
    """Return the scenario with the largest aggregate loss, equations 7.11 and 7.13.

    Parameters
    ----------
    cls_losses : Losses
        The losses per scenario.

    Returns
    -------
    int
        Its row, counted from 0.
    """
    return int(np.argmin(cls_losses.permanent + cls_losses.transitory))
