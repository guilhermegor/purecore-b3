"""How many contracts are still open on each day of the closeout.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.1 (a),
   p. 255-256 (futures), and section 7.4.2.7, p. 317-319 (optimised closeout).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import type_checker
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import Position


@type_checker
def open_quantities(cls_position: Position, *, int_horizon: int) -> NDArray[np.float64]:
    """Return the contracts open at the start of each day, closed as early as the limit allows.

    A contract closed during a day still takes that day's adjustment, which is why the count is
    taken at the start.

    Parameters
    ----------
    cls_position : Position
        The position.
    int_horizon : int
        Last day of the closeout, B3's ``T``.

    Returns
    -------
    NDArray[np.float64]
        Signed contracts, for D+1 to D+T.
    """
    cls_future = cls_position.future
    frac_limit = Fraction(cls_future.daily_liquidity_limit)
    list_trading_days = [
        max(int_day - cls_future.minimum_closeout_day, 0) for int_day in range(1, int_horizon + 1)
    ]
    arr_open = np.array(
        [
            float(max(abs(cls_position.quantity) - int_days * frac_limit, Fraction(0)))
            for int_days in list_trading_days
        ]
    )
    _check_covered(
        cls_position, int_last_day=int(np.count_nonzero(arr_open)), int_horizon=int_horizon
    )
    return np.sign(cls_position.quantity) * arr_open


@type_checker
def check_common_first_day(positions: Sequence[Position]) -> None:
    """Refuse a group with optimised closeout that cannot close all of it on the same day.

    A contract with no group is taken to be in any of them.

    Parameters
    ----------
    positions : Sequence[Position]
        The portfolio.

    Raises
    ------
    UncoveredPositionError
        If the first days of closeout of one group differ.
    """
    set_pairs = {
        (cls_position.future.closeout_group, cls_position.future.minimum_closeout_day)
        for cls_position in positions
        if cls_position.future.optimized_closeout
    }
    list_days = [
        sorted({int_day for str_other, int_day in set_pairs if str_other in {str_group, None}})
        for str_group, _ in set_pairs
    ]
    list_mixed = [list_group for list_group in list_days if len(list_group) > 1]
    if list_mixed:
        raise UncoveredPositionError(
            f"optimised closeout with different first days is not covered: {max(list_mixed)}"
        )


@type_checker
def _check_covered(cls_position: Position, *, int_last_day: int, int_horizon: int) -> None:
    """Refuse a closeout that needs a rule this version does not have.

    Parameters
    ----------
    cls_position : Position
        The position.
    int_last_day : int
        Day on which its last contract is closed.
    int_horizon : int
        Last day of the closeout, when the last adjustment must already be settled.

    Raises
    ------
    UncoveredPositionError
        If the closeout does not fit the horizon, goes past the maturity, or takes more than a
        day in a contract B3 closes with the optimised strategy.
    """
    cls_future = cls_position.future
    bool_one_day = int_last_day <= cls_future.minimum_closeout_day
    dict_problems = {
        "does not close and settle within the scenarios' days": int_last_day >= int_horizon,
        "matures before the closeout ends": cls_future.days_to_maturity < int_last_day,
        "needs the optimised closeout": cls_future.optimized_closeout and not bool_one_day,
    }
    list_found = [str_problem for str_problem, bool_found in dict_problems.items() if bool_found]
    if list_found:
        raise UncoveredPositionError(f"{cls_future.symbol}: {'; '.join(list_found)}")
