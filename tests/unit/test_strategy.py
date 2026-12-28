"""Optimised closeout, on the example of section 7.4.2.7 of B3's manual, p. 320-331."""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

import pytest

from purecore_b3 import Future, Position, UncoveredPositionError
from purecore_b3._internal.closeout.strategy import check_common_first_day, open_quantities


DDI4 = Future(
    symbol="DDI4",
    formula_id=1,
    risk_factors={0: "dollar"},
    multiplier=Decimal(1),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(0),
    minimum_closeout_day=2,
    days_to_maturity=69,
    near_maturity_days=3,
    optimized_closeout=True,
    closeout_group="USD",
)
DDI5 = replace(DDI4, symbol="DDI5", days_to_maturity=91)
DOL2 = replace(DDI4, symbol="DOL2", days_to_maturity=26, daily_liquidity_limit=Decimal(5000))
TABLE_7_1 = [Position(DDI4, -40000), Position(DDI5, 10000), Position(DOL2, 15000)]


@pytest.mark.parametrize("cls_position", TABLE_7_1, ids=lambda cls: cls.future.symbol)
def test_position_of_the_manual_that_outlasts_the_first_day_raises(
    cls_position: Position,
) -> None:
    """The manual immunises, rolls and uses structured operations, which are not covered.

    Parameters
    ----------
    cls_position : Position
        A line of table 7.1.
    """
    with pytest.raises(UncoveredPositionError, match="needs the optimised closeout"):
        open_quantities(cls_position, int_horizon=10)


@pytest.mark.parametrize("cls_position", TABLE_7_1, ids=lambda cls: cls.future.symbol)
def test_position_that_closes_on_the_first_day_needs_no_strategy(cls_position: Position) -> None:
    """Item B.ii, p. 318. D+1 and D+2 of table 7.22 hold the initial quantities.

    Parameters
    ----------
    cls_position : Position
        A line of table 7.1.
    """
    cls_future = replace(cls_position.future, daily_liquidity_limit=Decimal(40000))
    arr_open = open_quantities(replace(cls_position, future=cls_future), int_horizon=4)
    assert arr_open.tolist() == [cls_position.quantity, cls_position.quantity, 0, 0]


def _pair(str_group: str | None, *, str_other: str | None) -> list[Position]:
    """Return two optimised contracts whose first days of closeout differ.

    Parameters
    ----------
    str_group : str | None
        Group of the first.
    str_other : str | None
        Group of the second.

    Returns
    -------
    list[Position]
        One contract of each.
    """
    cls_later = replace(DOL2, minimum_closeout_day=3, closeout_group=str_other)
    return [Position(replace(DDI4, closeout_group=str_group), 1), Position(cls_later, 1)]


@pytest.mark.parametrize(
    "list_positions",
    [
        _pair("USD", str_other="USD"),
        _pair("USD", str_other=None),
        _pair(None, str_other="IND"),
        _pair(None, str_other=None),
    ],
)
def test_first_days_that_may_be_of_one_group_raise(list_positions: Sequence[Position]) -> None:
    """A contract with no group may be in any of them.

    Parameters
    ----------
    list_positions : Sequence[Position]
        The portfolio.
    """
    with pytest.raises(UncoveredPositionError, match=r"different first days.*\[2, 3\]"):
        check_common_first_day(list_positions)


def test_groups_have_their_own_first_day() -> None:
    """Guidelines ii and iii, p. 317: a strategy is of one risk factor."""
    assert check_common_first_day(_pair("USD", str_other="IND")) is None
