"""Closeout of positions that deliver an asset, against B3's manual, sections 7.4.2.2 to 7.4.2.6.

The flows are accumulated in reais. In every price path, column 0 is today and column ``t`` is D+t.
"""

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import UncoveredPositionError
from purecore_b3._internal.closeout.assets import (
    Movement,
    close_asset,
    find_borrowed_return_day,
    find_forward_purchase_day,
    find_lent_return_day,
    measure_forward_shortfall,
    plan_sales,
    plan_trades,
)
from purecore_b3._internal.closeout.losses import measure_losses


PRICES = np.array([[10.0, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]])


def _accumulate(
    *movements: Movement, prices: NDArray[np.float64] = PRICES, lag: int = 2, limit: int = 10**9
) -> list[float]:
    """Return the accumulated cash of one asset in the only scenario.

    Parameters
    ----------
    *movements : Movement
        What the positions deliver and receive.
    prices : NDArray[np.float64]
        Price path.
    lag : int
        Settlement days of a spot trade.
    limit : int
        Daily liquidity limit.

    Returns
    -------
    list[float]
        Accumulated flow on each day from D+1.
    """
    arr_flows = close_asset(movements, prices=prices, lag=lag, daily_limit=limit)
    return np.cumsum(arr_flows[0]).round(4).tolist()


def _margin_with_resource(*movements: Movement, prices: NDArray[np.float64]) -> float:
    """Return the aggregate loss when the liquidity resource covers everything.

    Parameters
    ----------
    *movements : Movement
        The positions.
    prices : NDArray[np.float64]
        Price path.

    Returns
    -------
    float
        Reais, zero or positive.
    """
    arr_flows = close_asset(movements, prices=prices, lag=2, daily_limit=1)
    cls_losses = measure_losses([arr_flows], eligible=[arr_flows], limit=1e12)
    return round(-(cls_losses.permanent + cls_losses.transitory).item(), 4)


def test_portfolio_of_the_manual_on_one_asset() -> None:
    """Figures 7.73, 7.74 and 7.82: +232,960, then -48,380, then -13,080 from D+4."""
    list_flows = _accumulate(
        Movement(day=1, quantity=31000),
        Movement(day=1, quantity=-18200, price=12.80),
        Movement(day=2, quantity=18000, price=15.63),
        Movement(day=3, quantity=-19000, borrowed=True),
        Movement(day=4, quantity=15200, price=13.70),
        prices=np.full((1, 11), 9.02),
    )
    assert list_flows == [232960, -48380, -48380] + [-13080] * 7


def test_delivery_failure_of_the_manual() -> None:
    """Figure 7.34: 26,000 of 30,100 are delivered on D+2, and 4,100 on D+4."""
    list_flows = _accumulate(
        Movement(day=1, quantity=20200, price=12.89),
        Movement(day=2, quantity=-30100, price=13.01),
        Movement(day=2, quantity=5800, price=12.91),
        prices=np.full((1, 11), 16.76),
    )
    assert list_flows == [-260378, 3004, 3004] + [-12371] * 7


def test_trades_of_the_manual_example_of_five_steps() -> None:
    """Section 7.4.2.6, p. 310-311: buy 2,000 on D+2, sell 5,000 on D+4 and 2,000 on D+6."""
    arr_balance = np.array([0, -2000, -2000, -2000, -2000, 3000, 3000, 5000, 5000, 5000])
    arr_trades = plan_trades(arr_balance, lag=2, daily_limit=10**9)
    assert arr_trades.tolist() == [0, 2000, 0, -5000, 0, -2000, 0, 0, 0, 0]


def test_long_purchase_pays_and_then_sells() -> None:
    """Figure 7.20a: pays Q x P on D+2 and receives Q x P2 on D+4."""
    assert _accumulate(Movement(day=2, quantity=10, price=10.0))[:4] == [0, -100, -100, 20]


def test_long_purchase_above_the_limit_sells_on_two_days() -> None:
    """Figure 7.22a: half at P2, settled on D+4, and half at P3, on D+5."""
    list_flows = _accumulate(Movement(day=2, quantity=10, price=10.0), limit=5)
    assert list_flows[:5] == [0, -100, -100, -40, 25]


def test_uncovered_sale_is_paid_when_the_bought_asset_arrives() -> None:
    """Figure 7.23: nothing on D+2, and Q x P less Q x P2 on D+4."""
    assert _accumulate(Movement(day=2, quantity=-10, price=10.0))[:4] == [0, 0, 0, -20]


