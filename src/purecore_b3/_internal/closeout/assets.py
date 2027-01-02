"""Closeout of the positions that deliver or receive one asset.

Days count from D+1. Quantities are positive when the asset comes in, and cash is positive when
the money comes in.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, sections 7.4.2.2,
   p. 263-280, and 7.4.2.4, p. 281-294, and 7.4.2.6, p. 300-312, and section 3.4, p. 82
   (reversal of a repurchase).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=305

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import inf

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, validate_fields
from purecore_b3.errors import UncoveredPositionError


_INT_FIRST_DAY = 2
_INT_FORWARD_DAY = 4
_INT_LARGEST_QUANTITY = 10**15


@dataclass(frozen=True, kw_only=True)
class Movement(metaclass=TypeChecker):
    """One settlement of the asset that the positions already have.

    Attributes
    ----------
    day : int
        Day of the settlement, counted from D+1 as ``1``.
    quantity : int
        Units, positive when the asset is received and negative when it is delivered.
    price : float
        Reais per unit: paid when received, and received when delivered. Zero for a loan.
    borrowed : bool
        Whether the delivery returns a borrowed asset.
    """

    day: int
    quantity: int
    price: float = 0.0
    borrowed: bool = False

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        validate_fields(self)
        dict_valid = {
            "day must be positive": self.day > 0,
            "quantity cannot be zero": self.quantity != 0,
            "quantity is too large": abs(self.quantity) <= _INT_LARGEST_QUANTITY,
            "price must be zero or more, and finite": 0 <= self.price < inf,
            "only a delivery can be borrowed": self.quantity < 0 or not self.borrowed,
        }
        for str_message, bool_valid in dict_valid.items():
            require(bool_valid, message=str_message)


@type_checker
def find_forward_purchase_day(*, maturity: int) -> int:
    """Return the day a bought forward settles: early on D+4, or at its own maturity.

    Parameters
    ----------
    maturity : int
        Days to maturity.

    Returns
    -------
    int
        The day.
    """
    return min(maturity, _INT_FORWARD_DAY)


@type_checker
def find_borrowed_return_day(
    *, maturity: int, grace: int | None, recall_days: int, horizon: int
) -> int:
    """Return the day a borrowed asset without cover is due, in the worst case.

    Parameters
    ----------
    maturity : int
        Days to maturity of the loan.
    grace : int | None
        Days to the end of the grace period, ``0`` when it has ended, and ``None`` when the
        lender cannot recall the asset.
    recall_days : int
        Days from the recall to the delivery of the asset.
    horizon : int
        Last day of the closeout, ``T``.

    Returns
    -------
    int
        The day.
    """
    if grace is None:
        return min(maturity, horizon)
    return min(maturity, horizon, max(1, grace + 1) + recall_days)


@type_checker
def find_lent_return_day(
    *, maturity: int, grace: int | None, recall_days: int, horizon: int
) -> int | None:
    """Return the day a lent asset comes back, or ``None`` when it is of no use.

    A lender that cannot recall and matures after the horizon is ignored here. It can still
    cover a loan that is due after the horizon, which the caller has to see.

    Parameters
    ----------
    maturity : int
        Days to maturity of the loan.
    grace : int | None
        Days to the end of the grace period, ``0`` when it has ended, and ``None`` when the
        lender cannot recall the asset.
    recall_days : int
        Days from the recall to the delivery of the asset.
    horizon : int
        Last day of the closeout, ``T``.

    Returns
    -------
    int | None
        The day.
    """
    int_recalled = horizon + 1
    if grace is not None:
        int_recalled = max(_INT_FIRST_DAY, grace + 1) + recall_days
    int_day = min(maturity, int_recalled)
    return int_day if int_day <= horizon else None


@type_checker
def plan_trades(
    arr_balance: NDArray[np.int64], *, lag: int, daily_limit: int | NDArray[np.int64]
) -> NDArray[np.int64]:
    """Return the spot trades that leave no asset over and no delivery without it.

    Each day, from D+2, buys the worst deficit and sells the surplus that no later delivery
    needs, both counted from the day the trade settles.

    Parameters
    ----------
    arr_balance : NDArray[np.int64]
        Accumulated balance of the asset on each day from D+1, before any trade.
    lag : int
        Settlement days of the asset.
    daily_limit : int | NDArray[np.int64]
        Units that can be traded on one day, the same every day or one number for each.

    Returns
    -------
    NDArray[np.int64]
        Units traded on each day, positive when bought.

    Raises
    ------
    UncoveredPositionError
        If some asset is still owed or held after the last day.
    """
    arr_left = arr_balance.copy()
    arr_trades = np.zeros_like(arr_left)
    arr_limit = np.broadcast_to(daily_limit, arr_left.shape)
    for int_day in range(_INT_FIRST_DAY, len(arr_left) - lag + 1):
        arr_trades[int_day - 1] = _trade_one_day(
            arr_left[int_day + lag - 1 :], daily_limit=int(arr_limit[int_day - 1])
        )
    _require_closed(int(arr_left[-1]))
    return arr_trades


@type_checker
def _require_closed(int_left: int) -> None:
    """Refuse an asset that is still owed or held after the last day.

    Parameters
    ----------
    int_left : int
        Balance on the last day.

    Raises
    ------
    UncoveredPositionError
        If it is not zero.
    """
    if int_left != 0:
        raise UncoveredPositionError(
            f"the asset does not close by the last day: {int_left} units are left"
        )


@type_checker
def _trade_one_day(arr_settled: NDArray[np.int64], *, daily_limit: int) -> int:
    """Trade what one day can, and add it to the balance from the day it settles.

    Parameters
    ----------
    arr_settled : NDArray[np.int64]
        Balance from the settlement day on, changed in place.
    daily_limit : int
        Units that can be traded on one day.

    Returns
    -------
    int
        Units traded, positive when bought.
    """
    int_trade = max(-daily_limit, min(daily_limit, -int(np.min(arr_settled))))
    arr_settled += int_trade
    return int_trade


@type_checker
def _require_prices(prices: NDArray[np.float64]) -> None:
    """Refuse a price that is not positive and finite, or masked.

    Parameters
    ----------
    prices : NDArray[np.float64]
        Price path of each scenario.
    """
    require(
        not np.ma.is_masked(prices) and bool(((prices > 0) & (prices < inf)).all()),
        message="every price must be positive and finite",
    )


@type_checker
def plan_sales(*, horizon: int, quantity: int, lag: int, daily_limit: int) -> NDArray[np.int64]:
    """Return the sales of an asset deposited as collateral. They do not depend on its price.

    Parameters
    ----------
    horizon : int
        Last day of the closeout, ``T``.
    quantity : int
        Units deposited.
    lag : int
        Settlement days of a spot trade.
    daily_limit : int
        Units that can be sold on one day.

    Returns
    -------
    NDArray[np.int64]
        Units sold on each day from D+1.

    Raises
    ------
    UncoveredPositionError
        If the sales do not settle by the last day.
    """
    arr_sold = np.zeros(horizon, dtype=np.int64)
    int_days = max(horizon - lag - _INT_FIRST_DAY + 1, 0)
    int_daily = min(daily_limit, quantity)
    int_days = min(int_days, -(-quantity // max(int_daily, 1)))
    arr_sold[_INT_FIRST_DAY - 1 : _INT_FIRST_DAY - 1 + int_days] = np.clip(
        quantity - int_daily * np.arange(int_days), 0, int_daily
    )
    _require_closed(quantity - int(arr_sold.sum()))
    return arr_sold


@type_checker
def value_sales(prices: NDArray[np.float64], *, sold: NDArray[np.int64]) -> NDArray[np.float64]:
    """Return what the sales of an asset bring in each scenario.

    Parameters
    ----------
    prices : NDArray[np.float64]
        Price of the asset: a row per scenario, and a column per day from today to ``T``.
    sold : NDArray[np.int64]
        Units sold on each day from D+1.

    Returns
    -------
    NDArray[np.float64]
        Reais of each scenario.

    Raises
    ------
    ValueError
        If a price is not positive and finite.
    """
    _require_prices(prices)
    return prices[:, 1:] @ sold


@type_checker
def find_trades(
    movements: Sequence[Movement],
    *,
    horizon: int,
    lag: int,
    daily_limit: int | NDArray[np.int64],
) -> NDArray[np.int64]:
    """Return the spot trades that close one asset. They do not depend on its price.

    Parameters
    ----------
    movements : Sequence[Movement]
        The settlements the positions and the collateral already have.
    horizon : int
        Last day of the closeout, ``T``.
    lag : int
        Settlement days of a spot trade.
    daily_limit : int | NDArray[np.int64]
        Units that can be traded on one day.

    Returns
    -------
    NDArray[np.int64]
        Units traded on each day from D+1, positive when bought.

    Raises
    ------
    ValueError
        If a movement settles after the last day, or the quantities are too large to add up.
    UncoveredPositionError
        If the asset does not close by ``T``.
    """
    require(
        all(cls_movement.day <= horizon for cls_movement in movements),
        message="a movement settles after the last day",
    )
    require(
        sum(abs(cls_movement.quantity) for cls_movement in movements) <= _INT_LARGEST_QUANTITY,
        message="the quantities of one asset are too large to add up",
    )
    arr_net = np.zeros(horizon, dtype=np.int64)
    np.add.at(
        arr_net,
        np.array([cls_movement.day - 1 for cls_movement in movements], dtype=np.int64),
        np.array([cls_movement.quantity for cls_movement in movements], dtype=np.int64),
    )
    return plan_trades(np.cumsum(arr_net), lag=lag, daily_limit=daily_limit)


@type_checker
def close_asset(
    movements: Sequence[Movement],
    *,
    prices: NDArray[np.float64],
    lag: int,
    daily_limit: int | NDArray[np.int64],
    cash: Sequence[tuple[int, float]] = (),
) -> NDArray[np.float64]:
    """Return the cash of closing every position that settles one asset.

    A delivery waits until the asset is there, and its money waits with it. A borrowed asset
    that is late costs its principal, at the price of the day before, until it is delivered.

    Parameters
    ----------
    movements : Sequence[Movement]
        The settlements the positions and the collateral already have.
    prices : NDArray[np.float64]
        Price of the asset: a row per scenario, and a column per day from today to ``T``.
    lag : int
        Settlement days of a spot trade: ``2`` for stocks and ``1`` for fixed income funds.
    daily_limit : int | NDArray[np.int64]
        Units that can be traded on one day, the same every day or one number for each.
    cash : Sequence[tuple[int, float]]
        Day and amount of what settles in money only, such as a covered sale.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1.

    Raises
    ------
    ValueError
        If a price or a movement is impossible.
    UncoveredPositionError
        If the asset does not close by ``T``, or a partial delivery could go to a sale or to a
        loan.
    """
    _require_prices(prices)
    require(
        lag > 0 and bool(np.all(np.asarray(daily_limit) >= 0)),
        message="lag must be positive, and daily_limit zero or more",
    )
    int_horizon = prices.shape[1] - 1
    list_days = [int_day for int_day, _ in cash]
    require(
        all(0 < int_day <= int_horizon for int_day in list_days),
        message="a movement settles after the last day",
    )
    arr_trades = find_trades(movements, horizon=int_horizon, lag=lag, daily_limit=daily_limit)
    arr_flows = _pay_trades(arr_trades, prices=prices, lag=lag)
    arr_flows += _pay_receipts(movements, int_horizon=int_horizon)
    arr_flows += _place_cash(cash, int_horizon=int_horizon)
    arr_settled = np.concatenate([np.zeros(lag, dtype=np.int64), arr_trades[:-lag]])
    arr_available = np.cumsum(_sum_receipts(movements, int_horizon=int_horizon) + arr_settled)
    return arr_flows + _pay_deliveries(movements, arr_available=arr_available, prices=prices)


@type_checker
def _pay_trades(
    arr_trades: NDArray[np.int64], *, prices: NDArray[np.float64], lag: int
) -> NDArray[np.float64]:
    """Return the cash of the spot trades, on the days they settle.

    Parameters
    ----------
    arr_trades : NDArray[np.int64]
        Units traded on each day.
    prices : NDArray[np.float64]
        Price path of each scenario.
    lag : int
        Settlement days.

    Returns
    -------
    NDArray[np.float64]
        Reais.
    """
    arr_flows = np.zeros_like(prices[:, 1:])
    arr_flows[:, lag:] = -arr_trades[:-lag] * prices[:, 1:-lag]
    return arr_flows


@type_checker
def _sum_receipts(movements: Sequence[Movement], *, int_horizon: int) -> NDArray[np.int64]:
    """Return the units the positions receive on each day.

    Parameters
    ----------
    movements : Sequence[Movement]
        The settlements.
    int_horizon : int
        Last day.

    Returns
    -------
    NDArray[np.int64]
        Units.
    """
    arr_units = np.zeros(int_horizon, dtype=np.int64)
    list_receipts = [cls_movement for cls_movement in movements if cls_movement.quantity > 0]
    np.add.at(
        arr_units,
        np.array([cls_movement.day - 1 for cls_movement in list_receipts], dtype=np.int64),
        [cls_movement.quantity for cls_movement in list_receipts],
    )
    return arr_units


@type_checker
def _pay_receipts(movements: Sequence[Movement], *, int_horizon: int) -> NDArray[np.float64]:
    """Return what is paid for the assets the positions receive.

    Parameters
    ----------
    movements : Sequence[Movement]
        The settlements.
    int_horizon : int
        Last day.

    Returns
    -------
    NDArray[np.float64]
        Reais, the same in every scenario.
    """
    arr_cash = np.zeros(int_horizon)
    list_receipts = [cls_movement for cls_movement in movements if cls_movement.quantity > 0]
    np.add.at(
        arr_cash,
        np.array([cls_movement.day - 1 for cls_movement in list_receipts], dtype=np.int64),
        [-cls_movement.quantity * cls_movement.price for cls_movement in list_receipts],
    )
    return arr_cash


@type_checker
def _place_cash(cash: Sequence[tuple[int, float]], *, int_horizon: int) -> NDArray[np.float64]:
    """Return the amounts that settle in money only, on their days.

    Parameters
    ----------
    cash : Sequence[tuple[int, float]]
        Day and amount.
    int_horizon : int
        Last day.

    Returns
    -------
    NDArray[np.float64]
        Reais, the same in every scenario.
    """
    arr_cash = np.zeros(int_horizon)
    np.add.at(
        arr_cash,
        np.array([int_day - 1 for int_day, _ in cash], dtype=np.int64),
        np.array([float_amount for _, float_amount in cash], dtype=np.float64),
    )
    return arr_cash


@type_checker
def _pay_deliveries(
    movements: Sequence[Movement],
    *,
    arr_available: NDArray[np.int64],
    prices: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Return the cash of every delivery, made as soon as the asset is there.

    Parameters
    ----------
    movements : Sequence[Movement]
        The settlements.
    arr_available : NDArray[np.int64]
        Units that have come in up to each day, less the ones sold.
    prices : NDArray[np.float64]
        Price path of each scenario.

    Returns
    -------
    NDArray[np.float64]
        Reais.
    """
    list_owed = [cls_movement for cls_movement in movements if cls_movement.quantity < 0]
    arr_flows = np.zeros_like(prices[:, 1:])
    int_before = 0
    for int_day in sorted({cls_movement.day for cls_movement in list_owed}):
        list_due = [cls_movement for cls_movement in list_owed if cls_movement.day == int_day]
        int_units = -sum(cls_movement.quantity for cls_movement in list_due)
        arr_filled = np.clip(arr_available - int_before, 0, int_units)
        arr_filled[: int_day - 1] = 0
        _require_one_kind(list_due, arr_filled=arr_filled, int_units=int_units)
        arr_flows += _pay_one_day(list_due, arr_filled=arr_filled, prices=prices)
        int_before += int_units
    return arr_flows


