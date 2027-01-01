"""How many contracts are still open on each day of the closeout.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.1, p. 253
   (liquidity transition), section 7.4.2.1 (a),
   p. 255-256 (futures), and section 7.4.2.7, p. 317-319 (optimised closeout).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from itertools import accumulate

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import type_checker
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import Future, Option, OptionPosition, Position


@type_checker
def open_quantities(
    cls_position: Position | OptionPosition, *, int_horizon: int
) -> NDArray[np.float64]:
    """Return the contracts open at the start of each day, closed as early as the limit allows.

    A contract closed during a day still takes that day's adjustment, which is why the count is
    taken at the start.

    Parameters
    ----------
    cls_position : Position | OptionPosition
        The position.
    int_horizon : int
        Last day of the closeout, B3's ``T``.

    Returns
    -------
    NDArray[np.float64]
        Signed contracts, for D+1 to D+T.
    """
    cls_future = cls_position.contract
    list_closed = accumulate(
        _daily_limits(cls_future, int_horizon=int_horizon), initial=Fraction(0)
    )
    list_open = [
        max(abs(cls_position.quantity) - frac_closed, Fraction(0))
        for frac_closed in list(list_closed)[:-1]
    ]
    _check_covered(cls_position, list_open=list_open)
    return np.sign(cls_position.quantity) * np.array([float(frac_open) for frac_open in list_open])


@type_checker
def _daily_limits(cls_future: Future | Option, *, int_horizon: int) -> list[Fraction]:
    """Return the most contracts that can be closed on each day.

    An unknown limit after the liquidity transition counts as zero, so that what would still be
    open shows up and is refused.

    Parameters
    ----------
    cls_future : Future | Option
        The contract.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    list[Fraction]
        Contracts, for D+1 to D+T.
    """
    int_change = cls_future.liquidity_transition_day or int_horizon + 1
    frac_before = Fraction(cls_future.daily_liquidity_limit)
    frac_after = Fraction(cls_future.daily_liquidity_limit_after_transition or 0)
    return [
        Fraction(0)
        if int_day < cls_future.minimum_closeout_day
        else frac_after
        if int_day >= int_change
        else frac_before
        for int_day in range(1, int_horizon + 1)
    ]


@type_checker
def check_common_first_day(positions: Sequence[Position | OptionPosition]) -> None:
    """Refuse a group with optimised closeout that cannot close all of it on the same day.

    A contract with no group is taken to be in any of them.

    Parameters
    ----------
    positions : Sequence[Position | OptionPosition]
        The portfolio.

    Raises
    ------
    UncoveredPositionError
        If the first days of closeout of one group differ.
    """
    list_optimised = [
        cls_position.contract
        for cls_position in positions
        if cls_position.contract.optimized_closeout
    ]
    set_pairs = {
        (cls_contract.closeout_group, cls_contract.minimum_closeout_day)
        for cls_contract in list_optimised
    }
    list_mixed = [
        str_group
        for str_group in dict.fromkeys(
            cls_contract.closeout_group for cls_contract in list_optimised
        )
        if len({int_day for str_other, int_day in set_pairs if str_other in {str_group, None}}) > 1
    ]
    if list_mixed:
        list_conflict = [
            cls_contract
            for cls_contract in list_optimised
            if cls_contract.closeout_group in {list_mixed[0], None}
        ]
        str_symbols = ", ".join(sorted({cls_contract.symbol for cls_contract in list_conflict}))
        list_days = sorted({cls_contract.minimum_closeout_day for cls_contract in list_conflict})
        raise UncoveredPositionError(
            f"{str_symbols}: optimised closeout with different first days is not covered: "
            f"{list_days}"
        )


@type_checker
def _check_covered(
    cls_position: Position | OptionPosition, *, list_open: Sequence[Fraction]
) -> None:
    """Refuse a closeout that needs a rule or a limit this version does not have.

    Parameters
    ----------
    cls_position : Position | OptionPosition
        The position.
    list_open : Sequence[Fraction]
        Contracts open at the start of each day, from D+1 to D+T, exact: a remainder too small
        for a float is still open.

    Raises
    ------
    UncoveredPositionError
        If the closeout does not fit the horizon, goes past the maturity, takes more than a day
        in a contract B3 closes with the optimised strategy, or reaches a liquidity transition
        whose new limit is not given.
    """
    cls_future = cls_position.contract
    int_horizon = len(list_open)
    int_last_day = sum(frac_open > 0 for frac_open in list_open)
    int_change = cls_future.liquidity_transition_day or int_horizon + 1
    bool_one_day = int_last_day <= cls_future.minimum_closeout_day
    dict_problems = {
        "the limit after the liquidity transition is unknown": (
            cls_future.daily_liquidity_limit_after_transition is None
            and int_last_day >= int_change
        ),
        "does not close and settle within the scenarios' days": int_last_day >= int_horizon,
        "matures before the closeout ends": cls_future.days_to_maturity < int_last_day,
        "needs the optimised closeout": cls_future.optimized_closeout and not bool_one_day,
    }
    list_found = [str_problem for str_problem, bool_found in dict_problems.items() if bool_found]
    if list_found:
        raise UncoveredPositionError(f"{cls_future.symbol}: {'; '.join(list_found)}")
