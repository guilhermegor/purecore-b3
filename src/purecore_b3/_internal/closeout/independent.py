"""Levels of a risk factor that does not move with the others.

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

from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require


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