def test_uncovered_sale_of_yesterday_is_paid_on_the_same_day() -> None:
    """Figure 7.24: the purchase still happens on D+2."""
    assert _accumulate(Movement(day=1, quantity=-10, price=10.0))[:4] == [0, 0, 0, -20]


def test_uncovered_sale_above_the_limit_is_delivered_in_parts() -> None:
    """Figure 7.25: half is delivered on D+4 and half on D+5."""
    list_flows = _accumulate(Movement(day=2, quantity=-10, price=10.0), limit=5)
    assert list_flows[:5] == [0, 0, 0, -10, -25]


def test_covered_sale_needs_no_trade() -> None:
    """Figure 7.26: the cover delivers, and only Q x P comes in."""
    list_flows = _accumulate(
        Movement(day=2, quantity=10), Movement(day=2, quantity=-10, price=10.0)
    )
    assert list_flows == [0] + [100] * 9


def test_uncovered_fund_share_sale_settles_one_day_sooner() -> None:
    """Figure 7.27: with one settlement day, Q x P less Q x P2 on D+3."""
    list_flows = _accumulate(Movement(day=1, quantity=-10, price=10.0), lag=1)
    assert list_flows[:3] == [0, 0, -20]


def test_borrower_of_stock_pays_the_principal_while_it_fails() -> None:
    """Figure 7.49a: -Q x P2 on D+3, and on D+4 it comes back and the purchase is paid."""
    list_flows = _accumulate(Movement(day=3, quantity=-10, borrowed=True))
    assert list_flows[:4] == [0, 0, -120, -120]


def test_borrower_of_fund_shares_pays_the_principal_while_it_fails() -> None:
    """Figure 7.49b: -Q x P1 on D+2, and on D+3 it comes back and -Q x P2 is paid."""
    list_flows = _accumulate(Movement(day=2, quantity=-10, borrowed=True), lag=1)
    assert list_flows[:3] == [0, -110, -120]


def test_borrower_near_maturity_is_returned_the_price_of_the_failure() -> None:
    """Figure 7.50b: -Q x P0 on D+1, still out on D+2, and -Q x P2 at the end."""
    list_flows = _accumulate(Movement(day=1, quantity=-10, borrowed=True), lag=1)
    assert list_flows[:3] == [-100, -100, -120]


def test_borrower_with_no_failure_pays_only_the_purchase() -> None:
    """Figure 7.51a: the asset arrives on D+4 and is returned at D+T."""
    list_flows = _accumulate(Movement(day=10, quantity=-10, borrowed=True))
    assert list_flows == [0, 0, 0] + [-120] * 7


@pytest.mark.parametrize(
    ("int_day", "int_lag", "list_flows"),
    [
        (5, 2, [0, 0, 0, 0, 130]),
        (4, 1, [0, 0, 0, 130, 130]),
        (2, 2, [0, 0, 0, 120, 120]),
        (7, 2, [0, 0, 0, 0, 0]),
    ],
    ids=["figure_7_52a", "figure_7_52b", "figure_7_53", "figure_7_54"],
)
def test_lender_sells_to_settle_when_the_asset_returns(
    *, int_day: int, int_lag: int, list_flows: list[float]
) -> None:
    """The sale is made the settlement days before the asset is due, and not before D+2.

    Parameters
    ----------
    int_day : int
        Day the lent asset returns.
    int_lag : int
        Settlement days.
    list_flows : list[float]
        Accumulated flow up to D+5.
    """
    list_result = _accumulate(Movement(day=int_day, quantity=10), lag=int_lag)
    assert list_result[:5] == list_flows


def test_forward_purchase_near_maturity_pays_before_it_receives() -> None:
    """Figure 7.45: pays Q x P on D+3 and receives Q x P2 on D+4."""
    assert _accumulate(Movement(day=3, quantity=10, price=10.0))[:4] == [0, 0, -100, 20]


@pytest.mark.parametrize(("float_price", "float_flow"), [(11.0, -11.2), (13.0, 0.0)])
def test_long_forward_sale_provisions_only_a_deficit(
    *, float_price: float, float_flow: float
) -> None:
    """Figure 7.47: Q x min(P - P2 x (1 + i), 0) on D+T.

    Parameters
    ----------
    float_price : float
        Price of the forward sale.
    float_flow : float
        What is posted at D+T.
    """
    arr_flows = measure_forward_shortfall(
        prices=PRICES,
        quantity=10,
        price=float_price,
        factor=np.array([1.01]),
        daily_limit=10,
    )
    assert arr_flows[0].round(4).tolist() == [0.0] * 9 + [float_flow]