@type_checker
def _require_one_kind(
    list_due: Sequence[Movement], *, arr_filled: NDArray[np.int64], int_units: int
) -> None:
    """Refuse a partial delivery that could go to a sale or to a loan.

    Parameters
    ----------
    list_due : Sequence[Movement]
        The deliveries of one day.
    arr_filled : NDArray[np.int64]
        Units of them delivered up to each day.
    int_units : int
        Units due.

    Raises
    ------
    UncoveredPositionError
        If some day delivers only part of both kinds.
    """
    set_kinds = {cls_movement.borrowed for cls_movement in list_due}
    if len(set_kinds) > 1 and bool(((arr_filled > 0) & (arr_filled < int_units)).any()):
        raise UncoveredPositionError(
            "a sale and a loan due on one day are delivered in part, and B3 does not say "
            "which is delivered first"
        )


@type_checker
def _pay_one_day(
    list_due: Sequence[Movement],
    *,
    arr_filled: NDArray[np.int64],
    prices: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Return the cash of the deliveries due on one day.

    Parameters
    ----------
    list_due : Sequence[Movement]
        The deliveries of the day, at their average price.
    arr_filled : NDArray[np.int64]
        Units of them delivered up to each day.
    prices : NDArray[np.float64]
        Price path of each scenario.

    Returns
    -------
    NDArray[np.float64]
        Reais.
    """
    int_day = list_due[0].day
    float_units = -sum(cls_movement.quantity for cls_movement in list_due)
    float_price = sum(-cls_item.quantity * cls_item.price for cls_item in list_due) / float_units
    float_share = sum(-cls_item.quantity for cls_item in list_due if cls_item.borrowed)
    arr_delivered = np.diff(arr_filled, prepend=0)
    arr_flows = np.tile(arr_delivered * float_price, (len(prices), 1))
    arr_principal = prices[:, [int_day - 1]] * (float_share / float_units)
    arr_flows[:, int_day - 1 :] += arr_principal * arr_delivered[int_day - 1 :]
    arr_flows[:, [int_day - 1]] -= arr_principal * float_units
    return arr_flows


@type_checker
def measure_forward_shortfall(
    *,
    prices: NDArray[np.float64],
    quantity: int,
    price: float,
    factor: NDArray[np.float64],
    daily_limit: int,
) -> NDArray[np.float64]:
    """Return the closeout of an uncovered forward sale that matures after the horizon.

    It is closed by a forward purchase on D+2, and only a deficit of the two is posted, at D+T.

    Parameters
    ----------
    prices : NDArray[np.float64]
        Price of the asset: a row per scenario, and a column per day from today to ``T``.
    quantity : int
        Units sold.
    price : float
        Reais per unit of the sale.
    factor : NDArray[np.float64]
        ``1 + i`` of each scenario on D+2, up to the maturity.
    daily_limit : int
        Units that can be traded on one day.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1.

    Raises
    ------
    ValueError
        If an amount is impossible.
    UncoveredPositionError
        If the quantity needs more than one day to buy.
    """
    require(
        0 < quantity <= _INT_LARGEST_QUANTITY and 0 <= price < inf,
        message="quantity must be positive, and price zero or more",
    )
    require(
        bool(((prices > 0) & (prices < inf)).all() and ((factor > 0) & (factor < inf)).all()),
        message="every price and factor must be positive and finite",
    )
    if quantity > daily_limit:
        raise UncoveredPositionError(
            "a long forward sale above the daily liquidity limit is not covered"
        )
    arr_flows = np.zeros_like(prices[:, 1:])
    arr_flows[:, -1] = quantity * np.minimum(price - prices[:, _INT_FIRST_DAY] * factor, 0.0)
    return arr_flows


@type_checker
def measure_repurchases(
    repurchases: Sequence[tuple[int, int, float, float]], *, prices: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return what the defaulting debtor pays when repurchases are reversed, equation 3.4.

    ``Q x max(P - P_debtor, P_creditor - P_debtor, 0)``, with ``P`` the closing price of the day
    before the reversal settles, as in figures 7.37a and 7.37b.

    Parameters
    ----------
    repurchases : Sequence[tuple[int, int, float, float]]
        Day the reversal settles from D+1 as ``1``, units not delivered, and the average prices
        of the debtor and of the creditor on the repurchase order.
    prices : NDArray[np.float64]
        Price of the asset: a row per scenario, and a column per day from today to ``T``.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1.
    """
    arr_flows = np.zeros_like(prices[:, 1:])
    for int_day, int_quantity, float_debtor, float_creditor in repurchases:
        arr_higher = np.maximum(prices[:, int_day - 1], float_creditor)
        arr_flows[:, int_day - 1] -= int_quantity * np.maximum(arr_higher - float_debtor, 0.0)
    return arr_flows


@type_checker
def delivers_late(
    movements: Sequence[Movement], *, horizon: int, lag: int, daily_limit: int
) -> bool:
    """Return whether some delivery comes before the asset is there.

    Parameters
    ----------
    movements : Sequence[Movement]
        The settlements the positions of one asset already have.
    horizon : int
        Last day of the closeout, ``T``.
    lag : int
        Settlement days of a spot trade.
    daily_limit : int
        Units that can be traded on one day.

    Returns
    -------
    bool
        It does.
    """
    arr_trades = find_trades(movements, horizon=horizon, lag=lag, daily_limit=daily_limit)
    arr_balance = np.concatenate([np.zeros(lag, dtype=np.int64), arr_trades[:-lag]])
    for cls_movement in movements:
        arr_balance[cls_movement.day - 1] += cls_movement.quantity
    return bool(np.any(np.cumsum(arr_balance) < 0))
