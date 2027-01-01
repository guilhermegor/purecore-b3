"""The largest sum of losses of the unallocated trades in one scenario, equation 7.35.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.8,
   p. 355.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=355

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.losses import _drop_noise
from purecore_b3._internal.utils.typing import TypeChecker, type_checker


@dataclass(frozen=True)
class WorstSum(metaclass=TypeChecker):
    """Losses in the worst scenario, zero or negative.

    Attributes
    ----------
    scenario : int
        Row of the scenario, counted from 0.
    unlinked : float
        Loss of the trades of no master account.
    added : float
        Loss of the master accounts that count.
    rows : tuple[int, ...]
        Master accounts that count and lose something, by their place in the input.
    """

    scenario: int
    unlinked: float
    added: float
    rows: tuple[int, ...]


@type_checker
def repeat_worst(arr_losses: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return the largest loss of a position in every scenario.

    It is what a contract of an independent set takes, whatever the scenario of the rest. No cent
    cutoff is applied, so that losses below a cent still add up across positions.

    Parameters
    ----------
    arr_losses : NDArray[np.float64]
        A value per scenario, zero or negative.

    Returns
    -------
    NDArray[np.float64]
        The smallest of them, once per scenario.
    """
    return np.full_like(arr_losses, arr_losses.min(axis=0))


@type_checker
def find_worst_sum(
    list_unlinked: Sequence[NDArray[np.float64]],
    *,
    list_masters: Sequence[Sequence[NDArray[np.float64]]],
    int_count: int,
    int_scenarios: int,
) -> WorstSum:
    """Return the scenario where the other trades plus the largest master accounts lose most.

    Parameters
    ----------
    list_unlinked : Sequence[NDArray[np.float64]]
        Loss of each position of no master account, a value per scenario.
    list_masters : Sequence[Sequence[NDArray[np.float64]]]
        The same for the positions of each master account.
    int_count : int
        How many master accounts are added, B3's ``Ni``.
    int_scenarios : int
        Number of scenarios.

    Returns
    -------
    WorstSum
        The losses of that scenario.
    """
    arr_unlinked = _stack(list_unlinked, int_scenarios=int_scenarios).sum(axis=0)
    arr_masters = _stack(
        [_stack(list_own, int_scenarios=int_scenarios).sum(axis=0) for list_own in list_masters],
        int_scenarios=int_scenarios,
    )
    arr_order = np.argsort(arr_masters, axis=0, kind="stable")[:int_count]
    arr_added = np.take_along_axis(arr_masters, arr_order, axis=0).sum(axis=0)
    arr_total = arr_unlinked + arr_added
    int_worst = int(np.lexsort((arr_total, _drop_noise(arr_total, int_decimals=8)))[0])
    arr_counted = _drop_noise(arr_masters, int_decimals=8)
    return WorstSum(
        scenario=int_worst,
        unlinked=float(arr_unlinked[int_worst]),
        added=float(arr_added[int_worst]),
        rows=tuple(int(row) for row in arr_order[:, int_worst] if arr_counted[row, int_worst] < 0),
    )


@type_checker
def _stack(
    list_losses: Sequence[NDArray[np.float64]], *, int_scenarios: int
) -> NDArray[np.float64]:
    """Return some losses as a matrix.

    Parameters
    ----------
    list_losses : Sequence[NDArray[np.float64]]
        A value per scenario each; there may be none.
    int_scenarios : int
        Number of scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per entry, and a column per scenario.
    """
    return np.array(list_losses, dtype=np.float64).reshape(len(list_losses), int_scenarios)