BOVA11 = np.array([[164.69] + [135.0458] * 10])
RISING = np.array([[164.69] + [180.0] * 10])


@pytest.mark.parametrize(
    ("float_price", "float_margin"), [(164.69, 29.6442), (170.0, 34.9542), (130.0, 0.0)]
)
def test_unsettled_purchase_requires_what_the_sale_does_not_recover(
    *, float_price: float, float_margin: float
) -> None:
    """Section 7.4.2.2, p. 264: Q x max(P - P2, 0) when the resource covers the sale.

    The prices are the BOVA11 example of issue #13, MT261224, holding day 2.

    Parameters
    ----------
    float_price : float
        Price paid.
    float_margin : float
        Margin of one unit.
    """
    cls_purchase = Movement(day=2, quantity=1, price=float_price)
    assert _margin_with_resource(cls_purchase, prices=BOVA11) == float_margin


@pytest.mark.parametrize("arr_prices", [BOVA11, RISING], ids=["falls", "rises"])
def test_settled_stock_requires_no_margin(arr_prices: NDArray[np.float64]) -> None:
    """A stock that is already paid only brings money in.

    Parameters
    ----------
    arr_prices : NDArray[np.float64]
        Price path.
    """
    cls_held = Movement(day=1, quantity=1)
    assert _margin_with_resource(cls_held, prices=arr_prices) == 0


@pytest.mark.parametrize(
    ("int_maturity", "int_day"), [(2, 2), (4, 4), (14, 4)], ids=["before", "on", "after"]
)
def test_forward_purchase_is_brought_to_d4(*, int_maturity: int, int_day: int) -> None:
    """Section 7.4.2.6, p. 307.

    Parameters
    ----------
    int_maturity : int
        Days to maturity.
    int_day : int
        Projected settlement.
    """
    assert find_forward_purchase_day(maturity=int_maturity) == int_day


@pytest.mark.parametrize(
    ("int_maturity", "int_grace", "int_day"),
    [(15, 0, 3), (15, 4, 7), (2, 0, 2), (15, None, 10), (6, None, 6), (15, 9, 10)],
)
def test_borrowed_asset_is_due_at_the_worst_date(
    *, int_maturity: int, int_grace: int | None, int_day: int
) -> None:
    """Section 7.4.2.6, p. 308-309, with D+10 as the horizon.

    Parameters
    ----------
    int_maturity : int
        Days to maturity.
    int_grace : int | None
        Days to the end of the grace period, or none when the lender cannot recall.
    int_day : int
        Projected delivery.
    """
    int_result = find_borrowed_return_day(
        maturity=int_maturity, grace=int_grace, recall_days=2, horizon=10
    )
    assert int_result == int_day


@pytest.mark.parametrize(
    ("int_maturity", "int_grace", "int_day"),
    [
        (30, 0, 5),
        (30, 3, 7),
        (4, 0, 4),
        (8, None, 8),
        (161, None, None),
        (161, 7, None),
        (9, 7, 9),
    ],
)
def test_lent_asset_returns_when_it_can_be_recalled(
    *, int_maturity: int, int_grace: int | None, int_day: int | None
) -> None:
    """Section 7.4.2.6, p. 307, with D+10 as the horizon.

    Parameters
    ----------
    int_maturity : int
        Days to maturity.
    int_grace : int | None
        Days to the end of the grace period, or none when the lender cannot recall.
    int_day : int | None
        Projected receipt, or none when the contract is ignored.
    """
    int_result = find_lent_return_day(
        maturity=int_maturity, grace=int_grace, recall_days=3, horizon=10
    )
    assert int_result == int_day


@pytest.mark.parametrize(
    ("int_quantity", "int_limit"),
    [(-10, 0), (10, 0), (-100, 5)],
    ids=["no_purchase", "no_sale", "above_the_limit_until_the_horizon"],
)
def test_asset_that_cannot_be_closed_raises(*, int_quantity: int, int_limit: int) -> None:
    """What is left at D+T needs rules the package does not have.

    Parameters
    ----------
    int_quantity : int
        Asset due or coming.
    int_limit : int
        Daily liquidity limit.
    """
    cls_movement = Movement(day=2, quantity=int_quantity, price=10.0)
    with pytest.raises(UncoveredPositionError, match="does not close"):
        _accumulate(cls_movement, limit=int_limit)


