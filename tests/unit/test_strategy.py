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
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
)
DDI5 = replace(DDI4, symbol="DDI5", days_to_maturity=91)
DOL2 = replace(DDI4, symbol="DOL2", days_to_maturity=26, daily_liquidity_limit=Decimal(5000))
TABLE_7_1 = [Position(DDI4, -40000), Position(DDI5, 10000), Position(DOL2, 15000)]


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


DOL1_AFTER = replace(
    DOL2,
    symbol="DOL1",
    days_to_maturity=5,
    daily_liquidity_limit=Decimal(50000),
    optimized_closeout=False,
    closeout_group=None,
    liquidity_transition_day=4,
    daily_liquidity_limit_after_transition=Decimal(0),
)
DOL2_AFTER = replace(
    DOL2,
    optimized_closeout=False,
    closeout_group=None,
    liquidity_transition_day=4,
    daily_liquidity_limit_after_transition=Decimal(50000),
)


def test_second_maturity_takes_the_limit_of_the_first_from_the_transition_day() -> None:
    """Item II, p. 320: on D+4 the limit of the second DOL maturity goes from 5,000 to 50,000."""
    arr_open = open_quantities(Position(DOL2_AFTER, -30000), int_horizon=6)
    assert arr_open.tolist() == [-30000, -30000, -25000, -20000, 0, 0]


def test_first_maturity_closes_before_its_limit_goes_to_zero() -> None:
    """Item II, p. 320: 50,000 a day on D+2 and D+3."""
    arr_open = open_quantities(Position(DOL1_AFTER, 100000), int_horizon=6)
    assert arr_open.tolist() == [100000, 100000, 50000, 0, 0, 0]


def test_first_maturity_has_no_limit_left_after_the_transition() -> None:
    """Item II, p. 320: what is open on D+4 cannot be closed any more."""
    with pytest.raises(UncoveredPositionError, match="does not close and settle"):
        open_quantities(Position(DOL1_AFTER, 100001), int_horizon=6)


@pytest.mark.parametrize(("int_day", "int_quantity"), [(1, 1), (2, 1), (4, 100001)])
def test_unknown_limit_after_the_transition_raises(*, int_day: int, int_quantity: int) -> None:
    """Section 7.4.1, p. 253: the limit of the losing maturity may change, to no stated value.

    Parameters
    ----------
    int_day : int
        Day of the transition.
    int_quantity : int
        Contracts still open on that day.
    """
    cls_future = replace(
        DOL1_AFTER, liquidity_transition_day=int_day, daily_liquidity_limit_after_transition=None
    )
    with pytest.raises(UncoveredPositionError, match="after the liquidity transition is unknown"):
        open_quantities(Position(cls_future, int_quantity), int_horizon=6)


@pytest.mark.parametrize("int_day", [4, 99])
def test_position_closed_before_the_transition_needs_no_new_limit(int_day: int) -> None:
    """The given limit holds on every day with a trade.

    Parameters
    ----------
    int_day : int
        Day of the transition.
    """
    cls_future = replace(
        DOL1_AFTER, liquidity_transition_day=int_day, daily_liquidity_limit_after_transition=None
    )
    arr_open = open_quantities(Position(cls_future, 100000), int_horizon=6)
    assert arr_open.tolist() == [100000, 100000, 50000, 0, 0, 0]


def test_optimised_contract_uses_the_new_limit_on_its_first_day() -> None:
    """Item B.ii, p. 318: with 50,000 from D+2, the 15,000 of table 7.1 leave on the first day."""
    cls_future = replace(
        DOL2,
        liquidity_transition_day=2,
        daily_liquidity_limit_after_transition=Decimal(50000),
    )
    arr_open = open_quantities(Position(cls_future, 15000), int_horizon=4)
    assert arr_open.tolist() == [15000, 15000, 0, 0]


def test_optimised_contract_that_the_new_limit_delays_raises() -> None:
    """Item B.ii, p. 318: a lower limit takes the position past the first day."""
    cls_future = replace(
        DOL2,
        liquidity_transition_day=2,
        daily_liquidity_limit_after_transition=Decimal(1000),
    )
    with pytest.raises(UncoveredPositionError, match="needs the optimised closeout"):
        open_quantities(Position(cls_future, 5000), int_horizon=10)


def test_the_error_of_different_first_days_names_the_contracts() -> None:
    """Every error of the package says which contract it is about."""
    list_positions = [
        Position(replace(DOL2, symbol="AAA", minimum_closeout_day=2), 1),
        Position(replace(DOL2, symbol="BBB", minimum_closeout_day=3), 1),
    ]
    with pytest.raises(UncoveredPositionError, match=r"^AAA, BBB: "):
        check_common_first_day(list_positions)