def test_partial_delivery_of_sale_and_loan_on_one_day_raises() -> None:
    """The manual does not say which of the two is delivered first."""
    with pytest.raises(UncoveredPositionError, match="which is delivered first"):
        _accumulate(
            Movement(day=1, quantity=5),
            Movement(day=2, quantity=-10, price=10.0),
            Movement(day=2, quantity=-10, borrowed=True),
        )


def test_sales_of_one_day_are_one_delivery_at_the_average_price() -> None:
    """Section 7.4.2.6, p. 306-307."""
    list_flows = _accumulate(
        Movement(day=1, quantity=5),
        Movement(day=2, quantity=-4, price=10.0),
        Movement(day=2, quantity=-6, price=20.0),
    )
    assert list_flows[:4] == [0, 80, 80, 100]


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"day": 0}, "day must be positive"),
        ({"day": 11}, "after the last day"),
        ({"quantity": 0}, "quantity cannot be zero"),
        ({"quantity": 10**16}, "quantity is too large"),
        ({"price": -1.0}, "price must be zero or more"),
        ({"price": float("nan")}, "price must be zero or more"),
        ({"price": float("inf")}, "price must be zero or more"),
        ({"borrowed": True}, "only a delivery can be borrowed"),
    ],
)
def test_impossible_movement_raises(*, dict_change: dict[str, object], str_message: str) -> None:
    """A bad input is named, not turned into a number.

    Parameters
    ----------
    dict_change : dict[str, object]
        What is wrong.
    str_message : str
        Part of the error.
    """
    dict_fields: dict[str, object] = {"day": 2, "quantity": 10, "price": 1.0, **dict_change}
    with pytest.raises(ValueError, match=str_message):
        _accumulate(Movement(**dict_fields))  # type: ignore[arg-type]


@pytest.mark.parametrize("float_price", [0.0, -1.0, float("nan"), float("inf")])
def test_impossible_price_path_raises(float_price: float) -> None:
    """A price is positive and finite.

    Parameters
    ----------
    float_price : float
        The bad level.
    """
    with pytest.raises(ValueError, match="positive and finite"):
        _accumulate(Movement(day=2, quantity=1), prices=np.full((1, 11), float_price))


@pytest.mark.parametrize(("int_lag", "int_limit"), [(0, 1), (2, -1)], ids=["lag", "limit"])
def test_impossible_parameter_raises(*, int_lag: int, int_limit: int) -> None:
    """A settlement takes a day or more, and a limit is not negative.

    Parameters
    ----------
    int_lag : int
        Settlement days.
    int_limit : int
        Daily liquidity limit.
    """
    with pytest.raises(ValueError, match="lag must be positive"):
        _accumulate(Movement(day=2, quantity=1), lag=int_lag, limit=int_limit)


@pytest.mark.parametrize(
    ("int_quantity", "float_price", "float_factor"),
    [(0, 1.0, 1.0), (1, -1.0, 1.0), (1, 1.0, 0.0)],
    ids=["quantity", "price", "factor"],
)
def test_impossible_forward_sale_raises(
    *, int_quantity: int, float_price: float, float_factor: float
) -> None:
    """A bad input is named.

    Parameters
    ----------
    int_quantity : int
        Units sold.
    float_price : float
        Price of the sale.
    float_factor : float
        Interest factor.
    """
    with pytest.raises(ValueError, match="must be"):
        measure_forward_shortfall(
            prices=PRICES,
            quantity=int_quantity,
            price=float_price,
            factor=np.array([float_factor]),
            daily_limit=10,
        )


def test_long_forward_sale_above_the_limit_raises() -> None:
    """The manual shows one forward purchase, and no split of it."""
    with pytest.raises(UncoveredPositionError, match="above the daily liquidity limit"):
        measure_forward_shortfall(
            prices=PRICES, quantity=11, price=1.0, factor=np.array([1.0]), daily_limit=10
        )


def test_quantities_that_add_up_past_the_limit_raise() -> None:
    """9,224 receipts of 10**15 would wrap an int64 total into a debt."""
    cls_movement = Movement(day=2, quantity=10**15, price=1.0)
    with pytest.raises(ValueError, match="too large to add up"):
        _accumulate(*[cls_movement] * 9224, limit=10**20)


def test_deposit_sold_early_in_a_long_horizon_is_calculated() -> None:
    """The days after the last sale multiply nothing, so nothing overflows."""
    arr_sold = plan_sales(horizon=10_000, quantity=10**15, lag=2, daily_limit=10**15)
    assert (arr_sold.sum(), arr_sold[1]) == (10**15, 10**15)
